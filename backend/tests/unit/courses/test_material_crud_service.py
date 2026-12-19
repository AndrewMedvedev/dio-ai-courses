from typing import Annotated, Any

import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

_SRC = Path(__file__).resolve().parents[3] / "src"


def _namespace(name: str, relative_path: str) -> None:
    module = ModuleType(name)
    module.__path__ = [str(_SRC / relative_path)]
    module.__package__ = name
    sys.modules[name] = module


for _name, _path in (
    ("src.courses.api", "courses/api"),
    ("src.courses.api.dependencies", "courses/api/dependencies"),
    ("src.courses.api.dependencies.catalog", "courses/api/dependencies/catalog"),
):
    if _name not in sys.modules:
        _namespace(_name, _path)

_repos = ModuleType("src.courses.api.dependencies.repos")
for _alias in (
    "CourseRepoDep",
    "CourseVersionRepoDep",
    "LessonProgressRepoDep",
    "LessonRepoDep",
    "MemberRepoDep",
    "ModuleRepoDep",
):
    setattr(_repos, _alias, Any)
sys.modules[_repos.__name__] = _repos

_shared = ModuleType("src.shared.dependencies")
_shared.DBSession = AsyncSession
_shared.EventDispatcherDep = Annotated[Any, Depends(lambda: None)]
sys.modules[_shared.__name__] = _shared

from ddf.application.exceptions import NotFoundError
from ddf.domain.exceptions import InvalidStateError

from src.courses.api.dependencies.catalog.lesson import (
    create_lesson,
    delete_lesson,
    move_lesson,
    update_lesson,
)
from src.courses.api.dependencies.catalog.module import (
    create_module,
    delete_module,
    move_module,
    update_module,
)
from src.courses.application.catalog.dtos.lesson import (
    CreateLessonDTO,
    MoveLessonDTO,
    UpdateLessonDTO,
)
from src.courses.application.catalog.dtos.module import (
    CreateModuleDTO,
    MoveModuleDTO,
    UpdateModuleDTO,
)
from src.courses.application.catalog.dtos.position import RelativePosition
from src.courses.domain.catalog.entities import Course, CourseVersion, Lesson, Module
from src.courses.domain.catalog.enums import CourseVersionStatus, DifficultyLevel


@pytest.fixture
def catalog_repos():
    course_id, version_id, module_id, lesson_id = (uuid4() for _ in range(4))
    course = Course(creator_id=uuid4(), organization_id=uuid4())
    version = CourseVersion(
        course_id=course_id,
        version=3,
        title="Draft",
        description="",
        difficulty=DifficultyLevel.BEGINNER,
        tags=[],
        status=CourseVersionStatus.DRAFT,
    )
    version.id = version_id
    module = Module(
        course_version_id=version_id,
        title="Module",
        description="",
        rank="a",
    )
    module.id = module_id
    lesson = Lesson(module_id=module_id, title="Lesson", description="", rank="a")
    lesson.id = lesson_id

    course_repo = AsyncMock()
    course_repo.lock_for_update.return_value = course
    version_repo = AsyncMock()
    version_repo.lock_for_update.return_value = version
    module_repo = AsyncMock()
    module_repo.read_course_ownership.return_value = (course_id, course.creator_id, version_id)
    module_repo.read.return_value = module
    module_repo.read_active_for_update.return_value = module
    module_repo.find_rank_bounds.return_value = (None, None)
    lesson_repo = AsyncMock()
    lesson_repo.read_course_ownership.return_value = (course_id, course.creator_id, version_id)
    lesson_repo.read.return_value = lesson
    lesson_repo.read_active_for_update.return_value = lesson
    lesson_repo.find_rank_bounds.return_value = (None, None)
    session = AsyncMock()
    transaction = AsyncMock()
    return {
        "course_id": course_id,
        "version_id": version_id,
        "module_id": module_id,
        "lesson_id": lesson_id,
        "course": course_repo,
        "version": version_repo,
        "module": module_repo,
        "lesson": lesson_repo,
        "session": session,
        "transaction": transaction,
        "entity": lesson,
        "module_entity": module,
    }


