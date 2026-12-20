"""Generator Laporan Excel (.xlsx) StationeryIQ dengan format profesional, grafik, insight & analisa."""

from __future__ import annotations

import io
import math
from datetime import datetime, timedelta, timezone
from typing import Any

from openpyxl import Workbook
from openpyxl.chart import BarChart, DoughnutChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.chart.series import DataPoint
from openpyxl.formatting.rule import CellIsRule, ColorScaleRule, DataBarRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.page import PageMargins
from openpyxl.worksheet.worksheet import Worksheet

# Nama sheet kanonis (dipakai juga oleh preview_import_file untuk round-trip impor)
SUMMARY_SHEET = "Ringkasan & Insight"
CATEGORY_SHEET = "Analisa Kategori"
RESTOCK_SHEET = "Prioritas Restock"
ABC_SHEET = "Analisa Produk & ABC"
DATA_SHEET = "Data Inventory"

DATA_HEADER_ROW = 4
DATA_START_ROW = 5

# Pemetaan header Indonesia di sheet "Data Inventory" -> kolom kanonis impor
DATA_IMPORT_HEADER_MAP: dict[str, str] = {
    "sku (variant_id)": "variant_id",
    "id produk (product_id)": "product_id",
    "tipe katalog": "dataset_type",
    "kategori": "category",
    "nama dasar": "base_name",
    "merk / nama produk": "brand_or_name",
    "varian / ukuran": "variant_value",
    "tipe varian": "variant_type",
    "harga satuan (rp)": "price",
    "stok toko": "stock_store",
    "stok gudang": "stock_inv",
    "stok rumah": "stock_home",
    "batas min.": "min_stock",
}

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_WIB_TZ = timezone(timedelta(hours=7))

# Palet warna seragam dengan tema UI StationeryIQ (TailwindAdmin)
_C_NAVY = "1E293B"
_C_INK = "2A3547"
_C_MUTED = "5A6A85"
_C_PRIMARY = "3B66E0"
_C_PRIMARY_SOFT = "ECF2FF"
_C_SECONDARY = "0EA5E9"
_C_SECONDARY_SOFT = "E0F2FE"
_C_INDIGO_SOFT = "EDE9FE"
_C_INDIGO_TEXT = "5B21B6"
_C_ZEBRA = "F8FAFC"
_C_SURFACE = "F1F5F9"
_C_BORDER = "CBD5E1"
_C_BORDER_LIGHT = "E2E8F0"
_C_WHITE = "FFFFFF"

_C_OK_BG = "DCFCE7"
_C_OK_FG = "166534"
_C_OK_ACCENT = "10B981"

_C_WARN_BG = "FEF3C7"
_C_WARN_FG = "92400E"
_C_WARN_ACCENT = "F59E0B"

_C_ERR_BG = "FEE2E2"
_C_ERR_FG = "991B1B"
_C_ERR_ACCENT = "E11D48"

_C_INFO_BG = "DBEAFE"
_C_INFO_FG = "1E40AF"
_C_PURPLE_ACCENT = "7C3AED"
_C_GRAY_ACCENT = "94A3B8"

_FONT_NAME = "Calibri"

_THIN_BORDER = Side(border_style="thin", color=_C_BORDER_LIGHT)
_MED_NAVY = Side(border_style="medium", color=_C_NAVY)
_GRID_BORDER = Border(left=_THIN_BORDER, right=_THIN_BORDER, top=_THIN_BORDER, bottom=_THIN_BORDER)
_TOTAL_BORDER = Border(
    left=_THIN_BORDER,
    right=_THIN_BORDER,
    top=Side(border_style="thin", color=_C_NAVY),
    bottom=Side(border_style="double", color=_C_NAVY),
)
_HEADER_BORDER = Border(
    left=_THIN_BORDER,
    right=_THIN_BORDER,
    top=_MED_NAVY,
    bottom=_MED_NAVY,
)

_FMT_IDR = '"Rp"#,##0'
_FMT_INT = "#,##0"
_FMT_DELTA = "+#,##0;-#,##0;0"
_FMT_PCT = "0.0%"


# =============================================================================
# 1. Helper Sanitasi, Styling, & Pengaturan Cetak
# =============================================================================


def _sanitize_text(val: Any) -> Any:
    """Cegah Excel Formula Injection pada teks input pengguna."""
    if isinstance(val, str) and val and val[0] in _FORMULA_PREFIXES:
        return "'" + val
    return val


def _display_product_name(item: dict[str, Any]) -> str:
    brand = str(item.get("brand_or_name") or "").strip()
    variant = str(item.get("variant_value") or "").strip()
    if variant and variant.lower() not in brand.lower():
        return f"{brand} ({variant})"
    return brand or str(item.get("base_name") or item.get("variant_id") or "-")


def _make_font(
    size: int = 10,
    *,
    bold: bool = False,
    italic: bool = False,
    color: str = _C_INK,
) -> Font:
    return Font(name=_FONT_NAME, size=size, bold=bold, italic=italic, color=color)


def _make_fill(hex_color: str) -> PatternFill:
    return PatternFill(start_color=hex_color, end_color=hex_color, fill_type="solid")


def _make_align(
    horizontal: str = "left",
    vertical: str = "center",
    *,
    wrap: bool = False,
    indent: int = 0,
) -> Alignment:
    return Alignment(horizontal=horizontal, vertical=vertical, wrap_text=wrap, indent=indent)


def _style_range(
    ws: Worksheet,
    min_col: int,
    min_row: int,
    max_col: int,
    max_row: int,
    *,
    fill: PatternFill | None = None,
    border: Border | None = None,
) -> None:
    for r in range(min_row, max_row + 1):
        for c in range(min_col, max_col + 1):
            cell = ws.cell(row=r, column=c)
            if fill is not None:
                cell.fill = fill
            if border is not None:
                cell.border = border


def _add_banner(
    ws: Worksheet,
    *,
    last_col: int,
    title: str,
    subtitle: str,
    title_bg: str = _C_NAVY,
    sub_bg: str = _C_PRIMARY,
) -> None:
    end_ltr = get_column_letter(last_col)
    ws.row_dimensions[1].height = 8

    ws.merge_cells(f"A2:{end_ltr}2")
    c_title = ws["A2"]
    c_title.value = _sanitize_text(title)
    c_title.font = _make_font(16, bold=True, color=_C_WHITE)
    c_title.alignment = _make_align("left", "center", indent=1)
    _style_range(ws, 1, 2, last_col, 2, fill=_make_fill(title_bg))
    ws.row_dimensions[2].height = 34

    ws.merge_cells(f"A3:{end_ltr}3")
    c_sub = ws["A3"]
    c_sub.value = _sanitize_text(subtitle)
    c_sub.font = _make_font(9, italic=False, color=_C_WHITE)
    c_sub.alignment = _make_align("left", "center", indent=1, wrap=True)
    _style_range(ws, 1, 3, last_col, 3, fill=_make_fill(sub_bg))
    ws.row_dimensions[3].height = 21


def _add_section_header(ws: Worksheet, row: int, start_col: int, end_col: int, text: str) -> None:
    s_ltr = get_column_letter(start_col)
    e_ltr = get_column_letter(end_col)
    if start_col != end_col:
        ws.merge_cells(f"{s_ltr}{row}:{e_ltr}{row}")
    cell = ws.cell(row=row, column=start_col, value=text)
    cell.font = _make_font(10, bold=True, color=_C_NAVY)
    cell.alignment = _make_align("left", "center", indent=1)
    bottom_accent = Side(border_style="medium", color=_C_PRIMARY)
    _style_range(
        ws,
        start_col,
        row,
        end_col,
        row,
        fill=_make_fill(_C_PRIMARY_SOFT),
        border=Border(bottom=bottom_accent),
    )
    ws.row_dimensions[row].height = 24


def _add_kpi_card(
    ws: Worksheet,
    *,
    row_top: int,
    col_start: int,
    col_end: int,
    label: str,
    value: Any,
    sub_text: str,
    accent: str,
    num_fmt: str | None = None,
    value_color: str = _C_NAVY,
) -> None:
    """Gambar kartu KPI 3-baris bersih dengan garis aksen atas berwarna."""
    s_ltr = get_column_letter(col_start)
    e_ltr = get_column_letter(col_end)
    for offset in range(3):
        if col_start != col_end:
            ws.merge_cells(f"{s_ltr}{row_top + offset}:{e_ltr}{row_top + offset}")

    top_accent = Side(border_style="thick", color=accent)
    side_b = Side(border_style="thin", color=_C_BORDER)
    bot_b = Side(border_style="thin", color=_C_BORDER)

    for c in range(col_start, col_end + 1):
        ws.cell(row=row_top, column=c).fill = _make_fill(_C_WHITE)
        ws.cell(row=row_top, column=c).border = Border(
            top=top_accent,
            left=side_b if c == col_start else None,
            right=side_b if c == col_end else None,
        )
        ws.cell(row=row_top + 1, column=c).fill = _make_fill(_C_WHITE)
        ws.cell(row=row_top + 1, column=c).border = Border(
            left=side_b if c == col_start else None,
            right=side_b if c == col_end else None,
        )
        ws.cell(row=row_top + 2, column=c).fill = _make_fill(_C_ZEBRA)
        ws.cell(row=row_top + 2, column=c).border = Border(
            bottom=bot_b,
            left=side_b if c == col_start else None,
            right=side_b if c == col_end else None,
        )

    c_lbl = ws.cell(row=row_top, column=col_start, value=label)
    c_lbl.font = _make_font(8, bold=True, color=_C_MUTED)
    c_lbl.alignment = _make_align("left", "center", indent=1)

    c_val = ws.cell(row=row_top + 1, column=col_start, value=value)
    c_val.font = _make_font(16, bold=True, color=value_color)
    c_val.alignment = _make_align("left", "center", indent=1)
    if num_fmt:
        c_val.number_format = num_fmt

    c_sub = ws.cell(row=row_top + 2, column=col_start, value=_sanitize_text(sub_text))
    c_sub.font = _make_font(8, italic=False, color=_C_MUTED)
    c_sub.alignment = _make_align("left", "center", indent=1, wrap=True)


def _configure_print(
    ws: Worksheet,
    *,
    landscape: bool = True,
    fit_to_height: int = 0,
    repeat_rows: str | None = None,
    show_gridlines: bool = False,
) -> None:
    ws.views.sheetView[0].showGridLines = show_gridlines
    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE if landscape else ws.ORIENTATION_PORTRAIT
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = fit_to_height
    ws.page_margins = PageMargins(left=0.3, right=0.3, top=0.4, bottom=0.45, header=0.2, footer=0.2)
    ws.oddFooter.left.text = "StationeryIQ · Toko Anugerah"
    ws.oddFooter.center.text = "Laporan Inventaris & Analisa"
    ws.oddFooter.right.text = "Hal. &P dari &N"
    if repeat_rows:
        ws.print_title_rows = repeat_rows


def _estimate_row_height(text: str, col_chars: float, line_height: float = 14.0, min_h: float = 24.0) -> float:
    if not text:
        return min_h
    usable = max(20.0, col_chars * 0.92)
    lines = 0
    for part in str(text).split("\n"):
        lines += max(1, math.ceil(len(part) / usable))
    return max(min_h, lines * line_height + 10)


def _status_style(status: str) -> tuple[PatternFill, Font]:
    if status == "TERSEDIA":
        return _make_fill(_C_OK_BG), _make_font(9, bold=True, color=_C_OK_FG)
    if status == "MENIPIS":
        return _make_fill(_C_WARN_BG), _make_font(9, bold=True, color=_C_WARN_FG)
    return _make_fill(_C_ERR_BG), _make_font(9, bold=True, color=_C_ERR_FG)


def _format_rp(val: float) -> str:
    return f"Rp{round(val):,}".replace(",", ".")


def _format_int(val: int) -> str:
    return f"{int(val):,}".replace(",", ".")


def _format_filter_label(
    *,
    q: str | None = None,
    category: str | None = None,
    dataset_type: str | None = None,
    stock_status: str | None = None,
) -> str:
    parts: list[str] = []
    if q and q.strip():
        parts.append(f'Pencarian: "{q.strip()}"')
    if dataset_type and dataset_type.strip():
        parts.append(f"Tipe: {dataset_type.strip().upper()}")
    if category and category.strip():
        parts.append(f"Kategori: {category.strip()}")
    if stock_status and stock_status.strip():
        parts.append(f"Status: {stock_status.strip().upper()}")
    return " · ".join(parts) if parts else "Seluruh Katalog (Tanpa Filter)"


# =============================================================================
# 2. Analisa Deterministik, Klasifikasi ABC (Pareto), & Rekomendasi Aksi
# =============================================================================


