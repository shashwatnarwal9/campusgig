"""Bytes for uploaded files when STORAGE_BACKEND=database (FR-5.8, migration 0010)."""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, LargeBinary, Text, text
from sqlalchemy.orm import Mapped, deferred, mapped_column

from app.db.base import Base


class StoredFile(Base):
    __tablename__ = "stored_files"

    bucket: Mapped[str] = mapped_column(Text, primary_key=True)
    key: Mapped[str] = mapped_column(Text, primary_key=True)
    # Deferred, so checking that a file exists never pulls its bytes.
    content: Mapped[bytes] = deferred(mapped_column(LargeBinary, nullable=False))
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )
