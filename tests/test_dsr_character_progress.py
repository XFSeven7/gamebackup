import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bundled_support.dark_souls.character_progress import read_covenants, read_gestures


class CharacterProgressTests(unittest.TestCase):
    def test_covenants_use_current_id_unlock_bits_and_saved_counters(self):
        data = bytearray(0x60000)
        data[0x15F] = 3  # Active but deliberately absent from the bonfire bitfield.
        struct.pack_into("<H", data, 0x16C, (1 << 1) | (1 << 2) | (1 << 8) | (1 << 9))
        data[0x139:0x140] = bytes((0, 9, 10, 29, 80, 30, 255))

        rows = read_covenants(data)
        self.assertEqual(len(rows), 9)
        self.assertEqual([row["name"] for row in rows if row["active"]], ["太阳战士"])
        self.assertEqual([row["joined"] for row in rows],
                         [None, True, True, False, False, False, False, True, True])
        self.assertEqual([row["offerings"] for row in rows], [None, None, 0, 9, 10, 29, 80, 30, 255])
        self.assertEqual([row["rank"] for row in rows], [None, None, 0, 0, 1, 1, None, 2, 3])

        data[0x15F] = 0
        self.assertFalse(any(row["active"] for row in read_covenants(data)))
        data[0x15F] = 1
        self.assertTrue(read_covenants(data)[0]["joined"])
        data[0x15F] = 10
        self.assertIsNone(read_covenants(data))
        self.assertIsNone(read_covenants(data[:0x16D]))

    def test_gestures_validate_table_and_keep_native_order(self):
        unlocked = {0, 1, 2, 3, 4, 5, 7, 8, 13}
        table = b"".join(struct.pack("<HH", 2 * (index + 1) + (index in unlocked), index)
                         for index in range(15)) + b"\xfe\xff\xff\xff"
        self.assertIsNone(read_gestures(table[:-1]))
        rows = read_gestures(b"padding" + table)
        self.assertEqual(len(rows), 15)
        self.assertEqual(rows[7], {"name": "欢呼", "unlocked": True})
        self.assertEqual(rows[14], {"name": "赞美太阳", "unlocked": False})
        self.assertEqual({i for i, row in enumerate(rows) if row["unlocked"]}, unlocked)
