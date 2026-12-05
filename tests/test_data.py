from pathlib import Path
from tempfile import TemporaryDirectory
import csv
import json
import unittest

from ui.data import Box, DataError, FrameIndex, export_csv, find_pairs, format_time, read_bundle


SAMPLE = Path(__file__).resolve().parents[1] / "ui" / "sample"


class ContractTests(unittest.TestCase):
    def test_pair_discovery_and_missing_camera(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            for name in ("truoc12.mp4", "sau12.mp4", "truoc2.mp4", "other.mp4"):
                (folder / name).touch()
            first, second = find_pairs(folder)
            self.assertEqual((first.pair_id, second.pair_id), ("P02", "P12"))
            with self.assertRaisesRegex(DataError, "Mặt sau"):
                first.to_pair()
            self.assertIsNone(second.to_pair().clips["rear"].offset_ms)

    def test_clip_timeline_does_not_show_stale_boxes(self):
        car = Box("7", (0.2, 0.2, 0.2, 0.2))
        timeline = FrameIndex((80, 160), ((car,), ()), 50, (2, 4))
        self.assertEqual(timeline.at(79), (car,))
        self.assertEqual(timeline.frame_number_at(80), 2)
        self.assertEqual(timeline.at(131), ())
        self.assertEqual(timeline.at(160), ())
        self.assertEqual(format_time(-1250), "−00:01.250")

    def test_matched_labels_and_csv_include_incomplete_tracks(self):
        bundle = read_bundle(SAMPLE)
        output_root = SAMPLE.parents[1] / "outputs"
        output_root.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=output_root) as directory:
            filename = Path(directory) / "kết quả.csv"
            self.assertEqual(export_csv(bundle, filename), 4)
            self.assertEqual(export_csv(bundle, filename), 4)
            with filename.open(encoding="utf-8-sig", newline="") as data:
                rows = list(csv.DictReader(data))
        self.assertEqual([row["status"] for row in rows], ["matched", "front_only", "matched", "rear_only"])
        self.assertEqual(rows[0]["vehicle_id"], "P01-0018")
        self.assertEqual((rows[0]["front_time_ms"], rows[0]["rear_time_ms"]), ("2120", "4080"))
        self.assertEqual(rows[1]["rear_track_id"], "")
        self.assertEqual(rows[3]["front_time_ms"], "")
        self.assertEqual(bundle.tracks[0].label_for("front"), bundle.tracks[0].label_for("rear"))
        self.assertEqual(bundle.tracks[1].label_for("front"), "Trước #19")

    def test_rejects_unsupported_schema(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / "manifest.json").write_text(json.dumps({"schema_version": 2}), encoding="utf-8")
            with self.assertRaisesRegex(DataError, "Phiên bản"):
                read_bundle(folder)
