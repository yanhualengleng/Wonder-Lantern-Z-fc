import inspect
import unittest

from zfc_extensions import build
from zfc_extensions.features.menu import framework, slots
from zfc_extensions.features.photo import live_probe_ui as probe


class LiveProbeTests(unittest.TestCase):
    def test_preset_resolution(self):
        selected, features = build.resolve_presets('live-probe')
        self.assertEqual(selected, ['live-probe'])
        self.assertEqual(features, ['live-probe'])
        self.assertNotIn('live-probe', build.resolve_presets('full')[1])
        self.assertIn('live-probe', build.MENU_FEATURES)
        self.assertIn('live-probe', build.EXPERIMENTAL_FEATURES)
        self.assertIn('live-probe', build.FEATURE_ORDER)
        _, both = build.resolve_presets(['full', 'live-probe'])
        self.assertIn('live-probe', both)

    def test_page_and_default(self):
        self.assertEqual(probe.PAGE_INDEX, 995)
        self.assertEqual(probe.LABELS, ('Off', 'On'))
        self.assertEqual(probe.DEFAULT, 0)
        focus = [c for c in framework.CATEGORIES if c[0] == 'focus'][0]
        self.assertIn('liveprobe', focus[2])

    def test_slots_do_not_overlap(self):
        self.assertEqual((probe.ROOT_SLOT, probe.CURRENT_SLOT), (285, 286))
        self.assertEqual(slots.BLOCKS['netpr'], (278, 3))
        self.assertEqual(slots.BLOCKS['liveprobe_root'], (285, 1))
        self.assertEqual(slots.BLOCKS['liveprobe_value'], (286, 1))
        owned = [s for name, (b, n) in slots.BLOCKS.items()
                 if name not in ('liveprobe_root', 'liveprobe_value')
                 for s in range(b, b + n)]
        self.assertFalse({285, 286} & set(owned))
        # 281..284 belong to a parallel line and stay unowned here.
        self.assertFalse({281, 282, 283, 284} & set(owned) & {285, 286})
        self.assertIn('liveprobe', slots.SHARED_POOLS['choice2']['pages'])
        self.assertEqual((probe.TITLE_SLOT, probe.LABEL_SLOT, probe.MARK_SLOT),
                         slots.shared_choice('liveprobe'))

    def test_read_only_path(self):
        src = inspect.getsource(probe.prepare)
        self.assertIn('liveview_gate(plan.profile.data)', src)
        # Descriptor/mode/half-press reads only: no Y-plane sampling, no
        # cache invalidate service, no encoder/layout writes.
        for forbidden in ('0x10035AAC', 'sample_row', 'RANGE_SERVICE'):
            self.assertNotIn(forbidden, src)
        self.assertEqual(probe.DESCRIPTOR, 0x20144000)
        self.assertEqual(probe.VIDEO_MODE_ADDR, 0xC2525C40)
        self.assertEqual(probe.HALF_PRESS_ADDR, 0xC237FD80)
        # Only stores are to the probe's own runtime state (r9/sp based).
        for line in src.splitlines():
            if 'str ' in line or 'strb' in line:
                self.assertTrue(any(t in line for t in ('[r9', '[sp', '[r0]')),
                                line)

    def test_cadence_and_rect_budget(self):
        self.assertLessEqual(1000 / probe.SAMPLE_INTERVAL_MS, 2)
        self.assertEqual(probe.DRAW_INTERVAL_MS, 200)
        rects = probe.encode_bars(720, 480, 720, 0, 0, 1, 0, 0, 1)
        self.assertLessEqual(len(rects), probe.MAX_RECTS)
        self.assertLessEqual(len(probe.encode_bars(0, 0, 0, 1, 1, 9, 9, 9, 2)),
                             probe.MAX_RECTS + 1)

    def test_config_clamp(self):
        self.assertEqual([probe.clamp_setting(v) for v in (0, 1, 2, -1, 99)],
                         [0, 1, 0, 0, 0])
        self.assertEqual(probe.MAGIC, 0x31564C57)  # WLV1

    def test_descriptor_gate(self):
        self.assertTrue(probe.descriptor_valid(720, 480, 720))
        self.assertTrue(probe.descriptor_valid(1920, 1080, 1920))
        self.assertFalse(probe.descriptor_valid(0, 480, 720))
        self.assertFalse(probe.descriptor_valid(720, 480, 719))
        self.assertFalse(probe.descriptor_valid(720, 480, 722))
        self.assertFalse(probe.descriptor_valid(8192, 480, 8192))

    def test_encode_bars(self):
        photo = probe.encode_bars(720, 480, 720, 0, 0, 0, 0, 0, 1)
        video_half = probe.encode_bars(1920, 1080, 1920, 1, 1, 64, 3, 5, 1)
        self.assertEqual(photo[1][4], 0xFF00FF88)       # photo = green
        self.assertEqual(video_half[1][4], 0xFFFF00FF)  # video = magenta
        self.assertEqual(video_half[2][4], 0xFFFFFF00)  # half = yellow
        self.assertEqual(photo[3][2], 240)              # height 480/2
        self.assertEqual(photo[6][2], 180)              # width 720/4
        self.assertEqual(video_half[6][2], 320)         # width bar capped
        self.assertEqual(video_half[4][2], 2)           # count wraps mod 64
        invalid = probe.encode_bars(0, 0, 0, 0, 0, 0, 0, 0, 2)
        self.assertEqual(invalid[-1][4], 0xFFFF0000)    # red status cell
        self.assertEqual(probe.encode_bars(0, 0, 0, 0, 0, 0, 0, 0, 0)[-1][4],
                         0xFF888888)                    # grey = no sample yet


if __name__ == '__main__':
    unittest.main()
