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
DEGRADE_HOLD_MS = 750
DEGRADE_NO_FACE_CONFIRMATIONS = 2
X_MUL, X_ADD = 447, 15
Y_MUL, Y_ADD = 413, 33
FACE_HALF_MUL, FACE_HALF_ADD, EYE_HALF = 182, 9, 8


class TargetMode(Enum):
    THIRDS = "thirds"
    CENTER = "center"
    GOLDEN = "golden"
    FOLLOW = "follow"


def _target_mode(mode):
    if isinstance(mode, TargetMode):
        return mode
    try:
        return TargetMode(mode)
    except (ValueError, TypeError):
        return TargetMode.THIRDS


def target_points(mode=TargetMode.THIRDS):
    """Return candidate composition points for a target mode."""
    mode = _target_mode(mode)
    if mode is TargetMode.CENTER:
        return ((FRAME_WIDTH / 2, FRAME_HEIGHT / 2),)
    if mode is TargetMode.GOLDEN:
        ratios = (0.382, 0.618)
    else:
        ratios = (1 / 3, 2 / 3)
    return tuple((FRAME_WIDTH * x, FRAME_HEIGHT * y) for x in ratios for y in ratios)


SENSOR_WIDTH = 5568
SENSOR_HEIGHT = 3712
MAX_AF_RECTS = 42
AF_SNAP_PIXELS = 8

def validate_af_rects(rects, count=None):
    if count is None: count = len(rects)
    try: count = int(count)
    except (TypeError, ValueError): return ()
    if not 1 <= count <= MAX_AF_RECTS or len(rects) < count: return ()
    valid = []
    for rect in tuple(rects)[:count]:
        if len(rect) != 4: return ()
        x0, y0, x1, y1 = map(int, rect)
        if not (0 <= x0 < x1 <= SENSOR_WIDTH and 0 <= y0 < y1 <= SENSOR_HEIGHT): return ()
        valid.append((x0, y0, x1, y1))
    return tuple(valid)

def af_anchor(rects, count=None):
    valid = validate_af_rects(rects, count)
    if not valid: return None
    return (sum(r[0]+r[2] for r in valid) / (2*len(valid)) * FRAME_WIDTH / SENSOR_WIDTH,
            sum(r[1]+r[3] for r in valid) / (2*len(valid)) * FRAME_HEIGHT / SENSOR_HEIGHT)

def smooth_anchor(previous, current, snap=AF_SNAP_PIXELS):
    if current is None: return previous
    if previous is None: return tuple(current)
    if abs(current[0]-previous[0]) < snap and abs(current[1]-previous[1]) < snap: return previous
    return tuple(current)

def anchor_colour(face_center, anchor_center, previous=None):
    if face_center is None or anchor_center is None: return previous or "yellow"
    distance = max(abs(face_center[0]-anchor_center[0])/FRAME_WIDTH, abs(face_center[1]-anchor_center[1])/FRAME_HEIGHT)
    if previous == "cyan" and distance <= 0.05: return "cyan"
    if previous == "yellow" and distance >= 0.03: return "yellow"
    return "cyan" if distance < 0.04 else "yellow"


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


def face_geometry(face, mode=TargetMode.THIRDS):
    """Return nearest target, normalized composition metrics, and direction."""
    target_x, target_y = min(target_points(mode), key=lambda p: (face.center_x-p[0])**2 + (face.center_y-p[1])**2)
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


class DegradeLevel(Enum):
    DYNAMIC = "dynamic"
    MULTI = "multi"
    STATIC = "static"
    HIDDEN = "hidden"


