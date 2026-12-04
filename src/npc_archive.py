"""On-disk cache for the Dark Souls NPC archive used by the desktop UI."""

import base64
import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import parse_qs, unquote, urlsplit
from urllib.request import urlopen
from xml.etree import ElementTree

from bundled_support.dark_souls.dialogue_links import ARCHIVE_ROOT, archive_characters
from bundled_support.dark_souls_3.npc import archive_types as ds3_archive_types


_CHARACTERS = archive_characters()
_MAX_BYTES = 512 * 1024


class NpcArchive:
    def __init__(self, root: Path, *, exiting=None):
        self.root = root
        self.exiting = exiting

    def portraits(self):
        images = {}
        for kind in _CHARACTERS:
            try:
                data = (self.root / f"{kind}.webp").read_bytes()
            except OSError:
                continue
            if _is_webp(data):
                images[kind] = "data:image/webp;base64," + base64.b64encode(data).decode("ascii")
        return images

    def download(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(self._cache_portrait, _CHARACTERS))
            list(pool.map(self._read_dialogue, _CHARACTERS))
        return self.portraits()

    def dialogue(self, url):
        if not isinstance(url, str) or not url.startswith(f"{ARCHIVE_ROOT}/dialogue.html?"):
            return None
        page = urlsplit(url)
        query = parse_qs(page.query)
        kind = query.get("type", [None])[0]
        game = query.get("game")
        if query.get("rmk") != ["2"] or game not in (["1"], ["3"]):
            return None
        characters = _CHARACTERS if game == ["1"] else ds3_archive_types()
        if query.get("type") != [kind] or kind not in characters:
            return None
        lines = self._read_dialogue(kind, game[0])
        if lines is None:
            return None
        stage = unquote(page.fragment.removeprefix(":~:text="))
        headings = [line for line in lines if line["heading"]]
        stage_index = None
        if stage:
            stage_index = next((line["index"] for line in headings if stage == line["text"]), None)
            if stage_index is None:
                stage_index = next((line["index"] for line in headings if stage in line["text"]), None)
        return {"lines": lines, "stage_index": stage_index}

    def _cache_portrait(self, kind):
        self._get(f"{kind}.webp", f"icons/dialogue1/{kind}.webp", _is_webp)

    def _read_dialogue(self, kind, game="1"):
        def parse(data):
            root = ElementTree.fromstring(data)
            if root.tag != "entries":
                return None
            lines = []
            for index, node in enumerate(root.findall("text")):
                line = "".join(node.itertext())
                text = re.sub(r"##|#[0-3]", "", line).strip()
                if text:
                    lines.append({"index": index, "text": text, "heading": "#0" in line, "unused": "##" in line})
            return lines

        filename = f"{kind}.chn.xml" if game == "1" else f"ds3-{kind}.chn.xml"
        return self._get(filename, f"text/chn{game}/dialogue/{kind}.xml", parse)

    def _get(self, filename, path, parse):
        dest = self.root / filename
        try:
            if value := parse(dest.read_bytes()):
                return value
        except (OSError, ElementTree.ParseError):
            pass
        if self.exiting is not None and self.exiting.is_set():
            return None
        try:
            with urlopen(f"{ARCHIVE_ROOT}/{path}", timeout=6) as response:
                data = response.read(_MAX_BYTES + 1)
            if len(data) > _MAX_BYTES or not (value := parse(data)):
                return None
            self.root.mkdir(parents=True, exist_ok=True)
            temp = None
            try:
                with NamedTemporaryFile(dir=self.root, delete=False) as file:
                    temp = Path(file.name)
                    file.write(data)
                os.replace(temp, dest)
            finally:
                if temp is not None:
                    temp.unlink(missing_ok=True)
            return value
        except (OSError, ElementTree.ParseError):
            return None


def _is_webp(data):
    return data[:4] == b"RIFF" and data[8:12] == b"WEBP"
