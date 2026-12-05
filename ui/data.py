"""Read the UI/AI result contract and write the user-facing CSV."""

from bisect import bisect_right
import csv
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile


SIDES = ("front", "rear")
SIDE_NAMES = {"front": "Mặt trước", "rear": "Mặt sau"}
STATUSES = {
    "matched": "Đã ghép",
    "front_only": "Chỉ mặt trước",
    "rear_only": "Chỉ mặt sau",
    "needs_review": "Cần kiểm tra",
}
VEHICLE_TYPES = {
    "car": "Ô tô", "truck": "Xe tải", "bus": "Xe buýt",
    "motorbike": "Xe máy", "motorcycle": "Xe máy", "license_plate": "Biển số",
}
CSV_FIELDS = (
    "pair_id", "vehicle_id", "vehicle_type", "front_track_id", "rear_track_id",
    "front_time_ms", "rear_time_ms", "status",
)


class DataError(ValueError):
    """Input that cannot be displayed without misleading the user."""


def format_time(ms: int | None, milliseconds: bool = True) -> str:
    if ms is None:
        return "—"
    sign = "−" if ms < 0 else ""
    seconds, fraction = divmod(abs(ms), 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    prefix = f"{hours:02}:" if hours else ""
    suffix = f".{fraction:03}" if milliseconds else ""
    return f"{sign}{prefix}{minutes:02}:{seconds:02}{suffix}"


@dataclass(frozen=True)
class Clip:
    path: Path
    offset_ms: int | None
    duration_ms: int = 0
    fps: float | None = None
    pts_origin_us: int = 0


@dataclass(frozen=True)
class Pair:
    pair_id: str
    clips: dict[str, Clip]


@dataclass(frozen=True)
class Candidate:
    pair_id: str
    paths: dict[str, Path]

    def to_pair(self) -> Pair:
        missing = [SIDE_NAMES[side] for side in SIDES if side not in self.paths]
        if missing:
            raise DataError("Thiếu video " + ", ".join(missing) + ".")
        return Pair(self.pair_id, {
            side: Clip(self.paths[side], 0 if side == "front" else None) for side in SIDES
        })


def find_pairs(folder: Path) -> list[Candidate]:
    by_number: dict[int, dict[str, Path]] = {}
    for path in folder.iterdir():
        key = re.fullmatch(r"(truoc|sau)(\d+)\.mp4", path.name, re.IGNORECASE)
        if not key or not path.is_file():
            continue
        number = int(key[2])
        side = "front" if key[1].lower() == "truoc" else "rear"
        paths = by_number.setdefault(number, {})
        if side in paths:
            raise DataError(f"Nhiều tệp cho {SIDE_NAMES[side]} của cặp {number}. Hãy chọn hai video thủ công.")
        paths[side] = path.resolve()
    return [Candidate(f"P{number:02}", by_number[number]) for number in sorted(by_number)]


@dataclass(frozen=True)
class Observation:
    track_id: str
    t_ms: int


@dataclass(frozen=True)
class Track:
    vehicle_id: str | None
    vehicle_type: str
    status: str
    observations: dict[str, Observation | None]

    @property
    def type_label(self) -> str:
        return VEHICLE_TYPES.get(self.vehicle_type, self.vehicle_type)

    def label_for(self, side: str) -> str:
        if self.status == "matched" and self.vehicle_id:
            return self.vehicle_id
        observation = self.observations[side]
        return f"{'Trước' if side == 'front' else 'Sau'} #{observation.track_id}" if observation else "—"

    @property
    def table_label(self) -> str:
        if self.status == "matched" and self.vehicle_id:
            return self.vehicle_id
        return " / ".join(self.label_for(side) for side in SIDES if self.observations[side])


@dataclass(frozen=True)
class Box:
    track_id: str
    xywh: tuple[float, float, float, float]


@dataclass(frozen=True)
class FrameIndex:
    times_ms: tuple[int, ...] = ()
    frames: tuple[tuple[Box, ...], ...] = ()
    hold_ms: int = 100
    frame_numbers: tuple[int | None, ...] = ()

    def _lookup(self, t_ms: int) -> int | None:
        # Allow a millisecond of rounding difference between video decoders.
        index = bisect_right(self.times_ms, t_ms + 1) - 1
        if index < 0 or t_ms - self.times_ms[index] > self.hold_ms:
            return None
        return index

    def at(self, t_ms: int) -> tuple[Box, ...]:
        index = self._lookup(t_ms)
        return self.frames[index] if index is not None else ()

    def frame_number_at(self, t_ms: int) -> int | None:
        index = self._lookup(t_ms)
        if index is not None and self.frame_numbers and abs(t_ms - self.times_ms[index]) <= 1:
            return self.frame_numbers[index]
        return None


@dataclass(frozen=True)
class Bundle:
    folder: Path
    pair: Pair
    tracks: tuple[Track, ...]
    frames: dict[str, FrameIndex]
    is_sample: bool = False

    def tracks_by_side(self, side: str) -> dict[str, Track]:
        return {
            obs.track_id: track for track in self.tracks if (obs := track.observations[side])
        }


def _object(value, name: str) -> dict:
    if not isinstance(value, dict):
        raise DataError(f"{name} phải là một đối tượng JSON.")
    return value


def _text(value, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise DataError(f"{name} phải là chuỗi khác rỗng.")
    return value.strip()


def _integer(value, name: str, minimum: int | None = None) -> int:
    if type(value) is not int or (minimum is not None and value < minimum):
        raise DataError(f"{name} có giá trị số nguyên không hợp lệ.")
    return value


def _identifier(value, name: str) -> str:
    if type(value) is int and value >= 0:
        return str(value)
    return _text(value, name)


def _observation(value, name: str) -> Observation | None:
    if value is None:
        return None
    row = _object(value, name)
    return Observation(_identifier(row.get("track_id"), f"{name}.track_id"),
                       _integer(row.get("t_ms"), f"{name}.t_ms", 0))


def _tracks(value) -> tuple[Track, ...]:
    if not isinstance(value, list):
        raise DataError("tracks.json phải chứa một danh sách.")
    tracks = []
    identifiers = {side: set() for side in SIDES}
    vehicle_ids = set()
    for number, raw in enumerate(value, 1):
        name = f"tracks.json, dòng dữ liệu {number}"
        row = _object(raw, name)
        status = _text(row.get("status"), f"{name}.status")
        if status not in STATUSES:
            raise DataError(f"{name}: trạng thái {status} chưa được hỗ trợ.")
        vehicle_id = row.get("vehicle_id")
        if vehicle_id is not None:
            vehicle_id = _identifier(vehicle_id, f"{name}.vehicle_id")
        observations = {side: _observation(row.get(side), f"{name}.{side}") for side in SIDES}
        present = {side for side in SIDES if observations[side] is not None}
        if not present or (status == "matched" and (len(present) != 2 or not vehicle_id)):
            raise DataError(f"{name}: thiếu ID chung hoặc mốc quan sát bắt buộc.")
        if status in ("front_only", "rear_only") and present != {status.removesuffix("_only")}:
            raise DataError(f"{name}: góc quan sát không khớp trạng thái {status}.")
        if status == "matched":
            if vehicle_id in vehicle_ids:
                raise DataError(f"{name}: trùng ID xe {vehicle_id}.")
            vehicle_ids.add(vehicle_id)
        for side, obs in observations.items():
            if obs is None:
                continue
            if obs.track_id in identifiers[side]:
                raise DataError(f"{name}: trùng track {obs.track_id} ở {SIDE_NAMES[side]}.")
            identifiers[side].add(obs.track_id)
        tracks.append(Track(vehicle_id, _text(row.get("vehicle_type"), f"{name}.vehicle_type"),
                            status, observations))
    return tuple(tracks)


def _boxes(value, name: str) -> tuple[Box, ...]:
    if not isinstance(value, list):
        raise DataError(f"{name}: boxes phải là danh sách.")
    boxes = []
    seen = set()
    for raw in value:
        row = _object(raw, name)
        track_id = _identifier(row.get("track_id"), f"{name}.track_id")
        coordinates = row.get("xywh")
        if not isinstance(coordinates, list) or len(coordinates) != 4 or not all(
            type(coordinate) in (float, int) and 0 <= coordinate <= 1 for coordinate in coordinates
        ):
            raise DataError(f"{name}: khung phải có bốn tọa độ trong khoảng 0 đến 1.")
        x, y, width, height = coordinates
        if not width or not height or x + width > 1.000001 or y + height > 1.000001:
            raise DataError(f"{name}: khung bao vượt vùng ảnh hoặc có kích thước bằng 0.")
        if track_id in seen:
            raise DataError(f"{name}: trùng track {track_id} trong một frame.")
        seen.add(track_id)
        boxes.append(Box(track_id, (x, y, width, height)))
    return tuple(boxes)


def _read_frames(path: Path, hold_ms: int) -> FrameIndex:
    times = []
    frames = []
    numbers = []
    with path.open(encoding="utf-8-sig") as source:
        for number, line in enumerate(source, 1):
            if not line.strip():
                continue
            name = f"{path.name}, dòng {number}"
            try:
                row = _object(json.loads(line), name)
            except json.JSONDecodeError as error:
                raise DataError(f"{name}: JSON không hợp lệ.") from error
            t_ms = _integer(row.get("t_ms"), f"{name}.t_ms", 0)
            if times and times[-1] >= t_ms:
                raise DataError(f"{name}: các mốc thời gian phải tăng dần.")
            times.append(t_ms)
            frames.append(_boxes(row.get("boxes"), name))
            number = row.get("frame_index")
            numbers.append(_integer(number, f"{name}.frame_index", 0) if number is not None else None)
    return FrameIndex(tuple(times), tuple(frames), hold_ms, tuple(numbers))


def _read_json(path: Path):
    try:
        with path.open(encoding="utf-8-sig") as source:
            return json.load(source)
    except json.JSONDecodeError as error:
        raise DataError(f"{path.name}: JSON không hợp lệ ở dòng {error.lineno}.") from error


def _clip(folder: Path, row, side: str) -> Clip:
    row = _object(row, side)
    path = Path(_text(row.get("media_path"), f"{side}.media_path"))
    offset = row.get("offset_ms", 0 if side == "front" else None)
    if offset is not None:
        _integer(offset, f"{side}.offset_ms")
    if side == "front" and offset != 0:
        raise DataError("offset_ms của mặt trước phải bằng 0.")
    fps = row.get("fps")
    if fps is not None and (type(fps) not in (int, float) or not math.isfinite(fps) or fps <= 0):
        raise DataError(f"{side}.fps không hợp lệ.")
    return Clip((folder / path).resolve(), offset,
                _integer(row.get("duration_ms", 0), f"{side}.duration_ms", 0), fps,
                _integer(row.get("pts_origin_us", 0), f"{side}.pts_origin_us"))


def read_bundle(folder: Path) -> Bundle:
    folder = folder.resolve()
    try:
        manifest = _object(_read_json(folder / "manifest.json"), "manifest.json")
        if type(manifest.get("schema_version")) is not int or manifest["schema_version"] != 1:
            raise DataError("Phiên bản kết quả không được hỗ trợ. App cần schema_version bằng 1.")
        clips = {side: _clip(folder, manifest.get(side), side) for side in SIDES}
        pair = Pair(_text(manifest.get("pair_id"), "pair_id"), clips)
        hold_ms = _integer(manifest.get("box_hold_ms", 100), "box_hold_ms", 0)
        tracks = _tracks(_read_json(folder / "tracks.json"))
        frames = {side: _read_frames(folder / f"{side}_boxes.jsonl", hold_ms) for side in SIDES}
    except OSError as error:
        raise DataError(f"Không đọc được {Path(error.filename or folder).name}: {error.strerror}.") from error
    except (UnicodeError, OverflowError) as error:
        raise DataError("Tệp kết quả có nội dung hoặc mã hóa không hợp lệ.") from error
    return Bundle(folder, pair, tracks, frames, manifest.get("sample") is True)


def export_csv(bundle: Bundle, destination: Path) -> int:
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8-sig", newline="", delete=False,
                                dir=destination.parent, suffix=".csv.tmp") as output:
            temporary = Path(output.name)
            writer = csv.writer(output)
            writer.writerow(CSV_FIELDS)
            for track in bundle.tracks:
                front, rear = (track.observations[side] for side in SIDES)
                writer.writerow((
                    bundle.pair.pair_id, track.vehicle_id, track.vehicle_type,
                    front.track_id if front else None, rear.track_id if rear else None,
                    front.t_ms if front else None, rear.t_ms if rear else None, track.status,
                ))
        os.replace(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return len(bundle.tracks)
