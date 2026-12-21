import asyncio
import logging
import os
from pathlib import Path
from uuid import UUID

from src.core.database import import_all_models, session_factory
from src.core.settings import INSTALLED_MODULES
from src.courses.api.dependencies.knowledge.document import create_document
from src.courses.api.knowledge.v1.documents import ALLOWED_EXTENSIONS
from src.courses.infra.knowledge.database.repos.document import SqlDocumentRepository
from src.courses.infra.knowledge.documents import MAX_FILE_SIZE, document_pipeline
from src.iam.infra.database.repos.user import SqlUserRepository

logger = logging.getLogger(__name__)
DOCUMENTS_DIR = Path(__file__).resolve().parents[1] / "its_pdf"


async def import_document(path: Path, user_id: UUID) -> None:
    with path.open("rb") as file:
        content = file.read(MAX_FILE_SIZE + 1)
    if not content:
        raise ValueError("Файл пустой")
    if len(content) > MAX_FILE_SIZE:
        raise ValueError(f"Размер файла превышает {MAX_FILE_SIZE} байт")

    docs = await document_pipeline(file=content, file_extension=path.suffix.lower())
    async with session_factory() as session:
        root = await create_document(
            repo=SqlDocumentRepository(session),  # pyright: ignore[reportArgumentType]
            session=session,
            docs=docs,
            user_id=user_id,
            file_name=path.name,
        )
    print(f"Загружен: {path.name} ({root.id})")
    if root.warning:
        print(f"Предупреждение: {root.warning}")


async def main(user_id: UUID) -> int:
    files = sorted(
        path
        for path in DOCUMENTS_DIR.glob("*")
        if path.is_file() and path.suffix.lower() in ALLOWED_EXTENSIONS
    )
    if not files:
        logger.info("Нет поддерживаемых файлов в %s", DOCUMENTS_DIR)
        return 0

    import_all_models(INSTALLED_MODULES)
    async with session_factory() as session:
        if not await SqlUserRepository(session).exists(user_id):
            raise RuntimeError(f"Пользователь {user_id} не найден")
        existing = {doc.title for doc in await SqlDocumentRepository(session).get_tocs(user_id)}

    uploaded = skipped = failed = 0
    for path in files:
        if path.name in existing:
            skipped += 1
            continue
        try:
            await import_document(path, user_id)
        except Exception:
            failed += 1
            logger.exception("Ошибка импорта: %s", path.name)
        else:
            uploaded += 1

    print(f"Загружено: {uploaded}, пропущено: {skipped}, ошибок: {failed}")
    return int(failed > 0)


if __name__ == "__main__":
    asyncio.run(main(UUID(os.environ["IMPORT_USER_ID"])))
