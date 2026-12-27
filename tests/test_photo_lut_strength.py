# SPDX-License-Identifier: LicenseRef-Wonder-Lantern-Community
# Copyright (c) 2026 Parker and contributors
import inspect
import unittest

from zfc_extensions import build
from zfc_extensions.features.photo import photo_lut, photo_lut_strength_ui, photo_lut_ui


class PhotoLutStrengthTests(unittest.TestCase):
    def test_strength_page_and_storage(self):
        self.assertEqual(photo_lut_strength_ui.LEVELS, ('100%', '75%', '50%', '25%'))
        self.assertEqual(photo_lut_strength_ui.PAGE_INDEX, 988)
        self.assertEqual(photo_lut.ST_STRENGTH, photo_lut_ui.STRENGTH)
        self.assertEqual(photo_lut.ST_STRENGTH, 64)
        self.assertIn('photo-lut', build.FULL_FEATURES)

    def test_swar_blending_implementation_present(self):
        source = inspect.getsource(photo_lut._blend_asm)
        self.assertIn('plut_blend_word', source)
        self.assertIn('cmp r2,#2', source)
        self.assertIn('pbw_s3', source)


if __name__ == '__main__':
    unittest.main()
