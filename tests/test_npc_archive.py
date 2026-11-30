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
