"""Read ActiGraph AGD files (SQLite, epoch counts).

Privacy: the `settings` table holds the wearer's name, birth date and body
measurements. Only `epochlength` is ever queried. The subject id comes from
the file name.

Times are .NET ticks in the device's local clock, with no time zone.
"""

import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterator

# AGD column (lower case) -> (W4H column, unit, description)
VALUE_COLUMNS = {
    "axis1": ("axis1", "counts", "Activity counts, axis 1 (vertical) in the epoch"),
    "axis2": ("axis2", "counts", "Activity counts, axis 2 in the epoch"),
    "axis3": ("axis3", "counts", "Activity counts, axis 3 in the epoch"),
    "steps": ("steps", "steps", "Steps in the epoch"),
    "lux": ("lux", "lux", "Ambient light"),
    "inclineoff": ("incline_off", "s", "Inclinometer: time not worn"),
    "inclinestanding": ("incline_standing", "s", "Inclinometer: time standing"),
    "inclinesitting": ("incline_sitting", "s", "Inclinometer: time sitting"),
    "inclinelying": ("incline_lying", "s", "Inclinometer: time lying"),
}

_DATE_SUFFIX = re.compile(r"\s*\(\d{4}-\d{2}-\d{2}\)\s*(\d+\s*sec)?", re.I)
_EPOCH_SUFFIX = re.compile(r"[ _-]+\d+\s*sec$", re.I)


class AgdError(ValueError):
    """The file is not an AGD file this importer can read."""


@dataclass
class AgdFile:
    path: Path
    subject_id: str
    epoch_seconds: int
    columns: list[str]  # AGD column names present, lower case
    unknown_columns: list[str]
    rows: int
    first: str
    last: str


def subject_from_name(path: Path) -> str:
    """'P001 (2024-03-04)60sec.agd' -> 'P001'."""
    stem = _DATE_SUFFIX.sub("", path.stem)
    return _EPOCH_SUFFIX.sub("", stem).strip(" _-") or path.stem


def ticks_to_time(ticks: int) -> str:
    """.NET ticks (100 ns since 0001-01-01) -> 'YYYY-MM-DD HH:MM:SS'."""
    at = datetime(1, 1, 1) + timedelta(microseconds=int(ticks) // 10)
    return at.strftime("%Y-%m-%d %H:%M:%S")


def _connect(path: Path) -> sqlite3.Connection:
    # Read-only and immutable: never write to, or leave a journal beside, the source file.
    return sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro&immutable=1", uri=True)


def inspect(path: Path) -> AgdFile:
    try:
        with closing(_connect(path)) as db:
            columns = [r[1].lower() for r in db.execute("PRAGMA table_info(data)")]
            if "datatimestamp" not in columns or "axis1" not in columns:
                raise AgdError(f"{path.name}: no activity data table (dataTimestamp, axis1)")
            setting = db.execute(
                "SELECT settingValue FROM settings WHERE lower(settingName) = 'epochlength'"
            ).fetchone()
            count, first, last = db.execute(
                "SELECT count(*), min(dataTimestamp), max(dataTimestamp) FROM data"
            ).fetchone()
        epoch = int(setting[0]) if setting else 0
        if epoch <= 0:
            raise AgdError(f"{path.name}: no epoch length in settings")
        if not count:
            raise AgdError(f"{path.name}: the data table is empty")
        return AgdFile(
            path=path,
            subject_id=subject_from_name(path),
            epoch_seconds=epoch,
            columns=[c for c in VALUE_COLUMNS if c in columns],
            unknown_columns=[c for c in columns if c not in VALUE_COLUMNS and c != "datatimestamp"],
            rows=count,
            first=ticks_to_time(first),
            last=ticks_to_time(last),
        )
    except AgdError:
        raise
    except (sqlite3.Error, ValueError, TypeError, OverflowError) as error:
        raise AgdError(f"{path.name}: not a readable AGD file ({type(error).__name__})") from error


def iter_rows(info: AgdFile, value_columns: list[str], chunk_size: int) -> Iterator[list[dict]]:
    """Chunks of rows; `value_columns` missing from this file are left empty."""
    present = [c for c in value_columns if c in info.columns]
    select = ", ".join(["dataTimestamp", *present])  # names come from VALUE_COLUMNS
    with closing(_connect(info.path)) as db:
        cursor = db.execute(f"SELECT {select} FROM data ORDER BY dataTimestamp")
        while batch := cursor.fetchmany(chunk_size):
            chunk = []
            for ticks, *values in batch:
                found = dict(zip(present, values))
                row = {
                    "subject_id": info.subject_id,
                    "timestamp": ticks_to_time(ticks),
                    "epoch_seconds": info.epoch_seconds,
                }
                for column in value_columns:
                    value = found.get(column)
                    row[VALUE_COLUMNS[column][0]] = "" if value is None else str(value)
                chunk.append(row)
            yield chunk
