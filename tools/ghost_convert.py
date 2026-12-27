#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-Wonder-Lantern-Community
# Copyright (c) 2026 Parker and contributors
"""Convert an image to the compact WGH1 composition-ghost image format."""
import argparse
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from zfc_extensions.features.photo import ghost_format


def _resize_box(rgb, width, height, out_w, out_h):
    """Area-average source pixels over each destination box."""
    out = bytearray(out_w * out_h * 3)
    for oy in range(out_h):
        y0, y1 = oy * height / out_h, (oy + 1) * height / out_h
        for ox in range(out_w):
            x0, x1 = ox * width / out_w, (ox + 1) * width / out_w
            sums = [0.0, 0.0, 0.0]
            total = 0.0
            for sy in range(int(y0), min(height, int(y1 + 0.999999))):
                wy = max(0.0, min(y1, sy + 1) - max(y0, sy))
                for sx in range(int(x0), min(width, int(x1 + 0.999999))):
                    wx = max(0.0, min(x1, sx + 1) - max(x0, sx))
                    weight = wx * wy
                    pos = (sy * width + sx) * 3
                    for channel in range(3):
                        sums[channel] += rgb[pos + channel] * weight
                    total += weight
            pos = (oy * out_w + ox) * 3
            for channel in range(3):
                out[pos + channel] = int(sums[channel] / total + 0.5)
    return bytes(out)


def _fit_rgb(rgb, width, height, fit):
    if width <= 0 or height <= 0:
        raise ValueError("image dimensions must be positive")
    if fit == "crop":
        target_ratio = 3 / 2
        if width / height > target_ratio:
            crop_w, crop_h = int(height * target_ratio), height
        else:
            crop_w, crop_h = width, int(width / target_ratio)
        left, top = (width - crop_w) // 2, (height - crop_h) // 2
        cropped = bytearray(crop_w * crop_h * 3)
        for y in range(crop_h):
            src = ((top + y) * width + left) * 3
            cropped[y * crop_w * 3:(y + 1) * crop_w * 3] = rgb[src:src + crop_w * 3]
        rgb, width, height = bytes(cropped), crop_w, crop_h
    return _resize_box(rgb, width, height, ghost_format.GRID_W, ghost_format.GRID_H)


def _ppm_tokens(data):
    pos, tokens = 0, []
    while len(tokens) < 4:
        while pos < len(data) and data[pos] in b" \t\r\n":
            pos += 1
        if pos < len(data) and data[pos] == ord("#"):
            while pos < len(data) and data[pos] not in b"\r\n":
                pos += 1
            continue
        start = pos
        while pos < len(data) and data[pos] not in b" \t\r\n#":
            pos += 1
        if start == pos:
            raise ValueError("malformed PPM header")
        tokens.append(data[start:pos])
    if tokens[0] != b"P6":
        raise ValueError("only binary PPM P6 is supported")
    width, height, maximum = map(int, tokens[1:])
    if maximum != 255:
        raise ValueError("PPM maximum value must be 255")
    if pos >= len(data) or data[pos] not in b" \t\r\n":
        raise ValueError("missing PPM pixel separator")
    if data[pos:pos + 2] == b"\r\n":
        pos += 2
    else:
        pos += 1
    pixels = data[pos:]
    if len(pixels) != width * height * 3:
        raise ValueError("invalid PPM pixel data length")
    return width, height, pixels


def _bmp(data):
    if data[:2] != b"BM" or len(data) < 54:
        raise ValueError("invalid BMP header")
    pixel_offset = struct.unpack_from("<I", data, 10)[0]
    dib_size = struct.unpack_from("<I", data, 14)[0]
    if dib_size < 40 or len(data) < 14 + dib_size:
        raise ValueError("unsupported BMP DIB header")
    width, signed_height = struct.unpack_from("<ii", data, 18)
    planes, depth, compression = struct.unpack_from("<HHI", data, 26)
    if width <= 0 or signed_height == 0 or planes != 1 or depth not in (24, 32) or compression != 0:
        raise ValueError("BMP must be uncompressed 24-bit or 32-bit RGB")
    height = abs(signed_height)
    stride = ((width * (depth // 8) + 3) // 4) * 4
    if pixel_offset + stride * height > len(data):
        raise ValueError("truncated BMP pixels")
    rgb = bytearray(width * height * 3)
    bpp = depth // 8
    for y in range(height):
        source_y = height - 1 - y if signed_height > 0 else y
        for x in range(width):
            src = pixel_offset + source_y * stride + x * bpp
            dst = (y * width + x) * 3
            rgb[dst:dst + 3] = bytes((data[src + 2], data[src + 1], data[src]))
    return width, height, bytes(rgb)


def convert_image(data, fit="crop", use_pillow=True):
    """Return (source_width, source_height, RGB payload) using Pillow if present."""
    try:
        if not use_pillow:
            raise ImportError
        from PIL import Image
    except ImportError:
        if data.startswith(b"P6"):
            width, height, rgb = _ppm_tokens(data)
        else:
            width, height, rgb = _bmp(data)
        return width, height, _fit_rgb(rgb, width, height, fit)
    import io
    with Image.open(io.BytesIO(data)) as image:
        image = image.convert("RGB")
        width, height = image.size
        if fit == "crop":
            target_ratio = 3 / 2
            if width / height > target_ratio:
                crop_w = int(height * target_ratio)
                left = (width - crop_w) // 2
                image = image.crop((left, 0, left + crop_w, height))
            else:
                crop_h = int(width / target_ratio)
                top = (height - crop_h) // 2
                image = image.crop((0, top, width, top + crop_h))
        image = image.resize((ghost_format.GRID_W, ghost_format.GRID_H), Image.Resampling.BOX)
        return width, height, image.tobytes()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input")
    parser.add_argument("output")
    parser.add_argument("--fit", choices=("crop", "stretch"), default="crop")
    args = parser.parse_args(argv)
    width, height, pixels = convert_image(Path(args.input).read_bytes(), args.fit)
    encoded = ghost_format.encode(pixels)
    Path(args.output).write_bytes(encoded)
    checksum = ghost_format.fnv1a32(pixels)
    print(f"{width}x{height} -> {ghost_format.GRID_W}x{ghost_format.GRID_H}; FNV-1a32 {checksum:08X}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
