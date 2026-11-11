"""Qt model for queued R-code inputs."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt


@dataclass
class InputRow:
    path: Path
    size: int | None
    version: str = "desconhecido"
    codepage: str = "desconhecido"
    stage: str = "na fila"
    result: str = "pendente"
    error: str | None = None
    # Directory this file was discovered under ("Adicionar pasta"); None for files
    # added individually ("Adicionar .r"), matching InputCollection.roots semantics.
    root: Path | None = None


class InputListModel(QAbstractTableModel):
    """Unique input rows with status updates safe for the UI thread."""

    HEADERS = ("Arquivo", "Tamanho", "Versão", "Codepage", "Etapa", "Resultado")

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
                return row.version
            if index.column() == 3:
                return row.codepage
            if index.column() == 4:
                return row.stage
            if index.column() == 5:
                return row.result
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

    def add_paths(
        self,
        paths: list[Path] | tuple[Path, ...],
        roots: list[Path | None] | tuple[Path | None, ...] | None = None,
    ) -> int:
        existing = {row.path for row in self._rows}
        additions: list[InputRow] = []
        aligned_roots = roots if roots is not None else [None] * len(paths)
        for raw_path, root in zip(paths, aligned_roots):
            path = Path(raw_path).expanduser().resolve()
            if path in existing or not path.is_file() or path.suffix.casefold() != ".r":
                continue
            existing.add(path)
            try:
                size: int | None = path.stat().st_size
            except OSError:
                size = None
            additions.append(InputRow(path=path, size=size, root=root))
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

    def roots(self) -> tuple[Path | None, ...]:
        """Discovery root per queued row, aligned with `paths()`."""
        return tuple(row.root for row in self._rows)

    def set_status(self, path: Path, stage: str, error: str | None = None) -> None:
        resolved = Path(path).expanduser().resolve()
        for row_index, row in enumerate(self._rows):
            if row.path != resolved:
                continue
            row.stage = stage
            row.error = error
            model_index = self.index(row_index, 4)
            self.dataChanged.emit(model_index, model_index, [Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole])
            return

    def set_inspection_result(
        self,
        path: Path,
        *,
        version: str,
        codepage: str,
        result: str,
    ) -> None:
        resolved = Path(path).expanduser().resolve()
        for row_index, row in enumerate(self._rows):
            if row.path != resolved:
                continue
            row.version = version
            row.codepage = codepage
            row.result = result
            first = self.index(row_index, 2)
            last = self.index(row_index, 5)
            self.dataChanged.emit(first, last, [Qt.ItemDataRole.DisplayRole])
            return

    def row(self, row_index: int) -> InputRow | None:
        if row_index < 0 or row_index >= len(self._rows):
            return None
        return self._rows[row_index]
