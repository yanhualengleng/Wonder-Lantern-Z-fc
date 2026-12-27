# SPDX-License-Identifier: LicenseRef-Wonder-Lantern-Community
# Copyright (c) 2026 Parker and contributors
"""Automatic photo LUT configuration page."""

import struct

from ...assembly import assemble, constant as c, invoke as n
from ...host.photo_lut import SLOTS
from ..menu.layout import EMPTY_SLOT
from ..menu.slots import BLOCKS, shared
from ..menu.ui import UI_FOCUS_ROW, UI_OPEN_PAGE, list_top, liveview_gate
from .auto_lut_config import AutoLutConfig
from .auto_lut_rules import Scene

PAGE_INDEX = 977
SCENES = tuple(Scene)
ROWS = 7
QUICK_OFF_ROW = 6
# Row labels/marks share the choice6 pool like plut/plutst/skin (slots.py is
# otherwise full to 299). ROOT/CURRENT must be dedicated slots because the
# global menu refresh writes them; they take the two slots the video block
# reserved beyond its 3-row page (224+9, 224+10). Unverified on camera.
_POOL = shared('choice6', 'autolut')
_ACTION_POOL = shared('choice2', 'autolut')
TITLE_SLOT = _POOL[0]
ROOT_SLOT, CURRENT_SLOT = BLOCKS['autolut_root'][0], BLOCKS['autolut_value'][0]
LABEL_SLOT = _POOL[1]
LABEL_SLOTS = tuple(_POOL[1:7]) + (_ACTION_POOL[4],)
MARK_SLOT = _POOL[7]
MARK_SLOTS = tuple(_POOL[7:13]) + (EMPTY_SLOT,)
VALUE_SLOTS = LABEL_SLOTS
ROW_SLOTS = tuple(zip(LABEL_SLOTS, VALUE_SLOTS))
MODES = ('off', 'recommend', 'auto')
MODE_TEXT = ('关', '推荐', '自动')
SCENE_TEXT = tuple(scene.value for scene in SCENES)
SIZES = dict(autolut_get=96, autolut_labels=320, autolut_page_labels=448,
             autolut_open=160, autolut_action=384, autolut_draw=512,
             autolut_restore=640, autolut_save=640, autolut_close=128)
MAGIC = 0x31554157
TITLE = '自动照片 LUT'


def serialize_config(config):
    """Return four config-store words for the shared WAU1 record."""
    packed = sum(config.scene_slots[scene] << (5 * i) for i, scene in enumerate(SCENES))
    return (MODES.index(config.mode), packed, 0, 0)


def deserialize_config(words):
    """Decode four config-store words, rejecting invalid reserved bits."""
    if len(words) != 4:
        raise ValueError('expected four config words')
    mode, packed, reserved_a, reserved_b = words
    if type(mode) is not int or not 0 <= mode < len(MODES) or type(packed) is not int or packed >> 25 or reserved_a or reserved_b:
        raise ValueError('invalid auto LUT config record')
    return AutoLutConfig(MODES[mode], {scene: (packed >> (5 * i)) & 31 for i, scene in enumerate(SCENES)})


def state_values(config):
    """Return six configuration values. Row 7 is an action row."""
    return (MODES.index(config.mode), *(config.scene_slots[scene] for scene in SCENES))


def update_row(config, row, value):
    """Change one of six config rows. Row 7 is an action row."""
    if type(row) is not int or not 0 <= row < 6:
        raise ValueError('row must be in 0..5')
    if type(value) is not int:
        raise ValueError('value must be an integer')
    if row == 0:
        if not 0 <= value < len(MODES):
            raise ValueError('mode index must be in 0..2')
        return AutoLutConfig(MODES[value], config.scene_slots)
    if not 0 <= value < len(SLOTS):
        raise ValueError(f'slot must be in 0..{len(SLOTS) - 1}')
    slots = dict(config.scene_slots)
    slots[SCENES[row - 1]] = value
    return AutoLutConfig(config.mode, slots)


