"""Auto ISO on / off by a fast double-press of the body Fn button on Nikon Z fc C 1.81.

Verified Z fc C 1.81 addresses & keys:
- Switch dequeue: 0x102EEB92 (lock 0x1021A236 on 0xC20075FC + 0x20, return 0x102EEB9E)
- Trigger switch: Z fc has a physical ISO dial instead of an ISO button (table 0x1073FF08[36]
  is unmapped 0x01); uses body Fn button (group 0 mask 0x00004000, +0x04 down, +0x0C changed)
- Settings: Photo Auto ISO = 0x40C (lock check 0x104BB60C(0x16, 0)), Movie M Auto ISO = 0xB0A
- UI state = 0xC182CF20 (0 = shooting), shoot mode = 0xC2016C84 + 0x40 (0 = photo, else movie)

Optional Fn-hold + dial photo LUT cycling (fn-lut-dial preset, Off by default,
see fn_lut_ui.py) shares this dequeue hook: while Fn is held on the photo
shooting screen, dial words +0x54..+0x60 cycle the LUT slot through the same
plut state the menu page and i-menu picker use, and the dial words are zeroed
in the message so the caller does not also change exposure. The dial words are
treated as signed step counts (sum over the four words, capped at 8 steps);
that semantics, the zeroing, plut_draw_hud from this context and the plut_save
on Fn release are not camera-verified. Fn's own stock function is not
suppressed; with the toggle Off nothing is intercepted.
"""
import re

from ...assembly import assemble, constant as c, invoke as n, jump
from .fn_lut_ui import DIRTY as FNLUT_DIRTY
from .iso_double_click_ui import PHASE, PRESS_MS, RELEASE_MS
from .photo_lut import ENTRY_HUD, ENTRY_NEXT, ENTRY_PREVIEW

DEQUEUE = 0x102EEB92
DEQUEUE_EXPECTED = bytes.fromhex('70b5' '0446' '7348' '2030' '2bf74cfb')
DEQUEUE_LITERAL, DEQUEUE_R0 = ((DEQUEUE + 4 + 4) & ~3) + 0x1CC, 0xC20075FC
DEQUEUE_LOCK, DEQUEUE_RETURN = 0x1021A236, 0x102EEB9E

# Nikon Z fc body Fn button (switch table 0x1073FF08[9]: group 0 mask 0x00004000, action 0x0B)
BTN_MASK = 0x00004000
DOWN, CHANGED = 0x04, 0x0C
DIALS = (0x54, 0x58, 0x5C, 0x60)
LAST_DOWN = 28
TAP_MS, PAIR_MS = 300, 1000
MS_CLOCK = 0xC18EBB60
UI_SERVICE_PHASE = 0xC18233E4
CREATE_AFTER_MS = 3000
UI_STATE = 0xC182CF20
SHOOT_STATE = 0xC2016C84  # byte +0x40: 0 photo, else movie
GET, SET = 0x1045D964, 0x1045D970
LOCKED = 0x104BB60C
AUTO_ISO_ITEM = 0x16
PHOTO_AUTO_ISO, MOVIE_AUTO_ISO = 0x40C, 0xB0A


def _fnlut_dial(fnlut):
    """Fn held + dial: cycle photo LUT slot. Entered with r4=msg, r5=isodbl
    state, r7=Fn down mask, r0=dial-any, r2=other-button-changed. Falls
    through to fl_no (original logic) unless every gate passes."""
    d = DIALS
    return f'''
        cmp r7, #0; beq fl_no; cmp r0, #0; beq fl_no; cmp r2, #0; bne fl_no;
        {c('r0', UI_STATE)} ldrb r0, [r0]; cmp r0, #0; bne fl_no;
        {c('r0', SHOOT_STATE)} ldrb r0, [r0, #0x40]; cmp r0, #0; bne fl_no;
        {n(fnlut['fnlut_get'])} cmp r0, #0; beq fl_no; ldr r0, [r0]; cmp r0, #1; bne fl_no;
        {n(fnlut['plut_get'])} cmp r0, #0; beq fl_no; mov r9, r0;
        {c('r0', fnlut['core_cell'])} ldr r0, [r0]; cmp r0, #0; beq fl_no; mov r10, r0;
        ldr r0, [r4, #{d[0]}]; ldr r1, [r4, #{d[1]}]; adds r0, r0, r1;
        ldr r1, [r4, #{d[2]}]; adds r0, r0, r1; ldr r1, [r4, #{d[3]}]; adds r0, r0, r1;
        movs r11, #1; cmp r0, #0; bgt fl_steps; beq fl_show; mvn r11, #0; rsbs r0, r0, #0;
        fl_steps: cmp r0, #8; it hi; movhi r0, #8; mov r8, r0;
        ldr r6, [r9]; cmp r6, #16; it hi; movhi r6, #0;
        fl_loop: mov r0, r6; mov r1, r11; add r2, r10, #{ENTRY_NEXT + 1}; blx r2;
        mov r6, r0; subs r8, r8, #1; bne fl_loop;
        ldr r0, [r9]; cmp r0, #16; it hi; movhi r0, #0; cmp r6, r0; beq fl_hud;
        str r6, [r9]; cmp r6, #0; bne fl_prev; movs r0, #0; str r0, [r9, #24];
        fl_prev: dmb ish; mov r0, r9; mov r1, r6; movs r2, #1;
        add r3, r10, #{ENTRY_PREVIEW + 1}; blx r3;
        {n(fnlut['fnlut_get'])} cmp r0, #0; beq fl_hud;
        movs r1, #1; str r1, [r0, #{FNLUT_DIRTY}]; dmb ish; b fl_hud;
        fl_show: ldr r6, [r9]; cmp r6, #16; it hi; movhi r6, #0;
        fl_hud: mov r0, r6; add r2, r10, #{ENTRY_HUD + 1}; blx r2;
        movs r0, #0; str r0, [r4, #{d[0]}]; str r0, [r4, #{d[1]}];
        str r0, [r4, #{d[2]}]; str r0, [r4, #{d[3]}];
        str r0, [r5, #{PHASE}]; b done;
        fl_no:'''


