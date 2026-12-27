# SPDX-License-Identifier: LicenseRef-Wonder-Lantern-Community
# Copyright (c) 2026 Parker and contributors
"""从工作区根目录执行 python3 -m unittest discover -s analysis -v。"""

import unittest
from dataclasses import replace

from zfc_extensions.features.photo.auto_lut_rules import (
    Config, Observation, Output, Scene, SceneLutRules,
)

BASE = Config("auto", frozenset({1, 5}))
FULL = Config(
    "auto",
    frozenset(range(1, 17)),
    use_histogram=True,
    use_focal_length=True,
)
EMPTY = Observation(0, 0, True, 0)
PERSON = replace(EMPTY, face_count=1)
NORMAL = replace(EMPTY, dark_ratio=.20, bright_ratio=.20, focal_mm=35)
HIGH = replace(NORMAL, dark_ratio=.30)
DARK = replace(NORMAL, dark_ratio=.60, bright_ratio=.10)
WIDE = replace(NORMAL, focal_mm=24)


def at(t: int, o: Observation, seq: int | None = None) -> Observation:
    return replace(o, timestamp_ms=t, sequence=t if seq is None else seq)


def run_frames(
    e: SceneLutRules, o: Observation, *times: int
) -> list[Output]:
    return [e.feed(at(t, o)) for t in times]


