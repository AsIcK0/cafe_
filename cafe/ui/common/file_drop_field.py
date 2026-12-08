"""Поле для файла: кнопка «Добавить» и перетаскивание файла мышью (drag-and-drop)."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QMimeData, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QDragEnterEvent, QDragMoveEvent, QDropEvent, QPixmap
from PySide6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from cafe.services.file_storage import (
    IMAGE_EXTENSIONS,
    FileKind,
    allowed_extensions,
    check_file,
    file_dialog_filter,
    kind_label,
)
from cafe.ui.common.messages import show_error

_STYLE = """
QFrame#fileDropField { border: 2px dashed #9e9e9e; border-radius: 6px; background: #fafafa; }
QFrame#fileDropField[dragOver="true"] { border-color: #1976d2; background: #e3f2fd; }
QFrame#fileDropField[error="true"] { border-color: #c62828; }
"""


class FileDropField(QFrame):
    fileChanged = Signal()

    def __init__(self, kind: FileKind, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._kind = kind
        self._new_file: Path | None = None
        self._existing: Path | None = None

        self.setObjectName("fileDropField")
        self.setAcceptDrops(True)
        self.setStyleSheet(_STYLE)

        self._preview_size = QSize(160, 160) if kind == FileKind.PHOTO else QSize(160, 90)
        self._preview = QLabel()
        self._preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview.setFixedSize(self._preview_size)
        self._preview.setWordWrap(True)
        self._preview.setStyleSheet("color: #616161;")
        self._name = QLabel()
        self._name.setWordWrap(True)
        self._name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._name.setStyleSheet("color: #424242; font-size: 11px;")

        self.add_button = QPushButton("Добавить")
        self.add_button.clicked.connect(self.choose_file)
        self.open_button = QPushButton("Открыть")
        self.open_button.clicked.connect(self._open_file)

        buttons = QHBoxLayout()
        buttons.addWidget(self.add_button)
        buttons.addWidget(self.open_button)

        layout = QVBoxLayout(self)
        layout.addWidget(self._preview, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(self._name)
        layout.addLayout(buttons)
        self._refresh()

    # ---------------------------------------------------------------- API

    @property
    def kind(self) -> FileKind:
        return self._kind

    def new_file(self) -> Path | None:
        """Файл, выбранный пользователем в этой форме (None — не менялся)."""
        return self._new_file

    def current_file(self) -> Path | None:
        return self._new_file or self._existing

    def set_existing(self, path: Path | None) -> None:
        self._existing = path
        self._new_file = None
        self._refresh()

    def set_file(self, path: Path) -> bool:
        error = check_file(path, self._kind)
        if error:
            show_error(self, error)
            return False
        self._new_file = path
        self._set_flag("error", False)
        self.setToolTip("")
        self._refresh()
        self.fileChanged.emit()
        return True

    def choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, f"{kind_label(self._kind)}: выбор файла", "", file_dialog_filter(self._kind)
        )
        if path:
            self.set_file(Path(path))

    # ---------------------------------------------------------------- drag-and-drop

    def _dropped_path(self, mime: QMimeData) -> Path | None:
        if not mime.hasUrls():
            return None
        urls = mime.urls()
        if len(urls) != 1 or not urls[0].isLocalFile():
            return None
        path = Path(urls[0].toLocalFile())
        return path if path.suffix.lower() in allowed_extensions(self._kind) else None

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if self._dropped_path(event.mimeData()):
            event.acceptProposedAction()
            self._set_flag("dragOver", True)
        else:
            event.ignore()

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:
        if self._dropped_path(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event) -> None:
        self._set_flag("dragOver", False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        self._set_flag("dragOver", False)
        path = self._dropped_path(event.mimeData())
        if path is None:
            event.ignore()
            return
        event.acceptProposedAction()
        self.set_file(path)

    # ---------------------------------------------------------------- внутреннее

    def _set_flag(self, name: str, value: bool) -> None:
        self.setProperty(name, value)
        self.style().unpolish(self)
        self.style().polish(self)

    def _refresh(self) -> None:
        current = self.current_file()
        self.open_button.setEnabled(current is not None and current.exists())
        if current is None:
            self._preview.setPixmap(QPixmap())
            self._preview.setText("Перетащите файл сюда\nили нажмите «Добавить»")
            self._name.setText("")
            return
        self._name.setText(current.name if self._new_file else "Файл сохранён в карточке")
        if current.suffix.lower() in IMAGE_EXTENSIONS:
            pixmap = QPixmap(str(current))
            if pixmap.isNull():
                self._preview.setText("Не удалось показать изображение")
            else:
                self._preview.setPixmap(
                    pixmap.scaled(
                        self._preview_size,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
        else:
            self._preview.setPixmap(QPixmap())
            self._preview.setText("PDF-документ")

    def _open_file(self) -> None:
        current = self.current_file()
        if current and current.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(current)))
