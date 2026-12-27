# SPDX-License-Identifier: LicenseRef-Wonder-Lantern-Community
# Copyright (c) 2026 Parker and contributors
"""Composition guide toggle and live-view thirds overlay."""
import struct
from ...assembly import assemble, constant as c, invoke as n
from . import composition_guide_logic as logic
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
             compguide_restore=640, compguide_close=128, compguide_draw=1280)


def prepare(plan, f, resources, allocation_size):
    for name, size in SIZES.items():
        f[name] = plan.alloc(bytes(size))
    page_offset, state_offset = allocation_size, allocation_size + 44
    runtime_offset = state_offset + 16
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
        ms_clock = plan.profile.data['ms_clock']
        table = 0xC2597990
        plan.put(draw, assemble(f'''push {{r4-r11,lr}};sub sp,#32;
            {n(enabled)}cmp r0,#0;beq done;mov r4,r0;ldr r0,[r4];cmp r0,#1;bne done;
            add r9,r4,#16;
            {c('r0', blend)}movs r1,#0;{n(geti)}str r0,[sp,#0];{c('r0', blend_src)}movs r1,#0;{n(geti)}str r0,[sp,#4];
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
            ldr r0,[r9,#0];adds r0,#1;str r0,[r9,#0];
            {c('r0', ms_clock)}ldr r10,[r0];str r10,[r9,#4];
            {c('r4', table)}ldr r5,[r4,#0x38];
            cmp r5,#0;blt unavailable;cmp r5,#8;bgt unavailable;
            cmp r5,#0;beq no_face;
            movs r0,#2;str r0,[r9,#8];str r5,[r9,#12];
            movs r0,#0;str r0,[r9,#20];
            cmp r5,#4;bls copy_n;movs r5,#4;copy_n:mov r6,r5;
            add r4,r4,#0x3c;movs r5,#0;
            face_copy:cmp r5,r6;bhs copy_done;
            ldrsh r0,[r4,#0x3a];cmp r0,#0;ble face_center;
            ldrsh r0,[r4,#0x36];movw r12,#{logic.X_MUL};mul r0,r12;asrs r0,r0,#8;adds r0,#{logic.X_ADD};
            ldrsh r2,[r4,#0x38];movw r12,#{logic.Y_MUL};mul r2,r12;asrs r2,r2,#8;adds r2,#{logic.Y_ADD};
            movs r3,#{logic.EYE_HALF};movs r8,#1;b face_store;
            face_center:ldrsh r0,[r4,#6];movw r12,#{logic.X_MUL};mul r0,r12;asrs r0,r0,#8;adds r0,#{logic.X_ADD};
            ldrsh r2,[r4,#8];movw r12,#{logic.Y_MUL};mul r2,r12;asrs r2,r2,#8;adds r2,#{logic.Y_ADD};
            ldrsh r3,[r4,#10];movw r12,#{logic.FACE_HALF_MUL};mul r3,r12;asrs r3,r3,#8;adds r3,#{logic.FACE_HALF_ADD};
            movs r8,#0;
            face_store:add r12,r9,#24;add r12,r12,r5,lsl #4;
            strh r0,[r12];strh r2,[r12,#2];strh r3,[r12,#4];strh r8,[r12,#6];
            add r4,#0x40;adds r5,#1;b face_copy;
            copy_done:ldr r5,[r9,#12];cmp r5,#1;bhi draw_multi;
            ldr r0,[r9,#16];subs r0,r10,r0;cmp r0,#{logic.GEOMETRY_INTERVAL_MS};blo draw_single;
            str r10,[r9,#16];
            add r4,r9,#24;ldrh r0,[r4];ldrh r1,[r4,#2];
            movw r2,#360;cmp r0,r2;bls tx240;movw r2,#480;b tx_done;tx240:movs r2,#240;tx_done:str r2,[r9,#88];
            movs r2,#240;cmp r1,r2;bls ty160;movw r2,#320;b ty_done;ty160:movs r2,#160;ty_done:str r2,[r9,#92];
            ldr r2,[r9,#88];subs r2,r0,r2;it lt;rsblt r2,r2,#0;
            ldr r3,[r9,#92];subs r3,r1,r3;it lt;rsblt r3,r3,#0;
            cmp r2,#36;bhi dev_enter;cmp r3,#24;bhi dev_enter;
            cmp r2,#21;blo dev_align;cmp r3,#14;bhs draw_single;
            dev_align:movs r0,#1;str r0,[r9,#96];b draw_single;
            dev_enter:movs r0,#0;str r0,[r9,#96];
            draw_single:ldr r0,[r9,#88];cmp r0,#0;beq static_done;
            ldr r0,[r9,#96];cmp r0,#0;beq colour_warn;{c("r7", 0xFF00BBAA)}b colour_done;
            colour_warn:{c("r7", 0xFFFFCC00)}colour_done:
            ldr r0,[r9,#88];subs r0,#6;ldr r1,[r9,#92];subs r1,#6;movs r2,#12;movs r3,#2;bl rect_line;
            ldr r0,[r9,#88];subs r0,#6;ldr r1,[r9,#92];adds r1,#4;movs r2,#12;movs r3,#2;bl rect_line;
            ldr r0,[r9,#88];subs r0,#6;ldr r1,[r9,#92];subs r1,#4;movs r2,#2;movs r3,#8;bl rect_line;
            ldr r0,[r9,#88];adds r0,#4;ldr r1,[r9,#92];subs r1,#4;movs r2,#2;movs r3,#8;bl rect_line;
            movs r5,#0;bl corner_marks;
            add r4,r9,#24;ldrh r1,[r4,#2];ldrh r2,[r4,#4];subs r1,r1,r2;
            cmp r1,#24;blo headroom;cmp r1,#96;bls static_done;
            headroom:{c("r7", 0xFFFFCC00)}movw r0,#320;movs r1,#4;movs r2,#80;movs r3,#4;bl rect_line;b static_done;
            draw_multi:{c("r7", 0xFF00BBAA)}movs r5,#0;
            multi_loop:cmp r5,r6;bhs static_done;bl corner_marks;adds r5,#1;b multi_loop;
            no_face:movs r0,#1;str r0,[r9,#8];
            ldr r0,[r9,#20];adds r0,#1;str r0,[r9,#20];cmp r0,#2;bhs clear_dyn;
            ldr r5,[r9,#12];cmp r5,#1;beq draw_single;cmp r5,#1;bhi multi_cached;b static_done;
            multi_cached:mov r6,r5;cmp r6,#4;bls draw_multi;movs r6,#4;b draw_multi;
            unavailable:movs r0,#0;str r0,[r9,#8];str r0,[r9,#20];
            ldr r0,[r9,#16];cmp r0,#0;beq clear_dyn;
            subs r0,r10,r0;movw r1,#{logic.SNAPSHOT_MAX_AGE_MS};cmp r0,r1;bhi clear_dyn;
            ldr r5,[r9,#12];cmp r5,#1;beq draw_single;cmp r5,#1;bhi multi_cached;b static_done;
            clear_dyn:movs r0,#0;str r0,[r9,#12];str r0,[r9,#88];b static_done;
            corner_marks:push {{r5,lr}};
            add r4,r9,#24;add r4,r4,r5,lsl #4;
            ldrh r0,[r4];ldrh r1,[r4,#2];ldrh r2,[r4,#4];sub r0,r0,r2;sub r1,r1,r2;movs r2,#12;movs r3,#2;bl rect_line;
            add r4,r9,#24;ldr r5,[sp];add r4,r4,r5,lsl #4;
            ldrh r0,[r4];ldrh r1,[r4,#2];ldrh r2,[r4,#4];add r0,r0,r2;subs r0,#12;sub r1,r1,r2;movs r2,#12;movs r3,#2;bl rect_line;
            add r4,r9,#24;ldr r5,[sp];add r4,r4,r5,lsl #4;
            ldrh r0,[r4];ldrh r1,[r4,#2];ldrh r2,[r4,#4];sub r0,r0,r2;add r1,r1,r2;subs r1,#2;movs r2,#12;movs r3,#2;bl rect_line;
            add r4,r9,#24;ldr r5,[sp];add r4,r4,r5,lsl #4;
            ldrh r0,[r4];ldrh r1,[r4,#2];ldrh r2,[r4,#4];add r0,r0,r2;subs r0,#12;add r1,r1,r2;subs r1,#2;movs r2,#12;movs r3,#2;bl rect_line;
            pop {{r5,pc}};
            static_done:{c('r0', blend)}ldr r1,[sp,#0];{c('r2', 1)}{n(seti)}{c('r0', blend_src)}ldr r1,[sp,#4];{c('r2', 1)}{n(seti)}
            done:add sp,#32;pop {{r4-r11,pc}};
            rect_line:push {{lr}};sub sp,#28;str r0,[sp];mov.w r12,#480;sub r12,r12,r1;sub r12,r12,r3;str r12,[sp,#4];str r2,[sp,#8];str r3,[sp,#12];str r7,[sp,#16];movs r0,#0;str r0,[sp,#20];str r0,[sp,#24];mov r0,sp;{n(rect)};add sp,#28;pop {{pc}};
        ''', draw, SIZES['compguide_draw']))
        plan.overlay_draw_extras = list(getattr(plan, 'overlay_draw_extras', ())) + [draw]
    return dict(page_offset=page_offset, state_offset=state_offset,
                allocation_size=runtime_offset + 128, codes=codes)


def finish(plan, f, extension, identifiers):
    ids = plan.alloc(struct.pack(f'<{ROWS}I', *identifiers))
    extension['codes']['compguide_open'] = extension['codes']['compguide_open'].replace(
        'ldr r1,[r1];', f'{c("r1", ids)}ldr r1,[r1];')
    for name, source in extension['codes'].items():
        plan.put(f[name], assemble(source, f[name], SIZES[name]))
    plan.features['composition_guide'] = dict(default='Off', page_index=PAGE_INDEX,
        page_offset=extension['page_offset'], state_offset=extension['state_offset'],
        settings_file='ZFC/WL.CFG (tag WCG1)', functions={k: hex(f[k] | 1) for k in SIZES})
