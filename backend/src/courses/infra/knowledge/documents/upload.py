from fastapi import UploadFile

from src.courses.domain.knowledge.exceptions import PayloadTooLargeError

MAX_FILE_SIZE = 30 * 1024 * 1024
UPLOAD_CHUNK_SIZE = 1024 * 1024


async def read_upload_with_limit(file: UploadFile) -> bytes:
    """Читает UploadFile порциями и проверяет фактический размер."""
    chunks: list[bytes] = []
    total_size = 0

    while chunk := await file.read(UPLOAD_CHUNK_SIZE):
        total_size += len(chunk)
        if total_size > MAX_FILE_SIZE:
            raise PayloadTooLargeError
        chunks.append(chunk)

    return b"".join(chunks)
