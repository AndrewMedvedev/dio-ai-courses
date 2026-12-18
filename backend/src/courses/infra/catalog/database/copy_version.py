from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

LOCK_COURSE = text("""
    SELECT id
    FROM courses
    WHERE id = :cid
      AND deleted_at IS NULL
    FOR NO KEY UPDATE
""")


COPY_VERSION = text("""
    INSERT INTO course_versions (
        course_id, version, title, description, difficulty, tags,
        image_id, learning_objectives, course_settings,
        assignment_settings, status, changelog
    )
    SELECT
        v.course_id,
        (
            SELECT max(version) + 1
            FROM course_versions
            WHERE course_id = v.course_id
        ),
        v.title,
        v.description,
        v.difficulty,
        v.tags,
        v.image_id,
        v.learning_objectives,
        v.course_settings,
        v.assignment_settings,
        'draft',
        :changelog
    FROM course_versions v
    WHERE v.id = :src
      AND v.course_id = :cid
      AND v.deleted_at IS NULL
      AND v.status IN ('published', 'archived')
    RETURNING id
""")


COPY_MODULES_AND_LESSONS = text("""
    WITH mod_src AS MATERIALIZED (
        SELECT
            m.id AS old_id,
            uuid_generate_v7() AS new_id,
            m.title,
            m.description,
            m.rank,
            m.learning_objectives
        FROM modules m
        WHERE m.course_version_id = :src
    ),
    ins_modules AS (
        INSERT INTO modules (
            id, course_version_id, title, description,
            rank, learning_objectives
        )
        SELECT
            new_id, :new_ver, title, description,
            rank, learning_objectives
        FROM mod_src
    )
    INSERT INTO lessons (
        module_id, title, description, rank,
        learning_objectives, estimated_time_minutes, content_blocks
    )
    SELECT
        ms.new_id,
        l.title,
        l.description,
        l.rank,
        l.learning_objectives,
        l.estimated_time_minutes,
        l.content_blocks
    FROM lessons l
    JOIN mod_src ms ON ms.old_id = l.module_id
""")


def is_working_version_violation(exc: IntegrityError) -> bool:
    orig = getattr(exc.orig, "__cause__", None) or exc.orig
    return getattr(orig, "constraint_name", None) == "uq_course_versions_one_working"
