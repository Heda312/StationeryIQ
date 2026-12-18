"""Perencana & Eksekutor Aman CRUD Inventory via Chatbot dengan Konfirmasi Wajib Server-Side.

Prinsip keamanan:
1. LLM HANYA menghasilkan usulan aksi (JSON terstruktur) — tidak pernah menulis langsung ke DB.
2. Backend memvalidasi target produk asli di DB, menolak nilai ilegal (stok/harga negatif),
   lalu menyimpan `PendingAction` di memori server dengan ID unik, terikat `session_id`,
   masa berlaku 5 menit, dan sekali pakai.
3. Eksekusi mutasi ke Supabase/DB HANYA terjadi lewat endpoint `/api/v1/chat/actions/{id}/confirm`
   setelah pengguna menekan tombol konfirmasi (dan untuk DELETE wajib `confirm_delete=True`).
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
import uuid
from typing import Any, Literal

from app import database, inventory_service
from app.config import LLMEndpointConfig, LLMSettings
from app.domain import format_rupiah, normalize_product
from app.rag.clients import EmbeddingError, generate_llm_reply
from app.rag.retriever import RetrievalError, retrieve_inventory

logger = logging.getLogger("stationeryiq.rag.crud")

ActionType = Literal["create", "update", "adjust_stock", "delete"]
ActionStatus = Literal["pending", "executed", "cancelled", "expired"]

_PENDING_LOCK = threading.Lock()
_PENDING_ACTIONS: dict[str, dict[str, Any]] = {}
_ACTION_TTL_SECONDS = 300  # 5 menit

_JSON_BLOCK_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", flags=re.DOTALL | re.IGNORECASE)

CRUD_EXTRACTION_PROMPT = """Kamu adalah parser perintah manajemen inventaris untuk Toko Anugrah (ATK & Seragam Sekolah).
Tugasmu: ubah perintah pengguna menjadi SATU objek JSON valid (tanpa teks lain di luar JSON) untuk mengusulkan aksi CRUD ke database.
Kamu TIDAK mengeksekusi database — sistem akan meminta konfirmasi pengguna terlebih dahulu.

Pilih salah satu nilai `action`:
1. `"adjust_stock"` — mengubah/menambah/mengurangi stok pada varian yang SUDAH ADA.
   Format:
   {
     "action": "adjust_stock",
     "variant_id": "<variant_id PERSIS dari KANDIDAT PRODUK>",
     "mode": "delta" atau "set",
     "stock_store": <int atau null>,
     "stock_inv": <int atau null>,
     "stock_home": <int atau null>,
     "summary": "<ringkasan singkat Bahasa Indonesia>"
   }
   Catatan:
   - Jika pengguna bilang "tambah stok toko 10", gunakan `mode: "delta"`, `stock_store: 10`.
   - Jika pengguna bilang "kurangi stok gudang 5", gunakan `mode: "delta"`, `stock_inv: -5`.
   - Jika pengguna bilang "set/ubah stok toko jadi 25", gunakan `mode: "set"`, `stock_store: 25`.
   - Jika pengguna tidak menyebut lokasi (toko/gudang/rumah), default ke `stock_store`.

2. `"update"` — mengubah harga, nama/merk, kategori, varian/ukuran, min_stock, atau stok pada varian yang SUDAH ADA.
   Format:
   {
     "action": "update",
     "variant_id": "<variant_id PERSIS dari KANDIDAT PRODUK>",
     "fields": {
       "brand_or_name": <str opsional>,
       "variant_value": <str opsional>,
       "category": <str opsional>,
       "dataset_type": <"ATK"|"SERAGAM" opsional>,
       "price": <number opsional>,
       "min_stock": <int opsional>,
       "stock_store": <int opsional>,
       "stock_inv": <int opsional>,
       "stock_home": <int opsional>
     },
     "summary": "<ringkasan singkat Bahasa Indonesia>"
   }

