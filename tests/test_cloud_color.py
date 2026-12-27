import struct
import unittest

from zfc_extensions import build
from zfc_extensions.features.menu import framework, slots
from zfc_extensions.features.photo import cloud_color as cc
from zfc_extensions.features.photo import cloud_color_ui as ui
from zfc_extensions.host.photo_lut import HSL_MAGIC, MIPU_MAGIC


def make_table(offset=96, mp_flags=1, hs_flags=1, rg_magic=cc.RG01_MAGIC):
    data = bytearray(cc.FILE_BYTES)
    struct.pack_into('<2I', data, offset, MIPU_MAGIC, mp_flags)
    struct.pack_into('<2I', data, offset + cc.MP01_BYTES, HSL_MAGIC, hs_flags)
    struct.pack_into('<I', data, offset + cc.MP01_BYTES + cc.HS01_BYTES, rg_magic)
    return bytes(data)


class CloudColorTests(unittest.TestCase):
    def test_preset_resolution(self):
        selected, features = build.resolve_presets('cloud-color')
        self.assertEqual(selected, ['cloud-color'])
        # Cloud rides the photo LUT MIPU path, so photo-lut is pulled in.
        self.assertEqual(features, ['photo-lut', 'cloud-color'])
        self.assertNotIn('cloud-color', build.resolve_presets('full')[1])
        self.assertIn('cloud-color', build.resolve_presets(['full', 'cloud-color'])[1])
        self.assertIn('cloud-color', build.MENU_FEATURES)
        self.assertIn('cloud-color', build.EXPERIMENTAL_FEATURES)
        self.assertIn('cloud-color', build.FEATURE_ORDER)

    def test_page_and_category(self):
        self.assertEqual(ui.PAGE_INDEX, 993)
        self.assertEqual(ui.ROWS, 3)
        effects = dict((k, m) for k, _, m in framework.CATEGORIES)['lab']
        self.assertIn('cloud', effects)
        # No other feature page uses 993.
        import glob
        import pathlib
        import re
        pages = []
        for path in glob.glob('src/zfc_extensions/features/**/*.py', recursive=True):
            pages += [int(v) for v in re.findall(r'^PAGE_INDEX = (\d+)', pathlib.Path(path).read_text(), re.M)]
        self.assertEqual(pages.count(993), 1)

    def test_slots_do_not_overlap(self):
        self.assertEqual((ui.ROOT_SLOT, ui.CURRENT_SLOT), (281, 282))
        self.assertEqual(slots.BLOCKS['netpr'], (278, 3))
        self.assertEqual(slots.BLOCKS['cloud_root'], (281, 1))
        self.assertEqual(slots.BLOCKS['cloud_value'], (282, 1))
        owned = [s for name, (b, n) in slots.BLOCKS.items()
                 if name not in ('cloud_root', 'cloud_value')
                 for s in range(b, b + n)]
        self.assertFalse({281, 282} & set(owned))
        self.assertFalse({281, 282} & slots.STOCK_SLOTS)
        # 283..286 stay free for the parallel line.
        self.assertTrue({283, 284, 285, 286} <= set(owned))  # night/liveprobe merged allocation
        self.assertIn('cloud', slots.SHARED_POOLS['choice6']['pages'])
        self.assertTrue(set(ui.LABEL_SLOTS + ui.MARK_SLOTS)
                        <= set(slots.SHARED_POOLS['choice6']['slots']))

    def test_validate_table(self):
        self.assertEqual(cc.validate_table(None), (cc.STATUS_NO_FILE, -1))
        self.assertEqual(cc.validate_table(make_table()), (cc.STATUS_LOADED, 96))
        self.assertEqual(cc.validate_table(make_table(offset=0)), (cc.STATUS_LOADED, 0))
        self.assertEqual(cc.validate_table(make_table(offset=176)), (cc.STATUS_LOADED, 176))
        # Bad files degrade to invalid, never loaded.
        self.assertEqual(cc.validate_table(b''), (cc.STATUS_INVALID, -1))
        self.assertEqual(cc.validate_table(bytes(cc.FILE_BYTES)), (cc.STATUS_INVALID, -1))
        self.assertEqual(cc.validate_table(make_table() + b'x'), (cc.STATUS_INVALID, -1))
        self.assertEqual(cc.validate_table(make_table(mp_flags=0))[0], cc.STATUS_INVALID)
        self.assertEqual(cc.validate_table(make_table(hs_flags=0))[0], cc.STATUS_INVALID)
        self.assertEqual(cc.validate_table(make_table(rg_magic=0))[0], cc.STATUS_INVALID)
        broken = bytearray(make_table())
        broken[96:100] = b'XXXX'
        self.assertEqual(cc.validate_table(bytes(broken))[0], cc.STATUS_INVALID)

    def test_config_clamp(self):
        self.assertEqual(cc.serialize_config(3, 5), (3, 5, 0, 0))
        self.assertEqual(cc.serialize_config(99, -1), (0, 0, 0, 0))
        self.assertEqual(cc.deserialize_config((16, 1, 0, 0)), (16, 1))
        self.assertEqual(cc.deserialize_config((17, 99, 0, 0)), (0, 0))
        with self.assertRaises(ValueError):
            cc.deserialize_config((1, 0, 1, 0))
        with self.assertRaises(ValueError):
            cc.deserialize_config((1, 0, 0))
        self.assertEqual(cc.MAGIC, 0x314C4357)  # WCL1
        self.assertEqual(cc.slot_filename(1), 'B01.YF4')
        self.assertEqual(cc.slot_filename(16), 'B16.YF4')
        with self.assertRaises(ValueError):
            cc.slot_filename(0)

    def test_mutual_exclusion(self):
        # Loaded cloud clears photo LUT and remembers it as history.
        self.assertEqual(cc.select_cloud(5, 3, True), (0, 3, 3, 5))
        # Failed load never disturbs the photo LUT.
        self.assertEqual(cc.select_cloud(5, 3, False), (5, 3, 0, 0))
        self.assertEqual(cc.select_cloud(5, 0, True), (5, 0, 0, 0))
        self.assertEqual(cc.select_plut(7), (7, 0))
        # Gate precedence: photo LUT wins, cloud needs loaded == selected.
        self.assertEqual(cc.resolve_mode(5, 3, 3, cc.STATUS_LOADED), 'plut')
        self.assertEqual(cc.resolve_mode(0, 3, 3, cc.STATUS_LOADED), 'cloud')
        self.assertEqual(cc.resolve_mode(0, 3, 2, cc.STATUS_LOADED), 'off')
        self.assertEqual(cc.resolve_mode(0, 3, 0, cc.STATUS_NO_FILE), 'off')
        self.assertEqual(cc.resolve_mode(0, 0, 0, cc.STATUS_OFF), 'off')
        self.assertEqual(cc.resolve_mode(99, 3, 3, cc.STATUS_LOADED), 'cloud')

    def test_no_io_on_page_entry_or_draw(self):
        import inspect
        src = inspect.getsource(ui.prepare)
        open_code = src.split("codes['cloud_open']")[1].split("if getattr")[0]
        self.assertNotIn('cloud_load', open_code)
        self.assertIn('ensure', open_code)  # allocation-base ensure before list_top
        self.assertIn('liveview_gate(plan.profile.data)', src)
        self.assertEqual(ui.DRAW_INTERVAL_MS, 250)

    def test_mipu_buf_enlarged(self):
        from zfc_extensions.features.photo import photo_lut
        layout, _ = photo_lut.ram_layout()
        self.assertEqual(cc.TABLE_BYTES, 848)
        self.assertGreaterEqual(layout['cache'] - layout['mipu_buf'], 848)


if __name__ == '__main__':
    unittest.main()
