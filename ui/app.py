"""Windows interface for selecting, reviewing and exporting a video pair."""

from collections import Counter
from dataclasses import replace
from pathlib import Path
import re
from unicodedata import combining, normalize
from uuid import uuid4

from PySide6.QtCore import (
    QAbstractTableModel, QLineF, QModelIndex, QRectF, QSignalBlocker, QSortFilterProxyModel, Qt, QThreadPool,
)
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QComboBox, QDialog, QDialogButtonBox,
    QFileDialog, QFormLayout,
    QFrame, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QMainWindow,
    QPlainTextEdit, QProgressBar, QPushButton, QSlider, QSplitter, QStyle, QStyledItemDelegate,
    QStyleOptionViewItem, QTableView,
    QVBoxLayout, QWidget,
)

from .data import (
    Bundle, Candidate, DataError, FrameIndex, Pair, SIDE_NAMES, SIDES, STATUSES, Track,
    export_csv, find_pairs, format_time,
)
from .jobs import AnalysisCommand, AnalysisRunner, BundleTask
from .media import PairPlayback, VideoPane, track_color


SAMPLE_FOLDER = Path(__file__).resolve().parent / "sample"
TABLE_HEADERS = ("ID xe", "Loại xe", "Mặt trước", "Mặt sau", "Kết quả")
STATUS_COLORS = {
    "matched": "#8cedd9", "front_only": "#f2d394",
    "rear_only": "#adcaf3", "needs_review": "#f5bb92",
}


def make_button(label: str, name: str, action, variant: str = "") -> QPushButton:
    button = QPushButton(label)
    button.setObjectName(name)
    button.setProperty("variant", variant)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.clicked.connect(action)
    return button


def make_label(text: str, role: str) -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setProperty("role", role)
    return label


def set_badge(label: QLabel, text: str, tone: str = ""):
    if label.text() != text:
        label.setText(text)
        label.setToolTip(text)
    if label.property("tone") != tone:
        label.setProperty("tone", tone)
        label.style().unpolish(label)
        label.style().polish(label)


class TwinViewMark(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(53, 53)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor("#172f35"))
        painter.setPen(QPen(QColor("#33565e"), 1))
        painter.drawRoundedRect(QRectF(0.5, 0.5, 52, 52), 12, 12)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for x, color in ((10.5, "#86ead3"), (27.5, "#aab7ff")):
            pen = QPen(QColor(color), 1.6)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawRoundedRect(QRectF(x, 16, 14, 19), 3, 3)
            painter.drawLine(QLineF(x + 4, 30, x + 10, 30))
        painter.end()


