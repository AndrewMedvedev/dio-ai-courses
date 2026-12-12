from typing import Any

import asyncio
import json
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import session_factory
from src.courses.application.catalog.dtos.settings import AssignmentSettingsDTO, CourseSettingsDTO
from src.courses.application.catalog.enums import CourseVisibility
from src.courses.domain.catalog.entities import Course, Lesson, Module
from src.courses.domain.catalog.enums import (
    CourseStatus,
    DifficultyLevel,
)
from src.courses.domain.catalog.ranking import generate_ranks
from src.courses.infra.catalog.database.repos.course import SqlCourseRepository
from src.courses.infra.catalog.database.repos.lesson import SqlLessonRepository
from src.courses.infra.catalog.database.repos.module import SqlModuleRepository

PROJECT_ROOT = Path(__file__).resolve().parents[1]
COURSES_DIR = PROJECT_ROOT / "courses"

# ===================================================================
# 1. Фабрики для создания доменных объектов из JSON
# ===================================================================


def load_course_from_dict(
    json_data: dict[str, Any],
    creator_id: UUID,
    organization_id: UUID,
) -> Course:
    """
    Создаёт объект Course из словаря JSON.
    """
    course_data = json_data.get("course", {})

    course = Course(
        id=UUID(course_data.get("id", str(uuid4()))),
        title=course_data.get("title", ""),
        description=course_data.get("description", ""),
        difficulty=DifficultyLevel(course_data.get("difficulty", "beginner")),
        tags=course_data.get("tags", []),
        status=CourseStatus(course_data.get("status", "in_generation")),
        popularity=course_data.get("popularity", 0),
        creator_id=creator_id,
        organization_id=organization_id,
        image_url=course_data.get("image_url"),
        learning_objectives=course_data.get("learning_objectives", []),
        modules=[],
        version=1,
        course_settings=CourseSettingsDTO(visibility=CourseVisibility.PUBLIC).model_dump(
            mode="json"
        ),
        assignment_settings=AssignmentSettingsDTO().model_dump(mode="json"),
    )

    # Модули
    modules_ranks = generate_ranks(len(course_data.get("modules", [])))
    for index, mod_data in enumerate(course_data.get("modules", [])):
        module = Module(
            id=UUID(mod_data.get("id", str(uuid4()))),
            course_id=course.id,
            title=mod_data.get("title", ""),
            description=mod_data.get("description", ""),
            rank=modules_ranks[index],
            learning_objectives=mod_data.get("learning_objectives", []),
            lessons=[],
        )

        lessons_ranks = generate_ranks(len(mod_data.get("lessons", [])))
        for index, lesson_data in enumerate(mod_data.get("lessons", [])):
            lesson = Lesson(
                id=UUID(lesson_data.get("id", str(uuid4()))),
                module_id=module.id,
                title=lesson_data.get("title", ""),
                description=lesson_data.get("description", ""),
                rank=lessons_ranks[index],
                learning_objectives=lesson_data.get("learning_objectives", []),
                estimated_time_minutes=lesson_data.get("estimated_time_minutes"),
            )
            # Блоки контента
            for block_data in lesson_data.get("content_blocks", []):
                lesson.content_blocks.append(block_data)

            module.lessons.append(lesson)

        course.modules.append(module)

    return course


# ===================================================================
# 2. Сохранение курса в базу через репозитории
# ===================================================================


async def save_course_to_db(session: AsyncSession, course: Course) -> None:
    """
    Сохраняет полный курс в базу данных, используя репозитории.
    """
    # 1. Сохраняем курс
    course_repo = SqlCourseRepository(session)
    saved_course = await course_repo.create(course)
    course_id = saved_course.id

    # 2. Сохраняем модули и уроки
    module_repo = SqlModuleRepository(session)
    lesson_repo = SqlLessonRepository(session)

    for module in course.modules:
        module.course_id = course_id
        saved_module = await module_repo.create(module)
        module_id = saved_module.id

        for lesson in module.lessons:
            lesson.module_id = module_id
            await lesson_repo.create(lesson)

    # Фиксируем транзакцию
    await session.commit()


# ===================================================================
# 3. Основная функция загрузки из файла
# ===================================================================


async def load_course_from_json_file(
    file_path: str,
    creator_id: UUID,
    session: AsyncSession,
    organization_id: UUID,
) -> Course:
    """Загружает course from json file, чтобы подготовить данные к дальнейшей обработке."""
    with open(file_path, encoding="utf-8") as f:
        json_data = json.load(f)
    course = load_course_from_dict(json_data, creator_id, organization_id)
    await save_course_to_db(session, course)
    return course


# ===================================================================
# 4. Точка входа (запуск)
# ===================================================================


async def main() -> None:
    """Импортирует все уникальные курсы из JSON-файлов в courses/."""
    organization_id = UUID("01a26674-a841-71cd-b081-f7cfa8d9fa10")
    creator_id = UUID("01a26674-9c36-7035-bb8a-36184ef652ea")

    course_files = sorted(COURSES_DIR.glob("*.json"))
    if not course_files:
        raise FileNotFoundError(f"В папке {COURSES_DIR} не найдено JSON-файлов")

    imported_ids: set[UUID] = set()
    imported_count = 0
    skipped_count = 0

    for course_file in course_files:
        with course_file.open(encoding="utf-8") as file:
            json_data = json.load(file)

        course_data = json_data.get("course") if isinstance(json_data, dict) else None
        if not isinstance(course_data, dict):
            print(f"⏭️ Пропуск {course_file.name}: файл не содержит объект course")
            skipped_count += 1
            continue

        course_id = UUID(course_data["id"]) if course_data.get("id") else None
        if course_id is not None and course_id in imported_ids:
            print(f"⏭️ Пропуск {course_file.name}: курс {course_id} уже импортирован")
            skipped_count += 1
            continue

        course = load_course_from_dict(json_data, creator_id, organization_id)
        async with session_factory() as session:
            try:
                await save_course_to_db(session, course)
            except Exception:
                await session.rollback()
                raise

        imported_ids.add(course.id)
        imported_count += 1
        print(f"✅ Курс '{course.title}' успешно загружен (ID: {course.id})")

    print(f"🎉 Загружено курсов: {imported_count}; пропущено файлов: {skipped_count}")


if __name__ == "__main__":
    asyncio.run(main())
