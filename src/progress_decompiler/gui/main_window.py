"""Portuguese PySide6 window for metadata-only R-code inspection."""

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
    QDialog,
    QProgressBar,
    QAbstractItemView,
)

from ..binary_diff import diff_r_code
from ..config import AppConfig, ConfigLoadResult, load_config, save_config
from ..inspection_service import collect_r_code_inputs
from ..models import InputCollection, InspectionProgress, InspectionResult
from ..report import write_json_report
from .input_model import InputListModel
from .settings_dialog import SettingsDialog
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
        subtitle = QLabel("Inspeção estrutural somente leitura. Resultado atual: metadata.")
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
        self.settings_button = QPushButton("Configurações...")
        self.help_button = QPushButton("Ajuda")
        input_actions.addWidget(self.settings_button)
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
        self.conflict_combo = QComboBox()
        self.conflict_combo.addItem("Recusar sobrescrita", "fail")
        self.conflict_combo.addItem("Adicionar sufixo", "suffix")
        conflict_index = self.conflict_combo.findData(self._settings.conflict_policy)
        if conflict_index >= 0:
            self.conflict_combo.setCurrentIndex(conflict_index)
        settings.addRow("Saída", self.output_edit)
        settings.addRow("Recursão", self.recursive_check)
        settings.addRow("Conflitos", self.conflict_combo)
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
        self.symbols_view = self._read_only_text()
        self.code_view = self._read_only_text()
        self.references_view = self._read_only_text()
        self.diff_view = self._read_only_text()
        self.errors_view = self._read_only_text()
        self.details.addTab(self.metadata_view, "Metadados")
        self.details.addTab(self.symbols_view, "Símbolos")
        self.details.addTab(self.code_view, "Código .p")
        self.details.addTab(self.references_view, "Referências (pasta inteira)")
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
        self.settings_button.clicked.connect(self._open_settings)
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

    def _open_settings(self) -> None:
        dialog = SettingsDialog(self._settings, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self._settings = dialog.settings()
        try:
            save_config(self._settings, self._config_path)
        except (OSError, ValueError) as error:
            self._log(f"Configuração não salva: {error}")

    def _add_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Adicionar pasta")
        if path:
            self._add_candidates([Path(path)])

    def _add_candidates(self, paths: list[Path]) -> None:
        collection = collect_r_code_inputs(paths, recursive=self.recursive_check.isChecked())
        added = self._model.add_paths(list(collection.files))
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
        self._save_settings()
        output = self._settings.output_directory
        corpus = self._settings.references_directory
        policy = self._settings.conflict_policy
        self._results.clear()
        self.progress_bar.setRange(0, len(paths))
        self.progress_bar.setValue(0)
        self._set_running(True)
        self._log(f"Iniciando {len(paths)} inspeção(ões).")

        thread = QThread(self)
        worker = InspectionWorker(
            paths,
            corpus,
            output,
            self.recursive_check.isChecked(),
            policy,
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
            if result.report_path:
                self._log(f"Relatório: {result.report_path}")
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
            self.settings_button,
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
        meta_payload = {
            "r_code_metadata": report.get("r_code_metadata", {}),
            "r_code_detection": report.get("r_code_detection", {}),
            "segments": report.get("segments"),
        }
        self.metadata_view.setPlainText(json.dumps(meta_payload, indent=2, ensure_ascii=False))
        procedures = report.get("procedures", [])
        self.symbols_view.setPlainText(json.dumps(procedures, indent=2, ensure_ascii=False))
        self.code_view.setPlainText(self._format_code_tab(row.path, result))
        self.references_view.setPlainText(self._format_references_tab(row.path, result))
        self.diff_view.setPlainText(self._format_diff_tab(selected_paths, self._results))
        self.errors_view.setPlainText(result.error or "Nenhum erro.")
        self.open_output_button.setEnabled(result.report_path is not None)
        self.export_button.setEnabled(result.report is not None)

    def _clear_details(self) -> None:
        for view in (
            self.metadata_view,
            self.symbols_view,
            self.code_view,
            self.references_view,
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
            "Progress R Inspector v0.1.0\n\n"
            "Ferramenta de inspeção estrutural e recuperação baseada em evidência de binários R-code Progress OpenEdge ABL.\n\n"
            "• Leitura segura: Arquivos .r são tratados estritamente como dados binários não-confiáveis e nunca são executados.\n"
            "• Corpus de referência: A pasta 'referencias/' é acessada em modo somente-leitura.\n"
            "• Status atual (Fase 1 - MVP): Classificação de resultado 'metadata'. O gate de prova de opcodes permanece bloqueado para descompilação funcional.\n"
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

    def _format_references_tab(self, path: Path, result: InspectionResult | None) -> str:
        if result is None or result.report is None:
            return "Selecione e analise um arquivo para inspecionar a relação com a pasta de referências."
        corpus = result.report.get("corpus", {})
        if not corpus:
            return "Metadados do corpus de referência não disponíveis."

        root = corpus.get("root", "N/A")
        r_count = corpus.get("r_code_count", 0)
        source_count = corpus.get("source_count", 0)
        matching = corpus.get("matching", {})
        pairs = matching.get("pairs", [])
        ambiguous = matching.get("ambiguous", [])
        orphans = matching.get("orphans", [])
        proc_cov = corpus.get("procedure_coverage", {})

        current_name = path.name.casefold()
        current_stem = path.stem.casefold()
        file_pair = None
        for pair in pairs:
            pair_r = Path(pair.get("r_code", "")).name.casefold()
            if pair_r == current_name or Path(pair.get("r_code", "")).stem.casefold() == current_stem:
                file_pair = pair
                break

        lines = [
            "=== PASTA DE REFERÊNCIAS (CORPUS COMPLETO) ===",
            f"Diretório raiz: {root}",
            f"Total de binários .r: {r_count}",
            f"Total de fontes .p/.w: {source_count}",
            "",
            "--- PAR CORRESPONDENTE A ESTE ARQUIVO ---",
        ]
        if file_pair:
            lines.append(f"  Binário R-code: {file_pair.get('r_code')}")
            lines.append(f"  Fonte Oráculo:  {file_pair.get('source')}")
            lines.append(f"  Regra pareamento: {file_pair.get('matching_rule')}")
        else:
            lines.append(f"  Nenhum par correspondente direto no corpus para '{path.name}'.")

        lines.append(f"\n--- TODOS OS PARES RESOLVIDOS NO CORPUS ({len(pairs)}) ---")
        for pair in pairs:
            lines.append(f"  • {pair.get('r_code')} <--> {pair.get('source')} (regra: {pair.get('matching_rule')})")

        if ambiguous:
            lines.append(f"\n--- ARQUIVOS AMBÍGUOS / CONFLITOS ({len(ambiguous)}) ---")
            for item in ambiguous:
                lines.append(f"  • Stem: {item.get('stem')}")
                lines.append(f"    R-code: {', '.join(item.get('r_code', []))}")
                lines.append(f"    Fontes: {', '.join(item.get('sources', []))}")

        if orphans:
            lines.append(f"\n--- ARQUIVOS ÓRFÃOS ({len(orphans)}) ---")
            for orphan in orphans:
                lines.append(f"  • {orphan}")

        lines.append("\n--- COBERTURA GERAL DE PROCEDURES ---")
        lines.append(f"Total procedures declaradas nos fontes: {proc_cov.get('source_procedure_count', 0)}")
        lines.append(f"Total marcadores no R-code: {proc_cov.get('r_code_marker_count', 0)}")
        lines.append(f"Total de nomes confirmados em pares: {proc_cov.get('confirmed_name_count', 0)}")
        return "\n".join(lines)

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

        corpus = result.report.get("corpus", {})
        proc_cov_pairs = corpus.get("procedure_coverage", {}).get("pairs", [])
        sig_cov_pairs = corpus.get("signature_coverage", {}).get("pairs", [])

        target_name = path.name.casefold()
        target_stem = path.stem.casefold()
        matching_proc_pair = None
        for pair in proc_cov_pairs:
            pair_r = Path(pair.get("r_code", "")).name.casefold()
            if pair_r == target_name or Path(pair.get("r_code", "")).stem.casefold() == target_stem:
                matching_proc_pair = pair
                break

        if not matching_proc_pair:
            return (
                f"Nenhum arquivo fonte de referência (.p/.w) pareado foi localizado no corpus para '{path.name}'.\n\n"
                "(Dica: Para comparar dois arquivos binários .r, selecione ambos na lista com Ctrl+Clique)."
            )

        confirmed = matching_proc_pair.get("confirmed_names", [])
        without_marker = matching_proc_pair.get("source_names_without_marker", [])
        without_source = matching_proc_pair.get("marker_names_without_source", [])

        lines = [
            "=== COMPARAÇÃO ESTRUTURAL: R-CODE vs FONTE ORÁCULO ===",
            f"Binário R-code: {matching_proc_pair.get('r_code')}",
            f"Fonte de Referência (Oráculo): {matching_proc_pair.get('source_oracle')}",
            f"Total de procedures declaradas no fonte: {matching_proc_pair.get('source_procedure_count')}",
            f"Total de marcadores NUL+PROC no R-code: {matching_proc_pair.get('r_code_marker_count')}",
            "",
            f"[✓] Procedures Confirmadas em Ambos ({len(confirmed)}):",
        ]
        for name in confirmed:
            lines.append(f"  • {name}")

        if without_marker:
            lines.append(f"\n[?] Declaradas no Fonte mas sem Marcador no R-code ({len(without_marker)}):")
            for name in without_marker:
                lines.append(f"  • {name}")

        if without_source:
            lines.append(f"\n[!] Marcadores no R-code sem Declaração no Fonte ({len(without_source)}):")
            for name in without_source:
                lines.append(f"  • {name}")

        file_sig_pairs = [
            item for item in sig_cov_pairs
            if Path(item.get("r_code", "")).name.casefold() == target_name
            or Path(item.get("r_code", "")).stem.casefold() == target_stem
        ]
        if file_sig_pairs:
            lines.append(f"\n--- ASSINATURAS E PARÂMETROS COMPARADOS ({len(file_sig_pairs)} procedures) ---")
            for sig in file_sig_pairs:
                proc_name = sig.get("procedure")
                matched = sig.get("matched_parameter_count", 0)
                r_total = sig.get("r_code_parameter_count", 0)
                s_total = sig.get("source_parameter_count", 0)
                offset = sig.get("r_code_offset", 0)
                malformed = sig.get("malformed_fields", [])
                lines.append(
                    f"  • Procedure '{proc_name}' (offset 0x{offset:04x}): "
                    f"{matched}/{r_total} parâmetros correspondentes ao fonte ({s_total} no fonte)"
                )
                if malformed:
                    lines.append(f"    Campos malformados preservados: {', '.join(malformed)}")

        return "\n".join(lines)

    def _current_settings(self) -> AppConfig:
        output_text = self.output_edit.text().strip()
        return replace(
            self._settings,
            output_directory=Path(output_text) if output_text else self._settings.output_directory,
            recursive_scan=self.recursive_check.isChecked(),
            conflict_policy=str(self.conflict_combo.currentData() or self._settings.conflict_policy),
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
            write_json_report(Path(target), result.report, corpus_directory=self._settings.references_directory)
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
