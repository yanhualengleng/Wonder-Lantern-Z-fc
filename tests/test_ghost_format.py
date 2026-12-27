# SPDX-License-Identifier: LicenseRef-Wonder-Lantern-Community
# Copyright (c) 2026 Parker and contributors
import struct
import unittest

from zfc_extensions.features.photo import ghost_format
from tools import ghost_convert


class GhostFormatTests(unittest.TestCase):
    def test_roundtrip_and_constants(self):
        pixels = bytes((i * 17) & 255 for i in range(ghost_format.PAYLOAD_BYTES))
        encoded = ghost_format.encode(pixels)
        self.assertEqual(len(encoded), ghost_format.FILE_BYTES)
        self.assertEqual(ghost_format.decode_validate(encoded), pixels)
        self.assertEqual(ghost_format.GHOST_PATH, r'A:\ZFC\GHOST\GHOST.RAW')

    def test_reject_bad_files(self):
        valid = bytearray(ghost_format.encode(bytes(ghost_format.PAYLOAD_BYTES)))
        cases = []
        bad = bytearray(valid); bad[0] = 0; cases.append(bad)
        bad = bytearray(valid); bad[4] = 71; cases.append(bad)
        bad = bytearray(valid); bad[8] = 1; cases.append(bad)
        bad = bytearray(valid); bad[-1] = 1; cases.append(bad)
        cases.append(valid[:-1])
        for data in cases:
            with self.subTest(case=len(data)):
                with self.assertRaises(ValueError):
                    ghost_format.decode_validate(data)

    def test_ppm_python_fallback(self):
        ppm = b'P6\n3 2\n255\n' + bytes(range(18))
        width, height, pixels = ghost_convert.convert_image(ppm, 'stretch', use_pillow=False)
        self.assertEqual((width, height, len(pixels)), (3, 2, ghost_format.PAYLOAD_BYTES))
        self.assertEqual(len(ghost_format.decode_validate(ghost_format.encode(pixels))), ghost_format.PAYLOAD_BYTES)

    def test_bmp_python_fallback(self):
        width, height = 2, 2
        # bottom-up 24-bit rows, padded to four-byte boundaries
        rows = bytes((0, 0, 255, 0, 255, 0, 0, 0, 255, 0, 0, 255, 255, 255, 0, 0))
        offset, dib = 14 + 40, 40
        file_size = offset + len(rows)
        header = b'BM' + struct.pack('<IHHI', file_size, 0, 0, offset)
        info = struct.pack('<IiiHHIIiiII', dib, width, height, 1, 24, 0, len(rows), 2835, 2835, 0, 0)
        source_w, source_h, pixels = ghost_convert.convert_image(header + info + rows, 'stretch', use_pillow=False)
        self.assertEqual((source_w, source_h, len(pixels)), (2, 2, ghost_format.PAYLOAD_BYTES))


if __name__ == '__main__':
    unittest.main()
