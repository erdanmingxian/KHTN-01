from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import openpyxl

INPUT_PATH = Path("data/raw/khtn_lop4.xlsx").resolve()
OUTPUT_PATH = Path("data/processed/khtn_lop4.jsonl").resolve()

# Chỉ giữ các relation đang dùng trong file Excel hiện tại.
# Các giá trị đồng nghĩa/biến thể được gom về cùng canonical label.
RELATION_CANONICAL_MAP: Dict[str, str] = {
    # IS_A
    "S_A": "IS_A",
    "TYPE_OF": "IS_A",
    "IS_A": "IS_A",
    "IS_A_TYPE_OF": "IS_A",
    "BELONGS_TO": "IS_A",
    "CLASS_OF": "IS_A",

    # PART_OF
    "PART_OF": "PART_OF",
    "COMPOSED_OF": "PART_OF",
    "HAS_PART": "PART_OF",
    "CONTAINS": "PART_OF",
    "INCLUDES": "PART_OF",

    # HAS_PROPERTY
    "HAS_PROPERTY": "HAS_PROPERTY",
    "HAS_ATTRIBUTE": "HAS_PROPERTY",
    "HAS_VALUE": "HAS_PROPERTY",

    # CAUSES
    "CAUSES": "CAUSES",
    "RESULTS_IN": "CAUSES",
    "LEADS_TO": "CAUSES",
    "TRIGGERS": "CAUSES",

    # REQUIRES
    "REQUIRES": "REQUIRES",
    "NEEDS": "REQUIRES",
    "DEPENDS_ON": "REQUIRES",

    # PROVIDES / SUPPORT
    "PROVIDES": "PROVIDES",
    "SUPPORTS": "SUPPORTS",
    "STRENGTHENS": "SUPPORTS",

    # PREVENTS
    "PREVENTS": "PREVENTS",

    # SHOULD_BE_LIMITED
    "SHOULD_BE_LIMITED": "SHOULD_BE_LIMITED",

    # DISSOLVES / ELIMINATES
    "DISSOLVES": "DISSOLVES",
    "ELIMINATES": "ELIMINATES",

    # Optional extra groups for future reuse
    "USES": "USES",
    "APPLIES_TO": "USES",
    "USED_FOR": "USES",

    "COMPARES_WITH": "COMPARES_WITH",
    "CONTRASTS_WITH": "COMPARES_WITH",
    "SIMILAR_TO": "COMPARES_WITH",
    "DIFFERS_FROM": "COMPARES_WITH",

    "OCCURS_IN": "OCCURS_IN",
    "LOCATED_IN": "OCCURS_IN",
    "FOUND_IN": "OCCURS_IN",
    "HAS_LOCATION": "OCCURS_IN",

    "AFFECTS": "AFFECTS",
    "INFLUENCES": "AFFECTS",
    "IMPACTS": "AFFECTS",

    # REVIEW (For raw text chunks without specific triples)
    "REVIEW": "REVIEW",
}

KNOWN_CANONICAL_RELATIONS = set(RELATION_CANONICAL_MAP.values())


def clean_value(v: Any) -> Optional[Any]:
    """Strip whitespace for strings; keep non-string values as-is."""
    if v is None:
        return None
    if isinstance(v, str):
        v = v.strip()
        return v if v else None
    return v


def normalize_header(v: Any) -> str:
    """Normalize Excel header text to snake_case-like lowercase."""
    if v is None:
        return ""
    s = str(v).strip().lower()
    s = s.replace(" ", "_")
    s = re.sub(r"[^a-z0-9_]+", "_", s)
    s = re.sub(r"_+", "_", s).strip("_")
    return s


def split_semicolon_field(value: Any) -> List[str]:
    """Split a cell value by semicolon or newline into a clean list."""
    value = clean_value(value)
    if not value:
        return []
    parts = re.split(r"[;\n]+", str(value))
    return [p.strip() for p in parts if p.strip()]


def normalize_relation(value: Any) -> Optional[str]:
    """
    Normalize relation labels to canonical labels.

    Unknown relations are ignored (return None).
    """
    value = clean_value(value)
    if not value:
        return None
    rel = str(value).strip().upper().replace(" ", "_").replace("-", "_")
    rel = re.sub(r"[^A-Z0-9_]", "", rel)
    if not rel:
        return None
    rel = RELATION_CANONICAL_MAP.get(rel)
    if rel is None:
        return None
    return rel


def normalize_prop_key(key: str) -> str:
    key = key.strip().lower()
    key = key.replace(" ", "_").replace("-", "_")
    key = re.sub(r"[^a-z0-9_]+", "_", key)
    key = re.sub(r"_+", "_", key).strip("_")
    return key