def gesture_source(get, choice, fnlut=None):
    push = 'r4-r11' if fnlut else 'r4-r8'
    # With fnlut, a disabled Fn x2 must not kill Fn+dial: move its check to press.
    have_gate = '' if fnlut else 'ldr r0, [r5]; cmp r0, #0; bne done;'
    press_gate = 'ldr r0, [r5]; cmp r0, #0; bne done;' if fnlut else ''
    if fnlut:
        # Fn+dial needs dial-any (r0) and other-changed (r2) separately, then
        # recomputes the original combined test at fl_no.
        combine = f'''
        ldr r1, [r4, #{CHANGED}]; bic r2, r1, #{BTN_MASK};
        {_fnlut_dial(fnlut)}
        ldr r0, [r4, #{DIALS[0]}]; ldr r1, [r4, #{DIALS[1]}]; orrs r0, r1;
        ldr r1, [r4, #{DIALS[2]}]; orrs r0, r1; ldr r1, [r4, #{DIALS[3]}]; orrs r0, r1;
        ldr r1, [r4, #{CHANGED}]; bic r2, r1, #{BTN_MASK}; orrs r0, r2;
        bne cancel;'''
        release_save = f'''
        {n(fnlut['fnlut_get'])} cmp r0, #0; beq fl_up;
        ldr r1, [r0, #{FNLUT_DIRTY}]; cmp r1, #0; beq fl_up;
        movs r1, #0; str r1, [r0, #{FNLUT_DIRTY}]; dmb ish; {n(fnlut['plut_save'])}
        fl_up:'''
    else:
        combine = f'''
        ldr r1, [r4, #{CHANGED}]; bic r2, r1, #{BTN_MASK}; orrs r0, r2;
        bne cancel;'''
        release_save = ''
    return f'''
        push {{{push}, lr}}; mov r4, r0;
        ldr r0, [r4]; cmp r0, #1; beq done;
        {n(get)} cmp r0, #0; bne have;
        {c('r0', MS_CLOCK)} ldr r0, [r0]; {c('r1', CREATE_AFTER_MS)} cmp r0, r1; blo done;
        {c('r0', UI_SERVICE_PHASE)} ldrb r0, [r0]; cmp r0, #0; beq done;
        {n(choice)} {n(get)} cmp r0, #0; beq done;
        have: mov r5, r0;
        {have_gate}
        {c('r0', MS_CLOCK)} ldr r6, [r0];
        ldr r7, [r4, #{DOWN}]; and r7, r7, #{BTN_MASK};
        ldr r8, [r5, #{LAST_DOWN}]; str r7, [r5, #{LAST_DOWN}];
        ldr r0, [r4, #{DIALS[0]}]; ldr r1, [r4, #{DIALS[1]}]; orrs r0, r1;
        ldr r1, [r4, #{DIALS[2]}]; orrs r0, r1; ldr r1, [r4, #{DIALS[3]}]; orrs r0, r1;
        {combine}
        cmp r7, #0; beq up;
        cmp r8, #0; beq press; tst r1, #{BTN_MASK}; beq done;
        press: {press_gate} ldr r0, [r5, #{PHASE}]; cmp r0, #1; bne first;
        ldr r0, [r5, #{PRESS_MS}]; subs r0, r6, r0; cmp r0, #{PAIR_MS}; bhi first;
        movs r0, #0; str r0, [r5, #{PHASE}];
        {c('r0', UI_STATE)} ldrb r0, [r0]; cmp r0, #0; bne done;
        {c('r0', SHOOT_STATE)} ldrb r0, [r0, #0x40]; movw r7, #{MOVIE_AUTO_ISO}; cmp r0, #0; bne flip;
        movs r0, #{AUTO_ISO_ITEM}; movs r1, #0; {n(LOCKED)} cmp r0, #0; bne done;
        movw r7, #{PHOTO_AUTO_ISO};
        flip: mov r0, r7; {n(GET)} movs r1, #0; cmp r0, #1; beq write; movs r1, #1;
        write:
        mov r0, r7; {n(SET)} b done;
        first: movs r0, #1; str r0, [r5, #{PHASE}]; str r6, [r5, #{PRESS_MS}]; b done;
        up: cmp r8, #0; beq done;
        str r6, [r5, #{RELEASE_MS}];{release_save}
        ldr r0, [r5, #{PHASE}]; cmp r0, #1; bne done;
        ldr r0, [r5, #{PRESS_MS}]; subs r0, r6, r0; cmp r0, #{TAP_MS}; bls done;
        cancel: movs r0, #0; str r0, [r5, #{PHASE}];
        done: pop {{{push}, pc}};
    '''


