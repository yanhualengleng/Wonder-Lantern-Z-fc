# Night & focus （星空红光 / 星光视图 / 对焦跳变确认）

The experimental `night-focus` preset adds one page, **Night & focus**, under
Experimental category (page index 994, root/current text slots 283/284, row labels
from the shared `choice6` pool). It has three independent toggles, all Off by
default, persisted in the versioned `ZFC/WL.CFG` settings store under the
`WNF1` tag (legacy fallback `A:\WL-NIGHT.CFG`). `full` does not include this
preset. Nothing here is camera-verified yet.

## 1. Red light （星空红光）

When On, this feature's own overlay elements are drawn in a red palette:
four red corner brackets in live view, and the starlight bars / focus-jump
frame below also turn red instead of amber.

Scope limit, honestly: stock menu resources are not modified, and other
features' overlays (composition-guide lines, ghost, AF frames) keep their
own hardcoded colours — recolouring them needs cross-feature state plumbing
that does not exist yet. For a fully red viewfinder, use red light without
the composition guide. A full-screen red tint was rejected: its fill cost
per frame is unverified on this body.

## 2. Starlight view （星光视图， display-layer degrade)

This is a **preview-gain simulation only, degraded to an indicator**: three
ascending bars at the bottom-left show the simulated +2 EV gain step. It
does **not** brighten the preview image, does **not** change exposure, and
does not affect the captured photo in any way. The intended gain curve
(`starlight_gain` in `night_focus_logic.py`, soft-shoulder +2 EV) is
implemented and unit-tested so a future true preview-gain hook can reuse
it, but no such hook is located on the Z fc and the exposure path is not
touched.

## 3. Focus jump alert （对焦跳变确认）

Read-only. At most every 100 ms (≤10 Hz) the overlay samples the lens
focus-distance code at `0xC2502A70` (u16, Nikon code × 256; the signal
focus-lock already reads). If the distance jumps more than 512 code units
(≈12% distance change) from the tracked baseline, a small hollow frame with
a centre dot appears at the top centre. It is revoked after two consecutive
calm samples (≤128 code units of movement) or after 1500 ms, whichever
comes first; the new distance then becomes the baseline. Slow AF-C motion
is tracked as drift and does not alert. A zero reading (lens reports no
distance) resets the detector silently. Nothing writes AF or lens state.
Thresholds are constants in `night_focus_logic.py` for on-camera tuning;
the assembly mirrors the unit-tested `JumpDetector` state machine.

## Performance

- All three toggles Off: the overlay callback exits after the live-view
  gate and one state read; no sampling, no drawing.
- Sampling (jump alert only): one u16 read plus a few compares, ≤10 Hz.
- Drawing: at most 16 small rectangles per frame (8 red corners + 3
  starlight bars + 5 jump-frame rects), each ≤60×36 px; no full-screen
  fills, no file IO in the draw or page-entry paths.
- Burst shooting: no hooks in the capture path; the draw callback is the
  same OSD overlay path composition-guide/frame-probe already use.

## Camera verification checklist

- Menu: Night & focus opens under Experimental; three rows toggle
  Off/On; root value shows Off only when all three are Off.
- Clean settings state: all three default Off; after enabling and
  restarting, selections are restored.
- Red light On: red corner brackets in live view; Off or leaving live
  view clears them; menu/playback show no residue.
- Starlight On: three bars bottom-left; preview brightness and exposure
  readings unchanged; a photo taken with it On is identical in exposure.
- Red + starlight: bars turn red.
- Focus jump: turn the focus ring quickly (or AF between near/far
  targets) — frame appears, then clears once focus settles; slow AF-C
  tracking does not trigger it; manual-focus slow turns do not either.
- Half-press and shoot a burst with all three On: no lag, no blocked
  capture, no overlay residue in playback.
- Enable together with composition guide and frame probe: no crash, no
  page-entry failure, overlays coexist.
