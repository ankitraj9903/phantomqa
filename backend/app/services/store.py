"""SQLite persistence so scans survive reloads and restarts."""
from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from typing import Optional

from ..models import ScanResult, ScanSummary


class ScanStore:
    def __init__(self, path: str):
        if path != ":memory:":
            Path(path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL" if path != ":memory:" else "PRAGMA journal_mode=MEMORY")
            self._conn.execute(
                """CREATE TABLE IF NOT EXISTS scans (
                    id TEXT PRIMARY KEY, created_at TEXT NOT NULL, target_url TEXT NOT NULL, repo TEXT,
                    status TEXT NOT NULL, demo INTEGER NOT NULL, total_findings INTEGER NOT NULL DEFAULT 0,
                    critical INTEGER NOT NULL DEFAULT 0, high INTEGER NOT NULL DEFAULT 0,
                    thumbnail TEXT, data TEXT NOT NULL)"""
            )
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_scans_created ON scans(created_at DESC)")
            self._conn.commit()

    def save(self, scan: ScanResult) -> None:
        shots = sorted((p.screenshot_b64 for p in scan.pages if p.screenshot_b64), key=len)
        thumb = shots[0] if shots and len(shots[0]) < 90_000 else None  # keep history list light
        t = scan.telemetry
        with self._lock:
            self._conn.execute(
                """INSERT INTO scans (id, created_at, target_url, repo, status, demo, total_findings, critical, high, thumbnail, data)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET status=excluded.status, demo=excluded.demo, repo=excluded.repo,
                     total_findings=excluded.total_findings, critical=excluded.critical, high=excluded.high,
                     thumbnail=excluded.thumbnail, data=excluded.data""",
                (scan.id, scan.created_at.isoformat(), scan.target_url, scan.repo, scan.status, int(scan.demo_mode),
                 t.total_findings, t.critical, t.high, thumb, scan.model_dump_json()),
            )
            self._conn.commit()

    def get(self, scan_id: str) -> Optional[ScanResult]:
        with self._lock:
            row = self._conn.execute("SELECT data FROM scans WHERE id=?", (scan_id,)).fetchone()
        return ScanResult.model_validate_json(row[0]) if row else None

    def list(self, limit: int = 100) -> list[ScanSummary]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, target_url, repo, status, demo, created_at, total_findings, critical, high, thumbnail "
                "FROM scans ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [
            ScanSummary(id=r[0], target_url=r[1], repo=r[2], status=r[3], demo_mode=bool(r[4]), created_at=r[5],
                        total_findings=r[6], critical=r[7], high=r[8], thumbnail_b64=r[9])
            for r in rows
        ]

    def delete(self, scan_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM scans WHERE id=?", (scan_id,))
            self._conn.commit()
            return cur.rowcount > 0

    def mark_interrupted(self) -> int:
        """Scans left 'running'/'queued' by a previous process can never finish; mark them failed."""
        with self._lock:
            rows = self._conn.execute("SELECT id FROM scans WHERE status IN ('queued','running')").fetchall()
        for (sid,) in rows:
            s = self.get(sid)
            if s:
                s.status, s.error = "failed", "The server restarted while this scan was running."
                self.save(s)
        return len(rows)

    def close(self) -> None:
        with self._lock:
            self._conn.close()