3. `"create"` — menambahkan produk/varian BARU ke katalog.
   Format:
   {
     "action": "create",
     "fields": {
       "dataset_type": "ATK" atau "SERAGAM",
       "category": "<kategori, mis. Pulpen / Buku & Kertas / Baju / Celana>",
       "brand_or_name": "<nama/merk barang>",
       "base_name": "<opsional>",
       "variant_value": "<varian/warna/ukuran, default 'Standar'>",
       "price": <number wajib >= 0>,
       "stock_store": <int default 0>,
       "stock_inv": <int default 0>,
       "stock_home": <int default 0>,
       "min_stock": <int default 5>
     },
     "summary": "<ringkasan singkat Bahasa Indonesia>"
   }

4. `"delete"` — menghapus varian yang SUDAH ADA.
   Format:
   {
     "action": "delete",
     "variant_id": "<variant_id PERSIS dari KANDIDAT PRODUK>",
     "summary": "<ringkasan singkat Bahasa Indonesia>"
   }

5. `"clarify"` — gunakan jika target barang tidak ada di KANDIDAT PRODUK, ambigu di antara beberapa varian, atau informasi wajib (seperti harga untuk produk baru / angka stok) belum disebutkan.
   Format:
   {
     "action": "clarify",
     "message": "<pertanyaan klarifikasi yang ramah dan jelas dalam Bahasa Indonesia>"
   }