def parse_property_text(value: Any) -> Dict[str, Any]:
    """
    Parse property text in these forms:
      - key: value; key2: value2
      - key=value
      - free text -> stored under "raw"
    """
    value = clean_value(value)
    if not value:
        return {}

    if isinstance(value, dict):
        return {
            normalize_prop_key(str(k)): clean_value(v)
            for k, v in value.items()
            if clean_value(v) is not None
        }

    props: Dict[str, Any] = {}
    raw_chunks: List[str] = []

    for chunk in re.split(r"[;\n]+", str(value)):
        chunk = chunk.strip()
        if not chunk:
            continue

        if ":" in chunk:
            key, val = chunk.split(":", 1)
        elif "=" in chunk:
            key, val = chunk.split("=", 1)
        else:
            raw_chunks.append(chunk)
            continue

        key = normalize_prop_key(key)
        val = val.strip().strip('"').strip("'")
        if key and val:
            props[key] = val

    if raw_chunks:
        props["raw"] = "; ".join(raw_chunks)

    return props


def build_column_map(ws) -> Dict[str, int]:
    """
    Read columns from row 1/2 headers.
    If headers are not reliable, fall back to the known current layout.
    """
    mapping: Dict[str, int] = {}

    for col in range(1, ws.max_column + 1):
        h1 = normalize_header(ws.cell(1, col).value)
        h2 = normalize_header(ws.cell(2, col).value)

        if h1 in {"id", "book", "chapter", "lesson", "page", "text_chunk", "entities", "link_image", "link_images"}:
            key = "link_images" if h1 in {"link_image", "link_images"} else h1
            mapping[key] = col

        if h2 in {"subject", "relation", "property", "object"}:
            mapping[h2] = col

        if h1 == "triples" and h2 in {"subject", "relation", "property", "object"}:
            mapping[h2] = col

    # Fallback for the current file layout
    fallback = {
        "id": 1,
        "book": 2,
        "chapter": 3,
        "lesson": 4,
        "page": 5,
        "text_chunk": 6,
        "entities": 7,
        "subject": 8,
        "relation": 9,
        "property": 10,
        "object": 11,
        "link_images": 12,
    }
    for k, v in fallback.items():
        mapping.setdefault(k, v)

    return mapping


def row_to_record(ws, row_idx: int, colmap: Dict[str, int]) -> Optional[Dict[str, Any]]:
    row = {k: clean_value(ws.cell(row_idx, c).value) for k, c in colmap.items()}

    record_id = row.get("id")
    subject = row.get("subject")
    relation = normalize_relation(row.get("relation"))
    prop_text = row.get("property")
    obj = row.get("object")

    # Skip completely empty rows
    if all(v is None for v in [record_id, subject, relation, prop_text, obj, row.get("text_chunk")]):
        return None

    # Skip rows with unknown relation or missing triple parts
    if not subject or not relation or not obj:
        return None

    properties = parse_property_text(prop_text)

    triple = {
        "subject": subject,
        "relation": relation,
        "property": prop_text,
        "properties": properties,
        "object": obj,
    }

    link_images = split_semicolon_field(row.get("link_images"))

    record = {
        "id": str(record_id).strip() if record_id is not None else None,
        "book": row.get("book"),
        "chapter": row.get("chapter"),
        "lesson": row.get("lesson"),
        "page": row.get("page"),
        "text_chunk": row.get("text_chunk"),
        "entities": split_semicolon_field(row.get("entities")),
        "triples": [triple],
        "link_images": link_images,
        "source_row": row_idx,
    }

    # Add subject/object to entities to make graph ingestion easier.
    if record["entities"] is None:
        record["entities"] = []
    for ent in [subject, obj]:
        if ent and ent not in record["entities"]:
            record["entities"].append(ent)

    # Remove empty keys for cleaner JSONL
    record = {k: v for k, v in record.items() if v not in (None, [], "")}
    return record


class ExcelParser:
    def __init__(self):
        pass

    def parse(self, input_path: str | Path) -> List[Dict[str, Any]]:
        """
        Parse Excel file and return a list of records from all sheets.
        """
        input_path = Path(input_path).resolve()
        wb = openpyxl.load_workbook(input_path, data_only=True)
        
        records = []
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            colmap = build_column_map(ws)
            
            for row_idx in range(3, ws.max_row + 1):
                record = row_to_record(ws, row_idx, colmap)
                if record:
                    records.append(record)
        
        return records

def parse_excel_to_jsonl(input_path: Path, output_path: Path) -> None:
    parser = ExcelParser()
    records = parser.parse(input_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    print(f"Done: {output_path}")
    print(f"Written records: {len(records)}")


if __name__ == "__main__":
    parse_excel_to_jsonl(INPUT_PATH, OUTPUT_PATH)
