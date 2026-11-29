"""Database-backed file storage for serverless deployments (FR-5.8).

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-29

With STORAGE_BACKEND=database, avatars, resumes and deliverables are kept in
`stored_files` instead of on local disk, so every API instance sees the same
files and they survive restarts and redeploys. The rows store only bytes under
the same keys the disk backend uses; the rest of the schema is unchanged.

Deliverables are evidence: rows in the "deliverables" bucket are write-once
(the primary key refuses a second upload to a key) and cannot be updated or
deleted. Media rows may be deleted, because replacing an avatar removes the old
file, but never updated in place.
"""

import sqlalchemy as sa

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "stored_files",
        sa.Column("bucket", sa.Text(), nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("bucket", "key"),
        sa.CheckConstraint("bucket IN ('media', 'deliverables')", name="ck_stored_files_bucket"),
        sa.CheckConstraint("size_bytes = octet_length(content)", name="ck_stored_files_size"),
        sa.CheckConstraint("size_bytes > 0", name="ck_stored_files_not_empty"),
        sa.CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name="ck_stored_files_sha256"),
    )
    op.execute(
        """
        CREATE FUNCTION protect_stored_files() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'UPDATE' THEN
                RAISE EXCEPTION 'stored files are never changed in place'
                    USING ERRCODE = 'integrity_constraint_violation';
            END IF;
            IF OLD.bucket = 'deliverables' THEN
                RAISE EXCEPTION 'deliverables are evidence and cannot be deleted'
                    USING ERRCODE = 'integrity_constraint_violation';
            END IF;
            RETURN OLD;
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_stored_files_protect
        BEFORE UPDATE OR DELETE ON stored_files
        FOR EACH ROW EXECUTE FUNCTION protect_stored_files()
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_stored_files_protect ON stored_files")
    op.execute("DROP FUNCTION IF EXISTS protect_stored_files()")
    op.drop_table("stored_files")
