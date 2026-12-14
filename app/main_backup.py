
"""Bug Tracker Lite: FastAPI + SQLite + Supabase Authentication."""

import os
import sqlite3
from contextlib import asynccontextmanager, closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.auth_routes import router as auth_router


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

DB_PATH = os.environ.get("BT_DB", "bugtracker.db")
STATIC = Path(__file__).parent / "static"

Status = Literal[
    "OPEN", "IN_PROGRESS", "RESOLVED", "REOPENED", "CLOSED"
]

Level = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]

Role = Literal["REPORTER", "DEVELOPER", "ADMIN"]


# --------------------------------------------------
# BUG WORKFLOW
# --------------------------------------------------

TRANSITIONS = {
    "OPEN": {"IN_PROGRESS"},
    "IN_PROGRESS": {"RESOLVED"},
    "RESOLVED": {"CLOSED", "REOPENED"},
    "REOPENED": {"IN_PROGRESS"},
    "CLOSED": set(),
}


# --------------------------------------------------
# SQLITE SCHEMA (EXISTING BUG MODULE)
# --------------------------------------------------

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bugs (
    bug_id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    description TEXT,
    steps TEXT,
    severity TEXT NOT NULL,
    priority TEXT NOT NULL,
    status TEXT NOT NULL,
    reporter_id INTEGER NOT NULL REFERENCES users(user_id),
    assignee_id INTEGER REFERENCES users(user_id),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS comments (
    comment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    bug_id INTEGER NOT NULL REFERENCES bugs(bug_id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(user_id),
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS history (
    history_id INTEGER PRIMARY KEY AUTOINCREMENT,
    bug_id INTEGER NOT NULL REFERENCES bugs(bug_id) ON DELETE CASCADE,
    changed_by INTEGER NOT NULL REFERENCES users(user_id),
    field TEXT NOT NULL,
    old_value TEXT,
    new_value TEXT,
    changed_at TEXT NOT NULL
);
"""


# --------------------------------------------------
# DATABASE CONNECTION
# --------------------------------------------------

def db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_user(c, uid: int):
    row = c.execute(
        "SELECT * FROM users WHERE user_id=?",
        (uid,)
    ).fetchone()

    if not row:
        raise HTTPException(404, f"User {uid} not found")

    return row


def get_bug(c, bug_id: int):
    row = c.execute(
        "SELECT * FROM bugs WHERE bug_id=?",
        (bug_id,)
    ).fetchone()

    if not row:
        raise HTTPException(404, f"Bug {bug_id} not found")

    return row


# --------------------------------------------------
# FASTAPI APPLICATION
# --------------------------------------------------

@asynccontextmanager
async def lifespan(_app):
    with closing(db()) as c:
        c.executescript(SCHEMA)
    yield


app = FastAPI(
    title="Bug Tracker Lite",
    description="Lightweight issue tracking system",
    version="2.0.0",
    lifespan=lifespan
)


# --------------------------------------------------
# AUTHENTICATION ROUTES
# --------------------------------------------------

app.include_router(auth_router)


# --------------------------------------------------
# PYDANTIC MODELS
# --------------------------------------------------

class UserIn(BaseModel):
    name: str = Field(min_length=1)
    email: str = Field(min_length=3)
    role: Role


class BugIn(BaseModel):
    title: str = Field(min_length=3)
    description: str = ""
    steps: str = ""
    severity: Level = "MEDIUM"
    priority: Level = "MEDIUM"
    reporter_id: int
    assignee_id: Optional[int] = None


class BugUpdate(BaseModel):
    actor_id: int
    status: Optional[Status] = None
    assignee_id: Optional[int] = None
    priority: Optional[Level] = None
    severity: Optional[Level] = None


class CommentIn(BaseModel):
    user_id: int
    text: str = Field(min_length=1)


# --------------------------------------------------
# FRONTEND
# --------------------------------------------------

@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html")


# --------------------------------------------------
# USER MANAGEMENT
# --------------------------------------------------

@app.post("/users", status_code=201)
def create_user(u: UserIn):
    with closing(db()) as c, c:
        try:
            cur = c.execute(
                """
                INSERT INTO users (name, email, role)
                VALUES (?, ?, ?)
                """,
                (u.name, u.email.lower(), u.role)
            )

        except sqlite3.IntegrityError:
            raise HTTPException(409, "Email already registered")

        return dict(get_user(c, cur.lastrowid))


@app.get("/users")
def list_users():
    with closing(db()) as c:
        return [
            dict(r)
            for r in c.execute(
                "SELECT * FROM users ORDER BY name"
            )
        ]


# --------------------------------------------------
# BUG MANAGEMENT
# --------------------------------------------------

@app.post("/bugs", status_code=201)
def create_bug(b: BugIn):
    with closing(db()) as c, c:

        get_user(c, b.reporter_id)

        if b.assignee_id is not None:
            get_user(c, b.assignee_id)

        ts = now()

        cur = c.execute(
            """
            INSERT INTO bugs (
                title, description, steps,
                severity, priority, status,
                reporter_id, assignee_id,
                created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, 'OPEN', ?, ?, ?, ?)
            """,
            (
                b.title,
                b.description,
                b.steps,
                b.severity,
                b.priority,
                b.reporter_id,
                b.assignee_id,
                ts,
                ts
            )
        )

        return dict(get_bug(c, cur.lastrowid))


@app.get("/bugs")
def list_bugs(
    status: Optional[Status] = None,
    priority: Optional[Level] = None,
    assignee_id: Optional[int] = None,
    q: Optional[str] = None
):

    sql = "SELECT * FROM bugs WHERE 1=1"
    args = []

    for col, val in (
        ("status", status),
        ("priority", priority),
        ("assignee_id", assignee_id)
    ):
        if val is not None:
            sql += f" AND {col}=?"
            args.append(val)

    if q:
        sql += " AND (title LIKE ? OR description LIKE ?)"
        args += [f"%{q}%", f"%{q}%"]

    sql += " ORDER BY updated_at DESC, bug_id DESC"

    with closing(db()) as c:
        return [
            dict(r)
            for r in c.execute(sql, args)
        ]


@app.get("/bugs/{bug_id}")
def bug_detail(bug_id: int):
    with closing(db()) as c:

        bug = dict(get_bug(c, bug_id))

        bug["comments"] = [
            dict(r)
            for r in c.execute(
                """
                SELECT cm.*, u.name AS author
                FROM comments cm
                JOIN users u USING(user_id)
                WHERE bug_id=?
                ORDER BY comment_id
                """,
                (bug_id,)
            )
        ]

        bug["history"] = [
            dict(r)
            for r in c.execute(
                """
                SELECT h.*, u.name AS actor
                FROM history h
                JOIN users u ON u.user_id=h.changed_by
                WHERE bug_id=?
                ORDER BY history_id
                """,
                (bug_id,)
            )
        ]

        bug["allowed_next"] = sorted(
            TRANSITIONS[bug["status"]]
        )

        return bug


@app.patch("/bugs/{bug_id}")
def update_bug(bug_id: int, upd: BugUpdate):

    with closing(db()) as c, c:

        bug = get_bug(c, bug_id)
        get_user(c, upd.actor_id)

        changes = upd.model_dump(
            exclude_unset=True,
            exclude={"actor_id"}
        )

        new_status = changes.get("status")

        if (
            new_status
            and new_status != bug["status"]
            and new_status not in TRANSITIONS[bug["status"]]
        ):
            raise HTTPException(
                400,
                f"Cannot move bug from {bug['status']} to {new_status}"
            )

        if changes.get("assignee_id") is not None:
            get_user(c, changes["assignee_id"])

        ts = now()

        for field, new in changes.items():

            old = bug[field]

            if old == new:
                continue

            c.execute(
                f"""
                UPDATE bugs
                SET {field}=?, updated_at=?
                WHERE bug_id=?
                """,
                (new, ts, bug_id)
            )

            c.execute(
                """
                INSERT INTO history (
                    bug_id, changed_by, field,
                    old_value, new_value, changed_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    bug_id,
                    upd.actor_id,
                    field,
                    None if old is None else str(old),
                    None if new is None else str(new),
                    ts
                )
            )

    return bug_detail(bug_id)


# --------------------------------------------------
# DELETE BUG (ADMIN ONLY IN EXISTING IMPLEMENTATION)
# --------------------------------------------------

@app.delete("/bugs/{bug_id}", status_code=204)
def delete_bug(bug_id: int, actor_id: int):

    with closing(db()) as c, c:

        get_bug(c, bug_id)

        if get_user(c, actor_id)["role"] != "ADMIN":
            raise HTTPException(
                403,
                "Only admins can delete bugs"
            )

        c.execute(
            "DELETE FROM bugs WHERE bug_id=?",
            (bug_id,)
        )


# --------------------------------------------------
# COMMENTS
# --------------------------------------------------

@app.post("/bugs/{bug_id}/comments", status_code=201)
def add_comment(bug_id: int, cm: CommentIn):

    with closing(db()) as c, c:

        get_bug(c, bug_id)
        get_user(c, cm.user_id)

        cur = c.execute(
            """
            INSERT INTO comments (
                bug_id, user_id, text, created_at
            )
            VALUES (?, ?, ?, ?)
            """,
            (bug_id, cm.user_id, cm.text, now())
        )

        return dict(
            c.execute(
                "SELECT * FROM comments WHERE comment_id=?",
                (cur.lastrowid,)
            ).fetchone()
        )


# --------------------------------------------------
# DASHBOARD STATISTICS
# --------------------------------------------------

@app.get("/stats")
def stats():

    with closing(db()) as c:

        by = lambda col: {
            r[0]: r[1]
            for r in c.execute(
                f"SELECT {col}, COUNT(*) FROM bugs GROUP BY {col}"
            )
        }

        return {
            "total": c.execute(
                "SELECT COUNT(*) FROM bugs"
            ).fetchone()[0],

            "by_status": by("status"),
            "by_priority": by("priority")
        }
