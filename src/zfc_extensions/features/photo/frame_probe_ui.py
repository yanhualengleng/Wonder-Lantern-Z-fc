# SPDX-License-Identifier: LicenseRef-Wonder-Lantern-Community
# Copyright (c) 2026 Parker and contributors
"""G1 frame-probe experiment: sample the LCD luma plane into an overlay thumbnail.

Read-only. The descriptor/gating path mirrors modules/af_tracker/af_tracker.c
(frame()/readable()/smp_ok(), LCD descriptor 0x20144000, 720x480 Y plane),
which is existing in-project evidence; this preset's sampling and drawing are
not camera-verified. Default Off; experimental preset only.
"""
import struct
from ...assembly import assemble, constant as c, invoke as n
from ..menu.slots import BLOCKS, shared_choice
from ..menu.ui import UI_FOCUS_ROW, UI_OPEN_PAGE, list_top, liveview_gate

PAGE_INDEX = 990
LABELS = ('Off', 'On')
ROWS = len(LABELS)
DEFAULT = 0
TITLE_SLOT, LABEL_SLOT, MARK_SLOT = shared_choice('frameprobe')
ROOT_SLOT, CURRENT_SLOT = BLOCKS['frameprobe_root'][0], BLOCKS['frameprobe_value'][0]
MAGIC = 0x31504657  # WFP1
TITLE = 'Frame probe (G1)'
GRID_COLS, GRID_ROWS = 8, 6           # 90x80 cells over 720x480
SAMPLE_INTERVAL_MS = 1000              # 1 Hz sampling
DRAW_INTERVAL_MS = 200
SIZES = dict(frameprobe_get=96, frameprobe_labels=384, frameprobe_page_labels=384,
             frameprobe_open=160, frameprobe_action=320, frameprobe_save=640,
             frameprobe_restore=640, frameprobe_close=128, frameprobe_draw=2560)
# Runtime state (after the 16-byte settings state): last_ms, count, status,
# elapsed_ms, then GRID_COLS*GRID_ROWS luma bytes.
RUNTIME_BYTES = 16 + GRID_COLS * GRID_ROWS + 20
# Readable RAM ranges from af_tracker.c readable(): (base, size) x4. The draw
# assembly is generated from this table; readable_ram() mirrors its branches.
RAM_RANGES = ((0xC0000000, 0x0E9E0000), (0xCEA00000, 0x063CB400),
              (0xD4E00000, 0x107E8000), (0xE5600000, 0x1A2EB400))


def readable_ram(start, end):
    return any(base <= start and end <= base + size for base, size in RAM_RANGES)


