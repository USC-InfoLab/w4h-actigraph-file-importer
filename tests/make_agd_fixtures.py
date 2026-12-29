"""Write the synthetic AGD fixtures: `python tests/make_agd_fixtures.py`.

The identifying settings are fake on purpose, so tests can show they are never loaded.
"""

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "fixtures"
FAKE_NAME = "SYNTHETIC-NAME-NOT-A-PERSON"


def ticks(at: datetime) -> int:
    return ((at - datetime(1, 1, 1)) // timedelta(microseconds=1)) * 10


def write_agd(path: Path, epoch: int = 60, rows: int = 30, columns=("axis1", "axis2", "axis3", "steps"),
              start: datetime = datetime(2024, 3, 4, 8, 0)) -> Path:
    path.unlink(missing_ok=True)
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE settings (settingID INTEGER PRIMARY KEY, settingName TEXT, settingValue TEXT)")
    db.executemany(
        "INSERT INTO settings (settingName, settingValue) VALUES (?, ?)",
        [("epochlength", str(epoch)), ("subjectname", FAKE_NAME), ("dateOfBirth", "0"),
         ("sex", "Undefined"), ("softwarename", "synthetic")],
    )
    db.execute(f"CREATE TABLE data (dataTimestamp INTEGER, {', '.join(c + ' INTEGER' for c in columns)})")
    for i in range(rows):
        values = [(i * 37 + n * 11) % 200 for n in range(len(columns))]
        db.execute(
            f"INSERT INTO data VALUES ({', '.join('?' * (len(columns) + 1))})",
            [ticks(start + timedelta(seconds=i * epoch)), *values],
        )
    db.commit()
    db.close()
    return path


if __name__ == "__main__":
    FIXTURES.mkdir(exist_ok=True)
    write_agd(FIXTURES / "P001 (2024-03-04)60sec.agd")
    write_agd(FIXTURES / "P002 (2024-03-04)60sec.agd", columns=("axis1", "axis2", "axis3", "steps", "lux"))