def add(plan, fnlut=False):
    get, choice = getattr(plan, 'isodbl_get', None), getattr(plan, 'isodbl_choice', None)
    if not get or not choice:
        raise ValueError('iso-double-click needs its menu page (the menu framework)')
    if plan.image.read(DEQUEUE, len(DEQUEUE_EXPECTED)) != DEQUEUE_EXPECTED:
        raise ValueError('Unexpected Z fc stock switch-message dequeue')
    if plan.image.words(DEQUEUE_LITERAL, 1)[0] != DEQUEUE_R0:
        raise ValueError('Z fc switch-message dequeue does not lock 0xC20075FC + 0x20')
    fnlut_addrs = None
    if fnlut:
        control = plan.features.get('photo_lut_control')
        if not control or not getattr(plan, 'fnlut_get', None):
            raise ValueError('fn-lut-dial needs photo-lut and its menu page')
        fnlut_addrs = dict(
            fnlut_get=plan.fnlut_get,
            plut_get=int(control['functions']['plut_get'], 16) & ~1,
            plut_save=int(control['functions']['plut_save'], 16) & ~1,
            core_cell=int(control['core_cell'], 16),
        )
    size = 1024 if fnlut else 384
    gesture = plan.alloc(bytes(size))
    plan.put(gesture, assemble(re.sub(r'/\*.*?\*/', '', gesture_source(get, choice, fnlut_addrs), flags=re.S), gesture, size))
    wrapper = plan.alloc(bytes(96))
    plan.put(wrapper, assemble(f'''
        push {{r4, lr}}; mov r4, r0; bl stock;
        cbnz r4, out; cbz r0, out;
        push {{r0, r1}}; {n(gesture)} pop {{r0, r1}};
        out: pop {{r4, pc}};
        stock: push {{r4, r5, r6, lr}}; mov r4, r0; {c('r0', DEQUEUE_R0)} adds r0, #0x20;
        {n(DEQUEUE_LOCK)} ldr.w pc, ={DEQUEUE_RETURN | 1};
    ''', wrapper, 96))
    plan.edit(DEQUEUE, jump(DEQUEUE, wrapper, len(DEQUEUE_EXPECTED)),
              'Fn double press: toggle Auto ISO from switch-message dequeue', DEQUEUE_EXPECTED)
    plan.features['iso_double_click'] = dict(
        dequeue_hook=hex(DEQUEUE), wrapper=hex(wrapper), gesture=hex(gesture),
        trigger_switch='Z fc Fn button: group 0 mask 0x00004000 (+0x04 down, +0x0C changed)',
        dials='+0x54..+0x60', tap_ms=TAP_MS, pair_ms=PAIR_MS,
        setting_ids=dict(photo=hex(PHOTO_AUTO_ISO), movie_m=hex(MOVIE_AUTO_ISO)),
        photo_lock_check=f'{LOCKED:#x}({AUTO_ISO_ITEM:#x}, 0)', shooting_screen_only=True,
        settings_file='ZFC/WL.CFG (tag WID1)', default='Enable (Fn x2)', camera_verified=False,
        fn_lut_dial=bool(fnlut),
    )
    return wrapper
