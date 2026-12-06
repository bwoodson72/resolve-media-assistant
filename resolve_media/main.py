"""Resolve Media Assistant desktop application."""
import sys
import os
import shutil
import time
import uuid
from pathlib import Path
from PySide6.QtCore import Qt, QProcess, QSettings, QThread, Signal
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QFileDialog, QLineEdit, QComboBox, QCheckBox,
    QTableWidget, QTableWidgetItem, QProgressBar, QMessageBox, QPlainTextEdit,
    QHeaderView, QTabWidget)
from .history import History
from .engine import inspect, plan, command, dependencies, progress_fraction, explain_error

class Scanner(QThread):
    found = Signal(object)
    failed = Signal(str, str)
    def __init__(self, paths):
        super().__init__()
        self.paths = paths
    def run(self):
        for path in self.paths:
            if self.isInterruptionRequested():
                break
            try:
                self.found.emit(inspect(path))
            except Exception as exc:
                self.failed.emit(str(path), str(exc))

class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Resolve Media Assistant")
        self.resize(1000, 700)
        self.setAcceptDrops(True)
        self.settings = QSettings("ResolveMediaAssistant", "Desktop")
        self.history = None
        self.history_error = ''
        try:
            self.history = History()
        except Exception as exc:
            self.history_error = str(exc)
        self.media = []
        self.jobs = []
        self.failed_jobs = []
        self.scanner = None
        self.process = None
        self.current = None
        self.temporary = None
        self.cancelled = False
        self.buffer = ""
        self.errors = ""
        self.index = 0
        self.success = 0
        self.failed = 0
        self.started = 0
        root = QVBoxLayout(self)
        title = QLabel("Prepare your media for DaVinci Resolve")
        title.setStyleSheet("font-size: 22px; font-weight: bold;")
        root.addWidget(title)
        root.addWidget(QLabel("Choose files, review the suggested conversions, then convert. Originals are never changed."))
        self.tabs = QTabWidget()
        root.addWidget(self.tabs)
        page = QWidget()
        layout = QVBoxLayout(page)
        self.tabs.addTab(page, "Convert")
        row = QHBoxLayout()
        self.files_button = QPushButton("Add files…")
        self.folder_button = QPushButton("Add folder…")
        self.clear_button = QPushButton("Clear list")
        self.recursive = QCheckBox("Include subfolders")
        for w in (self.files_button, self.folder_button, self.clear_button, self.recursive):
            row.addWidget(w)
        layout.addLayout(row)
        row = QHBoxLayout()
        self.output = QLineEdit(self.settings.value("output", ""))
        self.output.setPlaceholderText("Leave blank to create Resolve Ready beside each source")
        self.browse = QPushButton("Output folder…")
        row.addWidget(self.output, 1)
        row.addWidget(self.browse)
        layout.addLayout(row)
        self.purpose = QComboBox()
        for label, value in (("Automatic — choose for each file", "auto"),
            ("Prepare videos for editing", "editing"), ("Lightweight editing copies", "proxy"),
            ("Preserve existing transparency", "alpha"), ("Extract or prepare audio", "audio")):
            self.purpose.addItem(label, value)
        self.quality = QComboBox()
        for label, value in (("High quality — recommended", "high"),
                             ("Smaller files", "small"), ("Maximum practical quality", "maximum")):
            self.quality.addItem(label, value)
        layout.addWidget(QLabel("What are you trying to do?"))
        layout.addWidget(self.purpose)
        self.help = QLabel()
        self.help.setWordWrap(True)
        layout.addWidget(self.help)
        layout.addWidget(self.quality)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Convert", "Source", "Suggested output", "Estimated size", "Status"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table, 1)
        self.summary = QLabel("Add media to begin.")
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        self.start_button = QPushButton("Convert selected files")
        layout.addWidget(self.start_button)
        queue = QWidget()
        q = QVBoxLayout(queue)
        self.tabs.addTab(queue, "Queue and feedback")
        self.status = QLabel("No conversion running.")
        self.status.setWordWrap(True)
        q.addWidget(self.status)
        q.addWidget(QLabel("Current file"))
        self.file_progress = QProgressBar()
        q.addWidget(self.file_progress)
        q.addWidget(QLabel("Overall batch"))
        self.overall = QProgressBar()
        q.addWidget(self.overall)
        self.timing = QLabel("")
        q.addWidget(self.timing)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        q.addWidget(self.log, 1)
        row = QHBoxLayout()
        self.stop = QPushButton("Stop batch")
        self.retry = QPushButton("Retry failed files")
        self.open_output = QPushButton("Open output folder")
        for w in (self.stop, self.retry, self.open_output):
            row.addWidget(w)
        q.addLayout(row)
        history_page = QWidget()
        h = QVBoxLayout(history_page)
        self.tabs.addTab(history_page, 'History')
        h.addWidget(QLabel('Local conversion history. Select a row to see diagnostic details.'))
        self.history_table = QTableWidget(0, 4)
        self.history_table.setHorizontalHeaderLabels(['Date', 'Source', 'Output', 'Result'])
        self.history_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.history_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.history_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        h.addWidget(self.history_table)
        self.history_details = QPlainTextEdit()
        self.history_details.setReadOnly(True)
        h.addWidget(self.history_details)
        self.history_table.currentCellChanged.connect(self.show_history_details)
        refresh = QPushButton('Refresh history')
        refresh.clicked.connect(self.refresh_history)
        h.addWidget(refresh)
        self.refresh_history()
        self.stop.setEnabled(False)
        self.retry.setEnabled(False)
        self.start_button.setEnabled(False)
        self.files_button.clicked.connect(self.add_files)
        self.folder_button.clicked.connect(self.add_folder)
        self.clear_button.clicked.connect(self.clear)
        self.browse.clicked.connect(self.choose_output)
        self.purpose.currentIndexChanged.connect(self.preview)
        self.purpose.currentIndexChanged.connect(lambda: self.settings.setValue('purpose', self.purpose.currentData()))
        self.quality.currentIndexChanged.connect(lambda: self.settings.setValue('quality', self.quality.currentData()))
        self.recursive.toggled.connect(lambda value: self.settings.setValue('recursive', value))
        self.purpose.setCurrentIndex(max(0, self.purpose.findData(self.settings.value('purpose', 'auto'))))
        self.quality.setCurrentIndex(max(0, self.quality.findData(self.settings.value('quality', 'high'))))
        self.recursive.setChecked(self.settings.value('recursive', False, type=bool))
        self.quality.currentIndexChanged.connect(self.preview)
        self.output.textChanged.connect(self.preview)
        self.start_button.clicked.connect(self.start)
        self.stop.clicked.connect(self.cancel)
        self.retry.clicked.connect(self.retry_failed)
        self.open_output.clicked.connect(self.show_output)
        self.preview()
        if dependencies():
            QMessageBox.warning(self, "Missing dependencies",
                "Install FFmpeg and FFprobe before converting. Missing: " + ", ".join(dependencies()))

    def refresh_history(self):
        try:
            self.history_rows = self.history.recent() if self.history else []
            self.history_table.setRowCount(len(self.history_rows))
            for i, row in enumerate(self.history_rows):
                for j, value in enumerate(row[:4]):
                    item = QTableWidgetItem(value)
                    item.setToolTip(value)
                    self.history_table.setItem(i, j, item)
            if not self.history:
                self.history_details.setPlainText('History unavailable: ' + self.history_error)
        except Exception as exc:
            self.history_details.setPlainText(str(exc))

    def show_history_details(self, row, *args):
        rows = getattr(self, 'history_rows', [])
        if 0 <= row < len(rows):
            self.history_details.setPlainText(rows[row][4])

    def save_history(self, p, status, details=''):
        if self.history:
            try:
                self.history.add(p.media.path, p.output, status, details)
                self.refresh_history()
            except Exception as exc:
                self.log.appendPlainText('Could not save history: ' + str(exc))

    def busy(self):
        return self.current is not None or (self.scanner is not None and self.scanner.isRunning())

    def add_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Choose media files")
        self.scan(paths)

    def add_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose source folder")
        if folder:
            self.scan([folder])

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and not self.busy():
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.scan([u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()])

    def scan(self, paths):
        if self.busy() or not paths:
            return
        if dependencies():
            QMessageBox.warning(self, "Missing FFmpeg", "Install FFmpeg and try again.")
            return
        files = set()
        known = {m.path for m in self.media}
        extensions = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mpg", ".mpeg",
                      ".wav", ".mp3", ".flac", ".aac", ".m4a", ".ogg", ".opus", ".aif", ".aiff",
                      ".png", ".jpg", ".jpeg", ".tiff", ".exr", ".gif", ".webp", ".mxf", ".ts"}
        for name in paths:
            p = Path(name)
            if p.is_dir():
                iterator = p.rglob("*") if self.recursive.isChecked() else p.iterdir()
                for f in iterator:
                    if f.is_file() and f.suffix.lower() in extensions and "Resolve Ready" not in f.parts:
                        files.add(f.resolve())
            elif p.is_file():
                files.add(p.resolve())
        self.scanner = Scanner(sorted(files - known))
        self.scanner.found.connect(self.add_media)
        self.scanner.failed.connect(lambda p, e: self.log.appendPlainText(f"Could not inspect {p}: {e}"))
        self.scanner.finished.connect(self.scan_finished)
        self.set_controls(False)
        self.summary.setText("Inspecting media…")
        self.scanner.start()

    def add_media(self, media):
        self.media.append(media)
        n = self.table.rowCount()
        self.table.insertRow(n)
        item = QTableWidgetItem()
        item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(Qt.CheckState.Checked)
        self.table.setItem(n, 0, item)
        item = QTableWidgetItem(media.path.name)
        item.setToolTip(str(media.path))
        self.table.setItem(n, 1, item)
        self.preview()

    def scan_finished(self):
        self.set_controls(True)
        self.preview()

    def clear(self):
        if not self.busy():
            self.media.clear()
            self.table.setRowCount(0)
            self.preview()

    def choose_output(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose output folder")
        if folder:
            self.output.setText(folder)

    def make_plan(self, media):
        folder = self.output.text().strip() or media.path.parent / "Resolve Ready"
        return plan(media, folder, self.purpose.currentData(), self.quality.currentData())

    def preview(self):
        descriptions = {
            "auto": "Choose an editing-friendly format for video, preserve detected transparency, and prepare audio as WAV.",
            "editing": "High-quality editing copies. These are usually larger than MP4 files.",
            "proxy": "Smaller, lower-quality editing copies. Keep originals for final output.",
            "alpha": "Keep transparency already present in the source; this does not remove backgrounds.",
            "audio": "Create uncompressed WAV from the first audio stream, including audio extracted from video."
        }
        self.help.setText(descriptions[self.purpose.currentData()])
        self.quality.setEnabled(not self.busy() and self.purpose.currentData() in ("auto", "editing"))
        total = 0
        for i, media in enumerate(self.media):
            try:
                p = self.make_plan(media)
                total += p.estimated_bytes or 0
                values = (p.label, f"{p.estimated_bytes / 1e6:,.0f} MB" if p.estimated_bytes else "Unknown",
                          "Existing output — skipped" if p.output.exists() else "Ready")
            except Exception as exc:
                values = ("Not converted", "—", str(exc))
            for j, value in enumerate(values, 2):
                self.table.setItem(i, j, QTableWidgetItem(value))
        self.summary.setText(f"{len(self.media)} media files • estimated total {total / 1e9:.2f} GB (approximate, all files).")
        self.start_button.setEnabled(bool(self.media) and not self.busy())

    def set_controls(self, enabled):
        for w in (self.files_button, self.folder_button, self.clear_button, self.recursive,
                  self.output, self.browse, self.purpose, self.quality, self.table):
            w.setEnabled(enabled)
        self.start_button.setEnabled(enabled and bool(self.media))

    def start(self):
        if self.busy():
            return
        jobs = []
        reserved = set()
        for i, m in enumerate(self.media):
            if self.table.item(i, 0).checkState() != Qt.CheckState.Checked:
                continue
            try:
                p = self.make_plan(m)
                if p.output.exists() or p.output in reserved:
                    self.log.appendPlainText(f"Skipped existing or duplicate output: {p.output}")
                    continue
                reserved.add(p.output)
                jobs.append((i, p))
            except Exception as exc:
                self.log.appendPlainText(f"Skipped {m.path.name}: {exc}")
        self.run_jobs(jobs)

    def run_jobs(self, jobs):
        if not jobs:
            QMessageBox.information(self, "Nothing to convert", "No eligible selected files. Review the file list and feedback.")
            return
        self.jobs = jobs
        self.failed_jobs = []
        self.index = self.success = self.failed = 0
        self.cancelled = False
        self.started = time.monotonic()
        self.overall.setValue(0)
        self.file_progress.setRange(0, 100)
        self.file_progress.setValue(0)
        self.settings.setValue("output", self.output.text())
        self.set_controls(False)
        self.retry.setEnabled(False)
        self.stop.setEnabled(True)
        self.tabs.setCurrentIndex(1)
        self.next_job()

    def next_job(self):
        while self.index < len(self.jobs) and not self.cancelled:
            i, p = self.jobs[self.index]
            self.current = (i, p)
            self.temporary = None
            try:
                p.output.parent.mkdir(parents=True, exist_ok=True)
                if p.output.exists():
                    raise FileExistsError("Output file exists")
                if p.estimated_bytes and shutil.disk_usage(p.output.parent).free < p.estimated_bytes:
                    raise OSError("No space left for estimated output")
                self.temporary = p.output.with_name("." + uuid.uuid4().hex + p.output.suffix)
                args = command(p, self.temporary)
            except Exception as exc:
                self.record_failure(str(exc))
                self.index += 1
                self.current = None
                continue
            self.status.setText(f"Converting {self.index + 1} of {len(self.jobs)}: {p.media.path.name}")
            self.file_progress.setRange(0, 100 if p.media.duration else 0)
            self.file_progress.setValue(0)
            self.buffer = self.errors = ""
            self.process = QProcess(self)
            self.process.readyReadStandardOutput.connect(self.read_progress)
            self.process.readyReadStandardError.connect(self.read_error)
            self.process.finished.connect(self.finished)
            self.process.errorOccurred.connect(self.process_error)
            self.process.start(args[0], args[1:])
            return
        self.current = None
        self.stop.setEnabled(False)
        self.set_controls(True)
        self.retry.setEnabled(bool(self.failed_jobs))
        self.overall.setValue(round(100 * self.index / len(self.jobs)))
        self.status.setText(f"{'Stopped' if self.cancelled else 'Finished'}: {self.success} successful, {self.failed} failed, {len(self.jobs)-self.index} not processed.")
        self.timing.setText(f"Elapsed: {time.monotonic()-self.started:.0f} seconds")
        self.start_button.setEnabled(bool(self.media))

    def read_progress(self):
        if not self.process or not self.current:
            return
        self.buffer += bytes(self.process.readAllStandardOutput()).decode(errors="replace")
        lines = self.buffer.split("\n")
        self.buffer = lines.pop()
        for line in lines:
            fraction = progress_fraction(line.strip(), self.current[1].media.duration)
            if fraction is not None:
                self.file_progress.setValue(round(100 * fraction))
                overall = (self.index + fraction) / len(self.jobs)
                self.overall.setValue(round(100 * overall))
                elapsed = time.monotonic() - self.started
                eta = elapsed * (1 / overall - 1) if overall > 0 else 0
                self.timing.setText(f"Elapsed: {elapsed:.0f}s • Estimated remaining: {eta:.0f}s")

    def read_error(self):
        if self.process:
            self.errors += bytes(self.process.readAllStandardError()).decode(errors="replace")

    def process_error(self, error):
        if self.current and error == QProcess.ProcessError.FailedToStart:
            self.errors += self.process.errorString()
            self.finished(-1, QProcess.ExitStatus.CrashExit)

    def record_failure(self, error):
        i, p = self.current
        self.failed += 1
        self.failed_jobs.append((i, p))
        self.save_history(p, 'Failed', error)
        self.table.setItem(i, 4, QTableWidgetItem("Failed"))
        self.log.appendPlainText(f"{p.media.path.name}: {explain_error(error)}\nTechnical details: {error}")

    def finished(self, code, exit_status):
        if not self.current:
            return
        self.read_error()
        i, p = self.current
        try:
            if self.cancelled:
                self.table.setItem(i, 4, QTableWidgetItem("Cancelled"))
                self.save_history(p, 'Cancelled')
            elif code != 0 or exit_status != QProcess.ExitStatus.NormalExit:
                raise RuntimeError(self.errors or f"FFmpeg exited with code {code}")
            else:
                verified = inspect(self.temporary)
                if not verified.video and p.output.suffix == ".mov":
                    raise ValueError("Output has no video stream")
                if p.output.suffix == ".wav" and not verified.audio:
                    raise ValueError("Output has no audio stream")
                # Atomic, non-overwriting publication on the destination filesystem.
                os.link(self.temporary, p.output)
                self.success += 1
                self.save_history(p, 'Complete', self.errors)
                self.file_progress.setRange(0, 100)
                self.file_progress.setValue(100)
                self.table.setItem(i, 4, QTableWidgetItem("Complete"))
                self.log.appendPlainText(f"Converted: {p.output}")
        except Exception as exc:
            self.record_failure(str(exc))
        finally:
            if self.temporary:
                try:
                    self.temporary.unlink(missing_ok=True)
                except OSError as exc:
                    self.log.appendPlainText(f"Could not remove temporary file: {exc}")
            self.current = None
            self.temporary = None
            if self.process:
                self.process.deleteLater()
                self.process = None
            self.index += 1
            self.next_job()

    def cancel(self):
        self.cancelled = True
        if self.process:
            self.process.kill()

    def retry_failed(self):
        if not self.busy():
            self.run_jobs(list(self.failed_jobs))

    def show_output(self):
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        folder = self.output.text().strip()
        if not folder and self.jobs:
            folder = str(self.jobs[0][1].output.parent)
        if folder and Path(folder).is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))
        else:
            QMessageBox.information(self, "Output folder", "No output folder has been created yet.")

    def closeEvent(self, event):
        if self.busy():
            QMessageBox.information(self, "Work in progress", "Finish scanning or stop the conversion before closing.")
            event.ignore()
        else:
            event.accept()

def main():
    app = QApplication(sys.argv)
    window = Window()
    window.show()
    return app.exec()

if __name__ == "__main__":
    sys.exit(main())
