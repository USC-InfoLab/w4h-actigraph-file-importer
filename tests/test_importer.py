import hashlib
import json
import shutil
from datetime import datetime

import pytest
from make_agd_fixtures import FAKE_NAME, FIXTURES, write_agd

from w4h_actigraph_file_importer.__main__ import main
from w4h_actigraph_file_importer.agd import AgdError, inspect, subject_from_name, ticks_to_time
from w4h_actigraph_file_importer.contribution import automated_sample_paths, load_contribution
from w4h_actigraph_file_importer.ingest import check_files, find_files, import_files, warnings_for


class FakeClient:
    def __init__(self):
        self.payloads = []

    def import_csv_batch(self, dataset_id, payload):
        self.payloads.append(payload)
        return {"inserted": len(payload["rows"]), "skipped": 0}


def test_contract_and_fixtures():
    assert load_contribution()["slug"] == "w4h-actigraph-file-importer"
    assert len(automated_sample_paths()) == 2


def test_subject_from_file_name():
    for name in ("P001 (2024-03-04)60sec.agd", "P001 (2024-03-04).agd", "P001_15sec.agd", "P001.agd"):
        assert subject_from_name(FIXTURES / name) == "P001"
    assert subject_from_name(FIXTURES / "P00160sec.agd") == "P00160sec"


def test_ticks():
    assert ticks_to_time(621355968000000000) == "1970-01-01 00:00:00"


def test_import_rows_and_no_identifying_settings():
    client = FakeClient()
    result = import_files(client, "ds", check_files(automated_sample_paths()), mode="replace")
    assert result == {"inserted": 60, "skipped": 0}
    first, second = client.payloads
    assert (first["mode"], second["mode"]) == ("replace", "append")
    assert first["mapping"]["sampling_interval"] == "1min"
    assert first["rows"][0]["subject_id"] == "P001"
    assert first["rows"][0]["timestamp"] == "2024-03-04 08:00:00"
    assert first["rows"][0]["lux"] == ""  # only P002 has lux
    assert second["rows"][0]["lux"] != ""
    assert FAKE_NAME not in json.dumps(client.payloads)


def test_source_file_is_not_changed(tmp_path):
    path = write_agd(tmp_path / "P001.agd")
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    import_files(FakeClient(), "ds", check_files([path]))
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before
    assert list(tmp_path.iterdir()) == [path]


def test_one_bad_file_stops_the_import(tmp_path):
    good = write_agd(tmp_path / "P001.agd")
    bad = tmp_path / "P002.agd"
    bad.write_text("not a database")
    with pytest.raises(AgdError, match="Nothing was loaded"):
        check_files([good, bad])
    with pytest.raises(AgdError):
        inspect(write_agd(tmp_path / "empty.agd", rows=0))


def test_two_epoch_lengths_for_one_subject_are_refused(tmp_path):
    paths = [write_agd(tmp_path / "P001_60sec.agd"), write_agd(tmp_path / "P001_15sec.agd", epoch=15)]
    with pytest.raises(AgdError, match="different epoch lengths"):
        check_files(paths)


def test_overlap_is_reported(tmp_path):
    a = write_agd(tmp_path / "P001.agd")
    b = write_agd(tmp_path / "P001 (2024-03-04).agd", start=datetime(2024, 3, 4, 8, 10))
    assert any("overlap" in note for note in warnings_for(check_files([a, b])))


def test_folder_with_raw_files(tmp_path, capsys):
    (tmp_path / "site").mkdir()
    shutil.copy(automated_sample_paths()[0], tmp_path / "site" / "P001.AGD")
    (tmp_path / "site" / "P001.gt3x").write_bytes(b"raw")
    assert [p.name for p in find_files(tmp_path)[0]] == ["P001.AGD"]
    assert main(["plan", "--data-dir", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "1 raw" in out and FAKE_NAME not in out


def test_no_agd_files(tmp_path):
    assert main(["plan", "--data-dir", str(tmp_path)]) == 2
