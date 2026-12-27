# SPDX-License-Identifier: LicenseRef-Wonder-Lantern-Community
# Copyright (c) 2026 Parker and contributors
"""Fn-hold + dial photo LUT slot cycling toggle page for Nikon Z fc C 1.81.

Experimental, Off by default. When enabled, holding the body Fn button on the
photo shooting screen and turning the front/rear dial cycles the photo LUT
slot (see iso_double_click.py, which owns the switch-message dequeue hook).
The selection persists in ZFC/WL.CFG under tag WFL1. Root/current text slots
reuse the fnkey4 (115) / fn_plut (288) reservations; page index 992 and both
slots are not camera-verified.
"""
import struct

from ...assembly import assemble, constant as c, invoke as n
from ..menu.slots import BLOCKS, shared_choice
from ..menu.ui import UI_FOCUS_ROW, UI_OPEN_PAGE, list_top

PAGE_INDEX = 992
OFF, ON = 0, 1
LABELS = ('Off', 'Fn + dial')
ROWS = len(LABELS)
DEFAULT = OFF
TITLE_SLOT, LABEL_SLOT, MARK_SLOT = shared_choice('fnlut')
ROOT_SLOT, CURRENT_SLOT = BLOCKS['fnkey4'][0], BLOCKS['fn_plut'][0]
MAGIC = 0x314C4657  # WFL1
TITLE = 'Fn + dial: Photo LUT'
DIRTY = 16  # state: LUT slot changed by gesture, save pending on Fn release
SIZES = dict(
    fnlut_get=96, fnlut_choice=96, fnlut_labels=384, fnlut_page_labels=384,
    fnlut_open=160, fnlut_action=320, fnlut_save=640, fnlut_restore=640, fnlut_close=128,
)


