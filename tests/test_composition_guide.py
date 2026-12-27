import unittest

from zfc_extensions import build
from zfc_extensions.features.menu import framework
from zfc_extensions.features.photo import composition_guide_ui as guide
from zfc_extensions.features.photo import composition_guide_logic as logic


class CompositionGuideTests(unittest.TestCase):
    def test_degrade_timing_constants(self):
        self.assertEqual(guide.RECOVERY_MS, 150)
        self.assertEqual(logic.DEGRADE_HOLD_MS, 750)

    def test_preset_resolution(self):
        selected, features = build.resolve_presets('composition-guide')
        self.assertEqual(selected, ['composition-guide'])
        self.assertEqual(features, ['composition-guide'])
        self.assertNotIn('composition-guide', build.resolve_presets('full')[1])
        self.assertIn('composition-guide', build.MENU_FEATURES)
        self.assertIn('composition-guide', build.EXPERIMENTAL_FEATURES)

    def test_page_and_default(self):
        self.assertEqual(guide.PAGE_INDEX, 991)
        self.assertEqual(guide.ROWS, 4)
        self.assertEqual(len(guide.LABELS), 4)
        self.assertEqual(guide.DEFAULT, 0)
        self.assertEqual(len(guide.LABEL_SLOTS), 4)
        self.assertEqual(len(guide.MARK_SLOTS), 4)
        from zfc_extensions.features.menu.slots import shared
        pool = shared('choice6', 'compguide')
        self.assertTrue(set(guide.LABEL_SLOTS + guide.MARK_SLOTS) <= set(pool))
        self.assertEqual(guide.LABEL_SLOTS, tuple(pool[1:5]))
        self.assertEqual(guide.MARK_SLOTS, tuple(pool[5:9]))
        self.assertEqual(guide.DEFAULT, 0)
        self.assertEqual(guide.MAGIC, 0x31474357)
        self.assertIn('compguide', framework.CATEGORIES[2][2])

    def test_dedicated_slots_do_not_overlap(self):
        self.assertEqual((guide.ROOT_SLOT, guide.CURRENT_SLOT), (209, 210))
        self.assertFalse({guide.ROOT_SLOT, guide.CURRENT_SLOT} & {
            framework.BLOCKS['level_root'][0], framework.BLOCKS['level_value'][0],
            framework.BLOCKS['category'][0], framework.BLOCKS['category'][0] + 1,
        })

    def test_snapshot_classification_and_multiple_faces(self):
        face = logic.Face(240, 160, 20)
        self.assertEqual(logic.classify_snapshot(-1).status, logic.SnapshotStatus.UNAVAILABLE)
        self.assertEqual(logic.classify_snapshot(9).status, logic.SnapshotStatus.UNAVAILABLE)
        self.assertEqual(logic.classify_snapshot(0).status, logic.SnapshotStatus.NO_FACE)
        snap = logic.classify_snapshot(2, (face, face))
        self.assertEqual(snap.status, logic.SnapshotStatus.VALID)
        self.assertTrue(snap.multiple)
        self.assertEqual(snap.face_count, 2)

    def test_face_mapping_and_geometry(self):
        face = logic.map_face(128, 128, 32)
        self.assertEqual(face.center_x, (128 * 447 >> 8) + 15)
        self.assertEqual(face.center_y, (128 * 413 >> 8) + 33)
        self.assertEqual(face.half_width, (32 * 182 >> 8) + 9)
        geom = logic.face_geometry(logic.Face(240, 160, 20))
        self.assertEqual(geom['target'], (240, 160))
        self.assertEqual(geom['center_offset'], (0.0, 0.0))
        self.assertEqual(geom['headroom'], 140 / 480)
        self.assertAlmostEqual(geom['area_ratio'], 1600 / (720 * 480))

    def test_hysteresis_expiry_and_no_face_confirmation(self):
        state = logic.GuideState()
        snap = logic.classify_snapshot(1, (logic.Face(300, 160, 20),))
        geometry = logic.face_geometry(snap.faces[0])
        state.update(snap, 100, geometry)
        self.assertFalse(state.aligned)
        aligned = logic.classify_snapshot(1, (logic.Face(249, 160, 20),))
        state.update(aligned, 120, logic.face_geometry(aligned.faces[0]))
        self.assertTrue(state.aligned)
        empty = logic.classify_snapshot(0)
        self.assertIsNotNone(state.update(empty, 130))
        self.assertIsNone(state.update(empty, 140))
        state.update(snap, 200, geometry)
        unavailable = logic.classify_snapshot(10)
        self.assertIsNotNone(state.update(unavailable, 499))
        self.assertIsNone(state.update(unavailable, 501))

    def test_multi_face_disables_single_person_recommendation(self):
        state = logic.GuideState()
        snap = logic.classify_snapshot(2, (logic.Face(240, 160, 20), logic.Face(480, 320, 20)))
        self.assertIsNone(state.update(snap, 10, logic.face_geometry(snap.faces[0])))

    def test_target_modes(self):
        self.assertEqual(len(logic.target_points('thirds')), 4)
        self.assertEqual(logic.target_points('center'), ((360, 240),))
        self.assertEqual(len(logic.target_points('golden')), 4)
        self.assertEqual(logic.face_geometry(logic.Face(360, 240, 12), 'center')['target'], (360, 240))

    def test_degrade_hold_prediction_downgrade_and_recovery(self):
        state = logic.DegradeState()
        level, center = state.update('valid_single', 100, (710, 470), (1, 1))
        self.assertEqual((level, center), (logic.DegradeLevel.HIDDEN, None))
        self.assertEqual(state.update('valid_single', 110, (710, 470), (1, 1)),
                         (logic.DegradeLevel.DYNAMIC, (710, 470)))
        self.assertEqual(state.update('unavailable', 500), (logic.DegradeLevel.DYNAMIC, (720, 480)))
        self.assertEqual(state.update('unavailable', 861), (logic.DegradeLevel.STATIC, None))
        self.assertEqual(state.update('valid_single', 900, (200, 100)), (logic.DegradeLevel.STATIC, None))
        self.assertEqual(state.update('valid_single', 910, (210, 110)), (logic.DegradeLevel.DYNAMIC, (210, 110)))

    def test_degrade_multi_and_empty_confirmation(self):
        state = logic.DegradeState()
        self.assertEqual(state.update('valid_multi', 1)[0], logic.DegradeLevel.MULTI)
        self.assertEqual(state.update('no_face', 2)[0], logic.DegradeLevel.MULTI)
        self.assertEqual(state.update('no_face', 3), (logic.DegradeLevel.STATIC, None))

    def test_follow_focus_anchor(self):
        self.assertEqual(logic.af_anchor([(0,0,5568,3712)]), (360.0, 240.0))
        self.assertIsNone(logic.af_anchor([(10,10,5,20)]))
        self.assertIsNone(logic.af_anchor([], 0))
        self.assertIsNone(logic.af_anchor([(0,0,10,10)]*43, 43))
        self.assertEqual(logic.smooth_anchor((100,100),(105,103)), (100,100))
        self.assertEqual(logic.smooth_anchor((100,100),(120,100)), (120,100))
        self.assertEqual(logic.anchor_colour((360,240),(360,240)), 'cyan')
        self.assertEqual(logic.anchor_colour((0,0),(360,240)), 'yellow')
        cfg = logic.unpack_guide_config(logic.pack_guide_config(True, logic.TargetMode.FOLLOW, False, 0))
        self.assertEqual(cfg['target_mode'], logic.TargetMode.FOLLOW)

    def test_guide_config_roundtrip_legacy_and_invalid(self):
        for mode in logic.TargetMode:
            for opacity in range(3):
                config = logic.pack_guide_config(True, mode, True, opacity)
                unpacked = logic.unpack_guide_config(config)
                self.assertEqual(unpacked, dict(guide_on=True, target_mode=mode, ghost_on=True,
                                                ghost_opacity_idx=opacity))
        self.assertFalse(logic.unpack_guide_config(0)['guide_on'])
        self.assertTrue(logic.unpack_guide_config(1)['guide_on'])
        self.assertEqual(logic.unpack_guide_config(0xFF)['target_mode'], logic.TargetMode.THIRDS)


