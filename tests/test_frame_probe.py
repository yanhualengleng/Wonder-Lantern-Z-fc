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
        # 2026-12-27 camera feedback: 18x12 at 2 Hz made the body lag and
        # broke playback/menu while on; grid and cadence were reduced.
        self.assertEqual((probe.GRID_COLS, probe.GRID_ROWS), (8, 6))
        self.assertEqual(probe.DRAW_INTERVAL_MS, 200)
        self.assertEqual(probe.SAMPLE_INTERVAL_MS, 1000)
        self.assertGreaterEqual(probe.RUNTIME_BYTES, 16 + probe.GRID_COLS * probe.GRID_ROWS)

    def test_draw_self_gates_to_liveview(self):
        import inspect
        self.assertIn('liveview_gate(plan.profile.data)', inspect.getsource(probe.prepare))


    def test_gate_constants_match_af_tracker(self):
        import inspect
        src = inspect.getsource(probe.prepare)
        # SMP fields: smp[0]==1, smp[5]==3 (+20), smp[1]==1 (+4)
        self.assertIn("ldr r1,[r0,#20];cmp r1,#3", src)
        self.assertIn("ldr r1,[r0,#4];cmp r1,#1", src)
        # RAM ranges from af_tracker readable(); success jumps to ram_ok
        # which is placed after the fall-through 'b probe_fail'.
        self.assertEqual([b for b, _ in probe.RAM_RANGES],
                         [0xC0000000, 0xCEA00000, 0xD4E00000, 0xE5600000])
        self.assertIn('ram = RAM_RANGES', src)
        self.assertLess(src.index('b probe_fail;'), src.index('ram_ok:'))
        # Control-flow mirror: hit in each range, miss outside all ranges.
        for base, size in probe.RAM_RANGES:
            self.assertTrue(probe.readable_ram(base, base + 480 * 720))
            self.assertTrue(probe.readable_ram(base + size - 100, base + size))
            self.assertFalse(probe.readable_ram(base - 4, base + 100))
            self.assertFalse(probe.readable_ram(base + size - 100, base + size + 4))
        self.assertFalse(probe.readable_ram(0x10000000, 0x10010000))


if __name__ == '__main__':
    unittest.main()
