"""Ekstraksi filter ringan (dataset_type ATK/SERAGAM & ukuran pakaian) dari query pengguna."""

from __future__ import annotations

import re
from typing import Any

_SERAGAM_KEYWORDS: tuple[str, ...] = (
    "seragam",
    "baju",
    "kemeja",
    "celana",
    "rok",
    "pramuka",
    "siaga",
    "penggalang",
    "atasan",
    "bawahan",
    "dasi",
    "topi",
    "sabuk",
    "gesper",
    "ikat pinggang",
    "kaos kaki",
    "jilbab",
    "kerudung",
)

_ATK_KEYWORDS: tuple[str, ...] = (
    "atk",
    "pulpen",
    "bolpoin",
    "ballpoint",
    "pena",
    "pensil",
    "penghapus",
    "stip",
    "rautan",
    "serutan",
    "penggaris",
    "buku",
    "kertas",
    "hvs",
    "folio",
    "spidol",
    "stabilo",
    "highlighter",
    "lem",
    "gunting",
    "cutter",
    "lakban",
    "selotip",
    "isolasi",
    "stapler",
    "staples",
    "steples",
    "hekler",
    "klip",
    "paperclip",
    "binder",
    "map",
    "folder",
    "amplop",
    "tip-ex",
    "tipex",
    "tipe-x",
    "correction",
    "tinta",
    "kalkulator",
    "jangka",
    "busur",
    "crayon",
    "krayon",
    "cat air",
    "kuas",
    "plastisin",
    "origami",
    "sticky note",
    "post-it",
    "label",
    "nota",
    "kwitansi",
    "faktur",
    "papan jalan",
    "clipboard",
    "tempat pensil",
    "kotak pensil",
)

_EXPLICIT_SIZE_PATTERN = re.compile(
    r"\b(?:ukuran|ukurannya|size|uk\.?|no\.?|nomor)\s*[:=]?\s*"
    r"(xxxl|xxl|xl|xs|l\d{1,2}|\d{1,2}\s*1/2|[sml]|\d{1,2})\b",
    flags=re.IGNORECASE,
)

_IMPLICIT_CLOTHING_SIZE_PATTERN = re.compile(
    r"\b(xxxl|xxl|xl|xs|l\d{1,2})\b",
    flags=re.IGNORECASE,
)

_STANDALONE_SML_PATTERN = re.compile(
    r"(?:^|\s)(s|m|l)(?:\s*$|[?!.,])",
    flags=re.IGNORECASE,
)


def _contains_keyword(query_lower: str, keywords: tuple[str, ...]) -> bool:
    for kw in keywords:
        if " " in kw:
            if kw in query_lower:
                return True
        elif re.search(rf"\b{re.escape(kw)}\b", query_lower):
            return True
    return False


def _normalize_size(raw: str) -> str:
    return re.sub(r"\s+", " ", raw.strip()).upper()


def extract_query_filters(query: str) -> dict[str, Any]:
    """Ekstrak filter `dataset_type` ('ATK' | 'SERAGAM' | None) dan `size` (str | None)."""
    q = (query or "").strip()
    q_lower = q.lower()

    has_seragam = _contains_keyword(q_lower, _SERAGAM_KEYWORDS)
    has_atk = _contains_keyword(q_lower, _ATK_KEYWORDS)

    dataset_type: str | None = None
    if has_seragam and not has_atk:
        dataset_type = "SERAGAM"
    elif has_atk and not has_seragam:
        dataset_type = "ATK"

    size: str | None = None
    # Jangan jadikan nomor/ukuran ATK (mis. "isi staples no 10", "kertas ukuran A4") sebagai filter size seragam
    if dataset_type != "ATK":
        explicit_match = _EXPLICIT_SIZE_PATTERN.search(q)
        if explicit_match:
            size = _normalize_size(explicit_match.group(1))
        else:
            implicit_match = _IMPLICIT_CLOTHING_SIZE_PATTERN.search(q)
            if implicit_match:
                size = _normalize_size(implicit_match.group(1))
            elif dataset_type == "SERAGAM":
                sml_match = _STANDALONE_SML_PATTERN.search(q)
                if sml_match:
                    size = _normalize_size(sml_match.group(1))

    return {"dataset_type": dataset_type, "size": size}
