"""Tests untuk Ekspor Laporan Excel (.xlsx) analitik, grafik, insight, keamanan, & round-trip impor."""

from __future__ import annotations

import io
from typing import Any

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app import database
from app.excel_export import (
    ABC_SHEET,
    CATEGORY_SHEET,
    DATA_SHEET,
    RESTOCK_SHEET,
    SUMMARY_SHEET,
)


def _seed_rich_inventory() -> None:
    """Isi store mock dengan skenario lengkap: ATK/Seragam, kritis, display kosong, QA, & formula injection."""
    items: list[dict[str, Any]] = [
        # Kelas A Seragam - Tersedia & Pajangan toko kosong!
        {
            "variant_id": "SER-001",
            "product_id": "P-SER-01",
            "dataset_type": "SERAGAM",
            "category": "Baju",
            "base_name": "Baju Putih SD Pendek",
            "brand_or_name": "Baju Putih SD Pendek",
            "variant_value": "M",
            "variant_type": "size",
            "price": 55000.0,
            "stock_store": 0,
            "stock_inv": 20,
            "stock_home": 10,
            "total_stock": 30,
            "min_stock": 5,
            "stock_status": "TERSEDIA",
        },
        # HABIS (P1)
        {
            "variant_id": "SER-002",
            "product_id": "P-SER-01",
            "dataset_type": "SERAGAM",
            "category": "Baju",
            "base_name": "Baju Putih SD Pendek",
            "brand_or_name": "Baju Putih SD Pendek",
            "variant_value": "L",
            "variant_type": "size",
            "price": 60000.0,
            "stock_store": 0,
            "stock_inv": 0,
            "stock_home": 0,
            "total_stock": 0,
            "min_stock": 6,
            "stock_status": "HABIS",
        },
        # MENIPIS & display kosong (P2)
        {
            "variant_id": "ATK-001",
            "product_id": "P-ATK-01",
            "dataset_type": "ATK",
            "category": "Buku Tulis",
            "base_name": "Buku Tulis (Sinar Dunia)",
            "brand_or_name": "Sinar Dunia",
            "variant_value": "38 Lembar",
            "variant_type": "variant_name",
            "price": 4500.0,
            "stock_store": 0,
            "stock_inv": 4,
            "stock_home": 0,
            "total_stock": 4,
            "min_stock": 10,
            "stock_status": "MENIPIS",
        },
        # MENIPIS normal (P3)
        {
            "variant_id": "ATK-002",
            "product_id": "P-ATK-02",
            "dataset_type": "ATK",
            "category": "Pulpen",
            "base_name": "Pulpen (Joyko)",
            "brand_or_name": "Joyko",
            "variant_value": "GP-265 Hitam",
            "variant_type": "variant_name",
            "price": 3500.0,
            "stock_store": 3,
            "stock_inv": 2,
            "stock_home": 0,
            "total_stock": 5,
            "min_stock": 10,
            "stock_status": "MENIPIS",
        },
        # Overstock candidate (>= 5x min_stock & >= 20 pcs)
        {
            "variant_id": "ATK-003",
            "product_id": "P-ATK-03",
            "dataset_type": "ATK",
            "category": "Penghapus",
            "base_name": "Penghapus (Faber-Castell)",
            "brand_or_name": "Faber-Castell",
            "variant_value": "Putih Besar",
            "variant_type": "variant_name",
            "price": 5000.0,
            "stock_store": 20,
            "stock_inv": 40,
            "stock_home": 0,
            "total_stock": 60,
            "min_stock": 10,
            "stock_status": "TERSEDIA",
        },
        # QA: Harga Rp0 & min_stock = 0
        {
            "variant_id": "ATK-004",
            "product_id": "P-ATK-04",
            "dataset_type": "ATK",
            "category": "Spidol",
            "base_name": "Spidol (Snowman)",
            "brand_or_name": "Snowman",
            "variant_value": "Biru Whiteboard",
            "variant_type": "variant_name",
            "price": 0.0,
            "stock_store": 8,
            "stock_inv": 0,
            "stock_home": 0,
            "total_stock": 8,
            "min_stock": 0,
            "stock_status": "TERSEDIA",
        },
        # Security: formula injection test
        {
            "variant_id": "ATK-005",
            "product_id": "P-ATK-05",
            "dataset_type": "ATK",
            "category": "Penggaris",
            "base_name": "Penggaris 30cm",
            "brand_or_name": "=CMD|' /C calc'!A0",
            "variant_value": "+SUM(A1:A5)",
            "variant_type": "variant_name",
            "price": 4000.0,
            "stock_store": 12,
            "stock_inv": 0,
            "stock_home": 0,
            "total_stock": 12,
            "min_stock": 5,
            "stock_status": "TERSEDIA",
        },
    ]
    with database.get_mock_lock():
        store = database.get_mock_store()
        store.clear()
        store.extend(items)


