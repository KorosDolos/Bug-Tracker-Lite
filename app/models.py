from sqlalchemy import Column, BigInteger, Text, String, DateTime, ForeignKey, text
from sqlalchemy.dialects.postgresql import UUID
from app.database import Base


class User(Base):
    __tablename__ = "users"

    user_id = Column(BigInteger, primary_key=True)
    auth_uid = Column(UUID(as_uuid=True), unique=True)
    name = Column(Text, nullable=False)
    email = Column(Text, unique=True, nullable=False)
    role = Column(Text, nullable=False, server_default="REPORTER")


class Bug(Base):
    __tablename__ = "bugs"

    bug_id = Column(BigInteger, primary_key=True)
    title = Column(Text, nullable=False)
    description = Column(Text)
    steps = Column(Text)
    severity = Column(Text, nullable=False)
    priority = Column(Text, nullable=False)
    status = Column(Text, nullable=False, server_default="OPEN")
    reporter_id = Column(BigInteger, ForeignKey("users.user_id"))
    assignee_id = Column(BigInteger, ForeignKey("users.user_id"))
    created_at = Column(DateTime(timezone=True), server_default=text("NOW()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("NOW()"))


class Comment(Base):
    __tablename__ = "comments"

    comment_id = Column(BigInteger, primary_key=True)
    bug_id = Column(BigInteger, ForeignKey("bugs.bug_id", ondelete="CASCADE"))
    user_id = Column(BigInteger, ForeignKey("users.user_id"))
    comment_text = Column("text", Text, nullable=False)
    
    created_at = Column(DateTime(timezone=True), server_default=text("NOW()"))


class History(Base):
    __tablename__ = "history"

    history_id = Column(BigInteger, primary_key=True)
    bug_id = Column(BigInteger, ForeignKey("bugs.bug_id", ondelete="CASCADE"))
    changed_by = Column(BigInteger, ForeignKey("users.user_id"))
    field = Column(Text, nullable=False)
    old_value = Column(Text)
    new_value = Column(Text)
    changed_at = Column(DateTime(timezone=True), server_default=text("NOW()"))