ATURAN KERAS:
- Untuk `adjust_stock`, `update`, dan `delete`, `variant_id` WAJIB disalin PERSIS dari daftar KANDIDAT PRODUK. JANGAN pernah mengarang `variant_id`.
- Jika KANDIDAT PRODUK kosong atau tidak cocok dengan maksud pengguna, pilih `"clarify"`.
- Keluarkan HANYA JSON murni."""


def clear_pending_actions() -> None:
    """Bersihkan semua pending action (untuk unit test)."""
    with _PENDING_LOCK:
        _PENDING_ACTIONS.clear()


def _purge_expired_actions() -> None:
    now = time.time()
    for action_id, rec in list(_PENDING_ACTIONS.items()):
        if rec["status"] == "pending" and rec["expires_at"] < now:
            rec["status"] = "expired"
        if now - rec["created_at"] > 3600:
            _PENDING_ACTIONS.pop(action_id, None)


def _find_candidate_products(query: str, limit: int = 8) -> list[dict[str, Any]]:
    """Cari kandidat produk asli di DB (cek SKU langsung + hybrid search + fallback leksikal)."""
    candidates: list[dict[str, Any]] = []
    seen_vids: set[str] = set()

    def _add(item: dict[str, Any]) -> None:
        vid = str(item.get("variant_id") or "").strip()
        if vid and vid.lower() not in seen_vids:
            seen_vids.add(vid.lower())
            candidates.append(normalize_product(item))

    # 1. Cek kecocokan SKU/variant_id langsung di query (mis. ATK008-02, MOCK-ATK-001)
    all_products = database.fetch_products()
    q_lower = query.lower()
    for item in all_products:
        vid = str(item.get("variant_id") or "").strip()
        if vid and vid.lower() in q_lower:
            _add(item)

    # 2. Hybrid retrieval (jika layanan embedding aktif)
    if len(candidates) < limit:
        try:
            retrieved, _ = retrieve_inventory(query, top_k=limit, min_score=0.2)
            for item in retrieved:
                _add(item)
        except (EmbeddingError, RetrievalError, RuntimeError):
            pass

    # 3. Fallback pencocokan token leksikal langsung dari tabel (tetap jalan walau Ollama mati!)
    if len(candidates) < limit:
        stop_words = {
            "tambah", "tambahkan", "kurangi", "kurangin", "ubah", "ganti", "update", "edit",
            "set", "hapus", "delete", "buat", "input", "stok", "stock", "harga", "price",
            "produk", "barang", "varian", "jadi", "menjadi", "sebesar", "sebanyak", "pcs",
            "di", "ke", "dari", "toko", "gudang", "rumah", "min", "minimum", "restock", "restok",
            "tolong", "dong", "ya", "yang", "untuk", "dengan", "rp", "rupiah", "ukuran", "size",
        }
        tokens = [
            t for t in re.findall(r"[a-zA-Z0-9]+", q_lower)
            if len(t) >= 2 and t not in stop_words and not t.isdigit()
        ]
        if tokens:
            scored: list[tuple[int, dict[str, Any]]] = []
            for item in all_products:
                haystack = " ".join(
                    str(item.get(k) or "")
                    for k in ("variant_id", "base_name", "brand_or_name", "variant_value", "category")
                ).lower()
                hits = sum(1 for tok in tokens if tok in haystack)
                if hits > 0:
                    scored.append((hits, item))
            scored.sort(key=lambda pair: (-pair[0], str(pair[1].get("variant_id") or "")))
            for _, item in scored[:limit]:
                _add(item)

    return candidates[:limit]


def _extract_json_object(raw_text: str) -> dict[str, Any] | None:
    text = (raw_text or "").strip()
    if not text:
        return None
    fenced = _JSON_BLOCK_RE.search(text)
    if fenced:
        text = fenced.group(1).strip()
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            text = text[start : end + 1]
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def _format_candidates_for_prompt(candidates: list[dict[str, Any]]) -> str:
    if not candidates:
        return "(Tidak ada kandidat produk yang cocok di database)"
    lines = []
    for idx, item in enumerate(candidates, start=1):
        lines.append(
            f"{idx}. variant_id={item['variant_id']} | product_id={item['product_id']} | "
            f"tipe={item['dataset_type']} | kategori={item['category']} | "
            f"nama={item['brand_or_name']} | varian={item['variant_value']} | "
            f"harga={round(item['price'])} | min_stock={item['min_stock']} | "
            f"stok=(Toko:{item['stock_store']}, Gudang:{item['stock_inv']}, "
            f"Rumah:{item['stock_home']}, Total:{item['total_stock']})"
        )
    return "\n".join(lines)


def _build_diff_items(
    action_type: ActionType,
    before: dict[str, Any] | None,
    after: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    field_labels: list[tuple[str, str]] = [
        ("dataset_type", "Tipe Katalog"),
        ("category", "Kategori"),
        ("brand_or_name", "Nama / Merk"),
        ("variant_value", "Varian / Ukuran"),
        ("price", "Harga"),
        ("stock_store", "Stok Toko"),
        ("stock_inv", "Stok Gudang"),
        ("stock_home", "Stok Rumah"),
        ("total_stock", "Total Stok"),
        ("min_stock", "Min. Stok"),
        ("stock_status", "Status Stok"),
    ]

    def _fmt(key: str, val: Any) -> str:
        if val is None:
            return "-"
        if key == "price":
            return format_rupiah(float(val))
        if key in {"stock_store", "stock_inv", "stock_home", "total_stock", "min_stock"}:
            return f"{int(val)} pcs"
        return str(val)

    diffs: list[dict[str, Any]] = []
    if action_type == "create" and after is not None:
        for key, label in field_labels:
            diffs.append({"field": key, "label": label, "before": "-", "after": _fmt(key, after.get(key))})
        return diffs

    if action_type == "delete" and before is not None:
        for key in ("brand_or_name", "variant_value", "category", "price", "total_stock"):
            label = dict(field_labels)[key]
            diffs.append({"field": key, "label": label, "before": _fmt(key, before.get(key)), "after": "DIHAPUS"})
        return diffs

    if before is not None and after is not None:
        for key, label in field_labels:
            if before.get(key) != after.get(key):
                diffs.append(
                    {
                        "field": key,
                        "label": label,
                        "before": _fmt(key, before.get(key)),
                        "after": _fmt(key, after.get(key)),
                    }
                )
    return diffs


def _create_pending_record(
    *,
    session_id: str | None,
    client_id: str | None = None,
    action_type: ActionType,
    target_variant_id: str | None,
    target_label: str,
    summary: str,
    diff: list[dict[str, Any]],
    payload: dict[str, Any],
) -> dict[str, Any]:
    now = time.time()
    action_id = uuid.uuid4().hex
    record = {
        "action_id": action_id,
        "session_id": (session_id or "").strip() or None,
        "client_id": (client_id or "").strip() or None,
        "action_type": action_type,
        "target_variant_id": target_variant_id,
        "target_label": target_label,
        "summary": summary,
        "diff": diff,
        "payload": payload,
        "requires_extra_confirm": action_type == "delete",
        "status": "pending",
        "created_at": now,
        "expires_at": now + _ACTION_TTL_SECONDS,
    }
    with _PENDING_LOCK:
        _purge_expired_actions()
        _PENDING_ACTIONS[action_id] = record

    return _to_public_pending_action(record)


def _to_public_pending_action(record: dict[str, Any]) -> dict[str, Any]:
    remaining = max(0, int(record["expires_at"] - time.time()))
    return {
        "action_id": record["action_id"],
        "action_type": record["action_type"],
        "target_variant_id": record["target_variant_id"],
        "target_label": record["target_label"],
        "summary": record["summary"],
        "diff": record["diff"],
        "requires_extra_confirm": bool(record["requires_extra_confirm"]),
        "expires_in_seconds": remaining,
        "status": record["status"],
    }


async def plan_crud_proposal(
    *,
    session_id: str | None,
    user_query: str,
    history: list[dict[str, Any]],
    cfg: LLMEndpointConfig,
    llm_settings: LLMSettings,
    allow_api_fallback: bool,
    client_id: str | None = None,
) -> tuple[str, dict[str, Any] | None, list[dict[str, Any]], LLMEndpointConfig]:
    """Analisis perintah CRUD user, validasi ke DB, dan buat PendingAction (belum dieksekusi)."""
    candidates = _find_candidate_products(user_query, limit=8)
    categories = database.fetch_categories()
    candidates_text = _format_candidates_for_prompt(candidates)

    messages: list[dict[str, str]] = [{"role": "system", "content": CRUD_EXTRACTION_PROMPT}]
    for turn in history[-3:]:
        pq = str(turn.get("user_query") or "").strip()
        pa = str(turn.get("bot_reply") or "").strip()
        if pq:
            messages.append({"role": "user", "content": pq})
        if pa:
            messages.append({"role": "assistant", "content": pa})

    messages.append(
        {
            "role": "user",
            "content": (
                f"KATEGORI TERDAFTAR: {', '.join(categories) or 'Alat Tulis, Baju, Buku & Kertas'}\n"
                f"KANDIDAT PRODUK DARI DATABASE:\n{candidates_text}\n\n"
                f"PERINTAH PENGGUNA:\n{user_query.strip()}\n\n"
                "Keluarkan JSON murni sesuai skema."
            ),
        }
    )

    raw_reply, used_cfg = await generate_llm_reply(
        messages, cfg, llm_settings=llm_settings, allow_api_fallback=allow_api_fallback
    )
    parsed = _extract_json_object(raw_reply)
    if not parsed:
        return (
            ("Maaf, saya belum bisa memproses instruksi perubahan data tersebut secara terstruktur. "
            "Coba tuliskan lebih spesifik, misalnya: *\"Tambah stok Pulpen Snowman V7 di toko 10 pcs\"* "
            "atau *\"Ubah harga ATK008-02 jadi 4500\"*."),
            None,
            candidates[:3],
            used_cfg,
        )

    action = str(parsed.get("action") or "").strip().lower()
    if action == "clarify":
        msg = str(parsed.get("message") or "").strip() or (
            "Mohon sebutkan detail produk (nama/SKU dan nilai perubahan) dengan lebih spesifik "
            "agar saya bisa menyiapkan konfirmasi perubahannya."
        )
        return msg, None, candidates[:3], used_cfg

    # Validasi ketat per jenis aksi
    if action == "adjust_stock":
        vid = str(parsed.get("variant_id") or "").strip()
        current = database.fetch_product_by_variant_id(vid)
        if current is None:
            return (
                (f"Varian dengan SKU `{vid or '-'}` tidak ditemukan di database. "
                "Mohon sebutkan nama barang atau kode SKU yang lebih spesifik."),
                None,
                candidates[:3],
                used_cfg,
            )
        mode_raw = str(parsed.get("mode") or "delta").strip().lower()
        mode: Literal["delta", "set"] = "set" if mode_raw == "set" else "delta"
        s_store = parsed.get("stock_store")
        s_inv = parsed.get("stock_inv")
        s_home = parsed.get("stock_home")
        if s_store is None and s_inv is None and s_home is None:
            return (
                (f"Berapa jumlah stok yang ingin diubah untuk **{current['brand_or_name']} ({current['variant_value']})** "
                "dan di lokasi mana (Toko / Gudang / Rumah)?"),
                None,
                [current],
                used_cfg,
            )

        try:
            d_store = int(s_store) if s_store is not None else None
            d_inv = int(s_inv) if s_inv is not None else None
            d_home = int(s_home) if s_home is not None else None
        except (TypeError, ValueError):
            return "Jumlah stok harus berupa angka bulat.", None, [current], used_cfg

        if mode == "delta":
            new_store = int(current["stock_store"]) + int(d_store or 0)
            new_inv = int(current["stock_inv"]) + int(d_inv or 0)
            new_home = int(current["stock_home"]) + int(d_home or 0)
        else:
            new_store = int(current["stock_store"]) if d_store is None else d_store
            new_inv = int(current["stock_inv"]) if d_inv is None else d_inv
            new_home = int(current["stock_home"]) if d_home is None else d_home

        if new_store < 0 or new_inv < 0 or new_home < 0:
            return (
                (f"Usulan ditolak otomatis: hasil stok tidak boleh negatif "
                f"(Toko: {new_store}, Gudang: {new_inv}, Rumah: {new_home}). "
                f"Stok saat ini: Toko {current['stock_store']}, Gudang {current['stock_inv']}, Rumah {current['stock_home']}."),
                None,
                [current],
                used_cfg,
            )

        after = normalize_product(
            {
                **current,
                "stock_store": new_store,
                "stock_inv": new_inv,
                "stock_home": new_home,
                "total_stock": None,
                "stock_status": None,
            }
        )
        diff = _build_diff_items("adjust_stock", current, after)
        if not diff:
            return (
                (f"Tidak ada perubahan stok pada **{current['brand_or_name']} ({current['variant_value']})** "
                "(nilai baru sama dengan kondisi saat ini)."),
                None,
                [current],
                used_cfg,
            )

        target_label = f"{current['brand_or_name']} ({current['variant_value']}) [{current['variant_id']}]"
        summary = str(parsed.get("summary") or "").strip() or f"Penyesuaian stok untuk {target_label}"
        pending = _create_pending_record(
            session_id=session_id,
            client_id=client_id,
            action_type="adjust_stock",
            target_variant_id=current["variant_id"],
            target_label=target_label,
            summary=summary,
            diff=diff,
            payload={
                "variant_id": current["variant_id"],
                "mode": mode,
                "stock_store": d_store,
                "stock_inv": d_inv,
                "stock_home": d_home,
            },
        )
        return (
            (f"Saya sudah menyiapkan usulan **perubahan stok** untuk **{target_label}**. "
            "Periksa rincian di kartu konfirmasi bawah lalu klik **Konfirmasi & Eksekusi** untuk menyimpan ke database."),
            pending,
            [current],
            used_cfg,
        )

    if action == "update":
        vid = str(parsed.get("variant_id") or "").strip()
        current = database.fetch_product_by_variant_id(vid)
        if current is None:
            return (
                (f"Varian dengan SKU `{vid or '-'}` tidak ditemukan di database. "
                "Mohon sebutkan nama produk atau kode SKU yang valid."),
                None,
                candidates[:3],
                used_cfg,
            )
        fields = parsed.get("fields")
        if not isinstance(fields, dict) or not fields:
            return (
                f"Field apa yang ingin diubah pada **{current['brand_or_name']} ({current['variant_value']})**?",
                None,
                [current],
                used_cfg,
            )

        allowed_keys = {
            "dataset_type", "category", "base_name", "brand_or_name",
            "variant_value", "variant_type", "price", "min_stock",
            "stock_store", "stock_inv", "stock_home",
        }
        clean_fields = {k: v for k, v in fields.items() if k in allowed_keys and v is not None}
        if not clean_fields:
            return "Tidak ada perubahan field yang valid untuk diterapkan.", None, [current], used_cfg

        try:
            if "dataset_type" in clean_fields:
                clean_fields["dataset_type"] = inventory_service.normalize_dataset_type(clean_fields["dataset_type"])
            if "price" in clean_fields:
                clean_fields["price"] = round(float(clean_fields["price"]), 2)
                if clean_fields["price"] < 0:
                    raise inventory_service.InventoryValidationError("Harga tidak boleh negatif.")
            for k in ("min_stock", "stock_store", "stock_inv", "stock_home"):
                if k in clean_fields:
                    clean_fields[k] = int(clean_fields[k])
                    if clean_fields[k] < 0:
                        raise inventory_service.InventoryValidationError(f"Nilai '{k}' tidak boleh negatif.")
        except (ValueError, TypeError, inventory_service.InventoryValidationError) as exc:
            return f"Usulan perubahan tidak valid: {exc}", None, [current], used_cfg

        after = normalize_product(
            {
                **current,
                **clean_fields,
                "total_stock": None,
                "stock_status": None,
            }
        )
        diff = _build_diff_items("update", current, after)
        if not diff:
            return (
                (f"Tidak ada perubahan pada **{current['brand_or_name']} ({current['variant_value']})** "
                "(semua nilai sama dengan data saat ini)."),
                None,
                [current],
                used_cfg,
            )

        target_label = f"{current['brand_or_name']} ({current['variant_value']}) [{current['variant_id']}]"
        summary = str(parsed.get("summary") or "").strip() or f"Pembaruan data untuk {target_label}"
        pending = _create_pending_record(
            session_id=session_id,
            client_id=client_id,
            action_type="update",
            target_variant_id=current["variant_id"],
            target_label=target_label,
            summary=summary,
            diff=diff,
            payload={"variant_id": current["variant_id"], "fields": clean_fields},
        )
        return (
            (f"Saya sudah menyiapkan usulan **pembaruan data** untuk **{target_label}**. "
            "Silakan cek perbandingan Sebelum → Sesudah pada kartu di bawah lalu konfirmasi."),
            pending,
            [current],
            used_cfg,
        )

    if action == "create":
        fields = parsed.get("fields")
        if not isinstance(fields, dict):
            return (
                ("Untuk menambah barang baru, mohon sebutkan minimal: nama/merk barang, kategori, dan harga "
                "(opsional: varian/ukuran dan stok awal)."),
                None,
                [],
                used_cfg,
            )
        brand_or_name = str(fields.get("brand_or_name") or "").strip()
        category = str(fields.get("category") or "").strip()
        if not brand_or_name or not category or fields.get("price") is None:
            return (
                ("Data barang baru belum lengkap. Wajib ada: **nama/merk**, **kategori**, dan **harga** "
                "(contoh: *\"Tambah produk baru Pulpen Pilot G2, kategori Pulpen, harga 18000, stok toko 12\"*)."),
                None,
                [],
                used_cfg,
            )
        try:
            dataset_type = inventory_service.normalize_dataset_type(fields.get("dataset_type") or "ATK")
            price = round(float(fields["price"]), 2)
            stock_store = int(fields.get("stock_store") or 0)
            stock_inv = int(fields.get("stock_inv") or 0)
            stock_home = int(fields.get("stock_home") or 0)
            min_stock = int(fields.get("min_stock") if fields.get("min_stock") is not None else 5)
            if price < 0 or stock_store < 0 or stock_inv < 0 or stock_home < 0 or min_stock < 0:
                raise inventory_service.InventoryValidationError("Harga dan stok tidak boleh negatif.")
        except (ValueError, TypeError, inventory_service.InventoryValidationError) as exc:
            return f"Data barang baru tidak valid: {exc}", None, [], used_cfg

        variant_value = str(fields.get("variant_value") or "Standar").strip() or "Standar"
        base_name = str(fields.get("base_name") or "").strip() or (
            brand_or_name if dataset_type == "SERAGAM" else f"{category} ({brand_or_name})"
        )
        create_payload = {
            "dataset_type": dataset_type,
            "category": category,
            "base_name": base_name,
            "brand_or_name": brand_or_name,
            "variant_value": variant_value,
            "variant_type": inventory_service.default_variant_type(dataset_type, fields.get("variant_type")),
            "price": price,
            "stock_store": stock_store,
            "stock_inv": stock_inv,
            "stock_home": stock_home,
            "min_stock": min_stock,
        }
        preview_item = normalize_product({"variant_id": "(Otomatis)", "product_id": "(Otomatis)", **create_payload})
        diff = _build_diff_items("create", None, preview_item)
        target_label = f"{brand_or_name} ({variant_value})"
        summary = str(parsed.get("summary") or "").strip() or f"Tambah barang baru: {target_label}"
        pending = _create_pending_record(
            session_id=session_id,
            client_id=client_id,
            action_type="create",
            target_variant_id=None,
            target_label=target_label,
            summary=summary,
            diff=diff,
            payload=create_payload,
        )
        return (
            (f"Saya sudah menyiapkan usulan **tambah barang baru**: **{target_label}**. "
            "Periksa detail pada kartu di bawah lalu klik **Konfirmasi & Eksekusi** untuk menyimpan."),
            pending,
            [],
            used_cfg,
        )

    if action == "delete":
        vid = str(parsed.get("variant_id") or "").strip()
        current = database.fetch_product_by_variant_id(vid)
        if current is None:
            return (
                (f"Varian dengan SKU `{vid or '-'}` tidak ditemukan sehingga tidak dapat dihapus. "
                "Mohon sebutkan nama atau SKU barang yang tepat."),
                None,
                candidates[:3],
                used_cfg,
            )
        diff = _build_diff_items("delete", current, None)
        target_label = f"{current['brand_or_name']} ({current['variant_value']}) [{current['variant_id']}]"
        summary = str(parsed.get("summary") or "").strip() or f"HAPUS PERMANEN varian {target_label}"
        pending = _create_pending_record(
            session_id=session_id,
            client_id=client_id,
            action_type="delete",
            target_variant_id=current["variant_id"],
            target_label=target_label,
            summary=summary,
            diff=diff,
            payload={"variant_id": current["variant_id"]},
        )
        return (
            (f"**PERHATIAN**: Anda meminta **penghapusan permanen** untuk **{target_label}**. "
            "Tindakan ini tidak dapat dibatalkan. Centang konfirmasi bahaya pada kartu di bawah lalu klik **Konfirmasi Hapus** bila benar-benar yakin."),
            pending,
            [current],
            used_cfg,
        )

    return (
        "Maaf, jenis perintah belum dikenali. Sebutkan apakah ingin menambah barang, mengubah harga/stok, atau menghapus varian.",
        None,
        candidates[:3],
        used_cfg,
    )


def confirm_pending_action(
    action_id: str,
    *,
    session_id: str | None = None,
    client_id: str | None = None,
    confirm_delete: bool = False,
) -> dict[str, Any]:
    """Eksekusi satu `PendingAction` setelah dikonfirmasi pengguna (sekali pakai & anti-kedaluwarsa)."""
    clean_cid = (client_id or "").strip() or None
    with _PENDING_LOCK:
        _purge_expired_actions()
        rec = _PENDING_ACTIONS.get(action_id)
        if rec is None:
            raise inventory_service.InventoryNotFoundError(
                "Aksi konfirmasi tidak ditemukan. Silakan ajukan ulang perintah di chat."
            )
        if rec.get("client_id") and rec["client_id"] != clean_cid:
            raise PermissionError(
                "Aksi konfirmasi ini milik sesi browser lain dan tidak dapat dieksekusi dari sesi Anda."
            )
        if rec["status"] == "expired":
            raise inventory_service.InventoryValidationError(
                "Aksi konfirmasi sudah kedaluwarsa (> 5 menit). Silakan minta ulang di chat."
            )
        if rec["status"] != "pending":
            raise inventory_service.InventoryValidationError(
                f"Aksi ini sudah berstatus '{rec['status']}' dan tidak bisa dijalankan ulang."
            )
        if rec["session_id"] and session_id and rec["session_id"] != session_id.strip():
            raise inventory_service.InventoryValidationError(
                "Aksi ini tidak cocok dengan sesi chat aktif Anda."
            )
        if rec["action_type"] == "delete" and not confirm_delete:
            raise inventory_service.InventoryValidationError(
                "Konfirmasi ekstra wajib dicentang (confirm_delete=true) untuk menghapus data."
            )
        # Tandai sedang/sudah diproses agar tidak dieksekusi ganda
        rec["status"] = "executed"

    action_type: ActionType = rec["action_type"]
    payload: dict[str, Any] = rec["payload"]
    item_result: dict[str, Any] | None = None
    embedding_synced = True
    warning: str | None = None

    try:
        if action_type == "create":
            res = inventory_service.create_inventory_item(payload)
            item_result = res["item"]
            embedding_synced = bool(res["embedding_synced"])
            warning = res.get("warning")
            msg = (
                f"Berhasil menambahkan barang baru **{item_result['brand_or_name']} "
                f"({item_result['variant_value']})** dengan SKU `{item_result['variant_id']}`."
            )
        elif action_type == "adjust_stock":
            res = inventory_service.adjust_inventory_stock(
                payload["variant_id"],
                mode=payload["mode"],
                stock_store=payload.get("stock_store"),
                stock_inv=payload.get("stock_inv"),
                stock_home=payload.get("stock_home"),
            )
            item_result = res["item"]
            msg = (
                f"Stok **{item_result['brand_or_name']} ({item_result['variant_value']})** berhasil diperbarui. "
                f"Total stok kini **{item_result['total_stock']} pcs** "
                f"(Toko: {item_result['stock_store']}, Gudang: {item_result['stock_inv']}, Rumah: {item_result['stock_home']})."
            )
        elif action_type == "update":
            res = inventory_service.update_inventory_item(payload["variant_id"], payload["fields"])
            item_result = res["item"]
            embedding_synced = bool(res["embedding_synced"])
            warning = res.get("warning")
            msg = f"Data **{item_result['brand_or_name']} ({item_result['variant_value']})** berhasil diperbarui."
        elif action_type == "delete":
            res = inventory_service.delete_inventory_item(payload["variant_id"])
            deleted = res["deleted"]
            item_result = deleted
            msg = (
                f"Varian **{deleted['brand_or_name']} ({deleted['variant_value']})** "
                f"(`{deleted['variant_id']}`) telah dihapus permanen dari database."
            )
        else:
            raise inventory_service.InventoryValidationError(f"Tipe aksi tidak dikenali: {action_type}")
    except Exception:
        # Kembalikan ke pending jika gagal validasi/DB sementara agar tidak hangus diam-diam
        with _PENDING_LOCK:
            if action_id in _PENDING_ACTIONS and _PENDING_ACTIONS[action_id]["status"] == "executed":
                _PENDING_ACTIONS[action_id]["status"] = "pending"
        raise

    # Catat jejak audit ke rag_chat_logs
    database.insert_chat_log(
        session_id=rec["session_id"],
        user_query=f"[CONFIRM_CRUD:{action_type}] {rec['target_label']}",
        extracted_filters={"intent": "inventory_crud", "action_type": action_type, "action_id": action_id},
        items=[item_result] if item_result else [],
        bot_reply=msg,
        model_name="crud-confirmed",
        latency_ms=0,
        is_fallback=False,
    )

    return {
        "status": "executed",
        "action_id": action_id,
        "action_type": action_type,
        "message": msg,
        "item": item_result,
        "embedding_synced": embedding_synced,
        "warning": warning,
    }


def cancel_pending_action(
    action_id: str,
    *,
    session_id: str | None = None,
    client_id: str | None = None,
) -> dict[str, Any]:
    """Batalkan satu `PendingAction` sebelum dieksekusi (terisolasi per sesi)."""
    clean_cid = (client_id or "").strip() or None
    with _PENDING_LOCK:
        _purge_expired_actions()
        rec = _PENDING_ACTIONS.get(action_id)
        if rec is None:
            raise inventory_service.InventoryNotFoundError("Aksi tidak ditemukan.")
        if rec.get("client_id") and rec["client_id"] != clean_cid:
            raise PermissionError(
                "Aksi ini milik sesi browser lain dan tidak dapat dibatalkan dari sesi Anda."
            )
        if rec["session_id"] and session_id and rec["session_id"] != session_id.strip():
            raise inventory_service.InventoryValidationError(
                "Aksi ini tidak cocok dengan sesi chat aktif Anda."
            )
        if rec["status"] == "executed":
            raise inventory_service.InventoryValidationError(
                "Aksi sudah dieksekusi sebelumnya dan tidak dapat dibatalkan."
            )
        rec["status"] = "cancelled"

    return {
        "status": "cancelled",
        "action_id": action_id,
        "action_type": rec["action_type"],
        "message": f"Usulan aksi untuk {rec['target_label']} telah dibatalkan. Tidak ada perubahan pada database.",
        "item": None,
        "embedding_synced": True,
        "warning": None,
    }
