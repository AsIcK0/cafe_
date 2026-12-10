"""Хранение фотографий и сканов договоров в папке данных приложения."""
from __future__ import annotations

import logging
import shutil
from enum import StrEnum
from pathlib import Path, PurePosixPath
from uuid import uuid4

log = logging.getLogger(__name__)

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 МБ


class FileKind(StrEnum):
    PHOTO = "photo"
    CONTRACT = "contract"


_ALLOWED: dict[FileKind, tuple[str, ...]] = {
    FileKind.PHOTO: (".jpg", ".jpeg", ".png"),
    FileKind.CONTRACT: (".pdf", ".jpg", ".jpeg", ".png"),
}
_SUBDIR = {FileKind.PHOTO: "files/photos", FileKind.CONTRACT: "files/contracts"}
_LABEL = {FileKind.PHOTO: "Фотография", FileKind.CONTRACT: "Скан трудового договора"}
_FORMATS_TEXT = {FileKind.PHOTO: "JPG, PNG", FileKind.CONTRACT: "PDF, JPG, PNG"}
_SIGNATURES = {
    ".jpg": b"\xff\xd8\xff",
    ".jpeg": b"\xff\xd8\xff",
    ".png": b"\x89PNG\r\n\x1a\n",
    ".pdf": b"%PDF",
}
IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png")


def allowed_extensions(kind: FileKind) -> tuple[str, ...]:
    return _ALLOWED[kind]


def kind_label(kind: FileKind) -> str:
    return _LABEL[kind]


def file_dialog_filter(kind: FileKind) -> str:
    """Фильтр для диалога выбора файла.

    Расширения перечислены в обоих регистрах: на Linux диалог выбора файла учитывает регистр,
    и без этого файл вида IMG_0001.JPG не был бы виден.
    """
    patterns = " ".join(f"*{e}" for ext in _ALLOWED[kind] for e in (ext, ext.upper()))
    return f"{_LABEL[kind]} ({_FORMATS_TEXT[kind]}) ({patterns})"


def check_file(path: Path, kind: FileKind) -> str | None:
    """Проверяет файл. Возвращает текст ошибки или None, если файл подходит."""
    label = _LABEL[kind]
    if not path.is_file():
        return f"{label}: файл не найден."
    ext = path.suffix.lower()
    if ext not in _ALLOWED[kind]:
        return f"{label}: недопустимый формат. Допустимо: {_FORMATS_TEXT[kind]}."
    size = path.stat().st_size
    if size == 0:
        return f"{label}: файл пустой."
    if size > MAX_FILE_SIZE:
        return f"{label}: размер файла больше 10 МБ."
    try:
        with path.open("rb") as fh:
            head = fh.read(8)
    except OSError:
        log.exception("Не удалось прочитать файл %s", path)
        return f"{label}: не удалось прочитать файл."
    if not head.startswith(_SIGNATURES[ext]):
        return f"{label}: содержимое файла не соответствует формату {ext[1:].upper()}."
    return None


class FileStorage:
    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir

    def store(self, source: Path, kind: FileKind) -> str:
        """Копирует файл в папку данных. Возвращает относительный путь (с прямыми слешами)."""
        ext = source.suffix.lower()
        relative = PurePosixPath(_SUBDIR[kind]) / f"{uuid4().hex}{ext}"
        target = self.absolute(relative.as_posix())
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        return relative.as_posix()

    def absolute(self, relative: str) -> Path:
        return self.base_dir / Path(relative)

    def delete(self, relative: str) -> None:
        try:
            self.absolute(relative).unlink(missing_ok=True)
        except OSError:
            log.warning("Не удалось удалить файл %s", relative, exc_info=True)
