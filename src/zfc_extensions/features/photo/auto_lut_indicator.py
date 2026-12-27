# SPDX-License-Identifier: LicenseRef-Wonder-Lantern-Community
# Copyright (c) 2026 Parker and contributors
"""Pure Auto LUT indicator and key semantics for the photo UI.

Assembly integration should put Quick off on row 7 as the one-key disable action.
The mode row cycles off -> recommend -> auto -> off when pressed.
"""
from typing import NamedTuple


class IndicatorState(NamedTuple):
    visible: bool
    color: int
    label: str


def indicator_state(mode, scene=None):
    mode = str(mode).lower()
    if mode == "off":
        return IndicatorState(False, 0, "")
    if mode == "recommend":
        label, color = "AUTO LUT: RECOMMEND", 0xFFFFCC00
    elif mode == "auto":
        label, color = "AUTO LUT: AUTO", 0xFF00CC66
    else:
        return IndicatorState(False, 0, "")
    if scene is not None:
        label += " / " + str(scene)
    return IndicatorState(True, color, label)


def quick_off(mode):
    """Quick off is idempotent and disables every active mode."""
    return "off"


def next_mode_on_press(mode):
    """Cycle mode row presses through off, recommend, auto, then off."""
    order = ("off", "recommend", "auto")
    mode = str(mode).lower()
    return order[(order.index(mode) + 1) % len(order)] if mode in order else "recommend"
