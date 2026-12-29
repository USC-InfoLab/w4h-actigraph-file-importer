"""CLI entry: w4h-actigraph-file-import

  plan    check the files and show what would load (sends nothing)
  import  load every AGD file into one `epochs` table
"""

import argparse
import sys
from pathlib import Path

from .agd import AgdError
from .client import W4HClient
from .config import dataset_id as env_dataset_id
from .contribution import live_sample_paths
from .ingest import check_files, find_files, import_files, table_spec, warnings_for


def _main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Import ActiGraph AGD files into W4H")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("plan", "import"):
        p = sub.add_parser(name)
        p.add_argument("--data-dir", help="Folder of .agd files (default: synthetic fixtures)")
        if name == "import":
            p.add_argument("--dataset-id", default=env_dataset_id())
            p.add_argument("--mode", choices=["replace", "append"], default="append")
    args = parser.parse_args(argv)

    if args.data_dir:
        paths, raw = find_files(Path(args.data_dir))
        import_from = "files"
    else:
        _, paths = live_sample_paths()
        raw, import_from = 0, "fixtures"
        print("Using the synthetic fixtures from contribution.yaml")
    if raw:
        print(f"NOTE: {raw} raw .gt3x/.datx file(s) not loaded; this importer reads .agd only.")
    if not paths:
        raise AgdError("No .agd files found. In ActiLife, convert the .gt3x recordings to .agd first.")

    infos = check_files(paths)
    for note in warnings_for(infos):
        print(note)
    if args.command == "plan":
        for i in infos:
            print(f"{i.path.name}: subject={i.subject_id} epoch={i.epoch_seconds}s rows={i.rows} {i.first} to {i.last}")
        print("columns: " + ", ".join(c["name"] for c in table_spec(infos)[0]))
        return 0

    if not args.dataset_id:
        parser.error("--dataset-id is required (in-app Run passes it in the process environment)")
    result = import_files(W4HClient(), args.dataset_id, infos, mode=args.mode, import_from=import_from)
    print(f"epochs: inserted={result['inserted']} skipped={result['skipped']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    try:
        return _main(argv)
    except AgdError as error:
        print(f"ERROR {error}", flush=True)
        return 2


if __name__ == "__main__":
    sys.exit(main())