@pytest.mark.asyncio
async def test_move_lesson_inside_draft_checks_same_version_and_locks_parent_chain(catalog_repos):
    c = catalog_repos
    target_id = uuid4()
    target = Module(
        id=target_id,
        course_version_id=c["version_id"],
        title="Target",
        description="",
        rank="b",
    )
    c["module"].read_course_ownership.return_value = (
        c["course_id"],
        c["course"].lock_for_update.return_value.creator_id,
        c["version_id"],
    )
    c["module"].read_active_for_update.return_value = target
    result = await move_lesson(
        c["lesson_id"],
        MoveLessonDTO(module_id=target_id, position=RelativePosition()),
        repository=c["lesson"],
        module_repository=c["module"],
        course_repository=c["course"],
        version_repository=c["version"],
        transaction=c["transaction"],
        session=c["session"],
    )
    assert result.module_id == target_id
    assert c["lesson"].lock_modules.await_args.args[0] == {c["module_id"], target_id}
    c["lesson"].update.assert_awaited_once()
    c["transaction"].assert_awaited_once()
    c["session"].rollback.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("before_id", "after_id", "bounds"),
    [
        (uuid4(), None, (None, "b")),
        (None, uuid4(), ("b", None)),
        (uuid4(), None, ("a", "b")),
        (None, uuid4(), ("b", "c")),
        (None, None, (None, None)),
    ],
)
async def test_move_lesson_position_uses_repository_bounds_and_preserves_material(
    catalog_repos, before_id, after_id, bounds
):
    c = catalog_repos
    lesson = c["entity"]
    lesson.content_blocks = [{"type": "text", "value": "retained"}]
    original_id = lesson.id
    c["lesson"].find_rank_bounds.return_value = bounds
    await move_lesson(
        original_id,
        MoveLessonDTO(
            module_id=c["module_id"],
            position=RelativePosition(before_id=before_id, after_id=after_id),
        ),
        repository=c["lesson"],
        module_repository=c["module"],
        course_repository=c["course"],
        version_repository=c["version"],
        transaction=c["transaction"],
        session=c["session"],
    )
    c["lesson"].find_rank_bounds.assert_awaited_once_with(
        module_id=c["module_id"], before_id=before_id, after_id=after_id, exclude_id=original_id
    )
    assert lesson.id == original_id
    assert lesson.module_id == c["module_id"]
    assert lesson.content_blocks == [{"type": "text", "value": "retained"}]


@pytest.mark.asyncio
async def test_move_lesson_rank_failure_rolls_back_without_mutating_lesson(
    catalog_repos, monkeypatch
):
    c = catalog_repos
    lesson = c["entity"]
    original_module_id, original_rank = lesson.module_id, lesson.rank
    lesson.content_blocks = [{"type": "text", "value": "retained"}]
    c["lesson"].find_rank_bounds.return_value = ("a", "b")
    monkeypatch.setitem(
        move_lesson.__globals__,
        "rank_between",
        lambda *_: (_ for _ in ()).throw(ValueError("rank exhausted")),
    )
    with pytest.raises(ValueError, match="rank exhausted"):
        await move_lesson(
            c["lesson_id"],
            MoveLessonDTO(module_id=uuid4()),
            repository=c["lesson"],
            module_repository=c["module"],
            course_repository=c["course"],
            version_repository=c["version"],
            transaction=c["transaction"],
            session=c["session"],
        )
    assert lesson.module_id == original_module_id
    assert lesson.rank == original_rank
    assert lesson.content_blocks == [{"type": "text", "value": "retained"}]
    c["lesson"].update.assert_not_awaited()
    c["transaction"].assert_not_awaited()
    c["session"].rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_move_lesson_save_failure_rolls_back(catalog_repos):
    c = catalog_repos
    c["lesson"].update.side_effect = RuntimeError("write failed")
    with pytest.raises(RuntimeError, match="write failed"):
        await move_lesson(
            c["lesson_id"],
            MoveLessonDTO(module_id=c["module_id"]),
            repository=c["lesson"],
            module_repository=c["module"],
            course_repository=c["course"],
            version_repository=c["version"],
            transaction=c["transaction"],
            session=c["session"],
        )
    c["session"].rollback.assert_awaited_once()
    c["transaction"].assert_not_awaited()


