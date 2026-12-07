import io
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bundled_support.dark_souls.dialogue_links import ARCHIVE_ROOT
from npc_archive import NpcArchive


class NpcArchiveTests(unittest.TestCase):
    def test_ds2_archives_and_portraits_have_an_independent_cache(self):
        portrait = b"RIFF\x00\x00\x00\x00WEBP"
        xml = b"<entries><text>#0Scholar stage</text><text>Sample</text></entries>"
        url = f"{ARCHIVE_ROOT}/dialogue.html?rmk=2&game=2&type=shanalotte#:~:text=Scholar%20stage"

        def download(address, **_kwargs):
            if address == f"{ARCHIVE_ROOT}/icons/dialogue2/shanalotte.webp":
                return io.BytesIO(portrait)
            self.assertEqual(address, f"{ARCHIVE_ROOT}/text/chn2/dialogue/shanalotte.xml")
            return io.BytesIO(xml)

        with TemporaryDirectory() as directory:
            archive = NpcArchive(Path(directory))
            with patch("npc_archive.ds2_archive_types", return_value={"shanalotte"}):
                with patch("npc_archive.urlopen", side_effect=download):
                    self.assertIn("shanalotte", archive.download("2"))
                with patch("npc_archive.urlopen", side_effect=AssertionError("Offline")):
                    self.assertIn("shanalotte", archive.portraits("2"))
                    self.assertNotIn("shanalotte", archive.portraits())
                    self.assertEqual(archive.dialogue(url)["stage_index"], 0)
                    self.assertIsNone(archive.dialogue(url.replace("shanalotte", "unlisted")))

    def test_ds3_archive_uses_separate_cache_for_npcs_shared_with_ds1(self):
        xml = b"<entries><text>#0First visit</text><text>DS3 sample</text></entries>"
        url = f"{ARCHIVE_ROOT}/dialogue.html?rmk=2&game=3&type=andre#:~:text=First%20visit"
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "andre.chn.xml").write_bytes(b"<entries><text>DS1 sample</text></entries>")
            archive = NpcArchive(root)
            with patch("npc_archive.urlopen", return_value=io.BytesIO(xml)) as download:
                self.assertEqual(archive.dialogue(url)["stage_index"], 0)
                download.assert_called_once_with(f"{ARCHIVE_ROOT}/text/chn3/dialogue/andre.xml", timeout=6)
            with patch("npc_archive.urlopen", side_effect=AssertionError("Offline")):
                self.assertEqual(archive.dialogue(url)["lines"][1]["text"], "DS3 sample")
                self.assertEqual(archive.dialogue(url.replace("game=3", "game=1"))["lines"][0]["text"], "DS1 sample")
                self.assertIsNone(archive.dialogue(url.replace("andre", "unknown")))

    def test_chinese_download_is_reused_offline_with_all_dialogue_sections(self):
        portrait = b"RIFF\x00\x00\x00\x00WEBP"
        xml = "<entries><text>#0初次见面</text><text>你好。</text><text>#0再次见面</text><text>又见面了。</text></entries>"

        def download(url, **_kwargs):
            if url.endswith(".webp"):
                return io.BytesIO(portrait)
            self.assertEqual(url, f"{ARCHIVE_ROOT}/text/chn1/dialogue/lautrec.xml")
            return io.BytesIO(xml.encode("utf-8"))

        url = f"{ARCHIVE_ROOT}/dialogue.html?rmk=2&game=1&type=lautrec#:~:text=再次见面"
        with TemporaryDirectory() as directory, patch("npc_archive._CHARACTERS", {"lautrec"}):
            root = Path(directory)
            with patch("npc_archive.urlopen", side_effect=download):
                self.assertIn("lautrec", NpcArchive(root).download())
            with patch("npc_archive.urlopen", side_effect=AssertionError("Offline")):
                archive = NpcArchive(root)
                self.assertTrue(archive.portraits()["lautrec"].startswith("data:image/webp;base64,"))
                dialogue = archive.dialogue(url)
                self.assertEqual(dialogue["stage_index"], 2)
                self.assertEqual([line["text"] for line in dialogue["lines"] if line["heading"]], ["初次见面", "再次见面"])
                self.assertEqual([line["text"] for line in dialogue["lines"] if not line["heading"]], ["你好。", "又见面了。"])
                self.assertIsNone(archive.dialogue(url.replace("lautrec", "unknown")))
