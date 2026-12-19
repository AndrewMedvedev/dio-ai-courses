"""Create the clean course-program versioning schema.

Revision ID: 2026_12_15_course_versions
Revises: 1e7887ca94b6
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "2026_12_15_course_versions"
down_revision: str | Sequence[str] | None = "1e7887ca94b6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # This project is in development and the supported target is a clean database.
    # Keep unrelated module tables/revisions intact; only reshape course ownership.
    op.create_table(
        "course_versions",
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("difficulty", sa.String(), nullable=False),
        sa.Column("tags", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("image_url", sa.String(), nullable=True),
        sa.Column("learning_objectives", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("course_settings", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("assignment_settings", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("changelog", sa.Text(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuid_generate_v7()"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("version >= 1", name="ck_course_versions_positive_version"),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("course_id", "id", name="uq_course_versions_course_id_id"),
        sa.UniqueConstraint("course_id", "version", name="uq_course_versions_course_version"),
    )
    op.create_index(
        "uq_course_versions_one_published", "course_versions", ["course_id"], unique=True,
        postgresql_where=sa.text("deleted_at IS NULL AND status = 'published'"),
    )
    op.create_index(
        "uq_course_versions_one_working", "course_versions", ["course_id"], unique=True,
        postgresql_where=sa.text("deleted_at IS NULL AND status IN ('draft', 'in_generation')"),
    )

    # Preserve the existing course content as its initial version before moving
    # modules, assignments and student memberships to the versioned schema.
    op.execute(sa.text(
        """
        INSERT INTO course_versions (
            course_id, version, title, description, difficulty, tags, image_url,
            learning_objectives, course_settings, assignment_settings, status,
            id, created_at, updated_at, deleted_at
        )
        SELECT
            id, 1, title, description, difficulty::text, tags, image_url,
            learning_objectives, course_settings, assignment_settings,
            CASE status::text
                WHEN 'PUBLISHED' THEN 'published'
                WHEN 'ARCHIVED' THEN 'archived'
                WHEN 'IN_GENERATION' THEN 'in_generation'
                ELSE 'draft'
            END,
            uuid_generate_v7(), created_at, updated_at, deleted_at
        FROM courses
        """
    ))
    op.add_column("courses", sa.Column("visibility", sa.String(), nullable=False, server_default="private"))
    op.add_column("courses", sa.Column("enrollment_mode", sa.String(), nullable=False, server_default="open"))
    op.add_column("courses", sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("courses", sa.Column("published_version_id", sa.Uuid(), nullable=True))
    op.execute(sa.text(
        """
        UPDATE courses AS c
        SET published_version_id = cv.id
        FROM course_versions AS cv
        WHERE cv.course_id = c.id AND cv.status = 'published'
        """
    ))

    op.drop_constraint("uq_module_course_rank", "modules", type_="unique")
    op.add_column("modules", sa.Column("course_version_id", sa.Uuid(), nullable=True))
    op.execute(sa.text(
        """
        UPDATE modules AS m
        SET course_version_id = cv.id
        FROM course_versions AS cv
        WHERE cv.course_id = m.course_id
        """
    ))
    op.alter_column("modules", "course_version_id", nullable=False)
    op.create_foreign_key(
        "fk_modules_course_version", "modules", "course_versions",
        ["course_version_id"], ["id"], ondelete="CASCADE",
    )
    op.create_unique_constraint(
        "uq_module_course_version_rank", "modules", ["course_version_id", "rank"],
        deferrable=True, initially="DEFERRED",
    )

    op.add_column("assignments", sa.Column("course_version_id", sa.Uuid(), nullable=True))
    op.execute(sa.text(
        """
        UPDATE assignments AS a
        SET course_version_id = cv.id
        FROM course_versions AS cv
        WHERE a.unit_type IN ('course', 'course_version') AND a.unit_id = cv.course_id
        """
    ))
    op.execute(sa.text(
        """
        UPDATE assignments AS a
        SET course_version_id = m.course_version_id
        FROM modules AS m
        WHERE a.unit_type = 'module' AND a.unit_id = m.id
        """
    ))
    op.execute(sa.text(
        """
        UPDATE assignments AS a
        SET course_version_id = m.course_version_id
        FROM lessons AS l
        JOIN modules AS m ON m.id = l.module_id
        WHERE a.unit_type = 'lesson' AND a.unit_id = l.id
        """
    ))
    unmapped_assignments = op.get_bind().execute(sa.text(
        "SELECT count(*) FROM assignments WHERE course_version_id IS NULL"
    )).scalar_one()
    if unmapped_assignments:
        raise RuntimeError(
            f"Cannot migrate {unmapped_assignments} assignments: their course unit was not found"
        )
    op.alter_column("assignments", "course_version_id", nullable=False)
    op.create_foreign_key(
        "fk_assignments_course_version", "assignments", "course_versions",
        ["course_version_id"], ["id"], ondelete="CASCADE",
    )
    op.create_index(
        "ix_assignments_course_version_unit_status", "assignments",
        ["course_version_id", "unit_type", "unit_id", "type", "status"],
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.add_column("members", sa.Column("course_version_id", sa.Uuid(), nullable=True))
    op.execute(sa.text(
        """
        UPDATE members AS member
        SET course_version_id = cv.id
        FROM course_versions AS cv
        WHERE member.role = 'student' AND member.course_id = cv.course_id
        """
    ))
    op.create_foreign_key(
        "fk_members_course_version_same_course", "members", "course_versions",
        ["course_id", "course_version_id"], ["course_id", "id"],
    )
    op.create_check_constraint(
        "ck_members_role_course_version",
        "members",
        "deleted_at IS NOT NULL OR "
        "(role = 'student' AND course_version_id IS NOT NULL) OR "
        "(role IN ('teacher', 'moderator') AND course_version_id IS NULL)",
    )

    op.create_foreign_key(
        "fk_courses_published_version_same_course", "courses", "course_versions",
        ["id", "published_version_id"], ["course_id", "id"], use_alter=True,
    )

    for column in (
        "title", "description", "difficulty", "tags", "status", "version", "image_url",
        "learning_objectives", "course_settings", "assignment_settings",
    ):
        op.drop_column("courses", column)


def downgrade() -> None:
    # A structural downgrade is possible only when the target schema has no
    # version-specific records. Refuse before destructive DDL otherwise.
    bind = op.get_bind()
    count = bind.execute(sa.text("SELECT count(*) FROM course_versions")).scalar_one()
    if count:
        raise RuntimeError("Downgrade requires an empty course_versions table")
    for table, constraint in (
        ("courses", "fk_courses_published_version_same_course"),
        ("members", "fk_members_course_version_same_course"),
        ("members", "ck_members_role_course_version"),
        ("assignments", "fk_assignments_course_version"),
        ("modules", "fk_modules_course_version"),
    ):
        op.drop_constraint(constraint, table, type_="foreignkey" if constraint != "ck_members_role_course_version" else "check")

    op.drop_index("ix_assignments_course_version_unit_status", table_name="assignments")
    op.drop_constraint("uq_module_course_version_rank", "modules", type_="unique")
    op.add_column("modules", sa.Column("course_id", sa.Uuid(), nullable=True))
    op.alter_column("modules", "course_id", nullable=False)
    op.create_foreign_key("fk_modules_course_id_courses", "modules", "courses", ["course_id"], ["id"], ondelete="CASCADE")
    op.create_unique_constraint("uq_module_course_rank", "modules", ["course_id", "rank"], deferrable=True, initially="DEFERRED")
    op.drop_column("modules", "course_version_id")
    op.drop_column("assignments", "course_version_id")
    op.drop_column("members", "course_version_id")

    for name, type_ in (
        ("title", sa.String()), ("description", sa.Text()), ("difficulty", sa.String()),
        ("tags", postgresql.JSONB(astext_type=sa.Text())), ("status", sa.String()),
        ("version", sa.Integer()), ("image_url", sa.String()),
        ("learning_objectives", postgresql.JSONB(astext_type=sa.Text())),
        ("course_settings", postgresql.JSONB(astext_type=sa.Text())),
        ("assignment_settings", postgresql.JSONB(astext_type=sa.Text())),
    ):
        op.add_column("courses", sa.Column(name, type_, nullable=True))
    for name in ("published_version_id", "archived_at", "enrollment_mode", "visibility"):
        op.drop_column("courses", name)
    op.drop_index("uq_course_versions_one_working", table_name="course_versions")
    op.drop_index("uq_course_versions_one_published", table_name="course_versions")
    op.drop_table("course_versions")
