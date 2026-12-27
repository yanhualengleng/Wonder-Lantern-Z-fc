# SPDX-License-Identifier: LicenseRef-Wonder-Lantern-Community
# Copyright (c) 2026 Parker and contributors
"""Pure geometry and hysteresis for the composition guide overlay."""
from dataclasses import dataclass
from enum import Enum

FRAME_WIDTH = 720
FRAME_HEIGHT = 480
MAX_TABLE_FACES = 8
MAX_COPIED_FACES = 4
SNAPSHOT_MAX_AGE_MS = 300
GEOMETRY_INTERVAL_MS = 67
ENTER_DEVIATION = 0.05
ALIGN_DEVIATION = 0.03
NO_FACE_CONFIRMATIONS = 2
X_MUL, X_ADD = 447, 15
Y_MUL, Y_ADD = 413, 33
FACE_HALF_MUL, FACE_HALF_ADD, EYE_HALF = 182, 9, 8


class SnapshotStatus(Enum):
    UNAVAILABLE = "unavailable"
    NO_FACE = "no_face"
    VALID = "valid"


@dataclass(frozen=True)
class Face:
    center_x: float
    center_y: float
    half_width: float
    eye_points: bool = False


@dataclass(frozen=True)
class Snapshot:
    status: SnapshotStatus
    faces: tuple[Face, ...]
    face_count: int
    multiple: bool


def classify_snapshot(count, faces=()):
    """Classify a sampled table count, retaining at most four supplied faces."""
    count = int(count)
    copied = tuple(faces[:MAX_COPIED_FACES])
    if count < 0 or count > MAX_TABLE_FACES:
        return Snapshot(SnapshotStatus.UNAVAILABLE, (), min(max(count, 0), MAX_COPIED_FACES), False)
    if count == 0:
        return Snapshot(SnapshotStatus.NO_FACE, (), 0, False)
    return Snapshot(SnapshotStatus.VALID, copied, min(count, MAX_COPIED_FACES), count > 1)


def map_face(raw_x, raw_y, raw_scale=0, eye_points=False):
    """Map a tracking entry using the tracking3d/boxes fixed-point mapping."""
    x = (int(raw_x) * X_MUL >> 8) + X_ADD
    y = (int(raw_y) * Y_MUL >> 8) + Y_ADD
    half = EYE_HALF if eye_points else ((int(raw_scale) * FACE_HALF_MUL) >> 8) + FACE_HALF_ADD
    return Face(x, y, half, bool(eye_points))


def face_geometry(face):
    """Return thirds intersection, normalized composition metrics, and direction."""
    thirds_x = (FRAME_WIDTH / 3, FRAME_WIDTH * 2 / 3)
    thirds_y = (FRAME_HEIGHT / 3, FRAME_HEIGHT * 2 / 3)
    target_x = min(thirds_x, key=lambda x: abs(face.center_x - x))
    target_y = min(thirds_y, key=lambda y: abs(face.center_y - y))
    dx = (face.center_x - target_x) / FRAME_WIDTH
    dy = (face.center_y - target_y) / FRAME_HEIGHT
    width = 2 * face.half_width
    height = width
    top = face.center_y - face.half_width
    area = width * height / (FRAME_WIDTH * FRAME_HEIGHT)
    return {
        "target": (target_x, target_y), "center_offset": (dx, dy),
        "headroom": top / FRAME_HEIGHT, "area_ratio": area,
        "direction": ("left" if dx > ENTER_DEVIATION else "right" if dx < -ENTER_DEVIATION else "",
                      "up" if dy > ENTER_DEVIATION else "down" if dy < -ENTER_DEVIATION else ""),
        "bounds": (face.center_x - face.half_width, top,
                   face.center_x + face.half_width, face.center_y + face.half_width),
    }


class GuideState:
    """Hysteretic alignment state with stale and repeated-empty protection."""
    def __init__(self):
        self.aligned = True
        self.no_face_count = 0
        self.last_valid_ms = None
        self.geometry = None

    def update(self, snapshot, now_ms, geometry=None):
        if snapshot.status is SnapshotStatus.NO_FACE:
            self.no_face_count += 1
            if self.no_face_count >= NO_FACE_CONFIRMATIONS:
                self.geometry = None
                return None
            return self.geometry
        if snapshot.status is SnapshotStatus.UNAVAILABLE:
            self.no_face_count = 0
            return self.geometry if self._fresh(now_ms) else self._expire()
        self.no_face_count = 0
        self.last_valid_ms = int(now_ms)
        if snapshot.multiple:
            self.geometry = None
            return None
        if geometry is not None:
            self.geometry = geometry
            dx, dy = geometry["center_offset"]
            deviation = max(abs(dx), abs(dy))
            if self.aligned and deviation > ENTER_DEVIATION:
                self.aligned = False
            elif not self.aligned and deviation < ALIGN_DEVIATION:
                self.aligned = True
        return self.geometry

    def _fresh(self, now_ms):
        return self.last_valid_ms is not None and int(now_ms) - self.last_valid_ms <= SNAPSHOT_MAX_AGE_MS

    def _expire(self):
        self.geometry = None
        return None