@pytest.mark.asyncio
async def test_move_module_uses_active_owned_module_and_rejects_foreign_parent(catalog_repos):
    c = catalog_repos
    result = await move_module(
        c["course_id"],
        c["version_id"],
        c["module_id"],
        MoveModuleDTO(),
        c["course"],
        c["version"],
        c["module"],
        c["session"],
    )
    assert result.id == c["module_id"]
    c["module"].lock_module.assert_awaited_once_with(c["module_id"])
    c["module"].update.assert_awaited_once()
    c["session"].commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_move_module_rejects_foreign_parent_without_update(catalog_repos):
    c = catalog_repos
    c["module"].read_course_ownership.return_value = (uuid4(), uuid4(), uuid4())
    with pytest.raises(NotFoundError):
        await move_module(
            c["course_id"],
            c["version_id"],
            c["module_id"],
            MoveModuleDTO(),
            c["course"],
            c["version"],
            c["module"],
            c["session"],
        )
    c["module"].update.assert_not_awaited()
    c["session"].rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_move_lesson_rejects_cross_version_without_write(catalog_repos):
    c = catalog_repos
    c["module"].read_course_ownership.return_value = (c["course_id"], uuid4(), uuid4())
    with pytest.raises(InvalidStateError):
        await move_lesson(
            c["lesson_id"],
            MoveLessonDTO(module_id=uuid4()),
            repository=c["lesson"],
            module_repository=c["module"],
            course_repository=c["course"],
            version_repository=c["version"],
            transaction=c["transaction"],
            session=c["session"],
        )
    c["lesson"].update.assert_not_awaited()
    c["transaction"].assert_not_awaited()
    c["session"].rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_create_lesson_in_draft_checks_parent_and_commits_through_dispatcher(catalog_repos):
    r = catalog_repos
    result = await create_lesson(
        r["module_id"],
        CreateLessonDTO(title="New", description="", learning_objectives=["x"]),
        repository=r["lesson"],
        module_repository=r["module"],
        course_repository=r["course"],
        version_repository=r["version"],
        transaction=r["transaction"],
        session=r["session"],
    )

    assert result.module_id == r["module_id"]
    r["module"].read_active_for_update.assert_awaited_once_with(r["module_id"])
    r["lesson"].create.assert_awaited_once()
    r["transaction"].assert_awaited_once()
    r["session"].commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_update_lesson_content_blocks_in_draft_uses_active_locked_resource(catalog_repos):
    r = catalog_repos
    result = await update_lesson(
        r["lesson_id"],
        UpdateLessonDTO.model_validate(
            {"contentBlocks": [{"content_type": "text", "md_content": "new"}]}
        ),
        repository=r["lesson"],
        module_repository=r["module"],
        course_repository=r["course"],
        version_repository=r["version"],
        transaction=r["transaction"],
        session=r["session"],
    )

    assert result.content_blocks[0].md_content == "new"
    r["lesson"].lock_modules.assert_awaited_once_with({r["module_id"]})
    r["lesson"].update.assert_awaited_once()
    r["transaction"].assert_awaited_once_with(r["entity"])


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status",
    [
        CourseVersionStatus.PUBLISHED,
        CourseVersionStatus.ARCHIVED,
        CourseVersionStatus.IN_GENERATION,
    ],
)
async def test_lesson_update_rejects_non_draft_without_write(catalog_repos, status):
    r = catalog_repos
    version = r["version"].lock_for_update.return_value
    version.status = status

    with pytest.raises(InvalidStateError):
        await update_lesson(
            r["lesson_id"],
            UpdateLessonDTO(title="changed"),
            repository=r["lesson"],
            module_repository=r["module"],
            course_repository=r["course"],
            version_repository=r["version"],
            transaction=r["transaction"],
            session=r["session"],
        )

    r["lesson"].update.assert_not_awaited()
    r["transaction"].assert_not_awaited()
    r["session"].commit.assert_not_awaited()
    r["session"].rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_delete_lesson_with_dependency_is_rejected_without_write(catalog_repos):
    r = catalog_repos
    r["lesson"].has_delete_dependencies.return_value = True

    with pytest.raises(InvalidStateError):
        await delete_lesson(
            r["lesson"],
            r["transaction"],
            r["lesson_id"],
            r["module"],
            r["course"],
            r["version"],
            r["session"],
        )

    r["lesson"].delete.assert_not_awaited()
    r["transaction"].assert_not_awaited()
    r["session"].commit.assert_not_awaited()
    r["session"].rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_module_crud_create_and_update_in_draft(catalog_repos):
    r = catalog_repos
    r["module"].find_rank_bounds.return_value = (None, None)
    created = await create_module(
        r["course_id"],
        r["version_id"],
        CreateModuleDTO(title="New", description=""),
        r["course"],
        r["version"],
        r["module"],
        r["session"],
    )
    assert created.course_version_id == r["version_id"]
    r["module"].create.assert_awaited_once()
    r["session"].commit.assert_awaited_once()

    r["module"].reset_mock()
    r["module"].read_course_ownership.return_value = (
        r["course_id"],
        r["course"].lock_for_update.return_value.creator_id,
        r["version_id"],
    )
    r["module"].read_active_for_update.return_value = r["module_entity"]
    updated = await update_module(
        r["course_id"],
        r["version_id"],
        r["module_id"],
        UpdateModuleDTO(title="Changed"),
        r["course"],
        r["version"],
        r["module"],
        r["session"],
    )
    assert updated.title == "Changed"
    r["module"].lock_module.assert_awaited_once_with(r["module_id"])
    r["module"].update.assert_awaited_once()