def prepare(plan, f, resources, allocation_size):
    for name, size in SIZES.items():
        f[name] = plan.alloc(bytes(size))
    page_offset, state_offset = allocation_size, allocation_size + 44
    runtime_offset = state_offset + 16
    strings = {k: resources.alloc(v) for k, v in dict(title=TITLE, empty='', mark='*').items()}
    labels = plan.alloc(struct.pack(f'<{ROWS}I', *(resources.alloc(s) for s in LABELS)))
    path = plan.alloc(b'A:\\WL-FRAMEPROBE.CFG\0')
    call = lambda name: n(f[name])
    from ..sound.settings import settings_code
    persistence = settings_code(f, path, state_get='frameprobe_get', close='frameprobe_close',
        magic=MAGIC, enabled_offset=0, selected_offset=0, fd_offset=4,
        enabled_max=ROWS - 1, selected_max=ROWS - 1, load_sound=False)
    codes = {new: persistence[old] for old, new in (
        ('save_settings', 'frameprobe_save'), ('restore_settings', 'frameprobe_restore'),
        ('settings_close', 'frameprobe_close'))}
    codes['frameprobe_get'] = f'''push {{r4,lr}};{call('get')}cmp r0,#0;beq done;
        {c('r1', state_offset)}add r0,r0,r1;done:pop {{r4,pc}};'''
    codes['frameprobe_labels'] = f'''push {{r4-r6,lr}};
        {c('r0', strings['title'])}{c('r1', ROOT_SLOT)};movs r2,#0;{call('text')}
        {call('frameprobe_get')}movs r4,#0;cmp r0,#0;beq ready;ldr r4,[r0];cmp r4,#1;it hi;movhi r4,#0;
        ready:{c('r0', labels)}ldr r0,[r0,r4,lsl #2];{c('r1', CURRENT_SLOT)};movs r2,#0;{call('text')}
        movs r0,#0;pop {{r4-r6,pc}};'''
    codes['frameprobe_page_labels'] = f'''push {{r4-r6,lr}};
        {c('r0', strings['title'])}{c('r1', TITLE_SLOT)};movs r2,#0;{call('text')}
        {c('r0', strings['title'])}{c('r1', ROOT_SLOT)};movs r2,#0;{call('text')}
        {call('frameprobe_get')}movs r4,#0;cmp r0,#0;beq ready;ldr r4,[r0];cmp r4,#1;it hi;movhi r4,#0;
        ready:movs r5,#0;loop:{c('r0', labels)}ldr r0,[r0,r5,lsl #2];add r1,r5,#{LABEL_SLOT};movs r2,#0;{call('text')}
        {c('r0', strings['empty'])}cmp r5,r4;bne put;{c('r0', strings['mark'])}
        put:add r1,r5,#{MARK_SLOT};movs r2,#0;{call('text')};adds r5,#1;cmp r5,#{ROWS};bne loop;
        {c('r0', labels)}ldr r0,[r0,r4,lsl #2];{c('r1', CURRENT_SLOT)};movs r2,#0;{call('text')}
        movs r0,#0;pop {{r4-r6,pc}};'''
    codes['frameprobe_open'] = f'''push {{r4,lr}};{call('get')}{c('r1', page_offset)}add r0,r0,r1;{list_top(page_offset)}
        {call('frameprobe_page_labels')}movs r0,#2;{c('r1', PAGE_INDEX)}{n(UI_OPEN_PAGE)}
        {call('get')}{c('r1', page_offset)}add r0,r0,r1;ldr r1,[r1];{n(UI_FOCUS_ROW)}
        movs r0,#0;pop {{r4,pc}};'''
    codes['frameprobe_action'] = f'''push {{r4-r6,lr}};mov r4,r0;ldrh r5,[r4,#22];ldrh r0,[r4,#24];add r5,r5,r0;cmp r5,#1;bhi done;
        {call('frameprobe_get')}cmp r0,#0;beq done;str r5,[r0];dmb ish;{call('frameprobe_save')}
        mov r0,r4;{call('page_return')}done:movs r0,#0;pop {{r4-r6,pc}};'''
    if getattr(plan, 'overlay_available', False):
        draw = f['frameprobe_draw']
        enabled = f['frameprobe_get']
        rect = plan.profile.natives['vg_rect']
        geti, seti = plan.profile.natives['vg_geti'], plan.profile.natives['vg_seti']
        blend = plan.profile.data['vg_blend']
        blend_src = plan.profile.data['vg_blend_src']
        ms_clock = plan.profile.data['ms_clock']
        # RAM readable ranges from af_tracker.c readable(): (base, size) x4.
        ram = RAM_RANGES
        ram_checks = ''.join(
            f"{c('r0', base)}cmp r4,r0;blo ram_next{i};"
            f"{c('r0', base + size)}cmp r6,r0;bls ram_ok;ram_next{i}:"
            for i, (base, size) in enumerate(ram))
        plan.put(draw, assemble(f'''push {{r4-r11,lr}};sub sp,#32;{liveview_gate(plan.profile.data)}
            {n(enabled)}cmp r0,#0;beq done;mov r4,r0;ldr r0,[r4];cmp r0,#1;bne done;
            add r9,r4,#16;
            {c('r0', ms_clock)}ldr r10,[r0];
            ldr r0,[r9,#0];subs r0,r10,r0;movw r1,#{SAMPLE_INTERVAL_MS};cmp r0,r1;blo maybe_draw;
            str r10,[r9,#0];
            {c('r4', 0x20144000)}
            ldr r0,[r4,#0x204];uxth r1,r0;movw r2,#720;cmp r1,r2;bne probe_fail;
            lsrs r1,r0,#16;movw r2,#480;cmp r1,r2;bne probe_fail;
            ldr r0,[r4,#0x260];lsrs r0,r0,#8;and r0,r0,#3;
            add r0,r4,r0,lsl #2;ldr r4,[r0,#0x210];
            {c('r0', 0x20144240)}ldr r5,[r0];
            movw r0,#720;cmp r5,r0;blo probe_fail;movw r0,#2048;cmp r5,r0;bhi probe_fail;
            orr r0,r4,r5;tst r0,#3;bne probe_fail;
            movw r0,#480;mul r0,r5,r0;add r6,r4,r0;
            {ram_checks}
            b probe_fail;
            ram_ok:
            {c('r0', 0xC2A2EC10)}ldr r1,[r0];cmp r1,#1;bne probe_fail;
            ldr r1,[r0,#20];cmp r1,#3;bne probe_fail;
            ldr r1,[r0,#4];cmp r1,#1;bne probe_fail;
            {c('r0', 0xC18EBAFC)}ldr r1,[r0];cmp r1,#2;bne probe_fail;
            {c('r0', 0xC2A126D8)}ldr r1,[r0];{c('r2', 0x100527A8)}cmp r1,r2;bne probe_fail;
            bic r0,r4,#63;add r1,r6,#63;bic r1,r1,#63;subs r1,r1,r0;
            movs r2,#2;movs r3,#2;{c('r12', 0x10035AAC)}blx r12;
            cmp r0,#0;ble probe_fail;
            dsb;
            add r8,r9,#16;movs r6,#0;
            sample_row:movs r7,#0;
            sample_col:movs r0,#80;mul r0,r6,r0;adds r0,#39;mul r0,r5,r0;
            movs r1,#90;mul r1,r7,r1;adds r1,#44;add r0,r0,r1;add r0,r0,r4;
            ldr r0,[r0];
            and r1,r0,#255;lsrs r2,r0,#8;and r2,r2,#255;add r1,r1,r2;
            lsrs r2,r0,#16;and r2,r2,#255;add r1,r1,r2;
            lsrs r2,r0,#24;add r1,r1,r2;lsrs r1,r1,#2;
            strb r1,[r8];adds r8,#1;adds r7,#1;cmp r7,#{GRID_COLS};blo sample_col;
            adds r6,#1;cmp r6,#{GRID_ROWS};blo sample_row;
            {c('r0', ms_clock)}ldr r0,[r0];subs r0,r0,r10;str r0,[r9,#12];
            ldr r0,[r9,#4];adds r0,#1;str r0,[r9,#4];
            movs r0,#1;str r0,[r9,#8];b draw_cached;
            probe_fail:movs r0,#2;str r0,[r9,#8];
            maybe_draw:ldr r0,[r9,#64];subs r0,r10,r0;cmp r0,#200;blo done;
            draw_cached:str r10,[r9,#64];
            {c('r0', blend)}movs r1,#0;{n(geti)}str r0,[sp,#0];{c('r0', blend_src)}movs r1,#0;{n(geti)}str r0,[sp,#4];
            {c('r0', blend)}movs r1,#1;{c('r2', 1)}{n(seti)}{c('r0', blend_src)}movs r1,#1;{c('r2', 1)}{n(seti)}
            ldr r0,[r9,#8];cmp r0,#1;bne status_bar;
            add r8,r9,#16;movs r6,#0;
            draw_row:movs r11,#0;
            draw_col:ldrb r0,[r8];adds r8,#1;
            orr r7,r0,r0,lsl #8;orr r7,r7,r0,lsl #16;{c('r0', 0xFF000000)}orr r7,r7,r0;
            movs r0,#20;mul r0,r11,r0;adds r0,#8;
            movs r1,#20;mul r1,r6,r1;adds r1,#8;
            movs r2,#19;movs r3,#19;bl rect_line;
            adds r11,#1;cmp r11,#{GRID_COLS};blo draw_col;
            adds r6,#1;cmp r6,#{GRID_ROWS};blo draw_row;
            b bars;
            status_bar:{c('r7', 0xFFFF0000)}movs r0,#8;movs r1,#8;movw r2,#252;movs r3,#12;bl rect_line;
            bars:{c('r7', 0xFF00FF88)}
            ldr r0,[r9,#4];and r0,r0,#63;lsl r0,r0,#2;adds r0,#4;mov r2,r0;
            movs r0,#8;movs r1,#136;movs r3,#8;bl rect_line;
            {c('r7', 0xFFFFCC00)}
            ldr r0,[r9,#12];cmp r0,#50;bls elapsed_ok;movs r0,#50;elapsed_ok:lsl r0,r0,#2;adds r0,#4;mov r2,r0;
            movs r0,#8;movs r1,#148;movs r3,#8;bl rect_line;
            {c('r0', blend)}ldr r1,[sp,#0];{c('r2', 1)}{n(seti)}{c('r0', blend_src)}ldr r1,[sp,#4];{c('r2', 1)}{n(seti)}
            done:add sp,#32;pop {{r4-r11,pc}};
            rect_line:push {{lr}};sub sp,#28;str r0,[sp];mov.w r12,#480;sub r12,r12,r1;sub r12,r12,r3;str r12,[sp,#4];str r2,[sp,#8];str r3,[sp,#12];str r7,[sp,#16];movs r0,#0;str r0,[sp,#20];str r0,[sp,#24];mov r0,sp;{n(rect)};add sp,#28;pop {{pc}};
        ''', draw, SIZES['frameprobe_draw']))
        plan.overlay_draw_extras = list(getattr(plan, 'overlay_draw_extras', ())) + [draw]
    return dict(page_offset=page_offset, state_offset=state_offset,
                allocation_size=runtime_offset + RUNTIME_BYTES, codes=codes)


def finish(plan, f, extension, identifiers):
    ids = plan.alloc(struct.pack(f'<{ROWS}I', *identifiers))
    extension['codes']['frameprobe_open'] = extension['codes']['frameprobe_open'].replace(
        'ldr r1,[r1];', f'{c("r1", ids)}ldr r1,[r1];')
    for name, source in extension['codes'].items():
        plan.put(f[name], assemble(source, f[name], SIZES[name]))
    plan.features['frame_probe'] = dict(default='Off', page_index=PAGE_INDEX,
        page_offset=extension['page_offset'], state_offset=extension['state_offset'],
        settings_file='ZFC/WL.CFG (tag WFP1)', camera_verified=False,
        functions={k: hex(f[k] | 1) for k in SIZES})
