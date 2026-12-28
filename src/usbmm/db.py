"""Cơ sở dữ liệu SQLite (một file trong Data/library.db)."""
from __future__ import annotations

import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

from .textutil import norm

SCHEMA = """
CREATE TABLE IF NOT EXISTS sources(
  id INTEGER PRIMARY KEY, path TEXT UNIQUE NOT NULL, kind TEXT NOT NULL,
  status TEXT DEFAULT 'new', message TEXT DEFAULT '', encrypted INTEGER DEFAULT 0,
  size INTEGER DEFAULT 0, mtime REAL DEFAULT 0, scanned_at REAL DEFAULT 0, added_at REAL);
CREATE TABLE IF NOT EXISTS tracks(
  id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
  inner TEXT NOT NULL, title TEXT, artist TEXT, album TEXT, duration REAL DEFAULT 0,
  fmt TEXT, size INTEGER DEFAULT 0, stamp TEXT, norm TEXT, missing INTEGER DEFAULT 0,
  UNIQUE(source_id, inner));
CREATE INDEX IF NOT EXISTS ix_tracks_source ON tracks(source_id);
CREATE TABLE IF NOT EXISTS playlists(
  id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, created_at REAL);
CREATE TABLE IF NOT EXISTS playlist_items(
  playlist_id INTEGER NOT NULL REFERENCES playlists(id) ON DELETE CASCADE,
  pos INTEGER NOT NULL, track_id INTEGER NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
  PRIMARY KEY(playlist_id, pos));
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
"""


@dataclass
class Track:
    id: int
    source_id: int
    inner: str
    title: str
    artist: str
    album: str
    duration: float
    fmt: str
    size: int
    missing: int
    spath: str
    skind: str
    sstatus: str

    @property
    def file_name(self) -> str:
        return PureWindowsPath(self.inner).name

    @property
    def source_name(self) -> str:
        return Path(self.spath).name or self.spath

    @property
    def ext(self) -> str:
        return PureWindowsPath(self.inner).suffix.lower()

    @property
    def shown_title(self) -> str:
        return self.title or PureWindowsPath(self.inner).stem

    @property
    def usable(self) -> bool:
        return not self.missing and self.sstatus not in ("missing",)


_SEL = ("SELECT t.id, t.source_id, t.inner, t.title, t.artist, t.album, t.duration, t.fmt, t.size, "
        "t.missing, s.path AS spath, s.kind AS skind, s.status AS sstatus "
        "FROM tracks t JOIN sources s ON s.id = t.source_id")


