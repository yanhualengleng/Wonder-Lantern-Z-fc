# Composition guide

The `composition-guide` preset adds an Off/On item under Focus & display. It is Off by default and saves its selection in the versioned `ZFC/WL.CFG` settings store using the `WCG1` tag. When enabled, live view draws vertical thirds at x=240 and x=480, horizontal thirds at y=160 and y=320, and a small hollow center frame on the 720×480 image.

The page uses index 989. Its root and current-value text use slots 209 and 210, taken from the unused tail of the portrait diagnostics reservation. Those slots and the overlay remain unverified on a camera. `full` does not include this experimental preset.

## Camera verification checklist

- Confirm the menu toggle opens and changes between Off and On.
- Confirm the default is Off after a clean settings state.
- Confirm the thirds and hollow center frame appear when On and clear when Off or leaving live view.
- Check coexistence with AF frames and 3D tracking.
- Half-press and shoot a burst to check for lag or blocked capture.
- Open menu playback and confirm no overlay remains in the EVF.
- Restart and confirm the saved On/Off selection is restored.
- Enable composition guide and auto photo LUT together and check both.