def test_excel_export_contains_5_formatted_sheets_charts_formulas_and_insights(client: TestClient):
    _seed_rich_inventory()

    res = client.get("/api/v1/products/export?format=xlsx")
    assert res.status_code == 200
    assert "spreadsheetml" in res.headers["content-type"]
    assert "laporan-inventory-stationeryiq-" in res.headers["content-disposition"]

    wb = load_workbook(io.BytesIO(res.content), data_only=False)
    assert wb.sheetnames == [
        SUMMARY_SHEET,
        CATEGORY_SHEET,
        RESTOCK_SHEET,
        ABC_SHEET,
        DATA_SHEET,
    ]
    assert wb.active.title == SUMMARY_SHEET
    assert wb.calculation.fullCalcOnLoad is True

    # 1. Ringkasan & Insight: formula KPI + 2 grafik + narasi insight faktual
    ws_sum = wb[SUMMARY_SHEET]
    assert str(ws_sum["A6"].value).startswith("=COUNTA(")
    assert str(ws_sum["D6"].value).startswith("=SUM(")
    assert str(ws_sum["G6"].value).startswith("=SUM(")
    assert str(ws_sum["J6"].value).startswith("=COUNTIF(")
    assert str(ws_sum["E21"].value).startswith("=SUMPRODUCT(")
    assert len(ws_sum._charts) == 2

    insight_texts = [
        str(ws_sum.cell(row=r, column=4).value or "")
        for r in range(45, ws_sum.max_row + 1)
    ]
    joined_insights = "\n".join(insight_texts)
    assert "TERSEDIA" in joined_insights
    assert "HABIS" in joined_insights
    assert "KOSONG di pajangan toko" in joined_insights
    assert "Pareto" in joined_insights
    assert "harga jual (Rp0)" in joined_insights
    assert "min_stock" in joined_insights
    assert "overstock" in joined_insights
    assert "P1" in joined_insights

    # 2. Analisa Kategori: formula SUMIF/COUNTIFS + 2 grafik + conditional formatting
    ws_cat = wb[CATEGORY_SHEET]
    assert str(ws_cat["D6"].value).startswith("=COUNTIF(")
    assert str(ws_cat["J6"].value).startswith("=SUMIF(")
    assert str(ws_cat["M6"].value).startswith("=COUNTIFS(")
    assert len(ws_cat._charts) == 2
    assert len(ws_cat.conditional_formatting) >= 2

    # 3. Prioritas Restock: berisi tepat 3 item kritis (P1, P2, P3 terurut!)
    ws_rst = wb[RESTOCK_SHEET]
    priorities = [ws_rst.cell(row=r, column=1).value for r in range(10, 13)]
    assert priorities == ["P1 - Mendesak", "P2 - Tinggi", "P3 - Waspada"]
    assert ws_rst.cell(row=10, column=2).value == "SER-002"
    assert ws_rst.cell(row=11, column=2).value == "ATK-001"
    assert ws_rst.cell(row=12, column=2).value == "ATK-002"
    assert str(ws_rst["O10"].value).startswith("=G10*N10")

    # 4. Analisa Produk & ABC: grafik Pareto + formula COUNTIF/SUMIF
    ws_abc = wb[ABC_SHEET]
    assert str(ws_abc["C7"].value).startswith("=COUNTIF(")
    assert len(ws_abc._charts) == 1

    # 5. Data Inventory: SUBTOTAL bar, formula baris, AutoFilter, conditional formatting, sanitasi injeksi
    ws_data = wb[DATA_SHEET]
    assert str(ws_data["A3"].value).startswith("=SUBTOTAL(103,")
    assert str(ws_data["P3"].value).startswith("=SUBTOTAL(109,")
    assert ws_data.auto_filter.ref == "A4:U11"
    assert len(ws_data.conditional_formatting) >= 3

    # Pastikan string formula-injection dinetralisasi di Data Inventory
    brands = [str(ws_data.cell(row=r, column=6).value or "") for r in range(5, 12)]
    variants = [str(ws_data.cell(row=r, column=7).value or "") for r in range(5, 12)]
    assert "'=CMD|' /C calc'!A0" in brands
    assert "'+SUM(A1:A5)" in variants

    # Tidak ada formula error literal di seluruh sheet
    for ws in wb.worksheets:
        for row in ws.iter_rows(values_only=True):
            for val in row:
                if isinstance(val, str):
                    for err_tok in ("#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A"):
                        assert err_tok not in val, f"Error token {err_tok} di {ws.title}: {val}"


