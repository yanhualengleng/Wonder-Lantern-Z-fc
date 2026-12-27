# SPDX-License-Identifier: LicenseRef-Wonder-Lantern-Community
# Copyright (c) 2026 Parker and contributors
"""Composition guide toggle and live-view thirds overlay."""
import struct
from ...assembly import assemble, constant as c, invoke as n
from ..menu.slots import BLOCKS, shared_choice
from ..menu.ui import UI_FOCUS_ROW, UI_OPEN_PAGE, list_top

PAGE_INDEX = 989
LABELS = ('Off', 'On')
ROWS = len(LABELS)
DEFAULT = 0
TITLE_SLOT, LABEL_SLOT, MARK_SLOT = shared_choice('compguide')
ROOT_SLOT, CURRENT_SLOT = BLOCKS['compguide_root'][0], BLOCKS['compguide_value'][0]
MAGIC = 0x31474357  # WCG1
TITLE = 'Composition guide'
SIZES = dict(compguide_get=96, compguide_labels=384, compguide_page_labels=384,
             compguide_open=160, compguide_action=320, compguide_save=640,
             compguide_restore=640, compguide_close=128, compguide_draw=384)


def prepare(plan, f, resources, allocation_size):
    for name, size in SIZES.items():
        f[name] = plan.alloc(bytes(size))
    page_offset, state_offset = allocation_size, allocation_size + 44
    strings = {k: resources.alloc(v) for k, v in dict(title=TITLE, empty='', mark='*').items()}
    labels = plan.alloc(struct.pack(f'<{ROWS}I', *(resources.alloc(s) for s in LABELS)))
    path = plan.alloc(b'A:\\WL-COMPOSITION.CFG\0')
    call = lambda name: n(f[name])
    from ..sound.settings import settings_code
    persistence = settings_code(f, path, state_get='compguide_get', close='compguide_close',
        magic=MAGIC, enabled_offset=8, selected_offset=0, fd_offset=4,
        enabled_max=0, selected_max=ROWS - 1, load_sound=False)
    codes = {new: persistence[old] for old, new in (
        ('save_settings', 'compguide_save'), ('restore_settings', 'compguide_restore'),
        ('settings_close', 'compguide_close'))}
    codes['compguide_get'] = f'''push {{r4,lr}};{call('get')}cmp r0,#0;beq done;
        {c('r1', state_offset)}add r0,r0,r1;done:pop {{r4,pc}};'''
    codes['compguide_labels'] = f'''push {{r4-r6,lr}};
        {c('r0', strings['title'])}{c('r1', ROOT_SLOT)};movs r2,#0;{call('text')}
        {call('compguide_get')}movs r4,#0;cmp r0,#0;beq ready;ldr r4,[r0];cmp r4,#1;it hi;movhi r4,#0;
        ready:{c('r0', labels)}ldr r0,[r0,r4,lsl #2];{c('r1', CURRENT_SLOT)};movs r2,#0;{call('text')}
        movs r0,#0;pop {{r4-r6,pc}};'''
    codes['compguide_page_labels'] = f'''push {{r4-r6,lr}};
        {c('r0', strings['title'])}{c('r1', TITLE_SLOT)};movs r2,#0;{call('text')}
        {c('r0', strings['title'])}{c('r1', ROOT_SLOT)};movs r2,#0;{call('text')}
        {call('compguide_get')}movs r4,#0;cmp r0,#0;beq ready;ldr r4,[r0];cmp r4,#1;it hi;movhi r4,#0;
        ready:movs r5,#0;loop:{c('r0', labels)}ldr r0,[r0,r5,lsl #2];add r1,r5,#{LABEL_SLOT};movs r2,#0;{call('text')}
        {c('r0', strings['empty'])}cmp r5,r4;bne put;{c('r0', strings['mark'])}
        put:add r1,r5,#{MARK_SLOT};movs r2,#0;{call('text')};adds r5,#1;cmp r5,#{ROWS};bne loop;
        {c('r0', labels)}ldr r0,[r0,r4,lsl #2];{c('r1', CURRENT_SLOT)};movs r2,#0;{call('text')}
        movs r0,#0;pop {{r4-r6,pc}};'''
    codes['compguide_open'] = f'''push {{r4,lr}};{call('get')}{c('r1', page_offset)}add r0,r0,r1;{list_top(page_offset)}
        {call('compguide_page_labels')}movs r0,#2;{c('r1', PAGE_INDEX)}{n(UI_OPEN_PAGE)}
        {call('get')}{c('r1', page_offset)}add r0,r0,r1;ldr r1,[r1];{n(UI_FOCUS_ROW)}
        movs r0,#0;pop {{r4,pc}};'''
    codes['compguide_action'] = f'''push {{r4-r6,lr}};mov r4,r0;ldrh r5,[r4,#22];ldrh r0,[r4,#24];add r5,r5,r0;cmp r5,#1;bhi done;
        {call('compguide_get')}cmp r0,#0;beq done;str r5,[r0];dmb ish;{call('compguide_save')}
        mov r0,r4;{call('page_return')}done:movs r0,#0;pop {{r4-r6,pc}};'''
    if getattr(plan, 'overlay_available', False):
        draw = f['compguide_draw']
        enabled = f['compguide_get']
        rect = plan.profile.natives['vg_rect']
        geti, seti = plan.profile.natives['vg_geti'], plan.profile.natives['vg_seti']
        blend = plan.profile.data['vg_blend']
        blend_src = plan.profile.data['vg_blend_src']
        plan.put(draw, assemble(f'''push {{r4-r7,lr}};sub sp,#32;
            {n(enabled)}cmp r0,#0;beq done;ldr r0,[r0];cmp r0,#1;bne done;
            {c('r0', blend)}movs r1,#0;{n(geti)}mov r5,r0;{c('r0', blend_src)}movs r1,#0;{n(geti)}mov r6,r0;
            {c('r0', blend)}movs r1,#1;{c('r2', 1)}{n(seti)}{c('r0', blend_src)}movs r1,#1;{c('r2', 1)}{n(seti)}
            {c("r7", 0xA0FFFFFF)}
            movs r0,#239;movs r1,#0;movs r2,#2;movs r3,#480;bl rect_line;
            movw r0,#479;movs r1,#0;movs r2,#2;movs r3,#480;bl rect_line;
            movs r0,#0;movs r1,#159;movs r2,#720;movs r3,#2;bl rect_line;
            movs r0,#0;movw r1,#319;movs r2,#720;movs r3,#2;bl rect_line;
            movs r0,#350;movs r1,#230;movs r2,#20;movs r3,#2;bl rect_line;
            movs r0,#350;movs r1,#248;movs r2,#20;movs r3,#2;bl rect_line;
            movs r0,#350;movs r1,#232;movs r2,#2;movs r3,#16;bl rect_line;
            movs r0,#368;movs r1,#232;movs r2,#2;movs r3,#16;bl rect_line;
            {c('r0', blend)}mov r1,r5;{c('r2', 1)}{n(seti)}{c('r0', blend_src)}mov r1,r6;{c('r2', 1)}{n(seti)}
            done:add sp,#32;pop {{r4-r7,pc}};
            rect_line:push {{lr}};sub sp,#28;str r0,[sp];mov.w r12,#480;sub r12,r12,r1;sub r12,r12,r3;str r12,[sp,#4];str r2,[sp,#8];str r3,[sp,#12];str r7,[sp,#16];movs r0,#0;str r0,[sp,#20];str r0,[sp,#24];mov r0,sp;{n(rect)};add sp,#28;pop {{pc}};
        ''', draw, SIZES['compguide_draw']))
        plan.overlay_draw_extras = list(getattr(plan, 'overlay_draw_extras', ())) + [draw]
    return dict(page_offset=page_offset, state_offset=state_offset,
                allocation_size=state_offset + 16, codes=codes)


def finish(plan, f, extension, identifiers):
    ids = plan.alloc(struct.pack(f'<{ROWS}I', *identifiers))
    extension['codes']['compguide_open'] = extension['codes']['compguide_open'].replace(
        'ldr r1,[r1];', f'{c("r1", ids)}ldr r1,[r1];')
    for name, source in extension['codes'].items():
        plan.put(f[name], assemble(source, f[name], SIZES[name]))
    plan.features['composition_guide'] = dict(default='Off', page_index=PAGE_INDEX,
        page_offset=extension['page_offset'], state_offset=extension['state_offset'],
        settings_file='ZFC/WL.CFG (tag WCG1)', functions={k: hex(f[k] | 1) for k in SIZES})
