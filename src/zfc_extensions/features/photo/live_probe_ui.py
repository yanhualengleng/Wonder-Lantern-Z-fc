# SPDX-License-Identifier: LicenseRef-Wonder-Lantern-Community
# Copyright (c) 2026 Parker and contributors
"""Live-probe L0 experiment: read-only live-view state strip (no pixel reads).

Samples at 2 Hz, only inside liveview_gate: LCD frame descriptor width/
height/pitch (descriptor 0x20144000, same read path frame_probe_ui uses,
but the Y plane itself is never read, so no SMP/cache-invalidate step),
photo/video mode property 0xC2525C40 (aspect/mask.py evidence: 0 in photo
mode, non-zero in video/playback) and half-press word 0xC237FD80
(modules/af_tracker HALF). Nothing is written to camera memory, no layout
switch, no encoder, no file writes beyond the menu toggle's own settings
save. Default Off; experimental preset only; not camera-verified.
Unlocated items (frame-source switch, memory pool) are not guessed: the
strip shows a grey "unlocated" cell for them. See docs/live-probe.md.
"""
import struct
from ...assembly import assemble, constant as c, invoke as n
from ..menu.slots import BLOCKS, shared_choice
from ..menu.ui import UI_FOCUS_ROW, UI_OPEN_PAGE, list_top, liveview_gate

PAGE_INDEX = 995  # 990 frameprobe, 991 compguide, 992 fnlut; 993/994 parallel lines
LABELS = ('Off', 'On')
ROWS = len(LABELS)
DEFAULT = 0
TITLE_SLOT, LABEL_SLOT, MARK_SLOT = shared_choice('liveprobe')
ROOT_SLOT, CURRENT_SLOT = BLOCKS['liveprobe_root'][0], BLOCKS['liveprobe_value'][0]
MAGIC = 0x31564C57  # WLV1 (new tag; not WLP1/WCL1)
TITLE = 'Live probe (L0)'
SAMPLE_INTERVAL_MS = 500               # 2 Hz sampling (hard cap)
DRAW_INTERVAL_MS = 200                 # cached redraw throttle
DESCRIPTOR = 0x20144000                # LCD descriptor (frame_probe_ui / af_tracker)
PITCH_ADDR = 0x20144240                # descriptor pitch word (frame_probe_ui)
VIDEO_MODE_ADDR = 0xC2525C40           # 0 photo, non-zero video/playback (aspect/mask.py)
HALF_PRESS_ADDR = 0xC237FD80           # af_tracker HALF word, non-zero while half-pressed
SIZES = dict(liveprobe_get=96, liveprobe_labels=384, liveprobe_page_labels=384,
             liveprobe_open=160, liveprobe_action=320, liveprobe_save=640,
             liveprobe_restore=640, liveprobe_close=128, liveprobe_draw=2560)
# Runtime state (after the 16-byte settings state), 12 words:
# last_sample_ms, sample_count, status(0 none/1 ok/2 invalid), width, height,
# pitch, video_mode, half_now, half_edges, half_samples, prev_half, last_draw_ms.
RUNTIME_BYTES = 16 + 48
MAX_RECTS = 11                         # overlay rect budget per redraw


def clamp_setting(value):
    """Menu/config value clamp mirrored by the labels/action assembly."""
    return value if value in (0, 1) else 0


def descriptor_valid(width, height, pitch):
    """Range gate mirrored by the draw assembly; raw values still display."""
    return (16 <= width <= 4096 and 16 <= height <= 4096
            and width <= pitch <= 8192 and pitch % 4 == 0)


def _bar(value, shift, cap=320):
    return max(4, min(cap, value >> shift))


