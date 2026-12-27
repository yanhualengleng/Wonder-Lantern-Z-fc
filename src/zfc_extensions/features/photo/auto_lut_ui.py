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
             autolut_open=160, autolut_action=384, autolut_draw=6144,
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
        ms_clock = plan.profile.data['ms_clock']
        plut_get = f.get('plut_get', 0)
        plut_core_cell = f.get('plut_core_cell', 0)
        # Runtime (state+16..): last_tick16 last_bright20 cand24 streak28 confirmed32
        # last_switch36 last_auto40 latch44 dark48 bright52 bright_valid56 last_mode60
        # Scene: 0 portrait 1 contrast 2 dark 3 wide 4 general; cand/confirmed stored +1.
        plan.put(draw, assemble(f"""push {{r4-r11,lr}};sub sp,#32;{liveview_gate(plan.profile.data)}{call('autolut_get')}cmp r0,#0;beq done;mov r9,r0;ldr r4,[r9];cmp r4,#1;blo done;cmp r4,#2;bhi done;
            {c('r0',ms_clock)}ldr r10,[r0];
            ldr r0,[r9,#60];cmp r0,r4;beq mode_same;str r4,[r9,#60];movs r0,#0;str r0,[r9,#64];str r0,[r9,#44];str r0,[r9,#28];str r0,[r9,#24];
            mode_same:ldr r0,[r9,#16];subs r0,r10,r0;movw r1,#250;cmp r0,r1;blo draw_bar;str r10,[r9,#16];
            # faces kind=1
            {c('r5',0xC2597990)}ldr r6,[r5,#0x38];cmp r6,#0;blt tick_done;cmp r6,#8;bgt tick_done;movs r7,#0;movs r8,#0;add r5,r5,#0x3c;
            face_loop:cmp r8,r6;bhs face_done;ldrsh r0,[r5,#4];cmp r0,#1;bne face_next;adds r7,#1;face_next:add r5,#0x40;adds r8,#1;b face_loop;
            face_done:cmp r7,#0;bhi scene_portrait;
            # brightness 1Hz
            ldr r0,[r9,#56];cmp r0,#0;beq bright_sample;ldr r0,[r9,#20];subs r0,r10,r0;movw r1,#1000;cmp r0,r1;blo bright_use;
            bright_sample:str r10,[r9,#20];bl sample_bright;
            bright_use:ldr r0,[r9,#56];cmp r0,#0;beq check_wide;
            ldr r0,[r9,#48];cmp r0,#30;blo check_dark;ldr r0,[r9,#52];cmp r0,#20;bhs scene_contrast;
            check_dark:ldr r0,[r9,#48];cmp r0,#60;bhs scene_dark;
            check_wide:{c('r0',0xC2016FF4)}ldrh r0,[r0];cmp r0,#0;beq scene_general;movw r1,#240;cmp r0,r1;bls scene_wide;b scene_general;
            scene_portrait:movs r5,#0;b candidate;
            scene_contrast:movs r5,#1;b candidate;
            scene_dark:movs r5,#2;b candidate;
            scene_wide:movs r5,#3;b candidate;
            scene_general:movs r5,#4;
            candidate:adds r6,r5,#1;ldr r0,[r9,#24];cmp r0,r6;beq streak_up;str r6,[r9,#24];movs r0,#1;str r0,[r9,#28];b tick_done;
            streak_up:ldr r0,[r9,#28];adds r0,#1;str r0,[r9,#28];
            ldr r1,[r9,#32];cmp r1,r6;beq tick_done;
            cmp r1,#1;bne need3;cmp r0,#5;blo tick_done;b confirm;
            need3:cmp r0,#3;blo tick_done;
            confirm:str r6,[r9,#32];
            cmp r4,#2;bne tick_done;
            ldr r0,[r9,#44];cmp r0,#0;bne tick_done;
            ldr r0,[r9,#36];subs r0,r10,r0;movw r1,#3000;cmp r0,r1;blo tick_done;
            # slot for scene r5 from packed config
            ldr r1,[r9,#4];movs r2,#5;mul r2,r5,r2;lsr r1,r1,r2;and r1,r1,#31;cmp r1,#16;bhi tick_done;mov r8,r1;
            {n(plut_get) if plut_get else 'movs r0,#0;'}cmp r0,#0;beq tick_done;mov r11,r0;
            ldr r0,[r11];ldr r1,[r9,#64];cmp r1,#0;beq manual_ok;ldr r1,[r9,#40];cmp r0,r1;beq manual_ok;movs r0,#1;str r0,[r9,#44];b tick_done;
            manual_ok:str r10,[r9,#36];cmp r0,r8;bne do_switch;str r8,[r9,#40];movs r0,#1;str r0,[r9,#64];b tick_done;do_switch:
            str r8,[r11];dmb ish;str r8,[r9,#40];movs r0,#1;str r0,[r9,#64];
            {c('r3',plut_core_cell) if plut_core_cell else 'movs r3,#0;'}ldr r3,[r3];cmp r3,#0;beq tick_done;adds r3,#17;mov r0,r11;mov r1,r8;movs r2,#1;blx r3;
            tick_done:
            draw_bar:{c('r0',blend)}movs r1,#0;{n(geti)}str r0,[sp];{c('r0',blend_src)}movs r1,#0;{n(geti)}str r0,[sp,#4];
            {c('r0',blend)}movs r1,#1;{c('r2',1)}{n(seti)}{c('r0',blend_src)}movs r1,#1;{c('r2',1)}{n(seti)}
            cmp r4,#1;beq amber;{c('r7',0xFF00CC66)}b bar;amber:{c('r7',0xFFFFCC00)}
            bar:movw r0,#560;movs r1,#8;movw r2,#144;movs r3,#10;bl rect_line;
            {c('r7',0xFFFFFFFF)}ldr r6,[r9,#32];cmp r6,#0;bne pips;ldr r6,[r9,#24];pips:movs r5,#0;
            pip_loop:cmp r5,r6;bhs pips_done;movs r0,#12;mul r0,r5,r0;movw r1,#568;adds r0,r0,r1;movs r1,#10;movs r2,#8;movs r3,#6;bl rect_line;adds r5,#1;b pip_loop;
            pips_done:{c('r0',blend)}ldr r1,[sp];{c('r2',1)}{n(seti)}{c('r0',blend_src)}ldr r1,[sp,#4];{c('r2',1)}{n(seti)}done:add sp,#32;pop {{r4-r11,pc}};
            sample_bright:push {{r4-r8,lr}};
            {c('r4',0x20144000)}ldr r0,[r4,#0x204];uxth r1,r0;movw r2,#720;cmp r1,r2;bne bright_fail;
            lsrs r1,r0,#16;movw r2,#480;cmp r1,r2;bne bright_fail;
            ldr r0,[r4,#0x260];lsrs r0,r0,#8;and r0,r0,#3;add r0,r4,r0,lsl #2;ldr r4,[r0,#0x210];
            {c('r0',0x20144240)}ldr r5,[r0];movw r0,#720;cmp r5,r0;blo bright_fail;movw r0,#2048;cmp r5,r0;bhi bright_fail;
            orr r0,r4,r5;tst r0,#3;bne bright_fail;
            movw r0,#480;mul r0,r5,r0;add r6,r4,r0;
            {c('r0',0xC0000000)}cmp r4,r0;blo bright_fail;{c('r0',0xCE9E0000)}cmp r6,r0;bls bright_ram_ok;
            {c('r0',0xCEA00000)}cmp r4,r0;blo bright_fail;{c('r0',0xD4DCB400)}cmp r6,r0;bls bright_ram_ok;
            {c('r0',0xD4E00000)}cmp r4,r0;blo bright_fail;{c('r0',0xE55E8000)}cmp r6,r0;bls bright_ram_ok;
            {c('r0',0xE5600000)}cmp r4,r0;blo bright_fail;{c('r0',0xFF8EB400)}cmp r6,r0;bhi bright_fail;
            bright_ram_ok:{c('r0',0xC2A2EC10)}ldr r1,[r0];cmp r1,#1;bne bright_fail;ldr r1,[r0,#20];cmp r1,#3;bne bright_fail;ldr r1,[r0,#4];cmp r1,#1;bne bright_fail;
            bic r0,r4,#63;add r1,r6,#63;bic r1,r1,#63;subs r1,r1,r0;movs r2,#2;movs r3,#2;{c('r12',0x10035AAC)}blx r12;cmp r0,#0;ble bright_fail;dsb;
            movs r6,#0;movs r7,#0;movs r8,#0;
            bright_row:movs r3,#0;
            bright_col:movs r0,#80;mul r0,r6,r0;adds r0,#39;mul r0,r5,r0;movs r1,#90;mul r1,r3,r1;adds r1,#44;add r0,r0,r1;add r0,r0,r4;ldr r0,[r0];
            and r1,r0,#255;lsrs r2,r0,#8;and r2,r2,#255;add r1,r1,r2;lsrs r2,r0,#16;and r2,r2,#255;add r1,r1,r2;lsrs r2,r0,#24;add r1,r1,r2;lsrs r1,r1,#2;
            cmp r1,#64;bhs bright_not_dark;adds r7,#1;bright_not_dark:movw r2,#192;cmp r1,r2;blo bright_next;adds r8,#1;
            bright_next:adds r3,#1;cmp r3,#8;blo bright_col;adds r6,#1;cmp r6,#6;blo bright_row;
            movs r0,#100;mul r7,r0,r7;movs r0,#48;sdiv r7,r7,r0;str r7,[r9,#48];
            movs r0,#100;mul r8,r0,r8;movs r0,#48;sdiv r8,r8,r0;str r8,[r9,#52];
            movs r0,#1;str r0,[r9,#56];pop {{r4-r8,pc}};
            bright_fail:movs r0,#0;str r0,[r9,#56];pop {{r4-r8,pc}};
            rect_line:push {{lr}};sub sp,#28;str r0,[sp];mov.w r12,#480;sub r12,r12,r1;sub r12,r12,r3;str r12,[sp,#4];str r2,[sp,#8];str r3,[sp,#12];str r7,[sp,#16];movs r0,#0;str r0,[sp,#20];str r0,[sp,#24];mov r0,sp;{n(rect)};add sp,#28;pop {{pc}};""", draw, SIZES['autolut_draw']))
        plan.overlay_draw_extras = list(getattr(plan, 'overlay_draw_extras', ())) + [draw]
    codes['autolut_open'] = f'''push {{r4,lr}};{call('ensure')}cmp r0,#0;beq done;{list_top(page_offset)}
        {call('autolut_page_labels')}movs r0,#2;{c('r1', PAGE_INDEX)}{n(UI_OPEN_PAGE)}
        {call('get')}{c('r1', page_offset)}add r0,r0,r1;
        AUTOLUT_IDS;ldr r1,[r1];{n(UI_FOCUS_ROW)}
        done:movs r0,#0;pop {{r4,pc}};'''
    return dict(page_offset=page_offset, state_offset=state_offset, allocation_size=state_offset + 80, codes=codes)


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
        indicator='Mode bar with scene pips (1 portrait..5 general); auto scene detection connected, camera-unverified.')


def save_settings(config):
    return serialize_config(config)


def restore_settings(words):
    return deserialize_config(words)
