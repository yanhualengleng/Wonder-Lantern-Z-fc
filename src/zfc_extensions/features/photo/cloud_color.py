# SPDX-License-Identifier: LicenseRef-Wonder-Lantern-Community
# Copyright (c) 2026 Parker and contributors
"""Cloud-color (云创) C1 experiment: pure format/config logic.

The camera-side page lives in cloud_color_ui.py; this module is the offline
mirror of its validation and mutual-exclusion rules so they can be unit
tested without hardware.

Format assumptions (unverified on a Z fc, see docs/cloud-color.md): each
slot file A:\\ZFC\\NP3\\B01..B16.YF4 is exactly 1 KiB and embeds one 848-byte
MIPU table made of MP01 (144 B) + HS01 (264 B) + RG01 (440 B). The table
offset inside the file is not assumed: validation scans 4-byte-aligned
offsets for the MP01 magic and then requires the HS01/RG01 magics and the
MP01/HS01 valid flags (the DIRECT_ISP-style flag bit used by the existing
photo LUT preview blocks). Anything else is rejected as invalid so a bad
file degrades to a menu status instead of reaching the MIPU hardware path.
Only the MP01+HS01 part (408 B) is applied through the existing
plut_mipu_overlay; the RG01 tail is stored in the enlarged mipu_buf but no
Z fc RG01 write path is known yet, so it is not written to hardware.
"""
import struct

from ...host.photo_lut import HSL_FLAG_VALID, HSL_MAGIC, MIPU_FLAG_VALID, MIPU_MAGIC

SLOT_COUNT = 16
FILE_BYTES = 1024
TABLE_BYTES = 848
MP01_BYTES = 144
HS01_BYTES = 264
RG01_BYTES = TABLE_BYTES - MP01_BYTES - HS01_BYTES  # 440
RG01_MAGIC = 0x31304752  # 'RG01'
MAGIC = 0x314C4357  # 'WCL1' config tag (structure is ours; upstream compat unverified)
SLOTS = ('Off',) + tuple(f'B{i:02d}' for i in range(1, SLOT_COUNT + 1))

STATUS_OFF = 0
STATUS_LOADED = 1
STATUS_NO_FILE = 2
STATUS_INVALID = 3
STATUS_TEXT = ('Off', 'Loaded', 'No file', 'Invalid')


def slot_filename(slot):
    if type(slot) is not int or not 1 <= slot <= SLOT_COUNT:
        raise ValueError('cloud slot must be in 1..16')
    return f'B{slot:02d}.YF4'


def clamp_slot(value):
    """Mirror the ARM clamp: anything outside 0..16 becomes Off (0)."""
    return value if type(value) is int and 0 <= value <= SLOT_COUNT else 0


def validate_table(data):
    """Return (status, table_offset) for one slot file's bytes.

    data is None for a missing file. A present file must be exactly 1 KiB
    and contain a valid MP01+HS01+RG01 table; otherwise it is invalid.
    """
    if data is None:
        return STATUS_NO_FILE, -1
    if len(data) != FILE_BYTES:
        return STATUS_INVALID, -1
    for offset in range(0, FILE_BYTES - TABLE_BYTES + 1, 4):
        magic, flags = struct.unpack_from('<2I', data, offset)
        if magic != MIPU_MAGIC or not flags & MIPU_FLAG_VALID:
            continue
        hs_magic, hs_flags = struct.unpack_from('<2I', data, offset + MP01_BYTES)
        if hs_magic != HSL_MAGIC or not hs_flags & HSL_FLAG_VALID:
            continue
        (rg_magic,) = struct.unpack_from('<I', data, offset + MP01_BYTES + HS01_BYTES)
        if rg_magic != RG01_MAGIC:
            continue
        return STATUS_LOADED, offset
    return STATUS_INVALID, -1


def serialize_config(selected, plut_history):
    """Four WCL1 config-store words: cloud slot, photo LUT history, reserved."""
    return (clamp_slot(selected), clamp_slot(plut_history), 0, 0)


def deserialize_config(words):
    if len(words) != 4:
        raise ValueError('expected four config words')
    selected, history, reserved_a, reserved_b = words
    if reserved_a or reserved_b:
        raise ValueError('invalid cloud color config record')
    return clamp_slot(selected), clamp_slot(history)


def resolve_mode(plut_slot, cloud_selected, cloud_loaded, cloud_status):
    """Gate precedence mirror: a valid photo LUT slot wins; cloud applies
    only when the photo LUT is off and the selected cloud slot is loaded."""
    if type(plut_slot) is int and 1 <= plut_slot <= SLOT_COUNT:
        return 'plut'
    if (cloud_status == STATUS_LOADED and cloud_loaded != 0
            and cloud_loaded == cloud_selected):
        return 'cloud'
    return 'off'


def select_cloud(plut_slot, cloud_slot, loaded_ok):
    """Mutual exclusion when a cloud slot is chosen.

    Returns (plut_slot, cloud_selected, cloud_loaded, plut_history). A file
    that fails to load never disturbs the photo LUT; a loaded cloud table
    clears the photo LUT slot and remembers it as history.
    """
    cloud_slot = clamp_slot(cloud_slot)
    if cloud_slot == 0:
        return clamp_slot(plut_slot), 0, 0, 0
    if not loaded_ok:
        return clamp_slot(plut_slot), cloud_slot, 0, 0
    return 0, cloud_slot, cloud_slot, clamp_slot(plut_slot)


def select_plut(plut_slot):
    """Mutual exclusion when a photo LUT slot is chosen: cloud clears."""
    plut_slot = clamp_slot(plut_slot)
    return plut_slot, 0 if plut_slot else None
