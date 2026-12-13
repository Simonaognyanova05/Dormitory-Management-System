import os
import uuid
from functools import lru_cache
from pathlib import Path

from app.config import get_settings


class DocumentStorage:
    """Files under DOCUMENTS_PATH, by a random key: the original name never reaches the path."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)

    def _path(self, key: str) -> Path:
        return self.root / key[:2] / key

    def save(self, content: bytes) -> str:
        key = uuid.uuid4().hex
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".part")
        temporary.write_bytes(content)
        os.replace(temporary, path)  # a reader never sees a half-written file
        return key

    def read(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)


@lru_cache
def get_storage() -> DocumentStorage:
    return DocumentStorage(get_settings().documents_path)
