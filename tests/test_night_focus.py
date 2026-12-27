import inspect
import unittest

from zfc_extensions import build
from zfc_extensions.features.menu import framework, slots
from zfc_extensions.features.photo import night_focus_logic as logic
from zfc_extensions.features.photo import night_focus_ui as night


class NightFocusTests(unittest.TestCase):
    def test_preset_resolution(self):
        selected, features = build.resolve_presets('night-focus')
        self.assertEqual(selected, ['night-focus'])
        self.assertEqual(features, ['night-focus'])
        self.assertNotIn('night-focus', build.resolve_presets('full')[1])
        self.assertIn('night-focus', build.MENU_FEATURES)
        self.assertIn('night-focus', build.EXPERIMENTAL_FEATURES)
        self.assertIn('night-focus', build.FEATURE_ORDER)

    def test_page_category_and_default(self):
        self.assertEqual(night.PAGE_INDEX, 994)
        self.assertEqual(night.ROWS, 3)
        self.assertEqual(night.DEFAULT, 0)
        self.assertIn('night', framework.CATEGORIES[2][2])  # focus category
        # Page guard: no other feature module claims 994.
        from zfc_extensions.features.photo import (composition_guide_ui,
                                                  fn_lut_ui, frame_probe_ui)
        for module in (composition_guide_ui, fn_lut_ui, frame_probe_ui):
            self.assertNotEqual(module.PAGE_INDEX, night.PAGE_INDEX)

    def test_slots_do_not_overlap(self):
        self.assertEqual((night.ROOT_SLOT, night.CURRENT_SLOT), (283, 284))
        self.assertEqual(slots.BLOCKS['netpr'], (278, 3))
        owned = [s for name, (b, n) in slots.BLOCKS.items()
                 if name not in ('night_root', 'night_value')
                 for s in range(b, b + n)]
        self.assertFalse({283, 284} & set(owned))
        # Parallel lines own 281/282/285/286: this branch must not claim them.
        self.assertFalse({281, 282, 285, 286} & set(owned) & {281, 282, 285, 286})
        self.assertFalse({281, 282, 285, 286} &
                         {s for b, n in slots.BLOCKS.values() for s in range(b, b + n)})
        self.assertIn('night', slots.SHARED_POOLS['choice6']['pages'])
        pool = slots.shared('choice6', 'night')
        self.assertTrue(set(night.LABEL_SLOTS + night.MARK_SLOTS) <= set(pool))
        self.assertFalse(set(night.LABEL_SLOTS) & set(night.MARK_SLOTS))

    def test_config_clamp_and_pack(self):
        self.assertEqual(logic.clamp_config(0), 0)
        self.assertEqual(logic.clamp_config(7), 7)
        self.assertEqual(logic.clamp_config(0xFF), 7)
        self.assertEqual(logic.clamp_config(-1), 7)
        self.assertEqual(logic.pack(red=True, jump=True), 5)
        self.assertEqual(logic.unpack(2),
                         dict(red=False, starlight=True, jump=False))
        self.assertEqual(logic.unpack(0x40),
                         dict(red=False, starlight=False, jump=False))

    def test_starlight_gain_curve(self):
        self.assertEqual(logic.starlight_gain(0), 0)
        self.assertEqual(logic.starlight_gain(255), 255)
        self.assertEqual(logic.starlight_gain(-10), 0)
        self.assertEqual(logic.starlight_gain(999), 255)
        values = [logic.starlight_gain(v) for v in range(0, 256, 15)]
        self.assertEqual(values, sorted(values))          # monotonic
        self.assertGreater(logic.starlight_gain(64), 64)  # lifts shadows

    def test_jump_detector_triggers_and_settles(self):
        det = logic.JumpDetector()
        self.assertFalse(det.sample(0, 10000))        # baseline
        self.assertFalse(det.sample(100, 10100))      # small drift, tracked
        self.assertTrue(det.sample(200, 11000))       # jump > threshold
        self.assertTrue(det.sample(300, 11050))       # calm sample 1
        self.assertFalse(det.sample(400, 11080))      # calm sample 2: revoke
        self.assertFalse(det.sample(500, 11100))      # new baseline tracked

    def test_jump_detector_unstable_and_timeout(self):
        det = logic.JumpDetector()
        det.sample(0, 10000)
        self.assertTrue(det.sample(100, 12000))
        self.assertTrue(det.sample(200, 12500))       # still moving: no settle
        self.assertTrue(det.sample(300, 12550))       # calm 1
        self.assertTrue(det.sample(400, 13000))       # moving again: reset
        self.assertFalse(det.sample(100 + logic.ALERT_MS, 13000))  # timeout

    def test_jump_detector_invalid_and_slow_af(self):
        det = logic.JumpDetector()
        self.assertFalse(det.sample(0, 0))            # no distance reported
        det.sample(100, 10000)
        for i in range(1, 20):                        # slow AF-C sweep: no alert
            self.assertFalse(det.sample(100 + i * 100, 10000 + i * 200))
        self.assertTrue(det.sample(2100, 16000))      # sudden jump alerts
        self.assertFalse(det.sample(2200, 0))         # signal lost: clear
        self.assertFalse(det.sample(2300, 16000))     # fresh baseline, no alert

    def test_draw_budget_and_gating(self):
        self.assertLessEqual(logic.MAX_RECTS_PER_FRAME, 16)
        self.assertLessEqual(logic.SAMPLE_INTERVAL_MS, 100)  # <= 10 Hz
        src = inspect.getsource(night.prepare)
        self.assertIn('liveview_gate(plan.profile.data)', src)
        self.assertIn('logic.DIST_ADDR', src)
        self.assertIn('logic.SAMPLE_INTERVAL_MS', src)


if __name__ == '__main__':
    unittest.main()
