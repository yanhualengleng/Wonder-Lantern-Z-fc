# SPDX-License-Identifier: LicenseRef-Wonder-Lantern-Community
# Copyright (c) 2026 Parker and contributors
"""Cloud-color (云创) C1 experiment menu page (page 993, default Off).

Scans A:\\ZFC\\NP3\\B01..B16.YF4 (1 KiB tables) only when a slot is selected,
reloaded, or restored at boot -- never on menu page entry and never in the
overlay draw. A validated 848-byte table is copied into the enlarged
photo LUT mipu_buf and applied through the existing plut_mipu_overlay gate
(MP01+HS01 part; the RG01 tail is stored but not written to hardware, no
Z fc RG01 write path is known). Cloud and photo LUT are mutually exclusive:
a loaded cloud slot clears the photo LUT slot (remembered as history), and
selecting a photo LUT slot clears cloud (plut UI calls cloud_clear). A
missing/invalid file only sets the status row and never disturbs the
photo LUT. Not camera-verified; experimental preset only.
"""
import struct

from ...assembly import assemble, constant as c, invoke as n
from ..menu.layout import EMPTY_SLOT
from ..menu.slots import BLOCKS, shared, shared_choice_multi
from ..menu.ui import UI_FOCUS_ROW, UI_OPEN_PAGE, list_top, liveview_gate
from .cloud_color import FILE_BYTES, MAGIC, RG01_MAGIC, SLOTS, TABLE_BYTES
from .photo_lut import (
    CACHE_CLEAN_INVALIDATE, FS_CLOSE, FS_OPEN, FS_READ, FS_SEEK, MENU_BLOCK_CELL,
    MIPU_MAGIC, PICTURE_CONTROL_KEY, PROP_GET, PROP_SET, RAM_MARK, RTOS_SLEEP,
    SNAP_GEN, STOCK_SNAP_BYTES, VG_UI_PHASE,
)
from ...host.photo_lut import HSL_MAGIC

PAGE_INDEX = 993  # 992 is fn-lut-dial; 989 collision lesson: declare() guards duplicates
ROWS = 3
TITLE_SLOT, LABEL_SLOT, MARK_SLOT = shared_choice_multi('cloud')
_POOL = shared('choice6', 'cloud')
LABEL_SLOTS = tuple(_POOL[1:4])
MARK_SLOTS = tuple(_POOL[7:10])
ROOT_SLOT, CURRENT_SLOT = BLOCKS['cloud_root'][0], BLOCKS['cloud_value'][0]
TITLE = '云创滤镜'
# State words: +0 selected slot, +4 photo LUT history, +8 fd, +12 status
# (0 off, 1 loaded, 2 no file, 3 invalid), +16 loaded slot, +20 load lock,
# +24 last draw ms, +28 pad; then the 1 KiB file buffer (64-byte aligned).
SIZES = dict(cloud_get=96, cloud_labels=384, cloud_page_labels=768,
             cloud_open=192, cloud_action=640, cloud_load=1536,
             cloud_clear=256, cloud_unapply=320, cloud_refresh=384,
             cloud_draw=1024, cloud_save=640, cloud_restore=192,
             cloud_restore_cfg=640, cloud_close=128)
DRAW_INTERVAL_MS = 250


def _resolve(f, cell, reg, fail):
    """reg = runtime address stored in a build-time cell (RAM marker aware)."""
    return (f'{c(reg, f[cell])}ldr {reg},[{reg}];cmp {reg},#0;beq {fail};'
            f'{c("r12", RAM_MARK)}cmp {reg},r12;blo {fail}_ok;sub {reg},{reg},r12;'
            f'{c("r12", f["cloud_ram_offset_cell"])}ldr r12,[r12];add {reg},{reg},r12;'
            f'{c("r12", MENU_BLOCK_CELL)}ldr r12,[r12];add {reg},{reg},r12;{fail}_ok:')


