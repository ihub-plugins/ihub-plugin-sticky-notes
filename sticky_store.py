"""Local-first SQLite storage and checklist utilities for ihub-plugin-sticky-notes.

Zero third-party dependencies — stdlib only (`sqlite3`, `json`, `re`, `threading`, `time`).
"""

from __future__ import annotations

from contextlib import contextmanager

import json
import os
import pathlib
import re
import sqlite3
import threading
import time
from typing import Any, Iterator

VALID_COLORS = ("butter", "sage", "mist", "blush", "lavender", "paper")
VALID_PATTERNS = ("plain", "dots", "ruled")
VALID_SPANS = ("sm", "md", "lg")

_CHECK_RE = re.compile(r"^(\s*[-*]\s*\[)([ xX])(\]\s*)(.*)$")


def _config_root() -> pathlib.Path:
    raw = os.environ.get("IHUB_CONFIG_DIR", "").strip()
    if raw:
        return pathlib.Path(raw).expanduser()
    return pathlib.Path.home() / ".ihub"


def data_dir() -> pathlib.Path:
    root = _config_root() / "data" / "sticky-notes"
    root.mkdir(parents=True, exist_ok=True)
    return root


def db_path() -> pathlib.Path:
    return data_dir() / "notes.db"


def host_theme() -> str:
    """Read ihub's current light/dark theme from wall.yaml or settings.json if present."""
    cfg = _config_root()
    wall = cfg / "wall.yaml"
    if wall.is_file():
        try:
            text = wall.read_text(encoding="utf-8", errors="ignore")
            m = re.search(r"^\s*theme\s*:\s*['\"]?(light|dark)['\"]?\s*$", text, re.MULTILINE | re.IGNORECASE)
            if m:
                return m.group(1).lower()
        except OSError:
            pass
    settings = cfg / "settings.json"
    if settings.is_file():
        try:
            obj = json.loads(settings.read_text(encoding="utf-8"))
            for key in ("theme", "ui_theme", "color_scheme"):
                val = str(obj.get(key, "")).lower()
                if val in ("light", "dark"):
                    return val
        except (OSError, ValueError):
            pass
    return ""


def read_plugin_config() -> dict[str, Any]:
    defaults: dict[str, Any] = {
        "default_color": "butter",
        "default_pattern": "plain",
        "max_wall_notes": 8,
    }
    settings_file = _config_root() / "settings.json"
    if settings_file.is_file():
        try:
            raw = json.loads(settings_file.read_text(encoding="utf-8"))
            section = ((raw.get("plugins") or {}).get("sticky-notes") or {}) if isinstance(raw, dict) else {}
            if isinstance(section, dict):
                if str(section.get("default_color", "")) in VALID_COLORS:
                    defaults["default_color"] = str(section["default_color"])
                if str(section.get("default_pattern", "")) in VALID_PATTERNS:
                    defaults["default_pattern"] = str(section["default_pattern"])
                if section.get("max_wall_notes") is not None:
                    try:
                        defaults["max_wall_notes"] = max(1, min(20, int(section["max_wall_notes"])))
                    except (TypeError, ValueError):
                        pass
        except (OSError, ValueError):
            pass
    return defaults


def parse_checklist(content: str) -> dict[str, Any]:
    """Extract checklist statistics and structured lines from note text."""
    lines = (content or "").splitlines()
    total = 0
    done = 0
    items: list[dict[str, Any]] = []
    for idx, line in enumerate(lines):
        m = _CHECK_RE.match(line)
        if m:
            checked = m.group(2).lower() == "x"
            total += 1
            if checked:
                done += 1
            items.append({"line": idx, "checked": checked, "text": m.group(4).strip()})
    return {"total": total, "done": done, "items": items}


def toggle_checklist_line(content: str, line_index: int) -> str:
    lines = (content or "").splitlines()
    if line_index < 0 or line_index >= len(lines):
        return content
    m = _CHECK_RE.match(lines[line_index])
    if not m:
        return content
    next_mark = " " if m.group(2).lower() == "x" else "x"
    lines[line_index] = f"{m.group(1)}{next_mark}{m.group(3)}{m.group(4)}"
    return "\n".join(lines)


def _clean_color(color: str | None, fallback: str = "butter") -> str:
    val = str(color or "").strip().lower()
    return val if val in VALID_COLORS else fallback


def _clean_pattern(pattern: str | None, fallback: str = "plain") -> str:
    val = str(pattern or "").strip().lower()
    return val if val in VALID_PATTERNS else fallback


