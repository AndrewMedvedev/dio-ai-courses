from sqlalchemy import text

COPY_ASSESSMENTS = text("""
    WITH module_map AS MATERIALIZED (
        SELECT
            src.id AS old_id,
            dst.id AS new_id
        FROM modules src
        JOIN modules dst
          ON dst.course_version_id = :new_ver
         AND dst.rank = src.rank
        WHERE src.course_version_id = :src
    ),
    lesson_map AS (
        SELECT
            src.id AS old_id,
            dst.id AS new_id
        FROM lessons src
        JOIN module_map mm
          ON mm.old_id = src.module_id
        JOIN lessons dst
          ON dst.module_id = mm.new_id
         AND dst.rank = src.rank
    ),
    unit_map AS (
        SELECT
            'course_version' AS unit_type,
            CAST(:src AS uuid) AS old_id,
            CAST(:new_ver AS uuid) AS new_id

        UNION ALL

        SELECT 'module', old_id, new_id
        FROM module_map

        UNION ALL

        SELECT 'lesson', old_id, new_id
        FROM lesson_map
    ),
    assignment_src AS MATERIALIZED (
        SELECT
            uuid_generate_v7() AS new_id,
            a.type,
            a.source,
            a.status,
            a.unit_type,
            um.new_id AS unit_id,
            av.title,
            av.description,
            av.content,
            av.rules
        FROM assignments a
        JOIN unit_map um
          ON um.old_id = a.unit_id
         AND um.unit_type = a.unit_type
        CROSS JOIN LATERAL (
            SELECT
                title,
                description,
                content,
                rules
            FROM assignment_versions
            WHERE assignment_id = a.id
              AND deleted_at IS NULL
            ORDER BY version DESC
            LIMIT 1
        ) av
        WHERE a.deleted_at IS NULL
          AND a.status IN ('draft', 'published')
    ),
    ins_assignments AS (
        INSERT INTO assignments (
            id, type, source, status, unit_type, unit_id
        )
        SELECT
            new_id, type, source, status, unit_type, unit_id
        FROM assignment_src
    )
    INSERT INTO assignment_versions (
        assignment_id, version, title, description, content, rules
    )
    SELECT
        new_id, 1, title, description, content, rules
    FROM assignment_src
""")
