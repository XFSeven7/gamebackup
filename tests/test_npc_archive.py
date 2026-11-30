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
    def test_download_is_reused_offline_and_stage_stays_aligned(self):
        portrait = b"RIFF\x00\x00\x00\x00WEBP"
        xml = {
            "chn": b"<entries><text>#0Current stage</text><text>A line</text></entries>",
            "eng": b"<entries><text>#0Translated stage</text><text>Another line</text></entries>",
            "jap": b"<entries><text>#0Another translation</text></entries>",
        }

        def download(url, **_kwargs):
            if url.endswith(".webp"):
                return io.BytesIO(portrait)
            language = url.removeprefix(f"{ARCHIVE_ROOT}/text/").split("1/", 1)[0]
            return io.BytesIO(xml[language])

        url = f"{ARCHIVE_ROOT}/dialogue.html?rmk=2&game=1&type=lautrec#:~:text=Current%20stage"
        with TemporaryDirectory() as directory, patch("npc_archive._CHARACTERS", {"lautrec"}):
            root = Path(directory)
            with patch("npc_archive.urlopen", side_effect=download):
                self.assertIn("lautrec", NpcArchive(root).download())
            with patch("npc_archive.urlopen", side_effect=AssertionError("Offline")):
                archive = NpcArchive(root)
                self.assertTrue(archive.portraits()["lautrec"].startswith("data:image/webp;base64,"))
                dialogue = archive.dialogue(url, "eng")
                self.assertEqual(dialogue["stage_index"], 0)
                self.assertEqual(dialogue["lines"][0]["text"], "Translated stage")
                self.assertIsNone(archive.dialogue(url.replace("lautrec", "unknown"), "chn"))
