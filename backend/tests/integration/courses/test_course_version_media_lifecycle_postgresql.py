"""D9: course versions retain file references without owning physical objects."""

from __future__ import annotations

from typing import cast

import asyncio
import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from course_versioning_test_imports import install_course_test_di_stubs
from ddf.infra.database.sqlalchemy.base import Base
from sqlalchemy import select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

install_course_test_di_stubs()

from src.courses.api.dependencies.catalog.lesson import update_lesson
from src.courses.application.catalog.dtos.lesson import UpdateLessonDTO
from src.courses.application.catalog.dtos.theory import ImageBlock
from src.courses.application.catalog.dtos.version import (
    CreateCourseVersionDTO,
    UpdateCourseVersionDTO,
)
from src.courses.application.catalog.services.versioning import CourseVersioningService
from src.courses.domain.catalog.enums import ContentType
from src.courses.infra.assessment.database.models import (
    AssignmentAttemptOrm,
    AssignmentEvaluationOrm,
    AssignmentOrm,
    AssignmentVersionOrm,
)
from src.courses.infra.catalog.database.models import (
    CourseOrm,
    CourseVersionOrm,
    LessonOrm,
    ModuleOrm,
)
from src.courses.infra.catalog.database.repos.course import SqlCourseRepository
from src.courses.infra.catalog.database.repos.lesson import SqlLessonRepository
from src.courses.infra.catalog.database.repos.module import SqlModuleRepository
from src.courses.infra.catalog.database.repos.version import SqlCourseVersionRepository
from src.courses.infra.enrollment.database.models import InvitationOrm, MemberOrm
from src.courses.infra.learning.database.models import (
    CourseProgressOrm,
    LessonProgressOrm,
    LessonTheorySessionOrm,
    ModuleProgressOrm,
)
from src.media.application.repos import Storage, StoredObjectRepository, UploadSessionRepository
from src.media.application.services import AttachmentService
from src.media.domain.entities import StoredObject

DATABASE_URL = os.environ.get("COURSE_VERSIONING_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="Set COURSE_VERSIONING_TEST_DATABASE_URL to the explicitly isolated PostgreSQL target",
)
APPROVED = ("postgresql+asyncpg", "localhost", 5433, "course_versioning_test", "user")
TABLES = [
    CourseOrm.__table__,
    CourseVersionOrm.__table__,
    ModuleOrm.__table__,
    LessonOrm.__table__,
    AssignmentOrm.__table__,
    AssignmentVersionOrm.__table__,
    AssignmentAttemptOrm.__table__,
    AssignmentEvaluationOrm.__table__,
    MemberOrm.__table__,
    InvitationOrm.__table__,
    CourseProgressOrm.__table__,
    ModuleProgressOrm.__table__,
    LessonProgressOrm.__table__,
    LessonTheorySessionOrm.__table__,
]


def _check_url(database_url: str) -> None:
    parsed = make_url(database_url)
    actual = (parsed.drivername, parsed.host, parsed.port, parsed.database, parsed.username)
    if actual != APPROVED:
        raise AssertionError("Refusing PostgreSQL URL outside the exact approved test target")


class _IsolatedStorage:
    def __init__(self, objects: dict[str, bytes]) -> None:
        self.objects = objects
        self.deleted_keys: list[str] = []

    async def create_download_url(self, storage_key: str, expires_in: int = 3600) -> str:
        assert storage_key in self.objects
        return f"isolated-storage://{storage_key}?expires={expires_in}"

    async def delete(self, storage_key: str) -> None:
        self.deleted_keys.append(storage_key)
        self.objects.pop(storage_key, None)

    async def download_stream(
        self, storage_key: str, chunk_size: int = 5 * 1024 * 1024
    ) -> AsyncIterator[bytes]:
        assert storage_key in self.objects
        yield self.objects[storage_key][:chunk_size]


class _StoredObjectRepo:
    def __init__(self, objects: dict[UUID, StoredObject]) -> None:
        self.objects = objects

    async def read(self, object_id: UUID) -> StoredObject | None:
        return self.objects.get(object_id)


