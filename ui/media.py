"""Local video playback, timestamped boxes and a common two-camera clock."""

import time
from zlib import crc32

from PySide6.QtCore import QObject, QRectF, QSizeF, Qt, QTimer, QUrl, Signal, QSignalBlocker
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtMultimedia import QMediaMetaData, QMediaPlayer, QVideoFrame
from PySide6.QtMultimediaWidgets import QGraphicsVideoItem
from PySide6.QtWidgets import (
    QFrame, QGraphicsItem, QGraphicsPathItem, QGraphicsScene, QGraphicsSimpleTextItem, QGraphicsView,
    QHBoxLayout, QLabel, QPushButton, QSizePolicy, QSlider, QVBoxLayout,
)

from .data import Clip, FrameIndex, SIDE_NAMES, SIDES, Track, format_time


COLORS = ("#67e8ca", "#77bafa", "#ffd27f", "#c6a4fd", "#f998b9", "#98df95", "#7ee0f3")


def track_color(label: str) -> QColor:
    return QColor(COLORS[crc32(label.encode("utf-8")) % len(COLORS)])


class OverlayItem(QGraphicsItem):
    def __init__(self):
        super().__init__()
        self.setZValue(1)
        self._canvas = QRectF()
        self.image_rect = QRectF()
        self.annotations = []
        self.font = QFont("Segoe UI", 9)
        self.font.setWeight(QFont.Weight.DemiBold)

    def boundingRect(self):
        return self._canvas

    def resize(self, canvas: QRectF, image: QRectF):
        self.prepareGeometryChange()
        self._canvas = canvas
        self.image_rect = image
        self.update()

    def paint(self, painter, option, widget=None):
        image = self.image_rect
        if image.isEmpty() or not self.annotations:
            return
        painter.setClipRect(image)
        painter.setFont(self.font)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        metrics = painter.fontMetrics()
        tag_height = metrics.height() + 6
        for box, label, color, selected, dimmed in self.annotations:
            x, y, width, height = box.xywh
            rect = QRectF(image.x() + x * image.width(), image.y() + y * image.height(),
                          width * image.width(), height * image.height())
            painter.save()
            painter.setOpacity(0.52 if dimmed else 1)
            painter.setPen(QPen(color, 2.6 if selected else 1.6))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(rect, 2, 2)
            tag_width = min(metrics.horizontalAdvance(label) + 18, image.width())
            tag_x = max(image.left(), min(rect.left(), image.right() - tag_width))
            if tag_width > 12:
                tag = QRectF(tag_x, max(image.top(), rect.top() - tag_height), tag_width, tag_height)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(color)
                painter.drawRoundedRect(tag, 4, 4)
                painter.setPen(QColor("#112027"))
                text = metrics.elidedText(label, Qt.TextElideMode.ElideRight, int(tag_width) - 12)
                painter.drawText(tag.adjusted(6, 0, -6, 0),
                                 Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
            painter.restore()


class VideoView(QGraphicsView):
    resized = Signal()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.resized.emit()


class VideoPane(QFrame):
    timing_changed = Signal()
    interacted = Signal()
    failed = Signal(str)

    def __init__(self, side: str):
        super().__init__()
        self.setObjectName(f"{side}Pane")
        self.setProperty("panel", True)
        self.side = side
        self.clip: Clip | None = None
        self.index = FrameIndex()
        self.tracks: dict[str, Track] = {}
        self.selected_track: str | None = None
        self.frame_time_ms: int | None = None
        self._pending_seek: int | None = None
        self._notice = ""
        self._error = ""
        self._has_frame = False
        self._loaded_frame = False

        self.scene = QGraphicsScene(self)
        self.video = QGraphicsVideoItem()
        self.scene.addItem(self.video)
        self.video.setAspectRatioMode(Qt.AspectRatioMode.IgnoreAspectRatio)
        self.overlay = OverlayItem()
        self.scene.addItem(self.overlay)
        self.message = QGraphicsSimpleTextItem()
        self.message.setFont(QFont("Segoe UI", 11))
        self.message.setBrush(QColor("#a3b8c9"))
        self.message.setZValue(2)
        self.scene.addItem(self.message)
        empty_frame = QPainterPath()
        empty_frame.addRoundedRect(QRectF(0, 0, 34, 24), 5, 5)
        empty_frame.moveTo(34, 8)
        empty_frame.lineTo(43, 4)
        empty_frame.lineTo(43, 20)
        empty_frame.lineTo(34, 16)
        self.empty_icon = QGraphicsPathItem(empty_frame)
        self.empty_icon.setPen(QPen(QColor("#678095"), 1.8))
        self.scene.addItem(self.empty_icon)

        self.view = VideoView(self.scene)
        self.view.setObjectName(f"{side}Video")
        self.view.setAccessibleName(SIDE_NAMES[side] + " · Video")
        self.view.setFrameShape(QFrame.Shape.NoFrame)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.view.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.view.setBackgroundBrush(QColor("#0a111b"))
        self.view.setMinimumHeight(96)
        self.view.resized.connect(self._arrange_scene)

        self.title = QLabel(SIDE_NAMES[side])
        self.title.setProperty("role", "videoTitle")
        self.source_name = QLabel("Chưa chọn tệp")
        self.source_name.setTextFormat(Qt.TextFormat.PlainText)
        self.source_name.setProperty("role", "hint")
        self.source_name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        source = QVBoxLayout()
        source.setSpacing(1)
        source.addWidget(self.title)
        source.addWidget(self.source_name)

        camera_dot = QLabel("●")
        camera_dot.setProperty("role", "cameraDot")
        camera_dot.setProperty("side", side)
        camera_dot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        camera_dot.setFixedSize(29, 29)
        self.timecode = QLabel("—")
        self.timecode.setProperty("role", "timecode")
        self.timecode.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.meta = QLabel("")
        self.meta.setProperty("role", "hint")
        self.meta.setMinimumWidth(168)
        self.meta.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        readout = QVBoxLayout()
        readout.setSpacing(1)
        readout.addWidget(self.timecode)
        readout.addWidget(self.meta)

        header = QHBoxLayout()
        header.setContentsMargins(13, 0, 13, 0)
        header.setSpacing(8)
        header.addWidget(camera_dot)
        header.addLayout(source, 1)
        header.addLayout(readout)

        self.local_play = QPushButton("Phát")
        self.local_play.setObjectName(f"{side}Play")
        self.local_play.setAccessibleName("Phát hoặc dừng " + SIDE_NAMES[side].lower())
        self.local_play.setProperty("compact", True)
        self.local_play.setCursor(Qt.CursorShape.PointingHandCursor)
        self.local_play.clicked.connect(self._toggle_local)
        self.local_slider = QSlider(Qt.Orientation.Horizontal)
        self.local_slider.setObjectName(f"{side}Seek")
        self.local_slider.setAccessibleName("Tua " + SIDE_NAMES[side].lower())
        self.local_slider.setTracking(False)
        self.local_slider.valueChanged.connect(self._seek_local)
        self.total_time = QLabel("—")
        self.total_time.setProperty("role", "hint")
        self.total_time.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        local_controls = QHBoxLayout()
        local_controls.setContentsMargins(10, 0, 11, 0)
        local_controls.addWidget(self.local_play)
        local_controls.addWidget(self.local_slider, 1)
        local_controls.addWidget(self.total_time)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 10, 0, 8)
        layout.setSpacing(8)
        view_row = QHBoxLayout()
        view_row.setContentsMargins(7, 0, 7, 0)
        view_row.addWidget(self.view)
        layout.addLayout(header)
        layout.addLayout(view_row, 1)
        layout.addLayout(local_controls)

        self.player = QMediaPlayer(self)
        self.player.setVideoOutput(self.video)
        self.player.durationChanged.connect(self._update_timing)
        self.player.seekableChanged.connect(self._update_timing)
        self.player.mediaStatusChanged.connect(self._update_timing)
        self.player.positionChanged.connect(self._update_position)
        self.player.playbackStateChanged.connect(self._update_play_button)
        self.player.errorOccurred.connect(self._on_error)
        self.video.nativeSizeChanged.connect(self._arrange_scene)
        self.video.videoSink().videoFrameChanged.connect(self._on_frame)
        self._update_timing()

    @property
    def duration_ms(self) -> int:
        return int(self.player.duration() or (self.clip.duration_ms if self.clip else 0))

    @property
    def seekable(self) -> bool:
        return self.clip is not None and not self._error and self.player.isSeekable()

    def load(self, clip: Clip, index: FrameIndex, tracks: dict[str, Track]):
        self.player.stop()
        self.player.setSource(QUrl())
        self.clip = clip
        self.index = index
        self.tracks = tracks
        self.selected_track = None
        self.frame_time_ms = None
        self._pending_seek = None
        self._notice = ""
        self._error = ""
        self._has_frame = False
        self._loaded_frame = False
        self.overlay.annotations = []
        self._update_source_name()
        self.player.setSource(QUrl.fromLocalFile(str(clip.path)))
        self.player.pause()
        self._update_timing()

    def focus_track(self, track_id: str | None, notice: str = ""):
        self.selected_track = track_id
        self.set_notice(notice)
        self._refresh_overlay()

    def set_notice(self, notice: str):
        if notice != self._notice:
            self._notice = notice
            self._display_state()

    def seek(self, value: int):
        self._pending_seek = value
        self._apply_seek()

    def pause(self):
        self.player.pause()

    def _apply_seek(self):
        if self._pending_seek is None or not self._loaded_frame or not self.seekable or self.duration_ms < 1:
            return
        # Qt can present the preceding frame when seeking exactly onto a frame boundary.
        requested = self._pending_seek
        if requested > 0:
            requested += 1
        next_ms = max(0, min(requested, self.duration_ms - 1))
        self._pending_seek = None
        if next_ms != self.player.position():
            self.overlay.annotations = []
            self.overlay.update()
            self.player.setPosition(next_ms)

    def _toggle_local(self):
        should_play = self.player.playbackState() != QMediaPlayer.PlaybackState.PlayingState
        if self.seekable:
            self.interacted.emit()
            if should_play:
                self.set_notice("")
                if self.player.mediaStatus() == QMediaPlayer.MediaStatus.EndOfMedia:
                    self.seek(0)
                self.player.play()
            else:
                self.pause()

    def _seek_local(self, ms: int):
        if self.seekable:
            self.interacted.emit()
            self.set_notice("")
            self.seek(ms)

    def _update_timing(self, *_):
        self._apply_seek()
        with QSignalBlocker(self.local_slider):
            self.local_slider.setRange(0, max(0, self.duration_ms - 1))
        self.local_slider.setEnabled(self.seekable)
        self.local_play.setEnabled(self.seekable)
        self.total_time.setText(format_time(self.duration_ms, milliseconds=False) if self.duration_ms else "—")
        self._update_position(self.player.position())
        self._display_state()
        self.timing_changed.emit()

    def _update_position(self, ms: int):
        if not self.local_slider.isSliderDown():
            with QSignalBlocker(self.local_slider):
                self.local_slider.setValue(ms)
        self._update_meta()

    def _update_meta(self):
        if not self.clip:
            self.timecode.setText("—")
            self.meta.clear()
            return
        position = self.frame_time_ms if self.frame_time_ms is not None else self.player.position()
        fps = self.player.metaData().value(QMediaMetaData.Key.VideoFrameRate) or self.clip.fps
        frame_number = self.index.frame_number_at(self.frame_time_ms) if self.frame_time_ms is not None else None
        pieces = []
        if frame_number is not None:
            pieces.append(f"Frame {frame_number}")
        if fps:
            pieces.append(f"{float(fps):g} FPS nguồn")
        self.timecode.setText(format_time(position))
        self.meta.setText(" · ".join(pieces))

    def _update_source_name(self):
        if not self.clip:
            return
        filename = self.source_name.fontMetrics().elidedText(
            self.clip.path.name, Qt.TextElideMode.ElideMiddle, max(75, self.source_name.width())
        )
        self.source_name.setText(filename)
        self.source_name.setToolTip(str(self.clip.path))

    def _update_play_button(self, state):
        self.local_play.setText("Tạm dừng" if state == QMediaPlayer.PlaybackState.PlayingState else "Phát")

    def _on_error(self, _error, message: str):
        if self.clip:
            self._error = message or "Video không phát được."
            self._update_timing()
            self.failed.emit(f"{SIDE_NAMES[self.side]} – {self.clip.path.name}: {self._error}")

    def _on_frame(self, frame: QVideoFrame):
        self._has_frame = frame.isValid() and self.clip is not None
        if self._has_frame:
            self._loaded_frame = True
            start = frame.startTime()
            if start >= 0:
                self.frame_time_ms = max(0, (start - self.clip.pts_origin_us) // 1000)
            else:
                self.frame_time_ms = self.player.position()
        else:
            self.frame_time_ms = None
        self._update_meta()
        self._refresh_overlay()
        self._display_state()
        if self._has_frame and self._pending_seek is not None:
            QTimer.singleShot(0, self._apply_seek)

    def _refresh_overlay(self):
        annotations = []
        if self.frame_time_ms is not None:
            for box in self.index.at(self.frame_time_ms):
                track = self.tracks.get(box.track_id)
                identifier = track.label_for(self.side) if track else (
                    f"{'Trước' if self.side == 'front' else 'Sau'} #{box.track_id}"
                )
                label = f"{identifier} · {track.type_label}" if track else identifier
                selected = box.track_id == self.selected_track
                dimmed = self.selected_track is not None and not selected
                annotations.append((box, label, track_color(identifier), selected, dimmed))
        self.overlay.annotations = annotations
        self.overlay.update()

    def _display_state(self):
        if self._error:
            caption = "Không phát được video"
            self.message.setToolTip(self._error)
        elif self._notice:
            caption = self._notice
        elif self.clip is None:
            caption = f"Chọn video {SIDE_NAMES[self.side].lower()}"
        elif not self._has_frame:
            caption = "Sẵn sàng phát" if self.seekable else "Đang mở video…"
        else:
            caption = ""
        self.video.setVisible(not caption)
        self.overlay.setVisible(not caption)
        self.empty_icon.setVisible(self.clip is None)
        if self.message.text() != caption:
            self.message.setText(caption)
            self._center_message()
        self.message.setVisible(bool(caption))

    def _center_message(self):
        space = self.scene.sceneRect()
        center = space.center()
        position = center - self.message.boundingRect().center()
        if self.clip is None:
            position.setY(position.y() + 21)
        self.message.setPos(position)
        icon_position = center - self.empty_icon.boundingRect().center()
        icon_position.setY(icon_position.y() - 13)
        self.empty_icon.setPos(icon_position)

    def _arrange_scene(self, *_):
        self._update_source_name()
        canvas = QRectF(0, 0, self.view.viewport().width(), self.view.viewport().height())
        self.scene.setSceneRect(canvas)
        native = self.video.nativeSize()
        if native.isValid() and not native.isEmpty() and not canvas.isEmpty():
            scaled = native.scaled(QSizeF(canvas.size()), Qt.AspectRatioMode.KeepAspectRatio)
            image = QRectF(canvas.center().x() - scaled.width() / 2,
                           canvas.center().y() - scaled.height() / 2, scaled.width(), scaled.height())
        else:
            image = QRectF()
        self.video.setSize(image.size())
        self.video.setPos(image.topLeft())
        self.overlay.resize(canvas, image)
        self._center_message()


class PairPlayback(QObject):
    """Play a shared clock and correct drift between the two local players."""

    changed = Signal()

    def __init__(self, panes: dict[str, VideoPane], parent=None):
        super().__init__(parent)
        self.panes = panes
        self.bounds: tuple[int, int] | None = None
        self.time_ms = 0
        self.rate = 1.0
        self._origin = 0.0
        self._origin_ms = 0
        self.timer = QTimer(self)
        self.timer.setInterval(45)
        self.timer.timeout.connect(self._tick)
        for pane in panes.values():
            pane.timing_changed.connect(self.refresh)

    @property
    def playing(self) -> bool:
        return self.timer.isActive()

    def refresh(self):
        if all(pane.seekable and pane.clip.offset_ms is not None and pane.duration_ms > 0
               for pane in self.panes.values()):
            starts = [pane.clip.offset_ms for pane in self.panes.values()]
            ends = [pane.clip.offset_ms + pane.duration_ms for pane in self.panes.values()]
            new_bounds = (min(starts), max(ends) - 1)
        else:
            new_bounds = None
        if new_bounds != self.bounds:
            was_empty = self.bounds is None
            self.bounds = new_bounds
            if new_bounds is None:
                self.pause()
            elif was_empty:
                self.time_ms = new_bounds[0]
            else:
                self.time_ms = min(new_bounds[1], max(new_bounds[0], self.time_ms))
            self.changed.emit()

    def start(self):
        if self.bounds is None or self.playing:
            return
        if self.time_ms >= self.bounds[1]:
            self.time_ms = self.bounds[0]
        self._origin = time.monotonic()
        self._origin_ms = self.time_ms
        self.timer.start()
        self._apply(force=True)
        self.changed.emit()

    def pause(self):
        was_playing = self.playing
        self.timer.stop()
        if was_playing:
            for pane in self.panes.values():
                pane.pause()
            self.changed.emit()

    def seek(self, common_ms: int):
        if self.bounds is None:
            return
        self.time_ms = min(self.bounds[1], max(self.bounds[0], common_ms))
        self._origin = time.monotonic()
        self._origin_ms = self.time_ms
        self._apply(force=True)
        self.changed.emit()

    def set_rate(self, rate: float):
        self.rate = rate
        self._origin = time.monotonic()
        self._origin_ms = self.time_ms
        for pane in self.panes.values():
            pane.player.setPlaybackRate(rate)

    def _tick(self):
        if not self.bounds:
            self.pause()
            return
        next_ms = self._origin_ms + round((time.monotonic() - self._origin) * self.rate * 1000)
        if next_ms >= self.bounds[1]:
            self.pause()
            self.seek(self.bounds[1])
            return
        self.time_ms = next_ms
        self._apply()
        self.changed.emit()

    def _apply(self, force: bool = False):
        for side in SIDES:
            pane = self.panes[side]
            relative = self.time_ms - pane.clip.offset_ms
            if not 0 <= relative < pane.duration_ms:
                pane.pause()
                pane.set_notice("Ngoài thời lượng video")
                continue
            was_hidden = bool(pane._notice)
            pane.set_notice("")
            player_state = pane.player.playbackState()
            playing = player_state == QMediaPlayer.PlaybackState.PlayingState
            if force or was_hidden or abs(relative - pane.player.position()) > 230:
                pane.seek(relative)
            if self.playing and not playing:
                pane.player.play()
            elif not self.playing:
                pane.pause()
