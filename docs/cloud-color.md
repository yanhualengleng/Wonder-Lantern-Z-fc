# Cloud color （云创滤镜， C1 experiment)

Experimental preset `cloud-color`, **not included in `full`**, default Off,
not camera-verified. Selecting it also pulls in `photo-lut`, whose MIPU
live-view preview path it rides. Menu item "Cloud color" under
Image effects, page index 993, root/current text slots 281/282 (unused tail
of the netpr reservation; 283–286 belong to a parallel line), row labels
share the choice6 pool. Selection is saved in `ZFC/WL.CFG` under tag `WCL1`
(word 0 = cloud slot 0–16, word 1 = photo LUT history slot, words 2–3
reserved zero). This record structure is our own; compatibility with any
upstream WCL1 record is **unverified**.

Based on the Wonder Lantern Community License: free distribution with the
same license, source published, copyright/license notices retained; not an
official Nikon release. No Nikon cloud recipes are bundled or redistributed
— you supply your own `.NP3` files and convert them yourself (below).

## Preparing slot files (route 1: Z30 packer)

1. Obtain your own `.NP3` Flexible Color (0310) recipes.
2. Convert each one to a 1 KiB table with the Z30 packer's cloud-color
   conversion (its white-box engine is MIT-NC, non-commercial; keep its
   notices and do not relicense it). This project does not ship that engine
   or any converted recipes.
3. Copy the results to the SD card as `ZFC/NP3/B01.YF4` … `B16.YF4`
   (exactly 1024 bytes each).

## Behaviour

- Rows: **Slot** (cycles Off → B01 → … → B16), **Status (reload)**
  (Off / Loaded / No file / Invalid / Not loaded; press to reload the
  selected slot), **Quick off**.
- The card is read only when a slot is selected/reloaded or restored at
  boot — never on menu page entry, never in the overlay draw. The overlay
  is one small cyan bar (top left, redrawn at most every 250 ms) while a
  cloud slot is loaded; there is no frame sampling.
- Validation is defensive: file size must be exactly 1 KiB and an
  848-byte table (MP01 144 B + HS01 264 B + RG01 440 B, magics and valid
  flags checked, table offset scanned at 4-byte alignment) must be found.
  Missing/invalid files only set the status row; they never disturb the
  photo LUT and never reach the MIPU path.
- Mutual exclusion with photo LUT: a successfully loaded cloud slot clears
  the photo LUT slot (remembered as history in the WCL1 record; it is not
  auto-restored when cloud turns off). Selecting a photo LUT slot clears
  cloud. Both directions bump the MIPU snapshot generation so the stock
  tables are restored with no residue. If both are somehow saved as on
  (e.g. card swap), cloud wins at boot restore.
- The 848-byte table is stored in the enlarged `mipu_buf` and applied
  through the existing `plut_mipu_overlay` gate at full strength.
  **Degradation:** only the MP01+HS01 part (408 B) is written to hardware;
  no Z fc RG01 write path is known yet, so the RG01 tail is stored but not
  applied. Whether still capture inherits the live-view MIPU registers is
  also unverified — the gate intercepts live-view/video MIPU applies only,
  like the photo LUT preview. Standard Picture Control base guarding and
  the i-menu dial are C2, not in this experiment.

Note: Image effects holds at most 8 rows; `full cloud-color` fits, but
adding both `auto-photo-lut` and `fn-lut-dial` on top exceeds the category
page and the build refuses it.

## Camera verification checklist

- Default Off; menu opens, slot cycles Off/B01…/B16, status shows
  No file with an empty `ZFC/NP3/`, Invalid with a truncated/garbage file.
- With a converted B01.YF4: selecting B01 shows Loaded, live view changes
  colour immediately, cyan bar appears; photo LUT slot reads Off.
- Shoot JPEG: check whether capture matches live view (RG01/capture
  inheritance questions above); burst for lag vs cloud Off.
- Select a photo LUT slot: cloud clears (root value Off), LUT preview
  applies; reselect cloud: photo LUT clears again.
- Quick off / cycle back to Off: stock colour restored, no residue,
  bar gone. Menu/playback/EVF/video: no leftover overlay.
- Restart with cloud selected: slot restored and loaded; restart with the
  file removed: status No file, stock colour, photo LUT untouched.
- Coexistence: auto photo LUT, composition guide, frame probe on together.

## Removal / recovery

Turn the slot Off, or remove the SD-card patch (`ZFC/WL.PATCH`) / use
`WL.SKIP` per the main README to return to stock behaviour.