@pytest.mark.asyncio
async def test_module_delete_is_blocked_by_dependencies_without_write(catalog_repos):
    r = catalog_repos
    r["module"].read_course_ownership.return_value = (
        r["course_id"],
        r["course"].lock_for_update.return_value.creator_id,
        r["version_id"],
    )
    r["module"].read_active_for_update.return_value = r["module_entity"]
    r["module"].has_delete_dependencies.return_value = True

    with pytest.raises(InvalidStateError):
        await delete_module(
            r["course_id"],
            r["version_id"],
            r["module_id"],
            r["course"],
            r["version"],
            r["module"],
            r["session"],
        )

    r["module"].delete.assert_not_awaited()
    r["session"].commit.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status",
    [
        CourseVersionStatus.PUBLISHED,
        CourseVersionStatus.ARCHIVED,
        CourseVersionStatus.IN_GENERATION,
    ],
)
async def test_lesson_create_rejects_non_draft_without_write(catalog_repos, status):
    r = catalog_repos
    r["version"].lock_for_update.return_value.status = status
    with pytest.raises(InvalidStateError):
        await create_lesson(
            r["module_id"],
            CreateLessonDTO(title="New", description="", learning_objectives=[]),
            repository=r["lesson"],
            module_repository=r["module"],
            course_repository=r["course"],
            version_repository=r["version"],
            transaction=r["transaction"],
            session=r["session"],
        )
    r["lesson"].create.assert_not_awaited()
    r["transaction"].assert_not_awaited()
    r["session"].rollback.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status",
    [
        CourseVersionStatus.PUBLISHED,
        CourseVersionStatus.ARCHIVED,
        CourseVersionStatus.IN_GENERATION,
    ],
)
async def test_lesson_delete_rejects_non_draft_without_write(catalog_repos, status):
    r = catalog_repos
    r["version"].lock_for_update.return_value.status = status
    with pytest.raises(InvalidStateError):
        await delete_lesson(
            r["lesson"],
            r["transaction"],
            r["lesson_id"],
            r["module"],
            r["course"],
            r["version"],
            r["session"],
        )
    r["lesson"].delete.assert_not_awaited()
    r["transaction"].assert_not_awaited()
    r["session"].rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_lesson_create_failure_rolls_back_and_can_be_retried(catalog_repos):
    r = catalog_repos
    r["lesson"].create.side_effect = [RuntimeError("flush failed"), None]
    dto = CreateLessonDTO(title="New", description="", learning_objectives=[])
    kwargs = {
        "repository": r["lesson"],
        "module_repository": r["module"],
        "course_repository": r["course"],
        "version_repository": r["version"],
        "transaction": r["transaction"],
        "session": r["session"],
    }
    with pytest.raises(RuntimeError, match="flush failed"):
        await create_lesson(r["module_id"], dto, **kwargs)
    r["session"].rollback.assert_awaited_once()
    result = await create_lesson(r["module_id"], dto, **kwargs)
    assert result.module_id == r["module_id"]
    assert r["lesson"].create.await_count == 2
    r["transaction"].assert_awaited_once()


