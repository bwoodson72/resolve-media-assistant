"""Local conversion history; no network access."""
import sqlite3
from pathlib import Path
from datetime import datetime, timezone
import os

class History:
    def __init__(self, path=None):
        root = Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local/share")))
        self.path = Path(path) if path else root / "resolve-media-assistant/history.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS conversions (
                id INTEGER PRIMARY KEY, timestamp TEXT NOT NULL, source TEXT NOT NULL,
                output TEXT NOT NULL, status TEXT NOT NULL, details TEXT NOT NULL)""")

    def connect(self):
        return sqlite3.connect(self.path)

    def add(self, source, output, status, details=""):
        with self.connect() as db:
            db.execute("INSERT INTO conversions(timestamp,source,output,status,details) VALUES (?,?,?,?,?)",
                (datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
                 str(source), str(output), status, details))

    def recent(self, limit=500):
        with self.connect() as db:
            return db.execute("SELECT timestamp,source,output,status,details FROM conversions ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