class TrackTableModel(QAbstractTableModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.tracks: tuple[Track, ...] = ()

    def set_tracks(self, tracks: tuple[Track, ...]):
        self.beginResetModel()
        self.tracks = tracks
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.tracks)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(TABLE_HEADERS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return TABLE_HEADERS[section]
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        track = self.tracks[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            front, rear = (track.observations[side] for side in SIDES)
            values = (track.table_label, track.type_label, format_time(front.t_ms if front else None),
                      format_time(rear.t_ms if rear else None), STATUSES[track.status])
            return values[index.column()]
        if role == Qt.ItemDataRole.ForegroundRole:
            if index.column() == 0:
                return track_color(track.table_label)
            if index.column() == 4:
                return QColor(STATUS_COLORS[track.status])
        if role == Qt.ItemDataRole.ToolTipRole:
            angles = []
            for side in SIDES:
                observation = track.observations[side]
                value = f"track {observation.track_id} · {format_time(observation.t_ms)}" if observation else "—"
                angles.append(f"{SIDE_NAMES[side]} · {value}")
            return "\n".join(angles)
        return None


def search_text(text: str) -> str:
    decomposed = normalize("NFKD", text.casefold().replace("đ", "d"))
    return "".join(character for character in decomposed if not combining(character))


class TrackFilter(QSortFilterProxyModel):
    def __init__(self, source: TrackTableModel, parent=None):
        super().__init__(parent)
        self.terms: tuple[str, ...] = ()
        self.status = ""
        self.setSourceModel(source)

    def set_terms(self, query: str, status: str):
        self.terms = tuple(search_text(query).split())
        self.status = status
        self.invalidate()

    def filterAcceptsRow(self, source_row, source_parent):
        track = self.sourceModel().tracks[source_row]
        if self.status and track.status != self.status:
            return False
        if not self.terms:
            return True
        track_ids = [obs.track_id for obs in track.observations.values() if obs]
        text = search_text(" ".join((track.table_label, track.type_label, track.vehicle_type,
                                     track.vehicle_id or "", *track_ids)))
        return all(term in text for term in self.terms)


class StatusDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        label = index.data(Qt.ItemDataRole.DisplayRole)
        color = index.data(Qt.ItemDataRole.ForegroundRole)
        if not label or not isinstance(color, QColor):
            super().paint(painter, option, index)
            return
        styled = QStyleOptionViewItem(option)
        self.initStyleOption(styled, index)
        styled.text = ""
        style = styled.widget.style() if styled.widget else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, styled, painter, styled.widget)

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = QFont(styled.font)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        metrics = painter.fontMetrics()
        rect = QRectF(styled.rect)
        width = max(0, min(metrics.horizontalAdvance(label) + 29, rect.width() - 14))
        if width >= 26:
            badge = QRectF(rect.x() + 9, rect.center().y() - 10.5, width, 21)
            background = QColor(color)
            background.setAlpha(37)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(background)
            painter.drawRoundedRect(badge, 6, 6)
            painter.setBrush(color)
            painter.drawEllipse(QRectF(badge.x() + 8, badge.center().y() - 2.5, 5, 5))
            painter.setPen(color)
            text = metrics.elidedText(label, Qt.TextElideMode.ElideRight, int(width) - 24)
            painter.drawText(badge.adjusted(19, 0, -5, 0),
                             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
        painter.restore()


class AISettingsDialog(QDialog):
    def __init__(self, command: AnalysisCommand | None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Cấu hình chương trình AI")
        self.setMinimumWidth(520)
        self.program = QLineEdit(command.program if command else "")
        self.program.setPlaceholderText("Đường dẫn đến chương trình.exe hoặc python.exe")
        self.arguments = QPlainTextEdit("\n".join(command.prefix) if command else "")
        self.arguments.setPlaceholderText("Mỗi đối số trên một dòng. Nếu dùng python.exe, dòng đầu là đường dẫn script AI.")
        self.arguments.setFixedHeight(95)
        browse = make_button("Duyệt…", "browseAI", self._choose)
        path = QHBoxLayout()
        path.addWidget(self.program, 1)
        path.addWidget(browse)
        form = QFormLayout()
        form.addRow("Chương trình", path)
        form.addRow("Đối số trước", self.arguments)
        help_label = make_label("App tự thêm cặp MP4, mã cặp và thư mục lưu kết quả.", "muted")
        help_label.setWordWrap(True)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Áp dụng")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Hủy")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(help_label)
        layout.addWidget(buttons)

    def _choose(self):
        name, _ = QFileDialog.getOpenFileName(self, "Chọn chương trình AI", "", "Chương trình (*.exe);;Mọi tệp (*)")
        if name:
            self.program.setText(name)

    def command(self) -> AnalysisCommand | None:
        program = self.program.text().strip()
        args = tuple(line.strip() for line in self.arguments.toPlainText().splitlines() if line.strip())
        return AnalysisCommand(program, args) if program else None


class MainWindow(QMainWindow):
    def __init__(self, ai_command: AnalysisCommand | None = None, runs_dir: Path | None = None):
        super().__init__()
        self.setWindowTitle("Theo dõi phương tiện · Đối chiếu hai góc")
        self.setMinimumSize(940, 665)
        self.resize(1250, 875)
        self.ai_command = ai_command
        self.runs_dir = (runs_dir or Path.cwd() / "runs").resolve()
        self.pair: Pair | None = None
        self.bundle: Bundle | None = None
        self._folder = Path.cwd()
        self._reader: BundleTask | None = None
        self._replacing_pair = False
        self._mode = "normal"

        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.runner = AnalysisRunner(self)
        self.runner.progress.connect(self._analysis_progress)
        self.runner.completed.connect(self.open_bundle)
        self.runner.failed.connect(self._operation_failed)
        self.runner.cancelled.connect(self._analysis_cancelled)

        self.panes = {side: VideoPane(side) for side in SIDES}
        self.playback = PairPlayback(self.panes, self)
        self._build_ui()
        self.playback.changed.connect(self._update_playback)
        for pane in self.panes.values():
            pane.interacted.connect(self._local_interaction)
            pane.failed.connect(self._video_failed)
        self._update_actions()
        self._update_playback()

    def _build_ui(self):
        content = QWidget()
        self.setCentralWidget(content)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(22, 16, 22, 11)
        layout.setSpacing(10)

        title = make_label("Theo dõi phương tiện", "title")
        self.pair_label = make_label("Chọn một cặp video hoặc mở kết quả", "muted")
        self.pair_label.setObjectName("pairSummary")
        self.source_badge = make_label("Chưa chọn nguồn", "sourceBadge")
        self.source_badge.setObjectName("sourceBadge")
        source_line = QHBoxLayout()
        source_line.setSpacing(9)
        source_line.addWidget(self.pair_label)
        source_line.addWidget(self.source_badge)
        source_line.addStretch()
        heading = QVBoxLayout()
        heading.setSpacing(3)
        heading.addWidget(title)
        heading.addLayout(source_line)

        top = QHBoxLayout()
        top.setSpacing(11)
        top.addWidget(TwinViewMark())
        top.addLayout(heading, 1)
        self.sample_button = make_button("Dữ liệu mẫu", "openSample", self.open_sample, "quiet")
        self.open_button = make_button("Mở kết quả…", "openBundle", self.choose_bundle)
        top.addWidget(self.sample_button)
        top.addWidget(self.open_button)
        layout.addLayout(top)

        toolbar = QFrame()
        toolbar.setProperty("panel", "toolbar")
        tools = QHBoxLayout(toolbar)
        tools.setContentsMargins(12, 8, 9, 8)
        tools.setSpacing(8)
        tools.addWidget(make_label("Nguồn video", "muted"))
        self.folder_button = make_button("Chọn thư mục…", "chooseFolder", self.choose_folder)
        self.pair_button = make_button("Chọn hai video…", "choosePair", self.choose_pair, "quiet")
        self.analysis_button = make_button("Phân tích", "analyse", self._analyse, "primary")
        self.settings_button = make_button("Cấu hình AI", "aiSettings", self._configure_ai, "quiet")
        tools.addWidget(self.folder_button)
        tools.addWidget(self.pair_button)
        tools.addStretch()
        self.mode_label = make_label("Chưa mở cặp video", "modeBadge")
        self.mode_label.setObjectName("viewMode")
        self.mode_label.setMaximumWidth(290)
        tools.addWidget(self.mode_label)
        tools.addWidget(self.settings_button)
        tools.addWidget(self.analysis_button)
        layout.addWidget(toolbar)

        split = QSplitter(Qt.Orientation.Vertical)
        split.setChildrenCollapsible(False)
        video_section = QWidget()
        video_layout = QVBoxLayout(video_section)
        video_layout.setContentsMargins(0, 0, 0, 0)
        video_layout.setSpacing(8)

        pane_layout = QHBoxLayout()
        pane_layout.setSpacing(12)
        for pane in self.panes.values():
            pane_layout.addWidget(pane, 1)
        video_layout.addLayout(pane_layout, 1)

        common = QFrame()
        common.setProperty("panel", "toolbar")
        common_layout = QHBoxLayout(common)
        common_layout.setContentsMargins(10, 7, 10, 7)
        common_layout.setSpacing(10)
        self.sync_button = make_button("Phát đồng bộ", "syncPlay", self._toggle_sync)
        self.sync_slider = QSlider(Qt.Orientation.Horizontal)
        self.sync_slider.setObjectName("syncSeek")
        self.sync_slider.setAccessibleName("Tua theo thời gian chung")
        self.sync_slider.setTracking(False)
        self.sync_slider.valueChanged.connect(self._seek_both)
        self.clock = make_label("—", "hint")
        self.clock.setMinimumWidth(143)
        self.clock.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.speed = QComboBox()
        self.speed.setAccessibleName("Tốc độ phát")
        self.speed.setMinimumWidth(65)
        for multiplier in (0.5, 1.0, 1.5, 2.0):
            self.speed.addItem(f"{multiplier:g}×", multiplier)
        self.speed.setCurrentIndex(1)
        self.speed.currentIndexChanged.connect(lambda: self.playback.set_rate(self.speed.currentData()))
        common_layout.addWidget(self.sync_button)
        common_layout.addWidget(self.sync_slider, 1)
        common_layout.addWidget(self.clock)
        common_layout.addWidget(self.speed)
        video_layout.addWidget(common)
        split.addWidget(video_section)
        split.addWidget(self._build_results_panel())
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 1)
        layout.addWidget(split, 1)
        split.setSizes([439, 267])

        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.progress_bar.hide()
        layout.addWidget(self.progress_bar)
        self.status = make_label("Mở một cặp video hoặc thử với Dữ liệu mẫu.", "hint")
        self.status.setObjectName("statusMessage")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

    def _build_results_panel(self) -> QFrame:
        records = QFrame()
        records.setProperty("panel", True)
        records.setMinimumHeight(175)
        results_layout = QVBoxLayout(records)
        results_layout.setContentsMargins(13, 10, 13, 12)
        results_layout.setSpacing(8)

        self.search = QLineEdit()
        self.search.setObjectName("trackSearch")
        self.search.setAccessibleName("Tìm ID hoặc loại xe")
        self.search.setPlaceholderText("Tìm ID hoặc loại xe…")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(218)
        self.export_button = make_button("Xuất CSV", "exportCSV", self._choose_export, "primary")
        self.export_button.setToolTip("Xuất toàn bộ kết quả của cặp video đang mở")
        heading = QHBoxLayout()
        heading.addWidget(make_label("Lịch sử phương tiện", "section"))
        heading.addStretch()
        heading.addWidget(self.search, 1)
        heading.addWidget(self.export_button)
        results_layout.addLayout(heading)

        filter_row = QHBoxLayout()
        filter_row.setSpacing(6)
        self.filter_group = QButtonGroup(self)
        self.filters = {}
        for key, title in {"": "Tất cả", **STATUSES}.items():
            button = QPushButton(title)
            button.setObjectName("trackFilter" + (key or "All"))
            button.setProperty("variant", "filter")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            self.filter_group.addButton(button)
            self.filters[key] = button
            filter_row.addWidget(button)
        self.filters[""].setChecked(True)
        filter_row.addStretch()
        self.counts_label = make_label("Chưa có kết quả", "hint")
        self.counts_label.setObjectName("resultSummary")
        filter_row.addWidget(self.counts_label)
        results_layout.addLayout(filter_row)

        self.model = TrackTableModel(self)
        self.filtered_model = TrackFilter(self.model, self)
        self.table = QTableView()
        self.table.setObjectName("trackTable")
        self.table.setAccessibleName("Kết quả ghép ID phương tiện")
        self.table.setModel(self.filtered_model)
        self.table.setItemDelegateForColumn(4, StatusDelegate(self.table))
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(26)
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.selectionModel().currentRowChanged.connect(self._review_row)
        self.search.textChanged.connect(self._apply_track_filter)
        self.filter_group.buttonClicked.connect(self._apply_track_filter)
        results_layout.addWidget(self.table, 1)
        return records

    def _set_status(self, message: str, role: str = "muted"):
        self.status.setText(message)
        self.status.setProperty("role", role)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    def _update_actions(self):
        busy = self._reader is not None or self.runner.active
        for button in (self.folder_button, self.pair_button, self.open_button, self.sample_button, self.settings_button):
            button.setEnabled(not busy)
        self.analysis_button.setText("Dừng phân tích" if self.runner.active else "Phân tích")
        self.analysis_button.setEnabled(self.runner.active or (self.pair is not None and not busy))
        self.export_button.setEnabled(self.bundle is not None and not busy)
        has_tracks = self.bundle is not None and bool(self.bundle.tracks)
        self.search.setEnabled(has_tracks)
        for button in self.filters.values():
            button.setEnabled(has_tracks)

    def choose_folder(self):
        name = QFileDialog.getExistingDirectory(self, "Chọn thư mục chứa truocN.mp4 và sauN.mp4", str(self._folder))
        if not name:
            return
        self._folder = Path(name)
        try:
            candidates = find_pairs(self._folder)
            if not candidates:
                raise DataError("Thư mục chưa có video theo mẫu truocN.mp4 hoặc sauN.mp4. Hãy chọn hai video thủ công.")
            candidate = candidates[0]
            if len(candidates) > 1:
                labels = []
                for item in candidates:
                    files = [item.paths[side].name if side in item.paths else "Thiếu " + SIDE_NAMES[side].lower()
                             for side in SIDES]
                    labels.append(f"{item.pair_id}   ·   {' / '.join(files)}")
                label, ok = QInputDialog.getItem(self, "Chọn cặp video", "Cặp tìm được", labels, 0, False)
                if not ok:
                    return
                candidate = candidates[labels.index(label)]
            self.load_pair(candidate.to_pair())
        except (OSError, DataError) as error:
            self._set_status(str(error), "error")

    def _select_video(self, side: str, folder: Path) -> Path | None:
        name, _ = QFileDialog.getOpenFileName(self, "Chọn video " + SIDE_NAMES[side].lower(),
                                               str(folder), "Video MP4 (*.mp4);;Mọi tệp (*)")
        return Path(name).resolve() if name else None

    def choose_pair(self):
        front = self._select_video("front", self._folder)
        if front is None:
            return
        rear = self._select_video("rear", front.parent)
        if rear is None:
            return
        if front == rear:
            self._set_status("Hãy chọn hai video khác nhau cho mặt trước và mặt sau.", "error")
            return
        self._folder = front.parent
        number = re.fullmatch(r"truoc(\d+)", front.stem, re.IGNORECASE)
        pair_id = f"P{int(number[1]):02}" if number else front.stem
        try:
            self.load_pair(Candidate(pair_id, {"front": front, "rear": rear}).to_pair())
        except DataError as error:
            self._set_status(str(error), "error")

    def choose_bundle(self):
        name = QFileDialog.getExistingDirectory(self, "Chọn thư mục chứa manifest.json", str(self._folder))
        if name:
            self.open_bundle(Path(name))

    def open_sample(self):
        self.open_bundle(SAMPLE_FOLDER)

    def open_bundle(self, folder: Path):
        if self._reader is not None or self.runner.active:
            return
        task = BundleTask(folder)
        self._reader = task
        task.signals.loaded.connect(self._on_bundle_loaded)
        task.signals.failed.connect(self._operation_failed)
        self._show_progress("Đang đọc kết quả phân tích…", -1)
        self._update_actions()
        self.pool.start(task)

    def _on_bundle_loaded(self, bundle: Bundle):
        self._reader = None
        self.progress_bar.hide()
        clips = dict(bundle.pair.clips)
        for side, clip in clips.items():
            if clip.path.is_file():
                continue
            self._set_status(f"Không tìm thấy {clip.path.name}. Hãy chọn lại video {SIDE_NAMES[side].lower()}.", "warning")
            path = self._select_video(side, bundle.folder)
            if path is None:
                self._operation_failed("Đã hủy mở kết quả vì thiếu video.")
                return
            clips[side] = replace(clip, path=path)
        pair = replace(bundle.pair, clips=clips)
        try:
            self.load_pair(pair, replace(bundle, pair=pair))
        except DataError as error:
            self._operation_failed(str(error))
            return
        if not bundle.is_sample:
            self._folder = bundle.folder
        elif bundle.tracks:
            self.table.setCurrentIndex(self.filtered_model.index(0, 0))

    def load_pair(self, pair: Pair, bundle: Bundle | None = None):
        for side in SIDES:
            if not pair.clips[side].path.is_file():
                raise DataError(f"Thiếu video {SIDE_NAMES[side].lower()} – {pair.clips[side].path.name}.")
        if pair.clips["front"].path == pair.clips["rear"].path:
            raise DataError("Hai góc phải dùng hai tệp video khác nhau.")
        self.playback.pause()
        self._replacing_pair = True
        self.pair, self.bundle = pair, bundle
        self._mode = "normal"
        self.model.set_tracks(bundle.tracks if bundle else ())
        with QSignalBlocker(self.search):
            self.search.clear()
        self.filters[""].setChecked(True)
        self._apply_track_filter()
        self._set_pair_labels()
        self._set_status("Đã mở kết quả." if bundle else "Đã chọn video. Có thể phát từng góc hoặc chạy phân tích.")
        for side, pane in self.panes.items():
            frames = bundle.frames[side] if bundle else FrameIndex()
            tracks = bundle.tracks_by_side(side) if bundle else {}
            pane.load(pair.clips[side], frames, tracks)
        self._replacing_pair = False
        self.playback.refresh()
        self._update_playback()
        self._update_actions()

    def _set_pair_labels(self):
        self.pair_label.setText(f"Cặp video {self.pair.pair_id}")
        self.setWindowTitle(f"{self.pair.pair_id} · Theo dõi phương tiện")
        if self.bundle is None:
            set_badge(self.source_badge, "Video ghi sẵn")
        elif self.bundle.is_sample:
            set_badge(self.source_badge, "Dữ liệu minh họa", "sample")
        else:
            set_badge(self.source_badge, "Kết quả phân tích", "ready")
        counts = Counter(track.status for track in self.model.tracks)
        for state, label in {"": "Tất cả", **STATUSES}.items():
            count = counts[state] if state else len(self.model.tracks)
            self.filters[state].setText(f"{label}  {count}" if self.bundle else label)

    def _apply_track_filter(self, *_):
        status = next(state for state, button in self.filters.items() if button.isChecked())
        source_index = self.filtered_model.mapToSource(self.table.currentIndex())
        selection = self.table.selectionModel()
        with QSignalBlocker(selection):
            self.filtered_model.set_terms(self.search.text(), status)
            displayed = self.filtered_model.mapFromSource(source_index)
            if displayed.isValid():
                self.table.setCurrentIndex(displayed)
            else:
                selection.clear()
        if self._mode == "review" and not displayed.isValid():
            self._mode = "normal"
            self._clear_review()
            self._update_playback()
        total = self.model.rowCount()
        shown = self.filtered_model.rowCount()
        if self.bundle is None:
            text = "Chưa có kết quả"
        elif not total:
            text = "Không phát hiện phương tiện"
        elif not shown:
            text = "Không có kết quả phù hợp"
        elif shown == total:
            text = f"{total} bản ghi"
        else:
            text = f"{shown} / {total} bản ghi"
        self.counts_label.setText(text)

    def _review_row(self, current, _previous=QModelIndex()):
        if self._replacing_pair or not current.isValid() or self.bundle is None:
            return
        track = self.model.tracks[self.filtered_model.mapToSource(current).row()]
        self.playback.pause()
        self._mode = "review"
        for side, pane in self.panes.items():
            pane.pause()
            observation = track.observations[side]
            if observation is None:
                pane.focus_track(None, "Chưa có kết quả ghép ở góc này")
            else:
                pane.focus_track(observation.track_id)
                pane.seek(observation.t_ms)
        tone = "ready" if track.status == "matched" else "warning"
        set_badge(self.mode_label, f"Đối chiếu · {track.table_label} · {STATUSES[track.status]}", tone)
        self._update_playback()

    def _clear_review(self):
        with QSignalBlocker(self.table.selectionModel()):
            self.table.clearSelection()
            self.table.selectionModel().clearCurrentIndex()
        for pane in self.panes.values():
            pane.focus_track(None)

    def _local_interaction(self):
        self.playback.pause()
        self._mode = "local"
        self._clear_review()
        self._update_playback()

    def _toggle_sync(self):
        if self.playback.playing:
            self.playback.pause()
            return
        self._mode = "normal"
        self._clear_review()
        self.playback.start()
        self._update_playback()

    def _seek_both(self, common_ms: int):
        self._mode = "normal"
        self._clear_review()
        self.playback.seek(common_ms)
        self._update_playback()

    def _update_playback(self):
        bounds = self.playback.bounds
        self.sync_button.setEnabled(bounds is not None)
        self.sync_slider.setEnabled(bounds is not None)
        self.speed.setEnabled(self.pair is not None)
        self.sync_button.setText("Tạm dừng" if self.playback.playing else "Phát đồng bộ")
        with QSignalBlocker(self.sync_slider):
            self.sync_slider.setRange(*(bounds or (0, 0)))
            if not self.sync_slider.isSliderDown():
                self.sync_slider.setValue(self.playback.time_ms)
        self.clock.setText(f"{format_time(self.playback.time_ms)} / {format_time(bounds[1] + 1)}" if bounds else "—")
        if self._mode == "review":
            return
        if self.pair is None:
            text = "Chưa mở cặp video"
        elif self._mode == "local":
            text = "Điều khiển từng góc"
        elif self.pair.clips["rear"].offset_ms is None:
            text = "Chưa căn đồng bộ"
        elif bounds is None:
            text = "Đang nạp hai góc…"
        else:
            text = "Thời gian chung"
        tone = "warning" if self.pair and self.pair.clips["rear"].offset_ms is None else ""
        if self.playback.playing:
            tone = "ready"
        set_badge(self.mode_label, text, tone)

    def _video_failed(self, message: str):
        self._set_status(message, "error")
        if self._mode != "review":
            set_badge(self.mode_label, "Lỗi phát video", "error")

    def _choose_export(self):
        if self.bundle is None:
            return
        name = re.sub(r'[^\w.-]+', "_", self.bundle.pair.pair_id).strip(".") or "ket-qua"
        filename, _ = QFileDialog.getSaveFileName(self, "Xuất kết quả CSV",
                                                   str(self._folder / f"{name}.csv"), "CSV (*.csv)")
        if filename:
            destination = Path(filename)
            if destination.suffix.lower() != ".csv":
                destination = destination.with_suffix(".csv")
            self.save_csv(destination)

    def save_csv(self, destination: Path) -> int | None:
        if self.bundle is None:
            return None
        try:
            count = export_csv(self.bundle, destination)
        except OSError as error:
            self._set_status(f"Không ghi được CSV – {error}", "error")
            return None
        self._set_status(f"Đã xuất {count} dòng · {destination}", "accent")
        return count

    def _configure_ai(self):
        dialog = AISettingsDialog(self.ai_command, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.ai_command = dialog.command()
            self._set_status("Đã áp dụng cấu hình AI." if self.ai_command else "Chưa chọn chương trình AI.")

    def _analyse(self):
        if self.runner.active:
            self.runner.cancel()
            return
        if self.pair is None or self._reader is not None:
            return
        if self.ai_command is None:
            self._configure_ai()
            if self.ai_command is None:
                return
        try:
            if not all(clip.path.is_file() for clip in self.pair.clips.values()):
                raise DataError("Một video đã bị đổi đường dẫn. Hãy chọn lại cặp.")
            output = self.runs_dir / f"phan-tich-{uuid4().hex[:12]}"
            self.runner.start(self.ai_command, self.pair, output)
        except (DataError, OSError) as error:
            self._operation_failed(str(error))
        self._update_actions()

    def _show_progress(self, text: str, percent: int):
        self.progress_bar.setRange(0, 0 if percent < 0 else 100)
        if percent >= 0:
            self.progress_bar.setValue(percent)
        self.progress_bar.show()
        self._set_status(text)

    def _analysis_progress(self, text: str, percent: int):
        self._show_progress(text, percent)
        self._update_actions()

    def _analysis_cancelled(self):
        self.progress_bar.hide()
        self._set_status("Đã dừng lần phân tích.", "warning")
        self._update_actions()

    def _operation_failed(self, error: str):
        self._reader = None
        self.progress_bar.hide()
        self._set_status(error, "error")
        self._update_actions()

    def closeEvent(self, event):
        if self.runner.active or self._reader:
            self._set_status("Chờ đọc xong kết quả hoặc dừng phân tích trước khi đóng.", "warning")
            event.ignore()
            return
        self.playback.pause()
        for pane in self.panes.values():
            pane.player.stop()
        super().closeEvent(event)
