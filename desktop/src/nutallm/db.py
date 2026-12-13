"""Chatverlauf in SQLite (eine Datei auf dem PVC). Jede Abfrage ist an den Benutzer gebunden."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
  id TEXT PRIMARY KEY, user TEXT NOT NULL, title TEXT NOT NULL,
  created REAL NOT NULL, updated REAL NOT NULL);
CREATE INDEX IF NOT EXISTS conv_user ON conversations(user, updated DESC);
CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT, conv_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
  role TEXT NOT NULL, content TEXT, tool_calls TEXT, tool_call_id TEXT, name TEXT, created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS msg_conv ON messages(conv_id, id);
CREATE TABLE IF NOT EXISTS audit (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, user TEXT NOT NULL, conv_id TEXT,
  tool TEXT NOT NULL, arguments TEXT NOT NULL, preview TEXT NOT NULL,
  decision TEXT NOT NULL DEFAULT 'offen', outcome TEXT, decided REAL, cluster TEXT);
CREATE INDEX IF NOT EXISTS audit_user ON audit(user, id DESC);
CREATE TABLE IF NOT EXISTS usage (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, user TEXT NOT NULL, prompt INTEGER NOT NULL,
  completion INTEGER NOT NULL, secs REAL NOT NULL, tps REAL NOT NULL, estimated INTEGER NOT NULL DEFAULT 0,
  ok INTEGER NOT NULL DEFAULT 1);
CREATE INDEX IF NOT EXISTS usage_ts ON usage(ts);
CREATE TABLE IF NOT EXISTS reports (
  id INTEGER PRIMARY KEY AUTOINCREMENT, user TEXT NOT NULL, title TEXT NOT NULL,
  tool TEXT NOT NULL, content TEXT NOT NULL, cluster TEXT, created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS reports_user ON reports(user, created DESC);
CREATE TABLE IF NOT EXISTS feedback (
 id INTEGER PRIMARY KEY AUTOINCREMENT, user TEXT NOT NULL, message_id INTEGER, rating INTEGER NOT NULL,
 note TEXT NOT NULL DEFAULT '', created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS feedback_user ON feedback(user, created DESC);
CREATE TABLE IF NOT EXISTS favorites (
 id INTEGER PRIMARY KEY AUTOINCREMENT, user TEXT NOT NULL, label TEXT NOT NULL, prompt TEXT NOT NULL,
 created REAL NOT NULL, UNIQUE(user,prompt));
CREATE INDEX IF NOT EXISTS favorites_user ON favorites(user, created DESC);
CREATE TABLE IF NOT EXISTS trend_points (
 id INTEGER PRIMARY KEY AUTOINCREMENT, user TEXT NOT NULL, cluster TEXT NOT NULL, content TEXT NOT NULL,
 created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS trend_points_user ON trend_points(user, cluster, created DESC);
CREATE TABLE IF NOT EXISTS report_schedules (
 id INTEGER PRIMARY KEY AUTOINCREMENT, user TEXT NOT NULL, label TEXT NOT NULL, prompt TEXT NOT NULL,
 cadence TEXT NOT NULL, cluster TEXT, enabled INTEGER NOT NULL DEFAULT 1, created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS report_schedules_user ON report_schedules(user, created DESC);
CREATE TABLE IF NOT EXISTS cluster_profiles (
 id TEXT PRIMARY KEY, user TEXT NOT NULL, provider TEXT NOT NULL, name TEXT NOT NULL, host TEXT NOT NULL,
 username TEXT NOT NULL, verify_tls INTEGER NOT NULL DEFAULT 0, pc_cli_user TEXT NOT NULL DEFAULT '',
 pe_cli_user TEXT NOT NULL DEFAULT '', created REAL NOT NULL, updated REAL NOT NULL,
 UNIQUE(user, provider, host, username));
CREATE INDEX IF NOT EXISTS cluster_profiles_user ON cluster_profiles(user, updated DESC);
"""