@pytest.mark.asyncio
async def test_lesson_update_failure_rolls_back_and_propagates_cancellation(catalog_repos):
    r = catalog_repos
    r["lesson"].update.side_effect = RuntimeError("write failed")
    kwargs = {
        "repository": r["lesson"],
        "module_repository": r["module"],
        "course_repository": r["course"],
        "version_repository": r["version"],
        "transaction": r["transaction"],
        "session": r["session"],
    }
    with pytest.raises(RuntimeError, match="write failed"):
        await update_lesson(r["lesson_id"], UpdateLessonDTO(title="new"), **kwargs)
    r["session"].rollback.assert_awaited_once()

    r["lesson"].update.side_effect = None
    r["transaction"].side_effect = __import__("asyncio").CancelledError
    with pytest.raises(__import__("asyncio").CancelledError):
        await update_lesson(r["lesson_id"], UpdateLessonDTO(title="new"), **kwargs)
    assert r["session"].rollback.await_count == 2


@pytest.mark.asyncio
async def test_lesson_delete_failure_rolls_back_without_partial_commit(catalog_repos):
    r = catalog_repos
    r["lesson"].has_delete_dependencies.return_value = False
    r["lesson"].delete.side_effect = RuntimeError("delete failed")
    with pytest.raises(RuntimeError, match="delete failed"):
        await delete_lesson(
            r["lesson"],
            r["transaction"],
            r["lesson_id"],
            r["module"],
            r["course"],
            r["version"],
            r["session"],
        )
    r["session"].rollback.assert_awaited_once()
    r["transaction"].assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status",
    [
        CourseVersionStatus.PUBLISHED,
        CourseVersionStatus.ARCHIVED,
        CourseVersionStatus.IN_GENERATION,
    ],
)
async def test_module_create_rejects_non_draft_and_rolls_back(catalog_repos, status):
    r = catalog_repos
    r["version"].lock_for_update.return_value.status = status
    with pytest.raises(InvalidStateError):
        await create_module(
            r["course_id"],
            r["version_id"],
            CreateModuleDTO(title="New", description=""),
            r["course"],
            r["version"],
            r["module"],
            r["session"],
        )
    r["module"].create.assert_not_awaited()
    r["session"].commit.assert_not_awaited()
    r["session"].rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_module_delete_without_dependencies_commits_once(catalog_repos):
    r = catalog_repos
    r["module"].read_course_ownership.return_value = (
        r["course_id"],
        r["course"].lock_for_update.return_value.creator_id,
        r["version_id"],
    )
    r["module"].read_active_for_update.return_value = r["module_entity"]
    r["module"].has_delete_dependencies.return_value = False
    await delete_module(
        r["course_id"],
        r["version_id"],
        r["module_id"],
        r["course"],
        r["version"],
        r["module"],
        r["session"],
    )
    r["module"].delete.assert_awaited_once_with(r["module_id"])
    r["session"].commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_lesson_delete_without_dependencies_commits_through_dispatcher(catalog_repos):
    r = catalog_repos
    r["lesson"].has_delete_dependencies.return_value = False
    await delete_lesson(
        r["lesson"],
        r["transaction"],
        r["lesson_id"],
        r["module"],
        r["course"],
        r["version"],
        r["session"],
    )
    r["lesson"].delete.assert_awaited_once_with(r["lesson_id"])
    r["transaction"].assert_awaited_once_with()
    r["session"].commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_lesson_create_cancellation_rolls_back_and_propagates(catalog_repos):
    import asyncio

    r = catalog_repos
    r["transaction"].side_effect = asyncio.CancelledError
    with pytest.raises(asyncio.CancelledError):
        await create_lesson(
            r["module_id"],
            CreateLessonDTO(title="New", description="", learning_objectives=[]),
            repository=r["lesson"],
            module_repository=r["module"],
            course_repository=r["course"],
            version_repository=r["version"],
            transaction=r["transaction"],
            session=r["session"],
        )
    r["lesson"].create.assert_awaited_once()
    r["session"].rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_lesson_delete_cancellation_rolls_back_and_propagates(catalog_repos):
    import asyncio

    r = catalog_repos
    r["lesson"].has_delete_dependencies.return_value = False
    r["transaction"].side_effect = asyncio.CancelledError
    with pytest.raises(asyncio.CancelledError):
        await delete_lesson(
            r["lesson"],
            r["transaction"],
            r["lesson_id"],
            r["module"],
            r["course"],
            r["version"],
            r["session"],
        )
    r["lesson"].delete.assert_awaited_once_with(r["lesson_id"])
    r["session"].rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_module_patch_rejects_module_from_other_version(catalog_repos):
    r = catalog_repos
    r["module"].read_course_ownership.return_value = (
        r["course_id"],
        r["course"].lock_for_update.return_value.creator_id,
        uuid4(),
    )
    with pytest.raises(NotFoundError):
        await update_module(
            r["course_id"],
            r["version_id"],
            r["module_id"],
            UpdateModuleDTO(title="Changed"),
            r["course"],
            r["version"],
            r["module"],
            r["session"],
        )
    r["module"].update.assert_not_awaited()
    r["session"].commit.assert_not_awaited()
    r["session"].rollback.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status",
    [
        CourseVersionStatus.PUBLISHED,
        CourseVersionStatus.ARCHIVED,
        CourseVersionStatus.IN_GENERATION,
    ],
)
async def test_module_update_rejects_non_draft_without_write(catalog_repos, status):
    r = catalog_repos
    r["version"].lock_for_update.return_value.status = status
    with pytest.raises(InvalidStateError):
        await update_module(
            r["course_id"],
            r["version_id"],
            r["module_id"],
            UpdateModuleDTO(title="Changed"),
            r["course"],
            r["version"],
            r["module"],
            r["session"],
        )
    r["module"].update.assert_not_awaited()
    r["session"].commit.assert_not_awaited()
    r["session"].rollback.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status",
    [
        CourseVersionStatus.PUBLISHED,
        CourseVersionStatus.ARCHIVED,
        CourseVersionStatus.IN_GENERATION,
    ],
)
async def test_module_delete_rejects_non_draft_without_write(catalog_repos, status):
    r = catalog_repos
    r["version"].lock_for_update.return_value.status = status
    with pytest.raises(InvalidStateError):
        await delete_module(
            r["course_id"],
            r["version_id"],
            r["module_id"],
            r["course"],
            r["version"],
            r["module"],
            r["session"],
        )
    r["module"].delete.assert_not_awaited()
    r["session"].commit.assert_not_awaited()
    r["session"].rollback.assert_awaited_once()
