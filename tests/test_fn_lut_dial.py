# SPDX-License-Identifier: LicenseRef-Wonder-Lantern-Community
# Copyright (c) 2026 Parker and contributors
"""Fn-hold + dial photo LUT cycling: preset, page and gesture-source tests."""

import inspect
import unittest

from zfc_extensions.build import EXPERIMENTAL_FEATURES, FULL_FEATURES, resolve_presets
from zfc_extensions.features.menu.slots import BLOCKS, SHARED_POOLS
from zfc_extensions.features.photo import fn_lut_ui, iso_double_click

FNLUT = dict(fnlut_get=0x3000, plut_get=0x4000, plut_save=0x5000, core_cell=0x6000)


class TestPreset(unittest.TestCase):
    def test_experimental_not_in_full(self):
        self.assertIn('fn-lut-dial', EXPERIMENTAL_FEATURES)
        self.assertNotIn('fn-lut-dial', FULL_FEATURES)
        _, features = resolve_presets('full')
        self.assertNotIn('fn-lut-dial', features)

    def test_dependencies_pulled_in(self):
        _, features = resolve_presets(['fn-lut-dial'])
        self.assertIn('photo-lut', features)
        self.assertIn('iso-double-click', features)


class TestPage(unittest.TestCase):
    def test_defaults_off(self):
        self.assertEqual(fn_lut_ui.DEFAULT, fn_lut_ui.OFF)
        self.assertEqual(fn_lut_ui.LABELS[fn_lut_ui.DEFAULT], 'Off')
        self.assertEqual(fn_lut_ui.ROWS, 2)

    def test_page_index_unused_elsewhere(self):
        import pkgutil
        import zfc_extensions.features as features_pkg
        seen = {}
        for mod in pkgutil.walk_packages(features_pkg.__path__, features_pkg.__name__ + '.'):
            if not mod.name.endswith('_ui') and 'custom_disp' not in mod.name:
                continue
            module = __import__(mod.name, fromlist=['PAGE_INDEX'])
            for attr in ('PAGE_INDEX', 'DETAIL_INDEX'):
                index = getattr(module, attr, None)
                if isinstance(index, int):
                    # 981 is shared on purpose: custom-disp takes over the
                    # level page and the two presets are mutually exclusive.
                    if index in seen and index != 981:
                        self.fail(f'{index} used by {seen[index]} and {mod.name}')
                    seen.setdefault(index, mod.name)
        self.assertEqual(seen[fn_lut_ui.PAGE_INDEX], fn_lut_ui.__name__)

    def test_slots_are_reserved_and_not_pooled(self):
        self.assertEqual(fn_lut_ui.ROOT_SLOT, BLOCKS['fnkey4'][0])
        self.assertEqual(fn_lut_ui.CURRENT_SLOT, BLOCKS['fn_plut'][0])
        pooled = {s for pool in SHARED_POOLS.values() for s in pool['slots']}
        self.assertNotIn(fn_lut_ui.ROOT_SLOT, pooled)
        self.assertNotIn(fn_lut_ui.CURRENT_SLOT, pooled)
        self.assertIn('fnlut', SHARED_POOLS['choice2']['pages'])

    def test_tag(self):
        self.assertEqual(fn_lut_ui.MAGIC.to_bytes(4, 'little'), b'WFL1')

    def test_subpage_crash_regressions(self):
        # 2026-12-27: open must ensure before list_top; labels clamp the choice.
        source = inspect.getsource(fn_lut_ui.prepare)
        self.assertLess(source.index("call('ensure')"), source.index('list_top(page_offset)'))
        self.assertIn('it hi;movhi r4,#0', source)


class TestGestureSource(unittest.TestCase):
    def test_plain_gesture_has_no_fnlut(self):
        source = iso_double_click.gesture_source(0x1000, 0x2000)
        self.assertNotIn('fl_no', source)
        self.assertIn('push {r4-r8, lr}', source)
        # Disabled Fn x2 still early-outs when fnlut is absent.
        self.assertIn('have: mov r5, r0;', source)

    def test_fnlut_gates(self):
        source = iso_double_click.gesture_source(0x1000, 0x2000, FNLUT)
        self.assertIn('push {r4-r11, lr}', source)
        for gate in ('cmp r7, #0; beq fl_no',          # Fn held
                     'cmp r2, #0; bne fl_no',          # no other button
                     'ldrb r0, [r0]; cmp r0, #0; bne fl_no',        # shooting screen
                     'ldrb r0, [r0, #0x40]; cmp r0, #0; bne fl_no',  # photo mode
                     'ldr r0, [r0]; cmp r0, #1; bne fl_no'):        # toggle On
            self.assertIn(gate, source)

    def test_fnlut_consumes_dial_and_cancels_double_click(self):
        source = iso_double_click.gesture_source(0x1000, 0x2000, FNLUT)
        for offset in iso_double_click.DIALS:
            self.assertIn(f'str r0, [r4, #{offset}]', source)
        self.assertIn(f'str r0, [r5, #{iso_double_click.PHASE}]', source)

    def test_fnlut_saves_on_release_only_when_dirty(self):
        source = iso_double_click.gesture_source(0x1000, 0x2000, FNLUT)
        self.assertIn(f'str r1, [r0, #{fn_lut_ui.DIRTY}]', source)
        self.assertIn(f'ldr r1, [r0, #{fn_lut_ui.DIRTY}]', source)

    def test_disabled_isodbl_does_not_block_fnlut(self):
        source = iso_double_click.gesture_source(0x1000, 0x2000, FNLUT)
        have = source.split('have: mov r5, r0;')[1].split('ldr r7')[0]
        self.assertNotIn('bne done', have)
        press = source.split('press:')[1].split('first:')[0]
        self.assertIn('ldr r0, [r5]; cmp r0, #0; bne done;', press)

    def test_gesture_assembles_within_budget(self):
        from zfc_extensions.assembly import assemble
        code = assemble(iso_double_click.gesture_source(0x1000, 0x2000, FNLUT), 0x10200000, 1024)
        self.assertLess(len(code.rstrip(b'\0')), 1024)


if __name__ == '__main__':
    unittest.main()
