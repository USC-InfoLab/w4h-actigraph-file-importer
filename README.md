# W4H ActiGraph file importer

Command-line importer for **ActiGraph `.agd` files** (ActiLife activity counts per epoch) into W4H.

**Publisher:** usc-infolab · **Kind:** CLI · **Language:** Python

## Status

Automated tests use **synthetic files**. Checked by hand on 2026-12-29 against the public
`GT3XPlus-RawData-Day01.agd` sample in
[actigraph.sleepr](https://github.com/dipetkov/actigraph.sleepr) (8,999 epochs, all columns
recognized, not copied into this repo), with a stand-in for the API. Not yet run on an export from
ActiLife 6.13.4, or loaded into a running W4H.

## What loads

One table, `actigraph_epochs`: `subject_id`, `timestamp`, `epoch_seconds`, and whichever of
`axis1`, `axis2`, `axis3`, `steps`, `lux`, `incline_off`, `incline_standing`, `incline_sitting`,
`incline_lying` the files have.

- **Participant ID** comes from the file name: `P001 (2024-03-04)60sec.agd` is `P001`.
- **Time** is the device's local clock. AGD files carry no time zone.
- **Privacy:** an AGD file can hold the wearer's name, birth date, sex, height and weight. Only the
  epoch length is read from the settings. File names are shown in the run log, so name files by study ID.
- **All files are checked before any is sent.** An unreadable file, or two epoch lengths for one
  participant, stops the import.
- A second reading for the same participant, time and epoch length is skipped. Two devices worn at
  once by one participant (for example hip and wrist) cannot share a dataset.

Not loaded: raw `.gt3x` / `.datx`, and the AGD sleep, wear-time and capsense tables. Wear-time
detection and cut points are analyses.

## Run

```bash
cp .env.example .env   # W4H_API_KEY, W4H_API_BASE
./run.sh plan --data-dir /path/to/agd
./run.sh import --dataset-id <id> --data-dir /path/to/agd
```

## Tests

```bash
pip install -e ".[dev]"
pytest tests/ -q -m "not integration"
```
