import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.auth_routes import router as auth_router
from app.database import get_db
from app.models import Bug, Comment, History, User


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

STATIC = Path(__file__).parent / "static"

Status = Literal[
    "OPEN", "IN_PROGRESS", "RESOLVED", "REOPENED", "CLOSED"
]
Level = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
Role = Literal["REPORTER", "DEVELOPER", "ADMIN"]

TRANSITIONS = {
    "OPEN": {"IN_PROGRESS"},
    "IN_PROGRESS": {"RESOLVED"},
    "RESOLVED": {"CLOSED", "REOPENED"},
    "REOPENED": {"IN_PROGRESS"},
    "CLOSED": set(),
}


# --------------------------------------------------
# FASTAPI APPLICATION
# --------------------------------------------------

@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Supabase tables are created in the Supabase SQL Editor.
    # Do not create a local SQLite database here.
    yield


app = FastAPI(
    title="Bug Tracker Lite",
    description="Lightweight issue tracking system",
    version="3.0.0",
    lifespan=lifespan,
)

app.include_router(auth_router)


# --------------------------------------------------
# PYDANTIC REQUEST MODELS
# --------------------------------------------------

class BugIn(BaseModel):
    title: str = Field(min_length=3)
    description: str = ""
    steps: str = ""
    severity: Level = "MEDIUM"
    priority: Level = "MEDIUM"
    # reporter_id is deliberately not accepted.
    # The reporter is taken from the verified Supabase login token.
    assignee_id: Optional[int] = None


class BugUpdate(BaseModel):
    # actor_id is deliberately not accepted.
    # The actor is taken from the verified Supabase login token.
    status: Optional[Status] = None
    assignee_id: Optional[int] = None
    priority: Optional[Level] = None
    severity: Optional[Level] = None


class CommentIn(BaseModel):
    # user_id is deliberately not accepted.
    # The author is taken from the verified Supabase login token.
    text: str = Field(min_length=1)


# --------------------------------------------------
# AUTHENTICATION / AUTHORIZATION HELPERS
# --------------------------------------------------

def get_profile(db: Session, auth_user) -> User:
    """Return the local profile linked to the verified Supabase Auth user."""
    try:
        auth_uid = UUID(str(auth_user.id))
    except (AttributeError, TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authenticated user",
        )

    profile = db.query(User).filter(User.auth_uid == auth_uid).first()
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User profile not found. Please register or contact an administrator.",
        )
    return profile


def require_role(user: User, *allowed_roles: str) -> None:
    if user.role not in allowed_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to perform this action",
        )


def get_bug_or_404(db: Session, bug_id: int) -> Bug:
    bug = db.query(Bug).filter(Bug.bug_id == bug_id).first()
    if not bug:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Bug {bug_id} not found",
        )
    return bug


def get_user_or_404(db: Session, user_id: int) -> User:
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User {user_id} not found",
        )
    return user


def bug_to_dict(bug: Bug) -> dict:
    return {
        "bug_id": bug.bug_id,
        "title": bug.title,
        "description": bug.description,
        "steps": bug.steps,
        "severity": bug.severity,
        "priority": bug.priority,
        "status": bug.status,
        "reporter_id": bug.reporter_id,
        "assignee_id": bug.assignee_id,
        "created_at": bug.created_at,
        "updated_at": bug.updated_at,
    }


# --------------------------------------------------
# FRONTEND
# --------------------------------------------------

@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html")


# --------------------------------------------------
# USER MANAGEMENT
# --------------------------------------------------

