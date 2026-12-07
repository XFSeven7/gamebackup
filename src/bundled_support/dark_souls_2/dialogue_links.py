"""Dialogue sections and portraits in the Chinese community archive."""

import json
from functools import cache
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit


@cache
def _table(name):
    return json.loads(Path(__file__).with_name(name + ".json").read_text(encoding="utf-8"))


def archive_types():
    return frozenset(parse_qs(urlsplit(row["url"]).query)["type"][0] for row in _table("dialogue_links").values())


def npc_references(npc, dialogue):
    refs = {"portrait_url": _table("portraits").get(npc)}
    entry = _table("dialogue_links").get(npc)
    if entry is None:
        return refs
    headings = entry["anchors"]
    sections = (headings.get(stage) for stage in reversed(dialogue.split("、")))
    heading = next((section for section in sections if section), None)
    fragment = f"#:~:text={quote(heading, safe='')}" if heading else ""
    refs["dialogue_url"] = entry["url"] + fragment
    if heading:
        refs["dialogue_anchor"] = "confirmed"
    return refs