class Store:
    def __init__(self, path: str) -> None:
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.execute("PRAGMA journal_mode=WAL")
        self._lock = threading.Lock()
        with self._lock:
            self._db.executescript(SCHEMA)
            cols = {r["name"] for r in self._db.execute("PRAGMA table_info(audit)")}
            if "cluster" not in cols:  # ältere Datenbank ohne Cluster-Spalte
                self._db.execute("ALTER TABLE audit ADD COLUMN cluster TEXT")
                self._db.commit()

    def close(self) -> None:
        self._db.close()

    # --- Passwortfreie Verbindungsprofile ----------------------------------------------------
    def connection_profile_save(
        self,
        user: str,
        provider: str,
        name: str,
        host: str,
        username: str,
        verify_tls: bool,
        pc_cli_user: str = "",
        pe_cli_user: str = "",
    ) -> dict[str, Any]:
        now = time.time()
        profile_id = uuid.uuid4().hex
        with self._lock:
            self._db.execute(
                """INSERT INTO cluster_profiles(id,user,provider,name,host,username,verify_tls,pc_cli_user,pe_cli_user,created,updated)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(user,provider,host,username) DO UPDATE SET
                   name=excluded.name,verify_tls=excluded.verify_tls,pc_cli_user=excluded.pc_cli_user,
                   pe_cli_user=excluded.pe_cli_user,updated=excluded.updated""",
                (
                    profile_id,
                    user,
                    provider,
                    name[:60],
                    host[:253],
                    username[:128],
                    int(verify_tls),
                    pc_cli_user[:64],
                    pe_cli_user[:64],
                    now,
                    now,
                ),
            )
            self._db.commit()
            row = self._db.execute(
                "SELECT id,provider,name,host,username,verify_tls,pc_cli_user,pe_cli_user,created,updated FROM cluster_profiles WHERE user=? AND provider=? AND host=? AND username=?",
                (user, provider, host[:253], username[:128]),
            ).fetchone()
        return {**dict(row), "verify_tls": bool(row["verify_tls"])}

    def connection_profile_list(self, user: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._db.execute(
                "SELECT id,provider,name,host,username,verify_tls,pc_cli_user,pe_cli_user,created,updated FROM cluster_profiles WHERE user=? ORDER BY updated DESC",
                (user,),
            ).fetchall()
        return [{**dict(row), "verify_tls": bool(row["verify_tls"])} for row in rows]

    def connection_profile_delete(self, user: str, profile_id: str) -> bool:
        with self._lock:
            cur = self._db.execute("DELETE FROM cluster_profiles WHERE id=? AND user=?", (profile_id, user))
            self._db.commit()
        return cur.rowcount > 0

    # --- Gespräche ---------------------------------------------------------------------------
    def create_conversation(self, user: str, title: str = "Neues Gespräch") -> str:
        cid, now = uuid.uuid4().hex, time.time()
        with self._lock:
            self._db.execute(
                "INSERT INTO conversations VALUES (?,?,?,?,?)", (cid, user, title[:80], now, now)
            )
            self._db.commit()
        return cid

    def get_conversation(self, user: str, cid: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._db.execute(
                "SELECT * FROM conversations WHERE id=? AND user=?", (cid, user)
            ).fetchone()
        return dict(row) if row else None

    def list_conversations(self, user: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._db.execute(
                "SELECT id,title,created,updated FROM conversations WHERE user=? ORDER BY updated DESC LIMIT 200",
                (user,),
            ).fetchall()
        return [dict(r) for r in rows]

    def delete_conversation(self, user: str, cid: str) -> bool:
        with self._lock:
            cur = self._db.execute("DELETE FROM conversations WHERE id=? AND user=?", (cid, user))
            self._db.commit()
        return cur.rowcount > 0

    def rename_conversation(self, user: str, cid: str, title: str) -> None:
        with self._lock:
            self._db.execute(
                "UPDATE conversations SET title=? WHERE id=? AND user=?", (title[:80], cid, user)
            )
            self._db.commit()

    def conversation_search(self, user: str, query: str, limit: int = 50) -> list[dict[str, Any]]:
        needle = f"%{query[:120]}%"
        with self._lock:
            rows = self._db.execute(
                "SELECT DISTINCT c.id,c.title,c.updated FROM conversations c JOIN messages m ON m.conv_id=c.id WHERE c.user=? AND (c.title LIKE ? OR m.content LIKE ?) ORDER BY c.updated DESC LIMIT ?",
                (user, needle, needle, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    # --- Nachrichten -------------------------------------------------------------------------
    def add_message(
        self,
        cid: str,
        role: str,
        content: str | None = None,
        *,
        tool_calls: list[dict] | None = None,
        tool_call_id: str | None = None,
        name: str | None = None,
    ) -> int:
        now = time.time()
        with self._lock:
            cur = self._db.execute(
                "INSERT INTO messages(conv_id,role,content,tool_calls,tool_call_id,name,created) VALUES (?,?,?,?,?,?,?)",
                (cid, role, content, json.dumps(tool_calls) if tool_calls else None, tool_call_id, name, now),
            )
            self._db.execute("UPDATE conversations SET updated=? WHERE id=?", (now, cid))
            self._db.commit()
            return int(cur.lastrowid)

    def messages(self, cid: str) -> list[dict[str, Any]]:
        """Nachrichten im OpenAI-Format (so wie sie ans Modell gehen)."""
        with self._lock:
            rows = self._db.execute("SELECT * FROM messages WHERE conv_id=? ORDER BY id", (cid,)).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            m: dict[str, Any] = {
                "role": r["role"],
                "content": r["content"] if r["content"] is not None else "",
            }
            if r["tool_calls"]:
                m["tool_calls"] = json.loads(r["tool_calls"])
            if r["tool_call_id"]:
                m["tool_call_id"] = r["tool_call_id"]
            if r["name"]:
                m["name"] = r["name"]
            m["_id"] = r["id"]
            out.append(m)
        return out

    def last_message_id(self, cid: str) -> int | None:
        with self._lock:
            row = self._db.execute(
                "SELECT id FROM messages WHERE conv_id=? ORDER BY id DESC LIMIT 1", (cid,)
            ).fetchone()
        return int(row["id"]) if row else None

    def tool_message_belongs(self, user: str, message_id: int) -> bool:
        with self._lock:
            row = self._db.execute(
                "SELECT 1 FROM messages m JOIN conversations c ON c.id=m.conv_id WHERE m.id=? AND c.user=? AND m.role='tool' AND m.name='ops_health_check'",
                (message_id, user),
            ).fetchone()
        return row is not None

    # --- Audit-Log für ändernde Aktionen (wird nie gelöscht, auch nicht mit dem Gespräch) ---------
    def audit_add(
        self,
        user: str,
        conv_id: str | None,
        tool: str,
        arguments: dict,
        preview: str,
        cluster: str | None = None,
    ) -> int:
        with self._lock:
            cur = self._db.execute(
                "INSERT INTO audit(ts,user,conv_id,tool,arguments,preview,cluster) VALUES (?,?,?,?,?,?,?)",
                (
                    time.time(),
                    user,
                    conv_id,
                    tool,
                    json.dumps(arguments, ensure_ascii=False),
                    preview,
                    cluster,
                ),
            )
            self._db.commit()
            return int(cur.lastrowid)

    def audit_update(self, audit_id: int, decision: str | None = None, outcome: str | None = None) -> None:
        with self._lock:
            if decision is not None:
                self._db.execute(
                    "UPDATE audit SET decision=?, decided=? WHERE id=?", (decision, time.time(), audit_id)
                )
            if outcome is not None:
                self._db.execute("UPDATE audit SET outcome=? WHERE id=?", (outcome[:2000], audit_id))
            self._db.commit()

    def audit_list(self, user: str, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._db.execute(
                "SELECT id,ts,tool,arguments,preview,decision,outcome,cluster FROM audit WHERE user=? ORDER BY id DESC LIMIT ?",
                (user, limit),
            ).fetchall()
        return [dict(r) for r in rows]

    # --- Token-Verbrauch (nur Zahlen, keine Inhalte) ------------------------------------------------
    def usage_add(self, row: dict[str, Any]) -> None:
        with self._lock:
            self._db.execute(
                "INSERT INTO usage(ts,user,prompt,completion,secs,tps,estimated,ok) VALUES (?,?,?,?,?,?,?,?)",
                (
                    row["ts"],
                    row["user"],
                    row["prompt"],
                    row["completion"],
                    row["secs"],
                    row["tps"],
                    int(row["estimated"]),
                    int(row["ok"]),
                ),
            )
            self._db.execute("DELETE FROM usage WHERE ts < ?", (time.time() - 40 * 86400,))
            self._db.commit()

    def usage_since(self, ts: float) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._db.execute(
                "SELECT ts,user,prompt,completion,secs,tps,estimated,ok FROM usage WHERE ts>=? ORDER BY ts",
                (ts,),
            ).fetchall()
        return [{**dict(r), "estimated": bool(r["estimated"]), "ok": bool(r["ok"])} for r in rows]

    # --- Gespeicherte Betriebsberichte (pro Benutzer isoliert) -----------------------------------
    def report_add(
        self, user: str, title: str, tool: str, content: str, cluster: str | None = None
    ) -> dict[str, Any]:
        created = time.time()
        with self._lock:
            cur = self._db.execute(
                "INSERT INTO reports(user,title,tool,content,cluster,created) VALUES (?,?,?,?,?,?)",
                (user, title[:120], tool[:80], content[:20000], cluster[:200] if cluster else None, created),
            )
            self._db.commit()
            return {
                "id": int(cur.lastrowid),
                "title": title[:120],
                "tool": tool[:80],
                "content": content[:20000],
                "cluster": cluster,
                "created": created,
            }

    def report_list(self, user: str, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._db.execute(
                "SELECT id,title,tool,content,cluster,created FROM reports WHERE user=? ORDER BY created DESC LIMIT ?",
                (user, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def message_search(self, user: str, query: str, limit: int = 50) -> list[dict[str, Any]]:
        needle = f"%{query[:120]}%"
        with self._lock:
            rows = self._db.execute(
                "SELECT m.id,m.conv_id,m.role,m.content,m.created,c.title FROM messages m JOIN conversations c ON c.id=m.conv_id WHERE c.user=? AND m.content LIKE ? ORDER BY m.id DESC LIMIT ?",
                (user, needle, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def feedback_add(self, user: str, message_id: int | None, rating: int, note: str = "") -> dict[str, Any]:
        created = time.time()
        with self._lock:
            if message_id is not None:
                row = self._db.execute(
                    "SELECT 1 FROM messages m JOIN conversations c ON c.id=m.conv_id WHERE m.id=? AND c.user=? AND m.role='assistant'",
                    (message_id, user),
                ).fetchone()
                if row is None:
                    raise ValueError("Antwort nicht gefunden")
            cur = self._db.execute(
                "INSERT INTO feedback(user,message_id,rating,note,created) VALUES (?,?,?,?,?)",
                (user, message_id, rating, note[:1000], created),
            )
            self._db.commit()
        return {"id": int(cur.lastrowid), "rating": rating, "note": note[:1000], "created": created}

    def favorite_add(self, user: str, label: str, prompt: str) -> dict[str, Any]:
        created = time.time()
        with self._lock:
            self._db.execute(
                "INSERT INTO favorites(user,label,prompt,created) VALUES (?,?,?,?) ON CONFLICT(user,prompt) DO UPDATE SET label=excluded.label",
                (user, label[:100], prompt[:8000], created),
            )
            self._db.commit()
            row = self._db.execute(
                "SELECT id,label,prompt,created FROM favorites WHERE user=? AND prompt=?",
                (user, prompt[:8000]),
            ).fetchone()
        return dict(row)

    def favorite_list(self, user: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._db.execute(
                "SELECT id,label,prompt,created FROM favorites WHERE user=? ORDER BY created DESC", (user,)
            ).fetchall()
        return [dict(row) for row in rows]

    def favorite_delete(self, user: str, favorite_id: int) -> bool:
        with self._lock:
            cur = self._db.execute("DELETE FROM favorites WHERE id=? AND user=?", (favorite_id, user))
            self._db.commit()
        return cur.rowcount > 0

    def trend_add(self, user: str, cluster: str, content: str) -> dict[str, Any]:
        created = time.time()
        with self._lock:
            cur = self._db.execute(
                "INSERT INTO trend_points(user,cluster,content,created) VALUES (?,?,?,?)",
                (user, cluster[:200], content[:20000], created),
            )
            self._db.commit()
        return {
            "id": int(cur.lastrowid),
            "cluster": cluster[:200],
            "content": content[:20000],
            "created": created,
        }

    def trend_list(self, user: str, cluster: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            if cluster:
                rows = self._db.execute(
                    "SELECT id,cluster,content,created FROM trend_points WHERE user=? AND cluster=? ORDER BY created DESC LIMIT ?",
                    (user, cluster, limit),
                ).fetchall()
            else:
                rows = self._db.execute(
                    "SELECT id,cluster,content,created FROM trend_points WHERE user=? ORDER BY created DESC LIMIT ?",
                    (user, limit),
                ).fetchall()
        return [dict(row) for row in rows]

    def schedule_add(
        self, user: str, label: str, prompt: str, cadence: str, cluster: str | None
    ) -> dict[str, Any]:
        created = time.time()
        with self._lock:
            cur = self._db.execute(
                "INSERT INTO report_schedules(user,label,prompt,cadence,cluster,created) VALUES (?,?,?,?,?,?)",
                (user, label[:100], prompt[:8000], cadence, cluster[:200] if cluster else None, created),
            )
            self._db.commit()
            return {
                "id": int(cur.lastrowid),
                "label": label[:100],
                "prompt": prompt[:8000],
                "cadence": cadence,
                "cluster": cluster,
                "enabled": True,
                "created": created,
            }

    def schedule_list(self, user: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._db.execute(
                "SELECT id,label,prompt,cadence,cluster,enabled,created FROM report_schedules WHERE user=? ORDER BY created DESC",
                (user,),
            ).fetchall()
        return [{**dict(row), "enabled": bool(row["enabled"])} for row in rows]

    def schedule_delete(self, user: str, schedule_id: int) -> bool:
        with self._lock:
            cur = self._db.execute("DELETE FROM report_schedules WHERE id=? AND user=?", (schedule_id, user))
            self._db.commit()
        return cur.rowcount > 0