async def _run(database_url: str) -> None:
    _check_url(database_url)
    schema = f"course_media_lifecycle_{uuid4().hex}"
    engine = create_async_engine(database_url)
    isolated = engine.execution_options(schema_translate_map={None: schema})
    created = False
    try:
        async with engine.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        created = True
        async with isolated.begin() as connection:
            await connection.run_sync(lambda sync: Base.metadata.create_all(sync, tables=TABLES))

        factory = async_sessionmaker(isolated, expire_on_commit=False)
        course_id, v1_id, module_id, lesson_id = (uuid4() for _ in range(4))
        source_image = StoredObject(
            id=uuid4(),
            storage_key="course-images/theory-v1.webp",
            size_bytes=8,
            sha256="a" * 64,
            content_type="image/webp",
        )
        replacement_image = StoredObject(
            id=uuid4(),
            storage_key="course-images/theory-v2.webp",
            size_bytes=8,
            sha256="b" * 64,
            content_type="image/webp",
        )
        storage = _IsolatedStorage(
            {
                source_image.storage_key: b"v1-image",
                replacement_image.storage_key: b"v2-image",
            }
        )
        objects = {source_image.id: source_image, replacement_image.id: replacement_image}
        attachment_service = AttachmentService(
            session=cast(AsyncSession, None),
            storage=cast(Storage, storage),
            upload_session_repo=cast(UploadSessionRepository, None),
            stored_object_repo=cast(StoredObjectRepository, _StoredObjectRepo(objects)),
        )

        async def assert_image_available(image: StoredObject, expected_bytes: bytes) -> None:
            response = await attachment_service.create_presigned_download_url(image.id)
            assert response.storage_key == image.storage_key
            assert response.download_url.startswith(f"isolated-storage://{image.storage_key}?")
            chunks = [chunk async for chunk in storage.download_stream(image.storage_key)]
            assert b"".join(chunks) == expected_bytes

        course_url_v1 = "https://cdn.example.test/courses/v1-cover.webp"
        course_url_v2 = "https://cdn.example.test/courses/v2-cover.webp"
        now = datetime.now(UTC)
        async with factory() as session:
            course = CourseOrm(
                id=course_id,
                creator_id=uuid4(),
                organization_id=uuid4(),
                visibility="private",
                enrollment_mode="open",
                published_version_id=None,
            )
            version = CourseVersionOrm(
                id=v1_id,
                created_at=now,
                updated_at=now,
                course_id=course_id,
                version=1,
                title="v1",
                description="source",
                difficulty="beginner",
                tags=[],
                image_url=course_url_v1,
                learning_objectives=[],
                course_settings={
                    "navigation_policy": "free",
                    "completion_policy": "all_lessons",
                    "mentor_enabled": True,
                },
                assignment_settings={
                    "creation_policy": "teacher_only",
                    "evaluation_policy": "teacher_only",
                    "auto_generate_missing": False,
                    "practice_enabled": True,
                    "tests_enabled": False,
                    "pool_size": 1,
                },
                status="published",
                changelog=None,
                published_at=now,
            )
            module = ModuleOrm(
                id=module_id,
                course_version_id=v1_id,
                title="v1 module",
                description="",
                rank="a",
                learning_objectives=[],
            )
            lesson = LessonOrm(
                id=lesson_id,
                module_id=module_id,
                title="v1 lesson",
                description="",
                rank="a",
                learning_objectives=[],
                content_blocks=[
                    {
                        "content_type": "image",
                        "ai_generated": False,
                        "sources": [],
                        "image_id": str(source_image.id),
                    }
                ],
            )
            session.add_all([course, version, module, lesson])
            await session.flush()
            course.published_version_id = v1_id
            await session.commit()

            version_repo = SqlCourseVersionRepository(session)
            service = CourseVersioningService(SqlCourseRepository(session), version_repo, session)
            await assert_image_available(source_image, b"v1-image")

            v2 = await service.create_draft(
                course_id,
                CreateCourseVersionDTO(
                    source_version_id=v1_id,
                    title="v2",
                    description="copy",
                ),
            )
            await session.commit()
            copied_lesson = await session.scalar(
                select(LessonOrm)
                .join(ModuleOrm, ModuleOrm.id == LessonOrm.module_id)
                .where(ModuleOrm.course_version_id == v2.id)
            )
            assert copied_lesson is not None
            copied_lesson_id = copied_lesson.id
            assert v2.image_url == course_url_v1
            assert copied_lesson.content_blocks[0]["image_id"] == str(source_image.id)
            await assert_image_available(source_image, b"v1-image")

            await service.update_draft(
                course_id,
                v2.id,
                UpdateCourseVersionDTO(image_url=course_url_v2),
            )
            updated_lesson = await update_lesson(
                copied_lesson_id,
                UpdateLessonDTO(
                    content_blocks=[
                        ImageBlock(
                            content_type=ContentType.IMAGE,
                            ai_generated=False,
                            sources=[],
                            image_id=str(replacement_image.id),
                        )
                    ]
                ),
                repository=SqlLessonRepository(session),
                module_repository=SqlModuleRepository(session),
                course_repository=SqlCourseRepository(session),
                version_repository=version_repo,
                transaction=lambda *_: session.commit(),
                session=session,
            )
            assert updated_lesson.content_blocks[0].image_id == str(replacement_image.id)

            v1_lesson_before_delete = await session.get(LessonOrm, lesson_id)
            v1_before_delete = await session.get(CourseVersionOrm, v1_id)
            v2_before_delete = await session.get(CourseVersionOrm, v2.id)
            assert v1_lesson_before_delete is not None and v1_before_delete is not None
            assert v2_before_delete is not None
            assert v1_before_delete.image_url == course_url_v1
            assert v2_before_delete.image_url == course_url_v2
            assert v1_lesson_before_delete.content_blocks[0]["image_id"] == str(source_image.id)
            assert storage.deleted_keys == []
            await assert_image_available(source_image, b"v1-image")
            await assert_image_available(replacement_image, b"v2-image")

            await service.delete_draft(course_id, v2.id)

        async with factory() as verify:
            source_after_delete = await verify.get(CourseVersionOrm, v1_id)
            lesson_after_delete = await verify.get(LessonOrm, lesson_id)
            deleted_version = await verify.get(CourseVersionOrm, v2.id)
            deleted_lesson = await verify.get(LessonOrm, copied_lesson_id)
            assert source_after_delete is not None and source_after_delete.deleted_at is None
            assert lesson_after_delete is not None and lesson_after_delete.deleted_at is None
            assert source_after_delete.image_url == course_url_v1
            assert lesson_after_delete.content_blocks[0]["image_id"] == str(source_image.id)
            assert deleted_version is not None and deleted_version.deleted_at is not None
            assert deleted_lesson is not None and deleted_lesson.deleted_at is not None
            assert storage.deleted_keys == []
            await assert_image_available(source_image, b"v1-image")
    finally:
        try:
            if created:
                async with engine.begin() as connection:
                    await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        finally:
            await engine.dispose()


def test_course_clone_replace_delete_preserves_v1_media_references() -> None:
    assert DATABASE_URL is not None
    _check_url(DATABASE_URL)
    asyncio.run(asyncio.wait_for(_run(DATABASE_URL), timeout=60))