class TestRules(unittest.TestCase):
    def setUp(self) -> None:
        self.e = SceneLutRules(BASE, 5)

    def test_document(self) -> None:
        frames = [
            at(0, PERSON),
            at(200, PERSON),
            at(400, PERSON),
            at(600, EMPTY),
            at(800, PERSON),
            at(1000, replace(PERSON, manual=0)),
            *(at(t, PERSON) for t in range(1200, 5001, 200)),
        ]
        out = [self.e.feed(f) for f in frames]
        self.assertEqual(
            [o.active_slot for o in out[:6]],
            [5, 5, 1, 1, 1, 0],
        )
        self.assertEqual(
            [f.timestamp_ms for f, o in zip(frames, out) if o.switched],
            [400, 1000],
        )
        self.assertTrue(all(
            o.active_slot == 0 and o.candidate_slot is None
            for o in out[5:]
        ))

        # 同一输入序列必须完全复现，包括中文原因。
        other = SceneLutRules(BASE, 5)
        self.assertEqual(out, [other.feed(f) for f in frames])

    def test_fallback(self) -> None:
        e = SceneLutRules(Config("auto", frozenset({5})), 5)
        out = run_frames(e, PERSON, 0, 200, 400)
        self.assertTrue(all(
            o.active_slot == 5 and not o.switched for o in out
        ))
        self.assertIn("01 不可用，回退 05", out[-1].reasons)

    def test_no_neighbor(self) -> None:
        for slots, start in [(frozenset(), 0), (frozenset({2, 6}), 2)]:
            e = SceneLutRules(Config("auto", slots), start)
            o = run_frames(e, PERSON, 0, 200, 400)[-1]
            self.assertEqual(
                (o.candidate_slot, o.active_slot, o.switched),
                (0, 0, start != 0),
            )
            self.assertIn("回退 OFF", "".join(o.reasons))

    def test_explicit_off(self) -> None:
        slots = {**BASE.scene_slots, Scene.PORTRAIT: 0}
        e = SceneLutRules(replace(BASE, scene_slots=slots), 5)
        o = run_frames(e, PERSON, 0, 200, 400)[-1]
        self.assertEqual(o.active_slot, 0)
        self.assertNotIn("回退", "".join(o.reasons))

    def test_default_off(self) -> None:
        e = SceneLutRules(Config(available_slots=BASE.available_slots), 5)
        for o in run_frames(e, PERSON, 0, 200, 400):
            self.assertEqual(
                (o.active_slot, o.candidate_slot), (5, None)
            )

    def test_recommend(self) -> None:
        self.e.set_mode("recommend")
        out = run_frames(self.e, PERSON, 0, 200, 400)
        self.assertTrue(all(
            o.active_slot == 5 and not o.switched for o in out
        ))
        self.assertEqual(
            (out[-1].scene, out[-1].candidate_slot),
            (Scene.PORTRAIT, 1),
        )

    def test_manual_override(self) -> None:
        for event, slot in [(16, 16), ("strength", 5)]:
            e = SceneLutRules(FULL, 5)
            run_frames(e, PERSON, 0, 200)

            # 即使序号重复，手动事件也必须优先。
            o = e.feed(at(400, replace(PERSON, manual=event), 200))
            self.assertEqual(
                (e.mode, o.candidate_slot, o.active_slot),
                ("off", None, slot),
            )
            self.assertEqual(
                run_frames(e, PERSON, 600, 800, 1000)[-1].active_slot,
                slot,
            )

            e.set_mode("auto")
            self.assertEqual(
                [x.active_slot for x in run_frames(e, PERSON, 1200, 1400, 1600)],
                [slot, slot, 1],
            )

    def test_manual_off_in_burst(self) -> None:
        o = self.e.feed(replace(PERSON, manual=0, burst=True))
        self.assertEqual((self.e.mode, o.active_slot), ("off", 5))
        self.assertEqual(
            self.e.feed(at(200, replace(PERSON, encoding_busy=True))).active_slot,
            5,
        )
        self.assertEqual(self.e.feed(at(400, PERSON)).active_slot, 0)

    def test_unknown_breaks_exit(self) -> None:
        e = SceneLutRules(BASE, 1)
        run_frames(e, PERSON, 0, 200, 400)
        run_frames(e, EMPTY, 600, 800, 1000, 1200)

        unknown = replace(EMPTY, face_count=None)
        for o in run_frames(e, unknown, 1400, 1600, 1800, 2000, 2200):
            self.assertEqual(
                (o.scene, o.active_slot, o.candidate_slot),
                (Scene.PORTRAIT, 1, None),
            )

        out = run_frames(e, EMPTY, 2400, 2600, 2800, 3000, 3200)
        self.assertEqual([o.active_slot for o in out], [1, 1, 1, 1, 5])

    def test_sequences(self) -> None:
        out = [
            self.e.feed(at(i * 200, PERSON, n))
            for i, n in enumerate([8, 8, 9, 7, 10])
        ]
        self.assertEqual([o.active_slot for o in out], [5, 5, 5, 5, 1])

    def test_interval(self) -> None:
        out = run_frames(self.e, PERSON, 0, 100, 150, 400, 600)
        self.assertEqual([o.active_slot for o in out], [5, 5, 5, 5, 1])

    def test_timeout(self) -> None:
        # 恰好 500 ms 仍有效，超过 500 ms 才超时。
        self.assertTrue(
            run_frames(self.e, PERSON, 0, 200, 700)[-1].switched
        )

        for repeated in (False, True):
            e = SceneLutRules(BASE, 5)
            run_frames(e, PERSON, 0, 200)
            e.feed(at(600, PERSON, 200))
            o = e.feed(at(701, PERSON, 200 if repeated else 701))
            self.assertEqual(o.candidate_slot, None if repeated else 1)
            self.assertIn("超时", "".join(o.reasons))
            self.assertFalse(e.feed(at(901, PERSON)).switched)
            self.assertEqual(e.feed(at(1101, PERSON)).switched, not repeated)

    def test_freeze(self) -> None:
        for flag in (
            "menu", "playback", "af_active",
            "exposing", "burst", "encoding_busy",
        ):
            e = SceneLutRules(BASE, 5)
            run_frames(e, PERSON, 0, 200)
            o = e.feed(at(400, replace(PERSON, **{flag: True})))
            self.assertEqual((o.candidate_slot, o.active_slot), (None, 5))

            out = run_frames(e, PERSON, 600, 800, 1000)
            self.assertEqual([x.active_slot for x in out], [5, 5, 1])

    def test_cooldown(self) -> None:
        for valid in (True, False):
            e = SceneLutRules(BASE, 5)
            run_frames(e, PERSON, 0, 200, 400)
            waiting = run_frames(e, EMPTY, *range(600, 3400, 200))
            self.assertTrue(all(
                o.active_slot == 1 and not o.switched for o in waiting
            ))

            # 冷却结束也不能根据旧序号或失效候选触发。
            self.assertFalse(e.feed(at(3400, EMPTY, 3200)).switched)
            self.assertEqual(
                e.feed(at(3400, EMPTY if valid else PERSON)).switched,
                valid,
            )

    def test_priority(self) -> None:
        both = replace(HIGH, dark_ratio=.65, focal_mm=18)
        for obs, slot in [
            (replace(both, face_count=1), 1),
            (both, 2),
            (replace(DARK, focal_mm=18), 3),
            (WIDE, 4),
            (NORMAL, 5),
        ]:
            self.assertEqual(
                run_frames(SceneLutRules(FULL), obs, 0, 200, 400)[-1].active_slot,
                slot,
            )

        # 最小配置忽略直方图及焦距。
        self.assertEqual(
            run_frames(self.e, both, 0, 200, 400)[-1].scene,
            Scene.GENERAL,
        )

    def test_contrast(self) -> None:
        for leave in (NORMAL, replace(HIGH, bright_ratio=.119)):
            e = SceneLutRules(FULL, 2)
            self.assertEqual(
                run_frames(e, HIGH, 0, 200, 400)[-1].scene,
                Scene.CONTRAST,
            )

            mid = replace(HIGH, dark_ratio=.25)
            edge = replace(HIGH, dark_ratio=.22, bright_ratio=.12)
            holding = (
                run_frames(e, mid, 600, 800, 1000)
                + run_frames(e, edge, 1200, 1400, 1600)
            )
            for o in holding:
                self.assertEqual(o.scene, Scene.CONTRAST)

            out = run_frames(e, leave, 1800, 2000, 2200)
            self.assertEqual([o.active_slot for o in out], [2, 2, 5])

    def test_dark_and_wide(self) -> None:
        for scene, enter, edge, leave in [
            (
                Scene.DARK,
                DARK,
                replace(DARK, dark_ratio=.45),
                replace(DARK, dark_ratio=.449),
            ),
            (
                Scene.WIDE,
                WIDE,
                replace(WIDE, focal_mm=28),
                replace(WIDE, focal_mm=28.1),
            ),
        ]:
            e = SceneLutRules(FULL, FULL.scene_slots[scene])
            self.assertEqual(
                run_frames(e, enter, 0, 200, 400)[-1].scene,
                scene,
            )
            self.assertEqual(
                run_frames(e, edge, 600, 800, 1000)[-1].scene,
                scene,
            )
            self.assertEqual(
                run_frames(e, leave, 1200, 1400, 1600)[-1].active_slot,
                5,
            )

    def test_missing_signal(self) -> None:
        for field in (
            "people_mode", "dark_ratio", "bright_ratio", "focal_mm",
        ):
            e = SceneLutRules(FULL, 2)
            run_frames(e, NORMAL, 0, 200)
            self.assertIsNone(
                e.feed(at(400, replace(NORMAL, **{field: None}))).candidate_slot
            )
            out = run_frames(e, NORMAL, 600, 800, 1000)
            self.assertEqual([o.active_slot for o in out], [2, 2, 5])

    def test_independent_counts(self) -> None:
        e = SceneLutRules(FULL, 1)
        run_frames(e, PERSON, 0, 200, 400)
        run_frames(e, NORMAL, 600, 800)

        # 连续五次非人像，其中最后三次为暗调。
        out = run_frames(e, DARK, 1000, 1200, 1400)
        self.assertEqual([o.active_slot for o in out], [1, 1, 3])

    def test_shared_slot(self) -> None:
        slots = {**FULL.scene_slots, Scene.WIDE: 2}
        e = SceneLutRules(replace(FULL, scene_slots=slots), 5)
        run_frames(e, HIGH, 0, 200)
        out = run_frames(e, WIDE, 400, 600, 800)
        self.assertEqual([o.active_slot for o in out], [5, 5, 2])

    def test_slot_validation(self) -> None:
        for n in (-1, 17, True):
            with self.assertRaises(ValueError):
                replace(
                    BASE,
                    scene_slots={**BASE.scene_slots, Scene.WIDE: n},
                )
            with self.assertRaises(ValueError):
                replace(EMPTY, manual=n)

        with self.assertRaises(ValueError):
            replace(BASE, available_slots=frozenset({0}))

    def test_bad_sample(self) -> None:
        for r in (-.1, 1.01, float("nan")):
            with self.assertRaises(ValueError):
                replace(EMPTY, dark_ratio=r)

        with self.assertRaises(ValueError):
            replace(EMPTY, face_count=-1)

        self.e.feed(at(100, PERSON))
        with self.assertRaises(ValueError):
            self.e.feed(at(99, PERSON))


if __name__ == "__main__":
    unittest.main()
