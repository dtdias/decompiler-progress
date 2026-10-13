"""Settings dialog for the user-selected reference corpus."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..config import AppConfig


class SettingsDialog(QDialog):
    """Edit reference-corpus location without exposing it on the main page."""

    def __init__(self, settings: AppConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Configurações")
        self._settings = settings

        self.references_edit = QLineEdit(str(settings.references_directory))
        browse_button = QPushButton("Selecionar...")
        browse_button.clicked.connect(self._browse_references)
        references_row = QHBoxLayout()
        references_row.setContentsMargins(0, 0, 0, 0)
        references_row.addWidget(self.references_edit)
        references_row.addWidget(browse_button)

        form = QFormLayout()
        form.addRow("Pasta referencias", references_row)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def _browse_references(self) -> None:
        selected = QFileDialog.getExistingDirectory(
            self,
            "Selecionar pasta referencias",
            self.references_edit.text(),
        )
        if selected:
            self.references_edit.setText(selected)

    def settings(self) -> AppConfig:
        path = self.references_edit.text().strip()
        if not path:
            raise ValueError("Pasta referencias não pode ficar vazia")
        return replace(self._settings, references_directory=Path(path).expanduser())

    def _accept(self) -> None:
        try:
            self._settings = self.settings()
        except ValueError as error:
            QMessageBox.warning(self, "Configurações inválidas", str(error))
            return
        self.accept()