def prepare(plan, f, resources, allocation_size):
    for name, size in SIZES.items():
        if name not in f:  # cloud_clear is pre-allocated by the framework
            f[name] = plan.alloc(bytes(size))
    page_offset, state_offset = allocation_size, allocation_size + 44
    buf_offset = (state_offset + 64 + 63) & ~63
    buf_rel = buf_offset - state_offset
    title = resources.alloc('Cloud color', (TITLE, TITLE))
    row_pairs = (('Slot', '槽位'), ('Status (reload)', '状态（重载）'),
                 ('Quick off', '一键关闭'))
    labels = plan.alloc(struct.pack('<3I', *(
        resources.alloc(en, (zh, zh)) for en, zh in row_pairs)))
    slot_names = plan.alloc(struct.pack(f'<{len(SLOTS)}I', *(
        resources.alloc(s) for s in SLOTS)))
    status_pairs = (('Off', '关'), ('Loaded', '已加载'), ('No file', '无文件'),
                    ('Invalid', '无效'), ('Not loaded', '未加载'))
    statuses = plan.alloc(struct.pack('<5I', *(
        resources.alloc(en, (zh, zh)) for en, zh in status_pairs)))
    empty = resources.alloc('')
    path = plan.alloc(b'A:\\ZFC\\WL.CFG\0')
    call = lambda name: n(f[name])
    from ..sound.settings import settings_code
    persistence = settings_code(
        f, path, state_get='cloud_get', close='cloud_close', magic=MAGIC,
        enabled_offset=0, selected_offset=4, fd_offset=8,
        enabled_max=16, selected_max=16,
        load_sound=False, restore_enabled=True,
    )
    codes = {new: persistence[old] for old, new in (
        ('save_settings', 'cloud_save'), ('restore_settings', 'cloud_restore_cfg'),
        ('settings_close', 'cloud_close'))}
    codes['cloud_get'] = f'''push {{r4,lr}};{call('get')}cmp r0,#0;beq done;
        {c('r1', state_offset)}add r0,r0,r1;done:pop {{r4,pc}};'''
    codes['cloud_labels'] = f'''push {{r4,lr}};
        {c('r0', title)}{c('r1', ROOT_SLOT)};movs r2,#0;{call('text')}
        {call('cloud_get')}movs r4,#0;cmp r0,#0;beq ready;ldr r4,[r0];cmp r4,#16;it hi;movhi r4,#0;
        ready:{c('r0', slot_names)}ldr r0,[r0,r4,lsl #2];{c('r1', CURRENT_SLOT)};movs r2,#0;{call('text')}
        movs r0,#0;pop {{r4,pc}};'''
    codes['cloud_page_labels'] = f'''push {{r4-r6,lr}};
        {c('r0', title)}{c('r1', TITLE_SLOT)};movs r2,#0;{call('text')}
        {c('r0', title)}{c('r1', ROOT_SLOT)};movs r2,#0;{call('text')}
        {call('cloud_get')}mov r4,r0;movs r5,#0;movs r6,#0;cmp r4,#0;beq rows;
        ldr r5,[r4];cmp r5,#16;it hi;movhi r5,#0;ldr r6,[r4,#12];cmp r6,#3;it hi;movhi r6,#3;
        rows:{c('r1', labels)}ldr r0,[r1];{c('r1', LABEL_SLOTS[0])};movs r2,#0;{call('text')}
        {c('r1', labels)}ldr r0,[r1,#4];{c('r1', LABEL_SLOTS[1])};movs r2,#0;{call('text')}
        {c('r1', labels)}ldr r0,[r1,#8];{c('r1', LABEL_SLOTS[2])};movs r2,#0;{call('text')}
        {c('r0', slot_names)}ldr r0,[r0,r5,lsl #2];{c('r1', MARK_SLOTS[0])};movs r2,#0;{call('text')}
        cmp r5,#0;bne st_sel;movs r6,#0;b st_put;
        st_sel:cmp r6,#0;bne st_put;movs r6,#4;
        st_put:{c('r0', statuses)}ldr r0,[r0,r6,lsl #2];{c('r1', MARK_SLOTS[1])};movs r2,#0;{call('text')}
        {c('r0', empty)}{c('r1', MARK_SLOTS[2])};movs r2,#0;{call('text')}
        {c('r0', slot_names)}ldr r0,[r0,r5,lsl #2];{c('r1', CURRENT_SLOT)};movs r2,#0;{call('text')}
        movs r0,#0;pop {{r4-r6,pc}};'''
    # cloud_refresh: bump both MIPU instances' SNAP_GEN and nudge Picture
    # Control in live view, mirroring plut_apply_preview's ap_refresh.
    codes['cloud_refresh'] = f'''push {{r4-r6,lr}};
        {_resolve(f, 'cloud_snap_cell', 'r4', 'rf_done')}
        ldr r0,[r4,#{SNAP_GEN}];adds r0,#1;str r0,[r4,#{SNAP_GEN}];
        {c('r1', STOCK_SNAP_BYTES)}add r1,r4,r1;str r0,[r1,#{SNAP_GEN}];dmb sy;
        {c('r0', VG_UI_PHASE)}ldrb r0,[r0];cmp r0,#1;beq rf_ph;cmp r0,#2;bne rf_done;
        rf_ph:{c('r0', PICTURE_CONTROL_KEY)}{n(PROP_GET)}mov r5,r0;cmp r5,#36;bhi rf_done;
        movs r1,#1;cmp r5,#1;it eq;moveq r1,#2;{c('r0', PICTURE_CONTROL_KEY)}{n(PROP_SET)}
        movs r0,#20;{n(RTOS_SLEEP)}
        {c('r0', PICTURE_CONTROL_KEY)}mov r1,r5;{n(PROP_SET)}
        rf_done:movs r0,#0;pop {{r4-r6,pc}};'''
    # cloud_unapply: clear the MIPU magic + refresh, only while the photo
    # LUT is off (otherwise mipu_buf holds the photo LUT preview table).
    codes['cloud_unapply'] = f'''push {{r4,lr}};
        {call('plut_get')}cmp r0,#0;beq ua_go;ldr r0,[r0];cmp r0,#0;bne ua_done;
        ua_go:{_resolve(f, 'cloud_mipu_cell', 'r4', 'ua_done')}
        movs r0,#0;str r0,[r4];dmb sy;{call('cloud_refresh')}
        ua_done:movs r0,#0;pop {{r4,pc}};'''
    # cloud_clear: called by plut UI when a photo LUT slot is selected.
    codes['cloud_clear'] = f'''push {{r4,lr}};{call('cloud_get')}cmp r0,#0;beq done;mov r4,r0;
        ldr r0,[r4];ldr r1,[r4,#16];orrs r0,r0,r1;beq done;
        movs r0,#0;str r0,[r4];str r0,[r4,#12];str r0,[r4,#16];dmb ish;{call('cloud_save')}
        done:movs r0,#0;pop {{r4,pc}};'''
    codes['cloud_load'] = f'''push {{r4-r11,lr}};sub sp,#48;mov r5,r0;movs r6,#3;
        {call('cloud_get')}cmp r0,#0;beq ld_ret;mov r4,r0;
        cmp r5,#1;blo ld_ret;cmp r5,#16;bhi ld_ret;
        add r10,r4,#20;movs r12,#16;
        ld_lock:ldrex r0,[r10];cmp r0,#0;bne ld_busy;movs r1,#1;strex r2,r1,[r10];cmp r2,#0;beq ld_locked;
        subs r12,#1;bne ld_lock;b ld_busy;
        ld_busy:clrex;ldr r6,[r4,#12];b ld_ret;
        ld_locked:dmb sy;
        mov r0,sp;
        {c('r1', int.from_bytes(b'A:\\Z', 'little'))}str r1,[r0,#0];
        {c('r1', int.from_bytes(b'FC\\N', 'little'))}str r1,[r0,#4];
        {c('r1', int.from_bytes(b'P3\\B', 'little'))}str r1,[r0,#8];
        {c('r1', int.from_bytes(b'00.Y', 'little'))}str r1,[r0,#12];
        {c('r1', int.from_bytes(b'F4\0\0', 'little'))}str r1,[r0,#16];
        movs r1,#10;udiv r2,r5,r1;mls r3,r2,r1,r5;adds r2,#48;strb r2,[r0,#12];adds r3,#48;strb r3,[r0,#13];
        movs r1,#0;movs r2,#0x20;{n(FS_OPEN)}mov r7,r0;cmp r7,#0;blt ld_nofile;
        mov r0,r7;movs r1,#0;movs r2,#2;add r3,sp,#24;{n(FS_SEEK)}cmp r0,#0;bne ld_bad_close;
        ldr r0,[sp,#24];{c('r1', FILE_BYTES)}cmp r0,r1;bne ld_bad_close;
        mov r0,r7;movs r1,#0;movs r2,#0;add r3,sp,#24;{n(FS_SEEK)}cmp r0,#0;bne ld_bad_close;
        {c('r8', buf_rel)}add r8,r8,r4;
        mov r0,r8;{c('r1', FILE_BYTES)}{n(CACHE_CLEAN_INVALIDATE)}
        movs r0,#0;str r0,[sp,#24];mov r0,r7;mov r1,r8;{c('r2', FILE_BYTES)}add r3,sp,#24;{n(FS_READ)}
        mov r9,r0;mov r0,r7;{n(FS_CLOSE)}
        cmp r9,#0;bne ld_invalid;ldr r0,[sp,#24];{c('r1', FILE_BYTES)}cmp r0,r1;bne ld_invalid;
        mov r0,r8;{c('r1', FILE_BYTES)}{n(CACHE_CLEAN_INVALIDATE)}
        movs r9,#0;
        ld_scan:add r10,r8,r9;ldr r0,[r10];{c('r1', MIPU_MAGIC)}cmp r0,r1;bne ld_next;
        ldr r0,[r10,#4];tst r0,#1;beq ld_next;
        ldr r0,[r10,#144];{c('r1', HSL_MAGIC)}cmp r0,r1;bne ld_next;
        ldr r0,[r10,#148];tst r0,#1;beq ld_next;
        {c('r1', 408)}ldr r0,[r10,r1];{c('r1', RG01_MAGIC)}cmp r0,r1;bne ld_next;
        b ld_found;
        ld_next:adds r9,#4;cmp r9,#{FILE_BYTES - TABLE_BYTES};bls ld_scan;b ld_invalid;
        ld_bad_close:mov r0,r7;{n(FS_CLOSE)}b ld_invalid;
        ld_nofile:movs r6,#2;b ld_fail;
        ld_invalid:movs r6,#3;
        ld_fail:movs r0,#0;str r0,[r4,#16];str r6,[r4,#12];dmb ish;{call('cloud_unapply')}b ld_unlock;
        ld_found:{_resolve(f, 'cloud_mipu_cell', 'r11', 'ld_invalid')}
        {call('plut_get')}cmp r0,#0;beq ld_copy;mov r10,r0;ldr r0,[r10];cmp r0,#0;beq ld_copy;
        str r0,[r4,#4];movs r0,#0;str r0,[r10];dmb ish;{call('plut_save')}
        {c('r3', f['plut_core_cell'])}ldr r3,[r3];cmp r3,#0;beq ld_copy;adds r3,#17;
        mov r0,r10;movs r1,#0;movs r2,#1;blx r3;
        ld_copy:add r9,r8,r9;movs r0,#0;str r0,[r11];dmb sy;
        adds r0,r9,#4;adds r1,r11,#4;movs r2,#{(TABLE_BYTES - 4) // 4};
        ld_cp:ldr r3,[r0],#4;str r3,[r1],#4;subs r2,#1;bne ld_cp;
        dmb sy;{c('r0', MIPU_MAGIC)}str r0,[r11];dmb sy;
        str r5,[r4,#16];movs r6,#1;str r6,[r4,#12];dmb ish;{call('cloud_refresh')}
        ld_unlock:movs r0,#0;str r0,[r4,#20];dmb ish;
        ld_ret:mov r0,r6;add sp,#48;pop {{r4-r11,pc}};'''
    codes['cloud_action'] = f'''push {{r4-r7,lr}};mov r4,r0;ldrh r5,[r4,#22];ldrh r0,[r4,#24];add r5,r5,r0;
        cmp r5,#2;bhi done;{call('cloud_get')}cmp r0,#0;beq done;mov r6,r0;
        cmp r5,#1;beq reload;cmp r5,#2;beq quick_off;
        ldr r7,[r6];adds r7,#1;cmp r7,#17;blo slot_ok;movs r7,#0;
        slot_ok:str r7,[r6];cmp r7,#0;beq off_path;mov r0,r7;{call('cloud_load')}b save;
        reload:ldr r7,[r6];cmp r7,#0;beq refresh;mov r0,r7;{call('cloud_load')}b save;
        quick_off:movs r7,#0;str r7,[r6];
        off_path:movs r0,#0;str r0,[r6,#12];str r0,[r6,#16];{call('cloud_unapply')}
        save:dmb ish;{call('cloud_save')}cmp r0,#1;beq refresh;mov r0,r4;{call('show_error')}b done;
        refresh:{call('cloud_page_labels')}mov r0,r4;{call('page_return')}
        done:movs r0,#0;pop {{r4-r7,pc}};'''
    codes['cloud_restore'] = f'''push {{r4,lr}};{call('cloud_restore_cfg')}
        {call('cloud_get')}cmp r0,#0;beq done;ldr r4,[r0];cmp r4,#1;blo done;cmp r4,#16;bhi done;
        mov r0,r4;{call('cloud_load')}
        done:movs r0,#0;pop {{r4,pc}};'''
    codes['cloud_open'] = f'''push {{r4,lr}};{call('ensure')}cmp r0,#0;beq done;{list_top(page_offset)}
        {call('cloud_page_labels')}movs r0,#2;{c('r1', PAGE_INDEX)}{n(UI_OPEN_PAGE)}
        {call('get')}{c('r1', page_offset)}add r0,r0,r1;
        CLOUD_IDS;ldr r1,[r1];{n(UI_FOCUS_ROW)}
        done:movs r0,#0;pop {{r4,pc}};'''
    if getattr(plan, 'overlay_available', False):
        draw = f['cloud_draw']
        rect = plan.profile.natives['vg_rect']
        geti, seti = plan.profile.natives['vg_geti'], plan.profile.natives['vg_seti']
        blend = plan.profile.data['vg_blend']
        blend_src = plan.profile.data['vg_blend_src']
        ms_clock = plan.profile.data['ms_clock']
        plan.put(draw, assemble(f'''push {{r4-r7,lr}};sub sp,#32;{liveview_gate(plan.profile.data)}
            {call('cloud_get')}cmp r0,#0;beq done;mov r4,r0;ldr r0,[r4,#12];cmp r0,#1;bne done;
            ldr r0,[r4,#16];cmp r0,#0;beq done;ldr r1,[r4];cmp r0,r1;bne done;
            {c('r0', ms_clock)}ldr r5,[r0];ldr r0,[r4,#24];subs r0,r5,r0;movw r1,#{DRAW_INTERVAL_MS};cmp r0,r1;blo done;
            str r5,[r4,#24];
            {c('r0', blend)}movs r1,#0;{n(geti)}str r0,[sp];{c('r0', blend_src)}movs r1,#0;{n(geti)}str r0,[sp,#4];
            {c('r0', blend)}movs r1,#1;{c('r2', 1)}{n(seti)}{c('r0', blend_src)}movs r1,#1;{c('r2', 1)}{n(seti)}
            {c('r7', 0xFF00CCFF)}movs r0,#8;movs r1,#8;movs r2,#48;movs r3,#6;bl rect_line;
            {c('r0', blend)}ldr r1,[sp];{c('r2', 1)}{n(seti)}{c('r0', blend_src)}ldr r1,[sp,#4];{c('r2', 1)}{n(seti)}
            done:add sp,#32;pop {{r4-r7,pc}};
            rect_line:push {{lr}};sub sp,#28;str r0,[sp];mov.w r12,#480;sub r12,r12,r1;sub r12,r12,r3;str r12,[sp,#4];str r2,[sp,#8];str r3,[sp,#12];str r7,[sp,#16];movs r0,#0;str r0,[sp,#20];str r0,[sp,#24];mov r0,sp;{n(rect)};add sp,#28;pop {{pc}};''', draw, SIZES['cloud_draw']))
        plan.overlay_draw_extras = list(getattr(plan, 'overlay_draw_extras', ())) + [draw]
    return dict(page_offset=page_offset, state_offset=state_offset,
                allocation_size=buf_offset + FILE_BYTES, codes=codes)