def _clean_span(span: str | None, fallback: str = "sm") -> str:
    val = str(span or "").strip().lower()
    return val if val in VALID_SPANS else fallback


def _clean_tags(tags: list[str] | None) -> list[str]:
    if not tags:
        return []
    seen: list[str] = []
    for t in tags:
        s = str(t).strip()
        if s and s not in seen:
            seen.append(s[:24])
        if len(seen) >= 10:
            break
    return seen


def _make_preview(content: str, limit: int = 160) -> str:
    lines = [re.sub(r"^[-*]\s*\[[ xX]\]\s*", "• ", ln.strip()) for ln in (content or "").splitlines() if ln.strip()]
    joined = " · ".join(lines)
    if len(joined) <= limit:
        return joined
    return joined[: limit - 1] + "…"


class StickyStore:
    def __init__(self, database_path: pathlib.Path | None = None):
        self._db_path = database_path or db_path()
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        return conn

    @contextmanager
    def _session(self) -> Iterator[sqlite3.Connection]:
        """连接用一次就关：sqlite3 的 with 只提交事务，不会关闭连接。"""
        conn = self._connect()
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._lock, self._session() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sticky_notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL DEFAULT '',
                    content TEXT NOT NULL DEFAULT '',
                    color TEXT NOT NULL DEFAULT 'butter',
                    pattern TEXT NOT NULL DEFAULT 'plain',
                    on_wall INTEGER NOT NULL DEFAULT 1,
                    span TEXT NOT NULL DEFAULT 'sm',
                    pinned INTEGER NOT NULL DEFAULT 0,
                    archived INTEGER NOT NULL DEFAULT 0,
                    tags_json TEXT NOT NULL DEFAULT '[]',
                    sort_order INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_sticky_active ON sticky_notes(archived, pinned DESC, on_wall DESC, updated_at DESC)"
            )

    def _row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        try:
            tags = json.loads(row["tags_json"] or "[]")
            if not isinstance(tags, list):
                tags = []
        except ValueError:
            tags = []
        content = str(row["content"] or "")
        checklist = parse_checklist(content)
        return {
            "id": int(row["id"]),
            "title": str(row["title"] or ""),
            "content": content,
            "preview": _make_preview(content),
            "color": _clean_color(row["color"]),
            "pattern": _clean_pattern(row["pattern"]),
            "on_wall": bool(row["on_wall"]),
            "span": _clean_span(row["span"]),
            "pinned": bool(row["pinned"]),
            "archived": bool(row["archived"]),
            "tags": [str(t) for t in tags if str(t).strip()],
            "checklist": {"total": checklist["total"], "done": checklist["done"]},
            "created_at": float(row["created_at"]),
            "updated_at": float(row["updated_at"]),
        }

    def create_note(
        self,
        *,
        title: str = "",
        content: str = "",
        color: str | None = None,
        pattern: str | None = None,
        on_wall: bool = True,
        span: str | None = None,
        pinned: bool = False,
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        cfg = read_plugin_config()
        clean_title = (title or "").strip()[:80]
        clean_content = content or ""
        if not clean_title and not clean_content.strip():
            raise ValueError("Note title or content is required")
        now = time.time()
        with self._lock, self._session() as conn:
            cur = conn.execute(
                """
                INSERT INTO sticky_notes (
                    title, content, color, pattern, on_wall, span,
                    pinned, archived, tags_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
                """,
                (
                    clean_title,
                    clean_content,
                    _clean_color(color, cfg["default_color"]),
                    _clean_pattern(pattern, cfg["default_pattern"]),
                    1 if on_wall else 0,
                    _clean_span(span, "sm"),
                    1 if pinned else 0,
                    json.dumps(_clean_tags(tags), ensure_ascii=False),
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM sticky_notes WHERE id = ?", (cur.lastrowid,)).fetchone()
            return self._row_to_dict(row)

    def get_note(self, note_id: int) -> dict[str, Any] | None:
        with self._lock, self._session() as conn:
            row = conn.execute("SELECT * FROM sticky_notes WHERE id = ?", (note_id,)).fetchone()
            return self._row_to_dict(row) if row is not None else None

    def list_notes(
        self,
        *,
        q: str = "",
        color: str = "",
        on_wall: bool | None = None,
        archived: bool = False,
        limit: int = 100,
    ) -> dict[str, Any]:
        clauses = ["archived = ?"]
        params: list[Any] = [1 if archived else 0]
        if color and color in VALID_COLORS:
            clauses.append("color = ?")
            params.append(color)
        if on_wall is True:
            clauses.append("on_wall = 1")
        elif on_wall is False:
            clauses.append("on_wall = 0")
        if q.strip():
            like = f"%{q.strip()}%"
            clauses.append("(title LIKE ? OR content LIKE ? OR tags_json LIKE ?)")
            params.extend([like, like, like])

        where = f"WHERE {' AND '.join(clauses)}"
        with self._lock, self._session() as conn:
            rows = conn.execute(
                f"""
                SELECT * FROM sticky_notes
                {where}
                ORDER BY pinned DESC, on_wall DESC, updated_at DESC
                LIMIT ?
                """,
                [*params, limit],
            ).fetchall()
            active_total = int(conn.execute("SELECT COUNT(*) FROM sticky_notes WHERE archived = 0").fetchone()[0])
            wall_total = int(
                conn.execute("SELECT COUNT(*) FROM sticky_notes WHERE archived = 0 AND on_wall = 1").fetchone()[0]
            )
            archived_total = int(conn.execute("SELECT COUNT(*) FROM sticky_notes WHERE archived = 1").fetchone()[0])

        return {
            "counts": {
                "active": active_total,
                "wall": wall_total,
                "archived": archived_total,
            },
            "items": [self._row_to_dict(r) for r in rows],
        }

    def wall_notes(self, limit: int = 8) -> list[dict[str, Any]]:
        with self._lock, self._session() as conn:
            rows = conn.execute(
                """
                SELECT * FROM sticky_notes
                WHERE archived = 0 AND on_wall = 1
                ORDER BY pinned DESC, updated_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [self._row_to_dict(r) for r in rows]

    def update_note(
        self,
        note_id: int,
        *,
        title: str | None = None,
        content: str | None = None,
        color: str | None = None,
        pattern: str | None = None,
        on_wall: bool | None = None,
        span: str | None = None,
        pinned: bool | None = None,
        archived: bool | None = None,
        tags: list[str] | None = None,
    ) -> dict[str, Any] | None:
        with self._lock, self._session() as conn:
            row = conn.execute("SELECT * FROM sticky_notes WHERE id = ?", (note_id,)).fetchone()
            if row is None:
                return None

            new_title = row["title"] if title is None else title.strip()[:80]
            new_content = row["content"] if content is None else content
            new_color = row["color"] if color is None else _clean_color(color, row["color"])
            new_pattern = row["pattern"] if pattern is None else _clean_pattern(pattern, row["pattern"])
            new_on_wall = row["on_wall"] if on_wall is None else (1 if on_wall else 0)
            new_span = row["span"] if span is None else _clean_span(span, row["span"])
            new_pinned = row["pinned"] if pinned is None else (1 if pinned else 0)
            new_archived = row["archived"] if archived is None else (1 if archived else 0)
            if new_archived:
                new_on_wall = 0
            new_tags = row["tags_json"] if tags is None else json.dumps(_clean_tags(tags), ensure_ascii=False)

            conn.execute(
                """
                UPDATE sticky_notes
                SET title = ?, content = ?, color = ?, pattern = ?, on_wall = ?, span = ?,
                    pinned = ?, archived = ?, tags_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    new_title,
                    new_content,
                    new_color,
                    new_pattern,
                    new_on_wall,
                    new_span,
                    new_pinned,
                    new_archived,
                    new_tags,
                    time.time(),
                    note_id,
                ),
            )
            updated = conn.execute("SELECT * FROM sticky_notes WHERE id = ?", (note_id,)).fetchone()
            return self._row_to_dict(updated)

    def toggle_check(self, note_id: int, line_index: int) -> dict[str, Any] | None:
        with self._lock, self._session() as conn:
            row = conn.execute("SELECT * FROM sticky_notes WHERE id = ?", (note_id,)).fetchone()
            if row is None:
                return None
            next_content = toggle_checklist_line(str(row["content"] or ""), int(line_index))
            conn.execute(
                "UPDATE sticky_notes SET content = ?, updated_at = ? WHERE id = ?",
                (next_content, time.time(), note_id),
            )
            updated = conn.execute("SELECT * FROM sticky_notes WHERE id = ?", (note_id,)).fetchone()
            return self._row_to_dict(updated)

    def delete_note(self, note_id: int) -> bool:
        with self._lock, self._session() as conn:
            cur = conn.execute("DELETE FROM sticky_notes WHERE id = ?", (note_id,))
            return bool(cur.rowcount)
