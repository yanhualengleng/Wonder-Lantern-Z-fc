# SPDX-License-Identifier: LicenseRef-Wonder-Lantern-Community
# Copyright (c) 2026 Parker and contributors
"""Validated WGH1 on-card format for the composition ghost image."""

GRID_W = 72
GRID_H = 48
CELL = 10
HEADER_BYTES = 16
PAYLOAD_BYTES = GRID_W * GRID_H * 3
FILE_BYTES = HEADER_BYTES + PAYLOAD_BYTES
GHOST_PATH = r"A:\ZFC\GHOST\GHOST.RAW"
MAGIC = b"WGH1"


def fnv1a32(data):
    value = 0x811C9DC5
    for byte in data:
        value = ((value ^ byte) * 0x01000193) & 0xFFFFFFFF
    return value


def encode(pixels):
    pixels = bytes(pixels)
    if len(pixels) != PAYLOAD_BYTES:
        raise ValueError("ghost payload must be 72x48 RGB888")
    return (MAGIC + GRID_W.to_bytes(2, "little") + GRID_H.to_bytes(2, "little")
            + PAYLOAD_BYTES.to_bytes(4, "little") + fnv1a32(pixels).to_bytes(4, "little") + pixels)


def decode_validate(data):
    data = bytes(data)
    if len(data) != FILE_BYTES:
        raise ValueError("invalid ghost file length")
    if data[:4] != MAGIC:
        raise ValueError("invalid ghost magic")
    width = int.from_bytes(data[4:6], "little")
    height = int.from_bytes(data[6:8], "little")
    length = int.from_bytes(data[8:12], "little")
    checksum = int.from_bytes(data[12:16], "little")
    if (width, height) != (GRID_W, GRID_H):
        raise ValueError("invalid ghost dimensions")
    payload = data[HEADER_BYTES:]
    if length != PAYLOAD_BYTES or len(payload) != length:
        raise ValueError("invalid ghost payload length")
    if fnv1a32(payload) != checksum:
        raise ValueError("invalid ghost checksum")
    return payload