def finish(plan, f, extension, identifiers):
    ids = plan.alloc(struct.pack(f'<{ROWS}I', *identifiers))
    extension['codes']['cloud_open'] = extension['codes']['cloud_open'].replace(
        'CLOUD_IDS;', c('r1', ids))
    for name, source in extension['codes'].items():
        try:
            plan.put(f[name], assemble(source, f[name], SIZES[name]))
        except Exception:
            print('cloud assemble failed:', name)
            print(source)
            raise
    if 'cloud_state_offset_cell' in f:
        plan.put(f['cloud_state_offset_cell'], struct.pack('<I', extension['state_offset']))
    plan.features['cloud_color'] = dict(
        page_index=PAGE_INDEX, state_offset=extension['state_offset'],
        page_offset=extension['page_offset'], tag='WCL1', slots=list(SLOTS),
        root_slot=ROOT_SLOT, current_slot=CURRENT_SLOT,
        mipu_cell=hex(f['cloud_mipu_cell']), snap_cell=hex(f['cloud_snap_cell']),
        ram_offset_cell=hex(f['cloud_ram_offset_cell']),
        state_offset_cell=hex(f['cloud_state_offset_cell']),
        table_bytes=TABLE_BYTES, rg01_applied=False, camera_verified=False,
        functions={name: hex(f[name] | 1) for name in SIZES})
