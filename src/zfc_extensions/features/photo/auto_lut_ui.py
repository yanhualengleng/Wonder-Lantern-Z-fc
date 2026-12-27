# SPDX-License-Identifier: LicenseRef-Wonder-Lantern-Community
# Copyright (c) 2026 Parker and contributors
"""Automatic photo LUT configuration page."""

import struct

from ...assembly import assemble, constant as c, invoke as n
from ...host.photo_lut import SLOTS
from ..menu.slots import shared
from .auto_lut_config import AutoLutConfig
from .auto_lut_rules import Scene

PAGE_INDEX = 977
SCENES = tuple(Scene)
ROWS = 1 + len(SCENES)
# No free dedicated text-slot block remains (slots.py is full to 299), so this
# page shares the choice6 pool like plut/plutst/skin. Pool layout:
# title, six row slots, six mark slots. ROOT/CURRENT reuse the title slot
# (as photo_lut_ui does) until a dedicated block is verified on camera.
_POOL = shared('choice6', 'autolut')
TITLE_SLOT = ROOT_SLOT = CURRENT_SLOT = _POOL[0]
LABEL_SLOT = _POOL[1]
LABEL_SLOTS = tuple(_POOL[1:1 + ROWS])
MARK_SLOT = _POOL[1 + ROWS]
MARK_SLOTS = tuple(_POOL[1 + ROWS:1 + 2 * ROWS])
VALUE_SLOTS = LABEL_SLOTS
ROW_SLOTS = tuple(zip(LABEL_SLOTS, VALUE_SLOTS))
MODES = ('off', 'recommend', 'auto')
MODE_TEXT = ('关', '推荐', '自动')
SCENE_TEXT = tuple(scene.value for scene in SCENES)
SIZES = dict(autolut_get=96, autolut_labels=320, autolut_action=256,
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
    """Return the six displayed row values from AutoLutConfig."""
    return (MODES.index(config.mode), *(config.scene_slots[scene] for scene in SCENES))


def update_row(config, row, value):
    """Return a validated config with one menu row changed."""
    if type(row) is not int or not 0 <= row < ROWS:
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
    title = resources.alloc(TITLE, (TITLE, 'Auto photo LUT'))
    labels = plan.alloc(struct.pack('<6I', *(
        resources.alloc(s) for s in ('模式', *SCENE_TEXT))))
    modes = plan.alloc(struct.pack('<3I', *(resources.alloc(s) for s in MODE_TEXT)))
    values = plan.alloc(struct.pack('<17I', *(resources.alloc(s) for s in SLOTS)))
    call = lambda name: n(f[name])
    from ..sound.settings import settings_code
    persistence = settings_code(
        f, path, state_get='autolut_get', close='autolut_close', magic=MAGIC,
        enabled_offset=0, selected_offset=4, fd_offset=8,
        enabled_max=2, selected_max=0x1FFFFFF,
        load_sound=False, restore_enabled=True,
    )
    codes = {new: persistence[old] for old, new in (
        ('save_settings', 'autolut_save'), ('restore_settings', 'autolut_restore'),
        ('settings_close', 'autolut_close'))}
    codes['autolut_get'] = f'''push {{r4,lr}};{call('get')}cmp r0,#0;beq done;
        {c('r1', state_offset)}add r0,r0,r1;done:pop {{r4,pc}};'''
    codes.update({
        'autolut_labels': f'''push {{r4-r7,lr}};{c('r0', title)}movs r1,#{TITLE_SLOT};movs r2,#0;{call('text')}
            {call('autolut_get')}mov r4,r0;movs r5,#0;movs r6,#0;
            row:{c('r0', labels)}ldr r0,[r0,r5,lsl #2];add r1,r5,#{LABEL_SLOT};movs r2,#0;{call('text')}
            movs r7,#0;cmp r4,#0;beq put;cmp r5,#0;bne scene_read;ldr r7,[r4];b put;
            scene_read:subs r0,r5,#1;movs r1,#5;mul r0,r1,r0;ldr r1,[r4,#4];lsr r7,r1,r0;and r7,r7,#31;
            put:cmp r5,#0;bne slot;{c('r0', modes)}ldr r0,[r0,r7,lsl #2];b val;
            slot:{c('r0', values)}ldr r0,[r0,r7,lsl #2];val:ldr r1,={list(LABEL_SLOTS)!r};mov r2,r5,lsl #2;ldr r1,[r1,r2];movs r2,#0;{call('text')}
            adds r5,#1;cmp r5,#{ROWS};blo row;movs r0,#0;pop {{r4-r7,pc}};''',
        'autolut_action': f'''push {{r4-r7,lr}};mov r4,r0;ldrh r5,[r4,#22];ldrh r0,[r4,#24];add r5,r5,r0;
            {call('autolut_get')}cmp r0,#0;beq done;mov r6,r0;cmp r5,#0;bne slot;
            ldr r0,[r6];adds r0,#1;cmp r0,#3;blo mode;movs r0,#0;mode:str r0,[r6];b save;
            slot:subs r5,#1;ldr r1,[r6,#4];movs r2,#5;mul r2,r5,r2;movs r3,#31;lsl r3,r3,r2;
            ldr r0,[r6,#4];ands r0,r0,r3;mvns r3,r3;ands r1,r1,r3;lsr r0,r0,r2;adds r0,#1;
            cmp r0,#17;blo store;movs r0,#0;store:lsl r0,r0,r2;orrs r1,r0;str r1,[r6,#4];
            save:dmb ish;{call('autolut_save')}cmp r0,#1;beq refresh;mov r0,r4;{call('show_error')}b done;
            refresh:{call('autolut_labels')}mov r0,r4;{call('page_return')}done:movs r0,#0;pop {{r4-r7,pc}};''',
    })
    return dict(page_offset=page_offset, state_offset=state_offset, allocation_size=state_offset + 16, codes=codes)


def finish(plan, f, extension, _identifiers):
    for name, source in extension['codes'].items():
        plan.put(f[name], assemble(source, f[name], SIZES[name]))
    plan.features['auto_photo_lut_menu'] = dict(page_index=PAGE_INDEX, tag='WAU1', slots=list(SLOTS))


def save_settings(config):
    return serialize_config(config)


def restore_settings(words):
    return deserialize_config(words)