def prepare(plan, f, resources, allocation_size):
    for name, size in SIZES.items():
        f[name] = plan.alloc(bytes(size))
    page_offset, state_offset = allocation_size, allocation_size + 44
    title = resources.alloc(TITLE, ('Fn+拨盘: 照片 LUT', 'Fn+撥盤: 照片 LUT'))
    strings = {k: resources.alloc(v) for k, v in dict(empty='', mark='*').items()}
    labels = plan.alloc(struct.pack(f'<{ROWS}I', *(
        resources.alloc(en, zh) for en, zh in
        (('Off', ('关', '關')), ('Fn + dial', ('Fn+拨盘', 'Fn+撥盤'))))))
    path = plan.alloc(b'A:\\ZFC\\WL.CFG\0')
    call = lambda name: n(f[name])
    from ..sound.settings import settings_code
    persistence = settings_code(
        f, path, state_get='fnlut_get', close='fnlut_close',
        magic=MAGIC, enabled_offset=8, selected_offset=0, fd_offset=4,
        enabled_max=0, selected_max=ROWS - 1, load_sound=False,
    )
    codes = {new: persistence[old] for old, new in (
        ('save_settings', 'fnlut_save'), ('restore_settings', 'fnlut_restore'),
        ('settings_close', 'fnlut_close'),
    )}
    codes['fnlut_get'] = f'''push {{r4,lr}};{call('get')}cmp r0,#0;beq done;
        {c('r1', state_offset)}add r0,r0,r1;done:pop {{r4,pc}};'''
    codes['fnlut_choice'] = f'''push {{r4,lr}};{call('ensure')}
        {call('fnlut_get')}movs r4,#{DEFAULT};cmp r0,#0;beq done;
        ldr r4,[r0];cmp r4,#{ROWS - 1};it hi;movhi r4,#{DEFAULT};
        done:mov r0,r4;pop {{r4,pc}};'''
    codes['fnlut_labels'] = f'''push {{r4-r6,lr}};
        {c('r0', title)}{c('r1', ROOT_SLOT)};movs r2,#0;{call('text')}
        {call('fnlut_get')}movs r4,#0;cmp r0,#0;beq ready;ldr r4,[r0];cmp r4,#{ROWS - 1};it hi;movhi r4,#0;
        ready:
        {c('r0', labels)}ldr r0,[r0,r4,lsl #2];{c('r1', CURRENT_SLOT)};movs r2,#0;{call('text')}
        movs r0,#0;pop {{r4-r6,pc}};'''
    codes['fnlut_page_labels'] = f'''push {{r4-r6,lr}};
        {c('r0', title)}{c('r1', TITLE_SLOT)};movs r2,#0;{call('text')}
        {c('r0', title)}{c('r1', ROOT_SLOT)};movs r2,#0;{call('text')}
        {call('fnlut_get')}movs r4,#0;cmp r0,#0;beq ready;ldr r4,[r0];cmp r4,#{ROWS - 1};it hi;movhi r4,#0;
        ready:movs r5,#0;
        loop:{c('r0', labels)}ldr r0,[r0,r5,lsl #2];add r1,r5,#{LABEL_SLOT};movs r2,#0;{call('text')}
        {c('r0', strings['empty'])}cmp r5,r4;bne put;{c('r0', strings['mark'])}
        put:add r1,r5,#{MARK_SLOT};movs r2,#0;{call('text')}
        adds r5,#1;cmp r5,#{ROWS};bne loop;
        {c('r0', labels)}ldr r0,[r0,r4,lsl #2];{c('r1', CURRENT_SLOT)};movs r2,#0;{call('text')}
        movs r0,#0;pop {{r4-r6,pc}};'''
    codes['fnlut_open'] = f'''push {{r4,lr}};{call('ensure')}cmp r0,#0;beq done;{list_top(page_offset)}
        {call('fnlut_page_labels')}movs r0,#2;{c('r1', PAGE_INDEX)}{n(UI_OPEN_PAGE)}
        {call('get')}{c('r1', page_offset)}add r0,r0,r1;
        FNLUT_IDS;ldr r1,[r1];{n(UI_FOCUS_ROW)}
        done:movs r0,#0;pop {{r4,pc}};'''
    codes['fnlut_action'] = f'''push {{r4-r6,lr}};mov r4,r0;
        ldrh r5,[r4,#22];ldrh r0,[r4,#24];add r5,r5,r0;cmp r5,#{ROWS - 1};bhi done;
        {call('fnlut_get')}cmp r0,#0;beq done;str r5,[r0];movs r1,#0;str r1,[r0,#{DIRTY}];dmb ish;
        {call('fnlut_save')}cmp r0,#1;beq root;
        mov r0,r4;{call('show_error')}b done;
        root:mov r0,r4;{call('page_return')}
        done:movs r0,#0;pop {{r4-r6,pc}};'''
    plan.fnlut_get = f['fnlut_get']
    plan.fnlut_choice = f['fnlut_choice']
    return dict(page_offset=page_offset, state_offset=state_offset,
                allocation_size=state_offset + 32, codes=codes)


def finish(plan, f, extension, identifiers):
    ids = plan.alloc(struct.pack(f'<{ROWS}I', *identifiers))
    extension['codes']['fnlut_open'] = extension['codes']['fnlut_open'].replace('FNLUT_IDS;', c('r1', ids))
    for name, source in extension['codes'].items():
        plan.put(f[name], assemble(source, f[name], SIZES[name]))
    plan.features['fn_lut_dial_control'] = dict(
        default='Off', page_index=PAGE_INDEX, page_offset=extension['page_offset'],
        state_offset=extension['state_offset'], settings_file='ZFC/WL.CFG (tag WFL1)',
        selections={'0': 'Off', '1': 'Fn + dial'},
        gesture='Fn hold + front/rear dial cycles photo LUT slot (OFF..16, empty slots skipped)',
        root_slot=ROOT_SLOT, current_slot=CURRENT_SLOT,
        choice=hex(f['fnlut_choice'] | 1), functions={k: hex(f[k] | 1) for k in SIZES},
        camera_verified=False,
    )
