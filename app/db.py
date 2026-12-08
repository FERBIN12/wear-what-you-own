"""SQLite storage for the closet, wear log and try-on ledger."""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
import threading
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
  id INTEGER PRIMARY KEY, title TEXT NOT NULL, category TEXT NOT NULL,
  color TEXT NOT NULL, tags TEXT NOT NULL DEFAULT '[]', price REAL,
  image TEXT NOT NULL, owned INTEGER NOT NULL DEFAULT 1, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS wears (id INTEGER PRIMARY KEY, item_id INTEGER NOT NULL, day TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tryons (key TEXT PRIMARY KEY, title TEXT, mock INTEGER, ms INTEGER, created TEXT);
CREATE TABLE IF NOT EXISTS settings (k TEXT PRIMARY KEY, v TEXT);
"""


class DB:
    def __init__(self, path: Path | str):
        self.lock = threading.Lock()
        self.c = sqlite3.connect(str(path), check_same_thread=False)
        self.c.row_factory = sqlite3.Row
        self.c.executescript(SCHEMA)

    def _x(self, sql, args=()):
        with self.lock, self.c:
            return self.c.execute(sql, args)

    def add_item(self, title, category, color: dict, image: str, tags=(), price=None, owned=True) -> int:
        cur = self._x("INSERT INTO items(title,category,color,tags,price,image,owned,created) VALUES(?,?,?,?,?,?,?,?)",
                      (title, category, json.dumps(color), json.dumps(list(tags)), price, image, int(owned),
                       dt.datetime.now().isoformat(timespec="seconds")))
        return cur.lastrowid

    def items(self, owned=True) -> list[dict]:
        rows = self._x("""SELECT i.*, COUNT(w.id) AS wears, MAX(w.day) AS last_worn FROM items i
                          LEFT JOIN wears w ON w.item_id=i.id WHERE i.owned=? GROUP BY i.id ORDER BY i.id""",
                       (int(owned),)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["color"], d["tags"] = json.loads(d["color"]), json.loads(d["tags"])
            d["cost_per_wear"] = round(d["price"] / d["wears"], 2) if d["price"] and d["wears"] else d["price"]
            out.append(d)
        return out

    def item(self, iid: int) -> dict | None:
        for owned in (True, False):
            for i in self.items(owned):
                if i["id"] == iid:
                    return i
        return None

    def delete_item(self, iid: int):
        self._x("DELETE FROM wears WHERE item_id=?", (iid,))
        self._x("DELETE FROM items WHERE id=?", (iid,))

    def log_wear(self, iid: int, day: str | None = None):
        self._x("INSERT INTO wears(item_id, day) VALUES(?,?)", (iid, day or dt.date.today().isoformat()))

    def log_tryon(self, key, title, mock, ms):
        self._x("INSERT OR REPLACE INTO tryons(key,title,mock,ms,created) VALUES(?,?,?,?,?)",
                (key, title, int(mock), ms, dt.datetime.now().isoformat(timespec="seconds")))

    def real_tryons_spent(self) -> int:
        return self._x("SELECT COUNT(*) FROM tryons WHERE mock=0").fetchone()[0]

    def get(self, k, default=None):
        r = self._x("SELECT v FROM settings WHERE k=?", (k,)).fetchone()
        return r[0] if r else default

    def set(self, k, v):
        self._x("INSERT OR REPLACE INTO settings(k,v) VALUES(?,?)", (k, v))
