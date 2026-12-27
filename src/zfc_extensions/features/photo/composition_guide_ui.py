# SPDX-License-Identifier: LicenseRef-Wonder-Lantern-Community
# Copyright (c) 2026 Parker and contributors
"""Composition guide and optional card-backed ghost overlay."""
import struct
from ...assembly import assemble, constant as c, invoke as n
from . import composition_guide_logic as logic
from .ghost_format import FILE_BYTES, GHOST_PATH, GRID_W, GRID_H, CELL, HEADER_BYTES, PAYLOAD_BYTES
from ..menu.slots import BLOCKS, shared_choice_multi, shared
from ..menu.ui import UI_FOCUS_ROW, UI_OPEN_PAGE, list_top, liveview_gate

PAGE_INDEX = 991  # 989 is custom-disp DETAIL_INDEX; collision crashed page entry
LABELS = ('Guide: Off', 'Target: Thirds', 'Ghost: Off', 'Ghost opacity: 25%')
ROWS = 4
DEFAULT = 0
TITLE_SLOT, LABEL_SLOT, MARK_SLOT = shared_choice_multi('compguide')
_POOL = shared('choice6', 'compguide')
LABEL_SLOTS = tuple(_POOL[1:5])
MARK_SLOTS = tuple(_POOL[5:9])
ROOT_SLOT, CURRENT_SLOT = BLOCKS['compguide_root'][0], BLOCKS['compguide_value'][0]
MAGIC = 0x31474357  # WCG1
RECOVERY_MS = 150
TITLE = 'Composition guide'
LABEL_PAIRS = (('Guide: Off', '构图线：关'), ('Guide: On', '构图线：开'),
               ('Target: Thirds', '目标：三分法'), ('Target: Center', '目标：中心'),
               ('Target: Golden', '目标：黄金分割'), ('Target: Follow focus', '目标：跟随对焦'),
               ('Ghost: Off', '残影：关'), ('Ghost: On (loaded)', '残影：开（已加载）'),
               ('Ghost: On (no file)', '残影：开（无文件）'), ('Ghost: On (invalid file)', '残影：开（文件无效）'),
               ('Ghost: On (not loaded)', '残影：开（未加载）'), ('Ghost opacity: 25%', '残影不透明度：25%'),
               ('Ghost opacity: 50%', '残影不透明度：50%'), ('Ghost opacity: 75%', '残影不透明度：75%'))
TARGETS = ('Thirds', 'Center', 'Golden', 'Follow focus')
OPACITIES = (25, 50, 75)
AF_RECT_TABLE = 0xC237CF74
AF_RECT_COUNT = 0xC237D1FC
GHOST_STATUS_OFFSET = 16 + 128
GHOST_BUFFER_OFFSET = 16 + 192
SIZES = dict(compguide_get=96, compguide_labels=256, compguide_page_labels=640,
             compguide_open=256, compguide_action=448, compguide_save=640,
             compguide_restore=192, compguide_restore_cfg=640, compguide_close=128,
             compguide_ghost_load=1024, compguide_draw=8192)


