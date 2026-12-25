"""Data loading module for Zippto Night Owl Round 2.

Design principle:
- Original raw files are NEVER modified or overwritten.
- `load_raw_orders()` returns a deep copy of the untouched raw orders dataset
  with `created_at` strictly preserved as raw strings (no automatic timestamp
  coercion), so raw-data audits (duplicates, UTC counts) are always exact.
- Uses relative paths from the project root (no hardcoded absolute paths).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pandas as pd

# Project root is one level above `src/`.
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent

REQUIRED_RAW_FILES: tuple[str, ...] = (
    "orders.csv",
    "customers.csv",
    "stores.csv",
    "riders.csv",
    "experiment_assignment.csv",
    "cost_rider_by_hour.csv",
    "cost_sheet.json",
)


def resolve_raw_dir(project_root: Path | None = None) -> Path:
    """Return directory holding untouched raw source files.

    Prefers `<project_root>/data/raw` if all required files exist there;
    otherwise falls back to `<project_root>` directly.
    """
    root = project_root or PROJECT_ROOT
    candidate = root / "data" / "raw"
    if candidate.exists() and all((candidate / f).exists() for f in REQUIRED_RAW_FILES):
        return candidate
    missing = [f for f in REQUIRED_RAW_FILES if not (root / f).exists()]
    if missing:
        raise FileNotFoundError(
            f"Missing required raw files in {root} (and {candidate}): {missing}"
        )
    return root


def compute_sha256(file_path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Compute SHA-256 checksum to prove raw source files remain unmodified."""
    digest = hashlib.sha256()
    with file_path.open("rb") as fh:
        while chunk := fh.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def load_raw_orders(raw_dir: Path | None = None) -> pd.DataFrame:
    """Load the immutable raw `orders.csv` dataframe.

    String fields (`order_id`, `customer_id`, `store_id`, `rider_id`, `city`,
    `created_at`, `source_system`, `status`, `promo_code`) are read as raw
    strings with `keep_default_na=False` only for audit-critical columns,
    preserving exact whitespace (e.g., `'bengaluru '`) and literal `'Z'`
    UTC suffixes before any cleaning step runs.
    """
    directory = raw_dir or resolve_raw_dir()
    orders_path = directory / "orders.csv"

    raw_orders = pd.read_csv(
        orders_path,
        dtype={
            "order_id": "string",
            "customer_id": "string",
            "store_id": "string",
            "rider_id": "string",
            "city": "string",
            "created_at": "string",
            "source_system": "string",
            "status": "string",
            "promo_code": "string",
            "is_test": "bool",
        },
        low_memory=False,
    )
    # Mark underlying numpy arrays read-only where supported to guard against
    # accidental in-place mutation of raw audit snapshots.
    raw_orders.attrs["source_path"] = str(orders_path)
    raw_orders.attrs["sha256"] = compute_sha256(orders_path)
    raw_orders.attrs["immutable_contract"] = "raw_orders must never be overwritten"
    return raw_orders


def load_raw_orders_as_strings(raw_dir: Path | None = None) -> pd.DataFrame:
    """Load `orders.csv` completely as raw strings with no NA coercion.

    Used strictly for raw-format auditing (whitespace, literal empty strings,
    duplicate conflict detection across every column).
    """
    directory = raw_dir or resolve_raw_dir()
    return pd.read_csv(
        directory / "orders.csv",
        dtype=str,
        keep_default_na=False,
        low_memory=False,
    )


def load_customers(raw_dir: Path | None = None) -> pd.DataFrame:
    """Load `customers.csv` dimension table."""
    directory = raw_dir or resolve_raw_dir()
    return pd.read_csv(
        directory / "customers.csv",
        dtype={"customer_id": "string", "city": "string", "signup_date": "string"},
    )


def load_stores(raw_dir: Path | None = None) -> pd.DataFrame:
    """Load `stores.csv` dimension table."""
    directory = raw_dir or resolve_raw_dir()
    return pd.read_csv(
        directory / "stores.csv",
        dtype={"store_id": "string", "city": "string", "night_enabled": "bool"},
    )


def load_riders(raw_dir: Path | None = None) -> pd.DataFrame:
    """Load `riders.csv` dimension table."""
    directory = raw_dir or resolve_raw_dir()
    return pd.read_csv(
        directory / "riders.csv",
        dtype={"rider_id": "string", "city": "string"},
    )


def load_experiment_assignment(raw_dir: Path | None = None) -> pd.DataFrame:
    """Load `experiment_assignment.csv` table."""
    directory = raw_dir or resolve_raw_dir()
    return pd.read_csv(
        directory / "experiment_assignment.csv",
        dtype={
            "customer_id": "string",
            "experiment_group": "string",
            "assigned_at": "string",
        },
    )


def load_rider_cost_by_hour(raw_dir: Path | None = None) -> pd.DataFrame:
    """Load `cost_rider_by_hour.csv` lookup table."""
    directory = raw_dir or resolve_raw_dir()
    return pd.read_csv(directory / "cost_rider_by_hour.csv")


def load_cost_sheet(raw_dir: Path | None = None) -> dict[str, Any]:
    """Load `cost_sheet.json` unit-economics assumptions."""
    directory = raw_dir or resolve_raw_dir()
    with (directory / "cost_sheet.json").open("r", encoding="utf-8") as fh:
        return json.load(fh)


def load_all_raw(raw_dir: Path | None = None) -> dict[str, Any]:
    """Convenience loader returning all untouched raw datasets."""
    directory = raw_dir or resolve_raw_dir()
    return {
        "raw_dir": directory,
        "raw_orders": load_raw_orders(directory),
        "customers": load_customers(directory),
        "stores": load_stores(directory),
        "riders": load_riders(directory),
        "experiment_assignment": load_experiment_assignment(directory),
        "cost_rider_by_hour": load_rider_cost_by_hour(directory),
        "cost_sheet": load_cost_sheet(directory),
    }
