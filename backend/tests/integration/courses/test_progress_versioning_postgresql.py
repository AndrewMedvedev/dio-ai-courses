"""Opt-in PostgreSQL regression for progress bound to the student's pinned version."""

from typing import Any

import asyncio
import os
import sys
from datetime import UTC, datetime
from types import ModuleType
from uuid import uuid4

import pytest
from ddf.application.dtos import CursorPagination
from ddf.infra.database.sqlalchemy.base import Base
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.courses.infra.catalog.database.models import (
    CourseOrm,
    CourseVersionOrm,
    LessonOrm,
    ModuleOrm,
)
from src.courses.infra.catalog.database.repos.version import SqlCourseVersionRepository
from src.courses.infra.enrollment.database.models import MemberOrm
from src.courses.infra.learning.database.models import (
    CourseProgressOrm,
    LessonProgressOrm,
    ModuleProgressOrm,
)
from src.courses.infra.learning.database.repos.course_progress import SqlCourseProgressRepository

# Import the production recalculation dependency without importing the application router graph.
for _package_name, _package_path in (
    ("src.courses.api", "courses/api"),
    ("src.courses.api.dependencies", "courses/api/dependencies"),
    ("src.courses.api.dependencies.learning", "courses/api/dependencies/learning"),
):
    if _package_name not in sys.modules:
        _package = ModuleType(_package_name)
        _package.__path__ = [
            str(__import__("pathlib").Path(__file__).resolve().parents[3] / "src" / _package_path)
        ]
        _package.__package__ = _package_name
        sys.modules[_package_name] = _package
_repos_module = ModuleType("src.courses.api.dependencies.repos")
for _alias in ("CourseProgressRepoDep", "CourseRepoDep", "CourseVersionRepoDep", "MemberRepoDep"):
    setattr(_repos_module, _alias, Any)
sys.modules.setdefault(_repos_module.__name__, _repos_module)
_iam_dependencies = ModuleType("src.iam.dependencies")
_iam_dependencies.CurrentIdentity = Any
sys.modules.setdefault(_iam_dependencies.__name__, _iam_dependencies)
_shared_dependencies = ModuleType("src.shared.dependencies")
_shared_dependencies.DBSession = Any
sys.modules.setdefault(_shared_dependencies.__name__, _shared_dependencies)
from src.courses.api.dependencies.learning.course_progress import update as recalculate_progress

DATABASE_URL = os.environ.get("COURSE_VERSIONING_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="Set COURSE_VERSIONING_TEST_DATABASE_URL to an isolated PostgreSQL *_test database",
)