def prepare(plan, f, resources, allocation_size):
    for name, size in SIZES.items():
        f[name] = plan.alloc(bytes(size))
    page_offset, state_offset = allocation_size, allocation_size + 44
    runtime_offset = state_offset + 16
    ghost_offset = (runtime_offset + 192 + 63) & ~63
    ghost_pad = ghost_offset - (runtime_offset + 192)
    # Menu allocation layout: state[16], runtime[192], alignment pad, then writable ghost file buffer.
    strings = {k: resources.alloc(v) for k, v in dict(title=TITLE, empty='', mark='*').items()}
    rows = (('Guide: Off', 'Guide: On'), ('Target: Thirds', 'Target: Center', 'Target: Golden', 'Target: Follow focus'),
            ('Ghost: Off', 'Ghost: On (loaded)', 'Ghost: On (no file)', 'Ghost: On (invalid file)', 'Ghost: On (not loaded)'), ('Ghost opacity: 25%', 'Ghost opacity: 50%', 'Ghost opacity: 75%'))
    row_tables = [plan.alloc(struct.pack(f'<{len(row)}I', *(resources.alloc(en, (zh, zh))
                  for en, zh in LABEL_PAIRS if en in row))) for row in rows]
    path = plan.alloc(b'A:\\WL-COMPOSITION.CFG\0')
    ghost_path = plan.alloc((GHOST_PATH + '\0').encode('ascii'))
    call = lambda name: n(f[name])
    from ..sound.settings import settings_code
    persistence = settings_code(f, path, state_get='compguide_get', close='compguide_close',
        magic=MAGIC, enabled_offset=0, selected_offset=0, fd_offset=4,
        enabled_max=63, selected_max=63, load_sound=False)
    codes = {new: persistence[old] for old, new in (
        ('save_settings', 'compguide_save'), ('restore_settings', 'compguide_restore_cfg'),
        ('settings_close', 'compguide_close'))}
    codes['compguide_get'] = f'''push {{r4,lr}};{call('get')}cmp r0,#0;beq done;
        {c('r1', state_offset)}add r0,r0,r1;done:pop {{r4,pc}};'''
    codes['compguide_labels'] = f'''push {{r4,lr}};{c('r0', strings['title'])}{c('r1', ROOT_SLOT)};movs r2,#0;{call('text')}
        {call('compguide_get')}movs r4,#0;cmp r0,#0;beq ready;ldr r4,[r0];ands r4,r4,#1;
        ready:cmp r4,#0;beq off;{c('r0', resources.alloc('Guide: On', ('构图线：开','构图线：开')))}b put;
        off:{c('r0', resources.alloc('Guide: Off', ('构图线：关','构图线：关')))}
        put:{c('r1', CURRENT_SLOT)};movs r2,#0;{call('text')}movs r0,#0;pop {{r4,pc}};'''
    page_code = ['push {r4-r7,lr};', f"{c('r0', strings['title'])}{c('r1', TITLE_SLOT)};movs r2,#0;{call('text')}",
                 f"{c('r0', strings['title'])}{c('r1', ROOT_SLOT)};movs r2,#0;{call('text')}",
                 f"{call('compguide_get')}mov r6,r0;movs r4,#0;"]
    # Compose each label from packed fields and place it in its dedicated row slot.
    for idx, (shift, mask, table, count) in enumerate(((0,1,0,2),(1,3,1,4),(3,1,2,5),(4,3,3,3))):
        src = row_tables[table]
        if idx == 2:
            # Ghost label reflects cached load status (0 unloaded,1 loaded,2 no file,3 invalid); no IO here.
            page_code.append("movs r5,#0;cmp r6,#0;beq row2_idx;ldr r5,[r6];tst r5,#8;beq row2_zero;"
                             "ldr r5,[r6,#144];cmp r5,#1;beq row2_one;cmp r5,#2;beq row2_two;cmp r5,#3;beq row2_three;"
                             "movs r5,#4;b row2_idx;row2_zero:movs r5,#0;b row2_idx;row2_one:movs r5,#1;b row2_idx;"
                             "row2_two:movs r5,#2;b row2_idx;row2_three:movs r5,#3;row2_idx:")
        else:
            page_code.append(f"mov r5,r6;cmp r5,#0;beq row{idx}_zero;ldr r5,[r5];{'' if shift == 0 else f'lsr r5,r5,#{shift};'}and r5,r5,#{mask};cmp r5,#{count};blo row{idx}_idx;movs r5,#0;b row{idx}_idx;row{idx}_zero:movs r5,#0;row{idx}_idx:")
        page_code.append(f"{c('r0', src)}ldr r0,[r0,r5,lsl #2];{c('r1', LABEL_SLOTS[idx])};movs r2,#0;{call('text')}")
        page_code.append(f"{c('r0', strings['empty'])}{c('r1', MARK_SLOTS[idx])};movs r2,#0;{call('text')}")
    page_code.append('movs r0,#0;pop {r4-r7,pc};')
    codes['compguide_page_labels'] = ''.join(page_code)
    codes['compguide_open'] = f'''push {{r4,lr}};{call('ensure')}cmp r0,#0;beq done;{list_top(page_offset)}{call('compguide_page_labels')}
        movs r0,#2;{c('r1', PAGE_INDEX)}{n(UI_OPEN_PAGE)}{call('get')}{c('r1', page_offset)}add r0,r0,r1;
        COMP_IDS;ldr r1,[r1];{n(UI_FOCUS_ROW)}
        done:movs r0,#0;pop {{r4,pc}};'''
    codes['compguide_action'] = f'''push {{r4-r7,lr}};mov r4,r0;ldrh r5,[r4,#22];ldrh r0,[r4,#24];add r5,r5,r0;cmp r5,#3;bhi done;
        {call('compguide_get')}cmp r0,#0;beq done;mov r6,r0;ldr r7,[r6];cmp r5,#0;bne row1;
        eor r7,r7,#1;b store;row1:cmp r5,#1;bne row2;lsr r0,r7,#1;ands r0,r0,#3;adds r0,#1;cmp r0,#4;blo target_ok;movs r0,#0;
        target_ok:bic r7,r7,#6;orr r7,r7,r0,lsl #1;b store;row2:cmp r5,#2;bne row3;eor r7,r7,#8;b store;
        row3:lsr r0,r7,#4;ands r0,r0,#3;adds r0,#1;cmp r0,#3;blo opacity_ok;movs r0,#0;
        opacity_ok:bic r7,r7,#48;orr r7,r7,r0,lsl #4;store:str r7,[r6];dmb ish;{call('compguide_save')}
        cmp r5,#2;bne refresh;tst r7,#8;beq ghost_clear;{call('compguide_ghost_load')}b refresh;
        ghost_clear:movs r0,#0;str r0,[r6,#144];
        refresh:{call('compguide_page_labels')}mov r0,r4;{call('page_return')}done:movs r0,#0;pop {{r4-r7,pc}};'''
    # FS loader. It validates the complete WGH1 file and leaves status at runtime+128.
    buf_rel = ghost_offset - state_offset
    codes['compguide_ghost_load'] = f'''push {{r4-r11,lr}};sub sp,#16;{call('compguide_get')}cmp r0,#0;beq done;mov r8,r0;ldr r0,[r8];tst r0,#8;beq done;
        add r9,r8,#16;ldr r0,[r9,#128];cmp r0,#1;beq done;
        {c('r0', ghost_path)}movs r1,#0;movs r2,#32;{n(0x102C63D4)}mov r10,r0;cmp r10,#0;blt fail_nofile;
        mov r0,r10;movs r1,#0;movs r2,#2;mov r3,sp;{n(0x102C64A8)}cmp r0,#0;bne close_fail;ldr r0,[sp];{c('r1', FILE_BYTES)}cmp r0,r1;bne close_fail;
        mov r0,r10;movs r1,#0;movs r2,#0;mov r3,sp;{n(0x102C64A8)}cmp r0,#0;bne close_fail;
        {c('r11', buf_rel)}add r11,r11,r8;mov r0,r11;{c('r1', FILE_BYTES)}{n(0x1020449C)}
        mov r0,r10;mov r1,r11;{c('r2', FILE_BYTES)}mov r3,sp;{n(0x102C644A)}cmp r0,#0;bne close_fail;ldr r0,[sp];{c('r1', FILE_BYTES)}cmp r0,r1;bne close_fail;
        mov r0,r11;{c('r1', FILE_BYTES)}{n(0x1020449C)}
        ldr r0,[r11];{c('r1', 0x31484757)}cmp r0,r1;bne close_fail;
        ldrh r0,[r11,#4];cmp r0,#{GRID_W};bne close_fail;ldrh r0,[r11,#6];cmp r0,#{GRID_H};bne close_fail;
        ldr r0,[r11,#8];{c('r1', PAYLOAD_BYTES)}cmp r0,r1;bne close_fail;
        add r4,r11,#16;{c('r5', PAYLOAD_BYTES)}{c('r6', 2166136261)}
        hash_loop:ldrb r0,[r4],#1;eors r6,r0;{c('r7', 16777619)}mul r6,r7,r6;subs r5,#1;bne hash_loop;
        ldr r0,[r11,#12];cmp r0,r6;bne close_fail;mov r0,r10;{n(0x102C63FE)}movs r0,#1;str r0,[r9,#128];b done;
        close_fail:mov r0,r10;{n(0x102C63FE)}movs r0,#3;str r0,[r9,#128];b done;
        fail_nofile:movs r0,#2;str r0,[r9,#128];
        done:movs r0,#0;add sp,#16;pop {{r4-r11,pc}};'''
    codes['compguide_restore'] = f'''push {{lr}};{call('compguide_restore_cfg')}{call('compguide_get')}cmp r0,#0;beq done;ldr r0,[r0];tst r0,#8;beq done;{call('compguide_ghost_load')}done:movs r0,#0;pop {{pc}};'''

    if getattr(plan, 'overlay_available', False):
        draw = f['compguide_draw']; rect = plan.profile.natives['vg_rect']
        geti, seti = plan.profile.natives['vg_geti'], plan.profile.natives['vg_seti']
        blend, blend_src = plan.profile.data['vg_blend'], plan.profile.data['vg_blend_src']
        ms_clock = plan.profile.data['ms_clock']; table = 0xC2597990
        # Runtime map: seq 0, last_ms 4, status 8, count 12, geom_ms 16, noface 20,
        # faces[4] 24..87, target x/y 88/92, aligned 96, last_valid 100, valid_since 104,
        # level 108, previous center 112/116, velocity 120/124, ghost_status 128.
        plan.put(draw, assemble(f'''push {{r4-r11,lr}};sub sp,#32;{liveview_gate(plan.profile.data)}{call('compguide_get')}cmp r0,#0;beq done;mov r4,r0;ldr r5,[r4];
            tst r5,#9;beq done;str r5,[sp,#8];add r9,r4,#16;
            {c('r0', blend)}movs r1,#0;{n(geti)}str r0,[sp,#0];{c('r0', blend_src)}movs r1,#0;{n(geti)}str r0,[sp,#4];
            {c('r0', blend)}movs r1,#1;{c('r2', 1)}{n(seti)}{c('r0', blend_src)}movs r1,#1;{c('r2', 1)}{n(seti)}
            tst r5,#8;beq guide_start;ldr r0,[r9,#128];cmp r0,#1;beq ghost_pixels;
            {c('r7',0xFFFF3030)}movs r0,#8;movs r1,#8;movw r2,#220;movs r3,#20;bl rect_line;
            {c('r7',0xFFFFFFFF)}movs r0,#16;movs r1,#15;movw r2,#204;movs r3,#6;bl rect_line;b guide_start;
            ghost_pixels:cmp r0,#1;bne guide_start;{c('r10',ghost_offset-state_offset+16)}add r10,r10,r4;movs r6,#0;ghost_row:cmp r6,#{GRID_H};bhs guide_start;movs r5,#0;
            ghost_col:cmp r5,#{GRID_W};bhs ghost_next_row;mov r0,r6;movw r1,#{GRID_W};mul r0,r1,r0;add r0,r0,r5;movs r1,#3;mul r0,r1,r0;add r0,r10,r0;
            ldrb r1,[r0];ldrb r2,[r0,#1];ldrb r3,[r0,#2];lsl r1,r1,#16;lsl r2,r2,#8;orrs r1,r2;orrs r1,r3;
            ldr r2,[r4];lsr r2,r2,#4;ands r2,r2,#3;cmp r2,#0;beq alpha40;cmp r2,#1;beq alpha80;{c('r3',0xC0000000)}b alpha_done;
            alpha40:{c('r3',0x40000000)}b alpha_done;alpha80:{c('r3',0x80000000)}alpha_done:orrs r1,r3;mov r7,r1;
            mov r0,r5;movs r1,#{CELL};mul r0,r1,r0;mov r1,r6;movs r2,#{CELL};mul r1,r2,r1;movs r2,#{CELL};movs r3,#{CELL};bl rect_line;
            adds r5,#1;b ghost_col;ghost_next_row:adds r6,#1;b ghost_row;
            guide_start:ldr r5,[sp,#8];tst r5,#1;beq static_done;{c('r7',0xA0FFFFFF)}lsr r0,r5,#1;ands r0,r0,#3;cmp r0,#3;beq follow_anchor;cmp r0,#1;beq center_lines;cmp r0,#2;beq golden_lines;
            movs r0,#239;movs r1,#0;movs r2,#2;movs r3,#480;bl rect_line;movw r0,#479;movs r1,#0;movs r2,#2;movs r3,#480;bl rect_line;
            movs r0,#0;movs r1,#159;movs r2,#720;movs r3,#2;bl rect_line;movs r0,#0;movw r1,#319;movs r2,#720;movs r3,#2;bl rect_line;b center_box;

            follow_anchor:{c('r0',AF_RECT_COUNT)}ldr r6,[r0];cmp r6,#1;blo follow_fallback;cmp r6,#42;bhi follow_fallback;
            {c('r4',AF_RECT_TABLE)}movs r5,#0;movs r8,#0;movs r10,#0;
            follow_loop:cmp r5,r6;bhs follow_centroid;add r11,r4,r5,lsl #3;ldrsh r0,[r11];ldrsh r1,[r11,#2];ldrsh r2,[r11,#4];ldrsh r3,[r11,#6];
            cmp r0,#0;blt follow_fallback;cmp r1,#0;blt follow_fallback;cmp r2,r0;ble follow_fallback;cmp r3,r1;ble follow_fallback;
            movw r12,#5568;cmp r2,r12;bhi follow_fallback;movw r12,#3712;cmp r3,r12;bhi follow_fallback;
            adds r8,r8,r0;adds r8,r8,r2;adds r10,r10,r1;adds r10,r10,r3;adds r5,#1;b follow_loop;
            follow_centroid:lsl r6,r6,#1;movw r0,#720;mul r8,r0,r8;movw r0,#5568;mul r0,r6,r0;sdiv r8,r8,r0;
            movw r0,#480;mul r10,r0,r10;movw r0,#3712;mul r0,r6,r0;sdiv r10,r10,r0;
            ldr r0,[r9,#140];cmp r0,#0;beq follow_store;ldr r0,[r9,#132];subs r0,r8,r0;it lt;rsblt r0,r0,#0;cmp r0,#8;bhs follow_store;
            ldr r0,[r9,#136];subs r0,r10,r0;it lt;rsblt r0,r0,#0;cmp r0,#8;bhs follow_store;ldr r8,[r9,#132];ldr r10,[r9,#136];b follow_draw;
            follow_store:str r8,[r9,#132];str r10,[r9,#136];movs r0,#1;str r0,[r9,#140];
            follow_draw:{c('r7',0xA0FFFFFF)}mov r0,r8;subs r0,#1;movs r1,#0;movs r2,#2;movw r3,#480;bl rect_line;
            movs r0,#0;mov r1,r10;subs r1,#1;movw r2,#720;movs r3,#2;bl rect_line;b face_start;
            follow_fallback:movs r0,#0;str r0,[r9,#140];{c('r7',0xA0FFFFFF)}
            movs r0,#239;movs r1,#0;movs r2,#2;movw r3,#480;bl rect_line;movw r0,#479;movs r1,#0;movs r2,#2;movw r3,#480;bl rect_line;
            movs r0,#0;movs r1,#159;movw r2,#720;movs r3,#2;bl rect_line;movs r0,#0;movw r1,#319;movw r2,#720;movs r3,#2;bl rect_line;b face_start;
            center_lines:movw r0,#359;movs r1,#0;movs r2,#2;movs r3,#480;bl rect_line;movs r0,#0;movw r1,#239;movs r2,#720;movs r3,#2;bl rect_line;b center_box;
            golden_lines:movw r0,#274;movs r1,#0;movs r2,#2;movs r3,#480;bl rect_line;movw r0,#444;movs r1,#0;movs r2,#2;movs r3,#480;bl rect_line;
            movs r0,#0;movw r1,#182;movs r2,#720;movs r3,#2;bl rect_line;movs r0,#0;movw r1,#296;movs r2,#720;movs r3,#2;bl rect_line;
            center_box:movs r0,#350;movs r1,#230;movs r2,#20;movs r3,#2;bl rect_line;movs r0,#350;movs r1,#248;movs r2,#20;movs r3,#2;bl rect_line;
            movs r0,#350;movs r1,#232;movs r2,#2;movs r3,#16;bl rect_line;movs r0,#368;movs r1,#232;movs r2,#2;movs r3,#16;bl rect_line;
            face_start:ldr r0,[r9,#0];adds r0,#1;str r0,[r9,#0];{c('r0',ms_clock)}ldr r10,[r0];str r10,[r9,#4];{c('r4',table)}ldr r5,[r4,#0x38];
            cmp r5,#0;blt unavailable;cmp r5,#8;bgt unavailable;cmp r5,#0;beq no_face;movs r0,#2;str r0,[r9,#8];str r5,[r9,#12];movs r0,#0;str r0,[r9,#20];cmp r5,#4;bls copy_n;movs r5,#4;copy_n:mov r6,r5;add r4,r4,#0x3c;movs r5,#0;
            face_copy:cmp r5,r6;bhs copy_done;ldrsh r0,[r4,#0x3a];cmp r0,#0;ble face_center;ldrsh r0,[r4,#0x36];movw r12,#{logic.X_MUL};mul r0,r12;asrs r0,r0,#8;adds r0,#{logic.X_ADD};ldrsh r2,[r4,#0x38];movw r12,#{logic.Y_MUL};mul r2,r12;asrs r2,r2,#8;adds r2,#{logic.Y_ADD};movs r3,#{logic.EYE_HALF};movs r8,#1;b face_store;
            face_center:ldrsh r0,[r4,#6];movw r12,#{logic.X_MUL};mul r0,r12;asrs r0,r0,#8;adds r0,#{logic.X_ADD};ldrsh r2,[r4,#8];movw r12,#{logic.Y_MUL};mul r2,r12;asrs r2,r2,#8;adds r2,#{logic.Y_ADD};ldrsh r3,[r4,#10];movw r12,#{logic.FACE_HALF_MUL};mul r3,r12;asrs r3,r3,#8;adds r3,#{logic.FACE_HALF_ADD};movs r8,#0;
            face_store:add r12,r9,#24;add r12,r12,r5,lsl #4;strh r0,[r12];strh r2,[r12,#2];strh r3,[r12,#4];strh r8,[r12,#6];add r4,#0x40;adds r5,#1;b face_copy;
            copy_done:ldr r5,[r9,#12];cmp r5,#1;bhi draw_multi;str r10,[r9,#100];ldr r0,[r9,#108];cmp r0,#1;beq recovery_ready;ldr r0,[r9,#104];cmp r0,#0;bne recovery_check;str r10,[r9,#104];b static_done;recovery_check:ldr r0,[r9,#104];subs r0,r10,r0;cmp r0,#{RECOVERY_MS};blo static_done;movs r0,#1;str r0,[r9,#108];recovery_ready:ldr r0,[r9,#16];subs r0,r10,r0;cmp r0,#{logic.GEOMETRY_INTERVAL_MS};blo draw_single;cmp r0,#0;ble draw_single;mov r11,r0;add r4,r9,#24;ldrh r0,[r4];ldrh r1,[r4,#2];ldr r2,[r9,#112];cmp r2,#0;bne vel_x;ldr r2,[r9,#116];cmp r2,#0;bne vel_x;movs r2,#0;str r2,[r9,#120];str r2,[r9,#124];b vel_done;vel_x:ldr r2,[r9,#112];subs r2,r0,r2;movs r3,#100;mul r2,r3,r2;sdiv r2,r2,r11;cmp r2,#72;ble vx_low;movs r2,#72;vx_low:cmp r2,#-72; bge vx_done;movs r2,#0;subs r2,#72;vx_done:str r2,[r9,#120];ldr r2,[r9,#116];subs r2,r1,r2;movs r3,#100;mul r2,r3,r2;sdiv r2,r2,r11;cmp r2,#72;ble vy_low;movs r2,#72;vy_low:cmp r2,#-72;bge vy_done;movs r2,#0;subs r2,#72;vy_done:str r2,[r9,#124];vel_done:str r0,[r9,#112];str r1,[r9,#116];str r10,[r9,#16];
            ldr r2,[sp,#8];lsr r2,r2,#1;ands r2,r2,#3;cmp r2,#3;beq target_follow;cmp r2,#1;beq target_center;cmp r2,#2;beq target_golden;movw r2,#360;cmp r0,r2;bls tx240;movw r2,#480;b tx_done;tx240:movs r2,#240;tx_done:str r2,[r9,#88];movs r2,#240;cmp r1,r2;bls ty160;movw r2,#320;b ty_done;ty160:movs r2,#160;ty_done:str r2,[r9,#92];b target_ready;
            target_center:movw r2,#360;str r2,[r9,#88];movs r2,#240;str r2,[r9,#92];b target_ready;
            target_golden:movw r2,#360;cmp r0,r2;bls gx275;movw r2,#445;b gx_done;gx275:movw r2,#275;gx_done:str r2,[r9,#88];movs r2,#240;cmp r1,r2;bls gy183;movw r2,#297;b gy_done;gy183:movw r2,#183;gy_done:str r2,[r9,#92];
            target_follow:ldr r2,[r9,#140];cmp r2,#0;beq target_follow_face;ldr r2,[r9,#132];str r2,[r9,#88];ldr r2,[r9,#136];str r2,[r9,#92];b target_ready;
            target_follow_face:str r0,[r9,#88];str r1,[r9,#92];b target_ready;
            target_ready:ldr r2,[r9,#88];subs r2,r0,r2;it lt;rsblt r2,r2,#0;ldr r3,[r9,#92];subs r3,r1,r3;it lt;rsblt r3,r3,#0;cmp r2,#36;bhi dev_enter;cmp r3,#24;bhi dev_enter;cmp r2,#21;blo dev_align;cmp r3,#14;bhs draw_single;dev_align:movs r0,#1;str r0,[r9,#96];b draw_single;dev_enter:movs r0,#0;str r0,[r9,#96];
            draw_single:ldr r0,[r9,#88];cmp r0,#0;beq static_done;ldr r0,[r9,#96];cmp r0,#0;beq colour_warn;{c('r7',0xFF00BBAA)}b colour_done;colour_warn:{c('r7',0xFFFFCC00)}colour_done:
            ldr r0,[r9,#88];subs r0,#6;ldr r1,[r9,#92];subs r1,#6;movs r2,#12;movs r3,#2;bl rect_line;ldr r0,[r9,#88];subs r0,#6;ldr r1,[r9,#92];adds r1,#4;movs r2,#12;movs r3,#2;bl rect_line;ldr r0,[r9,#88];subs r0,#6;ldr r1,[r9,#92];subs r1,#4;movs r2,#2;movs r3,#8;bl rect_line;ldr r0,[r9,#88];adds r0,#4;ldr r1,[r9,#92];subs r1,#4;movs r2,#2;movs r3,#8;bl rect_line;movs r5,#0;bl corner_marks;add r4,r9,#24;ldrh r1,[r4,#2];ldrh r2,[r4,#4];subs r1,r1,r2;cmp r1,#24;blo headroom;cmp r1,#96;bls static_done;headroom:{c('r7',0xFFFFCC00)}movw r0,#320;movs r1,#4;movs r2,#80;movs r3,#4;bl rect_line;b static_done;
            draw_multi:movs r0,#2;str r0,[r9,#108];movs r0,#0;str r0,[r9,#104];str r10,[r9,#100];{c('r7',0xFF00BBAA)}movs r5,#0;multi_loop:cmp r5,r6;bhs static_done;bl corner_marks;adds r5,#1;b multi_loop;
            no_face:movs r0,#1;str r0,[r9,#8];ldr r0,[r9,#20];adds r0,#1;str r0,[r9,#20];b degrade_check;
            unavailable:movs r0,#0;str r0,[r9,#8];ldr r0,[r9,#20];adds r0,#1;str r0,[r9,#20];degrade_check:ldr r0,[r9,#108];cmp r0,#1;bne clear_dyn;ldr r0,[r9,#100];cmp r0,#0;beq clear_dyn;subs r1,r10,r0;movw r2,#{logic.DEGRADE_HOLD_MS};cmp r1,r2;bhi clear_dyn;ldr r0,[r9,#112];ldr r2,[r9,#120];mul r2,r1,r2;movs r3,#100;sdiv r2,r2,r3;adds r0,r0,r2;cmp r0,#0;bge pred_x_hi;movs r0,#0;pred_x_hi:movw r2,#720;cmp r0,r2;ble pred_y;mov r0,r2;pred_y:ldr r2,[r9,#116];ldr r3,[r9,#124];mul r3,r1,r3;movs r12,#100;sdiv r3,r3,r12;adds r2,r2,r3;cmp r2,#0;bge pred_y_hi;movs r2,#0;pred_y_hi:movw r3,#480;cmp r2,r3;ble pred_store;mov r2,r3;pred_store:add r3,r9,#24;strh r0,[r3];strh r2,[r3,#2];b draw_single;
            clear_dyn:movs r0,#0;str r0,[r9,#108];str r0,[r9,#104];str r0,[r9,#12];str r0,[r9,#88];
            static_done:{c('r0',blend)}ldr r1,[sp,#0];{c('r2',1)}{n(seti)}{c('r0',blend_src)}ldr r1,[sp,#4];{c('r2',1)}{n(seti)}done:add sp,#32;pop {{r4-r11,pc}};
            corner_marks:push {{r5,lr}};add r4,r9,#24;add r4,r4,r5,lsl #4;ldrh r0,[r4];ldrh r1,[r4,#2];ldrh r2,[r4,#4];sub r0,r0,r2;sub r1,r1,r2;movs r2,#12;movs r3,#2;bl rect_line;add r4,r9,#24;ldr r5,[sp];add r4,r4,r5,lsl #4;ldrh r0,[r4];ldrh r1,[r4,#2];ldrh r2,[r4,#4];add r0,r0,r2;subs r0,#12;sub r1,r1,r2;movs r2,#12;movs r3,#2;bl rect_line;add r4,r9,#24;ldr r5,[sp];add r4,r4,r5,lsl #4;ldrh r0,[r4];ldrh r1,[r4,#2];ldrh r2,[r4,#4];sub r0,r0,r2;add r1,r1,r2;subs r1,#2;movs r2,#12;movs r3,#2;bl rect_line;add r4,r9,#24;ldr r5,[sp];add r4,r4,r5,lsl #4;ldrh r0,[r4];ldrh r1,[r4,#2];ldrh r2,[r4,#4];add r0,r0,r2;subs r0,#12;add r1,r1,r2;subs r1,#2;movs r2,#12;movs r3,#2;bl rect_line;pop {{r5,pc}};
            rect_line:push {{lr}};sub sp,#28;str r0,[sp];mov.w r12,#480;sub r12,r12,r1;sub r12,r12,r3;str r12,[sp,#4];str r2,[sp,#8];str r3,[sp,#12];str r7,[sp,#16];movs r0,#0;str r0,[sp,#20];str r0,[sp,#24];mov r0,sp;{n(rect)};add sp,#28;pop {{pc}};
        ''', draw, SIZES['compguide_draw']))
        plan.overlay_draw_extras = list(getattr(plan, 'overlay_draw_extras', ())) + [draw]
    return dict(page_offset=page_offset, state_offset=state_offset,
                allocation_size=ghost_offset + FILE_BYTES, codes=codes)


def finish(plan, f, extension, identifiers):
    ids = plan.alloc(struct.pack(f'<{ROWS}I', *identifiers))
    extension['codes']['compguide_open'] = extension['codes']['compguide_open'].replace('COMP_IDS;', c('r1', ids))
    for name, source in extension['codes'].items():
        try:
            plan.put(f[name], assemble(source, f[name], SIZES[name]))
        except Exception:
            print('compguide assemble failed:', name); print(source); raise
    plan.features['composition_guide'] = dict(default='Off', page_index=PAGE_INDEX,
        rows=list(LABELS), ghost=dict(path=GHOST_PATH, grid=(GRID_W, GRID_H), cell=CELL,
        file_bytes=FILE_BYTES, payload_bytes=PAYLOAD_BYTES, status_offset=GHOST_STATUS_OFFSET),
        target_modes=list(TARGETS), camera_verified=False,
        page_offset=extension['page_offset'], state_offset=extension['state_offset'],
        degrade=dict(hold_ms=logic.DEGRADE_HOLD_MS, recovery_ms=RECOVERY_MS),
        ghost_buffer_offset=extension['allocation_size'] - FILE_BYTES,
        functions={k: hex(f[k] | 1) for k in SIZES})
