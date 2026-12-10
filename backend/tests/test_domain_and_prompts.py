"""Unit tests untuk domain inventaris (`app.domain.inventory`) & prompt builder (`app.rag.prompts`)."""

from __future__ import annotations

from app.domain.inventory import compute_stock_status, format_rupiah
from app.rag.prompts import build_rag_messages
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