def _compute_analytics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Hitung metrik kaya, klasifikasi Pareto ABC, kualitas data, & insight otomatis."""
    enriched: list[dict[str, Any]] = []
    for raw in rows:
        price = float(raw.get("price") or 0.0)
        s_store = max(0, int(raw.get("stock_store") or 0))
        s_inv = max(0, int(raw.get("stock_inv") or 0))
        s_home = max(0, int(raw.get("stock_home") or 0))
        total = s_store + s_inv + s_home
        min_stock = max(0, int(raw.get("min_stock") or 0))
        if total <= 0:
            status = "HABIS"
        elif min_stock > 0 and total <= min_stock:
            status = "MENIPIS"
        else:
            status = "TERSEDIA"
        stock_value = price * total
        target_safe = min_stock * 2 if min_stock > 0 else 10
        restock_qty = max(0, target_safe - total) if status in {"HABIS", "MENIPIS"} else 0
        restock_cost = price * restock_qty
        backup_stock = s_inv + s_home
        is_display_empty = s_store == 0 and backup_stock > 0
        is_overstock = min_stock > 0 and total >= (5 * min_stock) and total >= 20
        is_no_min = min_stock == 0
        is_no_price = price <= 0

        enriched.append(
            {
                **raw,
                "dataset_type": str(raw.get("dataset_type") or "").strip().upper() or "ATK",
                "category": str(raw.get("category") or "").strip() or "Tanpa Kategori",
                "price": price,
                "stock_store": s_store,
                "stock_inv": s_inv,
                "stock_home": s_home,
                "total_stock": total,
                "min_stock": min_stock,
                "stock_status": status,
                "stock_value": stock_value,
                "gap_to_min": total - min_stock,
                "restock_qty": restock_qty,
                "restock_cost": restock_cost,
                "backup_stock": backup_stock,
                "is_display_empty": is_display_empty,
                "is_overstock": is_overstock,
                "is_no_min": is_no_min,
                "is_no_price": is_no_price,
                "abc_class": "-",
                "value_share": 0.0,
                "cum_value_share": 0.0,
                "recommended_action": "",
            }
        )

    total_sku = len(enriched)
    total_units = sum(x["total_stock"] for x in enriched)
    total_value = sum(x["stock_value"] for x in enriched)
    total_restock_qty = sum(x["restock_qty"] for x in enriched)
    total_restock_cost = sum(x["restock_cost"] for x in enriched)

    # Urutkan untuk ABC Pareto berdasarkan nilai stok menurun
    by_value = sorted(enriched, key=lambda x: (-x["stock_value"], -x["price"], str(x.get("variant_id") or "")))
    running = 0.0
    for item in by_value:
        val = item["stock_value"]
        if total_value > 0 and val > 0:
            prev_share = running / total_value
            running += val
            cum_share = running / total_value
            item["value_share"] = val / total_value
            item["cum_value_share"] = cum_share
            if prev_share < 0.80:
                item["abc_class"] = "A"
            elif prev_share < 0.95:
                item["abc_class"] = "B"
            else:
                item["abc_class"] = "C"
        else:
            item["abc_class"] = "-"

    # Rekomendasi aksi per baris
    for item in enriched:
        if item["is_no_price"]:
            action = "Lengkapi harga jual (masih Rp0)"
        elif item["stock_status"] == "HABIS":
            action = "Segera pesan supplier (stok habis)"
        elif item["stock_status"] == "MENIPIS" and item["is_display_empty"]:
            action = "Pindah dari gudang/rumah & jadwalkan order"
        elif item["stock_status"] == "MENIPIS":
            action = "Jadwalkan restock sebelum habis"
        elif item["is_display_empty"]:
            action = "Mutasi ke pajangan toko (display kosong)"
        elif item["is_no_min"]:
            action = "Atur batas min_stock agar alert aktif"
        elif item["is_overstock"]:
            action = "Evaluasi promo / kurangi order (berlebih)"
        elif item["abc_class"] == "A":
            action = "Aman — pantau ketat (nilai modal tinggi)"
        else:
            action = "Aman — pantau rutin"
        item["recommended_action"] = action

    # Urutkan tampilan Data Inventory: Tipe, Kategori, Merk, Varian
    sorted_items = sorted(
        enriched,
        key=lambda x: (
            x["dataset_type"],
            x["category"].lower(),
            str(x.get("brand_or_name") or "").lower(),
            str(x.get("variant_value") or "").lower(),
        ),
    )

    # Agregasi per Kategori
    cat_buckets: dict[str, dict[str, Any]] = {}
    for x in enriched:
        cat = x["category"]
        b = cat_buckets.setdefault(
            cat,
            {
                "category": cat,
                "types": set(),
                "sku_count": 0,
                "total_stock": 0,
                "stock_store": 0,
                "stock_inv": 0,
                "stock_home": 0,
                "stock_value": 0.0,
                "ok_count": 0,
                "warn_count": 0,
                "out_count": 0,
                "restock_cost": 0.0,
            },
        )
        b["types"].add(x["dataset_type"])
        b["sku_count"] += 1
        b["total_stock"] += x["total_stock"]
        b["stock_store"] += x["stock_store"]
        b["stock_inv"] += x["stock_inv"]
        b["stock_home"] += x["stock_home"]
        b["stock_value"] += x["stock_value"]
        b["restock_cost"] += x["restock_cost"]
        if x["stock_status"] == "TERSEDIA":
            b["ok_count"] += 1
        elif x["stock_status"] == "MENIPIS":
            b["warn_count"] += 1
        else:
            b["out_count"] += 1

    categories: list[dict[str, Any]] = []
    for b in cat_buckets.values():
        types = sorted(b["types"])
        cat_type = types[0] if len(types) == 1 else "Campuran"
        crit = b["warn_count"] + b["out_count"]
        crit_ratio = crit / b["sku_count"] if b["sku_count"] else 0.0
        health = "Kritis" if b["out_count"] > 0 or crit_ratio >= 0.5 else ("Waspada" if crit > 0 else "Sehat")
        categories.append({**b, "dataset_label": cat_type, "critical_count": crit, "critical_ratio": crit_ratio, "health": health})
    categories.sort(key=lambda c: (-c["stock_value"], -c["total_stock"], c["category"].lower()))

    # Agregasi per Produk Dasar (Top 15 Merk / Base Product)
    base_buckets: dict[str, dict[str, Any]] = {}
    for x in enriched:
        bname = str(x.get("base_name") or x.get("brand_or_name") or "-").strip()
        key = (bname.lower(), x["category"].lower())
        bb = base_buckets.setdefault(
            str(key),
            {
                "base_name": bname,
                "category": x["category"],
                "dataset_type": x["dataset_type"],
                "sku_count": 0,
                "total_stock": 0,
                "stock_value": 0.0,
                "critical_count": 0,
                "price_sum": 0.0,
            },
        )
        bb["sku_count"] += 1
        bb["total_stock"] += x["total_stock"]
        bb["stock_value"] += x["stock_value"]
        bb["price_sum"] += x["price"]
        if x["stock_status"] != "TERSEDIA":
            bb["critical_count"] += 1
    top_base_products = sorted(
        base_buckets.values(),
        key=lambda z: (-z["stock_value"], -z["total_stock"], z["base_name"].lower()),
    )[:15]

    # Daftar Restock (HABIS / MENIPIS)
    restock_items = [x for x in enriched if x["stock_status"] in {"HABIS", "MENIPIS"}]
    restock_items.sort(
        key=lambda x: (
            0 if x["stock_status"] == "HABIS" else (1 if x["is_display_empty"] else 2),
            -x["restock_cost"],
            x["gap_to_min"],
            str(x.get("variant_id") or ""),
        )
    )

    # Ringkasan Status & Lokasi & Tipe
    ok_count = sum(1 for x in enriched if x["stock_status"] == "TERSEDIA")
    warn_count = sum(1 for x in enriched if x["stock_status"] == "MENIPIS")
    out_count = sum(1 for x in enriched if x["stock_status"] == "HABIS")
    store_units = sum(x["stock_store"] for x in enriched)
    inv_units = sum(x["stock_inv"] for x in enriched)
    home_units = sum(x["stock_home"] for x in enriched)
    display_empty = [x for x in enriched if x["is_display_empty"]]
    display_empty.sort(key=lambda x: (-x["backup_stock"] * x["price"], -x["backup_stock"]))
    no_min_items = [x for x in enriched if x["is_no_min"]]
    no_price_items = [x for x in enriched if x["is_no_price"]]
    overstock_items = [x for x in enriched if x["is_overstock"]]
    overstock_items.sort(key=lambda x: (-x["stock_value"], -x["total_stock"]))

    atk_items = [x for x in enriched if x["dataset_type"] == "ATK"]
    ser_items = [x for x in enriched if x["dataset_type"] == "SERAGAM"]

    # Ringkasan Kelas ABC
    abc_summary: dict[str, dict[str, Any]] = {}
    for cls_key in ("A", "B", "C", "-"):
        bucket = [x for x in enriched if x["abc_class"] == cls_key]
        abc_summary[cls_key] = {
            "count": len(bucket),
            "units": sum(x["total_stock"] for x in bucket),
            "value": sum(x["stock_value"] for x in bucket),
        }

    insights = _build_insights(
        total_sku=total_sku,
        total_units=total_units,
        total_value=total_value,
        ok_count=ok_count,
        warn_count=warn_count,
        out_count=out_count,
        total_restock_qty=total_restock_qty,
        total_restock_cost=total_restock_cost,
        store_units=store_units,
        inv_units=inv_units,
        home_units=home_units,
        display_empty=display_empty,
        categories=categories,
        atk_items=atk_items,
        ser_items=ser_items,
        abc_summary=abc_summary,
        no_min_items=no_min_items,
        no_price_items=no_price_items,
        overstock_items=overstock_items,
    )

    return {
        "items": sorted_items,
        "by_value": by_value,
        "categories": categories,
        "top_base_products": top_base_products,
        "restock_items": restock_items,
        "display_empty": display_empty,
        "no_min_items": no_min_items,
        "no_price_items": no_price_items,
        "overstock_items": overstock_items,
        "abc_summary": abc_summary,
        "insights": insights,
        "totals": {
            "sku": total_sku,
            "atk_sku": len(atk_items),
            "ser_sku": len(ser_items),
            "units": total_units,
            "store_units": store_units,
            "inv_units": inv_units,
            "home_units": home_units,
            "value": total_value,
            "ok": ok_count,
            "warn": warn_count,
            "out": out_count,
            "restock_qty": total_restock_qty,
            "restock_cost": total_restock_cost,
            "display_empty_count": len(display_empty),
        },
    }


def _build_insights(
    *,
    total_sku: int,
    total_units: int,
    total_value: float,
    ok_count: int,
    warn_count: int,
    out_count: int,
    total_restock_qty: int,
    total_restock_cost: float,
    store_units: int,
    inv_units: int,
    home_units: int,
    display_empty: list[dict[str, Any]],
    categories: list[dict[str, Any]],
    atk_items: list[dict[str, Any]],
    ser_items: list[dict[str, Any]],
    abc_summary: dict[str, dict[str, Any]],
    no_min_items: list[dict[str, Any]],
    no_price_items: list[dict[str, Any]],
    overstock_items: list[dict[str, Any]],
) -> list[tuple[str, str, str]]:
    """Hasilkan daftar insight bisnis otomatis berbasis data aktual: (label, warna_aksen, narasi)."""
    if total_sku == 0:
        return [
            (
                "DATA KOSONG",
                _C_GRAY_ACCENT,
                (
                    "Tidak ada produk yang cocok dengan filter aktif saat laporan dibuat. "
                    "Coba hapus filter atau ekspor seluruh katalog untuk analisa lengkap."
                ),
            )
        ]

    insights: list[tuple[str, str, str]] = []
    avail_pct = (ok_count / total_sku) * 100
    critical_total = out_count + warn_count
    crit_pct = (critical_total / total_sku) * 100

    # 1. Kesehatan Stok
    if avail_pct >= 85:
        status_tone = _C_OK_ACCENT
        verdict = "SEHAT"
    elif avail_pct >= 65:
        status_tone = _C_WARN_ACCENT
        verdict = "PERLU PERHATIAN"
    else:
        status_tone = _C_ERR_ACCENT
        verdict = "KRITIS"
    insights.append(
        (
            "KESEHATAN STOK",
            status_tone,
            (
                f"Kondisi katalog berada di level {verdict}: {ok_count} dari {total_sku} SKU ({avail_pct:.1f}%) "
                f"berstatus TERSEDIA, sementara {critical_total} SKU ({crit_pct:.1f}%) perlu perhatian "
                f"({out_count} HABIS dan {warn_count} MENIPIS). Target operasional ideal adalah ≥ 85% tersedia."
            ),
        )
    )

    # 2. Prioritas Restock & Estimasi Modal
    if critical_total > 0:
        worst_cat = max(categories, key=lambda c: (c["out_count"], c["critical_count"], c["restock_cost"]))
        insights.append(
            (
                "PRIORITAS RESTOCK",
                _C_ERR_ACCENT if out_count > 0 else _C_WARN_ACCENT,
                (
                    f"Dibutuhkan estimasi pembelian {_format_int(total_restock_qty)} pcs dengan anggaran sekitar "
                    f"{_format_rp(total_restock_cost)} untuk mengembalikan seluruh SKU kritis ke target aman "
                    f"(2× batas minimum). Kategori paling terdampak saat ini adalah '{worst_cat['category']}' "
                    f"({worst_cat['out_count']} habis, {worst_cat['warn_count']} menipis)."
                ),
            )
        )
    else:
        insights.append(
            (
                "PRIORITAS RESTOCK",
                _C_OK_ACCENT,
                (
                    "Seluruh SKU dalam cakupan ekspor memiliki stok di atas batas minimum. "
                    "Tidak diperlukan pembelian darurat saat ini — lanjutkan pemantauan rutin mingguan."
                ),
            )
        )

    # 3. Distribusi Lokasi & Peluang Pajangan
    if total_units > 0:
        store_pct = (store_units / total_units) * 100
        backup_pct = ((inv_units + home_units) / total_units) * 100
        loc_msg = (
            f"Dari total {_format_int(total_units)} pcs stok fisik, {store_pct:.1f}% ({_format_int(store_units)} pcs) berada di Toko, "
            f"sedangkan {backup_pct:.1f}% ({_format_int(inv_units + home_units)} pcs) tersimpan sebagai cadangan "
            f"(Gudang: {_format_int(inv_units)} pcs, Rumah: {_format_int(home_units)} pcs)."
        )
        if display_empty:
            samples = ", ".join(_display_product_name(x) for x in display_empty[:3])
            loc_msg += (
                f" Terdapat {len(display_empty)} SKU yang KOSONG di pajangan toko namun tersedia di Gudang/Rumah "
                f"(mis. {samples}) — segera mutasi internal untuk mencegah kehilangan penjualan di kasir."
            )
        insights.append(("DISTRIBUSI LOKASI", _C_PRIMARY, loc_msg))

    # 4. Konsentrasi Nilai / Pareto ABC
    if total_value > 0:
        top_cat = categories[0]
        top_cat_pct = (top_cat["stock_value"] / total_value) * 100
        a_info = abc_summary["A"]
        a_sku_pct = (a_info["count"] / total_sku) * 100
        a_val_pct = (a_info["value"] / total_value) * 100
        insights.append(
            (
                "KONSENTRASI MODAL (ABC)",
                _C_PURPLE_ACCENT,
                (
                    f"Analisa Pareto menunjukkan {a_info['count']} SKU Kelas A ({a_sku_pct:.1f}% katalog) "
                    f"menguasai {a_val_pct:.1f}% total modal inventaris ({_format_rp(a_info['value'])}). "
                    f"Kategori bernilai terbesar adalah '{top_cat['category']}' sebesar "
                    f"{_format_rp(top_cat['stock_value'])} ({top_cat_pct:.1f}% dari total nilai)."
                ),
            )
        )

    # 5. Komposisi ATK vs Seragam
    atk_val = sum(x["stock_value"] for x in atk_items)
    ser_val = sum(x["stock_value"] for x in ser_items)
    atk_val_pct = (atk_val / total_value * 100) if total_value > 0 else 0.0
    ser_val_pct = (ser_val / total_value * 100) if total_value > 0 else 0.0
    atk_avg = (sum(x["price"] for x in atk_items) / len(atk_items)) if atk_items else 0.0
    ser_avg = (sum(x["price"] for x in ser_items) / len(ser_items)) if ser_items else 0.0
    insights.append(
        (
            "KOMPOSISI KATALOG",
            _C_SECONDARY,
            (
                f"Katalog ATK mencakup {len(atk_items)} SKU ({_format_rp(atk_val)}, {atk_val_pct:.1f}% nilai, "
                f"rata-rata harga {_format_rp(atk_avg)}). Katalog SERAGAM mencakup {len(ser_items)} SKU "
                f"({_format_rp(ser_val)}, {ser_val_pct:.1f}% nilai, rata-rata harga {_format_rp(ser_avg)}). "
                "Seragam umumnya bernilai satuan lebih tinggi sehingga menjaga ketersediaan ukuran populer krusial jelang tahun ajaran."
            ),
        )
    )

    # 6. Kualitas Data & Risiko Overstock
    qa_parts: list[str] = []
    if no_price_items:
        qa_parts.append(f"{len(no_price_items)} SKU belum memiliki harga jual (Rp0)")
    if no_min_items:
        qa_parts.append(f"{len(no_min_items)} SKU belum memiliki batas min_stock (alert nonaktif)")
    if overstock_items:
        ov_val = sum(x["stock_value"] for x in overstock_items)
        qa_parts.append(
            f"{len(overstock_items)} SKU berindikasi stok berlebih/overstock (≥5× min_stock, "
            f"nilai {_format_rp(ov_val)})"
        )
    if qa_parts:
        insights.append(
            (
                "KUALITAS DATA & RISIKO",
                _C_WARN_ACCENT,
                "Temuan audit otomatis: " + "; ".join(qa_parts) + ". "
                "Lihat rincian SKU terkait di sheet 'Analisa Produk & ABC'.",
            )
        )
    else:
        insights.append(
            (
                "KUALITAS DATA & RISIKO",
                _C_OK_ACCENT,
                (
                    "Audit data bersih: seluruh SKU telah memiliki harga jual dan batas minimum stok (min_stock), "
                    "serta tidak terdeteksi penumpukan stok ekstrem."
                ),
            )
        )

    # 7. Rekomendasi Tindak Lanjut
    recs: list[str] = []
    if out_count > 0:
        recs.append(f"P1 (Hari ini): Proses order supplier untuk {out_count} SKU HABIS di sheet 'Prioritas Restock'.")
    if display_empty:
        recs.append(f"P2 (Minggu ini): Mutasi {len(display_empty)} SKU dari Gudang/Rumah ke pajangan Toko tanpa biaya tambahan.")
    if warn_count > 0:
        recs.append(f"P2 (Minggu ini): Gabungkan {warn_count} SKU MENIPIS ke PO berikutnya agar terhindar dari stockout.")
    if no_min_items or no_price_items:
        recs.append("P3 (Rutin): Lengkapi kolom harga & min_stock yang kosong agar analitik & peringatan otomatis makin akurat.")
    if overstock_items:
        recs.append(f"P3 (Evaluasi): Pertimbangkan paket bundling/promo pada {len(overstock_items)} SKU overstock untuk mempercepat perputaran modal.")
    if not recs:
        recs.append("Pertahankan stok opname rutin & fokuskan pemantauan mingguan pada SKU Kelas A.")
    insights.append(("REKOMENDASI AKSI", _C_OK_ACCENT, "  |  ".join(recs)))

    return insights


# =============================================================================
# 3. Builder Tiap Sheet Workbook
# =============================================================================


def _write_data_sheet(
    ws: Worksheet,
    analysis: dict[str, Any],
    *,
    generated_at: str,
    filter_label: str,
) -> int:
    """Bangun Sheet 'Data Inventory' (Row 1 title, Row 2 subtitle, Row 3 SUBTOTAL dinamis, Row 4 header)."""
    ws.sheet_properties.tabColor = "059669"
    items: list[dict[str, Any]] = analysis["items"]
    last_col = 21  # A..U
    end_ltr = get_column_letter(last_col)

    # Row 1: Title Banner
    ws.merge_cells(f"A1:{end_ltr}1")
    c_t = ws["A1"]
    c_t.value = "DATA LENGKAP INVENTARIS — STATIONERYIQ"
    c_t.font = _make_font(15, bold=True, color=_C_WHITE)
    c_t.alignment = _make_align("left", "center", indent=1)
    _style_range(ws, 1, 1, last_col, 1, fill=_make_fill(_C_NAVY))
    ws.row_dimensions[1].height = 32

    # Row 2: Subtitle & Tips
    ws.merge_cells(f"A2:{end_ltr}2")
    c_s = ws["A2"]
    c_s.value = _sanitize_text(
        f"Toko Anugerah · Dibuat: {generated_at} · Cakupan: {filter_label} · "
        "Baris 3 otomatis menghitung ulang saat filter aktif digunakan · Sheet ini aman untuk di-Impor kembali."
    )
    c_s.font = _make_font(9, color=_C_WHITE)
    c_s.alignment = _make_align("left", "center", indent=1, wrap=True)
    _style_range(ws, 1, 2, last_col, 2, fill=_make_fill("059669"))
    ws.row_dimensions[2].height = 20

    headers = [
        ("SKU (variant_id)", 16, "center"),
        ("ID Produk (product_id)", 15, "center"),
        ("Tipe Katalog", 13, "center"),
        ("Kategori", 18, "left"),
        ("Nama Dasar", 26, "left"),
        ("Merk / Nama Produk", 28, "left"),
        ("Varian / Ukuran", 20, "left"),
        ("Tipe Varian", 14, "center"),
        ("Harga Satuan (Rp)", 18, "right"),
        ("Stok Toko", 11, "right"),
        ("Stok Gudang", 12, "right"),
        ("Stok Rumah", 12, "right"),
        ("Total Stok", 12, "right"),
        ("Batas Min.", 11, "right"),
        ("Status Stok", 13, "center"),
        ("Nilai Stok (Rp)", 19, "right"),
        ("Selisih ke Min.", 14, "right"),
        ("Saran Order (pcs)", 16, "right"),
        ("Est. Biaya Restock (Rp)", 21, "right"),
        ("Kelas ABC", 11, "center"),
        ("Rekomendasi Aksi", 34, "left"),
    ]

    for col_idx, (title, width, align_h) in enumerate(headers, start=1):
        ws.column_dimensions[get_column_letter(col_idx)].width = width
        cell = ws.cell(row=DATA_HEADER_ROW, column=col_idx, value=title)
        cell.font = _make_font(9, bold=True, color=_C_WHITE)
        cell.fill = _make_fill(_C_NAVY)
        cell.alignment = _make_align(align_h, "center", wrap=True)
        cell.border = _HEADER_BORDER
    ws.row_dimensions[DATA_HEADER_ROW].height = 30

    last_row = DATA_START_ROW + len(items) - 1

    # Row 3: Dynamic SUBTOTAL Strip (recalculates live saat user memfilter!)
    sub_fill = _make_fill(_C_PRIMARY_SOFT)
    sub_border = Border(
        top=Side(border_style="thin", color=_C_PRIMARY),
        bottom=Side(border_style="thin", color=_C_PRIMARY),
        left=_THIN_BORDER,
        right=_THIN_BORDER,
    )
    _style_range(ws, 1, 3, last_col, 3, fill=sub_fill, border=sub_border)
    ws.merge_cells("B3:H3")
    ws["B3"].value = "← Ringkasan filter aktif (otomatis berubah saat Anda filter kolom di bawah)"
    ws["B3"].font = _make_font(8, italic=True, color=_C_PRIMARY)
    ws["B3"].alignment = _make_align("left", "center", indent=1)

    if items:
        c_cnt = ws.cell(row=3, column=1, value=f"=SUBTOTAL(103,A{DATA_START_ROW}:A{last_row})")
        c_cnt.number_format = '#,##0" SKU"'
        c_avg = ws.cell(row=3, column=9, value=f"=SUBTOTAL(101,I{DATA_START_ROW}:I{last_row})")
        c_avg.number_format = '"Avg Rp"#,##0'
        for col_i in (10, 11, 12, 13, 18):
            ltr = get_column_letter(col_i)
            c_sum = ws.cell(row=3, column=col_i, value=f"=SUBTOTAL(109,{ltr}{DATA_START_ROW}:{ltr}{last_row})")
            c_sum.number_format = _FMT_INT
        for col_i in (16, 19):
            ltr = get_column_letter(col_i)
            c_val = ws.cell(row=3, column=col_i, value=f"=SUBTOTAL(109,{ltr}{DATA_START_ROW}:{ltr}{last_row})")
            c_val.number_format = _FMT_IDR
    else:
        ws.cell(row=3, column=1, value=0).number_format = '#,##0" SKU"'
        ws.cell(row=3, column=9, value=0).number_format = '"Avg Rp"#,##0'
        for col_i in (10, 11, 12, 13, 18):
            ws.cell(row=3, column=col_i, value=0).number_format = _FMT_INT
        for col_i in (16, 19):
            ws.cell(row=3, column=col_i, value=0).number_format = _FMT_IDR

    ws["A3"].alignment = _make_align("center", "center")
    ws["A3"].font = _make_font(9, bold=True, color=_C_NAVY)
    for col_i in (9, 10, 11, 12, 13, 16, 18, 19):
        cc = ws.cell(row=3, column=col_i)
        cc.font = _make_font(9, bold=True, color=_C_NAVY)
        cc.alignment = _make_align("right", "center")
    ws.merge_cells("T3:U3")
    ws["T3"].value = "Formula kolom M, O, P, Q, R, S aktif otomatis"
    ws["T3"].font = _make_font(8, italic=True, color=_C_MUTED)
    ws["T3"].alignment = _make_align("center", "center")
    ws.row_dimensions[3].height = 22

    # Baris data
    if not items:
        ws.merge_cells(f"A{DATA_START_ROW}:{end_ltr}{DATA_START_ROW}")
        empty_c = ws.cell(
            row=DATA_START_ROW,
            column=1,
            value="Tidak ada data inventaris yang sesuai dengan filter aktif.",
        )
        empty_c.font = _make_font(10, italic=True, color=_C_MUTED)
        empty_c.alignment = _make_align("center", "center")
        empty_c.fill = _make_fill(_C_ZEBRA)
        ws.row_dimensions[DATA_START_ROW].height = 28
        ws.freeze_panes = f"A{DATA_START_ROW}"
        _configure_print(ws, landscape=True, fit_to_height=0, repeat_rows="1:4", show_gridlines=True)
        return DATA_START_ROW - 1

    for idx, item in enumerate(items):
        r = DATA_START_ROW + idx
        zebra = _make_fill(_C_ZEBRA) if idx % 2 == 1 else _make_fill(_C_WHITE)

        row_values: list[Any] = [
            _sanitize_text(item.get("variant_id") or ""),
            _sanitize_text(item.get("product_id") or ""),
            _sanitize_text(item["dataset_type"]),
            _sanitize_text(item["category"]),
            _sanitize_text(item.get("base_name") or ""),
            _sanitize_text(item.get("brand_or_name") or ""),
            _sanitize_text(item.get("variant_value") or ""),
            _sanitize_text(item.get("variant_type") or ""),
            round(float(item["price"]), 2),
            int(item["stock_store"]),
            int(item["stock_inv"]),
            int(item["stock_home"]),
            f"=SUM(J{r}:L{r})",
            int(item["min_stock"]),
            f'=IF(M{r}<=0,"HABIS",IF(AND(N{r}>0,M{r}<=N{r}),"MENIPIS","TERSEDIA"))',
            f"=I{r}*M{r}",
            f"=M{r}-N{r}",
            f'=IF(OR(O{r}="HABIS",O{r}="MENIPIS"),MAX(0,IF(N{r}>0,N{r}*2,10)-M{r}),0)',
            f"=I{r}*R{r}",
            item["abc_class"],
            _sanitize_text(item["recommended_action"]),
        ]

        for col_i, val in enumerate(row_values, start=1):
            c = ws.cell(row=r, column=col_i, value=val)
            c.font = _make_font(9, bold=(col_i in {1, 13, 15, 20}))
            c.fill = zebra
            c.border = _GRID_BORDER
            _, _, align_h = headers[col_i - 1]
            c.alignment = _make_align(align_h, "center", wrap=(col_i in {5, 6, 7, 21}))

            if col_i in {9, 16, 19}:
                c.number_format = _FMT_IDR
            elif col_i in {10, 11, 12, 13, 14, 18}:
                c.number_format = _FMT_INT
            elif col_i == 17:
                c.number_format = _FMT_DELTA

        # Warna badge Tipe Katalog
        ds_cell = ws.cell(row=r, column=3)
        if item["dataset_type"] == "SERAGAM":
            ds_cell.fill = _make_fill(_C_INDIGO_SOFT)
            ds_cell.font = _make_font(8, bold=True, color=_C_INDIGO_TEXT)
        else:
            ds_cell.fill = _make_fill(_C_SECONDARY_SOFT)
            ds_cell.font = _make_font(8, bold=True, color="075985")

        # Warna awal badge Status & ABC (tetap diperkuat conditional formatting)
        st_fill, st_font = _status_style(item["stock_status"])
        st_cell = ws.cell(row=r, column=15)
        st_cell.fill = st_fill
        st_cell.font = st_font

        abc_cell = ws.cell(row=r, column=20)
        if item["abc_class"] == "A":
            abc_cell.fill = _make_fill(_C_INFO_BG)
            abc_cell.font = _make_font(9, bold=True, color=_C_INFO_FG)
        elif item["abc_class"] == "B":
            abc_cell.fill = _make_fill(_C_SURFACE)
            abc_cell.font = _make_font(9, bold=True, color=_C_INK)
        else:
            abc_cell.font = _make_font(9, bold=False, color=_C_MUTED)

        if item["gap_to_min"] < 0:
            ws.cell(row=r, column=17).font = _make_font(9, bold=True, color=_C_ERR_FG)

        max_text = max(
            len(str(item.get("brand_or_name") or "")),
            len(str(item.get("base_name") or "")),
            len(str(item.get("recommended_action") or "")),
        )
        ws.row_dimensions[r].height = 24 if max_text > 32 else 20

    # AutoFilter & Freeze Panes
    ws.auto_filter.ref = f"A{DATA_HEADER_ROW}:{end_ltr}{last_row}"
    ws.freeze_panes = f"A{DATA_START_ROW}"

    # Conditional formatting dinamis (aktif jika user mengubah stok di Excel!)
    st_rng = f"O{DATA_START_ROW}:O{last_row}"
    ws.conditional_formatting.add(
        st_rng,
        CellIsRule(operator="equal", formula=['"TERSEDIA"'], fill=_make_fill(_C_OK_BG), font=_make_font(9, bold=True, color=_C_OK_FG)),
    )
    ws.conditional_formatting.add(
        st_rng,
        CellIsRule(operator="equal", formula=['"MENIPIS"'], fill=_make_fill(_C_WARN_BG), font=_make_font(9, bold=True, color=_C_WARN_FG)),
    )
    ws.conditional_formatting.add(
        st_rng,
        CellIsRule(operator="equal", formula=['"HABIS"'], fill=_make_fill(_C_ERR_BG), font=_make_font(9, bold=True, color=_C_ERR_FG)),
    )
    ws.conditional_formatting.add(
        f"Q{DATA_START_ROW}:Q{last_row}",
        CellIsRule(operator="lessThan", formula=["0"], font=_make_font(9, bold=True, color=_C_ERR_FG)),
    )
    ws.conditional_formatting.add(
        f"P{DATA_START_ROW}:P{last_row}",
        DataBarRule(start_type="num", start_value=0, end_type="max", color="93C5FD"),
    )

    _configure_print(ws, landscape=True, fit_to_height=0, repeat_rows="1:4", show_gridlines=True)
    return last_row


def _write_category_sheet(
    ws: Worksheet,
    analysis: dict[str, Any],
    *,
    last_data_row: int,
    generated_at: str,
    filter_label: str,
) -> int:
    """Bangun Sheet 'Analisa Kategori' lengkap dengan formula SUMIF/COUNTIFS, grafik, & Top Merk."""
    ws.sheet_properties.tabColor = "0EA5E9"
    categories: list[dict[str, Any]] = analysis["categories"]
    top_bases: list[dict[str, Any]] = analysis["top_base_products"]
    has_data = last_data_row >= DATA_START_ROW
    last_col = 18  # A..R

    _add_banner(
        ws,
        last_col=last_col,
        title="ANALISA PER KATEGORI & PRODUK DASAR — STATIONERYIQ",
        subtitle=(
            f"Toko Anugerah · Dibuat: {generated_at} · Cakupan: {filter_label} · "
            "Seluruh angka ditarik langsung dengan formula Excel dari sheet 'Data Inventory'."
        ),
        title_bg=_C_NAVY,
        sub_bg="0284C7",
    )

    col_specs = [
        ("No.", 6, "center"),
        ("Kategori", 20, "left"),
        ("Tipe", 12, "center"),
        ("SKU", 8, "right"),
        ("Total Unit", 12, "right"),
        ("Toko", 10, "right"),
        ("Gudang", 10, "right"),
        ("Rumah", 10, "right"),
        ("% Unit", 9, "right"),
        ("Nilai Stok (Rp)", 19, "right"),
        ("% Nilai", 9, "right"),
        ("Rata-rata Harga", 16, "right"),
        ("Tersedia", 9, "right"),
        ("Menipis", 9, "right"),
        ("Habis", 8, "right"),
        ("% Kritis", 10, "right"),
        ("Est. Biaya Restock", 19, "right"),
        ("Status", 12, "center"),
    ]
    ws.row_dimensions[4].height = 10
    for idx, (title, width, align_h) in enumerate(col_specs, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = width
        cell = ws.cell(row=5, column=idx, value=title)
        cell.font = _make_font(9, bold=True, color=_C_WHITE)
        cell.fill = _make_fill(_C_NAVY)
        cell.alignment = _make_align(align_h, "center", wrap=True)
        cell.border = _HEADER_BORDER
    ws.row_dimensions[5].height = 28

    if not categories or not has_data:
        ws.merge_cells("A6:R6")
        c = ws["A6"]
        c.value = "Belum ada kategori untuk dianalisa pada filter aktif ini."
        c.font = _make_font(10, italic=True, color=_C_MUTED)
        c.alignment = _make_align("center", "center")
        c.fill = _make_fill(_C_ZEBRA)
        ws.row_dimensions[6].height = 28
        _configure_print(ws, landscape=True, fit_to_height=0, show_gridlines=True)
        return 5

    cat_start = 6
    cat_end = cat_start + len(categories) - 1
    tot_row = cat_end + 1
    ds_ref = f"'{DATA_SHEET}'"
    r_cat = f"{ds_ref}!$D${DATA_START_ROW}:$D${last_data_row}"
    r_price = f"{ds_ref}!$I${DATA_START_ROW}:$I${last_data_row}"
    r_store = f"{ds_ref}!$J${DATA_START_ROW}:$J${last_data_row}"
    r_inv = f"{ds_ref}!$K${DATA_START_ROW}:$K${last_data_row}"
    r_home = f"{ds_ref}!$L${DATA_START_ROW}:$L${last_data_row}"
    r_tot = f"{ds_ref}!$M${DATA_START_ROW}:$M${last_data_row}"
    r_stat = f"{ds_ref}!$O${DATA_START_ROW}:$O${last_data_row}"
    r_val = f"{ds_ref}!$P${DATA_START_ROW}:$P${last_data_row}"
    r_rcost = f"{ds_ref}!$S${DATA_START_ROW}:$S${last_data_row}"

    for i, cat_info in enumerate(categories):
        r = cat_start + i
        zebra = _make_fill(_C_ZEBRA) if i % 2 == 1 else _make_fill(_C_WHITE)
        vals: list[Any] = [
            i + 1,
            _sanitize_text(cat_info["category"]),
            cat_info["dataset_label"],
            f"=COUNTIF({r_cat},B{r})",
            f"=SUMIF({r_cat},B{r},{r_tot})",
            f"=SUMIF({r_cat},B{r},{r_store})",
            f"=SUMIF({r_cat},B{r},{r_inv})",
            f"=SUMIF({r_cat},B{r},{r_home})",
            f"=IF($E${tot_row}>0,E{r}/$E${tot_row},0)",
            f"=SUMIF({r_cat},B{r},{r_val})",
            f"=IF($J${tot_row}>0,J{r}/$J${tot_row},0)",
            f"=IFERROR(AVERAGEIF({r_cat},B{r},{r_price}),0)",
            f'=COUNTIFS({r_cat},B{r},{r_stat},"TERSEDIA")',
            f'=COUNTIFS({r_cat},B{r},{r_stat},"MENIPIS")',
            f'=COUNTIFS({r_cat},B{r},{r_stat},"HABIS")',
            f"=IF(D{r}>0,(N{r}+O{r})/D{r},0)",
            f"=SUMIF({r_cat},B{r},{r_rcost})",
            f'=IF(OR(O{r}>0,P{r}>=0.5),"Kritis",IF(N{r}>0,"Waspada","Sehat"))',
        ]
        for col_i, v in enumerate(vals, start=1):
            c = ws.cell(row=r, column=col_i, value=v)
            c.font = _make_font(9, bold=(col_i in {2, 10, 18}))
            c.fill = zebra
            c.border = _GRID_BORDER
            c.alignment = _make_align(col_specs[col_i - 1][2], "center")
            if col_i in {4, 5, 6, 7, 8, 13, 14, 15}:
                c.number_format = _FMT_INT
            elif col_i in {9, 11, 16}:
                c.number_format = _FMT_PCT
            elif col_i in {10, 12, 17}:
                c.number_format = _FMT_IDR

        hc = ws.cell(row=r, column=18)
        if cat_info["health"] == "Sehat":
            hc.fill = _make_fill(_C_OK_BG)
            hc.font = _make_font(9, bold=True, color=_C_OK_FG)
        elif cat_info["health"] == "Waspada":
            hc.fill = _make_fill(_C_WARN_BG)
            hc.font = _make_font(9, bold=True, color=_C_WARN_FG)
        else:
            hc.fill = _make_fill(_C_ERR_BG)
            hc.font = _make_font(9, bold=True, color=_C_ERR_FG)
        ws.row_dimensions[r].height = 20

    # Baris TOTAL / RATA-RATA
    tot_vals: list[Any] = [
        "",
        "TOTAL / RATA-RATA",
        f"{len(categories)} Kat.",
        f"=SUM(D{cat_start}:D{cat_end})",
        f"=SUM(E{cat_start}:E{cat_end})",
        f"=SUM(F{cat_start}:F{cat_end})",
        f"=SUM(G{cat_start}:G{cat_end})",
        f"=SUM(H{cat_start}:H{cat_end})",
        f"=SUM(I{cat_start}:I{cat_end})",
        f"=SUM(J{cat_start}:J{cat_end})",
        f"=SUM(K{cat_start}:K{cat_end})",
        f"=IFERROR(AVERAGE({r_price}),0)",
        f"=SUM(M{cat_start}:M{cat_end})",
        f"=SUM(N{cat_start}:N{cat_end})",
        f"=SUM(O{cat_start}:O{cat_end})",
        f"=IF(D{tot_row}>0,(N{tot_row}+O{tot_row})/D{tot_row},0)",
        f"=SUM(Q{cat_start}:Q{cat_end})",
        f'=IF(O{tot_row}>0,"Kritis",IF(N{tot_row}>0,"Waspada","Sehat"))',
    ]
    for col_i, v in enumerate(tot_vals, start=1):
        c = ws.cell(row=tot_row, column=col_i, value=v)
        c.font = _make_font(9, bold=True, color=_C_NAVY)
        c.fill = _make_fill(_C_PRIMARY_SOFT)
        c.border = _TOTAL_BORDER
        c.alignment = _make_align(col_specs[col_i - 1][2], "center")
        if col_i in {4, 5, 6, 7, 8, 13, 14, 15}:
            c.number_format = _FMT_INT
        elif col_i in {9, 11, 16}:
            c.number_format = _FMT_PCT
        elif col_i in {10, 12, 17}:
            c.number_format = _FMT_IDR
    ws.row_dimensions[tot_row].height = 24

    # Conditional formatting
    ws.conditional_formatting.add(
        f"K{cat_start}:K{cat_end}",
        DataBarRule(start_type="num", start_value=0, end_type="max", color="93C5FD"),
    )
    ws.conditional_formatting.add(
        f"P{cat_start}:P{cat_end}",
        ColorScaleRule(
            start_type="num",
            start_value=0,
            start_color="DCFCE7",
            mid_type="num",
            mid_value=0.35,
            mid_color="FEF3C7",
            end_type="num",
            end_value=0.8,
            end_color="FEE2E2",
        ),
    )

    # Dua grafik berdampingan (Top 10 Kategori)
    chart_top_end = min(cat_end, cat_start + 9)
    chart_anchor_row = tot_row + 2
    ws.row_dimensions[tot_row + 1].height = 12

    val_chart = BarChart()
    val_chart.type = "col"
    val_chart.title = "Top Kategori Berdasarkan Nilai Stok (Rp)"
    val_chart.y_axis.title = "Rupiah"
    val_chart.y_axis.number_format = '"Rp"#,##0'
    val_chart.legend = None
    val_data = Reference(ws, min_col=10, min_row=5, max_row=chart_top_end)
    val_cats = Reference(ws, min_col=2, min_row=cat_start, max_row=chart_top_end)
    val_chart.add_data(val_data, titles_from_data=True)
    val_chart.set_categories(val_cats)
    val_chart.series[0].graphicalProperties.solidFill = _C_PRIMARY
    val_chart.series[0].graphicalProperties.line.solidFill = _C_PRIMARY
    val_chart.width = 20.0
    val_chart.height = 9.0
    val_chart.x_axis.delete = False
    val_chart.y_axis.delete = False
    ws.add_chart(val_chart, f"A{chart_anchor_row}")

    stk_chart = BarChart()
    stk_chart.type = "col"
    stk_chart.grouping = "stacked"
    stk_chart.overlap = 100
    stk_chart.title = "Distribusi Unit Stok per Lokasi (Top 10)"
    stk_chart.y_axis.title = "Unit (pcs)"
    stk_data = Reference(ws, min_col=6, max_col=8, min_row=5, max_row=chart_top_end)
    stk_chart.add_data(stk_data, titles_from_data=True)
    stk_chart.set_categories(val_cats)
    for s_idx, hex_c in enumerate((_C_PRIMARY, _C_SECONDARY, _C_GRAY_ACCENT)):
        stk_chart.series[s_idx].graphicalProperties.solidFill = hex_c
        stk_chart.series[s_idx].graphicalProperties.line.solidFill = hex_c
    stk_chart.legend.position = "b"
    stk_chart.x_axis.delete = False
    stk_chart.y_axis.delete = False
    stk_chart.width = 16.8
    stk_chart.height = 9.0
    ws.add_chart(stk_chart, f"K{chart_anchor_row}")

    # Tabel Top 15 Produk Dasar / Merk
    base_sec_row = chart_anchor_row + 19
    _add_section_header(ws, base_sec_row, 1, 12, "TOP 15 PRODUK DASAR / MERK (BERDASARKAN NILAI MODAL STOK)")
    base_hdr = base_sec_row + 1
    base_cols = [
        (1, 1, "No.", "center"),
        (2, 4, "Produk Dasar / Merk", "left"),
        (5, 6, "Kategori", "left"),
        (7, 7, "Tipe", "center"),
        (8, 8, "Varian", "right"),
        (9, 9, "Total Unit", "right"),
        (10, 10, "Nilai Stok (Rp)", "right"),
        (11, 11, "% Total", "right"),
        (12, 12, "SKU Kritis", "right"),
    ]
    for c_s, c_e, label, align_h in base_cols:
        if c_s != c_e:
            ws.merge_cells(f"{get_column_letter(c_s)}{base_hdr}:{get_column_letter(c_e)}{base_hdr}")
        cell = ws.cell(row=base_hdr, column=c_s, value=label)
        cell.font = _make_font(9, bold=True, color=_C_WHITE)
        cell.alignment = _make_align(align_h, "center")
        _style_range(ws, c_s, base_hdr, c_e, base_hdr, fill=_make_fill(_C_INK), border=_HEADER_BORDER)
    ws.row_dimensions[base_hdr].height = 24

    total_val = analysis["totals"]["value"]
    for idx, b in enumerate(top_bases):
        r = base_hdr + 1 + idx
        zebra = _make_fill(_C_ZEBRA) if idx % 2 == 1 else _make_fill(_C_WHITE)
        share = (b["stock_value"] / total_val) if total_val > 0 else 0.0
        entries = [
            (1, 1, idx + 1, "center", _FMT_INT),
            (2, 4, _sanitize_text(b["base_name"]), "left", None),
            (5, 6, _sanitize_text(b["category"]), "left", None),
            (7, 7, b["dataset_type"], "center", None),
            (8, 8, b["sku_count"], "right", _FMT_INT),
            (9, 9, b["total_stock"], "right", _FMT_INT),
            (10, 10, round(b["stock_value"], 2), "right", _FMT_IDR),
            (11, 11, share, "right", _FMT_PCT),
            (12, 12, b["critical_count"], "right", _FMT_INT),
        ]
        for c_s, c_e, val, align_h, nfmt in entries:
            if c_s != c_e:
                ws.merge_cells(f"{get_column_letter(c_s)}{r}:{get_column_letter(c_e)}{r}")
            cc = ws.cell(row=r, column=c_s, value=val)
            cc.font = _make_font(9, bold=(c_s == 10))
            cc.alignment = _make_align(align_h, "center", wrap=(c_s == 2))
            if nfmt:
                cc.number_format = nfmt
            _style_range(ws, c_s, r, c_e, r, fill=zebra, border=_GRID_BORDER)
        if b["critical_count"] > 0:
            ws.cell(row=r, column=12).font = _make_font(9, bold=True, color=_C_ERR_FG)
        ws.row_dimensions[r].height = 20

    ws.freeze_panes = "A6"
    _configure_print(ws, landscape=True, fit_to_height=0, repeat_rows="1:5", show_gridlines=True)
    return cat_end


def _write_restock_sheet(
    ws: Worksheet,
    analysis: dict[str, Any],
    *,
    generated_at: str,
    filter_label: str,
) -> None:
    """Bangun Sheet 'Prioritas Restock' siap pakai untuk daftar belanja / PO supplier."""
    ws.sheet_properties.tabColor = "E11D48"
    items: list[dict[str, Any]] = analysis["restock_items"]
    last_col = 16  # A..P

    _add_banner(
        ws,
        last_col=last_col,
        title="DAFTAR PRIORITAS RESTOCK & ESTIMASI BELANJA — STATIONERYIQ",
        subtitle=(
            f"Toko Anugerah · Dibuat: {generated_at} · Cakupan: {filter_label} · "
            "Diurutkan: P1 Mendesak (Habis) → P2 Tinggi (Menipis & Pajangan Kosong) → P3 Waspada. "
            "Asumsi target aman = 2× batas minimum (atau 10 pcs jika min_stock = 0)."
        ),
        title_bg="881337",
        sub_bg=_C_ERR_ACCENT,
    )

    col_specs = [
        ("Prioritas", 15, "center"),
        ("SKU", 15, "center"),
        ("Tipe", 11, "center"),
        ("Kategori", 16, "left"),
        ("Merk / Nama Produk", 26, "left"),
        ("Varian / Ukuran", 18, "left"),
        ("Harga (Rp)", 15, "right"),
        ("Toko", 8, "right"),
        ("Gudang", 8, "right"),
        ("Rumah", 8, "right"),
        ("Total", 9, "right"),
        ("Min.", 8, "right"),
        ("Defisit", 9, "right"),
        ("Saran Order", 12, "right"),
        ("Est. Biaya (Rp)", 18, "right"),
        ("Rekomendasi Aksi", 30, "left"),
    ]
    for idx, (_, width, _) in enumerate(col_specs, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = width

    ws.row_dimensions[4].height = 10
    ws.row_dimensions[5].height = 18
    ws.row_dimensions[6].height = 28
    ws.row_dimensions[7].height = 16
    ws.row_dimensions[8].height = 10

    r_start = 10
    r_end = r_start + len(items) - 1
    p1_cnt = sum(1 for x in items if x["stock_status"] == "HABIS")
    p2_cnt = sum(1 for x in items if x["stock_status"] == "MENIPIS" and x["is_display_empty"])
    p3_cnt = sum(1 for x in items if x["stock_status"] == "MENIPIS" and not x["is_display_empty"])

    _add_kpi_card(
        ws,
        row_top=5,
        col_start=1,
        col_end=4,
        label="SKU PERLU RESTOCK",
        value=f"=COUNTA(B{r_start}:B{r_end})" if items else 0,
        sub_text=f"P1: {p1_cnt} · P2: {p2_cnt} · P3: {p3_cnt}",
        accent=_C_ERR_ACCENT,
        num_fmt='#,##0" SKU"',
    )
    _add_kpi_card(
        ws,
        row_top=5,
        col_start=5,
        col_end=8,
        label="P1 MENDESAK (HABIS)",
        value=f'=COUNTIF(A{r_start}:A{r_end},"P1 - Mendesak")' if items else 0,
        sub_text="Stok total = 0 pcs, segera pesan",
        accent="BE123C",
        num_fmt='#,##0" SKU"',
        value_color=_C_ERR_FG if p1_cnt > 0 else _C_OK_FG,
    )
    _add_kpi_card(
        ws,
        row_top=5,
        col_start=9,
        col_end=12,
        label="TOTAL UNIT SARAN ORDER",
        value=f"=SUM(N{r_start}:N{r_end})" if items else 0,
        sub_text="Target aman = 2× min_stock",
        accent=_C_WARN_ACCENT,
        num_fmt='#,##0" pcs"',
    )
    _add_kpi_card(
        ws,
        row_top=5,
        col_start=13,
        col_end=16,
        label="EST. ANGGARAN BELANJA",
        value=f"=SUM(O{r_start}:O{r_end})" if items else 0,
        sub_text="Berdasarkan harga jual katalog",
        accent=_C_PRIMARY,
        num_fmt=_FMT_IDR,
    )

    for idx, (title, _, align_h) in enumerate(col_specs, start=1):
        c = ws.cell(row=9, column=idx, value=title)
        c.font = _make_font(9, bold=True, color=_C_WHITE)
        c.fill = _make_fill(_C_NAVY)
        c.alignment = _make_align(align_h, "center", wrap=True)
        c.border = _HEADER_BORDER
    ws.row_dimensions[9].height = 28

    if not items:
        ws.merge_cells("A10:P10")
        c = ws["A10"]
        c.value = "Seluruh inventaris dalam kondisi aman (TERSEDIA) — tidak ada item yang perlu di-restock saat ini."
        c.font = _make_font(11, bold=True, color=_C_OK_FG)
        c.fill = _make_fill(_C_OK_BG)
        c.alignment = _make_align("center", "center")
        _style_range(ws, 1, 10, 16, 10, fill=_make_fill(_C_OK_BG), border=_GRID_BORDER)
        ws.row_dimensions[10].height = 34
        _configure_print(ws, landscape=True, fit_to_height=1, show_gridlines=False)
        return

    for idx, item in enumerate(items):
        r = r_start + idx
        zebra = _make_fill(_C_ZEBRA) if idx % 2 == 1 else _make_fill(_C_WHITE)
        if item["stock_status"] == "HABIS":
            prio = "P1 - Mendesak"
            p_bg, p_fg = _C_ERR_BG, _C_ERR_FG
        elif item["is_display_empty"]:
            prio = "P2 - Tinggi"
            p_bg, p_fg = "FFEDD5", "9A3412"
        else:
            prio = "P3 - Waspada"
            p_bg, p_fg = _C_WARN_BG, _C_WARN_FG

        vals: list[Any] = [
            prio,
            _sanitize_text(item.get("variant_id") or ""),
            item["dataset_type"],
            _sanitize_text(item["category"]),
            _sanitize_text(item.get("brand_or_name") or ""),
            _sanitize_text(item.get("variant_value") or ""),
            round(float(item["price"]), 2),
            int(item["stock_store"]),
            int(item["stock_inv"]),
            int(item["stock_home"]),
            f"=SUM(H{r}:J{r})",
            int(item["min_stock"]),
            f"=MAX(0,L{r}-K{r})",
            f"=MAX(0,IF(L{r}>0,L{r}*2,10)-K{r})",
            f"=G{r}*N{r}",
            _sanitize_text(item["recommended_action"]),
        ]
        for col_i, val in enumerate(vals, start=1):
            c = ws.cell(row=r, column=col_i, value=val)
            c.font = _make_font(9, bold=(col_i in {1, 2, 11, 14, 15}))
            c.fill = zebra
            c.border = _GRID_BORDER
            c.alignment = _make_align(col_specs[col_i - 1][2], "center", wrap=(col_i in {5, 6, 16}))
            if col_i in {7, 15}:
                c.number_format = _FMT_IDR
            elif col_i in {8, 9, 10, 11, 12, 13, 14}:
                c.number_format = _FMT_INT

        pc = ws.cell(row=r, column=1)
        pc.fill = _make_fill(p_bg)
        pc.font = _make_font(9, bold=True, color=p_fg)
        if item["price"] <= 0:
            ws.cell(row=r, column=15).font = _make_font(9, italic=True, color=_C_MUTED)
        ws.row_dimensions[r].height = 22

    # Baris total di bawah
    tot_r = r_end + 1
    ws.merge_cells(f"A{tot_r}:J{tot_r}")
    ws.cell(row=tot_r, column=1, value="TOTAL KEBUTUHAN RESTOCK").alignment = _make_align("right", "center")
    ws.cell(row=tot_r, column=11, value=f"=SUM(K{r_start}:K{r_end})").number_format = _FMT_INT
    ws.cell(row=tot_r, column=12, value=f"=SUM(L{r_start}:L{r_end})").number_format = _FMT_INT
    ws.cell(row=tot_r, column=13, value=f"=SUM(M{r_start}:M{r_end})").number_format = _FMT_INT
    ws.cell(row=tot_r, column=14, value=f"=SUM(N{r_start}:N{r_end})").number_format = _FMT_INT
    ws.cell(row=tot_r, column=15, value=f"=SUM(O{r_start}:O{r_end})").number_format = _FMT_IDR
    ws.cell(row=tot_r, column=16, value="Catatan: jika harga Rp0, isi harga dulu.").alignment = _make_align("left", "center")
    for c_i in range(1, 17):
        cc = ws.cell(row=tot_r, column=c_i)
        cc.fill = _make_fill(_C_PRIMARY_SOFT)
        cc.border = _TOTAL_BORDER
        cc.font = _make_font(9, bold=True, color=_C_NAVY)
        if c_i in {11, 12, 13, 14, 15}:
            cc.alignment = _make_align("right", "center")
    ws.row_dimensions[tot_r].height = 24

    ws.auto_filter.ref = f"A9:P{r_end}"
    ws.freeze_panes = "A10"
    _configure_print(ws, landscape=True, fit_to_height=0, repeat_rows="1:9", show_gridlines=True)


def _write_abc_sheet(
    ws: Worksheet,
    analysis: dict[str, Any],
    *,
    last_data_row: int,
    generated_at: str,
    filter_label: str,
) -> None:
    """Bangun Sheet 'Analisa Produk & ABC': Pareto ABC, Pajangan Kosong, Top SKU, & Audit Kualitas Data."""
    ws.sheet_properties.tabColor = _C_PURPLE_ACCENT
    last_col = 10  # A..J
    col_widths = [10, 15, 17, 28, 12, 12, 16, 18, 12, 28]
    for idx, w in enumerate(col_widths, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = w

    _add_banner(
        ws,
        last_col=last_col,
        title="ANALISA PARETO (ABC), REBALANCING & AUDIT DATA — STATIONERYIQ",
        subtitle=(
            f"Toko Anugerah · Dibuat: {generated_at} · Cakupan: {filter_label} · "
            "Membantu memfokuskan modal pada SKU bernilai tertinggi & merapikan anomali stok."
        ),
        title_bg="4C1D95",
        sub_bg=_C_PURPLE_ACCENT,
    )

    ws.row_dimensions[4].height = 10
    _add_section_header(ws, 5, 1, last_col, "1. KLASIFIKASI ABC (PARETO NILAI INVENTARIS)")
    abc_hdrs = [
        ("Kelas", "center"),
        ("Rentang Nilai", "center"),
        ("Jumlah SKU", "right"),
        ("Strategi Pengelolaan", "left"),
        ("% SKU", "right"),
        ("Total Unit", "right"),
        ("Nilai Stok (Rp)", "right"),
        ("% Nilai", "right"),
        ("Prioritas", "center"),
        ("Fokus Operasional", "left"),
    ]
    for col_i, (label, align_h) in enumerate(abc_hdrs, start=1):
        c = ws.cell(row=6, column=col_i, value=label)
        c.font = _make_font(9, bold=True, color=_C_WHITE)
        c.fill = _make_fill(_C_NAVY)
        c.alignment = _make_align(align_h, "center", wrap=True)
        c.border = _HEADER_BORDER
    ws.row_dimensions[6].height = 24

    has_data = last_data_row >= DATA_START_ROW
    ds_ref = f"'{DATA_SHEET}'"
    r_abc = f"{ds_ref}!$T${DATA_START_ROW}:$T${last_data_row}"
    r_tot = f"{ds_ref}!$M${DATA_START_ROW}:$M${last_data_row}"
    r_val = f"{ds_ref}!$P${DATA_START_ROW}:$P${last_data_row}"

    abc_meta = [
        ("A", "0% – 80%", "Kontrol ketat & cegah stockout", "Tinggi", "Cek fisik mingguan, stok pengaman", _C_INFO_BG, _C_INFO_FG),
        ("B", "80% – 95%", "Pengawasan sedang & berkala", "Menengah", "Cek dua mingguan / bulanan", _C_SURFACE, _C_INK),
        ("C", "95% – 100%", "Pengadaan efisien / massal", "Normal", "Order gabungan saat menipis", _C_ZEBRA, _C_MUTED),
        ("-", "Nilai Rp0", "Stok habis atau harga kosong", "Periksa", "Cek harga / restock bila masih dijual", _C_WARN_BG, _C_WARN_FG),
    ]
    for i, (cls_key, rng_lbl, strat, prio, focus, bg, fg) in enumerate(abc_meta):
        r = 7 + i
        vals: list[Any] = [
            f"Kelas {cls_key}" if cls_key != "-" else "Non-ABC (-)",
            rng_lbl,
            f'=COUNTIF({r_abc},"{cls_key}")' if has_data else 0,
            strat,
            f"=IF($C$11>0,C{r}/$C$11,0)",
            f'=SUMIF({r_abc},"{cls_key}",{r_tot})' if has_data else 0,
            f'=SUMIF({r_abc},"{cls_key}",{r_val})' if has_data else 0,
            f"=IF($G$11>0,G{r}/$G$11,0)",
            prio,
            focus,
        ]
        for col_i, val in enumerate(vals, start=1):
            c = ws.cell(row=r, column=col_i, value=val)
            c.font = _make_font(9, bold=(col_i == 1), color=(fg if col_i == 1 else _C_INK))
            c.fill = _make_fill(bg) if col_i == 1 else (_make_fill(_C_ZEBRA) if i % 2 == 1 else _make_fill(_C_WHITE))
            c.border = _GRID_BORDER
            c.alignment = _make_align(abc_hdrs[col_i - 1][1], "center", wrap=(col_i in {4, 10}))
            if col_i in {3, 6}:
                c.number_format = _FMT_INT
            elif col_i in {5, 8}:
                c.number_format = _FMT_PCT
            elif col_i == 7:
                c.number_format = _FMT_IDR
        ws.row_dimensions[r].height = 22

    # Total ABC
    ws.cell(row=11, column=1, value="TOTAL")
    ws.cell(row=11, column=2, value="Seluruh SKU")
    ws.cell(row=11, column=3, value="=SUM(C7:C10)").number_format = _FMT_INT
    ws.cell(row=11, column=4, value="100% katalog terpetakan")
    ws.cell(row=11, column=5, value="=SUM(E7:E10)").number_format = _FMT_PCT
    ws.cell(row=11, column=6, value="=SUM(F7:F10)").number_format = _FMT_INT
    ws.cell(row=11, column=7, value="=SUM(G7:G10)").number_format = _FMT_IDR
    ws.cell(row=11, column=8, value="=SUM(H7:H10)").number_format = _FMT_PCT
    ws.cell(row=11, column=9, value="—")
    ws.cell(row=11, column=10, value="Fokus utama selalu pada Kelas A")
    for col_i in range(1, last_col + 1):
        cc = ws.cell(row=11, column=col_i)
        cc.font = _make_font(9, bold=True, color=_C_NAVY)
        cc.fill = _make_fill(_C_PRIMARY_SOFT)
        cc.border = _TOTAL_BORDER
        cc.alignment = _make_align(abc_hdrs[col_i - 1][1], "center")
    ws.row_dimensions[11].height = 23

    # Grafik Distribusi ABC
    cur_row = 13
    if has_data:
        ws.row_dimensions[12].height = 10
        abc_chart = BarChart()
        abc_chart.type = "col"
        abc_chart.grouping = "clustered"
        abc_chart.title = "Perbandingan Proporsi SKU vs Nilai Stok per Kelas ABC"
        abc_chart.y_axis.number_format = "0%"
        cats = Reference(ws, min_col=1, min_row=7, max_row=10)
        s_sku = Reference(ws, min_col=5, min_row=6, max_row=10)
        s_val = Reference(ws, min_col=8, min_row=6, max_row=10)
        abc_chart.add_data(s_sku, titles_from_data=True)
        abc_chart.add_data(s_val, titles_from_data=True)
        abc_chart.set_categories(cats)
        abc_chart.series[0].graphicalProperties.solidFill = _C_SECONDARY
        abc_chart.series[1].graphicalProperties.solidFill = _C_PURPLE_ACCENT
        abc_chart.legend.position = "b"
        abc_chart.x_axis.delete = False
        abc_chart.y_axis.delete = False
        abc_chart.width = 21.0
        abc_chart.height = 8.2
        for rr in range(13, 30):
            ws.row_dimensions[rr].height = 17
        ws.add_chart(abc_chart, "B13")
        cur_row = 30

    # Bagian 2: Peluang Rebalancing (Toko = 0, Ada di Gudang/Rumah)
    _add_section_header(
        ws,
        cur_row,
        1,
        last_col,
        "2. PELUANG MUTASI INTERNAL — PAJANGAN TOKO KOSONG (ADA DI GUDANG / RUMAH)",
    )
    reb_hdr = cur_row + 1
    reb_cols = [
        ("No.", "center"),
        ("SKU", "center"),
        ("Kategori", "left"),
        ("Produk & Varian", "left"),
        ("Gudang", "right"),
        ("Rumah", "right"),
        ("Harga (Rp)", "right"),
        ("Saran Pindah", "right"),
        ("Status", "center"),
        ("Tindakan", "left"),
    ]
    for col_i, (lbl, align_h) in enumerate(reb_cols, start=1):
        c = ws.cell(row=reb_hdr, column=col_i, value=lbl)
        c.font = _make_font(9, bold=True, color=_C_WHITE)
        c.fill = _make_fill(_C_INK)
        c.alignment = _make_align(align_h, "center")
        c.border = _HEADER_BORDER
    ws.row_dimensions[reb_hdr].height = 24

    disp_items: list[dict[str, Any]] = analysis["display_empty"][:20]
    cur_row = reb_hdr + 1
    if not disp_items:
        ws.merge_cells(f"A{cur_row}:J{cur_row}")
        c = ws.cell(row=cur_row, column=1, value="Bagus! Tidak ada SKU yang kosong di toko namun tersimpan di gudang/rumah.")
        c.font = _make_font(9, italic=True, color=_C_OK_FG)
        c.fill = _make_fill(_C_OK_BG)
        c.alignment = _make_align("center", "center")
        _style_range(ws, 1, cur_row, last_col, cur_row, fill=_make_fill(_C_OK_BG), border=_GRID_BORDER)
        ws.row_dimensions[cur_row].height = 22
        cur_row += 1
    else:
        for idx, item in enumerate(disp_items):
            zebra = _make_fill(_C_ZEBRA) if idx % 2 == 1 else _make_fill(_C_WHITE)
            move_qty = min(item["backup_stock"], max(1, item["min_stock"] or 5))
            vals = [
                idx + 1,
                _sanitize_text(item.get("variant_id") or ""),
                _sanitize_text(item["category"]),
                _sanitize_text(_display_product_name(item)),
                item["stock_inv"],
                item["stock_home"],
                round(float(item["price"]), 2),
                move_qty,
                item["stock_status"],
                f"Pindahkan {move_qty} pcs ke display toko",
            ]
            for col_i, val in enumerate(vals, start=1):
                c = ws.cell(row=cur_row, column=col_i, value=val)
                c.font = _make_font(9, bold=(col_i in {2, 8}))
                c.fill = zebra
                c.border = _GRID_BORDER
                c.alignment = _make_align(reb_cols[col_i - 1][1], "center", wrap=(col_i in {4, 10}))
                if col_i in {1, 5, 6, 8}:
                    c.number_format = _FMT_INT
                elif col_i == 7:
                    c.number_format = _FMT_IDR
            st_f, st_fn = _status_style(item["stock_status"])
            ws.cell(row=cur_row, column=9).fill = st_f
            ws.cell(row=cur_row, column=9).font = st_fn
            ws.row_dimensions[cur_row].height = 20
            cur_row += 1

    # Bagian 3: Top 15 SKU Nilai Stok Tertinggi
    cur_row += 1
    _add_section_header(ws, cur_row, 1, last_col, "3. TOP 15 SKU DENGAN NILAI MODAL STOK TERTINGGI")
    top_hdr = cur_row + 1
    top_cols = [
        ("Rank", "center"),
        ("SKU", "center"),
        ("Kategori", "left"),
        ("Produk & Varian", "left"),
        ("Total Stok", "right"),
        ("Kelas ABC", "center"),
        ("Harga (Rp)", "right"),
        ("Nilai Stok (Rp)", "right"),
        ("% Kumulatif", "right"),
        ("Status & Catatan", "left"),
    ]
    for col_i, (lbl, align_h) in enumerate(top_cols, start=1):
        c = ws.cell(row=top_hdr, column=col_i, value=lbl)
        c.font = _make_font(9, bold=True, color=_C_WHITE)
        c.fill = _make_fill(_C_INK)
        c.alignment = _make_align(align_h, "center")
        c.border = _HEADER_BORDER
    ws.row_dimensions[top_hdr].height = 24

    top_skus = [x for x in analysis["by_value"] if x["stock_value"] > 0][:15]
    cur_row = top_hdr + 1
    if not top_skus:
        ws.merge_cells(f"A{cur_row}:J{cur_row}")
        c = ws.cell(row=cur_row, column=1, value="Belum ada SKU dengan nilai stok > Rp0.")
        c.font = _make_font(9, italic=True, color=_C_MUTED)
        c.alignment = _make_align("center", "center")
        _style_range(ws, 1, cur_row, last_col, cur_row, fill=_make_fill(_C_ZEBRA), border=_GRID_BORDER)
        ws.row_dimensions[cur_row].height = 22
        cur_row += 1
    else:
        for idx, item in enumerate(top_skus):
            zebra = _make_fill(_C_ZEBRA) if idx % 2 == 1 else _make_fill(_C_WHITE)
            vals = [
                idx + 1,
                _sanitize_text(item.get("variant_id") or ""),
                _sanitize_text(item["category"]),
                _sanitize_text(_display_product_name(item)),
                item["total_stock"],
                item["abc_class"],
                round(float(item["price"]), 2),
                round(float(item["stock_value"]), 2),
                item["cum_value_share"],
                f"{item['stock_status']} — {item['recommended_action']}",
            ]
            for col_i, val in enumerate(vals, start=1):
                c = ws.cell(row=cur_row, column=col_i, value=val)
                c.font = _make_font(9, bold=(col_i in {1, 6, 8}))
                c.fill = zebra
                c.border = _GRID_BORDER
                c.alignment = _make_align(top_cols[col_i - 1][1], "center", wrap=(col_i in {4, 10}))
                if col_i in {1, 5}:
                    c.number_format = _FMT_INT
                elif col_i in {7, 8}:
                    c.number_format = _FMT_IDR
                elif col_i == 9:
                    c.number_format = _FMT_PCT
            abc_c = ws.cell(row=cur_row, column=6)
            if item["abc_class"] == "A":
                abc_c.fill = _make_fill(_C_INFO_BG)
                abc_c.font = _make_font(9, bold=True, color=_C_INFO_FG)
            ws.row_dimensions[cur_row].height = 20
            cur_row += 1

    # Bagian 4: Audit Kualitas Data & Kandidat Overstock
    cur_row += 1
    _add_section_header(ws, cur_row, 1, last_col, "4. AUDIT KUALITAS DATA & KANDIDAT OVERSTOCK")
    qa_hdr = cur_row + 1
    qa_cols = [
        ("No.", "center"),
        ("SKU", "center"),
        ("Jenis Temuan", "center"),
        ("Produk & Varian", "left"),
        ("Total Stok", "right"),
        ("Min. Stok", "right"),
        ("Harga (Rp)", "right"),
        ("Nilai Stok (Rp)", "right"),
        ("Risiko", "center"),
        ("Saran Perbaikan", "left"),
    ]
    for col_i, (lbl, align_h) in enumerate(qa_cols, start=1):
        c = ws.cell(row=qa_hdr, column=col_i, value=lbl)
        c.font = _make_font(9, bold=True, color=_C_WHITE)
        c.fill = _make_fill(_C_INK)
        c.alignment = _make_align(align_h, "center")
        c.border = _HEADER_BORDER
    ws.row_dimensions[qa_hdr].height = 24

    qa_rows: list[tuple[str, str, str, dict[str, Any], str]] = []
    for x in analysis["no_price_items"]:
        qa_rows.append(("Harga Rp0", "Tinggi", _C_ERR_BG, x, "Isi harga jual valid di menu Inventory"))
    for x in analysis["no_min_items"]:
        qa_rows.append(("Tanpa Min. Stok", "Sedang", _C_WARN_BG, x, "Tentukan min_stock agar alert otomatis aktif"))
    for x in analysis["overstock_items"]:
        qa_rows.append(("Overstock", "Evaluasi", _C_INFO_BG, x, "Stok ≥5× min_stock; cek promo/bundling"))

    cur_row = qa_hdr + 1
    if not qa_rows:
        ws.merge_cells(f"A{cur_row}:J{cur_row}")
        c = ws.cell(row=cur_row, column=1, value="Audit bersih! Seluruh SKU memiliki harga, batas min_stock, dan proporsi stok wajar.")
        c.font = _make_font(9, italic=True, color=_C_OK_FG)
        c.alignment = _make_align("center", "center")
        _style_range(ws, 1, cur_row, last_col, cur_row, fill=_make_fill(_C_OK_BG), border=_GRID_BORDER)
        ws.row_dimensions[cur_row].height = 22
    else:
        for idx, (tag, risk, bg, item, fix) in enumerate(qa_rows[:25]):
            zebra = _make_fill(_C_ZEBRA) if idx % 2 == 1 else _make_fill(_C_WHITE)
            vals = [
                idx + 1,
                _sanitize_text(item.get("variant_id") or ""),
                tag,
                _sanitize_text(_display_product_name(item)),
                item["total_stock"],
                item["min_stock"],
                round(float(item["price"]), 2),
                round(float(item["stock_value"]), 2),
                risk,
                fix,
            ]
            for col_i, val in enumerate(vals, start=1):
                c = ws.cell(row=cur_row, column=col_i, value=val)
                c.font = _make_font(9, bold=(col_i in {2, 3}))
                c.fill = _make_fill(bg) if col_i == 3 else zebra
                c.border = _GRID_BORDER
                c.alignment = _make_align(qa_cols[col_i - 1][1], "center", wrap=(col_i in {4, 10}))
                if col_i in {1, 5, 6}:
                    c.number_format = _FMT_INT
                elif col_i in {7, 8}:
                    c.number_format = _FMT_IDR
            ws.row_dimensions[cur_row].height = 20
            cur_row += 1

    ws.freeze_panes = "A4"
    _configure_print(ws, landscape=True, fit_to_height=0, repeat_rows="1:3", show_gridlines=True)


def _write_summary_sheet(
    ws: Worksheet,
    cat_ws: Worksheet,
    analysis: dict[str, Any],
    *,
    last_data_row: int,
    last_cat_row: int,
    generated_at: str,
    filter_label: str,
) -> None:
    """Bangun Sheet 1 'Ringkasan & Insight' — dashboard eksekutif dengan KPI, tabel, grafik & analisa."""
    ws.sheet_properties.tabColor = _C_PRIMARY
    t = analysis["totals"]
    has_data = last_data_row >= DATA_START_ROW
    last_col = 12  # A..L

    # Grid 12 kolom seimbang (total ~168 chars, pas cetak Landscape A4)
    widths = [15, 13, 12, 12, 13, 17, 13, 12, 11, 12, 12, 18]
    for idx, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = w

    _add_banner(
        ws,
        last_col=last_col,
        title="LAPORAN ANALISIS INVENTARIS — STATIONERYIQ",
        subtitle=(
            f"Toko Anugerah · ATK & Seragam Sekolah   |   Dibuat: {generated_at}   |   "
            f"Cakupan: {filter_label}"
        ),
        title_bg=_C_NAVY,
        sub_bg=_C_PRIMARY,
    )

    ws.row_dimensions[4].height = 10
    ws.row_dimensions[5].height = 18
    ws.row_dimensions[6].height = 30
    ws.row_dimensions[7].height = 18
    ws.row_dimensions[8].height = 8
    ws.row_dimensions[9].height = 18
    ws.row_dimensions[10].height = 30
    ws.row_dimensions[11].height = 18
    ws.row_dimensions[12].height = 12

    ds = f"'{DATA_SHEET}'"
    r_sku = f"{ds}!$A${DATA_START_ROW}:$A${last_data_row}"
    r_ds = f"{ds}!$C${DATA_START_ROW}:$C${last_data_row}"
    r_price = f"{ds}!$I${DATA_START_ROW}:$I${last_data_row}"
    r_store = f"{ds}!$J${DATA_START_ROW}:$J${last_data_row}"
    r_inv = f"{ds}!$K${DATA_START_ROW}:$K${last_data_row}"
    r_home = f"{ds}!$L${DATA_START_ROW}:$L${last_data_row}"
    r_tot = f"{ds}!$M${DATA_START_ROW}:$M${last_data_row}"
    r_stat = f"{ds}!$O${DATA_START_ROW}:$O${last_data_row}"
    r_val = f"{ds}!$P${DATA_START_ROW}:$P${last_data_row}"
    r_rcost = f"{ds}!$S${DATA_START_ROW}:$S${last_data_row}"

    avg_sku_val = (t["value"] / t["sku"]) if t["sku"] else 0.0

    # KPI Row 1
    _add_kpi_card(
        ws,
        row_top=5,
        col_start=1,
        col_end=3,
        label="TOTAL SKU / VARIAN",
        value=f"=COUNTA({r_sku})" if has_data else 0,
        sub_text=f"ATK: {t['atk_sku']}  ·  Seragam: {t['ser_sku']}",
        accent=_C_PRIMARY,
        num_fmt=_FMT_INT,
    )
    _add_kpi_card(
        ws,
        row_top=5,
        col_start=4,
        col_end=6,
        label="TOTAL UNIT STOK",
        value=f"=SUM({r_tot})" if has_data else 0,
        sub_text=f"Toko {_format_int(t['store_units'])} · Gudang {_format_int(t['inv_units'])} · Rumah {_format_int(t['home_units'])}",
        accent=_C_SECONDARY,
        num_fmt='#,##0" pcs"',
    )
    _add_kpi_card(
        ws,
        row_top=5,
        col_start=7,
        col_end=9,
        label="EST. NILAI INVENTARIS",
        value=f"=SUM({r_val})" if has_data else 0,
        sub_text=f"Rata-rata / SKU: {_format_rp(avg_sku_val)}",
        accent=_C_OK_ACCENT,
        num_fmt=_FMT_IDR,
        value_color=_C_OK_FG,
    )
    _add_kpi_card(
        ws,
        row_top=5,
        col_start=10,
        col_end=12,
        label="SKU PERLU RESTOCK",
        value=(f'=COUNTIF({r_stat},"HABIS")+COUNTIF({r_stat},"MENIPIS")' if has_data else 0),
        sub_text=f"Habis: {t['out']}  ·  Menipis: {t['warn']}",
        accent=_C_ERR_ACCENT,
        num_fmt='#,##0" SKU"',
        value_color=_C_ERR_FG if (t["out"] + t["warn"]) > 0 else _C_OK_FG,
    )

    # KPI Row 2
    _add_kpi_card(
        ws,
        row_top=9,
        col_start=1,
        col_end=3,
        label="TINGKAT KETERSEDIAAN",
        value=(f'=IF(COUNTA({r_sku})>0,COUNTIF({r_stat},"TERSEDIA")/COUNTA({r_sku}),0)' if has_data else 0),
        sub_text="Target sehat katalog ≥ 85%",
        accent="059669",
        num_fmt=_FMT_PCT,
    )
    _add_kpi_card(
        ws,
        row_top=9,
        col_start=4,
        col_end=6,
        label="EST. BIAYA RESTOCK",
        value=f"=SUM({r_rcost})" if has_data else 0,
        sub_text=f"Saran beli {_format_int(t['restock_qty'])} pcs (target 2× min.)",
        accent=_C_WARN_ACCENT,
        num_fmt=_FMT_IDR,
    )
    _add_kpi_card(
        ws,
        row_top=9,
        col_start=7,
        col_end=9,
        label="RASIO STOK DI TOKO",
        value=(f"=IF(SUM({r_tot})>0,SUM({r_store})/SUM({r_tot}),0)" if has_data else 0),
        sub_text="Siap jual langsung vs cadangan",
        accent="6366F1",
        num_fmt=_FMT_PCT,
    )
    _add_kpi_card(
        ws,
        row_top=9,
        col_start=10,
        col_end=12,
        label="PAJANGAN TOKO KOSONG",
        value=(f'=COUNTIFS({r_store},0,{r_tot},">0")' if has_data else 0),
        sub_text="Stok ada di Gudang/Rumah (siap pindah)",
        accent=_C_PURPLE_ACCENT,
        num_fmt='#,##0" SKU"',
    )

    # Section: Tabel Ringkas
    _add_section_header(ws, 13, 1, last_col, "RINGKASAN EKSEKUTIF, KATALOG & SEBARAN LOKASI")

    # Tabel A (A14:F18): Kesehatan Status Stok
    status_hdrs = [
        (1, 2, "Status Stok", "left"),
        (3, 3, "SKU", "right"),
        (4, 4, "% SKU", "right"),
        (5, 5, "Unit", "right"),
        (6, 6, "Nilai Stok (Rp)", "right"),
    ]
    for c_s, c_e, lbl, align_h in status_hdrs:
        if c_s != c_e:
            ws.merge_cells(f"{get_column_letter(c_s)}14:{get_column_letter(c_e)}14")
        cc = ws.cell(row=14, column=c_s, value=lbl)
        cc.font = _make_font(9, bold=True, color=_C_WHITE)
        cc.alignment = _make_align(align_h, "center")
        _style_range(ws, c_s, 14, c_e, 14, fill=_make_fill(_C_NAVY), border=_HEADER_BORDER)
    ws.row_dimensions[14].height = 24

    for idx, st_label in enumerate(("TERSEDIA", "MENIPIS", "HABIS")):
        r = 15 + idx
        st_fill, st_font = _status_style(st_label)
        ws.merge_cells(f"A{r}:B{r}")
        ws.cell(row=r, column=1, value=st_label)
        ws.cell(row=r, column=3, value=f'=COUNTIF({r_stat},"{st_label}")' if has_data else 0).number_format = _FMT_INT
        ws.cell(row=r, column=4, value=f"=IF($C$18>0,C{r}/$C$18,0)").number_format = _FMT_PCT
        ws.cell(row=r, column=5, value=f'=SUMIF({r_stat},"{st_label}",{r_tot})' if has_data else 0).number_format = _FMT_INT
        ws.cell(row=r, column=6, value=f'=SUMIF({r_stat},"{st_label}",{r_val})' if has_data else 0).number_format = _FMT_IDR
        _style_range(ws, 1, r, 2, r, fill=st_fill, border=_GRID_BORDER)
        ws.cell(row=r, column=1).font = st_font
        ws.cell(row=r, column=1).alignment = _make_align("center", "center")
        for col_i in (3, 4, 5, 6):
            cc = ws.cell(row=r, column=col_i)
            cc.font = _make_font(9, bold=(col_i == 6))
            cc.fill = _make_fill(_C_ZEBRA) if idx % 2 == 1 else _make_fill(_C_WHITE)
            cc.border = _GRID_BORDER
            cc.alignment = _make_align("right", "center")
        ws.row_dimensions[r].height = 21

    ws.merge_cells("A18:B18")
    ws.cell(row=18, column=1, value="TOTAL").alignment = _make_align("center", "center")
    ws.cell(row=18, column=3, value="=SUM(C15:C17)").number_format = _FMT_INT
    ws.cell(row=18, column=4, value="=SUM(D15:D17)").number_format = _FMT_PCT
    ws.cell(row=18, column=5, value="=SUM(E15:E17)").number_format = _FMT_INT
    ws.cell(row=18, column=6, value="=SUM(F15:F17)").number_format = _FMT_IDR
    for col_i in range(1, 7):
        cc = ws.cell(row=18, column=col_i)
        cc.font = _make_font(9, bold=True, color=_C_NAVY)
        cc.fill = _make_fill(_C_PRIMARY_SOFT)
        cc.border = _TOTAL_BORDER
        if col_i >= 3:
            cc.alignment = _make_align("right", "center")
    ws.row_dimensions[18].height = 23

    # Tabel B (G14:L18): Ringkasan per Tipe Katalog (ATK vs SERAGAM)
    cat_type_hdrs = [
        (7, "Tipe Katalog", "left"),
        (8, "SKU", "right"),
        (9, "Unit", "right"),
        (10, "Kritis", "right"),
        (11, "% Nilai", "right"),
        (12, "Nilai Stok (Rp)", "right"),
    ]
    for col_i, lbl, align_h in cat_type_hdrs:
        cc = ws.cell(row=14, column=col_i, value=lbl)
        cc.font = _make_font(9, bold=True, color=_C_WHITE)
        cc.fill = _make_fill(_C_NAVY)
        cc.alignment = _make_align(align_h, "center")
        cc.border = _HEADER_BORDER

    for idx, ds_label in enumerate(("ATK", "SERAGAM")):
        r = 15 + idx
        bg = _C_ZEBRA if idx % 2 == 1 else _C_WHITE
        ws.cell(row=r, column=7, value=ds_label)
        ws.cell(row=r, column=8, value=f'=COUNTIF({r_ds},"{ds_label}")' if has_data else 0).number_format = _FMT_INT
        ws.cell(row=r, column=9, value=f'=SUMIF({r_ds},"{ds_label}",{r_tot})' if has_data else 0).number_format = _FMT_INT
        ws.cell(
            row=r,
            column=10,
            value=(
                f'=COUNTIFS({r_ds},"{ds_label}",{r_stat},"HABIS")+COUNTIFS({r_ds},"{ds_label}",{r_stat},"MENIPIS")'
                if has_data
                else 0
            ),
        ).number_format = _FMT_INT
        ws.cell(row=r, column=11, value=f"=IF($L$17>0,L{r}/$L$17,0)").number_format = _FMT_PCT
        ws.cell(row=r, column=12, value=f'=SUMIF({r_ds},"{ds_label}",{r_val})' if has_data else 0).number_format = _FMT_IDR
        for col_i in range(7, 13):
            cc = ws.cell(row=r, column=col_i)
            cc.font = _make_font(9, bold=(col_i in {7, 12}))
            cc.fill = _make_fill(bg)
            cc.border = _GRID_BORDER
            cc.alignment = _make_align("left" if col_i == 7 else "right", "center")

    ws.cell(row=17, column=7, value="TOTAL")
    ws.cell(row=17, column=8, value="=SUM(H15:H16)").number_format = _FMT_INT
    ws.cell(row=17, column=9, value="=SUM(I15:I16)").number_format = _FMT_INT
    ws.cell(row=17, column=10, value="=SUM(J15:J16)").number_format = _FMT_INT
    ws.cell(row=17, column=11, value="=SUM(K15:K16)").number_format = _FMT_PCT
    ws.cell(row=17, column=12, value="=SUM(L15:L16)").number_format = _FMT_IDR
    for col_i in range(7, 13):
        cc = ws.cell(row=17, column=col_i)
        cc.font = _make_font(9, bold=True, color=_C_NAVY)
        cc.fill = _make_fill(_C_PRIMARY_SOFT)
        cc.border = _TOTAL_BORDER
        cc.alignment = _make_align("left" if col_i == 7 else "right", "center")

    ws.merge_cells("G18:L18")
    note_b = ws["G18"]
    note_b.value = "*Kritis = jumlah SKU berstatus HABIS + MENIPIS pada masing-masing tipe katalog."
    note_b.font = _make_font(8, italic=True, color=_C_MUTED)
    note_b.alignment = _make_align("left", "center", indent=1)
    _style_range(ws, 7, 18, 12, 18, fill=_make_fill(_C_ZEBRA), border=_GRID_BORDER)

    # Tabel C (A20:L24): Sebaran Stok per Lokasi
    ws.row_dimensions[19].height = 10
    loc_hdrs = [
        (1, 2, "Lokasi Penyimpanan", "left"),
        (3, 3, "Total Unit", "right"),
        (4, 4, "% Unit", "right"),
        (5, 6, "Estimasi Nilai (Rp)", "right"),
        (7, 7, "% Nilai", "right"),
        (8, 8, "SKU Ada", "right"),
        (9, 9, "SKU Kosong", "right"),
        (10, 12, "Peran Operasional", "left"),
    ]
    for c_s, c_e, lbl, align_h in loc_hdrs:
        if c_s != c_e:
            ws.merge_cells(f"{get_column_letter(c_s)}20:{get_column_letter(c_e)}20")
        cc = ws.cell(row=20, column=c_s, value=lbl)
        cc.font = _make_font(9, bold=True, color=_C_WHITE)
        cc.alignment = _make_align(align_h, "center")
        _style_range(ws, c_s, 20, c_e, 20, fill=_make_fill(_C_INK), border=_HEADER_BORDER)
    ws.row_dimensions[20].height = 24

    loc_rows = [
        ("Toko (Display Kasir)", r_store, "Stok siap jual langsung ke pelanggan"),
        ("Gudang (Inventory)", r_inv, "Cadangan utama pengisian ulang toko"),
        ("Rumah (Cadangan)", r_home, "Stok simpanan cadangan / musiman"),
    ]
    for idx, (loc_name, loc_rng, loc_note) in enumerate(loc_rows):
        r = 21 + idx
        bg = _make_fill(_C_ZEBRA) if idx % 2 == 1 else _make_fill(_C_WHITE)
        ws.merge_cells(f"A{r}:B{r}")
        ws.merge_cells(f"E{r}:F{r}")
        ws.merge_cells(f"J{r}:L{r}")
        ws.cell(row=r, column=1, value=loc_name).font = _make_font(9, bold=True)
        ws.cell(row=r, column=1).alignment = _make_align("left", "center", indent=1)
        ws.cell(row=r, column=3, value=f"=SUM({loc_rng})" if has_data else 0).number_format = _FMT_INT
        ws.cell(row=r, column=4, value=f"=IF($C$24>0,C{r}/$C$24,0)").number_format = _FMT_PCT
        ws.cell(row=r, column=5, value=f"=SUMPRODUCT({r_price},{loc_rng})" if has_data else 0).number_format = _FMT_IDR
        ws.cell(row=r, column=7, value=f"=IF($E$24>0,E{r}/$E$24,0)").number_format = _FMT_PCT
        ws.cell(row=r, column=8, value=f'=COUNTIF({loc_rng},">0")' if has_data else 0).number_format = _FMT_INT
        ws.cell(row=r, column=9, value=f"=COUNTIF({loc_rng},0)" if has_data else 0).number_format = _FMT_INT
        ws.cell(row=r, column=10, value=loc_note).font = _make_font(8.5, color=_C_MUTED)
        ws.cell(row=r, column=10).alignment = _make_align("left", "center", indent=1)
        _style_range(ws, 1, r, 12, r, fill=bg, border=_GRID_BORDER)
        for col_i in (3, 4, 5, 7, 8, 9):
            cc = ws.cell(row=r, column=col_i)
            cc.font = _make_font(9, bold=(col_i == 5))
            cc.alignment = _make_align("right", "center")
        ws.row_dimensions[r].height = 21

    ws.merge_cells("A24:B24")
    ws.merge_cells("E24:F24")
    ws.merge_cells("J24:L24")
    ws.cell(row=24, column=1, value="TOTAL SEMUA LOKASI").alignment = _make_align("left", "center", indent=1)
    ws.cell(row=24, column=3, value="=SUM(C21:C23)").number_format = _FMT_INT
    ws.cell(row=24, column=4, value="=SUM(D21:D23)").number_format = _FMT_PCT
    ws.cell(row=24, column=5, value="=SUM(E21:E23)").number_format = _FMT_IDR
    ws.cell(row=24, column=7, value="=SUM(G21:G23)").number_format = _FMT_PCT
    ws.cell(row=24, column=8, value="—")
    ws.cell(row=24, column=9, value="—")
    ws.cell(row=24, column=10, value="Seluruh unit & nilai konsisten dengan Data Inventory")
    _style_range(ws, 1, 24, 12, 24, fill=_make_fill(_C_PRIMARY_SOFT), border=_TOTAL_BORDER)
    for col_i in range(1, 13):
        cc = ws.cell(row=24, column=col_i)
        cc.font = _make_font(9, bold=True, color=_C_NAVY)
        if col_i in {3, 4, 5, 7}:
            cc.alignment = _make_align("right", "center")
        elif col_i in {8, 9}:
            cc.alignment = _make_align("center", "center")
        elif col_i == 10:
            cc.font = _make_font(8, italic=True, color=_C_MUTED)
            cc.alignment = _make_align("left", "center", indent=1)
    ws.row_dimensions[24].height = 23

    # Bagian Grafik
    ws.row_dimensions[25].height = 12
    _add_section_header(ws, 26, 1, last_col, "VISUALISASI DISTRIBUSI & KESEHATAN STOK")
    for rr in range(27, 43):
        ws.row_dimensions[rr].height = 18

    if has_data and last_cat_row >= 6:
        top_cat_end = min(last_cat_row, 15)  # Top 10 kategori agar grafik bersih
        loc_chart = BarChart()
        loc_chart.type = "col"
        loc_chart.grouping = "stacked"
        loc_chart.overlap = 100
        loc_chart.title = "Sebaran Unit Stok per Lokasi (Top 10 Kategori)"
        loc_chart.y_axis.title = "Unit (pcs)"
        data_ref = Reference(cat_ws, min_col=6, max_col=8, min_row=5, max_row=top_cat_end)
        cats_ref = Reference(cat_ws, min_col=2, min_row=6, max_row=top_cat_end)
        loc_chart.add_data(data_ref, titles_from_data=True)
        loc_chart.set_categories(cats_ref)
        for s_idx, hex_c in enumerate((_C_PRIMARY, _C_SECONDARY, _C_GRAY_ACCENT)):
            loc_chart.series[s_idx].graphicalProperties.solidFill = hex_c
            loc_chart.series[s_idx].graphicalProperties.line.solidFill = hex_c
        loc_chart.legend.position = "b"
        loc_chart.x_axis.delete = False
        loc_chart.y_axis.delete = False
        loc_chart.width = 16.8
        loc_chart.height = 9.0
        ws.add_chart(loc_chart, "A27")

        donut = DoughnutChart()
        donut.title = "Proporsi Kesehatan Stok (SKU)"
        donut.holeSize = 55
        d_data = Reference(ws, min_col=3, min_row=14, max_row=17)
        d_cats = Reference(ws, min_col=1, min_row=15, max_row=17)
        donut.add_data(d_data, titles_from_data=True)
        donut.set_categories(d_cats)
        donut.legend.position = "b"
        donut.dataLabels = DataLabelList()
        donut.dataLabels.showPercent = True
        donut.dataLabels.showVal = False
        donut.dataLabels.showCatName = False
        for pt_idx, hex_c in enumerate((_C_OK_ACCENT, _C_WARN_ACCENT, _C_ERR_ACCENT)):
            pt = DataPoint(idx=pt_idx)
            pt.graphicalProperties.solidFill = hex_c
            pt.graphicalProperties.line.solidFill = _C_WHITE
            donut.series[0].dPt.append(pt)
        donut.width = 11.8
        donut.height = 9.0
        ws.add_chart(donut, "H27")
    else:
        ws.merge_cells("A28:L30")
        c = ws["A28"]
        c.value = "Grafik otomatis tampil ketika terdapat data produk pada cakupan filter."
        c.font = _make_font(10, italic=True, color=_C_MUTED)
        c.alignment = _make_align("center", "center")
        _style_range(ws, 1, 28, 12, 30, fill=_make_fill(_C_ZEBRA), border=_GRID_BORDER)

    # Panel Insight Otomatis
    ws.row_dimensions[43].height = 12
    _add_section_header(ws, 44, 1, last_col, "INSIGHT UTAMA, ANALISA & REKOMENDASI OTOMATIS")
    cur_r = 45
    narrative_chars = sum(widths[3:])  # D..L width total
    for idx, (label, accent, text) in enumerate(analysis["insights"]):
        ws.merge_cells(f"A{cur_r}:C{cur_r}")
        ws.merge_cells(f"D{cur_r}:L{cur_r}")
        bg = _C_ZEBRA if idx % 2 == 1 else _C_WHITE
        c_lbl = ws.cell(row=cur_r, column=1, value=label)
        c_lbl.font = _make_font(9, bold=True, color=_C_NAVY)
        c_lbl.alignment = _make_align("left", "center", indent=1, wrap=True)
        c_txt = ws.cell(row=cur_r, column=4, value=_sanitize_text(text))
        c_txt.font = _make_font(9, color=_C_INK)
        c_txt.alignment = _make_align("left", "center", wrap=True, indent=1)

        left_accent = Side(border_style="thick", color=accent)
        for col_i in range(1, 13):
            cc = ws.cell(row=cur_r, column=col_i)
            cc.fill = _make_fill(_C_SURFACE if col_i <= 3 else bg)
            cc.border = Border(
                left=left_accent if col_i == 1 else (_THIN_BORDER if col_i == 4 else None),
                right=_THIN_BORDER if col_i == 12 else None,
                top=_THIN_BORDER,
                bottom=_THIN_BORDER,
            )
        ws.row_dimensions[cur_r].height = _estimate_row_height(text, narrative_chars, line_height=13.5, min_h=28)
        cur_r += 1

    # Catatan Metodologi
    ws.row_dimensions[cur_r].height = 8
    cur_r += 1
    ws.merge_cells(f"A{cur_r}:L{cur_r}")
    method = ws.cell(
        row=cur_r,
        column=1,
        value=(
            "Metodologi & Navigasi Sheet:  "
            "• Status Stok: HABIS (Total=0), MENIPIS (min_stock>0 & Total≤min_stock), TERSEDIA (lainnya).  "
            "• Saran Order (Asumsi): Target aman = 2× min_stock (atau 10 pcs bila min_stock=0 & habis).  "
            "• ABC Pareto: Kelas A (top 80% nilai), B (80–95%), C (95–100%).  "
            "• Sheet lain: 'Analisa Kategori', 'Prioritas Restock', 'Analisa Produk & ABC', dan 'Data Inventory'."
        ),
    )
    method.font = _make_font(8, italic=True, color=_C_MUTED)
    method.alignment = _make_align("left", "center", wrap=True, indent=1)
    _style_range(ws, 1, cur_r, 12, cur_r, fill=_make_fill(_C_SURFACE), border=_GRID_BORDER)
    ws.row_dimensions[cur_r].height = 30

    ws.freeze_panes = "A4"
    _configure_print(ws, landscape=True, fit_to_height=0, show_gridlines=False)


# =============================================================================
# 4. Entrypoint Utama
# =============================================================================


def build_inventory_excel_bytes(
    rows: list[dict[str, Any]],
    *,
    q: str | None = None,
    category: str | None = None,
    dataset_type: str | None = None,
    stock_status: str | None = None,
) -> bytes:
    """Hasilkan workbook Excel (.xlsx) rapi, interaktif, dan penuh insight dari baris inventaris."""
    now_wib = datetime.now(_WIB_TZ)
    generated_at = now_wib.strftime("%d/%m/%Y %H:%M WIB")
    filter_label = _format_filter_label(
        q=q,
        category=category,
        dataset_type=dataset_type,
        stock_status=stock_status,
    )
    analysis = _compute_analytics(rows)

    wb = Workbook()
    # Urutan tab: Ringkasan & Insight (pertama & aktif) -> Analisa Kategori -> Prioritas Restock -> ABC -> Data Inventory
    ws_summary = wb.active
    ws_summary.title = SUMMARY_SHEET
    ws_cat = wb.create_sheet(title=CATEGORY_SHEET)
    ws_restock = wb.create_sheet(title=RESTOCK_SHEET)
    ws_abc = wb.create_sheet(title=ABC_SHEET)
    ws_data = wb.create_sheet(title=DATA_SHEET)

    # Tulis sheet sumber data dulu agar koordinat baris terakhir akurat untuk semua formula cross-sheet
    last_data_row = _write_data_sheet(
        ws_data,
        analysis,
        generated_at=generated_at,
        filter_label=filter_label,
    )
    last_cat_row = _write_category_sheet(
        ws_cat,
        analysis,
        last_data_row=last_data_row,
        generated_at=generated_at,
        filter_label=filter_label,
    )
    _write_restock_sheet(
        ws_restock,
        analysis,
        generated_at=generated_at,
        filter_label=filter_label,
    )
    _write_abc_sheet(
        ws_abc,
        analysis,
        last_data_row=last_data_row,
        generated_at=generated_at,
        filter_label=filter_label,
    )
    _write_summary_sheet(
        ws_summary,
        ws_cat,
        analysis,
        last_data_row=last_data_row,
        last_cat_row=last_cat_row,
        generated_at=generated_at,
        filter_label=filter_label,
    )

    # Metadata dokumen & paksa kalkulasi ulang formula saat dibuka
    wb.properties.creator = "StationeryIQ"
    wb.properties.title = "Laporan Analisis Inventaris — Toko Anugerah"
    wb.properties.subject = f"Inventory Analytics ({filter_label})"
    wb.calculation.calcMode = "auto"
    wb.calculation.fullCalcOnLoad = True
    wb.active = 0

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
