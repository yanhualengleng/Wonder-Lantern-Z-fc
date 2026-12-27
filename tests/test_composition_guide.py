import unittest

from zfc_extensions import build
from zfc_extensions.features.menu import framework
from zfc_extensions.features.photo import composition_guide_ui as guide


class CompositionGuideTests(unittest.TestCase):
    def test_preset_resolution(self):
        selected, features = build.resolve_presets('composition-guide')
        self.assertEqual(selected, ['composition-guide'])
        self.assertEqual(features, ['composition-guide'])
        self.assertNotIn('composition-guide', build.resolve_presets('full')[1])
        self.assertIn('composition-guide', build.MENU_FEATURES)
        self.assertIn('composition-guide', build.EXPERIMENTAL_FEATURES)

    def test_page_and_default(self):
        self.assertEqual(guide.PAGE_INDEX, 989)
        self.assertEqual(guide.LABELS, ('Off', 'On'))
        self.assertEqual(guide.DEFAULT, 0)
        self.assertEqual(guide.MAGIC, 0x31474357)
        self.assertIn('compguide', framework.CATEGORIES[2][2])

    def test_dedicated_slots_do_not_overlap(self):
        self.assertEqual((guide.ROOT_SLOT, guide.CURRENT_SLOT), (209, 210))
        self.assertFalse({guide.ROOT_SLOT, guide.CURRENT_SLOT} & {
            framework.BLOCKS['level_root'][0], framework.BLOCKS['level_value'][0],
            framework.BLOCKS['category'][0], framework.BLOCKS['category'][0] + 1,
        })


if __name__ == '__main__':
    unittest.main()
