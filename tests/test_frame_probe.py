import unittest

from zfc_extensions import build
from zfc_extensions.features.menu import framework, slots
from zfc_extensions.features.photo import frame_probe_ui as probe


class FrameProbeTests(unittest.TestCase):
    def test_preset_resolution(self):
        selected, features = build.resolve_presets('frame-probe')
        self.assertEqual(selected, ['frame-probe'])
        self.assertEqual(features, ['frame-probe'])
        self.assertNotIn('frame-probe', build.resolve_presets('full')[1])
        self.assertIn('frame-probe', build.MENU_FEATURES)
        self.assertIn('frame-probe', build.EXPERIMENTAL_FEATURES)

    def test_page_and_default(self):
        self.assertEqual(probe.PAGE_INDEX, 990)
        self.assertEqual(probe.LABELS, ('Off', 'On'))
        self.assertEqual(probe.DEFAULT, 0)
        self.assertIn('frameprobe', framework.CATEGORIES[2][2])

    def test_slots_do_not_overlap(self):
        self.assertEqual((probe.ROOT_SLOT, probe.CURRENT_SLOT), (222, 223))
        owned = [s for name, (b, n) in slots.BLOCKS.items()
                 if name not in ('frameprobe_root', 'frameprobe_value')
                 for s in range(b, b + n)]
        self.assertFalse({probe.ROOT_SLOT, probe.CURRENT_SLOT} & set(owned))
        self.assertFalse({probe.ROOT_SLOT, probe.CURRENT_SLOT} & slots.STOCK_SLOTS)

    def test_grid_geometry(self):
        self.assertEqual(probe.GRID_COLS * 40, 720)
        self.assertEqual(probe.GRID_ROWS * 40, 480)
        self.assertGreaterEqual(probe.RUNTIME_BYTES, 16 + 18 * 12)


if __name__ == '__main__':
    unittest.main()
