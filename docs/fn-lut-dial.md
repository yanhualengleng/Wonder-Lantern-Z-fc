# Fn + dial photo LUT cycling (experimental)

The `fn-lut-dial` preset adds an **Off / Fn + dial** item under
*Image effects* (`Fn + dial: Photo LUT`, page 992). It is **Off by default**
and not part of `full`; the choice persists in `ZFC/WL.CFG` under tag `WFL1`.
Selecting the preset automatically pulls in `photo-lut` and
`iso-double-click`.

## Gesture

On the photo shooting screen, hold the body **Fn** button and turn the front
or rear dial:

- The photo LUT slot cycles `OFF → 1..16 → OFF`; reverse dial direction
  cycles backwards. Empty slots are skipped (`plut_next_slot` semantics, the
  same as the i-menu picker list).
- The top HUD shows `LUT: OFF` or `LUT XX: <name>` for 3 s
  (`plut_draw_hud`).
- Releasing Fn ends the gesture and saves the slot once (`plut_save`), so the
  selection survives restart and matches the Photo LUT menu page and i-menu
  picker (single `plut` state source).
- While Fn is held, dial words in the switch message are zeroed so the dial
  does not also change exposure. Fn's own stock function is **not**
  suppressed: the Fn press still does whatever it is assigned to.

## Coexistence with Fn x2 Auto ISO

Both gestures share the switch-message dequeue hook
(`iso_double_click.py`). A dial turn while Fn is held cancels the
double-press phase, so *press – dial – release – press* does not toggle Auto
ISO. Plain double-press still toggles Auto ISO, and disabling Fn x2 in its
menu does not disable Fn + dial (and vice versa). With the Fn + dial toggle
Off, nothing is intercepted and the gesture code is unchanged.

## Not camera-verified

- Dial words `+0x54..+0x60` treated as signed step counts (summed, capped at
  8 steps per message): direction sign and per-detent magnitude need a camera
  check. If a detent reports more than one count, slots will skip.
- Zeroing the dial words actually suppressing the exposure change.
- `plut_draw_hud` / preview / `plut_save` (SD write on Fn release) running in
  the switch-dequeue context.
- Page index 992, root/current text slots 115/288, effects category at
  8 rows.
- Interaction with the stock Fn assignment (e.g. AE-L while cycling).

## Camera checklist

1. Menu: *Image effects → Fn + dial: Photo LUT* opens, Off selected; set
   **Fn + dial**, leave and re-enter (value sticks), power-cycle (sticks).
2. Shooting screen: hold Fn, turn rear dial one detent → HUD shows next
   non-empty slot, preview changes, exposure values do **not** change.
3. Reverse dial → previous slot; keep turning past 16 → OFF, past OFF → 16
   (or last non-empty). Front dial same.
4. Release Fn, open Photo LUT menu page and i-menu picker → same slot;
   power-cycle → slot retained.
5. Fn double-press still toggles Auto ISO; press–dial–release–press does not.
6. Toggle Off → Fn + dial changes exposure as stock, no HUD.
7. Movie mode and menus/playback: Fn + dial does nothing extra.
8. Note any lag on Fn release (SD save) or HUD glitches.