class DegradeState:
    """Overlay fallback state. Events are valid_single, valid_multi, no_face, unavailable.

    After a valid single face, temporary loss is predicted for 750 ms. Two empty
    confirmations downgrade to static immediately. Two valid singles are needed
    to restore dynamic geometry after a downgrade.
    """
    def __init__(self):
        self.level = DegradeLevel.HIDDEN
        self.last_center = None
        self.velocity = (0.0, 0.0)
        self.last_valid_ms = None
        self.no_face_count = 0
        self.recovery_count = 0

    def update(self, event, now_ms, center=None, velocity=None):
        if event not in ("valid_single", "valid_multi", "no_face", "unavailable"):
            raise ValueError("unknown degradation event")
        now_ms = int(now_ms)
        if event == "valid_single":
            if center is None:
                raise ValueError("valid_single requires center")
            if velocity is not None:
                self.velocity = tuple(velocity)
            elif self.last_center is not None and self.last_valid_ms is not None and now_ms > self.last_valid_ms:
                dt = now_ms - self.last_valid_ms
                self.velocity = ((center[0]-self.last_center[0])/dt, (center[1]-self.last_center[1])/dt)
            self.last_center = tuple(center)
            self.last_valid_ms = now_ms
            self.no_face_count = 0
            if self.level is DegradeLevel.DYNAMIC:
                self.recovery_count = 0
            else:
                self.recovery_count += 1
                if self.recovery_count >= 2:
                    self.level = DegradeLevel.DYNAMIC
                    self.recovery_count = 0
            if self.level is DegradeLevel.DYNAMIC:
                return self.level, self.last_center
            return self.level, None
        if event == "valid_multi":
            self.last_valid_ms = now_ms
            self.no_face_count = 0
            self.recovery_count = 0
            self.last_center = None
            self.level = DegradeLevel.MULTI
            return self.level, None
        self.recovery_count = 0
        if event == "no_face":
            self.no_face_count += 1
            if self.no_face_count >= DEGRADE_NO_FACE_CONFIRMATIONS:
                self.level = DegradeLevel.STATIC
                return self.level, None
            if self.level is DegradeLevel.MULTI and self.last_valid_ms is not None and now_ms - self.last_valid_ms <= DEGRADE_HOLD_MS:
                return self.level, None
        if self.last_valid_ms is not None and now_ms - self.last_valid_ms <= DEGRADE_HOLD_MS and self.last_center is not None:
            dt = max(0, now_ms - self.last_valid_ms)
            px = self.last_center[0] + self.velocity[0] * dt
            py = self.last_center[1] + self.velocity[1] * dt
            return self.level, (min(max(px, 0), FRAME_WIDTH), min(max(py, 0), FRAME_HEIGHT))
        self.level = DegradeLevel.STATIC if self.last_valid_ms is not None else DegradeLevel.HIDDEN
        return self.level, None


GUIDE_BIT = 0
TARGET_SHIFT = 1
GHOST_BIT = 3
OPACITY_SHIFT = 4
OPACITY_LEVELS = (25, 50, 75)
OPACITY_ALPHA = (0x40, 0x80, 0xC0)


def pack_guide_config(guide_on, target_mode, ghost_on, ghost_opacity_idx):
    mode = _target_mode(target_mode)
    target = (TargetMode.THIRDS, TargetMode.CENTER, TargetMode.GOLDEN, TargetMode.FOLLOW).index(mode)
    opacity = min(max(int(ghost_opacity_idx), 0), len(OPACITY_LEVELS)-1)
    return int(bool(guide_on)) | (target << TARGET_SHIFT) | (int(bool(ghost_on)) << GHOST_BIT) | (opacity << OPACITY_SHIFT)


def unpack_guide_config(value):
    """Decode config, accepting legacy 0/1 and falling back safely on invalid values."""
    try:
        value = int(value)
    except (TypeError, ValueError):
        value = -1
    if value in (0, 1):
        return {"guide_on": bool(value), "target_mode": TargetMode.THIRDS, "ghost_on": False, "ghost_opacity_idx": 0}
    if value < 0 or value > 0x3F:
        value = 0
    target = (value >> TARGET_SHIFT) & 3
    if target > 3:
        target = 0
    opacity = (value >> OPACITY_SHIFT) & 3
    if opacity > 2:
        opacity = 0
    return {"guide_on": bool(value & 1), "target_mode": (TargetMode.THIRDS, TargetMode.CENTER, TargetMode.GOLDEN, TargetMode.FOLLOW)[target],
            "ghost_on": bool(value & (1 << GHOST_BIT)), "ghost_opacity_idx": opacity}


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
