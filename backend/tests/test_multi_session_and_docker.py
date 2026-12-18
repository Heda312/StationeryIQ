"""Tests untuk isolasi multi-session anonim (tanpa akun) & penyajian frontend all-in-one Docker."""

from __future__ import annotations

import io
import json

import pytest
from fastapi.testclient import TestClient

from app.config import is_local_url, reset_settings_cache
from app.rag import clients as clients_module
from app.rag.crud_actions import clear_pending_actions


@pytest.fixture(autouse=True)
def _clean_actions():
    clear_pending_actions()
    yield
    clear_pending_actions()


def test_chat_sessions_and_history_isolated_per_anonymous_client(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    async def _fake_llm(messages, cfg):
        return "Halo dari StationeryIQ!"

    monkeypatch.setattr(clients_module, "call_llm", _fake_llm)

    cid_a = "cli-session-aaaa1111"
    cid_b = "cli-session-bbbb2222"

    # Client A & Client B masing-masing mengirim chat
    res_a = client.post(
        "/api/v1/chat",
        headers={"X-Client-Id": cid_a},
        json={"session_id": f"{cid_a}.chat01", "message": "Halo saya kasir A"},
    )
    assert res_a.status_code == 200
    sid_a = res_a.json()["meta"]["session_id"]
    assert sid_a == f"{cid_a}.chat01"

    res_b = client.post(
        "/api/v1/chat",
        headers={"X-Client-Id": cid_b},
        json={"session_id": f"{cid_b}.chat01", "message": "Halo saya kasir B"},
    )
    assert res_b.status_code == 200
    sid_b = res_b.json()["meta"]["session_id"]
    assert sid_b == f"{cid_b}.chat01"

    # Daftar sesi Client A hanya berisi sesi milik A (tidak bocor sesi B)
    list_a = client.get("/api/v1/chat/sessions", headers={"X-Client-Id": cid_a})
    assert list_a.status_code == 200
    sids_a = [s["session_id"] for s in list_a.json()["items"]]
    assert sids_a == [sid_a]

    # Daftar sesi Client B hanya berisi sesi milik B
    list_b = client.get("/api/v1/chat/sessions", headers={"X-Client-Id": cid_b})
    assert list_b.status_code == 200
    sids_b = [s["session_id"] for s in list_b.json()["items"]]
    assert sids_b == [sid_b]

    # Client B mencoba mengintip riwayat sesi Client A -> 403 Forbidden
    peek = client.get(
        "/api/v1/chat/history",
        headers={"X-Client-Id": cid_b},
        params={"session_id": sid_a},
    )
    assert peek.status_code == 403

    # Client B mencoba mengirim pesan menumpang session_id Client A -> 403 Forbidden
    hijack = client.post(
        "/api/v1/chat",
        headers={"X-Client-Id": cid_b},
        json={"session_id": sid_a, "message": "Numpang sesi orang lain"},
    )
    assert hijack.status_code == 403

    # Client A tetap bisa membaca riwayatnya sendiri
    own_hist = client.get(
        "/api/v1/chat/history",
        headers={"X-Client-Id": cid_a},
        params={"session_id": sid_a},
    )
    assert own_hist.status_code == 200
    assert own_hist.json()["count"] == 1


def test_auto_rotation_preserves_client_id_ownership(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    async def _fake_llm(messages, cfg):
        return "Siap dibantu!"

    monkeypatch.setattr(clients_module, "call_llm", _fake_llm)

    cid = "cli-rotate-99887766"
    sid = f"{cid}.turn01"
    for i in range(1, 16):
        r = client.post(
            "/api/v1/chat",
            headers={"X-Client-Id": cid},
            json={"session_id": sid, "message": f"pesan ke {i}"},
        )
        assert r.status_code == 200

    # Request ke-16 merotasi session_id namun tetap mempertahankan prefix client_id
    r16 = client.post(
        "/api/v1/chat",
        headers={"X-Client-Id": cid},
        json={"session_id": sid, "message": "pesan ke 16"},
    )
    assert r16.status_code == 200
    new_sid = r16.json()["meta"]["session_id"]
    assert r16.json()["meta"]["session_rotated"] is True
    assert new_sid != sid
    assert new_sid.startswith(f"{cid}.")

    # Kedua sesi (lama & baru) tetap muncul di daftar milik client tersebut
    sessions_res = client.get("/api/v1/chat/sessions", headers={"X-Client-Id": cid})
    assert sessions_res.status_code == 200
    sids = {s["session_id"] for s in sessions_res.json()["items"]}
    assert {sid, new_sid} == sids


def test_pending_crud_action_and_import_batch_isolated_across_clients(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    async def _fake_llm_adjust(messages, cfg):
        return json.dumps(
            {
                "action": "adjust_stock",
                "variant_id": "MOCK-ATK-001",
                "mode": "delta",
                "stock_store": 3,
                "stock_inv": None,
                "stock_home": None,
                "summary": "Tambah stok toko 3 pcs",
            }
        )

    monkeypatch.setattr(clients_module, "call_llm", _fake_llm_adjust)

    cid_a = "cli-owner-11223344"
    cid_b = "cli-other-55667788"

    # 1. Pending CRUD Action dari Client A tidak bisa dikonfirmasi/dibatalkan oleh Client B
    chat_res = client.post(
        "/api/v1/chat",
        headers={"X-Client-Id": cid_a},
        json={"session_id": f"{cid_a}.crud01", "message": "Tambah stok Standard AE7 di toko 3 pcs"},
    )
    assert chat_res.status_code == 200
    action_id = chat_res.json()["pending_action"]["action_id"]

    assert (
        client.post(
            f"/api/v1/chat/actions/{action_id}/confirm",
            headers={"X-Client-Id": cid_b},
            json={"session_id": f"{cid_a}.crud01"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/chat/actions/{action_id}/cancel",
            headers={"X-Client-Id": cid_b},
            json={"session_id": f"{cid_a}.crud01"},
        ).status_code
        == 403
    )

    # Client A tetap bisa mengonfirmasi aksinya sendiri
    ok_confirm = client.post(
        f"/api/v1/chat/actions/{action_id}/confirm",
        headers={"X-Client-Id": cid_a},
        json={"session_id": f"{cid_a}.crud01"},
    )
    assert ok_confirm.status_code == 200
    assert ok_confirm.json()["status"] == "executed"

    # 2. Batch Import Preview dari Client A tidak bisa di-commit oleh Client B
    csv_text = (
        "variant_id,product_id,dataset_type,category,base_name,brand_or_name,variant_value,price,stock_store,stock_inv,stock_home,min_stock\n"
        "ATK888-01,ATK888,ATK,Spidol,Spidol (Snowman),Snowman,Biru,8000,5,5,0,3\n"
    )
    prev = client.post(
        "/api/v1/products/import/preview",
        headers={"X-Client-Id": cid_a},
        files={"file": ("imp.csv", io.BytesIO(csv_text.encode("utf-8")), "text/csv")},
    )
    assert prev.status_code == 200
    import_id = prev.json()["import_id"]

    # Client B ditolak 403 dan batch milik A tidak terhapus
    assert (
        client.post(
            "/api/v1/products/import/commit",
            headers={"X-Client-Id": cid_b},
            json={"import_id": import_id},
        ).status_code
        == 403
    )

    # Client A berhasil commit batch miliknya
    commit_a = client.post(
        "/api/v1/products/import/commit",
        headers={"X-Client-Id": cid_a},
        json={"import_id": import_id},
    )
    assert commit_a.status_code == 200
    assert commit_a.json()["created"] == 1


def test_independent_admin_pin_sessions_and_invalid_client_id(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("ADMIN_PIN", "2468")
    reset_settings_cache()

    # Format X-Client-Id ilegal ditolak 400 (anti wildcard SQL _ / %)
    bad_cid = client.get("/api/v1/chat/sessions", headers={"X-Client-Id": "bad_client%id"})
    assert bad_cid.status_code == 400

    # Dua sesi browser berbeda sama-sama unlock PIN -> masing-masing dapat token independen
    tok_a = client.post("/api/v1/auth/unlock", json={"pin": "2468"}).json()["token"]
    tok_b = client.post("/api/v1/auth/unlock", json={"pin": "2468"}).json()["token"]
    assert tok_a != tok_b

    # Sesi A klik Kunci -> hanya token A yang dicabut, sesi B tetap terbuka!
    assert client.post("/api/v1/auth/lock", headers={"X-Admin-Token": tok_a}).status_code == 200
    assert client.get("/api/v1/auth/status", headers={"X-Admin-Token": tok_a}).json()["unlocked"] is False
    assert client.get("/api/v1/auth/status", headers={"X-Admin-Token": tok_b}).json()["unlocked"] is True


def test_frontend_static_serving_and_docker_host_detection(client: TestClient):
    # Frontend index & aset statis tersaji dari FastAPI (same-origin untuk Docker all-in-one)
    root = client.get("/")
    assert root.status_code == 200
    assert "StationeryIQ" in root.text

    cfg_js = client.get("/config.js")
    assert cfg_js.status_code == 200
    assert "STATIONERYIQ_API" in cfg_js.text

    app_js = client.get("/app.js")
    assert app_js.status_code == 200
    assert "X-Client-Id" in app_js.text

    # Path traversal & file backend tidak pernah bisa diakses
    assert client.get("/../backend/.env").status_code == 404
    assert client.get("/nonexistent-file.js").status_code == 404

    # Host Docker Linux (host.docker.internal) terdeteksi sebagai endpoint Ollama lokal
    assert is_local_url("http://host.docker.internal:11434/v1") is True
