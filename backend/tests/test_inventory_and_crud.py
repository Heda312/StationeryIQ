"""Tests untuk Inventory CRUD, Impor/Ekspor CSV & Excel, Auth PIN Opsional, & Safe Chatbot CRUD."""

from __future__ import annotations

import io
import json

import pytest
from fastapi.testclient import TestClient

from app.config import reset_settings_cache
from app.rag import clients as clients_module
from app.rag.crud_actions import clear_pending_actions
from app.rag.intent import classify_intent


@pytest.fixture(autouse=True)
def _clean_actions():
    clear_pending_actions()
    yield
    clear_pending_actions()


# =============================================================================
# 1. Auth PIN Opsional
# =============================================================================


def test_admin_pin_optional_disabled_by_default(client: TestClient):
    status = client.get("/api/v1/auth/status").json()
    assert status["pin_required"] is False
    assert status["unlocked"] is True


def test_admin_pin_protects_write_endpoints_when_configured(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("ADMIN_PIN", "4829")
    reset_settings_cache()

    status = client.get("/api/v1/auth/status").json()
    assert status["pin_required"] is True
    assert status["unlocked"] is False
    assert status["session_ttl_seconds"] == 600
    assert status["session_ttl_minutes"] == 10

    # Mutasi tanpa token ditolak 401
    denied = client.patch(
        "/api/v1/products/MOCK-ATK-001/stock",
        json={"mode": "delta", "stock_store": 5},
    )
    assert denied.status_code == 401

    # PIN salah ditolak 401
    bad_pin = client.post("/api/v1/auth/unlock", json={"pin": "0000"})
    assert bad_pin.status_code == 401

    # PIN benar -> dapat token 10 menit -> mutasi berhasil
    ok_pin = client.post("/api/v1/auth/unlock", json={"pin": "4829"})
    assert ok_pin.status_code == 200
    assert ok_pin.json()["expires_in"] == 600
    token = ok_pin.json()["token"]

    status_unlocked = client.get(
        "/api/v1/auth/status", headers={"X-Admin-Token": token}
    ).json()
    assert status_unlocked["pin_required"] is True
    assert status_unlocked["unlocked"] is True
    assert status_unlocked["remaining_seconds"] > 0

    allowed = client.patch(
        "/api/v1/products/MOCK-ATK-001/stock",
        json={"mode": "delta", "stock_store": 2},
        headers={"X-Admin-Token": token},
    )
    assert allowed.status_code == 200
    assert allowed.json()["item"]["stock_store"] == 16


# =============================================================================
# 2. Inventory CRUD (Create, Update, Adjust Stock, Delete)
# =============================================================================


def test_inventory_full_crud_lifecycle(client: TestClient):
    # Create
    create_res = client.post(
        "/api/v1/products",
        json={
            "dataset_type": "ATK",
            "category": "Penggaris",
            "brand_or_name": "Butterfly",
            "variant_value": "30cm Mika",
            "price": 3500,
            "stock_store": 15,
            "stock_inv": 20,
            "stock_home": 0,
            "min_stock": 5,
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()["item"]
    vid = created["variant_id"]
    assert vid.startswith("ATK")
    assert created["total_stock"] == 35
    assert created["stock_status"] == "TERSEDIA"

    # Update
    upd_res = client.put(
        f"/api/v1/products/{vid}",
        json={"price": 4000, "min_stock": 40},
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["item"]["price"] == 4000.0
    assert upd_res.json()["item"]["stock_status"] == "MENIPIS"

    # Quick Adjust Stock (delta + set)
    adj_res = client.patch(
        f"/api/v1/products/{vid}/stock",
        json={"mode": "delta", "stock_store": -5, "stock_inv": 10},
    )
    assert adj_res.status_code == 200
    assert adj_res.json()["item"]["stock_store"] == 10
    assert adj_res.json()["item"]["stock_inv"] == 30
    assert adj_res.json()["item"]["total_stock"] == 40

    # Reject negative stock
    neg_res = client.patch(
        f"/api/v1/products/{vid}/stock",
        json={"mode": "delta", "stock_store": -999},
    )
    assert neg_res.status_code == 400

    # Delete
    del_res = client.delete(f"/api/v1/products/{vid}")
    assert del_res.status_code == 200
    assert del_res.json()["deleted"]["variant_id"] == vid

    # Delete again -> 404
    assert client.delete(f"/api/v1/products/{vid}").status_code == 404


# =============================================================================
# 3. Export & Import CSV / Excel (.xlsx)
# =============================================================================


def test_export_and_template_downloads(client: TestClient):
    for fmt, expected_ct in (
        ("csv", "text/csv"),
        ("xlsx", "spreadsheetml"),
    ):
        exp = client.get(f"/api/v1/products/export?format={fmt}")
        assert exp.status_code == 200
        assert expected_ct in exp.headers["content-type"]
        assert len(exp.content) > 20

        tpl = client.get(f"/api/v1/products/import/template?format={fmt}")
        assert tpl.status_code == 200
        assert expected_ct in tpl.headers["content-type"]
        assert len(tpl.content) > 20


def test_import_csv_preview_and_commit_upsert(client: TestClient):
    csv_text = (
        "variant_id,product_id,dataset_type,category,base_name,brand_or_name,variant_value,price,stock_store,stock_inv,stock_home,min_stock\n"
        "MOCK-ATK-001,PROD-ATK-001,ATK,Alat Tulis,Pulpen Gel (Standard),Standard AE7,Hitam 0.5mm,4000,20,15,0,5\n"
        "ATK999-01,ATK999,ATK,Spidol,Spidol (Snowman),Snowman,Permanent Hitam,8500,12,24,0,6\n"
        ",ATK998,ATK,,Broken Row,,Standar,-100,0,0,0,5\n"
    )
    prev = client.post(
        "/api/v1/products/import/preview",
        files={"file": ("stok_baru.csv", io.BytesIO(csv_text.encode("utf-8")), "text/csv")},
    )
    assert prev.status_code == 200
    body = prev.json()
    assert body["total_rows"] == 3
    assert body["new_count"] == 1
    assert body["update_count"] == 1
    assert body["error_count"] == 1

    commit = client.post("/api/v1/products/import/commit", json={"import_id": body["import_id"]})
    assert commit.status_code == 200
    c_body = commit.json()
    assert c_body["created"] == 1
    assert c_body["updated"] == 1
    assert c_body["total"] == 2

    # Verifikasi data benar-benar masuk
    prods = client.get("/api/v1/products", params={"q": "Snowman"}).json()
    assert prods["count"] == 1
    assert prods["items"][0]["variant_id"] == "ATK999-01"
    assert prods["items"][0]["total_stock"] == 36


# =============================================================================
# 4. Safe Chatbot CRUD + Mandatory Server-Side Confirmation
# =============================================================================


def test_intent_classifies_crud_commands_without_breaking_advisory():
    assert classify_intent("Tambah stok pulpen Standard di toko 10 pcs").intent == "inventory_crud"
    assert classify_intent("Ubah harga MOCK-ATK-001 jadi 4500").intent == "inventory_crud"
    assert classify_intent("Hapus varian MOCK-SER-001").intent == "inventory_crud"
    # Advisory question tidak boleh dianggap perintah CRUD
    assert classify_intent("Cara tambah stok yang rapi di gudang?").intent != "inventory_crud"
    assert classify_intent("Tips restock seragam menjelang tahun ajaran baru").intent == "general"
    # Read query tetap ke inventory
    assert classify_intent("Cek stok pulpen hitam").intent == "inventory"


def test_chatbot_crud_requires_confirmation_and_executes_once(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    async def _fake_llm_adjust(messages, cfg):
        return json.dumps(
            {
                "action": "adjust_stock",
                "variant_id": "MOCK-ATK-001",
                "mode": "delta",
                "stock_store": 6,
                "stock_inv": None,
                "stock_home": None,
                "summary": "Tambah stok toko Pulpen Standard AE7 sebanyak 6 pcs",
            }
        )

    monkeypatch.setattr(clients_module, "call_llm", _fake_llm_adjust)

    # 1. Kirim perintah chat -> hanya menghasilkan pending_action, DB belum berubah!
    chat_res = client.post(
        "/api/v1/chat",
        json={"session_id": "sesi-crud-1", "message": "Tambah stok Pulpen Standard AE7 di toko 6 pcs"},
    )
    assert chat_res.status_code == 200
    body = chat_res.json()
    assert body["meta"]["intent"] == "inventory_crud"
    pending = body["pending_action"]
    assert pending is not None
    assert pending["action_type"] == "adjust_stock"
    assert pending["target_variant_id"] == "MOCK-ATK-001"
    assert pending["requires_extra_confirm"] is False

    # Pastikan stok di DB BELUM berubah sebelum konfirmasi!
    before_prod = client.get("/api/v1/products", params={"q": "Standard AE7"}).json()["items"][0]
    assert before_prod["stock_store"] == 14

    # 2. Konfirmasi -> stok berubah!
    action_id = pending["action_id"]
    conf_res = client.post(
        f"/api/v1/chat/actions/{action_id}/confirm",
        json={"session_id": "sesi-crud-1"},
    )
    assert conf_res.status_code == 200
    assert conf_res.json()["status"] == "executed"
    assert conf_res.json()["item"]["stock_store"] == 20

    # 3. Tidak bisa dieksekusi dua kali (one-time use)
    replay = client.post(
        f"/api/v1/chat/actions/{action_id}/confirm",
        json={"session_id": "sesi-crud-1"},
    )
    assert replay.status_code == 400


def test_chatbot_delete_requires_extra_confirm_flag(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    async def _fake_llm_delete(messages, cfg):
        return json.dumps(
            {
                "action": "delete",
                "variant_id": "MOCK-SER-001",
                "summary": "Hapus permanen Seragam Putih SD Pendek M",
            }
        )

    monkeypatch.setattr(clients_module, "call_llm", _fake_llm_delete)

    res = client.post(
        "/api/v1/chat",
        json={"session_id": "sesi-del", "message": "Hapus varian MOCK-SER-001"},
    )
    assert res.status_code == 200
    pending = res.json()["pending_action"]
    assert pending["action_type"] == "delete"
    assert pending["requires_extra_confirm"] is True

    # Tanpa confirm_delete=True wajib ditolak 400
    rejected = client.post(
        f"/api/v1/chat/actions/{pending['action_id']}/confirm",
        json={"session_id": "sesi-del", "confirm_delete": False},
    )
    assert rejected.status_code == 400

    # Dengan confirm_delete=True -> berhasil dihapus
    confirmed = client.post(
        f"/api/v1/chat/actions/{pending['action_id']}/confirm",
        json={"session_id": "sesi-del", "confirm_delete": True},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "executed"
    assert confirmed.json()["item"]["variant_id"] == "MOCK-SER-001"


# =============================================================================
# 5. Security Hardening: Timeout 5 Menit, Change PIN, Revokasi, Brute-Force, Headers, CSV Injection
# =============================================================================


def test_change_pin_revokes_old_tokens_and_lock_endpoint(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("ADMIN_PIN", "1111")
    reset_settings_cache()

    old_token = client.post("/api/v1/auth/unlock", json={"pin": "1111"}).json()["token"]

    # Ganti PIN dengan current_pin salah -> ditolak 401
    bad = client.post(
        "/api/v1/auth/change-pin",
        json={"current_pin": "9999", "new_pin": "2222", "confirm_pin": "2222"},
        headers={"X-Admin-Token": old_token},
    )
    assert bad.status_code == 401

    # Ganti PIN sukses -> token lama hangus, token baru aktif, PIN lama ditolak
    ok = client.post(
        "/api/v1/auth/change-pin",
        json={"current_pin": "1111", "new_pin": "7788", "confirm_pin": "7788"},
        headers={"X-Admin-Token": old_token},
    )
    assert ok.status_code == 200
    new_token = ok.json()["token"]

    assert client.get("/api/v1/auth/status", headers={"X-Admin-Token": old_token}).json()["unlocked"] is False
    assert client.get("/api/v1/auth/status", headers={"X-Admin-Token": new_token}).json()["unlocked"] is True
    assert client.post("/api/v1/auth/unlock", json={"pin": "1111"}).status_code == 401
    assert client.post("/api/v1/auth/unlock", json={"pin": "7788"}).status_code == 200

    # Lock endpoint langsung mencabut token di server
    lock_res = client.post("/api/v1/auth/lock", headers={"X-Admin-Token": new_token})
    assert lock_res.status_code == 200
    assert client.get("/api/v1/auth/status", headers={"X-Admin-Token": new_token}).json()["unlocked"] is False


def test_update_session_timeout_settings_persists_across_pin_change(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("ADMIN_PIN", "1234")
    reset_settings_cache()

    # Tanpa token -> 401
    assert client.put("/api/v1/auth/settings", json={"session_ttl_minutes": 15}).status_code == 401

    token = client.post("/api/v1/auth/unlock", json={"pin": "1234"}).json()["token"]
    # Batas tidak valid -> 422
    assert (
        client.put(
            "/api/v1/auth/settings",
            json={"session_ttl_minutes": 0},
            headers={"X-Admin-Token": token},
        ).status_code
        == 422
    )

    # Ubah timeout jadi 15 menit
    upd = client.put(
        "/api/v1/auth/settings",
        json={"session_ttl_minutes": 15},
        headers={"X-Admin-Token": token},
    )
    assert upd.status_code == 200
    body = upd.json()
    assert body["session_ttl_minutes"] == 15
    assert body["session_ttl_seconds"] == 900
    assert body["expires_in"] == 900

    # Ganti PIN -> timeout 15 menit tetap terjaga!
    cp = client.post(
        "/api/v1/auth/change-pin",
        json={"current_pin": "1234", "new_pin": "5678", "confirm_pin": "5678"},
        headers={"X-Admin-Token": body["token"]},
    )
    assert cp.status_code == 200
    assert cp.json()["expires_in"] == 900

    st = client.get("/api/v1/auth/status", headers={"X-Admin-Token": cp.json()["token"]}).json()
    assert st["session_ttl_minutes"] == 15
    assert st["session_ttl_seconds"] == 900


def test_pin_brute_force_lockout_and_security_headers(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("ADMIN_PIN", "5566")
    reset_settings_cache()

    # 4 kali gagal -> 401, ke-5 -> 429 locked
    for _ in range(4):
        res = client.post("/api/v1/auth/unlock", json={"pin": "0000"})
        assert res.status_code == 401
        assert res.headers.get("x-content-type-options") == "nosniff"
        assert res.headers.get("x-frame-options") == "DENY"
        assert res.headers.get("cache-control") == "no-store"

    locked = client.post("/api/v1/auth/unlock", json={"pin": "0000"})
    assert locked.status_code == 429

    # Bahkan PIN benar ditolak saat sedang masa lockout
    still_locked = client.post("/api/v1/auth/unlock", json={"pin": "5566"})
    assert still_locked.status_code == 429


def test_csv_export_neutralizes_formula_injection_and_rejects_bad_session_id(client: TestClient):
    client.post(
        "/api/v1/products",
        json={
            "dataset_type": "ATK",
            "category": "FormulaTest",
            "brand_or_name": "=CMD|' /C calc'!A0",
            "variant_value": "+SUM(A1:A2)",
            "price": 1000,
            "stock_store": 1,
        },
    )
    csv_bytes = client.get("/api/v1/products/export?format=csv&category=FormulaTest").content.decode("utf-8-sig")
    assert "'=CMD|" in csv_bytes
    assert "'+SUM(A1:A2)" in csv_bytes

    # Session ID dengan karakter injeksi ditolak 422
    bad_sid = client.post("/api/v1/chat", json={"session_id": "../etc/passwd", "message": "halo"})
    assert bad_sid.status_code == 422


# =============================================================================
# 6. Auto-Rotasi Sesi Chat setiap 15 Request & Riwayat Sesi
# =============================================================================


def test_chat_auto_rotates_after_15_requests_while_preserving_history(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    received_histories: list[int] = []

    async def _fake_llm(messages, cfg):
        # Hitung jumlah pesan konteks (selain system & pesan user terbaru)
        received_histories.append(len(messages) - 2)
        return "Halo, ada yang bisa dibantu di Toko Anugrah?"

    monkeypatch.setattr(clients_module, "call_llm", _fake_llm)

    old_sid = "sesi-hemat-token-01"
    for i in range(1, 16):
        res = client.post("/api/v1/chat", json={"session_id": old_sid, "message": f"halo ke {i}"})
        assert res.status_code == 200
        meta = res.json()["meta"]
        assert meta["session_id"] == old_sid
        assert meta["session_request_count"] == i
        assert meta["session_rotated"] is False
        assert meta["session_limit_reached"] is (i == 15)

    # Request ke-16 pada old_sid otomatis membuka session_id baru dengan konteks kosong (0 turn lama)
    res_16 = client.post("/api/v1/chat", json={"session_id": old_sid, "message": "halo sesi baru"})
    assert res_16.status_code == 200
    meta_16 = res_16.json()["meta"]
    assert meta_16["session_rotated"] is True
    assert meta_16["session_id"] != old_sid
    assert meta_16["session_request_count"] == 1
    assert received_histories[-1] == 0  # konteks lama tidak ikut dikirim -> hemat token!

    # Riwayat sesi lama tetap utuh & muncul di daftar sesi
    sessions_res = client.get("/api/v1/chat/sessions")
    assert sessions_res.status_code == 200
    sessions = {s["session_id"]: s for s in sessions_res.json()["items"]}
    assert old_sid in sessions
    assert sessions[old_sid]["message_count"] == 15
    assert sessions[old_sid]["is_full"] is True

    hist_res = client.get("/api/v1/chat/history", params={"session_id": old_sid, "limit": 20})
    assert hist_res.status_code == 200
    assert hist_res.json()["count"] == 15