def _track(r) -> Track:
    return Track(r["id"], r["source_id"], r["inner"], r["title"] or "", r["artist"] or "",
                 r["album"] or "", r["duration"] or 0.0, r["fmt"] or "", r["size"] or 0,
                 r["missing"] or 0, r["spath"], r["skind"], r["sstatus"] or "new")


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class Database:
    def __init__(self, path):
        self.path = str(path)
        self._local = threading.local()
        with self.conn() as c:
            c.executescript(SCHEMA)

    def conn(self) -> sqlite3.Connection:
        c = getattr(self._local, "c", None)
        if c is None:
            c = sqlite3.connect(self.path, timeout=30)
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA foreign_keys=ON")
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("PRAGMA synchronous=NORMAL")
            self._local.c = c
        return c

    def close(self):
        c = getattr(self._local, "c", None)
        if c is not None:
            c.close()
            self._local.c = None

    # ---- sources
    def add_source(self, path: str, kind: str) -> int:
        c = self.conn()
        with c:
            c.execute("INSERT OR IGNORE INTO sources(path, kind, added_at) VALUES(?,?,?)",
                      (path, kind, time.time()))
        return c.execute("SELECT id FROM sources WHERE path=?", (path,)).fetchone()["id"]

    def get_source(self, sid: int):
        return self.conn().execute("SELECT * FROM sources WHERE id=?", (sid,)).fetchone()

    def list_sources(self):
        return self.conn().execute(
            "SELECT s.*, (SELECT COUNT(*) FROM tracks t WHERE t.source_id=s.id AND t.missing=0) AS n "
            "FROM sources s ORDER BY s.id").fetchall()

    def set_source_status(self, sid: int, status: str, message: str = "", **extra):
        cols = {"status": status, "message": message, **extra}
        sets = ", ".join(f"{k}=?" for k in cols)
        with self.conn() as c:
            c.execute(f"UPDATE sources SET {sets} WHERE id=?", (*cols.values(), sid))

    def update_source_path(self, sid: int, path: str, kind: str):
        with self.conn() as c:
            c.execute("UPDATE sources SET path=?, kind=?, status='new', message='', mtime=0, size=0 WHERE id=?",
                      (path, kind, sid))

    def remove_source(self, sid: int):
        """Chỉ xóa khỏi cơ sở dữ liệu. File nhạc gốc không bị đụng đến."""
        with self.conn() as c:
            c.execute("DELETE FROM sources WHERE id=?", (sid,))

    # ---- tracks
    def track_stamps(self, sid: int) -> dict:
        rows = self.conn().execute("SELECT id, inner, size, stamp, missing FROM tracks WHERE source_id=?", (sid,))
        return {r["inner"]: (r["id"], r["size"], r["stamp"], r["missing"]) for r in rows}

    def upsert_tracks(self, sid: int, rows: list[dict]):
        sname = ""
        src = self.get_source(sid)
        if src:
            sname = Path(src["path"]).name
        data = []
        for r in rows:
            stem = PureWindowsPath(r["inner"]).stem
            n = norm(" ".join([r.get("title", ""), r.get("artist", ""), r.get("album", ""), stem, sname]))
            data.append((sid, r["inner"], r.get("title", ""), r.get("artist", ""), r.get("album", ""),
                         r.get("duration", 0.0), r.get("fmt", ""), r.get("size", 0), r.get("stamp", ""), n))
        with self.conn() as c:
            c.executemany(
                "INSERT INTO tracks(source_id, inner, title, artist, album, duration, fmt, size, stamp, norm, missing) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,0) ON CONFLICT(source_id, inner) DO UPDATE SET "
                "title=excluded.title, artist=excluded.artist, album=excluded.album, duration=excluded.duration, "
                "fmt=excluded.fmt, size=excluded.size, stamp=excluded.stamp, norm=excluded.norm, missing=0", data)

    def mark_missing(self, sid: int, inners: list[str]):
        with self.conn() as c:
            c.executemany("UPDATE tracks SET missing=1 WHERE source_id=? AND inner=?", [(sid, i) for i in inners])

    def all_inners(self) -> list[tuple[int, str]]:
        return [(r[0], r[1]) for r in self.conn().execute(
            "SELECT source_id, inner FROM tracks WHERE missing=0")]

    def set_source_path(self, sid: int, path: str):
        """Đổi đường dẫn nguồn nhưng giữ nguyên các bài đã quét (dùng khi USB đổi ký tự ổ)."""
        with self.conn() as c:
            c.execute("UPDATE sources SET path=? WHERE id=?", (path, sid))

    def search(self, text: str = "", source_id: int | None = None, prefix: str = "") -> list[Track]:
        sql = _SEL + " WHERE t.missing=0"
        params: list = []
        if source_id:
            sql += " AND t.source_id=?"
            params.append(source_id)
        if prefix:
            sql += " AND (t.inner LIKE ? ESCAPE '\\' OR t.inner LIKE ? ESCAPE '\\')"
            params.append(_esc(prefix) + "\\\\%")
            params.append(_esc(prefix.replace("\\", "/")) + "/%")
        for tok in norm(text).split():
            sql += " AND t.norm LIKE ? ESCAPE '\\'"
            params.append(f"%{_esc(tok)}%")
        sql += " ORDER BY t.source_id, t.inner COLLATE NOCASE"
        return [_track(r) for r in self.conn().execute(sql, params)]

    def tracks_by_ids(self, ids: list[int]) -> list[Track]:
        """Trả về theo đúng thứ tự `ids` (giữ cả các mục lặp lại)."""
        found: dict[int, Track] = {}
        uniq = list(dict.fromkeys(ids))
        for i in range(0, len(uniq), 500):
            part = uniq[i:i + 500]
            q = _SEL + f" WHERE t.id IN ({','.join('?' * len(part))})"
            for r in self.conn().execute(q, part):
                found[r["id"]] = _track(r)
        return [found[i] for i in ids if i in found]

    def count_tracks(self) -> int:
        return self.conn().execute("SELECT COUNT(*) FROM tracks WHERE missing=0").fetchone()[0]

    # ---- playlists
    def list_playlists(self):
        return self.conn().execute(
            "SELECT p.id, p.name, (SELECT COUNT(*) FROM playlist_items i WHERE i.playlist_id=p.id) AS n "
            "FROM playlists p ORDER BY p.id").fetchall()

    def create_playlist(self, name: str) -> int:
        with self.conn() as c:
            cur = c.execute("INSERT INTO playlists(name, created_at) VALUES(?,?)", (name, time.time()))
            return cur.lastrowid

    def rename_playlist(self, pid: int, name: str):
        with self.conn() as c:
            c.execute("UPDATE playlists SET name=? WHERE id=?", (name, pid))

    def delete_playlist(self, pid: int):
        with self.conn() as c:
            c.execute("DELETE FROM playlists WHERE id=?", (pid,))

    def playlist_ids(self, pid: int) -> list[int]:
        return [r[0] for r in self.conn().execute(
            "SELECT track_id FROM playlist_items WHERE playlist_id=? ORDER BY pos", (pid,))]

    def set_playlist_items(self, pid: int, ids: list[int]):
        c = self.conn()
        with c:
            c.execute("DELETE FROM playlist_items WHERE playlist_id=?", (pid,))
            c.executemany("INSERT INTO playlist_items(playlist_id, pos, track_id) VALUES(?,?,?)",
                          [(pid, i, t) for i, t in enumerate(ids)])

    # ---- settings
    def get_setting(self, key: str, default: str = "") -> str:
        r = self.conn().execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return r["value"] if r else default

    def set_setting(self, key: str, value: str):
        with self.conn() as c:
            c.execute("INSERT INTO settings(key, value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                      (key, value))