def prepare(plan, f, resources, allocation_size):
    for name, size in SIZES.items():
        f[name] = plan.alloc(bytes(size))
    page_offset, state_offset = allocation_size, allocation_size + 44
    path = plan.alloc(b'A:\\ZFC\\WL.CFG\0')
    title = resources.alloc('Auto photo LUT', (TITLE, TITLE))
    label_pairs = (('Mode', '模式'), ('Portrait', '人像'), ('Contrast', '高反差'),
                   ('Dark', '暗调'), ('Wide', '广角'), ('General', '通用'))
    labels = plan.alloc(struct.pack('<6I', *(
        resources.alloc(en, (zh, zh)) for en, zh in label_pairs)))
    mode_pairs = (('Off', '关'), ('Recommend', '推荐'), ('Auto', '自动'))
    modes = plan.alloc(struct.pack('<3I', *(
        resources.alloc(en, (zh, zh)) for en, zh in mode_pairs)))
    values = plan.alloc(struct.pack('<17I', *(resources.alloc(s) for s in SLOTS)))
    call = lambda name: n(f[name])
    from ..sound.settings import settings_code
    persistence = settings_code(
        f, path, state_get='autolut_get', close='autolut_close', magic=MAGIC,
        enabled_offset=0, selected_offset=4, fd_offset=8,
        enabled_max=2, selected_max=0x2000000,
        load_sound=False, restore_enabled=True,
    )
    codes = {new: persistence[old] for old, new in (
        ('save_settings', 'autolut_save'), ('restore_settings', 'autolut_restore'),
        ('settings_close', 'autolut_close'))}
    codes['autolut_get'] = f'''push {{r4,lr}};{call('get')}cmp r0,#0;beq done;
        {c('r1', state_offset)}add r0,r0,r1;done:pop {{r4,pc}};'''
    codes.update({
        'autolut_labels': f'''push {{r4,lr}};{c('r0', title)}{c('r1', ROOT_SLOT)};movs r2,#0;{call('text')}
            {call('autolut_get')}movs r4,#0;cmp r0,#0;beq ready;ldr r4,[r0];cmp r4,#2;it hi;movhi r4,#0;
            ready:{c('r0', modes)}ldr r0,[r0,r4,lsl #2];{c('r1', CURRENT_SLOT)};movs r2,#0;{call('text')}
            movs r0,#0;pop {{r4,pc}};''',
        'autolut_page_labels': f'''push {{r4-r7,lr}};{c('r0', title)}{c('r1', TITLE_SLOT)};movs r2,#0;{call('text')}
            {c('r0', title)}{c('r1', ROOT_SLOT)};movs r2,#0;{call('text')}
            {call('autolut_get')}mov r4,r0;movs r5,#0;movs r6,#0;
            row:{c('r0', labels)}ldr r0,[r0,r5,lsl #2];{c('r1', LABEL_SLOT)}add r1,r1,r5;movs r2,#0;{call('text')}
            movs r7,#0;cmp r4,#0;beq put;cmp r5,#0;bne scene_read;ldr r7,[r4];b put;
            scene_read:subs r0,r5,#1;movs r1,#5;mul r0,r1,r0;ldr r1,[r4,#4];lsr r7,r1,r0;and r7,r7,#31;
            put:cmp r5,#0;bne slot;cmp r7,#2;bls mode_ok;movs r7,#0;mode_ok:{c('r0', modes)}ldr r0,[r0,r7,lsl #2];b val;
            slot:cmp r7,#16;bls slot_ok;movs r7,#0;slot_ok:{c('r0', values)}ldr r0,[r0,r7,lsl #2];val:{c('r1', MARK_SLOT)}add r1,r1,r5;movs r2,#0;{call('text')}
            adds r5,#1;cmp r5,#6;blo row;
            {c('r0', resources.alloc('Quick off', ('一键关闭','一键关闭')))}{c('r1', LABEL_SLOTS[6])};movs r2,#0;{call('text')}
            {c('r0', resources.alloc(''))}{c('r1', MARK_SLOTS[6])};movs r2,#0;{call('text')};movs r0,#0;pop {{r4-r7,pc}};''',
        'autolut_action': f'''push {{r4-r7,lr}};mov r4,r0;ldrh r5,[r4,#22];ldrh r0,[r4,#24];add r5,r5,r0;
            cmp r5,#6;bhi done;{call('autolut_get')}cmp r0,#0;beq done;mov r6,r0;cmp r5,#6;beq quick_off;cmp r5,#0;bne slot;
            ldr r0,[r6];adds r0,#1;cmp r0,#3;blo mode;movs r0,#0;mode:str r0,[r6];b save;
            slot:subs r5,#1;ldr r1,[r6,#4];movs r2,#5;mul r2,r5,r2;movs r3,#31;lsl r3,r3,r2;
            ldr r0,[r6,#4];ands r0,r0,r3;mvns r3,r3;ands r1,r1,r3;lsr r0,r0,r2;adds r0,#1;
            cmp r0,#17;blo store;movs r0,#0;store:lsl r0,r0,r2;orrs r1,r0;str r1,[r6,#4];
            save:dmb ish;{call('autolut_save')}cmp r0,#1;beq refresh;mov r0,r4;{call('show_error')}b done;
            refresh:{call('autolut_page_labels')}mov r0,r4;{call('page_return')}b done;
            quick_off:movs r0,#0;str r0,[r6];dmb ish;{call('autolut_save')}cmp r0,#1;beq quick_refresh;mov r0,r4;{call('show_error')}b done;
            quick_refresh:{call('autolut_page_labels')}mov r0,r4;{call('page_return')}done:movs r0,#0;pop {{r4-r7,pc}};''',
    })
    if getattr(plan, 'overlay_available', False):
        draw = f['autolut_draw']
        rect = plan.profile.natives['vg_rect']
        geti, seti = plan.profile.natives['vg_geti'], plan.profile.natives['vg_seti']
        blend = plan.profile.data['vg_blend']
        blend_src = plan.profile.data['vg_blend_src']
        plan.put(draw, assemble(f'''push {{r4-r7,lr}};sub sp,#16;{liveview_gate(plan.profile.data)}{call('autolut_get')}cmp r0,#0;beq done;ldr r4,[r0];cmp r4,#0;beq done;cmp r4,#2;bls mode_ok;movs r4,#0;mode_ok:cmp r4,#0;beq done;
            {c('r0',blend)}movs r1,#0;{n(geti)}str r0,[sp];{c('r0',blend_src)}movs r1,#0;{n(geti)}str r0,[sp,#4];
            {c('r0',blend)}movs r1,#1;{c('r2',1)}{n(seti)}{c('r0',blend_src)}movs r1,#1;{c('r2',1)}{n(seti)}
            cmp r4,#1;beq amber;{c('r7',0xFF00CC66)}b bar;amber:{c('r7',0xFFFFCC00)}
            bar:movs r0,#600;movs r1,#8;movs r2,#104;movs r3,#10;bl rect_line;
            {c('r7',0xFFFFFFFF)}movw r0,#608;movs r1,#10;movs r2,#8;movs r3,#6;bl rect_line;cmp r4,#2;bne pips_done;movw r0,#620;movs r1,#10;movs r2,#8;movs r3,#6;bl rect_line;pips_done:
            {c('r0',blend)}ldr r1,[sp];{c('r2',1)}{n(seti)}{c('r0',blend_src)}ldr r1,[sp,#4];{c('r2',1)}{n(seti)}done:add sp,#16;pop {{r4-r7,pc}};
            rect_line:push {{lr}};sub sp,#28;str r0,[sp];mov.w r12,#480;sub r12,r12,r1;sub r12,r12,r3;str r12,[sp,#4];str r2,[sp,#8];str r3,[sp,#12];str r7,[sp,#16];movs r0,#0;str r0,[sp,#20];str r0,[sp,#24];mov r0,sp;{n(rect)};add sp,#28;pop {{pc}};''', draw, SIZES['autolut_draw']))
        plan.overlay_draw_extras = list(getattr(plan, 'overlay_draw_extras', ())) + [draw]
    codes['autolut_open'] = f'''push {{r4,lr}};{call('ensure')}cmp r0,#0;beq done;{list_top(page_offset)}
        {call('autolut_page_labels')}movs r0,#2;{c('r1', PAGE_INDEX)}{n(UI_OPEN_PAGE)}
        {call('get')}{c('r1', page_offset)}add r0,r0,r1;
        AUTOLUT_IDS;ldr r1,[r1];{n(UI_FOCUS_ROW)}
        done:movs r0,#0;pop {{r4,pc}};'''
    return dict(page_offset=page_offset, state_offset=state_offset, allocation_size=state_offset + 16, codes=codes)


def finish(plan, f, extension, identifiers):
    ids = plan.alloc(struct.pack(f'<{ROWS}I', *identifiers))
    extension['codes']['autolut_open'] = extension['codes']['autolut_open'].replace(
        'AUTOLUT_IDS;', c('r1', ids))
    for name, source in extension['codes'].items():
        try:
            plan.put(f[name], assemble(source, f[name], SIZES[name]))
        except Exception:
            print('autolut assemble failed:', name)
            print(source)
            raise
    plan.features['auto_photo_lut_menu'] = dict(page_index=PAGE_INDEX, tag='WAU1', slots=list(SLOTS),
        scene=None, camera_verified=False, quick_off_row=QUICK_OFF_ROW,
        indicator='Shows configured mode only. Scene detection is not connected.')


def save_settings(config):
    return serialize_config(config)


def restore_settings(words):
    return deserialize_config(words)
