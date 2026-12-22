from typing import Any

import asyncio
import json
import os
from pathlib import Path
from uuid import UUID, uuid5

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import session_factory
from src.courses.application.catalog.dtos.settings import AssignmentSettingsDTO, CourseSettingsDTO
from src.courses.domain.catalog.entities import Course, CourseVersion, Lesson, Module
from src.courses.domain.catalog.enums import (
    CourseEnrollmentMode,
    CourseVersionStatus,
    CourseVisibility,
    DifficultyLevel,
)
from src.courses.domain.catalog.ranking import generate_ranks
from src.courses.infra.catalog.database.models import CourseOrm, CourseVersionOrm
from src.courses.infra.catalog.database.repos.course import SqlCourseRepository
from src.courses.infra.catalog.database.repos.lesson import SqlLessonRepository
from src.courses.infra.catalog.database.repos.module import SqlModuleRepository
from src.courses.infra.catalog.database.repos.version import SqlCourseVersionRepository

PROJECT_ROOT = Path(__file__).resolve().parents[1]
COURSES_DIR = PROJECT_ROOT / "courses"


def load_course_from_dict(
    json_data: dict[str, Any],
    creator_id: UUID,
    organization_id: UUID,
) -> tuple[Course, CourseVersion]:
    """Создаёт курс, его первую версию и вложенные модули с уроками."""
    course_data = json_data.get("course", {})
    version_data = json_data.get("course_version", course_data)

    version_status = CourseVersionStatus.DRAFT
    visibility = CourseVisibility.PUBLIC
    course = Course(
        id=uuid5(organization_id, f"initial-course:{course_data['id']}"),
        creator_id=creator_id,
        organization_id=organization_id,
        visibility=visibility,
        enrollment_mode=CourseEnrollmentMode.OPEN,
        popularity=course_data.get("popularity", 0),
        published_version_id=None,
    )
    version = CourseVersion(
        course_id=course.id,
        version=1,
        title=version_data.get("title", ""),
        description=version_data.get("description", ""),
        difficulty=DifficultyLevel(version_data.get("difficulty", "beginner")),
        tags=version_data.get("tags", []),
        status=version_status,
        image_id=version_data.get("image_id", version_data.get("image_url")),
        learning_objectives=version_data.get("learning_objectives", []),
        course_settings=version_data.get(
            "course_settings", CourseSettingsDTO().model_dump(mode="json")
        ),
        assignment_settings=version_data.get(
            "assignment_settings", AssignmentSettingsDTO().model_dump(mode="json")
        ),
        modules=[],
    )

    modules_data = course_data.get("modules", json_data.get("modules", []))
    modules_ranks = generate_ranks(len(modules_data))
    for module_index, module_data in enumerate(modules_data):
        module = Module(
            course_version_id=version.id,
            title=module_data.get("title", ""),
            description=module_data.get("description", ""),
            rank=modules_ranks[module_index],
            learning_objectives=module_data.get("learning_objectives", []),
            lessons=[],
        )

        lessons_data = module_data.get("lessons", [])
        lessons_ranks = generate_ranks(len(lessons_data))
        for lesson_index, lesson_data in enumerate(lessons_data):
            lesson = Lesson(
                module_id=module.id,
                title=lesson_data.get("title", ""),
                description=lesson_data.get("description", ""),
                rank=lessons_ranks[lesson_index],
                learning_objectives=lesson_data.get("learning_objectives", []),
                estimated_time_minutes=lesson_data.get("estimated_time_minutes"),
                content_blocks=lesson_data.get("content_blocks", []),
            )
            module.lessons.append(lesson)
        version.modules.append(module)

    return course, version


async def save_course_to_db(session: AsyncSession, course: Course, version: CourseVersion) -> bool:
    """Сохраняет новый курс целиком, возвращает False для уже загруженного."""
    repo = SqlCourseRepository(session)
    if await repo.exists(course.id):
        await session.execute(
            update(CourseVersionOrm)
            .where(CourseVersionOrm.course_id == course.id)
            .values(status=CourseVersionStatus.DRAFT.value)
        )
        await session.execute(
            update(CourseOrm).where(CourseOrm.id == course.id).values(published_version_id=None)
        )
        await session.commit()
        return False

    await repo.create(course)
    await SqlCourseVersionRepository(session).create(version)

    module_repo = SqlModuleRepository(session)
    lesson_repo = SqlLessonRepository(session)
    for module in version.modules:
        saved_module = await module_repo.create(module)
        for lesson in module.lessons:
            lesson.module_id = saved_module.id
            await lesson_repo.create(lesson)

    await session.commit()
    return True


async def load_course_from_json_file(
    file_path: str,
    creator_id: UUID,
    session: AsyncSession,
    organization_id: UUID,
) -> Course:
    """Загружает курс из JSON и сохраняет его в базу."""
    with open(file_path, encoding="utf-8") as file:
        json_data = json.load(file)
    course, version = load_course_from_dict(json_data, creator_id, organization_id)
    await save_course_to_db(session, course, version)
    return course


async def main(creator_id: UUID, organization_id: UUID) -> None:
    """Импортирует каждый JSON-файл из courses/ как отдельный курс."""
    course_files = sorted(COURSES_DIR.glob("*.json"))

    imported_count = 0
    skipped_count = 0
    for course_file in course_files:
        with course_file.open(encoding="utf-8") as file:
            json_data = json.load(file)

        course_data = json_data.get("course") if isinstance(json_data, dict) else None
        if not isinstance(course_data, dict) or not course_data.get("id"):
            print(f"⏭️ Пропуск {course_file.name}: отсутствует course.id")
            skipped_count += 1
            continue

        course, version = load_course_from_dict(json_data, creator_id, organization_id)
        async with session_factory() as session:
            try:
                if not await save_course_to_db(session, course, version):
                    skipped_count += 1
                    continue
            except Exception:
                await session.rollback()
                raise

        imported_count += 1
        print(f"✅ Курс '{version.title}' успешно загружен (ID: {course.id})")

    print(f"🎉 Загружено курсов: {imported_count}; пропущено файлов: {skipped_count}")


if __name__ == "__main__":
    asyncio.run(
        main(UUID(os.environ["IMPORT_USER_ID"]), UUID(os.environ["IMPORT_ORGANIZATION_ID"]))
    )