def test_progress_remains_on_archived_version_after_publish() -> None:
    if DATABASE_URL is None:
        pytest.skip("COURSE_VERSIONING_TEST_DATABASE_URL is not set")

    async def run() -> None:
        url = make_url(DATABASE_URL)
        if not url.database or not url.database.endswith("_test"):
            raise AssertionError("Refusing database URL unless the database name ends in _test")
        if not url.drivername.startswith("postgresql+"):
            raise AssertionError("Expected an async PostgreSQL driver")

        schema = f"progress_versioning_{uuid4().hex}"
        engine = create_async_engine(DATABASE_URL)
        isolated = engine.execution_options(schema_translate_map={None: schema})
        tables = [
            CourseOrm.__table__,
            CourseVersionOrm.__table__,
            ModuleOrm.__table__,
            LessonOrm.__table__,
            MemberOrm.__table__,
            CourseProgressOrm.__table__,
            ModuleProgressOrm.__table__,
            LessonProgressOrm.__table__,
        ]
        created = False
        try:
            async with engine.begin() as connection:
                await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
            created = True
            async with isolated.begin() as connection:
                await connection.run_sync(
                    lambda sync: Base.metadata.create_all(sync, tables=tables)
                )

            now = datetime.now(UTC)
            course_id, v1_id, v2_id, user_id, member_id = (uuid4() for _ in range(5))
            module_v1_id, module_v2_id = uuid4(), uuid4()
            v1_lessons = [uuid4() for _ in range(4)]
            v2_lessons = [uuid4() for _ in range(10)]
            course_progress_id = uuid4()
            v1_module_progress_id = uuid4()
            v2_member_id, v2_course_progress_id = uuid4(), uuid4()
            v2_module_progress_id = uuid4()

            async with async_sessionmaker(isolated, expire_on_commit=False)() as session:
                session.add(
                    CourseOrm(
                        id=course_id,
                        created_at=now,
                        updated_at=now,
                        creator_id=uuid4(),
                        organization_id=uuid4(),
                        visibility="private",
                        enrollment_mode="open",
                        popularity=0,
                        archived_at=None,
                        published_version_id=None,
                    )
                )
                v1 = CourseVersionOrm(
                    id=v1_id,
                    created_at=now,
                    updated_at=now,
                    course_id=course_id,
                    version=1,
                    title="v1",
                    description="",
                    difficulty="beginner",
                    tags=[],
                    image_url=None,
                    learning_objectives=[],
                    course_settings={"completion_policy": "all_lessons"},
                    assignment_settings={"practice_enabled": False, "tests_enabled": False},
                    status="published",
                    changelog=None,
                    published_at=now,
                )
                v2 = CourseVersionOrm(
                    id=v2_id,
                    created_at=now,
                    updated_at=now,
                    course_id=course_id,
                    version=2,
                    title="v2",
                    description="",
                    difficulty="beginner",
                    tags=[],
                    image_url=None,
                    learning_objectives=[],
                    course_settings={"completion_policy": "all_lessons"},
                    assignment_settings={"practice_enabled": False, "tests_enabled": False},
                    status="draft",
                    changelog=None,
                    published_at=None,
                )
                session.add_all([v1, v2])
                await session.flush()
                course = await session.get(CourseOrm, course_id)
                assert course is not None
                course.published_version_id = v1_id
                session.add_all(
                    [
                        ModuleOrm(
                            id=module_v1_id,
                            created_at=now,
                            updated_at=now,
                            course_version_id=v1_id,
                            title="v1 module",
                            description="",
                            rank="a",
                            learning_objectives=[],
                        ),
                        ModuleOrm(
                            id=module_v2_id,
                            created_at=now,
                            updated_at=now,
                            course_version_id=v2_id,
                            title="v2 module",
                            description="",
                            rank="a",
                            learning_objectives=[],
                        ),
                    ]
                )
                for module_id, lesson_ids, title in (
                    (module_v1_id, v1_lessons, "v1"),
                    (module_v2_id, v2_lessons, "v2"),
                ):
                    session.add_all(
                        [
                            LessonOrm(
                                id=lesson_id,
                                created_at=now,
                                updated_at=now,
                                module_id=module_id,
                                title=f"{title} lesson",
                                description="",
                                rank=chr(97 + index),
                                learning_objectives=[],
                                estimated_time_minutes=None,
                                content_blocks=[],
                            )
                            for index, lesson_id in enumerate(lesson_ids)
                        ]
                    )
                session.add(
                    LessonOrm(
                        id=uuid4(),
                        created_at=now,
                        updated_at=now,
                        deleted_at=now,
                        module_id=module_v1_id,
                        title="soft-deleted lesson",
                        description="",
                        rank="z",
                        learning_objectives=[],
                        estimated_time_minutes=None,
                        content_blocks=[],
                    )
                )
                session.add_all(
                    [
                        MemberOrm(
                            id=member_id,
                            created_at=now,
                            updated_at=now,
                            course_id=course_id,
                            course_version_id=v1_id,
                            role="student",
                            user_id=user_id,
                        ),
                        CourseProgressOrm(
                            id=course_progress_id,
                            created_at=now,
                            updated_at=now,
                            member_id=member_id,
                            course_id=course_id,
                            progress_percent=50,
                        ),
                        ModuleProgressOrm(
                            id=v1_module_progress_id,
                            created_at=now,
                            updated_at=now,
                            course_progress_id=course_progress_id,
                            module_id=module_v1_id,
                        ),
                        *[
                            LessonProgressOrm(
                                id=uuid4(),
                                created_at=now,
                                updated_at=now,
                                module_progress_id=v1_module_progress_id,
                                lesson_id=lesson_id,
                                theory_completed_at=now if index < 2 else None,
                                practice_completed_at=None,
                                test_completed_at=None,
                            )
                            for index, lesson_id in enumerate(v1_lessons[:2])
                        ],
                    ]
                )
                await session.commit()

                repo = SqlCourseProgressRepository(session)
                pinned_member = type(
                    "PinnedMember",
                    (),
                    {"id": member_id, "course_id": course_id, "course_version_id": v1_id},
                )()
                update_args = {
                    "repo": repo,
                    "course_repo": None,
                    "version_repo": SqlCourseVersionRepository(session),
                    "session": session,
                    "member": pinned_member,
                }
                first = await recalculate_progress(**update_args)
                assert first.progress_percent == 50

                v1.status = "archived"
                await session.flush()
                v2.status = "published"
                v2.published_at = now
                course.published_version_id = v2_id
                await session.flush()
                await session.commit()
                await session.refresh(v1)
                await session.refresh(v2)
                after_publish = await recalculate_progress(**update_args)
                assert after_publish.progress_percent == 50

                session.add_all(
                    [
                        MemberOrm(
                            id=v2_member_id,
                            created_at=now,
                            updated_at=now,
                            course_id=course_id,
                            course_version_id=v2_id,
                            role="student",
                            user_id=uuid4(),
                        ),
                        CourseProgressOrm(
                            id=v2_course_progress_id,
                            created_at=now,
                            updated_at=now,
                            member_id=v2_member_id,
                            course_id=course_id,
                            progress_percent=0,
                        ),
                        ModuleProgressOrm(
                            id=v2_module_progress_id,
                            created_at=now,
                            updated_at=now,
                            course_progress_id=v2_course_progress_id,
                            module_id=module_v2_id,
                        ),
                    ]
                )
                await session.commit()
                new_member = type(
                    "PinnedMember",
                    (),
                    {"id": v2_member_id, "course_id": course_id, "course_version_id": v2_id},
                )()
                new_student_progress = await recalculate_progress(
                    **{**update_args, "member": new_member}
                )
                assert new_student_progress.progress_percent == 0

                course.archived_at = now
                await session.commit()
                session.add(
                    LessonProgressOrm(
                        id=uuid4(),
                        created_at=now,
                        updated_at=now,
                        module_progress_id=v1_module_progress_id,
                        lesson_id=v1_lessons[2],
                        theory_completed_at=now,
                        practice_completed_at=None,
                        test_completed_at=None,
                    )
                )
                await session.commit()
                after_third = await recalculate_progress(**update_args)
                assert after_third.progress_percent == 75
                new_student_progress = await recalculate_progress(
                    **{**update_args, "member": new_member}
                )
                assert new_student_progress.progress_percent == 0

                teacher_page = await repo.find_by_course(course_id, CursorPagination(size=10))
                assert {item.member_id for item in teacher_page.items} == {member_id, v2_member_id}
                assert {item.progress_percent for item in teacher_page.items} == {75, 0}
        finally:
            if created:
                async with engine.begin() as connection:
                    await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            await engine.dispose()

    asyncio.run(run())
