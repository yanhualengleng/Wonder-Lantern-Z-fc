# Ghost reference overlay

Experimental, part of the `composition-guide` preset (not in `full`), Off by
default, not camera-verified. Menu: Focus & display → Composition guide, rows
Guide / Target / Ghost / Ghost opacity (25/50/75%). Settings persist in the
existing `WCG1` record (packed word; legacy 0/1 values still decode).

## Making the reference file

```bash
python3 tools/ghost_convert.py reference.jpg GHOST.RAW          # centre-crop 3:2
python3 tools/ghost_convert.py reference.jpg GHOST.RAW --fit stretch
```

Copy the result to `ZFC/GHOST/GHOST.RAW` on the SD card. Format `WGH1`:
16-byte header (magic, 72x48, payload length, FNV-1a32) + 72x48 RGB888
payload, 10384 bytes total. On camera each cell is drawn as a 10x10
semi-transparent rect over the 720x480 live view (3456 rects per frame;
performance is unverified — check live-view lag and burst behaviour first).

The file is read only from menu context (toggling Ghost on, opening the page,
or settings restore), never from the draw callback. Any failure (missing
file, wrong size, bad magic/checksum) leaves a small red bar at the top left
and no ghost; nothing else is affected. Turning Ghost off clears it.

## Target modes and degrade chain

Target: Thirds / Center / Golden (0.382/0.618 intersections). Static lines
and the single-face target frame follow the selected mode; persisted.

Signal loss degrades dynamic → predicted hold → static: after a valid single
face, loss (no face or unavailable table) keeps drawing the corner marks at a
motion-predicted centre (velocity clamped to 720 px/s, position clamped to
the frame) for 750 ms, then drops to static lines only. Dynamic guidance
returns only after 150 ms of continuously valid single-face samples, which
suppresses flicker. Multi-face corner marks clear immediately on loss.
Pure-logic mirror: `composition_guide_logic.DegradeState` (event-count based;
the assembly uses time-based confirmation because callbacks are frequent).

## Camera verification checklist

- Default Off for Guide and Ghost after clean settings; rows cycle and persist.
- With a valid GHOST.RAW, Ghost On shows the reference at 25/50/75% opacity;
  Off clears it; restart with Ghost On reloads it.
- Missing/corrupt GHOST.RAW: red bar only, no crash, menu still works.
- Live-view lag, half-press and burst with Ghost On vs Off (3456 rects).
- Target Thirds/Center/Golden: static lines and target frame move; persist.
- Face leaves frame: marks hold/predict ~0.75 s then static only; face
  returns: dynamic marks reappear after a short stable period, no flicker.
- Menu/playback/EVF/video: no ghost or guide residue.

## 无文件提示（2026-12-27）
菜单残影行显示状态：开（已加载）/开（无文件）/开（文件无效）/开（未加载）。取景时无有效参考图显示红白提示条。参考图放 SD 卡 ZFC/GHOST/GHOST.RAW（10384 字节）；换文件后菜单里关->开重新加载。随插件包附示例 GHOST.RAW。
