import hashlib
import struct
import sys
import unittest
from pathlib import Path

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from bundled_support.dark_souls_3.save import read_save


def _entry(data):
    iv = bytes(16)
    key = bytes.fromhex("FD464D695E69A39A10E319A7ACE8B7FA")
    cipher = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    plain = struct.pack("<I", len(data)) + data + b"\x0c" * 12
    framed = iv + cipher.update(plain) + cipher.finalize()
    return hashlib.md5(framed, usedforsecurity=False).digest() + framed


def _archive(characters, damaged=()):
    # Empty GaItem records make the downstream positions fixed in this fixture.
    menu = bytearray(0x60000)
    struct.pack_into("<Q", menu, 4, 0x0110000100000004)
    empty = _entry(bytes(0xC0000))
    roster = [empty] * 10
    for index, (name, deaths, respawn) in characters.items():
        menu[4244 + index] = 1
        descriptor = 4254 + index * 554
        encoded = name.encode("utf-16-le")
        menu[descriptor:descriptor + len(encoded)] = encoded
        struct.pack_into("<II", menu, descriptor + 34, 1, 60)
        payload = bytearray(0xC0000)
        struct.pack_into("<8I", payload, 0xC0A0, *([10] * 8))
        struct.pack_into("<II", payload, 0xC0C8, 10, 1)
        struct.pack_into("<IIi", payload, 0x1E39A, deaths, 0xFFFFFFFF, respawn)
        struct.pack_into("<i", payload, 0x1E3AB, 3102951)
        roster[index] = _entry(payload)

    entries = [*roster, _entry(menu), _entry(bytes(0x100010))]
    header = bytearray(0x300)
    header[:4] = b"BND4"
    struct.pack_into("<I", header, 12, len(entries))
    offset = len(header)
    for index, block in enumerate(entries):
        struct.pack_into("<QI", header, 0x48 + index * 0x20, len(block), offset)
        offset += len(block)
    for index in damaged:
        entries[index] = bytes([entries[index][0] ^ 1]) + entries[index][1:]
    return b"".join([header, *entries])


class DarkSouls3SaveTest(unittest.TestCase):
    def test_empty_archive_has_account_without_characters(self):
        self.assertEqual(read_save(_archive({})), ([], 0x0110000100000004))

    def test_noncontiguous_slots_keep_deaths_and_primary_respawn_separate(self):
        archive = _archive({0: ("甲", 0, 4002950), 4: ("乙", 226, -1)})
        slots, _ = read_save(archive)
        self.assertEqual([(slot["index"], slot["name"], slot["deaths"]) for slot in slots],
                         [(0, "甲", 0), (4, "乙", 226)])
        self.assertEqual(slots[0]["respawn_id"], 4002950)
        self.assertNotIn("respawn_id", slots[1])

    def test_one_damaged_character_keeps_its_roster_and_the_valid_character(self):
        archive = _archive({0: ("甲", 0, 4002950), 4: ("乙", 2, 3002954)}, damaged=(4,))
        slots, _ = read_save(archive)
        self.assertEqual(slots[0]["deaths"], 0)
        self.assertEqual(slots[1]["name"], "乙")
        self.assertIn("校验失败", slots[1]["detail_error"])
        self.assertIsNone(slots[1]["flags"])
        self.assertNotIn("deaths", slots[1])

    def test_rejects_bad_roster_or_no_verified_characters(self):
        for damaged in ((10,), (0,)):
            with self.subTest(damaged=damaged), self.assertRaisesRegex(ValueError, "校验失败"):
                read_save(_archive({0: ("甲", 0, 4002950)}, damaged=damaged))
