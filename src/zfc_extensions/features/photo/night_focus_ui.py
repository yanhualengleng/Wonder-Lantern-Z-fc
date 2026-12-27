# SPDX-License-Identifier: LicenseRef-Wonder-Lantern-Community
# Copyright (c) 2026 Parker and contributors
"""Night & focus experiment: red-light overlay, starlight indicator, focus-jump alert.

Display layer only. Red mode recolours this feature's own overlay elements
(corner brackets; the starlight bars and jump frame also turn red) and does
not touch stock menu resources or other features' overlays. Starlight view
is a degraded preview-gain simulation: an indicator only, it does not
brighten the preview and never changes exposure or the captured image.
Focus-jump alert only reads the lens distance code (0xC2502A70 u16, the
focus_lock signal) at <=10 Hz and shows a small frame; it never writes AF
or lens state. Default all Off; experimental preset only, not in `full`.
"""
import struct
from ...assembly import assemble, constant as c, invoke as n
from . import night_focus_logic as logic
from ..menu.slots import BLOCKS, shared_choice_multi, shared
from ..menu.ui import UI_FOCUS_ROW, UI_OPEN_PAGE, list_top, liveview_gate

PAGE_INDEX = 994  # 989/990/991/992 taken (cdisp detail/frameprobe/compguide/fnlut)
ROWS = 3
DEFAULT = logic.DEFAULT
TITLE_SLOT, LABEL_SLOT, MARK_SLOT = shared_choice_multi('night')
_POOL = shared('choice6', 'night')
LABEL_SLOTS = tuple(_POOL[1:4])
MARK_SLOTS = tuple(_POOL[4:7])
ROOT_SLOT, CURRENT_SLOT = BLOCKS['night_root'][0], BLOCKS['night_value'][0]
MAGIC = 0x31464E57  # WNF1
TITLE = 'Night & focus'
LABEL_PAIRS = (('Red light: Off', '星空红光：关'), ('Red light: On', '星空红光：开'),
               ('Starlight (preview): Off', '星光视图（仅预览）：关'),
               ('Starlight (preview): On', '星光视图（仅预览）：开'),
               ('Focus jump alert: Off', '对焦跳变提示：关'),
               ('Focus jump alert: On', '对焦跳变提示：开'))
SIZES = dict(night_get=96, night_labels=256, night_page_labels=640,
             night_open=256, night_action=320, night_save=640,
             night_restore=640, night_close=128, night_draw=2048)
# Runtime words after the 16-byte settings state: last_sample_ms, baseline,
# alert_until_ms, stable_count, last_distance, alert_active.
RUNTIME_BYTES = 32