def encode_bars(width, height, pitch, video, half, count, edges, half_samples, status):
    """Python mirror of the overlay strip geometry (x, y, w, h, colour).

    Row y=440: mode cell, half-press cell, height bar (h/2), sample count.
    Row y=450: width bar (w/4), half-press edge count. Row y=460: pitch
    bar (pitch/4), half-pressed sample count. Right cell: status
    (grey=unlocated/no sample yet, red=descriptor out of range, absent=ok).
    """
    rects = [(8, 436, 560, 40, 0xB0000000),
             (12, 440, 24, 8, 0xFFFF00FF if video else 0xFF00FF88),
             (40, 440, 24, 8, 0xFFFFFF00 if half else 0xFF444444),
             (72, 440, _bar(height, 1), 8, 0xFF00CCFF),
             (404, 440, (count & 63) * 2 + 2, 8, 0xFF00FF88),
             (12, 450, 52, 8, 0xFF2266FF),
             (72, 450, _bar(width, 2), 8, 0xFF2266FF),
             (404, 450, (edges & 63) * 2 + 2, 8, 0xFFFFFF00),
             (12, 460, 52, 8, 0xFFFF8800),
             (72, 460, _bar(pitch, 2), 8, 0xFFFF8800),
             (404, 460, (half_samples & 63) * 2 + 2, 8, 0xFFFFFFFF)]
    if status != 1:
        rects.append((540, 440, 20, 28, 0xFFFF0000 if status == 2 else 0xFF888888))
    return rects


def _clamp_asm(label, shift):
    return (f"lsrs r2,r2,#{shift};movw r1,#320;cmp r2,r1;bls {label}_cap;mov r2,r1;"
            f"{label}_cap:cmp r2,#4;bhs {label}_ok;movs r2,#4;{label}_ok:")


