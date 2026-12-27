# SPDX-License-Identifier: LicenseRef-Wonder-Lantern-Community
# Copyright (c) 2026 Parker and contributors
"""Tests for the automatic LUT configuration model."""

import unittest

from zfc_extensions.features.photo.auto_lut_config import AutoLutConfig, TAG
from zfc_extensions.features.photo.auto_lut_rules import Config as RulesConfig, Scene
from zfc_extensions.host.config import pack_config


class TestAutoLutConfig(unittest.TestCase):
    def test_defaults(self):
        config = AutoLutConfig()
        self.assertEqual(config.mode, "off")
        self.assertEqual(dict(config.scene_slots), {
            Scene.PORTRAIT: 1,
            Scene.CONTRAST: 2,
            Scene.DARK: 3,
            Scene.WIDE: 4,
            Scene.GENERAL: 5,
        })

    def test_rejects_invalid_values(self):
        with self.assertRaises(ValueError):
            AutoLutConfig(mode=True)
        with self.assertRaises(ValueError):
            AutoLutConfig(mode="sometimes")
        with self.assertRaises(ValueError):
            AutoLutConfig(scene_slots={Scene.PORTRAIT: 1})
        invalid = {scene: slot for scene, slot in AutoLutConfig().scene_slots.items()}
        invalid[Scene.WIDE] = True
        with self.assertRaises(ValueError):
            AutoLutConfig(scene_slots=invalid)
        invalid[Scene.WIDE] = 17
        with self.assertRaises(ValueError):
            AutoLutConfig(scene_slots=invalid)

    def test_dictionary_and_byte_round_trip(self):
        config = AutoLutConfig("recommend", {
            Scene.PORTRAIT: 0,
            Scene.CONTRAST: 16,
            Scene.DARK: 7,
            Scene.WIDE: 8,
            Scene.GENERAL: 9,
        })
        self.assertEqual(AutoLutConfig.from_dict(config.to_dict()), config)
        self.assertEqual(AutoLutConfig.from_bytes(config.to_bytes()), config)

    def test_rejects_invalid_serialized_record(self):
        with self.assertRaises(ValueError):
            AutoLutConfig.from_dict({"mode": "off", "scene_slots": {}})
        with self.assertRaises(ValueError):
            AutoLutConfig.from_bytes(pack_config({TAG: (3, 0, 0, 0)}))
        with self.assertRaises(ValueError):
            AutoLutConfig.from_bytes(pack_config({TAG: (0, 17, 0, 0)}))

    def test_rules_conversion(self):
        config = AutoLutConfig("auto")
        rules = config.to_rules_config(
            frozenset({1, 2, 3, 4, 5}), use_histogram=True, use_focal_length=True
        )
        self.assertIsInstance(rules, RulesConfig)
        self.assertEqual(rules.mode, "auto")
        self.assertEqual(rules.scene_slots, config.scene_slots)
        self.assertEqual(rules.available_slots, frozenset({1, 2, 3, 4, 5}))
        self.assertTrue(rules.use_histogram)
        self.assertTrue(rules.use_focal_length)
        self.assertEqual(AutoLutConfig.from_rules_config(rules), config)


if __name__ == "__main__":
    unittest.main()
