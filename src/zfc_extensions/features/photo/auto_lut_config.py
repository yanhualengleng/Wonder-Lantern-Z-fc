# SPDX-License-Identifier: LicenseRef-Wonder-Lantern-Community
# Copyright (c) 2026 Parker and contributors
"""Validated configuration for automatic photo LUT selection.

The byte representation is one record in the shared ``WLCF`` container from
``host.config``. Its four little-endian uint32 payload words are mode (0=off,
+1=recommend, 2=auto), five 5-bit scene slots in enum order, and two reserved
zero words. ``to_bytes`` and ``from_bytes`` use the shared container and its
record checksum, so the camera config-store implementation can read the data.
"""

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Mapping

from ...host.config import pack_config, unpack_config
from .auto_lut_rules import Config as RulesConfig
from .auto_lut_rules import Scene

TAG = 0x31554157  # WAU1
_MODES = ("off", "recommend", "auto")
_DEFAULT_SCENE_SLOTS = {
    Scene.PORTRAIT: 1,
    Scene.CONTRAST: 2,
    Scene.DARK: 3,
    Scene.WIDE: 4,
    Scene.GENERAL: 5,
}
_SCENES = tuple(Scene)
_SCENE_MASK = (1 << 5) - 1


def _validate_mode(mode: object) -> None:
    if type(mode) is not str or mode not in _MODES:
        raise ValueError("mode must be off, recommend, or auto")


def _validate_slots(scene_slots: object) -> dict[Scene, int]:
    if not isinstance(scene_slots, Mapping):
        raise ValueError("scene_slots must be a mapping")
    slots = dict(scene_slots)
    if len(slots) != len(_SCENES) or set(slots) != set(_SCENES):
        raise ValueError("scene_slots must contain each Scene exactly once")
    for scene, slot in slots.items():
        if type(scene) is not Scene:
            raise ValueError("scene keys must be Scene values")
        if type(slot) is not int or not 0 <= slot <= 16:
            raise ValueError("scene slots must be integers in 0..16")
    return slots


@dataclass(frozen=True)
class AutoLutConfig:
    mode: str = "off"
    scene_slots: Mapping[Scene, int] = field(default_factory=lambda: dict(_DEFAULT_SCENE_SLOTS))

    def __post_init__(self) -> None:
        _validate_mode(self.mode)
        object.__setattr__(self, "scene_slots", MappingProxyType(_validate_slots(self.scene_slots)))

    def to_dict(self) -> dict[str, object]:
        return {"mode": self.mode, "scene_slots": {scene.value: self.scene_slots[scene] for scene in _SCENES}}

    @classmethod
    def from_dict(cls, value: object) -> "AutoLutConfig":
        if not isinstance(value, dict) or set(value) != {"mode", "scene_slots"}:
            raise ValueError("configuration dictionary must contain exactly mode and scene_slots")
        _validate_mode(value["mode"])
        raw_slots = value["scene_slots"]
        if not isinstance(raw_slots, dict):
            raise ValueError("scene_slots must be a dictionary")
        by_name = {scene.value: scene for scene in _SCENES}
        if len(raw_slots) != len(_SCENES) or set(raw_slots) != set(by_name):
            raise ValueError("scene_slots must contain all five scene names")
        return cls(value["mode"], {by_name[name]: slot for name, slot in raw_slots.items()})

    def to_bytes(self) -> bytes:
        mode = _MODES.index(self.mode)
        packed_slots = sum(self.scene_slots[scene] << (5 * index)
                           for index, scene in enumerate(_SCENES))
        return pack_config({TAG: (mode, packed_slots, 0, 0)})

    @classmethod
    def from_bytes(cls, data: object) -> "AutoLutConfig":
        if type(data) is not bytes:
            raise ValueError("serialized configuration must be bytes")
        records = unpack_config(data)
        if set(records) != {TAG}:
            raise ValueError("config container must contain exactly the auto LUT record")
        mode, packed_slots, reserved_a, reserved_b = records[TAG]
        if mode >= len(_MODES) or reserved_a != 0 or reserved_b != 0 or packed_slots >> 25:
            raise ValueError("invalid auto LUT record")
        slots = {scene: (packed_slots >> (5 * index)) & _SCENE_MASK
                 for index, scene in enumerate(_SCENES)}
        try:
            return cls(_MODES[mode], slots)
        except ValueError as exc:
            raise ValueError("invalid auto LUT record") from exc

    def to_rules_config(
        self,
        available_slots: frozenset[int] = frozenset(),
        *,
        use_histogram: bool = False,
        use_focal_length: bool = False,
    ) -> RulesConfig:
        return RulesConfig(
            mode=self.mode,
            available_slots=available_slots,
            scene_slots=self.scene_slots,
            use_histogram=use_histogram,
            use_focal_length=use_focal_length,
        )

    @classmethod
    def from_rules_config(cls, config: RulesConfig) -> "AutoLutConfig":
        if not isinstance(config, RulesConfig):
            raise ValueError("config must be an auto_lut_rules.Config")
        return cls(config.mode, config.scene_slots)
