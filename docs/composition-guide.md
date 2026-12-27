# Composition guide

The `composition-guide` preset adds an Off/On item under Focus & display. It is Off by default and saves its selection in the versioned `ZFC/WL.CFG` settings store using the `WCG1` tag. When enabled, live view draws vertical thirds at x=240 and x=480, horizontal thirds at y=160 and y=320, and a small hollow center frame on the 720×480 image. Dynamic face guidance is experimental and reads the existing face table without changing AF or detector state.

The overlay samples at most four entries from the table at `0xC2597990`, whose count is at `+0x38` and entries begin at `+0x3C` with `0x40` bytes per entry. A positive eye-point flag at `+0x3A` selects coordinates at `+0x36/+0x38` and an 8-pixel half-width. Otherwise it uses face center and scale at `+6/+8`. The fixed-point mapping follows `tracking3d/boxes.py`: X uses 447 and 15, Y uses 413 and 33, and face half-width uses 182 and 9, on a 720×480 image.

Counts from one through eight are considered valid, zero means no face, and negative or greater-than-eight counts are unavailable. The no-face interpretation is an unverified assumption about this firmware table. Two consecutive zero-count samples are required before dynamic guidance is removed. Samples older than 300 ms also remove dynamic guidance. A single face can receive a nearby-thirds target, short face corner marks, and a headroom indicator. Multiple faces receive corner marks only. The eye-point flag meaning and coordinate mapping are based on the existing tracking overlay and remain unverified on-camera. Geometry recomputes at most every 67 ms (cached target and colour redrawn between computations). Each overlay callback copies at most four table entries into its own snapshot state (sequence, millisecond timestamp, status, count, mapped centres) and never writes the detector table or AF state. Single-face guidance draws a small hollow frame at the nearest thirds intersection plus short corner marks (teal when aligned within the hysteresis band, yellow when offset); headroom outside 5%-20% of frame height adds a top indicator bar. Multiple faces get corner marks only.

The page uses index 991 (989 collided with the custom-disp detail page and crashed on entry, camera-verified 2026-12-27; the open callback also lacked the allocation-base ensure before list_top). Its root and current-value text use slots 209 and 210, taken from the unused tail of the portrait diagnostics reservation. Those slots and the dynamic overlay remain unverified on a camera. `full` does not include this experimental preset.

## Camera verification checklist

- Confirm the menu toggle opens and changes between Off and On.
- Confirm the default is Off after a clean settings state.
- Confirm the thirds and hollow center frame appear when On and clear when Off or leaving live view.
- Check coexistence with AF frames and 3D tracking.
- Half-press and shoot a burst to check for lag or blocked capture.
- Open menu playback and confirm no overlay remains in the EVF.
- Restart and confirm the saved On/Off selection is restored.
- Enable composition guide and auto photo LUT together and check both.
- With one face in live view, confirm corner marks follow the face and the target frame sits at the nearest thirds intersection; colour turns teal near alignment and yellow when offset.
- Move the face out of frame: dynamic marks should clear after two empty samples, leaving only the static thirds.
- With two or more faces, confirm only corner marks appear (no single-face target or headroom bar).
- Cover the lens / switch AF area modes and confirm stale dynamic marks disappear within about 300 ms rather than freezing on screen.
- Compare eye-point and face-centre cases (eye AF on/off) for mark position jumps.

## Update (ghost-and-polish)

The page now has four rows: Guide, Target (Thirds/Center/Golden), Ghost and
Ghost opacity. See [ghost-overlay.md](ghost-overlay.md) for the ghost file
format, target modes, the 750 ms predicted-hold degrade chain and the updated
verification checklist. Still experimental, default Off, not camera-verified.

## 跟随对焦目标（2026-12-27，未真机验证）
Target 第 4 档「跟随对焦」：读已显示 AF 框表（0xC237CF74，个数 0xC237D1FC，传感器 5568x3712）质心映射到 720x480，画过锚点十字线+目标框，锚点 8px 内不移动防抖。AF 框无效时回退单脸眼点/脸中心，再无则静态三分线。idle 单点 AF 下框表是否常驻更新未验证，真机重点看移动对焦点时十字线是否跟随。
