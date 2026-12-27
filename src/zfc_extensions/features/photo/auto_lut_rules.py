# SPDX-License-Identifier: LicenseRef-Wonder-Lantern-Community
# Copyright (c) 2026 Parker and contributors
"""照片 LUT 规则回放。只使用调用方提供的毫秒时间和已验证的槽位。"""

from dataclasses import dataclass, field
from enum import StrEnum
from math import isfinite
from types import MappingProxyType
from typing import Literal, Mapping

Mode = Literal["off", "recommend", "auto"]


class Scene(StrEnum):
    PORTRAIT = "人像"
    CONTRAST = "高反差"
    DARK = "暗调"
    WIDE = "广角"
    GENERAL = "通用"


def check_slot(slot: int, minimum: int = 0) -> None:
    if type(slot) is not int or not minimum <= slot <= 16:
        raise ValueError(f"槽号须为 {minimum}..16 的整数")


def check_mode(mode: Mode) -> None:
    if mode not in ("off", "recommend", "auto"):
        raise ValueError("模式须为 off、recommend 或 auto")


@dataclass(frozen=True)
class Config:
    mode: Mode = "off"
    available_slots: frozenset[int] = frozenset()
    scene_slots: Mapping[Scene, int] = field(default_factory=lambda: {
        Scene.PORTRAIT: 1, Scene.CONTRAST: 2, Scene.DARK: 3,
        Scene.WIDE: 4, Scene.GENERAL: 5,
    })
    use_histogram: bool = False
    use_focal_length: bool = False

    def __post_init__(self) -> None:
        check_mode(self.mode)
        slots = dict(self.scene_slots)
        if set(slots) != set(Scene):
            raise ValueError("映射须包含全部五个场景")
        for slot in slots.values():
            check_slot(slot)
        for slot in self.available_slots:
            check_slot(slot, 1)
        # 固定本次回放的配置，避免外部容器被修改影响结果。
        object.__setattr__(self, "scene_slots", MappingProxyType(slots))
        object.__setattr__(self, "available_slots", frozenset(self.available_slots))


@dataclass(frozen=True)
class Observation:
    timestamp_ms: int
    sequence: int
    people_mode: bool | None = None
    face_count: int | None = None
    dark_ratio: float | None = None
    bright_ratio: float | None = None
    focal_mm: float | None = None
    menu: bool = False
    playback: bool = False
    af_active: bool = False
    exposing: bool = False
    burst: bool = False
    encoding_busy: bool = False
    manual: int | Literal["strength"] | None = None

    def __post_init__(self) -> None:
        for n in (self.timestamp_ms, self.sequence):
            if type(n) is not int or n < 0:
                raise ValueError("时间和序号须为非负整数")
        if self.people_mode is not None and type(self.people_mode) is not bool:
            raise ValueError("人物模式须为布尔值或 None")
        if self.face_count is not None and (
            type(self.face_count) is not int or self.face_count < 0
        ):
            raise ValueError("已知脸数须为非负整数")
        for r in (self.dark_ratio, self.bright_ratio):
            if r is not None and not 0 <= r <= 1:
                raise ValueError("直方图占比须在 0..1 内")
        if self.focal_mm is not None and (
            not isfinite(self.focal_mm) or self.focal_mm < 0
        ):
            raise ValueError("焦距须为非负有限值")
        if self.manual is not None and self.manual != "strength":
            check_slot(self.manual)

    @property
    def frozen(self) -> bool:
        return any((
            self.menu, self.playback, self.af_active,
            self.exposing, self.burst, self.encoding_busy,
        ))


@dataclass(frozen=True)
class Output:
    scene: Scene  # 最近已确认的场景
    candidate_slot: int | None  # None 表示无候选，0 表示 OFF
    active_slot: int
    switched: bool
    reasons: list[str]


@dataclass
class _Streak:
    count: int = 0
    start: int = 0

    def add(self, now: int) -> None:
        if self.count == 0:
            self.start = now
        self.count += 1

    def ready(self, now: int, count: int, span: int) -> bool:
        return self.count >= count and now - self.start >= span


