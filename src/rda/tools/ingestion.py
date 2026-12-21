"""Stage 0 deterministic tabular dataset ingestion (CSV, Parquet, and Excel .xlsx)."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

import pandas as pd

from rda.core.state import to_json_safe
from rda.schemas import RawColumnInfo, RawSchemaSnapshot

_CELL_COL_RE = re.compile(r"^([A-Za-z]+)")


def _col_letters_to_idx(letters: str) -> int:
    idx = 0
    for ch in letters.upper():
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1


def _read_xlsx_stdlib(path: Path) -> pd.DataFrame:
    """Read the first worksheet of an .xlsx workbook using Python stdlib only (no openpyxl required)."""
    with zipfile.ZipFile(path, "r") as zf:
        names = set(zf.namelist())

        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in names:
            ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in ss_root.iter():
                if si.tag.endswith("}si") or si.tag == "si":
                    parts = [
                        t.text or ""
                        for t in si.iter()
                        if t.tag.endswith("}t") or t.tag == "t"
                    ]
                    shared_strings.append("".join(parts))

        # Resolve first worksheet path via workbook.xml + rels, falling back to first xl/worksheets/*.xml
        sheet_target: str | None = None
        if "xl/workbook.xml" in names and "xl/_rels/workbook.xml.rels" in names:
            wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
            rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
            rel_map: dict[str, str] = {}
            for rel in rels_root.iter():
                if rel.tag.endswith("}Relationship") or rel.tag == "Relationship":
                    rid = rel.attrib.get("Id")
                    tgt = rel.attrib.get("Target")
                    if rid and tgt:
                        rel_map[rid] = tgt
            for sh in wb_root.iter():
                if sh.tag.endswith("}sheet") or sh.tag == "sheet":
                    for attr_k, attr_v in sh.attrib.items():
                        if attr_k.endswith("}id") or attr_k == "id":
                            tgt = rel_map.get(attr_v)
                            if tgt:
                                norm = tgt.lstrip("/")
                                if not norm.startswith("xl/"):
                                    norm = f"xl/{norm}"
                                if norm in names:
                                    sheet_target = norm
                            break
                    if sheet_target:
                        break
        if sheet_target is None:
            ws_candidates = sorted(
                n for n in names if n.startswith("xl/worksheets/") and n.endswith(".xml")
            )
            if not ws_candidates:
                raise ValueError(f"No worksheet XML found inside '{path.name}'.")
            sheet_target = ws_candidates[0]

        ws_root = ET.fromstring(zf.read(sheet_target))
        raw_rows: list[dict[int, Any]] = []
        max_col = 0
        for row_el in ws_root.iter():
            if not (row_el.tag.endswith("}row") or row_el.tag == "row"):
                continue
            row_dict: dict[int, Any] = {}
            auto_col = 0
            for c_el in row_el:
                if not (c_el.tag.endswith("}c") or c_el.tag == "c"):
                    continue
                ref = c_el.attrib.get("r", "")
                m = _CELL_COL_RE.match(ref)
                col_idx = _col_letters_to_idx(m.group(1)) if m else auto_col
                auto_col = col_idx + 1

                cell_type = c_el.attrib.get("t", "")
                val: Any = None
                if cell_type == "inlineStr":
                    parts = [
                        t.text or ""
                        for t in c_el.iter()
                        if t.tag.endswith("}t") or t.tag == "t"
                    ]
                    val = "".join(parts)
                else:
                    v_el = next(
                        (ch for ch in c_el if ch.tag.endswith("}v") or ch.tag == "v"),
                        None,
                    )
                    if v_el is not None and v_el.text is not None:
                        raw_txt = v_el.text
                        if cell_type == "s":
                            s_idx = int(raw_txt)
                            val = (
                                shared_strings[s_idx]
                                if 0 <= s_idx < len(shared_strings)
                                else raw_txt
                            )
                        elif cell_type == "b":
                            val = raw_txt == "1"
                        elif cell_type in {"str", "e"}:
                            val = raw_txt
                        else:
                            try:
                                fval = float(raw_txt)
                                val = int(fval) if fval.is_integer() and "." not in raw_txt else fval
                            except ValueError:
                                val = raw_txt
                if isinstance(val, str):
                    val = val.strip()
                    if val == "":
                        val = None
                if val is not None:
                    row_dict[col_idx] = val
                    if col_idx + 1 > max_col:
                        max_col = col_idx + 1
            raw_rows.append(row_dict)

    if not raw_rows or max_col == 0:
        return pd.DataFrame()

    grid: list[list[Any]] = [
        [r.get(i, None) for i in range(max_col)]
        for r in raw_rows
        if any(v is not None for v in r.values())
    ]
    if not grid:
        return pd.DataFrame()

    # Detect header row: skip leading 1-cell banner title rows (common in GSO/government reports)
    header_idx = 0
    if max_col >= 3:
        first_non_null = sum(v is not None for v in grid[0])
        if first_non_null <= 1:
            for cand_i in range(1, min(len(grid), 10)):
                if sum(v is not None for v in grid[cand_i]) >= 2:
                    header_idx = cand_i
                    break

    raw_headers = grid[header_idx]
    seen_names: dict[str, int] = {}
    col_names: list[str] = []
    for idx, h in enumerate(raw_headers):
        base_name = f"col_{idx}" if h is None else str(h).strip()
        if not base_name:
            base_name = f"col_{idx}"
        if base_name in seen_names:
            seen_names[base_name] += 1
            col_names.append(f"{base_name}_{seen_names[base_name]}")
        else:
            seen_names[base_name] = 0
            col_names.append(base_name)

    data_rows = grid[header_idx + 1 :]
    df = pd.DataFrame(data_rows, columns=col_names)

    # Coerce columns that are strictly numeric (leaving mixed strings like '..' intact as object)
    for col in df.columns:
        s = df[col]
        non_null = s.dropna()
        if len(non_null) > 0 and all(
            isinstance(v, (int, float)) and not isinstance(v, bool)
            for v in non_null.tolist()
        ):
            df[col] = pd.to_numeric(s, errors="coerce")
    return df


def load_tabular_file(path: Path) -> pd.DataFrame:
    """Load a CSV, Parquet, or Excel (.xlsx) tabular dataset."""
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(path)
    if suffix in {".parquet", ".pq"}:
        return pd.read_parquet(path)
    if suffix == ".xlsx":
        return _read_xlsx_stdlib(path)
    raise ValueError(
        f"Unsupported dataset format '{suffix}'. Supported formats: .csv, .parquet, .xlsx"
    )


def extract_raw_schema(
    run_id: str,
    dataset_path: Path,
    dataset_sha256: str,
    n_sample_rows: int = 5,
) -> RawSchemaSnapshot:
    """Extract deterministic schema, basic null/unique counts, and sample rows."""
    df = load_tabular_file(dataset_path)
    columns: list[RawColumnInfo] = []
    for col in df.columns:
        series = df[col]
        non_null = series.dropna()
        samples = to_json_safe(non_null.head(3).tolist())
        columns.append(
            RawColumnInfo(
                name=str(col),
                dtype=str(series.dtype),
                non_null_count=int(series.notna().sum()),
                null_count=int(series.isna().sum()),
                n_unique=int(series.nunique(dropna=True)),
                sample_values=samples,
            )
        )

    sample_rows = to_json_safe(df.head(n_sample_rows).to_dict(orient="records"))
    return RawSchemaSnapshot(
        run_id=run_id,
        dataset_filename=dataset_path.name,
        dataset_sha256=dataset_sha256,
        n_rows=int(df.shape[0]),
        n_cols=int(df.shape[1]),
        columns=columns,
        sample_rows=sample_rows,
    )
