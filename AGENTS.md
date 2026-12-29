# AGENTS.md — w4h-actigraph-file-importer

Importer for **user-supplied ActiGraph `.agd` files** (SQLite, epoch counts). CLI + tests, no notebook.

- API key via `W4H_API_KEY` in local `.env` only — never in git.
- Do not add direct Postgres / `to_sql` paths; use `POST /datasets/:id/import/csv-batch`.
- Never query `settings` beyond `epochlength`, and never log settings: they identify the wearer.
- Never commit a real `.agd` / `.gt3x`. Fixtures come from `tests/make_agd_fixtures.py`.
- Keep printing `@@PROGRESS@@ {json}` lines (contribution-runner.js parses them).
- Tests: `pytest tests/ -q -m "not integration"`. `contribution.yaml` is the test contract.