class SceneLutRules:
    def __init__(self, config: Config, initial_slot: int = 0) -> None:
        check_slot(initial_slot)
        if initial_slot and initial_slot not in config.available_slots:
            raise ValueError("初始槽须已验证或为 OFF")
        self.config = config
        self._scene = Scene.GENERAL
        self._active = initial_slot
        self._time = self._seq = -1
        self._last_auto: int | None = None
        self._manual: int | None = None
        self.set_mode(config.mode)

    @property
    def mode(self) -> Mode:
        return self._mode

    def set_mode(self, mode: Mode) -> None:
        check_mode(mode)
        self._mode = mode
        self._clear()

    def _clear(self) -> None:
        self._candidate: Scene | None = None
        self._slot: int | None = None
        self._last_sample: int | None = None
        self._same = _Streak()
        self._away = _Streak()

    def _resolve(self, slot: int, reasons: list[str]) -> int:
        if slot == 0:
            reasons.append("明确指定 OFF")
            return 0
        if slot in self.config.available_slots:
            return slot

        fallback = self.config.scene_slots[Scene.GENERAL]
        if fallback in self.config.available_slots:
            reasons.append(f"{slot:02d} 不可用，回退 {fallback:02d}")
            return fallback

        reasons.append(f"{slot:02d} 不可用，通用槽不可用或关闭，回退 OFF")
        return 0

    def _classify(self, o: Observation) -> Scene | None:
        # 仅检查当前优先级需要的信号。未知脸数不能充当零脸。
        if o.people_mode is None or o.face_count is None:
            return None

        if o.face_count > 0:
            return Scene.PORTRAIT if o.people_mode else Scene.GENERAL

        if self.config.use_histogram:
            d, h = o.dark_ratio, o.bright_ratio
            if d is None or h is None:
                return None

            thresholds = (
                (0.22, 0.12)
                if self._scene == Scene.CONTRAST
                else (0.30, 0.20)
            )
            if d >= thresholds[0] and h >= thresholds[1]:
                return Scene.CONTRAST

            if d >= (0.45 if self._scene == Scene.DARK else 0.60):
                return Scene.DARK

        if self.config.use_focal_length:
            if not o.focal_mm:
                return None
            if o.focal_mm <= (28 if self._scene == Scene.WIDE else 24):
                return Scene.WIDE

        return Scene.GENERAL

    def feed(self, obs: Observation) -> Output:
        now = obs.timestamp_ms
        if now < self._time:
            raise ValueError("时间戳不得倒退")

        self._time = now
        fresh = obs.sequence > self._seq
        self._seq = max(self._seq, obs.sequence)
        before = self._active
        reasons: list[str] = []

        def result(reason: str) -> Output:
            reasons.append(reason)
            return Output(
                self._scene, self._slot, self._active,
                before != self._active, reasons,
            )

        # 手动与冻结事件不受采样序号限制。
        # 冻结期间保留最新手动选槽。
        if obs.manual is not None:
            self.set_mode("off")
            if obs.manual == "strength":
                reasons.append("手动调强度，取消自动选择")
            else:
                self._manual = obs.manual
                reasons.append("手动选槽，取消自动选择")

        if obs.frozen:
            self._clear()
            return result("冻结生效槽，丢弃候选")

        if self._manual is not None:
            self._active = self._resolve(self._manual, reasons)
            self._manual = None
            return result(f"手动生效槽 {self._active:02d}")

        if self.mode == "off":
            return result("自动选择已关闭")

        if self._last_sample is not None and now - self._last_sample > 500:
            self._clear()
            reasons.append("采样超时，清除候选")

        if not fresh:
            return result("重复或过期序号，不累计")

        scene = self._classify(obs)
        if scene is None:
            self._clear()
            return result("关键信号未知，清空连续计数并保持生效槽")

        if self._last_sample is not None and now - self._last_sample < 200:
            return result("未到采样间隔，不累计")

        self._last_sample = now

        # 分别统计相同场景与有效非人像。
        # 避免不同场景因同槽合并票数。
        if scene != self._candidate:
            self._candidate = scene
            self._same = _Streak()

        self._same.add(now)

        if self._scene == Scene.PORTRAIT and scene != Scene.PORTRAIT:
            self._away.add(now)
        else:
            self._away = _Streak()

        reasons.append(f"候选场景为{scene.value}")
        slot = self._resolve(self.config.scene_slots[scene], reasons)
        self._slot = slot

        if not self._same.ready(now, 3, 400):
            return result("等待同一场景连续 3 次且跨越 400 ms")

        if self._away.count and not self._away.ready(now, 5, 800):
            return result("离开人像需连续 5 次有效非人像且跨越 800 ms")

        # 确认场景与实际应用分开。
        # 冷却到期仍须有新的有效样本。
        self._scene = scene

        if self.mode == "recommend":
            return result(f"仅推荐槽 {slot:02d}，不改变生效槽")

        if slot == self._active:
            return result("同槽，不重复应用")

        if self._last_auto is not None and now - self._last_auto < 3000:
            return result("自动切换冷却中")

        self._active = slot
        self._last_auto = now
        return result(f"自动应用槽 {slot:02d}")
