"""NPC reward, confirmed dialogue and reference data for Dark Souls III."""

import json
from functools import cache
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit


_DIALOGUE_MAPS = {73000: 3, 73100: 5, 73300: 9, 73500: 12, 73700: 15, 73800: 16,
                  73900: 17, 74000: 18, 74500: 20, 75000: 23, 75100: 24}
_ARCHIVE = "https://leminerva.github.io/Dark-Souls-Documents/dialogue.html?"


def _dialogue_flag(flag):
    group, number = divmod(flag, 1000)
    # Category 7 has 132 more map buckets before it than category 1.
    word, within_word = divmod(number, 32)
    return 111 + (132 + _DIALOGUE_MAPS[group]) * 1280 + word * 4 + 3 - within_word // 8, 7 - number % 8


@cache
def _npc_data():
    root = Path(__file__).parent
    return tuple(json.loads((root / file).read_text(encoding="utf-8"))
                 for file in ("dialogues.json", "portraits.json"))


@cache
def _profiles():
    return json.loads(Path(__file__).with_name("npc_profiles.json").read_text(encoding="utf-8"))


@cache
def archive_types():
    _, portraits = _npc_data()
    return frozenset(kind for row in portraits.values() if (page := row.get("page", ""))
                     and page.startswith(_ARCHIVE)
                     for kind in parse_qs(urlsplit(page).query).get("type", []) if kind.isascii() and kind.isalnum())


def npc_quests(reward_rows, flag_at, *, locations=None, guide_people=None):
    rules, portraits = _npc_data()
    profiles = _profiles()
    quests = []
    seen = set()
    for npc_id, name, dlc, rewards in reward_rows:
        seen.add(npc_id)
        obtained = [reward for offset, bit, reward in rewards if flag_at(offset, bit) is True]
        quests.append({
            "id": npc_id, "name": name, "dlc": dlc,
            "status": f"已取得：{'、'.join(dict.fromkeys(obtained))}" if obtained else None,
        })
    extra_people = dict(guide_people or {})
    extra_people.update({npc_id: (rule["name"], rule.get("dlc", False))
                         for npc_id, rule in rules.items() if "name" in rule})
    quests.extend({"id": npc_id, "name": name, "dlc": dlc, "status": None,
                   "guide_only": npc_id not in rules}
                  for npc_id, (name, dlc) in extra_people.items() if npc_id not in seen)
    for quest in quests:
        npc_id = quest["id"]
        if description := profiles.get(npc_id):
            quest["description"] = description
        if locations and npc_id in locations:
            quest["guide_locations"] = locations[npc_id]
        confirmed_heading = None
        if lines := rules.get(npc_id, {}).get("lines"):
            checked = [(flag_at(*_dialogue_flag(flag)), label, heading)
                       for flag, label, _, *heading in lines]
            matched = [label for state, label, _ in checked if state is True]
            readable = any(state is not None for state, _, _ in checked)
            quest["dialogue"] = "；".join(dict.fromkeys(matched)) if readable else None
            confirmed_heading = next((heading[0] for state, _, heading in reversed(checked)
                                      if state is True and heading), None)
        else:
            quest["dialogue"] = None
        reference = portraits.get(npc_id, {})
        if reference.get("image"):
            quest["portrait_url"] = reference["image"]
        if page := reference.get("page"):
            if page.startswith(_ARCHIVE):
                quest["dialogue_url"] = page
                if confirmed_heading:
                    quest["dialogue_url"] += f"#:~:text={quote(confirmed_heading)}"
                    quest["dialogue_anchor"] = "confirmed"
            else:
                quest["dialogue_reference"] = page
    return quests
