# SPDX-License-Identifier: LicenseRef-Wonder-Lantern-Community
# Copyright (c) 2026 Parker and contributors
"""Pure logic for the night-focus experiment (no camera addresses except DIST).

Three independent display-layer toggles packed into one settings word:
bit0 red-light overlay, bit1 starlight-view indicator, bit2 focus-jump alert.
The assembly in night_focus_ui.py mirrors JumpDetector exactly; keep the
constants here as the single source for both.
"""

BIT_RED, BIT_STARLIGHT, BIT_JUMP = 1, 2, 4
CONFIG_MASK = BIT_RED | BIT_STARLIGHT | BIT_JUMP
DEFAULT = 0

# Overlay palette (ARGB). Red mode recolours only this feature's own overlay
# elements; stock menus and other features' overlays keep their colours.
COLOUR_RED = 0xFFCC0000
COLOUR_RED_BRIGHT = 0xFFFF3030
COLOUR_AMBER = 0xFFFFAA00

# Per-frame rectangle budget (small rects only, drawn in the OSD callback).
RED_RECTS = 8         # four corner brackets, two rects each
STARLIGHT_RECTS = 3   # gain-step bars
JUMP_RECTS = 5        # hollow frame (4) + centre dot
MAX_RECTS_PER_FRAME = RED_RECTS + STARLIGHT_RECTS + JUMP_RECTS

# Starlight view is a display-layer simulation only: it never touches the
# exposure path. The gain curve documents the intended +2 EV preview lift
# for a future true-gain hook; today only the step indicator is drawn.
STARLIGHT_EV = 2
STARLIGHT_BAR_HEIGHTS = (8, 16, 24)


def clamp_config(value):
    """Clamp a persisted settings word to the three known toggle bits."""
    return int(value) & CONFIG_MASK


def pack(red=False, starlight=False, jump=False):
    return ((BIT_RED if red else 0) | (BIT_STARLIGHT if starlight else 0)
            | (BIT_JUMP if jump else 0))


def unpack(value):
    value = clamp_config(value)
    return dict(red=bool(value & BIT_RED), starlight=bool(value & BIT_STARLIGHT),
                jump=bool(value & BIT_JUMP))


def starlight_gain(luma):
    """Simulated +2 EV preview lift for one 0..255 luma sample (soft shoulder)."""
    x = min(255, max(0, int(luma))) / 255.0
    return round(255.0 * (1.0 - (1.0 - x) ** (2 ** STARLIGHT_EV)))


# Focus-jump detector. Input is the lens focus-distance code read from
# 0xC2502A70 (u16, Nikon code x 256; metres = 0.01 * 10**(v / 10240), see
# modules/focus_lock/focus_lock.c). A jump of THRESHOLD code units is about
# a 12% distance change. Read-only: nothing here writes AF or lens state.
DIST_ADDR = 0xC2502A70
SAMPLE_INTERVAL_MS = 100     # <= 10 Hz sampling
JUMP_THRESHOLD = 512
SETTLE_BAND = 128
SETTLE_SAMPLES = 2
ALERT_MS = 1500


class JumpDetector:
    """Alert on a sudden distance jump; revoke once settled or timed out."""

    def __init__(self):
        self.baseline = 0        # 0 = no valid baseline yet
        self.last_d = 0
        self.alert = False
        self.alert_until = 0
        self.stable = 0

    def sample(self, now_ms, distance):
        """Feed one sample; return True while the alert should be shown."""
        d = int(distance) & 0xFFFF
        if d == 0:               # lens reports no distance: reset, no alert
            self.baseline = self.last_d = self.stable = 0
            self.alert = False
            return False
        if self.baseline == 0:
            self.baseline = self.last_d = d
            return False
        if not self.alert:
            if abs(d - self.baseline) > JUMP_THRESHOLD:
                self.alert = True
                self.alert_until = now_ms + ALERT_MS
                self.stable = 0
            else:
                self.baseline = d    # track slow drift / normal AF-C motion
            self.last_d = d
            return self.alert
        # Alerting: revoke on timeout, or after SETTLE_SAMPLES calm samples.
        if now_ms >= self.alert_until:
            self.alert = False
            self.baseline = self.last_d = d
            self.stable = 0
            return False
        self.stable = self.stable + 1 if abs(d - self.last_d) <= SETTLE_BAND else 0
        self.last_d = d
        if self.stable >= SETTLE_SAMPLES:
            self.alert = False
            self.baseline = d
            self.stable = 0
        return self.alert
