import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from store import (
    add_tag,
    commit_auto,
    commit_manual,
    create_line,
    delete_node,
    fork_node,
    graph,
    init_repo,
    put_note,
    reclaim_backup_space,
    simplification_candidates,
    simplify_history,
)


class StoreTest(unittest.TestCase):
    def test_reclaim_backup_space_removes_old_saves_without_touching_refs_or_index(self):
        from dulwich import porcelain
        from dulwich.repo import Repo

        for packed in (False, True):
            with self.subTest(packed=packed), tempfile.TemporaryDirectory() as directory:
                repo = Path(directory) / "repo"
                init_repo(repo)
                saved = repo / "nested" / "save.dat"
                saved.parent.mkdir()
                saved.write_bytes(b"first")
                first = commit_manual(repo, "first")
                saved.write_bytes(os.urandom(64 * 1024))
                discarded = commit_auto(repo, "discarded")
                saved.write_bytes(b"just before the milestone")
                commit_auto(repo, "before")
                saved.write_bytes(b"milestone")
                landmark = commit_manual(repo, "milestone")
                create_line(repo, first, "other")
                add_tag(repo, landmark, "keep")
                put_note(repo, landmark, "keep note")
                reclaim_backup_space(repo)
                with Repo(str(repo)) as history:
                    old_id = discarded.encode("ascii")
                    root = history[history[old_id].tree]
                    old_blob = history[root[b"nested"][1]][b"save.dat"][1]
                    if packed:
                        history.object_store.repack()
                original = graph(repo, False, "main")
                self.assertFalse(reclaim_backup_space(repo, dry_run=True))
                simplify_history(repo, original, {discarded})
                simplified = graph(repo, False, "main")
                saved.write_bytes(b"pending stage")
                porcelain.add(str(repo), ["nested/save.dat"])
                self.assertTrue(reclaim_backup_space(repo, dry_run=True))
                with Repo(str(repo)) as history:
                    self.assertIn(old_blob, history.object_store)
                self.assertTrue(reclaim_backup_space(repo))
                self.assertFalse(reclaim_backup_space(repo, dry_run=True))
                self.assertEqual(graph(repo, False, "main"), simplified)
                self.assertEqual(saved.read_bytes(), b"pending stage")
                with Repo(str(repo)) as history:
                    self.assertNotIn(old_id, history.object_store)
                    self.assertNotIn(old_blob, history.object_store)
                    staged = history.open_index()[b"nested/save.dat"].sha
                    self.assertEqual(history[staged].data, b"pending stage")
                    for ref in (b"HEAD", b"refs/heads/main"):
                        for entry in history.read_reflog(ref):
                            for sha in (entry.old_sha, entry.new_sha):
                                if sha != b"0" * 40:
                                    self.assertIn(sha, history.object_store)

    def test_simplification_preserves_landmarks_recent_saves_and_branch_heads(self):
        from dulwich.repo import Repo

        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory) / "repo"
            init_repo(repo)
            def snapshot(content, manual=False):
                (repo / "save.dat").write_text(content)
                return (commit_manual if manual else commit_auto)(repo, content)

            root = snapshot("first")
            drop1 = snapshot("old auto")
            prior = snapshot("immediately before")
            key = snapshot("with note", manual=True)
            put_note(repo, key, "keep me")
            add_tag(repo, key, "milestone")
            drop2 = snapshot("old auto on main")
            before_event = snapshot("event prelude")
            event = snapshot("[event-after] Boss")
            drop_tail = snapshot("older auto after the event")
            tail = snapshot("recent auto one")
            tip = snapshot("recent auto two")
            create_line(repo, key, "others")
            pending = repo / ".git" / "event-sample.json"
            pending.write_text(json.dumps({"head": tip, "state": {"boss": 0}}), encoding="utf-8")
            raw = graph(repo, hide_auto=False, current_line="main")
            candidates = simplification_candidates(raw)
            self.assertEqual(candidates, {drop1, drop_tail})
            # The interval leading to the event-before anchor needs its own adjacent ordinary save.
            self.assertIn(drop2, {node["id"] for node in raw["nodes"]})
            simplify_history(repo, raw, candidates)
            filtered = graph(repo, hide_auto=False, current_line="main")
            self.assertEqual(simplification_candidates(filtered), set())
            nodes = {node["message"]: node for node in filtered["nodes"]}
            self.assertNotIn("[auto] old auto", nodes)
            self.assertNotIn("[auto] older auto after the event", nodes)
            self.assertEqual(nodes["[auto] immediately before"]["parents"], [root])
            self.assertEqual(nodes["with note"]["note"], "keep me")
            self.assertEqual(nodes["with note"]["tags"], ["milestone"])
            self.assertEqual(next(line["tip"] for line in filtered["lines"] if line["name"] == "others"),
                             nodes["with note"]["id"])
            self.assertIn("[auto] recent auto one", nodes)
            self.assertIn("[auto] [event-after] Boss", nodes)
            self.assertEqual(nodes["[auto] [event-after] Boss"]["parents"],
                             [nodes["[auto] event prelude"]["id"]])
            self.assertEqual(nodes["[auto] event prelude"]["parents"],
                             [nodes["[auto] old auto on main"]["id"]])
            self.assertEqual(json.loads(pending.read_text(encoding="utf-8")),
                             {"head": filtered["current_id"], "state": {"boss": 0}})
            self.assertEqual((repo / "save.dat").read_text(), "recent auto two")
            with Repo(str(repo)) as history:
                self.assertEqual(history[history.head()].tree, history[tip.encode("ascii")].tree)

    def test_simplification_preserves_unverified_progress_and_its_neighbors(self):
        nodes = []
        for index in range(15):
            nodes.append({"id": str(index), "auto": index != 3,
                          "parents": [str(index - 1)] if index else []})
        nodes[8]["progress_unverified"] = True
        nodes[9]["progress_unverified"] = True
        history = {"nodes": nodes, "lines": [{"tip": "14"}], "current_id": "14"}
        self.assertEqual(simplification_candidates(history), {"1", "4", "5", "6", "11", "12"})

    def test_auto_commit_and_lines(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d) / "repo"
            init_repo(repo)
            (repo / "save.dat").write_bytes(b"v1")
            cid1 = commit_auto(repo)
            (repo / "save.dat").write_bytes(b"v2")
            cid2 = commit_manual(repo, "打Boss前")
            create_line(repo, cid1, "练习")
            add_tag(repo, cid2, "重要")
            put_note(repo, cid2, "别删")
            g = graph(repo, hide_auto=False, current_line="main")
            ids = {n["id"] for n in g["nodes"]}
            self.assertIn(cid1, ids)
            self.assertIn(cid2, ids)
            names = {ln["name"] for ln in g["lines"]}
            self.assertIn("main", names)
            self.assertIn("练习", names)
            n2 = next(n for n in g["nodes"] if n["id"] == cid2)
            self.assertFalse(n2["auto"])
            self.assertIn("重要", n2["tags"])
            self.assertEqual(n2["note"], "别删")
            n1 = next(n for n in g["nodes"] if n["id"] == cid1)
            self.assertTrue(n1["auto"])
            hidden = graph(repo, hide_auto=True, current_line="main")
            hidden_ids = {n["id"] for n in hidden["nodes"]}
            self.assertIn(cid1, hidden_ids)  # 练习线的 tip
            self.assertIn(cid2, hidden_ids)

    def test_fork_node_adds_new_commit(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d) / "repo"
            init_repo(repo)
            (repo / "save.dat").write_bytes(b"v1")
            cid1 = commit_auto(repo)
            new_id, branch = fork_node(repo, cid1, "支线")
            self.assertNotEqual(new_id, cid1)
            g = graph(repo, hide_auto=False, current_line=branch)
            ids = {n["id"] for n in g["nodes"]}
            self.assertIn(cid1, ids)
            self.assertIn(new_id, ids)
            n = next(x for x in g["nodes"] if x["id"] == new_id)
            self.assertEqual(n["parents"], [cid1])
            self.assertFalse(n["auto"])
            self.assertTrue(n["fork"])
            self.assertIn(branch, {ln["name"] for ln in g["lines"]})

    def test_delete_node_drops_self_and_descendants(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d) / "repo"
            init_repo(repo)
            (repo / "save.dat").write_bytes(b"v1")
            start = commit_auto(repo)
            (repo / "save.dat").write_bytes(b"v2")
            mid = commit_auto(repo)
            (repo / "save.dat").write_bytes(b"v3")
            tip = commit_auto(repo)
            with self.assertRaises(ValueError):
                delete_node(repo, start)
            delete_node(repo, mid)
            g = graph(repo, hide_auto=False, current_line="main")
            ids = {n["id"] for n in g["nodes"]}
            self.assertIn(start, ids)
            self.assertNotIn(mid, ids)
            self.assertNotIn(tip, ids)

    def test_remarks_can_repeat(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d) / "repo"
            init_repo(repo)
            (repo / "save.dat").write_bytes(b"v1")
            a = commit_manual(repo, "a")
            (repo / "save.dat").write_bytes(b"v2")
            b = commit_manual(repo, "b")
            put_note(repo, a, "same")
            put_note(repo, b, "same")
            id1, br1 = fork_node(repo, a, "新进度")
            id2, br2 = fork_node(repo, b, "新进度")
            self.assertNotEqual(br1, br2)
            g = graph(repo, hide_auto=False, current_line=br2)
            by_id = {n["id"]: n for n in g["nodes"]}
            self.assertEqual(by_id[a]["note"], "same")
            self.assertEqual(by_id[b]["note"], "same")
            self.assertEqual(by_id[id1]["message"], "[fork] 新进度")
            self.assertEqual(by_id[id2]["message"], "[fork] 新进度")

    def test_remark_replaces_manual_save_label(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d) / "repo"
            init_repo(repo)
            (repo / "save.dat").write_bytes(b"v1")
            commit_manual(repo, "起始")
            (repo / "save.dat").write_bytes(b"v2")
            cid = commit_manual(repo, "手动保存 12:00:00")
            put_note(repo, cid, "boss")
            g = graph(repo, hide_auto=False, current_line="main")
            n = next(x for x in g["nodes"] if x["note"] == "boss" or x["message"] == "boss")
            self.assertEqual(n["note"] or n["message"], "boss")
            self.assertFalse(n["message"].startswith("手动保存"))

    def test_delete_fork_keeps_original(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d) / "repo"
            init_repo(repo)
            (repo / "save.dat").write_bytes(b"v1")
            a = commit_auto(repo)
            (repo / "save.dat").write_bytes(b"v2")
            b = commit_auto(repo)
            fork_id, _branch = fork_node(repo, a, "支线")
            delete_node(repo, fork_id)
            g = graph(repo, hide_auto=False, current_line="main")
            ids = {n["id"] for n in g["nodes"]}
            self.assertIn(a, ids)
            self.assertIn(b, ids)
            self.assertNotIn(fork_id, ids)


if __name__ == "__main__":
    unittest.main()
