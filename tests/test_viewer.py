"""Exercise the actual Qt widgets, local MP4 decoding and the process bridge."""

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import csv
import os
import sys
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

from ui.app import MainWindow, SAMPLE_FOLDER
from ui.jobs import AnalysisCommand
from ui.style import STYLESHEET


AI_STUB = """
import argparse
import json
from pathlib import Path
import shutil
import time

parser = argparse.ArgumentParser()
parser.add_argument('--sample', type=Path, required=True)
parser.add_argument('--fail', action='store_true')
parser.add_argument('--front', required=True)
parser.add_argument('--rear', required=True)
parser.add_argument('--pair-id', required=True)
parser.add_argument('--output-dir', type=Path, required=True)
args = parser.parse_args()
print(json.dumps({'status':'running','progress':45,'stage':'Reading videos'}), flush=True)
time.sleep(.2)
if args.fail:
    print(json.dumps({'status':'failed','message':'AI sample error'}), flush=True)
    raise SystemExit(2)
for name in ('tracks.json','front_boxes.jsonl','rear_boxes.jsonl'):
    shutil.copyfile(args.sample / name, args.output_dir / name)
manifest = json.loads((args.sample / 'manifest.json').read_text(encoding='utf-8'))
manifest['sample'] = False
manifest['pair_id'] = args.pair_id
manifest['front']['media_path'] = args.front
manifest['rear']['media_path'] = args.rear
(args.output_dir / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
print(json.dumps({'status':'completed'}), flush=True)
"""


class ViewerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")
        cls.app.setStyleSheet(STYLESHEET)

    def setUp(self):
        output_root = SAMPLE_FOLDER.parents[1] / "outputs"
        output_root.mkdir(exist_ok=True)
        self.temp = TemporaryDirectory(dir=output_root)
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.window = MainWindow(runs_dir=self.folder / "runs")
        self.window.show()

    def tearDown(self):
        if self.window.runner.active:
            self.window.runner.cancel()
        self.wait_for(lambda: not self.window.runner.active and self.window._reader is None)
        self.window.close()
        self.window.deleteLater()
        QTest.qWait(50)

    def wait_for(self, predicate, message="Timed out waiting for Qt"):
        deadline = time.monotonic() + 8
        while not predicate() and time.monotonic() < deadline:
            QTest.qWait(25)
        self.assertTrue(predicate(), message)

    def click(self, button):
        self.assertTrue(button.isEnabled(), button.objectName())
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)

    def select_row(self, index):
        table = self.window.table
        cell = table.model().index(index, 0)
        table.scrollTo(cell)
        QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=table.visualRect(cell).center())
        self.assertEqual(table.currentIndex().row(), index)

    def open_sample(self):
        self.click(self.window.sample_button)
        self.wait_for(lambda: self.window.bundle is not None, "Result load")
        self.wait_for(lambda: all(pane.seekable for pane in self.window.panes.values()), "MP4 opening")

    def test_review_seeks_to_two_distinct_frames_and_exports(self):
        self.open_sample()
        self.assertEqual(self.window.model.rowCount(), 4)
        self.assertEqual(self.window.source_badge.text(), "Dữ liệu minh họa")
        expected = {"front": 2120, "rear": 4080}

        def selected_box(side, pane):
            return any("P01-0018" in label and selected
                       for _, label, _, selected, _ in pane.overlay.annotations)

        self.wait_for(lambda: all(
            pane.frame_time_ms == expected[side] and selected_box(side, pane)
            for side, pane in self.window.panes.items()
        ), "Each camera should render the selected vehicle on its own timestamp")
        self.assertIn("Frame 53", self.window.panes["front"].meta.text())
        self.assertIn("Frame 102", self.window.panes["rear"].meta.text())

        self.select_row(1)
        self.wait_for(lambda: self.window.panes["front"].frame_time_ms == 3280)
        self.assertIn("Chưa có kết quả", self.window.panes["rear"].message.text())
        self.assertFalse(self.window.panes["rear"].overlay.isVisible())

        output = self.folder / "kết quả.csv"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(output), "CSV (*.csv)")):
            self.click(self.window.export_button)
        with output.open(encoding="utf-8-sig", newline="") as source:
            records = list(csv.DictReader(source))
        self.assertEqual(len(records), 4)
        self.assertEqual(records[0]["vehicle_id"], "P01-0018")
        self.assertEqual(records[1]["status"], "front_only")
        self.assertEqual(records[1]["rear_time_ms"], "")

    def test_shared_playback_and_seek(self):
        self.open_sample()
        self.wait_for(lambda: self.window.sync_slider.isEnabled())
        self.window.sync_slider.setValue(2500)
        self.wait_for(lambda: all(
            pane.frame_time_ms is not None and abs(pane.frame_time_ms - 2500) <= 45
            for pane in self.window.panes.values()
        ), "Both videos seek to the common time")
        self.click(self.window.sync_button)
        self.wait_for(lambda: all(
            pane.frame_time_ms is not None and pane.frame_time_ms >= 2780 for pane in self.window.panes.values()
        ), "Both players decode and advance")
        self.click(self.window.sync_button)
        self.assertFalse(self.window.playback.playing)
        a, b = [pane.frame_time_ms for pane in self.window.panes.values()]
        self.assertLessEqual(abs(a - b), 260)
        self.assertFalse(self.window.table.currentIndex().isValid())

    def test_raw_pair_can_play_individually_without_offset(self):
        with patch.object(QFileDialog, "getExistingDirectory", return_value=str(SAMPLE_FOLDER)):
            self.click(self.window.folder_button)
        self.wait_for(lambda: all(pane.seekable for pane in self.window.panes.values()))
        self.assertEqual(self.window.pair.pair_id, "P01")
        self.assertEqual(self.window.source_badge.text(), "Video ghi sẵn")
        self.assertFalse(self.window.sync_button.isEnabled())
        self.assertFalse(self.window.export_button.isEnabled())
        front = self.window.panes["front"]
        self.click(front.local_play)
        self.wait_for(lambda: front.frame_time_ms is not None and front.frame_time_ms >= 200)
        self.click(front.local_play)
        self.assertIn("Điều khiển từng góc", self.window.mode_label.text())

    def test_search_and_filters_keep_review_and_csv_consistent(self):
        self.open_sample()
        self.window.search.setText("xe tai")
        self.assertEqual(self.window.table.model().rowCount(), 1)
        self.select_row(0)
        self.wait_for(lambda: self.window.panes["front"].frame_time_ms == 3280)
        self.assertIn("Trước #19", self.window.mode_label.text())

        self.click(self.window.filters["matched"])
        self.assertEqual(self.window.table.model().rowCount(), 0)
        self.assertEqual(self.window.counts_label.text(), "Không có kết quả phù hợp")
        self.assertFalse(self.window.table.currentIndex().isValid())
        self.assertIsNone(self.window.panes["front"].selected_track)

        self.window.search.clear()
        self.assertEqual(self.window.table.model().rowCount(), 2)
        self.select_row(1)
        self.wait_for(lambda: self.window.panes["rear"].frame_time_ms == 6080)
        self.assertIn("P01-0021", self.window.mode_label.text())
        self.assertEqual(self.window.save_csv(self.folder / "filtered.csv"), 4)

    def test_shared_offset_and_out_of_range_camera(self):
        self.open_sample()
        bundle = self.window.bundle
        clips = dict(bundle.pair.clips)
        clips["rear"] = replace(clips["rear"], offset_ms=600)
        pair = replace(bundle.pair, clips=clips)
        self.window.load_pair(pair, replace(bundle, pair=pair))
        self.wait_for(lambda: self.window.sync_slider.isEnabled())
        self.window.sync_slider.setValue(200)
        rear = self.window.panes["rear"]
        self.assertEqual(rear.message.text(), "Ngoài thời lượng video")
        self.window.sync_slider.setValue(2000)
        self.wait_for(lambda: self.window.panes["front"].frame_time_ms == 2000 and rear.frame_time_ms == 1400)
        self.assertTrue(rear.video.isVisible())

    def test_ai_process_result_and_error_preserve_previous_bundle(self):
        stub = self.folder / "ai_stub.py"
        stub.write_text(AI_STUB, encoding="utf-8")
        args = (str(stub), "--sample", str(SAMPLE_FOLDER))
        self.open_sample()
        self.window.ai_command = AnalysisCommand(sys.executable, args + ("--fail",))
        self.click(self.window.analysis_button)
        self.wait_for(lambda: "AI sample error" in self.window.status.text())
        self.assertTrue(self.window.bundle.is_sample)
        self.assertTrue(self.window.export_button.isEnabled())

        self.window.ai_command = AnalysisCommand(sys.executable, args)
        self.click(self.window.analysis_button)
        self.wait_for(lambda: self.window.bundle is not None and not self.window.bundle.is_sample)
        self.assertEqual(self.window.bundle.folder.parent, self.window.runs_dir)
        self.assertTrue(self.window.export_button.isEnabled())
        self.assertEqual(self.window.model.rowCount(), 4)
