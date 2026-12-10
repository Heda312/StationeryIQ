"""Unit tests untuk domain inventaris (`app.domain.inventory`) & prompt builder (`app.rag.prompts`)."""

from __future__ import annotations

from app.domain.inventory import compute_stock_status, format_rupiah
from app.rag.prompts import build_rag_messages, format_inventory_context
from tests.conftest import SAMPLE_MATCHED_ITEM


def test_compute_stock_status():
    assert compute_stock_status(0, 5) == "HABIS"
    assert compute_stock_status(0, 0) == "HABIS"
    assert compute_stock_status(5, 5) == "MENIPIS"
    assert compute_stock_status(3, 5) == "MENIPIS"
    assert compute_stock_status(12, 5) == "TERSEDIA"
    assert compute_stock_status(4, 0) == "TERSEDIA"


def test_format_rupiah():
    assert format_rupiah(12500) == "Rp12.500"
    assert format_rupiah(45000.0) == "Rp45.000"
    assert format_rupiah(0) == "Rp0"
    assert format_rupiah(None) == "Harga belum tersedia"


def test_format_inventory_context_is_compact_and_complete():
    ctx = format_inventory_context([SAMPLE_MATCHED_ITEM])
    assert "1. Seragam Putih Pendek (Seragam Putih SD)" in ctx
    assert "Jenis: SERAGAM" in ctx
    assert "Ukuran/Varian: M" in ctx
    assert "Harga: Rp45.000" in ctx
    assert "Status: TERSEDIA" in ctx
    assert "Total 12 (Toko: 5, Gudang: 7, Rumah: 0)" in ctx


def test_build_rag_messages_caps_history_at_4_turns():
    history = [
        {"user_query": f"tanya {i}", "bot_reply": f"jawab {i}"}
        for i in range(6)
    ]
    msgs = build_rag_messages(
        "Cek seragam M",
        [SAMPLE_MATCHED_ITEM],
        history=history,
        filters={"size": "XL", "size_fallback": True},
    )
    # 1 system + (4 * 2) history + 1 current user = 10 messages
    assert len(msgs) == 10
    assert msgs[0]["role"] == "system"
    assert msgs[1]["content"] == "tanya 2"
    assert "CATATAN PENCARIAN" in msgs[-1]["content"]
    assert "Rp45.000" in msgs[-1]["content"]


def test_build_rag_messages_skips_fallback_and_refusal_history_turns():
    history = [
        {"user_query": "stok tidak ada", "bot_reply": "Maaf tidak ditemukan", "is_fallback": True},
        {
            "user_query": "seragam putih rok M",
            "bot_reply": "Maaf, data inventaris yang diberikan tidak mencakup stok seragam putih rok ukuran M.",
            "is_fallback": False,
        },
        {"user_query": "stok pulpen", "bot_reply": "Pulpen tersedia 20 pcs.", "is_fallback": False},
    ]
    msgs = build_rag_messages("cek rok putih M", [SAMPLE_MATCHED_ITEM], history=history)
    # 1 system + 1 valid turn (2 msgs) + 1 current user = 4 messages
    assert len(msgs) == 4
    assert msgs[1]["content"] == "stok pulpen"
    assert msgs[2]["content"] == "Pulpen tersedia 20 pcs."
