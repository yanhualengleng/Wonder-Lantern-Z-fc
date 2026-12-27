# Frame probe (G1 experiment)

Experimental preset `frame-probe`, not included in `full`. Menu item
"Frame probe (G1)" under Focus & display, Off by default, saved in
`ZFC/WL.CFG` (tag WFP1). Page index 990; root/current text slots 222/223
borrow the unused tail of the modules reservation (216..221 kept) and are
not camera-verified.

When On, the overlay samples the LCD luma plane about once a second and
draws a 12x8 grayscale thumbnail (60px cells over 720x480) at the top
left, a green sample-count bar and a yellow read-elapsed bar below it.
Between samples the cached thumbnail is redrawn. If any gate fails, a red
status bar is drawn and no pixels are read.

## Evidence levels

- Descriptor and gating mirror `modules/af_tracker/af_tracker.c`
  (`frame()`/`readable()`/`smp_ok()`): LCD descriptor `0x20144000`, size
  field must be 720x480, pitch 720..2048 and 4-aligned, Y address inside
  the four readable RAM ranges, SMP registry checks, cache invalidation via
  `RANGE_SERVICE` (0x10035AAC) before reading. This is existing in-project
  evidence from the AF tracker path.
- Camera-verified 2026-12-27: the thumbnail follows the live picture, so
  the sampled plane is the current live view frame (G1 frame source
  confirmed). The same test showed lag plus broken playback/menu while On:
  overlay extras run on every OSD draw, so the draw now self-gates with
  the ready banner's live-view checks (draw target, view kind, UI phase,
  overlay-busy flags) and does nothing in menus/playback; grid reduced
  18x12 -> 12x8 and sampling 2 Hz -> 1 Hz. Re-verify on camera.

## Camera verification

1. Default Off; toggle On and confirm the thumbnail appears, Off clears it.
2. Point at a changing timecode/number display: thumbnail must follow the
   current picture within about a second; count bar must keep advancing.
3. Move a high-contrast edge quickly: check for tearing (mixed old/new
   halves) in the thumbnail.
4. Red bar means a gate failed (descriptor/SMP/range/cache service); note
   the AF mode and display state when it happens.
5. Half-press, burst, RAW+JPEG: no perceptible lag vs probe Off.
6. Menu/playback/EVF/video: no leftover overlay; restart keeps selection.
7. Coexistence with composition guide and auto photo LUT.

## Removal / recovery

Turn the toggle Off, or remove the SD-card patch (`ZFC/WL.PATCH`) / use
`WL.SKIP` per the main README to return to stock behaviour. The probe only
reads memory; it never writes the frame buffer or AF state.

## 降载（2026-12-27，未真机验证）
网格 12x8->8x6，重绘节流 200ms（采样仍 1Hz，采样 tick 强制重绘）。若缩略图闪烁说明 OSD 面每帧清除，需改行程合并/blit。
