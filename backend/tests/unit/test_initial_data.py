import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from scripts import add_ai_models, add_courses, add_documents


def test_courses_import_once_per_organization(tmp_path, monkeypatch):
    user, org = uuid4(), uuid4()
    source = tmp_path / "course.json"
    data = {"course": {"id": str(uuid4()), "title": "First"}}
    source.write_text(json.dumps(data))
    monkeypatch.setattr(add_courses, "COURSES_DIR", tmp_path)
    monkeypatch.setattr(add_courses, "session_factory", MagicMock())
    saved = set()
    courses = AsyncMock()
    courses.exists.side_effect = saved.__contains__
    courses.create.side_effect = lambda course: saved.add(course.id)
    versions = AsyncMock()
    monkeypatch.setattr(add_courses, "SqlCourseRepository", lambda _: courses)
    monkeypatch.setattr(add_courses, "SqlCourseVersionRepository", lambda _: versions)

    asyncio.run(add_courses.main(user, org))
    data["course"]["title"] = "Renamed"
    source.write_text(json.dumps(data))
    asyncio.run(add_courses.main(user, org))
    courses.create.assert_awaited_once()
    versions.create.assert_awaited_once()
    first_org_ids = saved.copy()
    asyncio.run(add_courses.main(user, uuid4()))
    assert saved > first_org_ids


def test_models_skip_existing_and_repeated_names(monkeypatch):
    first, second = add_ai_models.models[:2]
    names = {first["name"]}
    session = AsyncMock()
    session.scalars.return_value = names
    repo = AsyncMock()
    repo.create.side_effect = lambda model: names.add(model.name)
    monkeypatch.setattr(add_ai_models, "SqlAIModelRepository", lambda _: repo)
    for _ in range(2):
        asyncio.run(add_ai_models.add_models_to_db(session, [first, second, second]))
    repo.create.assert_awaited_once()
    assert repo.create.call_args.args[0].name == second["name"]
    repo.update.assert_not_awaited()


def test_documents_skip_imported_files(tmp_path, monkeypatch):
    user = uuid4()
    monkeypatch.setattr(add_documents, "DOCUMENTS_DIR", tmp_path)
    monkeypatch.setattr(add_documents, "session_factory", MagicMock())
    monkeypatch.setattr(add_documents, "import_all_models", MagicMock())
    users, docs = AsyncMock(), AsyncMock()
    users.exists.return_value = True
    docs.get_tocs.return_value = []
    monkeypatch.setattr(add_documents, "SqlUserRepository", lambda _: users)
    monkeypatch.setattr(add_documents, "SqlDocumentRepository", lambda _: docs)
    upload = AsyncMock()
    monkeypatch.setattr(add_documents, "import_document", upload)
    path = tmp_path / "example.pdf"
    path.touch()
    assert asyncio.run(add_documents.main(user)) == 0
    docs.get_tocs.return_value = [SimpleNamespace(title=path.name)]
    assert asyncio.run(add_documents.main(user)) == 0
    upload.assert_awaited_once_with(path, user)


def test_empty_or_missing_directories(tmp_path, monkeypatch):
    for folder in (tmp_path, tmp_path / "absent"):
        monkeypatch.setattr(add_documents, "DOCUMENTS_DIR", folder)
        monkeypatch.setattr(add_courses, "COURSES_DIR", folder)
        assert asyncio.run(add_documents.main(uuid4())) == 0
        asyncio.run(add_courses.main(uuid4(), uuid4()))