@app.get("/users")
def list_users(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    # Only authenticated users can view the user directory.
    get_profile(db, current_user)

    users = db.query(User).order_by(User.name).all()
    return [
        {
            "user_id": user.user_id,
            "name": user.name,
            "email": user.email,
            "role": user.role,
        }
        for user in users
    ]


# --------------------------------------------------
# BUG MANAGEMENT
# --------------------------------------------------

@app.post("/bugs", status_code=status.HTTP_201_CREATED)
def create_bug(
    b: BugIn,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    reporter = get_profile(db, current_user)

    if b.assignee_id is not None:
        assignee = get_user_or_404(db, b.assignee_id)
        if assignee.role not in ("DEVELOPER", "ADMIN"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Bugs can only be assigned to a developer or admin",
            )

    bug = Bug(
        title=b.title,
        description=b.description,
        steps=b.steps,
        severity=b.severity,
        priority=b.priority,
        status="OPEN",
        reporter_id=reporter.user_id,
        assignee_id=b.assignee_id,
    )

    try:
        db.add(bug)
        db.commit()
        db.refresh(bug)
        return bug_to_dict(bug)
    except Exception:
        db.rollback()
        raise


@app.get("/bugs")
def list_bugs(
    status: Optional[Status] = None,
    priority: Optional[Level] = None,
    assignee_id: Optional[int] = None,
    q: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    get_profile(db, current_user)

    query = db.query(Bug)

    if status is not None:
        query = query.filter(Bug.status == status)
    if priority is not None:
        query = query.filter(Bug.priority == priority)
    if assignee_id is not None:
        query = query.filter(Bug.assignee_id == assignee_id)
    if q:
        search = f"%{q}%"
        query = query.filter(
            Bug.title.ilike(search) | Bug.description.ilike(search)
        )

    bugs = query.order_by(
        Bug.updated_at.desc(), Bug.bug_id.desc()
    ).all()
    return [bug_to_dict(bug) for bug in bugs]


@app.get("/bugs/{bug_id}")
def bug_detail(
    bug_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    get_profile(db, current_user)
    bug = get_bug_or_404(db, bug_id)
    result = bug_to_dict(bug)

    comments = (
        db.query(Comment, User.name)
        .join(User, User.user_id == Comment.user_id)
        .filter(Comment.bug_id == bug_id)
        .order_by(Comment.comment_id)
        .all()
    )
    result["comments"] = [
        {
            "comment_id": comment.comment_id,
            "bug_id": comment.bug_id,
            "user_id": comment.user_id,
            "text": comment.comment_text,
            "created_at": comment.created_at,
            "author": author_name,
        }
        for comment, author_name in comments
    ]

    history_rows = (
        db.query(History, User.name)
        .join(User, User.user_id == History.changed_by)
        .filter(History.bug_id == bug_id)
        .order_by(History.history_id)
        .all()
    )
    result["history"] = [
        {
            "history_id": entry.history_id,
            "bug_id": entry.bug_id,
            "changed_by": entry.changed_by,
            "field": entry.field,
            "old_value": entry.old_value,
            "new_value": entry.new_value,
            "changed_at": entry.changed_at,
            "actor": actor_name,
        }
        for entry, actor_name in history_rows
    ]

    result["allowed_next"] = sorted(TRANSITIONS.get(bug.status, set()))
    return result


@app.patch("/bugs/{bug_id}")
def update_bug(
    bug_id: int,
    upd: BugUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    actor = get_profile(db, current_user)
    require_role(actor, "DEVELOPER", "ADMIN")

    bug = get_bug_or_404(db, bug_id)
    changes = upd.model_dump(exclude_unset=True)

    new_status = changes.get("status")
    if (
        new_status is not None
        and new_status != bug.status
        and new_status not in TRANSITIONS.get(bug.status, set())
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot move bug from {bug.status} to {new_status}",
        )

    if "assignee_id" in changes and changes["assignee_id"] is not None:
        assignee = get_user_or_404(db, changes["assignee_id"])
        if assignee.role not in ("DEVELOPER", "ADMIN"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Bugs can only be assigned to a developer or admin",
            )

    allowed_fields = {"status", "assignee_id", "priority", "severity"}
    timestamp = datetime.now(timezone.utc)

    try:
        for field, new_value in changes.items():
            if field not in allowed_fields:
                continue

            old_value = getattr(bug, field)
            if old_value == new_value:
                continue

            setattr(bug, field, new_value)
            bug.updated_at = timestamp

            history_entry = History(
                bug_id=bug.bug_id,
                changed_by=actor.user_id,
                field=field,
                old_value=None if old_value is None else str(old_value),
                new_value=None if new_value is None else str(new_value),
            )
            db.add(history_entry)

        db.commit()
        db.refresh(bug)
    except Exception:
        db.rollback()
        raise

    return bug_detail(bug_id, db, current_user)


# --------------------------------------------------
# DELETE BUG (ADMIN ONLY)
# --------------------------------------------------

@app.delete("/bugs/{bug_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_bug(
    bug_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    actor = get_profile(db, current_user)
    require_role(actor, "ADMIN")
    bug = get_bug_or_404(db, bug_id)

    try:
        db.delete(bug)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return None


# --------------------------------------------------
# COMMENTS
# --------------------------------------------------

@app.post(
    "/bugs/{bug_id}/comments",
    status_code=status.HTTP_201_CREATED,
)
def add_comment(
    bug_id: int,
    cm: CommentIn,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    author = get_profile(db, current_user)
    get_bug_or_404(db, bug_id)

    comment = Comment(
        bug_id=bug_id,
        user_id=author.user_id,
        comment_text=cm.text,
    )

    try:
        db.add(comment)
        db.commit()
        db.refresh(comment)
        return {
            "comment_id": comment.comment_id,
            "bug_id": comment.bug_id,
            "user_id": comment.user_id,
            "text": comment.comment_text,
            "created_at": comment.created_at,
        }
    except Exception:
        db.rollback()
        raise


# --------------------------------------------------
# DASHBOARD STATISTICS
# --------------------------------------------------

@app.get("/stats")
def stats(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    get_profile(db, current_user)

    total = db.query(func.count(Bug.bug_id)).scalar() or 0

    status_rows = (
        db.query(Bug.status, func.count(Bug.bug_id))
        .group_by(Bug.status)
        .all()
    )
    priority_rows = (
        db.query(Bug.priority, func.count(Bug.bug_id))
        .group_by(Bug.priority)
        .all()
    )

    return {
        "total": total,
        "by_status": {key: count for key, count in status_rows},
        "by_priority": {key: count for key, count in priority_rows},
    }
