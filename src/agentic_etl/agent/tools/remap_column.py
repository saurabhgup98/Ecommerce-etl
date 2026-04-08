"""Tool: rename a column in a raw CSV (schema drift repair)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd


def remap_column_csv(
    day_dir: Path,
    csv_filename: str,
    *,
    old_name: str,
    new_name: str,
) -> Path:
    """
    Rename ``old_name`` -> ``new_name`` in ``day_dir / csv_filename``.
    Writes CSV back in place.
    """
    path = day_dir / csv_filename
    if not path.is_file():
        raise FileNotFoundError(f"CSV not found: {path}")
    df = pd.read_csv(path)
    if old_name not in df.columns:
        raise ValueError(f"Column {old_name!r} not in {csv_filename}")
    if old_name != new_name and new_name in df.columns:
        raise ValueError(
            f"Target column {new_name!r} already exists in {csv_filename}; refusing overwrite.",
        )
    df = df.rename(columns={old_name: new_name})
    df.to_csv(path, index=False)
    return path