if __name__ == '__main__':
    unittest.main()


class CompositionGuideCrashRegressionTests(unittest.TestCase):
    """2026-12-27 camera crash: tapping Composition guide rebooted the body."""

    def test_open_ensures_allocation_base_before_list_top(self):
        import inspect
        source = inspect.getsource(guide.prepare)
        open_code = source.split("codes['compguide_open']")[1].split("codes['compguide_action']")[0]
        self.assertIn("{call('ensure')}cmp r0,#0;beq done;{list_top(page_offset)}", open_code)

    def test_open_does_no_ghost_file_io(self):
        import inspect
        source = inspect.getsource(guide.prepare)
        open_code = source.split("codes['compguide_open']")[1].split("codes['compguide_action']")[0]
        self.assertNotIn('compguide_ghost_load', open_code)

    def test_page_labels_clamp_row_table_index(self):
        import inspect
        source = inspect.getsource(guide.prepare)
        self.assertIn('cmp r5,#{count};blo row{idx}_idx;movs r5,#0', source)

    def test_draw_self_gates_to_liveview(self):
        import inspect
        self.assertIn('liveview_gate(plan.profile.data)', inspect.getsource(guide.prepare))

    def test_page_index_does_not_collide_with_custom_disp_detail(self):
        from zfc_extensions.features.liveview import custom_disp_ui
        self.assertNotEqual(guide.PAGE_INDEX, custom_disp_ui.DETAIL_INDEX)
        self.assertNotEqual(guide.PAGE_INDEX, custom_disp_ui.PAGE_INDEX)
