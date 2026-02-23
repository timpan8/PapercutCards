import os
import sys
import traceback
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,QCheckBox,QComboBox,QFileDialog,QGridLayout,QGroupBox,QHBoxLayout,QLabel,QLineEdit,QMainWindow,QMessageBox,QPushButton,QProgressBar,QSplitter,QTableWidget,QTableWidgetItem,QTextEdit,QVBoxLayout,QWidget,
)

from papercut_core import Analyzer

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PaperCut Card Import Builder")
        self.resize(1400, 900)
        self.analyzer = Analyzer(self.log)
        self._build_ui()

    def _build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)

        layout.addWidget(self._input_section())
        layout.addWidget(self._settings_section())
        layout.addWidget(self._preview_section(), stretch=1)
        layout.addWidget(self._log_section(), stretch=1)

    def _input_section(self):
        box = QGroupBox("1) Input")
        g = QGridLayout(box)

        self.users_path = QLineEdit()
        self.cards_path = QLineEdit()
        self.output_path = QLineEdit(str(Path.cwd() / "papercut_user_import.csv"))
        self.report_path = QLineEdit(str(Path.cwd() / "reports"))

        g.addWidget(QLabel("PaperCut users.csv"), 0, 0)
        g.addWidget(self.users_path, 0, 1)
        g.addWidget(self._pick_btn(self.users_path, "CSV (*.csv)"), 0, 2)

        g.addWidget(QLabel("Kortlista.csv/.xlsx"), 1, 0)
        g.addWidget(self.cards_path, 1, 1)
        g.addWidget(self._pick_btn(self.cards_path, "CSV/XLSX (*.csv *.xlsx)"), 1, 2)

        g.addWidget(QLabel("Output importfil"), 2, 0)
        g.addWidget(self.output_path, 2, 1)
        g.addWidget(self._pick_save_btn(self.output_path), 2, 2)

        g.addWidget(QLabel("Report-katalog"), 3, 0)
        g.addWidget(self.report_path, 3, 1)
        g.addWidget(self._pick_dir_btn(self.report_path), 3, 2)

        return box

    def _settings_section(self):
        box = QGroupBox("2) Matchningsinställningar")
        h = QHBoxLayout(box)
        self.cb_loose = QCheckBox("Loose name matching")
        self.cb_loose.setChecked(True)
        self.cb_diacritic = QCheckBox("Diakritik-tolerant matching")
        self.cb_diacritic.setChecked(True)
        self.combo_conflict = QComboBox()
        self.combo_conflict.addItems(["Senaste OrderDate", "Högsta CardId", "Första"])
        self.cb_strict = QCheckBox("Strict mode (stoppa vid konflikter/ogiltiga rader)")

        h.addWidget(self.cb_loose)
        h.addWidget(self.cb_diacritic)
        h.addWidget(QLabel("Konfliktresolution"))
        h.addWidget(self.combo_conflict)
        h.addWidget(self.cb_strict)
        return box

    def _preview_section(self):
        box = QGroupBox("3) Förhandsgranskning")
        v = QVBoxLayout(box)

        controls = QHBoxLayout()
        self.filter_combo = QComboBox()
        self.filter_combo.addItems(["All", "Only changes", "Conflicts", "Unmatched", "No free slots"])
        self.filter_combo.currentTextChanged.connect(self.refresh_table)
        self.totals_lbl = QLabel("Totals: -")
        controls.addWidget(QLabel("Filter:"))
        controls.addWidget(self.filter_combo)
        controls.addStretch(1)
        controls.addWidget(self.totals_lbl)
        v.addLayout(controls)

        split = QSplitter(Qt.Vertical)
        self.table = QTableWidget()
        self.table.setColumnCount(10)
        self.table.setHorizontalHeaderLabels(
            [
                "Email",
                "Username",
                "Full name",
                "Found in card list",
                "Existing cards",
                "Card to add (decimal)",
                "Slot decimal",
                "Card to add (base64)",
                "Slot base64",
                "Status",
            ]
        )
        self.table.itemSelectionChanged.connect(self.show_details)
        split.addWidget(self.table)

        self.detail = QTextEdit()
        self.detail.setReadOnly(True)
        split.addWidget(self.detail)

        v.addWidget(split)
        return box

    def _log_section(self):
        box = QGroupBox("4) Logg / händelseflöde")
        v = QVBoxLayout(box)
        self.log_box = QTextEdit()
        self.log_box.setReadOnly(True)
        self.progress = QProgressBar()

        btns = QHBoxLayout()
        self.btn_analyze = QPushButton("Load & Analyze")
        self.btn_export_csv = QPushButton("Export Import CSV")
        self.btn_export_reports = QPushButton("Export Reports")
        self.btn_open_reports = QPushButton("Open Reports Folder")
        self.btn_analyze.clicked.connect(self.run_analysis)
        self.btn_export_csv.clicked.connect(self.export_csv)
        self.btn_export_reports.clicked.connect(self.export_reports)
        self.btn_open_reports.clicked.connect(self.open_reports)
        for b in [self.btn_analyze, self.btn_export_csv, self.btn_export_reports, self.btn_open_reports]:
            btns.addWidget(b)

        v.addWidget(self.log_box)
        v.addWidget(self.progress)
        v.addLayout(btns)
        return box

    def _pick_btn(self, target: QLineEdit, filt: str):
        b = QPushButton("Browse")
        b.clicked.connect(lambda: target.setText(QFileDialog.getOpenFileName(self, "Välj fil", "", filt)[0]))
        return b

    def _pick_save_btn(self, target: QLineEdit):
        b = QPushButton("Browse")
        b.clicked.connect(
            lambda: target.setText(
                QFileDialog.getSaveFileName(self, "Spara importfil", target.text(), "CSV (*.csv)")[0]
            )
        )
        return b

    def _pick_dir_btn(self, target: QLineEdit):
        b = QPushButton("Browse")
        b.clicked.connect(lambda: target.setText(QFileDialog.getExistingDirectory(self, "Välj report-katalog") or target.text()))
        return b

    def log(self, msg: str):
        stamp = datetime.now().strftime("%H:%M:%S")
        self.log_box.append(f"[{stamp}] {msg}")

    def run_analysis(self):
        try:
            self.progress.setValue(10)
            self.analyzer = Analyzer(self.log)
            self.analyzer.analyze(
                self.users_path.text(),
                self.cards_path.text(),
                self.cb_loose.isChecked(),
                self.cb_diacritic.isChecked(),
                self.combo_conflict.currentText(),
                self.cb_strict.isChecked(),
            )
            self.progress.setValue(80)
            self.refresh_table()
            s = self.analyzer.summary
            self.totals_lbl.setText(
                f"Totals: #users={s['users']} #cards={s['cards']} #matched={s['matched']} #unmatched={s['unmatched']} #changes={s['changes']} #conflicts={s['conflicts']} #invalid={s['invalid']}"
            )
            self.progress.setValue(100)
        except Exception as e:
            self.log(f"Fel: {e}")
            self.log(traceback.format_exc())
            QMessageBox.critical(self, "Fel", str(e))
            self.progress.setValue(0)

    def _filtered_decisions(self):
        selected = self.filter_combo.currentText()
        rows = self.analyzer.decisions
        if selected == "Only changes":
            return [d for d in rows if d.decimal_slot is not None or d.b64_slot is not None]
        if selected == "Conflicts":
            return [d for d in rows if "Conflict" in d.status]
        if selected == "Unmatched":
            return [d for d in rows if d.status == "Unmatched"]
        if selected == "No free slots":
            return [d for d in rows if "No free slots" in d.status or "skipped_no_free_slot" in d.status]
        return rows

    def refresh_table(self):
        rows = self._filtered_decisions()
        self.table.setRowCount(len(rows))
        self._table_cache = rows
        for r, d in enumerate(rows):
            vals = [
                d.email,
                d.username,
                d.full_name,
                "Ja" if d.found else "Nej",
                " | ".join(d.existing),
                d.decimal_card,
                str(d.decimal_slot or "–"),
                d.b64_card,
                str(d.b64_slot or "–"),
                d.status,
            ]
            for c, v in enumerate(vals):
                self.table.setItem(r, c, QTableWidgetItem(v))
        self.table.resizeColumnsToContents()

    def show_details(self):
        idx = self.table.currentRow()
        if idx < 0 or idx >= len(getattr(self, "_table_cache", [])):
            return
        d = self._table_cache[idx]
        before = "\n".join([f"Card number {i}: {v}" for i, v in enumerate(d.before_slots, start=1)])
        after = "\n".join([f"Card number {i}: {v}" for i, v in enumerate(d.after_slots, start=1)])
        self.detail.setPlainText(f"Before:\n{before}\n\nAfter:\n{after}")

    def export_csv(self):
        path = self.output_path.text().strip()
        self.analyzer.export_import_csv(path)
        self.log(f"Import-CSV skapad: {path}")

    def export_reports(self):
        folder = self.report_path.text().strip()
        self.analyzer.export_reports(folder)
        self.log(f"Rapporter skapade i: {folder}")

    def open_reports(self):
        folder = self.report_path.text().strip()
        os.makedirs(folder, exist_ok=True)
        if sys.platform.startswith("linux"):
            os.system(f'xdg-open "{folder}"')
        elif sys.platform == "darwin":
            os.system(f'open "{folder}"')
        else:
            os.system(f'start "" "{folder}"')


def main():
    app = QApplication(sys.argv)
    w = MainWindow()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