def test_excel_export_round_trip_import_preserves_inventory(client: TestClient):
    _seed_rich_inventory()
    xlsx = client.get("/api/v1/products/export?format=xlsx").content

    # Unggah kembali workbook 5-sheet langsung ke endpoint impor!
    prev = client.post(
        "/api/v1/products/import/preview",
        files={
            "file": (
                "laporan-inventory-stationeryiq.xlsx",
                io.BytesIO(xlsx),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert prev.status_code == 200
    body = prev.json()
    assert body["total_rows"] == 7
    assert body["valid_count"] == 7
    assert body["update_count"] == 7
    assert body["error_count"] == 0


def test_excel_export_handles_empty_and_single_row_filters(client: TestClient):
    # 0 baris
    empty_res = client.get("/api/v1/products/export?format=xlsx&q=TIDAK_ADA_BARANG_INI")
    assert empty_res.status_code == 200
    wb_empty = load_workbook(io.BytesIO(empty_res.content), data_only=False)
    assert wb_empty.sheetnames == [
        SUMMARY_SHEET,
        CATEGORY_SHEET,
        RESTOCK_SHEET,
        ABC_SHEET,
        DATA_SHEET,
    ]
    assert wb_empty[SUMMARY_SHEET]["A6"].value == 0
    assert wb_empty[SUMMARY_SHEET]["A45"].value == "DATA KOSONG"

    # Re-impor 0 baris tidak boleh crash 500
    prev_empty = client.post(
        "/api/v1/products/import/preview",
        files={
            "file": (
                "kosong.xlsx",
                io.BytesIO(empty_res.content),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert prev_empty.status_code == 400

    # 1 baris
    one_res = client.get("/api/v1/products/export?format=xlsx&category=Baju")
    assert one_res.status_code == 200
    wb_one = load_workbook(io.BytesIO(one_res.content), data_only=False)
    assert wb_one[DATA_SHEET].auto_filter.ref == "A4:U5"
    assert str(wb_one[SUMMARY_SHEET]["A6"].value) == "=COUNTA('Data Inventory'!$A$5:$A$5)"


def test_excel_export_all_healthy_shows_safe_restock_banner(client: TestClient):
    # Hanya filter item TERSEDIA
    res = client.get("/api/v1/products/export?format=xlsx&stock_status=TERSEDIA")
    assert res.status_code == 200
    wb = load_workbook(io.BytesIO(res.content), data_only=False)
    ws_rst = wb[RESTOCK_SHEET]
    assert "aman" in str(ws_rst["A10"].value or "").lower()
    assert ws_rst["A6"].value == 0