def prepare(plan, f, resources, allocation_size):
    for name, size in SIZES.items():
        f[name] = plan.alloc(bytes(size))
    page_offset, state_offset = allocation_size, allocation_size + 44
    runtime_offset = state_offset + 16
    strings = {k: resources.alloc(v) for k, v in dict(title=TITLE, empty='', mark='*').items()}
    labels = plan.alloc(struct.pack(f'<{ROWS}I', *(resources.alloc(s) for s in LABELS)))
    path = plan.alloc(b'A:\\WL-LIVEPROBE.CFG\0')
    call = lambda name: n(f[name])
    from ..sound.settings import settings_code
    persistence = settings_code(f, path, state_get='liveprobe_get', close='liveprobe_close',
        magic=MAGIC, enabled_offset=0, selected_offset=0, fd_offset=4,
        enabled_max=ROWS - 1, selected_max=ROWS - 1, load_sound=False)
    codes = {new: persistence[old] for old, new in (
        ('save_settings', 'liveprobe_save'), ('restore_settings', 'liveprobe_restore'),
        ('settings_close', 'liveprobe_close'))}
    codes['liveprobe_get'] = f'''push {{r4,lr}};{call('get')}cmp r0,#0;beq done;
        {c('r1', state_offset)}add r0,r0,r1;done:pop {{r4,pc}};'''
    codes['liveprobe_labels'] = f'''push {{r4-r6,lr}};
        {c('r0', strings['title'])}{c('r1', ROOT_SLOT)};movs r2,#0;{call('text')}
        {call('liveprobe_get')}movs r4,#0;cmp r0,#0;beq ready;ldr r4,[r0];cmp r4,#1;it hi;movhi r4,#0;
        ready:{c('r0', labels)}ldr r0,[r0,r4,lsl #2];{c('r1', CURRENT_SLOT)};movs r2,#0;{call('text')}
        movs r0,#0;pop {{r4-r6,pc}};'''
    codes['liveprobe_page_labels'] = f'''push {{r4-r6,lr}};
        {c('r0', strings['title'])}{c('r1', TITLE_SLOT)};movs r2,#0;{call('text')}
        {c('r0', strings['title'])}{c('r1', ROOT_SLOT)};movs r2,#0;{call('text')}
        {call('liveprobe_get')}movs r4,#0;cmp r0,#0;beq ready;ldr r4,[r0];cmp r4,#1;it hi;movhi r4,#0;
        ready:movs r5,#0;loop:{c('r0', labels)}ldr r0,[r0,r5,lsl #2];add r1,r5,#{LABEL_SLOT};movs r2,#0;{call('text')}
        {c('r0', strings['empty'])}cmp r5,r4;bne put;{c('r0', strings['mark'])}
        put:add r1,r5,#{MARK_SLOT};movs r2,#0;{call('text')};adds r5,#1;cmp r5,#{ROWS};bne loop;
        {c('r0', labels)}ldr r0,[r0,r4,lsl #2];{c('r1', CURRENT_SLOT)};movs r2,#0;{call('text')}
        movs r0,#0;pop {{r4-r6,pc}};'''
    codes['liveprobe_open'] = f'''push {{r4,lr}};{call('get')}{c('r1', page_offset)}add r0,r0,r1;{list_top(page_offset)}
        {call('liveprobe_page_labels')}movs r0,#2;{c('r1', PAGE_INDEX)}{n(UI_OPEN_PAGE)}
        {call('get')}{c('r1', page_offset)}add r0,r0,r1;ldr r1,[r1];{n(UI_FOCUS_ROW)}
        movs r0,#0;pop {{r4,pc}};'''
    codes['liveprobe_action'] = f'''push {{r4-r6,lr}};mov r4,r0;ldrh r5,[r4,#22];ldrh r0,[r4,#24];add r5,r5,r0;cmp r5,#1;bhi done;
        {call('liveprobe_get')}cmp r0,#0;beq done;str r5,[r0];dmb ish;{call('liveprobe_save')}
        mov r0,r4;{call('page_return')}done:movs r0,#0;pop {{r4-r6,pc}};'''
    if getattr(plan, 'overlay_available', False):
        draw = f['liveprobe_draw']
        enabled = f['liveprobe_get']
        rect = plan.profile.natives['vg_rect']
        geti, seti = plan.profile.natives['vg_geti'], plan.profile.natives['vg_seti']
        blend = plan.profile.data['vg_blend']
        blend_src = plan.profile.data['vg_blend_src']
        ms_clock = plan.profile.data['ms_clock']
        plan.put(draw, assemble(f'''push {{r4-r11,lr}};sub sp,#32;{liveview_gate(plan.profile.data)}
            {n(enabled)}cmp r0,#0;beq done;mov r4,r0;ldr r0,[r4];cmp r0,#1;bne done;
            add r9,r4,#16;
            {c('r0', ms_clock)}ldr r10,[r0];
            ldr r0,[r9,#0];subs r0,r10,r0;movw r1,#{SAMPLE_INTERVAL_MS};cmp r0,r1;blo maybe_draw;
            str r10,[r9,#0];
            {c('r4', DESCRIPTOR)}ldr r0,[r4,#0x204];uxth r5,r0;lsrs r6,r0,#16;
            str r5,[r9,#12];str r6,[r9,#16];
            {c('r0', PITCH_ADDR)}ldr r7,[r0];str r7,[r9,#20];
            {c('r0', VIDEO_MODE_ADDR)}ldr r0,[r0];cmp r0,#0;beq mode_zero;movs r0,#1;b mode_store;mode_zero:movs r0,#0;mode_store:str r0,[r9,#24];
            {c('r0', HALF_PRESS_ADDR)}ldr r0,[r0];cmp r0,#0;beq half_zero;movs r0,#1;b half_store;half_zero:movs r0,#0;half_store:str r0,[r9,#28];mov r8,r0;
            cmp r8,#0;beq half_done;
            ldr r0,[r9,#36];adds r0,#1;str r0,[r9,#36];
            ldr r0,[r9,#40];cmp r0,#0;bne half_done;
            ldr r0,[r9,#32];adds r0,#1;str r0,[r9,#32];
            half_done:str r8,[r9,#40];
            movs r0,#1;cmp r5,#16;blo invalid;movw r1,#4096;cmp r5,r1;bhi invalid;
            cmp r6,#16;blo invalid;cmp r6,r1;bhi invalid;
            cmp r7,r5;blo invalid;movw r1,#8192;cmp r7,r1;bhi invalid;tst r7,#3;bne invalid;b valid;
            invalid:movs r0,#2;
            valid:str r0,[r9,#8];
            ldr r0,[r9,#4];adds r0,#1;str r0,[r9,#4];b draw_cached;
            maybe_draw:ldr r0,[r9,#44];subs r0,r10,r0;cmp r0,#{DRAW_INTERVAL_MS};blo done;
            draw_cached:str r10,[r9,#44];
            {c('r0', blend)}movs r1,#0;{n(geti)}str r0,[sp,#0];{c('r0', blend_src)}movs r1,#0;{n(geti)}str r0,[sp,#4];
            {c('r0', blend)}movs r1,#1;{c('r2', 1)}{n(seti)}{c('r0', blend_src)}movs r1,#1;{c('r2', 1)}{n(seti)}
            {c('r7', 0xB0000000)}movs r0,#8;movw r1,#436;movw r2,#560;movs r3,#40;bl rect_line;
            ldr r0,[r9,#24];cmp r0,#0;beq mode_photo;{c('r7', 0xFFFF00FF)}b mode_done;
            mode_photo:{c('r7', 0xFF00FF88)}
            mode_done:movs r0,#12;movw r1,#440;movs r2,#24;movs r3,#8;bl rect_line;
            ldr r0,[r9,#28];cmp r0,#0;beq half_off;{c('r7', 0xFFFFFF00)}b half_cell;
            half_off:{c('r7', 0xFF444444)}
            half_cell:movs r0,#40;movw r1,#440;movs r2,#24;movs r3,#8;bl rect_line;
            {c('r7', 0xFF00CCFF)}ldr r2,[r9,#16];{_clamp_asm('hgt', 1)}
            movs r0,#72;movw r1,#440;movs r3,#8;bl rect_line;
            {c('r7', 0xFF00FF88)}ldr r2,[r9,#4];and r2,r2,#63;lsl r2,r2,#1;adds r2,#2;
            movw r0,#404;movw r1,#440;movs r3,#8;bl rect_line;
            {c('r7', 0xFF2266FF)}movs r0,#12;movw r1,#450;movs r2,#52;movs r3,#8;bl rect_line;
            ldr r2,[r9,#12];{_clamp_asm('wid', 2)}
            movs r0,#72;movw r1,#450;movs r3,#8;bl rect_line;
            {c('r7', 0xFFFFFF00)}ldr r2,[r9,#32];and r2,r2,#63;lsl r2,r2,#1;adds r2,#2;
            movw r0,#404;movw r1,#450;movs r3,#8;bl rect_line;
            {c('r7', 0xFFFF8800)}movs r0,#12;movw r1,#460;movs r2,#52;movs r3,#8;bl rect_line;
            ldr r2,[r9,#20];{_clamp_asm('pit', 2)}
            movs r0,#72;movw r1,#460;movs r3,#8;bl rect_line;
            {c('r7', 0xFFFFFFFF)}ldr r2,[r9,#36];and r2,r2,#63;lsl r2,r2,#1;adds r2,#2;
            movw r0,#404;movw r1,#460;movs r3,#8;bl rect_line;
            ldr r0,[r9,#8];cmp r0,#1;beq no_status;
            cmp r0,#2;beq status_red;{c('r7', 0xFF888888)}b status_cell;
            status_red:{c('r7', 0xFFFF0000)}
            status_cell:movw r0,#540;movw r1,#440;movs r2,#20;movs r3,#28;bl rect_line;
            no_status:
            {c('r0', blend)}ldr r1,[sp,#0];{c('r2', 1)}{n(seti)}{c('r0', blend_src)}ldr r1,[sp,#4];{c('r2', 1)}{n(seti)}
            done:add sp,#32;pop {{r4-r11,pc}};
            rect_line:push {{lr}};sub sp,#28;str r0,[sp];mov.w r12,#480;sub r12,r12,r1;sub r12,r12,r3;str r12,[sp,#4];str r2,[sp,#8];str r3,[sp,#12];str r7,[sp,#16];movs r0,#0;str r0,[sp,#20];str r0,[sp,#24];mov r0,sp;{n(rect)};add sp,#28;pop {{pc}};
        ''', draw, SIZES['liveprobe_draw']))
        plan.overlay_draw_extras = list(getattr(plan, 'overlay_draw_extras', ())) + [draw]
    return dict(page_offset=page_offset, state_offset=state_offset,
                allocation_size=runtime_offset + RUNTIME_BYTES, codes=codes)


def finish(plan, f, extension, identifiers):
    ids = plan.alloc(struct.pack(f'<{ROWS}I', *identifiers))
    extension['codes']['liveprobe_open'] = extension['codes']['liveprobe_open'].replace(
        'ldr r1,[r1];', f'{c("r1", ids)}ldr r1,[r1];')
    for name, source in extension['codes'].items():
        plan.put(f[name], assemble(source, f[name], SIZES[name]))
    plan.features['live_probe'] = dict(default='Off', page_index=PAGE_INDEX,
        page_offset=extension['page_offset'], state_offset=extension['state_offset'],
        settings_file='A:\\WL-LIVEPROBE.CFG (tag WLV1)', camera_verified=False,
        functions={k: hex(f[k] | 1) for k in SIZES})
