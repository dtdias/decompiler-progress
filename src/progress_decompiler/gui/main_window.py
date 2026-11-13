"""Portuguese PySide6 window for metadata and documentary R-code inspection."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QThread, QUrl, Qt
from PySide6.QtGui import QDesktopServices, QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTabWidget,
    QTableView,
    QVBoxLayout,
    QWidget,
    QLineEdit,
    QCheckBox,
    QComboBox,
    QProgressBar,
    QAbstractItemView,
)

from ..binary_diff import diff_r_code
from ..config import AppConfig, ConfigLoadResult, load_config, save_config
from ..inspection_service import collect_r_code_inputs
from ..models import InputCollection, InspectionProgress, InspectionResult
from ..openedge import OpenEdgeConfig
from ..report import write_json_report
from .input_model import InputListModel
from .workers import InspectionWorker


class MainWindow(QMainWindow):
    """Responsive-enough MVP window; heavy work stays in worker thread."""

    def __init__(self, config_result: ConfigLoadResult | None = None) -> None:
        super().__init__()
        self._config_result = config_result or load_config()
        self._settings = self._config_result.settings
        self._config_path = self._config_result.path
        self.setWindowTitle("Progress R Inspector")
        self.resize(1120, 760)
        self.setAcceptDrops(True)
        self._model = InputListModel(self)
        self._thread: QThread | None = None
        self._worker: InspectionWorker | None = None
        self._results: dict[Path, InspectionResult] = {}
        self._build_ui()
        for diagnostic in self._config_result.diagnostics:
            self._log(f"Configuração: {diagnostic}")

    def _build_ui(self) -> None:
        root = QWidget(self)
        layout = QVBoxLayout(root)

        title = QLabel("Progress R Inspector")
        title.setStyleSheet("font-size: 20px; font-weight: 700;")
        subtitle = QLabel("Inspeção estrutural somente leitura. Saída atual: .p documental CP850.")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        input_actions = QHBoxLayout()
        self.add_files_button = QPushButton("Adicionar .r")
        self.add_folder_button = QPushButton("Adicionar pasta")
        self.remove_button = QPushButton("Remover")
        self.clear_button = QPushButton("Limpar")
        for button in (self.add_files_button, self.add_folder_button, self.remove_button, self.clear_button):
            input_actions.addWidget(button)
        input_actions.addStretch(1)
        self.help_button = QPushButton("Ajuda")
        input_actions.addWidget(self.help_button)
        layout.addLayout(input_actions)

        self.input_table = QTableView()
        self.input_table.setModel(self._model)
        self.input_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.input_table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.input_table.setAlternatingRowColors(True)
        self.input_table.horizontalHeader().setStretchLastSection(True)
        self.input_table.doubleClicked.connect(self._show_selected_details)
        self.input_table.selectionModel().selectionChanged.connect(self._show_selected_details)
        layout.addWidget(self.input_table, 2)

        settings = QFormLayout()
        self.output_edit = QLineEdit(str(self._settings.output_directory))
        self.recursive_check = QCheckBox("Incluir subpastas")
        self.recursive_check.setChecked(self._settings.recursive_scan)
        self.profile_edit = QLineEdit(self._settings.rcode_profile)
        self.openedge_executable_edit = QLineEdit(
            str(self._settings.openedge_executable) if self._settings.openedge_executable is not None else ""
        )
        self.openedge_dlc_edit = QLineEdit(str(self._settings.openedge_dlc or ""))
        self.openedge_wrkdir_edit = QLineEdit(str(self._settings.openedge_wrkdir or ""))
        self.openedge_version_edit = QLineEdit(self._settings.openedge_version)
        self.line_ending_combo = QComboBox()
        self.line_ending_combo.addItem("CRLF", "crlf")
        self.line_ending_combo.addItem("LF", "lf")
        self.line_ending_combo.setCurrentIndex(self.line_ending_combo.findData(self._settings.line_ending))
        self.conflict_combo = QComboBox()
        self.conflict_combo.addItem("Recusar sobrescrita", "fail")
        self.conflict_combo.addItem("Adicionar sufixo", "suffix")
        conflict_index = self.conflict_combo.findData(self._settings.conflict_policy)
        if conflict_index >= 0:
            self.conflict_combo.setCurrentIndex(conflict_index)
        settings.addRow("Saída", self.output_edit)
        settings.addRow("Recursão", self.recursive_check)
        settings.addRow("Perfil R-code", self.profile_edit)
        settings.addRow("Conflitos", self.conflict_combo)
        settings.addRow("Fim de linha", self.line_ending_combo)
        settings.addRow("Executável OpenEdge (opcional)", self.openedge_executable_edit)
        settings.addRow("DLC OpenEdge (opcional)", self.openedge_dlc_edit)
        settings.addRow("WRKDIR OpenEdge (opcional)", self.openedge_wrkdir_edit)
        settings.addRow("Versão OpenEdge", self.openedge_version_edit)
        layout.addLayout(settings)

        actions = QHBoxLayout()
        self.analyze_button = QPushButton("Analisar (metadata)")
        self.cancel_button = QPushButton("Cancelar")
        self.open_output_button = QPushButton("Abrir saída")
        self.export_button = QPushButton("Exportar relatório")
        self.cancel_button.setEnabled(False)
        self.open_output_button.setEnabled(False)
        self.export_button.setEnabled(False)
        for button in (self.analyze_button, self.cancel_button, self.open_output_button, self.export_button):
            actions.addWidget(button)
        actions.addStretch(1)
        layout.addLayout(actions)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 1)
        self.progress_bar.setValue(0)
        layout.addWidget(self.progress_bar)

        splitter = QSplitter(Qt.Orientation.Vertical)
        self.details = QTabWidget()
        self.metadata_view = self._read_only_text()
        self.hexdump_view = self._read_only_text()
        self.symbols_view = self._read_only_text()
        self.code_view = self._read_only_text()
        self.evidence_view = self._read_only_text()
        self.diff_view = self._read_only_text()
        self.errors_view = self._read_only_text()
        self.details.addTab(self.metadata_view, "Metadados")
        self.details.addTab(self.hexdump_view, "Hexdump")
        self.details.addTab(self.symbols_view, "Símbolos")
        self.details.addTab(self.code_view, "Código .p")
        self.details.addTab(self.evidence_view, "Evidências")
        self.details.addTab(self.diff_view, "Diferenças")
        self.details.addTab(self.errors_view, "Erros")
        splitter.addWidget(self.details)
        self.log_view = self._read_only_text()
        splitter.addWidget(self.log_view)
        layout.addWidget(splitter, 1)

        self.status_label = QLabel("Pronto")
        layout.addWidget(self.status_label)
        self.setCentralWidget(root)

        self.add_files_button.clicked.connect(self._add_files)
        self.add_folder_button.clicked.connect(self._add_folder)
        self.remove_button.clicked.connect(self._remove_selected)
        self.clear_button.clicked.connect(self._clear_inputs)
        self.help_button.clicked.connect(self._show_help)
        self.analyze_button.clicked.connect(self._start_analysis)
        self.cancel_button.clicked.connect(self._cancel_analysis)
        self.open_output_button.clicked.connect(self._open_output)
        self.export_button.clicked.connect(self._export_report)

    @staticmethod
    def _read_only_text() -> QPlainTextEdit:
        view = QPlainTextEdit()
        view.setReadOnly(True)
        view.setStyleSheet("font-family: Consolas, 'Courier New', monospace; font-size: 12px;")
        return view

    def _add_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "Adicionar R-code", "", "R-code (*.r *.R)")
        self._add_candidates([Path(path) for path in paths])

    def _add_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Adicionar pasta")
        if path:
            self._add_candidates([Path(path)])

    def _add_candidates(self, paths: list[Path]) -> None:
        collection = collect_r_code_inputs(paths, recursive=self.recursive_check.isChecked())
        added = self._model.add_paths(list(collection.files), list(collection.roots))
        if added:
            self._log(f"{added} arquivo(s) adicionado(s).")
        if collection.duplicate_count:
            self._log(f"{collection.duplicate_count} entrada(s) duplicada(s) ignorada(s).")
        for item in collection.rejected:
            self._log(f"Ignorado: {item.path} — {item.reason}")
        self.status_label.setText(f"{self._model.rowCount()} arquivo(s) na fila")

    def _remove_selected(self) -> None:
        rows = [index.row() for index in self.input_table.selectionModel().selectedRows()]
        self._model.remove_rows(rows)
        self.status_label.setText(f"{self._model.rowCount()} arquivo(s) na fila")

    def _clear_inputs(self) -> None:
        self._model.clear()
        self._results.clear()
        self._clear_details()
        self.status_label.setText("Fila vazia")

    def _start_analysis(self) -> None:
        if self._thread is not None:
            return
        paths = self._model.paths()
        if not paths:
            self._log("Nenhum arquivo .r na fila.")
            return
        roots = self._model.roots()
        if not self._save_settings():
            return
        output = self._settings.output_directory
        policy = self._settings.conflict_policy
        executable = self._settings.openedge_executable
        dlc = self._settings.openedge_dlc
        wrkdir = self._settings.openedge_wrkdir
        openedge_config = (
            OpenEdgeConfig(executable=executable, dlc=dlc, wrkdir=wrkdir, version=self._settings.openedge_version)
            if executable is not None and dlc is not None and wrkdir is not None else None
        )
        self._results.clear()
        self.progress_bar.setRange(0, len(paths))
        self.progress_bar.setValue(0)
        self._set_running(True)
        self._log(f"Iniciando {len(paths)} inspeção(ões).")

        thread = QThread(self)
        worker = InspectionWorker(
            paths,
            None,
            output,
            self.recursive_check.isChecked(),
            policy,
            self._settings.line_ending,
            roots=roots,
            openedge_config=openedge_config,
        )
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(self._on_progress)
        worker.completed.connect(self._on_completed)
        worker.failed.connect(self._on_worker_failed)
        worker.completed.connect(thread.quit)
        worker.failed.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(self._on_thread_finished)
        self._thread = thread
        self._worker = worker
        thread.start()

    def _cancel_analysis(self) -> None:
        if self._worker is not None:
            self._worker.cancel()
            self.cancel_button.setEnabled(False)
            self._log("Cancelamento solicitado; aguardando worker.")

    def _on_progress(self, progress: InspectionProgress) -> None:
        self.progress_bar.setValue(progress.completed)
        if progress.current_path is not None:
            status = {
                "started": "analisando",
                "completed": "concluído",
                "failed": "falhou",
                "cancelled": "cancelado",
            }.get(progress.stage, progress.stage)
            self._model.set_status(progress.current_path, status, progress.message if progress.stage == "failed" else None)
            self.status_label.setText(f"{progress.completed}/{progress.total}: {status}")
        if progress.stage in {"completed", "failed", "cancelled"}:
            self._log(f"{progress.current_path}: {progress.message}")

    def _on_completed(self, collection: InputCollection, results: list[InspectionResult]) -> None:
        del collection
        self._results = {result.input_path.resolve(): result for result in results}
        for result in results:
            status = {
                "completed": "concluído",
                "failed": "falhou",
                "cancelled": "cancelado",
            }[result.status]
            self._model.set_status(result.input_path, status, result.error)
            detection = (result.report or {}).get("r_code_detection", {})
            self._model.set_inspection_result(
                result.input_path,
                version=str(detection.get("version", "desconhecido")),
                codepage=str(detection.get("codepage", "desconhecido")),
                result=result.result_class or result.status,
            )
            if result.report_path:
                self._log(f"Relatório: {result.report_path}")
            if result.source_path:
                self._log(f"Fonte documental CP850: {result.source_path}")
        self._log(
            f"Lote finalizado: {sum(item.status == 'completed' for item in results)} concluído(s), "
            f"{sum(item.status == 'failed' for item in results)} falha(s), "
            f"{sum(item.status == 'cancelled' for item in results)} cancelado(s)."
        )
        self._show_selected_details()

    def _on_worker_failed(self, message: str) -> None:
        self._log(f"Falha do worker: {message}")
        self.errors_view.setPlainText(message)

    def _on_thread_finished(self) -> None:
        self._thread = None
        self._worker = None
        self._set_running(False)
        self.status_label.setText("Pronto")

    def _set_running(self, running: bool) -> None:
        for widget in (
            self.add_files_button,
            self.add_folder_button,
            self.remove_button,
            self.clear_button,
            self.analyze_button,
        ):
            widget.setEnabled(not running)
        self.cancel_button.setEnabled(running)

    def _show_selected_details(self, *_args) -> None:
        selected_indexes = self.input_table.selectionModel().selectedRows()
        if not selected_indexes:
            return
        selected_rows = [self._model.row(index.row()) for index in selected_indexes]
        selected_paths = [row.path for row in selected_rows if row is not None]

        if len(selected_paths) == 2:
            self.diff_view.setPlainText(self._format_diff_tab(selected_paths, self._results))
            self.metadata_view.setPlainText(
                f"Modo de comparação diferencial ativo (2 arquivos selecionados):\n\n"
                f"1: {selected_paths[0]}\n"
                f"2: {selected_paths[1]}\n\n"
                f"Consulte a aba 'Diferenças' para o mapa de hunks binários."
            )
            return

        row = selected_rows[0] if selected_rows else None
        if row is None:
            return
        result = self._results.get(row.path.resolve())
        if result is None:
            self._clear_details()
            self.metadata_view.setPlainText(f"Arquivo selecionado: {row.path}\nStatus: Pendente de análise.")
            return
        report = result.report or {}
        r_code_metadata = report.get("r_code_metadata", {})
        meta_payload = {
            "r_code_metadata": {
                key: value for key, value in r_code_metadata.items() if key != "hex_preview"
            },
            "r_code_detection": report.get("r_code_detection", {}),
            "segments": report.get("segments"),
        }
        self.metadata_view.setPlainText(json.dumps(meta_payload, indent=2, ensure_ascii=False))
        self.hexdump_view.setPlainText(self._format_hexdump_tab(r_code_metadata))
        procedures = report.get("procedures", [])
        self.symbols_view.setPlainText(json.dumps(procedures, indent=2, ensure_ascii=False))
        self.code_view.setPlainText(self._format_code_tab(row.path, result))
        self.evidence_view.setPlainText(self._format_evidence_tab(row.path, result))
        self.diff_view.setPlainText(self._format_diff_tab(selected_paths, self._results))
        self.errors_view.setPlainText(result.error or "Nenhum erro.")
        self.open_output_button.setEnabled(result.report_path is not None)
        self.export_button.setEnabled(result.report is not None)

    def _clear_details(self) -> None:
        for view in (
            self.metadata_view,
            self.hexdump_view,
            self.symbols_view,
            self.code_view,
            self.evidence_view,
            self.diff_view,
            self.errors_view,
        ):
            view.clear()
        self.open_output_button.setEnabled(False)
        self.export_button.setEnabled(False)

    def _show_help(self) -> None:
        QMessageBox.information(
            self,
            "Sobre — Progress R Inspector",
            "Progress R Inspector v0.2.0\n\n"
            "Ferramenta de inspeção estrutural e recuperação baseada em evidência de binários R-code Progress OpenEdge ABL.\n\n"
            "• Leitura segura: Arquivos .r são tratados estritamente como dados binários não-confiáveis e nunca são executados.\n"
            "• Privacidade: O produto final não inclui nem exige corpus de referência interno.\n"
             "• Status atual (Fase 1 - MVP): .p documental parcial não compilável; o gate de opcodes permanece bloqueado para descompilação funcional.\n"
            "• Codificação de saída: CP850 obrigatório para qualquer código emitido.",
        )

    def _format_code_tab(self, path: Path, result: InspectionResult | None) -> str:
        if result is None or result.report is None:
            return "/* Selecione e analise um arquivo .r para visualizar o código ABL reconstruído ou esqueleto de metadados. */"
        report = result.report
        reconstructed = report.get("reconstructed_abl")
        if reconstructed:
            return str(reconstructed)

        result_class = result.result_class or report.get("result_class", "metadata")
        procedures = report.get("procedures", [])
        lines = [
            "/* =========================================================================",
            " * PROGRESS R-CODE INSPECTOR — CÓDIGO FONTE ABL",
            f" * Arquivo: {path.name}",
            f" * Caminho completo: {path}",
            f" * Classe de resultado: {result_class}",
            " * Status: NÃO RECONSTRUÍDO (Metadata Only)",
            " *",
            " * Restrição Técnica (PRD Seção 1, RF-08):",
            " * O gate de comprovação de opcodes para reconstrução funcional permanece bloqueado.",
            " * Este software opera estritamente como inspetor estrutural e extrator de metadados.",
            " * Nomes de procedure e strings isoladas NÃO são emitidos como descompilação funcional.",
            " * ========================================================================= */",
            "",
        ]
        if procedures:
            lines.append(f"/* PROCEDURES ESTRUTURALMENTE DETECTADAS ({len(procedures)}): */")
            lines.append("/* (Apenas nomes e assinaturas extraídos de marcadores binários NUL+PROC; corpos não recuperados) */\n")
            for proc in procedures:
                name = proc.get("name", "desconhecido")
                offset = proc.get("offset", "?")
                rule = proc.get("rule", "?")
                confidence = proc.get("confidence", "?")
                lines.append(f"PROCEDURE {name}:")
                lines.append(f"    /* Offset: {offset} | Regra: {rule} | Confiança: {confidence} */")
                lines.append("    /* [CORPO NÃO RECUPERADO - PROVA DE OPCODE INCONCLUSIVA] */")
                lines.append("END PROCEDURE.\n")
        else:
            lines.append("/* Nenhuma procedure com marcador NUL+PROC identificada neste arquivo. */")
        return "\n".join(lines)

    @staticmethod
    def _format_hexdump_tab(metadata: dict[str, object]) -> str:
        preview = metadata.get("hex_preview")
        if not isinstance(preview, dict):
            return "Hexdump indisponível para este resultado."
        text = preview.get("text")
        if not isinstance(text, str) or not text:
            return "Hexdump vazio."
        suffix = "\n\n[VISUALIZAÇÃO TRUNCADA]" if preview.get("truncated") else ""
        return text + suffix

    def _format_evidence_tab(self, path: Path, result: InspectionResult | None) -> str:
        if result is None or result.report is None:
            return "Selecione e analise um arquivo para visualizar evidências estruturais."
        report = result.report
        metadata = report.get("r_code_metadata", {})
        segments = report.get("segments") or {}
        return "\n".join(
            (
                "=== EVIDÊNCIAS E LIMITAÇÕES ===",
                f"Arquivo: {path.name}",
                f"Classe de resultado: {report.get('result_class', 'metadata')}",
                f"Afirmação: {report.get('claim', 'Não disponível')}",
                f"SHA-256: {metadata.get('sha256', 'Não disponível')}",
                f"Tamanho: {metadata.get('size', 'Não disponível')} bytes",
                f"Marcadores de procedure: {segments.get('procedure_marker_count', 0)}",
                f"Fonte documental: {result.source_path or 'não gravada'}",
                f"Textos candidatos: {(report.get('reconstruction') or {}).get('text_evidence_count', 0)}",
                "O corpus interno é usado apenas no desenvolvimento e não participa desta análise.",
                *(
                    f"Diagnóstico estrutural: {item}"
                    for item in segments.get("diagnostics", [])
                ),
            )
        )

    def _format_diff_tab(self, selected_paths: list[Path], results: dict[Path, InspectionResult]) -> str:
        if not selected_paths:
            return "Selecione um arquivo .r analisado (ou dois arquivos para diff binário)."

        if len(selected_paths) == 2:
            p1, p2 = selected_paths[0], selected_paths[1]
            try:
                diff_data = diff_r_code(p1, p2)
            except Exception as error:
                return f"Erro ao calcular diff binário entre '{p1.name}' e '{p2.name}':\n{error}"

            left = diff_data["left"]
            right = diff_data["right"]
            limits = diff_data["limits"]
            hunks = diff_data["hunks"]
            truncated = diff_data.get("hunks_truncated", False)

            lines = [
                "=== COMPARAÇÃO DIFERENCIAL DE BYTES (R-CODE) ===",
                f"Arquivo A (Esq): {left['path']}",
                f"  Tamanho: {left['size']} bytes | SHA-256: {left['sha256']}",
                f"  Procedures identificadas: {left['procedure_count']}",
                f"Arquivo B (Dir): {right['path']}",
                f"  Tamanho: {right['size']} bytes | SHA-256: {right['sha256']}",
                f"  Procedures identificadas: {right['procedure_count']}",
                "",
                f"Unidade de comparação: blocos de {limits['comparison_block_bytes']} bytes",
                f"Total de diferenças (hunks): {len(hunks)}" + (" [TRUNCADO NO LIMITE]" if truncated else ""),
                "Classificação: Byte differential evidence only; hunks are not opcode interpretations.",
                "=" * 60,
                "",
            ]
            if not hunks:
                lines.append("Nenhuma diferença de bytes encontrada entre os dois arquivos.")
            else:
                for idx, hunk in enumerate(hunks, 1):
                    lines.append(f"[Hunk {idx}] Operação: {hunk['operation'].upper()}")
                    lines.append(
                        f"  Offset A: 0x{hunk['left_offset']:06x} ({hunk['left_offset']}) | "
                        f"Offset B: 0x{hunk['right_offset']:06x} ({hunk['right_offset']})"
                    )
                    lines.append(
                        f"  Tamanho A: {hunk['removed_size']} byte(s) | "
                        f"Tamanho B: {hunk['added_size']} byte(s)"
                    )
                    if hunk["left_proc_names"]:
                        lines.append(f"  Procedures sobrepostas em A: {', '.join(hunk['left_proc_names'])}")
                    if hunk["right_proc_names"]:
                        lines.append(f"  Procedures sobrepostas em B: {', '.join(hunk['right_proc_names'])}")
                    if hunk["removed_hex"]:
                        hex_snip = hunk["removed_hex"][:64] + ("..." if len(hunk["removed_hex"]) > 64 else "")
                        lines.append(f"  Bytes A (hex): {hex_snip}")
                    if hunk["added_hex"]:
                        hex_snip = hunk["added_hex"][:64] + ("..." if len(hunk["added_hex"]) > 64 else "")
                        lines.append(f"  Bytes B (hex): {hex_snip}")
                    lines.append("-" * 40)
            return "\n".join(lines)

        path = selected_paths[0]
        result = results.get(path.resolve())
        if result is None or result.report is None:
            return "Selecione e analise um arquivo para inspecionar diferenças com o fonte de referência."

        return "Selecione dois arquivos .r para comparação diferencial de bytes."

    def _current_settings(self) -> AppConfig:
        output_text = self.output_edit.text().strip()
        return replace(
            self._settings,
            output_directory=Path(output_text) if output_text else self._settings.output_directory,
            recursive_scan=self.recursive_check.isChecked(),
            rcode_profile=self.profile_edit.text().strip() or "unknown",
            conflict_policy=str(self.conflict_combo.currentData() or self._settings.conflict_policy),
            line_ending=str(self.line_ending_combo.currentData() or self._settings.line_ending),
            openedge_executable=(
                Path(self.openedge_executable_edit.text().strip())
                if self.openedge_executable_edit.text().strip()
                else None
            ),
            openedge_dlc=Path(self.openedge_dlc_edit.text().strip()) if self.openedge_dlc_edit.text().strip() else None,
            openedge_wrkdir=Path(self.openedge_wrkdir_edit.text().strip()) if self.openedge_wrkdir_edit.text().strip() else None,
            openedge_version=self.openedge_version_edit.text().strip() or "unknown",
        )

    def _save_settings(self) -> bool:
        try:
            settings = self._current_settings()
            save_config(settings, self._config_path)
            self._settings = settings
            return True
        except (OSError, ValueError) as error:
            self._log(f"Configuração não salva: {error}")
            return False

    def _open_output(self) -> None:
        result = self._selected_result()
        if result is None or result.report_path is None:
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(result.report_path.parent)))

    def _export_report(self) -> None:
        result = self._selected_result()
        if result is None or result.report is None:
            return
        target, _ = QFileDialog.getSaveFileName(self, "Exportar relatório", "relatorio.json", "JSON (*.json)")
        if not target:
            return
        try:
            write_json_report(Path(target), result.report)
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "Falha ao exportar", str(error))
            return
        self._log(f"Relatório exportado: {target}")

    def _selected_result(self) -> InspectionResult | None:
        selected = self.input_table.selectionModel().selectedRows()
        if not selected:
            return None
        row = self._model.row(selected[0].row())
        return self._results.get(row.path.resolve()) if row else None

    def _log(self, message: str) -> None:
        self.log_view.appendPlainText(message)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        paths = [Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile()]
        self._add_candidates(paths)
        event.acceptProposedAction()

    def closeEvent(self, event) -> None:
        self._save_settings()
        if self._thread is not None:
            self._cancel_analysis()
            self._thread.quit()
            self._thread.wait(3000)
        event.accept()