def prepare(plan, f, resources, allocation_size):
    for name, size in SIZES.items():
        f[name] = plan.alloc(bytes(size))
    page_offset, state_offset = allocation_size, allocation_size + 44
    strings = dict(title=resources.alloc(TITLE, ('夜景与对焦', '夜景與對焦')),
                   empty=resources.alloc(''), mark=resources.alloc('*'))
    row_tables = [plan.alloc(struct.pack('<2I', *(resources.alloc(en, (zh, zh))
                  for en, zh in LABEL_PAIRS[i * 2:i * 2 + 2]))) for i in range(ROWS)]
    path = plan.alloc(b'A:\\WL-NIGHT.CFG\0')
    call = lambda name: n(f[name])
    from ..sound.settings import settings_code
    persistence = settings_code(f, path, state_get='night_get', close='night_close',
        magic=MAGIC, enabled_offset=0, selected_offset=0, fd_offset=4,
        enabled_max=logic.CONFIG_MASK, selected_max=logic.CONFIG_MASK, load_sound=False)
    codes = {new: persistence[old] for old, new in (
        ('save_settings', 'night_save'), ('restore_settings', 'night_restore'),
        ('settings_close', 'night_close'))}
    codes['night_get'] = f'''push {{r4,lr}};{call('get')}cmp r0,#0;beq done;
        {c('r1', state_offset)}add r0,r0,r1;done:pop {{r4,pc}};'''
    codes['night_labels'] = f'''push {{r4,lr}};{c('r0', strings['title'])}{c('r1', ROOT_SLOT)};movs r2,#0;{call('text')}
        {call('night_get')}movs r4,#0;cmp r0,#0;beq ready;ldr r4,[r0];ands r4,r4,#{logic.CONFIG_MASK};
        ready:cmp r4,#0;beq off;{c('r0', resources.alloc('On', ('开', '開')))}b put;
        off:{c('r0', resources.alloc('Off', ('关', '關')))}
        put:{c('r1', CURRENT_SLOT)};movs r2,#0;{call('text')}movs r0,#0;pop {{r4,pc}};'''
    page_code = ['push {r4-r6,lr};',
                 f"{c('r0', strings['title'])}{c('r1', TITLE_SLOT)};movs r2,#0;{call('text')}",
                 f"{c('r0', strings['title'])}{c('r1', ROOT_SLOT)};movs r2,#0;{call('text')}",
                 f"{call('night_get')}mov r6,r0;"]
    for idx in range(ROWS):  # labels read cached state only; no IO on page entry
        page_code.append(
            f"movs r5,#0;cmp r6,#0;beq row{idx};ldr r5,[r6];{'' if idx == 0 else f'lsr r5,r5,#{idx};'}and r5,r5,#1;row{idx}:"
            f"{c('r0', row_tables[idx])}ldr r0,[r0,r5,lsl #2];{c('r1', LABEL_SLOTS[idx])};movs r2,#0;{call('text')}"
            f"{c('r0', strings['empty'])}{c('r1', MARK_SLOTS[idx])};movs r2,#0;{call('text')}")
    page_code.append('movs r0,#0;pop {r4-r6,pc};')
    codes['night_page_labels'] = ''.join(page_code)
    codes['night_open'] = f'''push {{r4,lr}};{call('ensure')}cmp r0,#0;beq done;{list_top(page_offset)}
        {call('night_page_labels')}movs r0,#2;{c('r1', PAGE_INDEX)}{n(UI_OPEN_PAGE)}
        {call('get')}{c('r1', page_offset)}add r0,r0,r1;NIGHT_IDS;ldr r1,[r1];{n(UI_FOCUS_ROW)}
        done:movs r0,#0;pop {{r4,pc}};'''
    codes['night_action'] = f'''push {{r4-r6,lr}};mov r4,r0;ldrh r5,[r4,#22];ldrh r0,[r4,#24];add r5,r5,r0;cmp r5,#{ROWS - 1};bhi done;
        {call('night_get')}cmp r0,#0;beq done;mov r6,r0;ldr r0,[r6];movs r1,#1;lsl r1,r1,r5;eor r0,r0,r1;
        and r0,r0,#{logic.CONFIG_MASK};str r0,[r6];dmb ish;{call('night_save')}
        {call('night_page_labels')}mov r0,r4;{call('page_return')}done:movs r0,#0;pop {{r4-r6,pc}};'''

    if getattr(plan, 'overlay_available', False):
        draw = f['night_draw']; rect = plan.profile.natives['vg_rect']
        geti, seti = plan.profile.natives['vg_geti'], plan.profile.natives['vg_seti']
        blend, blend_src = plan.profile.data['vg_blend'], plan.profile.data['vg_blend_src']
        ms_clock = plan.profile.data['ms_clock']
        red, red_bright, amber = logic.COLOUR_RED, logic.COLOUR_RED_BRIGHT, logic.COLOUR_AMBER
        # Corner brackets (8 rects): (x, y, w, h) on the 720x480 overlay.
        corners = ''.join(
            f"movs r0,#{x};movs r1,#{y};movs r2,#{w};movs r3,#{h};bl rect_line;"
            if max(x, y, w, h) < 256 else
            f"{c('r0', x)}{c('r1', y)}movs r2,#{w};movs r3,#{h};bl rect_line;"
            for x, y, w, h in ((6, 6, 36, 3), (6, 6, 3, 36), (678, 6, 36, 3), (711, 6, 3, 36),
                               (6, 471, 36, 3), (6, 438, 3, 36), (678, 471, 36, 3), (711, 438, 3, 36)))
        bars = ''.join(
            f"movs r0,#{12 + 14 * i};movs r1,#{468 - h};movs r2,#10;movs r3,#{h};bl rect_line;"
            for i, h in enumerate(logic.STARLIGHT_BAR_HEIGHTS))
        plan.put(draw, assemble(f'''push {{r4-r11,lr}};sub sp,#32;{liveview_gate(plan.profile.data)}
            {call('night_get')}cmp r0,#0;beq done;mov r4,r0;ldr r5,[r4];and r5,r5,#{logic.CONFIG_MASK};cmp r5,#0;beq done;
            str r5,[sp,#8];add r9,r4,#16;
            tst r5,#{logic.BIT_JUMP};beq draw_start;
            {c('r0', ms_clock)}ldr r10,[r0];ldr r0,[r9,#0];subs r0,r10,r0;cmp r0,#{logic.SAMPLE_INTERVAL_MS};blo draw_start;
            str r10,[r9,#0];{c('r0', logic.DIST_ADDR)}ldrh r6,[r0];
            cmp r6,#0;bne have_dist;
            movs r0,#0;str r0,[r9,#4];str r0,[r9,#12];str r0,[r9,#16];str r0,[r9,#20];b draw_start;
            have_dist:ldr r7,[r9,#4];cmp r7,#0;bne have_base;str r6,[r9,#4];str r6,[r9,#16];b draw_start;
            have_base:ldr r0,[r9,#20];cmp r0,#0;bne in_alert;
            subs r0,r6,r7;it lt;rsblt r0,r0,#0;movw r1,#{logic.JUMP_THRESHOLD};cmp r0,r1;bls track;
            movs r0,#1;str r0,[r9,#20];movw r0,#{logic.ALERT_MS};add r0,r0,r10;str r0,[r9,#8];
            movs r0,#0;str r0,[r9,#12];str r6,[r9,#16];b draw_start;
            track:str r6,[r9,#4];str r6,[r9,#16];b draw_start;
            in_alert:ldr r0,[r9,#8];subs r0,r10,r0;cmp r0,#0;bge alert_done;
            ldr r0,[r9,#16];subs r0,r6,r0;it lt;rsblt r0,r0,#0;str r6,[r9,#16];
            cmp r0,#{logic.SETTLE_BAND};bhi unstable;
            ldr r0,[r9,#12];adds r0,#1;str r0,[r9,#12];cmp r0,#{logic.SETTLE_SAMPLES};blo draw_start;b alert_done;
            unstable:movs r0,#0;str r0,[r9,#12];b draw_start;
            alert_done:movs r0,#0;str r0,[r9,#20];str r0,[r9,#12];str r6,[r9,#4];str r6,[r9,#16];
            draw_start:
            {c('r0', blend)}movs r1,#0;{n(geti)}str r0,[sp,#0];{c('r0', blend_src)}movs r1,#0;{n(geti)}str r0,[sp,#4];
            {c('r0', blend)}movs r1,#1;{c('r2', 1)}{n(seti)}{c('r0', blend_src)}movs r1,#1;{c('r2', 1)}{n(seti)}
            ldr r5,[sp,#8];tst r5,#{logic.BIT_RED};beq starlight;
            {c('r7', red)}{corners}
            starlight:ldr r5,[sp,#8];tst r5,#{logic.BIT_STARLIGHT};beq jump_frame;
            tst r5,#{logic.BIT_RED};beq bars_amber;{c('r7', red_bright)}b bars_draw;
            bars_amber:{c('r7', amber)}
            bars_draw:{bars}
            jump_frame:ldr r5,[sp,#8];tst r5,#{logic.BIT_JUMP};beq blend_restore;
            ldr r0,[r9,#20];cmp r0,#0;beq blend_restore;
            tst r5,#{logic.BIT_RED};beq frame_amber;{c('r7', red_bright)}b frame_draw;
            frame_amber:{c('r7', amber)}
            frame_draw:movw r0,#330;movs r1,#18;movs r2,#60;movs r3,#3;bl rect_line;
            movw r0,#330;movs r1,#45;movs r2,#60;movs r3,#3;bl rect_line;
            movw r0,#330;movs r1,#18;movs r2,#3;movs r3,#30;bl rect_line;
            movw r0,#387;movs r1,#18;movs r2,#3;movs r3,#30;bl rect_line;
            movw r0,#356;movs r1,#29;movs r2,#8;movs r3,#8;bl rect_line;
            blend_restore:{c('r0', blend)}ldr r1,[sp,#0];{c('r2', 1)}{n(seti)}
            {c('r0', blend_src)}ldr r1,[sp,#4];{c('r2', 1)}{n(seti)}
            done:add sp,#32;pop {{r4-r11,pc}};
            rect_line:push {{lr}};sub sp,#28;str r0,[sp];mov.w r12,#480;sub r12,r12,r1;sub r12,r12,r3;str r12,[sp,#4];str r2,[sp,#8];str r3,[sp,#12];str r7,[sp,#16];movs r0,#0;str r0,[sp,#20];str r0,[sp,#24];mov r0,sp;{n(rect)};add sp,#28;pop {{pc}};
        ''', draw, SIZES['night_draw']))
        plan.overlay_draw_extras = list(getattr(plan, 'overlay_draw_extras', ())) + [draw]
    return dict(page_offset=page_offset, state_offset=state_offset,
                allocation_size=state_offset + 16 + RUNTIME_BYTES, codes=codes)


def finish(plan, f, extension, identifiers):
    ids = plan.alloc(struct.pack(f'<{ROWS}I', *identifiers))
    extension['codes']['night_open'] = extension['codes']['night_open'].replace(
        'NIGHT_IDS;', c('r1', ids))
    for name, source in extension['codes'].items():
        plan.put(f[name], assemble(source, f[name], SIZES[name]))
    plan.features['night_focus'] = dict(default='Off', page_index=PAGE_INDEX, rows=ROWS,
        settings_file='ZFC/WL.CFG (tag WNF1)', camera_verified=False,
        page_offset=extension['page_offset'], state_offset=extension['state_offset'],
        toggles=['red-light', 'starlight-preview-indicator', 'focus-jump-alert'],
        distance_signal=hex(logic.DIST_ADDR), sample_interval_ms=logic.SAMPLE_INTERVAL_MS,
        max_rects_per_frame=logic.MAX_RECTS_PER_FRAME,
        functions={k: hex(f[k] | 1) for k in SIZES})
