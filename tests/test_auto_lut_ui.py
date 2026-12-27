# SPDX-License-Identifier: LicenseRef-Wonder-Lantern-Community
# Copyright (c) 2026 Parker and contributors
"""Pure-logic tests for the auto LUT menu page (no camera code exercised)."""

import unittest

from zfc_extensions.features.photo.auto_lut_config import AutoLutConfig
from zfc_extensions.features.photo.auto_lut_rules import Scene
from zfc_extensions.features.photo.auto_lut_ui import (
    ROWS, QUICK_OFF_ROW, LABEL_SLOTS, MARK_SLOTS, deserialize_config, serialize_config, state_values, update_row,
)
from zfc_extensions.features.photo.auto_lut_indicator import quick_off
from zfc_extensions.features.menu.slots import SHARED_POOLS


class TestAutoLutUiLogic(unittest.TestCase):
    def test_defaults(self):
        config = AutoLutConfig()
        self.assertEqual(ROWS, 7)
        self.assertEqual(QUICK_OFF_ROW, 6)
        self.assertEqual(len(LABEL_SLOTS), ROWS)
        self.assertEqual(len(MARK_SLOTS), ROWS)
        self.assertTrue(set(LABEL_SLOTS[:6] + MARK_SLOTS[:6]) <= set(SHARED_POOLS['choice6']['slots']))
        self.assertIn(LABEL_SLOTS[6], SHARED_POOLS['choice2']['slots'])
        self.assertEqual(quick_off('auto'), 'off')
        self.assertEqual(quick_off('recommend'), 'off')
        self.assertEqual(state_values(config), (0, 1, 2, 3, 4, 5))

    def test_update_mode_and_slots(self):
        config = update_row(AutoLutConfig(), 0, 1)
        self.assertEqual(config.mode, "recommend")
        config = update_row(config, 1, 16)
        self.assertEqual(config.scene_slots[Scene.PORTRAIT], 16)
        config = update_row(config, 5, 0)
        self.assertEqual(config.scene_slots[Scene.GENERAL], 0)

    def test_update_rejects_invalid(self):
        config = AutoLutConfig()
        for row, value in [(0, 3), (0, -1), (1, 17), (1, -1), (6, 0), (-1, 0), (1, True)]:
            with self.subTest(row=row, value=value):
                with self.assertRaises(ValueError):
                    update_row(config, row, value)

    def test_serialize_round_trip(self):
        config = AutoLutConfig("auto", {scene: i * 3 for i, scene in enumerate(Scene)})
        self.assertEqual(deserialize_config(serialize_config(config)), config)
        self.assertEqual(deserialize_config(serialize_config(AutoLutConfig())), AutoLutConfig())

    def test_deserialize_rejects_invalid(self):
        for words in [(0, 0, 0), (3, 0, 0, 0), (0, 1 << 25, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)]:
            with self.subTest(words=words):
                with self.assertRaises(ValueError):
                    deserialize_config(words)


class AutoLutPageCrashRegressionTests(unittest.TestCase):
    """2026-12-27 camera crash entering the Auto photo LUT subpage."""

    def test_page_labels_write_value_slots_and_clamp_indices(self):
        import inspect
        from zfc_extensions.features.photo import auto_lut_ui as alu
        source = inspect.getsource(alu.prepare)
        self.assertIn("{c('r1', MARK_SLOT)}add r1,r1,r5", source)
        self.assertIn('cmp r7,#2;bls mode_ok;movs r7,#0', source)
        self.assertIn('cmp r7,#16;bls slot_ok;movs r7,#0', source)

    def test_draw_self_gates_to_liveview(self):
        import inspect
        from zfc_extensions.features.photo import auto_lut_ui as alu
        self.assertIn('liveview_gate(plan.profile.data)', inspect.getsource(alu.prepare))


if __name__ == "__main__":
    unittest.main()
