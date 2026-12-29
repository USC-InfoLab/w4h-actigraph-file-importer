"""Check every file first, then send one `epochs` table in 500-row chunks."""

import json
from collections import defaultdict
from pathlib import Path

from .agd import VALUE_COLUMNS, AgdError, AgdFile, inspect, iter_rows
from .config import SIGNAL, SOURCE_NAME, TABLE_PREFIX
from .contribution import import_batch_fields

CHUNK_SIZE = 500
PROGRESS_MARKER = "@@PROGRESS@@"
DEDUPE = ["subject_id", "timestamp", "epoch_seconds"]


def find_files(data_dir: Path) -> tuple[list[Path], int]:
    """AGD files under data_dir, and how many raw ActiGraph files sit beside them."""
    root = Path(data_dir).resolve()
    agd, raw = [], 0
    for path in root.rglob("*"):
        parts = path.relative_to(root).parts
        if not path.is_file() or any(p.startswith(".") or p == "__MACOSX" for p in parts):
            continue
        suffix = path.suffix.lower()
        if suffix == ".agd":
            agd.append(path)
        elif suffix in (".gt3x", ".datx"):
            raw += 1
    return sorted(agd), raw


def check_files(paths: list[Path]) -> list[AgdFile]:
    """Inspect all files before anything is sent, so one bad file stops the whole import."""
    infos, errors = [], []
    for path in paths:
        try:
            infos.append(inspect(path))
        except AgdError as error:
            errors.append(str(error))
    lengths = defaultdict(set)
    for info in infos:
        lengths[info.subject_id].add(info.epoch_seconds)
    for subject, found in sorted(lengths.items()):
        if len(found) > 1:
            errors.append(
                f"{subject}: files with different epoch lengths ({', '.join(map(str, sorted(found)))} s). "
                "Keep one export per recording, or the same time is counted twice."
            )
    if errors:
        raise AgdError("Nothing was loaded:\n  " + "\n  ".join(errors))
    return infos


def warnings_for(infos: list[AgdFile]) -> list[str]:
    notes = []
    if len({i.epoch_seconds for i in infos}) > 1:
        notes.append("WARNING: subjects have different epoch lengths; compare counts per epoch_seconds.")
    for i, a in enumerate(infos):
        for b in infos[i + 1:]:
            if a.subject_id == b.subject_id and a.first <= b.last and b.first <= a.last:
                notes.append(
                    f"WARNING: {a.path.name} and {b.path.name} overlap in time for {a.subject_id}; "
                    "only the first reading of each time is kept."
                )
    unknown = sorted({c for info in infos for c in info.unknown_columns})
    if unknown:
        notes.append(f"NOTE: columns not loaded: {', '.join(unknown)}")
    return notes


def _value_columns(infos: list[AgdFile]) -> list[str]:
    return [c for c in VALUE_COLUMNS if any(c in info.columns for info in infos)]


def table_spec(infos: list[AgdFile]) -> tuple[list[dict], dict]:
    values = [VALUE_COLUMNS[c] for c in _value_columns(infos)]
    columns = [
        {"name": "subject_id", "type": "text", "description": "Participant, from the file name"},
        {"name": "timestamp", "type": "timestamp", "description": "Epoch start, device local time"},
        {"name": "epoch_seconds", "type": "integer", "unit": "s", "description": "Epoch length"},
        *({"name": n, "type": "double precision", "unit": u, "description": d} for n, u, d in values),
    ]
    mapping = {
        "signal_type": SIGNAL,
        "subject": "subject_id",
        "time": {"column": "timestamp"},
        "values": [{"source": n, "name": n, "unit": u, "description": d} for n, u, d in values],
    }
    lengths = {i.epoch_seconds for i in infos}
    if len(lengths) == 1:
        seconds = lengths.pop()
        mapping["sampling_interval"] = f"{seconds // 60}min" if seconds % 60 == 0 else f"{seconds}s"
    return columns, mapping


def import_files(client, dataset_id: str, infos: list[AgdFile], mode: str = "append",
                 import_from: str = "files") -> dict:
    columns, mapping = table_spec(infos)
    value_columns = _value_columns(infos)
    total = sum(i.rows for i in infos)
    inserted = skipped = done = 0
    first_chunk = True
    for info in infos:
        added = repeated = 0
        for chunk in iter_rows(info, value_columns, CHUNK_SIZE):
            result = client.import_csv_batch(dataset_id, {
                "signal": SIGNAL,
                "table_prefix": TABLE_PREFIX,
                "mode": mode if first_chunk else "append",
                "dedupe_columns": DEDUPE,
                "columns": columns,
                "mapping": mapping,
                "description": "ActiGraph activity counts per epoch, from AGD files.",
                "source_name": SOURCE_NAME,
                **import_batch_fields(import_from),
                "rows": chunk,
            })
            first_chunk = False
            added += int(result.get("inserted", 0))
            repeated += int(result.get("skipped", 0))
            done += len(chunk)
            print(f"{PROGRESS_MARKER} " + json.dumps({
                "signal": SIGNAL, "signal_index": 1, "signal_count": 1,
                "rows_done": done, "rows_total": total,
                "inserted": inserted + added, "skipped": skipped + repeated,
            }), flush=True)
        inserted += added
        skipped += repeated
        print(f"FILE {info.path.name}: {info.rows} epoch(s), {added} added, {repeated} already loaded", flush=True)
    return {"inserted": inserted, "skipped": skipped}
