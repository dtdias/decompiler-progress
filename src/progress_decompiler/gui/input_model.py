"""Qt model for queued R-code inputs."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt


@dataclass
class InputRow:
    path: Path
    size: int | None
    status: str = "queued"
    error: str | None = None


class InputListModel(QAbstractTableModel):
    """Unique input rows with status updates safe for the UI thread."""

    HEADERS = ("Arquivo", "Tamanho", "Status")

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._rows: list[InputRow] = []

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self._rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self.HEADERS)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or index.row() >= len(self._rows):
            return None
        row = self._rows[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            if index.column() == 0:
                return str(row.path)
            if index.column() == 1:
                return "desconhecido" if row.size is None else f"{row.size:,} bytes"
            if index.column() == 2:
                return row.status
        if role == Qt.ItemDataRole.ToolTipRole:
            return row.error or str(row.path)
        if role == Qt.ItemDataRole.UserRole:
            return row.path
        return None

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole):
        if role != Qt.ItemDataRole.DisplayRole or orientation != Qt.Orientation.Horizontal:
            return None
        return self.HEADERS[section]

    def flags(self, index: QModelIndex) -> Qt.ItemFlag:
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        return Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable

    def add_paths(self, paths: list[Path] | tuple[Path, ...]) -> int:
        existing = {row.path for row in self._rows}
        additions: list[InputRow] = []
        for raw_path in paths:
            path = Path(raw_path).expanduser().resolve()
            if path in existing or not path.is_file() or path.suffix.casefold() != ".r":
                continue
            existing.add(path)
            try:
                size: int | None = path.stat().st_size
            except OSError:
                size = None
            additions.append(InputRow(path=path, size=size))
        if not additions:
            return 0
        first = len(self._rows)
        self.beginInsertRows(QModelIndex(), first, first + len(additions) - 1)
        self._rows.extend(additions)
        self.endInsertRows()
        return len(additions)

    def remove_rows(self, rows: list[int]) -> None:
        for row_index in sorted(set(rows), reverse=True):
            if row_index < 0 or row_index >= len(self._rows):
                continue
            self.beginRemoveRows(QModelIndex(), row_index, row_index)
            self._rows.pop(row_index)
            self.endRemoveRows()

    def clear(self) -> None:
        if not self._rows:
            return
        self.beginResetModel()
        self._rows.clear()
        self.endResetModel()

    def paths(self) -> tuple[Path, ...]:
        return tuple(row.path for row in self._rows)

    def set_status(self, path: Path, status: str, error: str | None = None) -> None:
        resolved = Path(path).expanduser().resolve()
        for row_index, row in enumerate(self._rows):
            if row.path != resolved:
                continue
            row.status = status
            row.error = error
            model_index = self.index(row_index, 2)
            self.dataChanged.emit(model_index, model_index, [Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole])
            return

    def row(self, row_index: int) -> InputRow | None:
        if row_index < 0 or row_index >= len(self._rows):
            return None
        return self._rows[row_index]
