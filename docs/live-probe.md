# Live probe L0 (read-only experiment)

Experimental preset `live-probe`, not included in `full`. Menu item
"Live probe (L0)" under Experimental category, Off by default, saved in
`A:\WL-LIVEPROBE.CFG` (tag **WLV1**, a new marker; not WLP1/WCL1).
Page index 995; root/current text slots 285/286 (`netpr` shrunk
278+9 → 278+3 to free them; 281–284 belong to a parallel line and are
untouched). Row slots come from the shared `choice2` pool. None of this
is camera-verified yet.

Purpose: verify on a real Z fc whether the live-view frame descriptor,
photo/video mode and half-press state can be observed read-only, as the
evidence base for any future live-source work (Open Gate / oversampling,
below). L0 never writes camera memory, never switches layouts, never
starts an encoder and never writes files (the menu toggle's own settings
save aside).

## What it reads (2 Hz, live view only)

The draw hook self-gates with `liveview_gate` (draw target, view kind,
UI phase, overlay-busy flags), so menus/playback draw nothing. Sampling
is capped at 2 Hz (500 ms); the cached strip redraws at most every
200 ms. Per sample it reads only:

- LCD frame descriptor `0x20144000` size word (+0x204: width low half,
  height high half) and pitch word `0x20144240` — the same descriptor
  read path `frame-probe` (G1) uses, but the Y plane itself is **not**
  read, so there is no SMP check or cache-invalidate call.
- Photo/video property `0xC2525C40` (0 = photo, non-zero =
  video/playback; evidence in `features/aspect/mask.py`).
- Half-press word `0xC237FD80` (`modules/af_tracker` `HALF`, non-zero
  while half-pressed).

Descriptor values are range-checked (16–4096 px, pitch between width
and 8192, 4-aligned) for the status cell only; raw values still drive
the bars (clamped). Frame-source switch and memory-pool counterparts
have **no located address** on Z fc: they are shown as unlocated
(grey status cell before the first sample) and are never guessed.

## How to read the strip

Bottom-left strip, three rows of colour bars (no text drawing in the
overlay path, so readings are bar lengths):

| Row | Cells left → right |
| --- | --- |
| y=440 | mode cell (green = photo, magenta = video), half-press cell (yellow = half-pressed, dark grey = released), cyan bar = descriptor height ÷ 2 px (480 → 240 px), green bar = sample count (mod 64, 2 px each) |
| y=450 | blue tag + blue bar = descriptor width ÷ 4 px (720 → 180 px, capped 320), yellow bar = half-press rising-edge count (mod 64) |
| y=460 | orange tag + orange bar = pitch ÷ 4 px (720 → 180 px, capped 320), white bar = samples taken while half-pressed (mod 64) |

Right cell: absent = descriptor in range; red = descriptor out of
range; grey = no sample yet / unlocated items. Note the 2 Hz sampling
aliases short half-presses: a tap shorter than ~500 ms may not register
an edge; hold the half-press to count it.

Expected baseline in photo live view (from G1 evidence): height bar
240 px, width and pitch bars 180 px each, mode green. The interesting
observations are changes when switching photo ↔ video, EVF ↔ LCD, and
during half-press/burst.

## Frame cost

Per OSD draw while Off or outside live view: the five `liveview_gate`
reads plus the enabled check, then return. While On in live view:
sampling tick = 4 word reads + counter updates (no pixel reads, no
cache maintenance); redraw tick = at most 12 `vg_rect` calls
(11 bars/cells + optional status cell), throttled to 200 ms. Compare
`frame-probe`: 48 thumbnail rects + 1 Hz plane sampling. Burst shooting
is never blocked by the probe: it only runs inside the OSD draw hook
and does no waiting, allocation or I/O there.

## Go / no-go for L1

- Go: half-press held → descriptor reads stable, width/height/pitch
  bars match the mode (and change predictably photo ↔ video), edge
  counter increments once per press, no lag in burst/menu/playback.
- No-go: descriptor out of range (red cell) in normal live view, bars
  jump randomly between samples, or mode cell disagrees with the dial.
  Then stop at L0 and do more address archaeology; do not proceed to
  layout switching.

## Open Gate 3:2 / 1080p oversampling — downgraded to design

Not implemented. Both are video readout modes; the Z30 hook points are
model-specific addresses and Z fc has no located readout-mode switch or
frame-size rewrite point. Blindly porting Z30 addresses to Z fc would
crash the body. Prerequisites before any code: (1) locate the Z fc
video readout-mode table / frame-size descriptor equivalent in
firmware; (2) use this probe to confirm the descriptor tracks video
mode changes read-only; (3) only with that camera evidence, design a
default-off, single-variable, reversible write experiment. Probe data
from L0 feeds step (2).

## Camera verification checklist

1. Default Off after install and after restart with On saved; toggle
   On → strip appears in live view only, Off clears it.
2. Photo live view: mode green, height bar ≈240 px, width/pitch bars
   ≈180 px, sample-count bar advancing ~2 steps/s.
3. Hold half-press: half cell yellow, edge count +1 per press,
   white bar advancing while held; release → cell dark.
4. Switch photo ↔ video: note mode cell colour and any descriptor
   bar changes (photograph the strip in each mode).
5. EVF vs LCD, menu, playback: no leftover strip outside live view.
6. Burst (incl. RAW+JPEG): no perceptible lag vs probe Off.
7. Coexistence with composition guide / frame probe / auto photo LUT.

## Removal / recovery

Turn the toggle Off, or remove the SD-card patch (`ZFC/WL.PATCH`) /
use `WL.SKIP` per the main README to return to stock behaviour.
