"""Immutable input ingestion and an auditable, no-imputation model panel."""
from __future__ import annotations
from dataclasses import dataclass, asdict
from pathlib import Path
from urllib.request import urlopen, Request
import hashlib
import json
import pandas as pd
import numpy as np

SOURCE_URL = "https://home.treasury.gov/system/files/276/yield-curve-rates-1990-2024.csv"
SOURCE_PAGE = "https://home.treasury.gov/interest-rates-data-csv-archive/"
TENORS = ["3 Mo", "6 Mo", "1 Yr", "2 Yr", "3 Yr", "5 Yr", "7 Yr", "10 Yr", "20 Yr", "30 Yr"]
TENOR_YEARS = dict(zip(TENORS, [.25,.5,1,2,3,5,7,10,20,30]))
CORE = ["6 Mo","1 Yr","2 Yr","3 Yr","5 Yr","7 Yr","10 Yr","20 Yr","30 Yr"]
START = "2007-01-01"
END = "2024-12-31"

@dataclass
class Audit:
    source: str
    sha256: str
    raw_rows: int
    raw_start: str
    raw_end: str
    eligible_rows: int
    clean_rows: int
    missing_core_rows: int
    missing_by_tenor: dict[str,int]
    panel_start: str
    panel_end: str

def fetch(path: Path, overwrite: bool = False) -> None:
    """Atomic HTTPS snapshot download; refuse accidental overwrites."""
    if path.exists() and not overwrite:
        raise FileExistsError(f"{path} exists (use --overwrite to refresh intentionally)")
    req = Request(SOURCE_URL, headers={"User-Agent":"RateLab-educational-research/0.1"})
    with urlopen(req, timeout=60) as response:
        raw = response.read()
    if not raw.startswith(b"Date,") or len(raw) < 1000:
        raise ValueError("Response does not resemble the Treasury archive")
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_bytes(raw)
    temp.replace(path)

def load_panel(path: Path, start: str=START, end: str=END) -> tuple[pd.DataFrame, Audit]:
    raw = pd.read_csv(path, na_values=["N/A","NA","null",""])
    missing = set(["Date", *TENORS]) - set(raw.columns)
    if missing:
        raise ValueError(f"Missing expected columns: {sorted(missing)}")
    dates = pd.to_datetime(raw["Date"], format="%m/%d/%y", errors="raise")
    if dates.duplicated().any():
        raise ValueError("Duplicate observation dates; source must be reconciled, not deduplicated silently")
    data = raw[TENORS].apply(pd.to_numeric, errors="raise")
    data.index = pd.DatetimeIndex(dates, name="date")
    data = data.sort_index()
    if not data.index.is_monotonic_increasing:
        raise AssertionError("Date ordering failed")
    if ((data < -5) | (data > 30)).any().any():
        raise ValueError("Yield outside broad data quality bounds [-5%, 30%]")
    eligible = data.loc[start:end]
    panel = eligible.dropna(subset=CORE)[CORE].copy()
    if len(panel) < 504:
        raise ValueError("Insufficient complete rows for annual rolling-risk measures")
    audit = Audit(SOURCE_URL,hashlib.sha256(path.read_bytes()).hexdigest(),len(raw),
        data.index.min().date().isoformat(),data.index.max().date().isoformat(),
        len(eligible),len(panel),int(eligible[CORE].isna().any(axis=1).sum()),
        {k:int(v) for k,v in eligible[TENORS].isna().sum().items()},
        panel.index.min().date().isoformat(),panel.index.max().date().isoformat())
    return panel,audit
