"""隐藏 git 仓库：提交、存档线、标签、树形图数据。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from dulwich import porcelain
from dulwich.errors import NotGitRepository
from dulwich.objects import Commit
from dulwich.repo import Repo
from dulwich.walk import Walker

AUTHOR = b"gamebackup <gamebackup@local>"


def _p(path: Path) -> str:
    return str(Path(path))


def _hex(sha: bytes) -> str:
    if len(sha) == 20:
        return sha.hex()
    return sha.decode("ascii")


def _sha_bytes(commit_id: str) -> bytes:
    # dulwich 的 parse_object 要十六进制字符串，不要 20 字节裸 SHA
    return commit_id.encode("ascii")


def init_repo(path: Path) -> None:
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    repo = porcelain.init(_p(path))
    repo.refs.set_symbolic_ref(b"HEAD", b"refs/heads/main")


def _commit(path: Path, message: str) -> str:
    repo_path = _p(path)
    porcelain.add(repo_path, ["."])
    sha = porcelain.commit(
        repo_path,
        message=message.encode("utf-8"),
        author=AUTHOR,
        committer=AUTHOR,
    )
    _ensure_main(path)
    return _hex(sha)


def _ensure_main(path: Path) -> None:
    repo = Repo(_p(path))
    if b"refs/heads/master" in repo.refs and b"refs/heads/main" not in repo.refs:
        repo.refs[b"refs/heads/main"] = repo.refs[b"refs/heads/master"]
        del repo.refs[b"refs/heads/master"]
        try:
            if repo.refs.follow(b"HEAD")[0] == b"refs/heads/master":
                repo.refs.set_symbolic_ref(b"HEAD", b"refs/heads/main")
        except Exception:
            pass
    if b"HEAD" not in repo.refs and b"refs/heads/main" in repo.refs:
        repo.refs.set_symbolic_ref(b"HEAD", b"refs/heads/main")


def commit_auto(path: Path, message: str | None = None) -> str:
    if not message:
        message = datetime.now().strftime("[auto] %Y-%m-%d %H:%M:%S")
    elif not message.startswith("[auto]"):
        message = "[auto] " + message
    return _commit(path, message)


def commit_manual(path: Path, message: str) -> str:
    return _commit(path, message)


def worktree_has_changes(path: Path) -> bool:
    """工作区和上一版是否真有文件差别（不是只改了时间）。"""
    repo_path = _p(path)
    porcelain.add(repo_path, ["."])
    st = porcelain.status(repo_path)
    staged = st.staged
    if isinstance(staged, dict) and any(staged.values()):
        return True
    if st.unstaged:
        return True
    if st.untracked:
        return True
    return False


def create_line(path: Path, from_id: str, name: str) -> None:
    porcelain.branch_create(_p(path), name, objectish=from_id)


def _unique_branch(path: Path, name: str) -> str:
    repo = Repo(_p(path))
    base = name
    n = 2
    while b"refs/heads/" + name.encode("utf-8") in repo.refs:
        name = f"{base}-{n}"
        n += 1
    return name


def fork_node(path: Path, from_id: str, name: str) -> tuple[str, str]:
    """复制这一版成新节点，建分支并切过去。返回 (commit_id, 分支名)。"""
    import time

    from dulwich.objectspec import parse_commit
    from dulwich.objects import Commit

    display = (name or "").strip() or "新进度"
    ref_name = _unique_branch(path, display)
    repo = Repo(_p(path))
    parent = parse_commit(repo, from_id.encode("ascii"))
    now = int(time.time())
    c = Commit()
    c.tree = parent.tree
    c.parents = [parent.id]
    c.author = AUTHOR
    c.committer = AUTHOR
    c.commit_time = now
    c.author_time = now
    c.commit_timezone = 0
    c.author_timezone = 0
    c.encoding = b"UTF-8"
    c.message = f"[fork] {display}".encode("utf-8")
    repo.object_store.add_object(c)
    ref = b"refs/heads/" + ref_name.encode("utf-8")
    repo.refs[ref] = c.id
    repo.refs.set_symbolic_ref(b"HEAD", ref)
    porcelain.reset(_p(path), "hard", treeish=_hex(c.id))
    return _hex(c.id), ref_name


def checkout_line(path: Path, name: str) -> None:
    repo = Repo(_p(path))
    ref = b"refs/heads/" + name.encode("utf-8")
    if ref not in repo.refs:
        raise KeyError(name)
    sha = repo.refs[ref]
    porcelain.reset(_p(path), "hard", treeish=_hex(sha))
    repo.refs.set_symbolic_ref(b"HEAD", ref)


def reset_to(path: Path, commit_id: str, line: str | None = None) -> None:
    porcelain.reset(_p(path), "hard", treeish=commit_id)
    if not line:
        return
    repo = Repo(_p(path))
    ref = b"refs/heads/" + line.encode("utf-8")
    repo.refs[ref] = commit_id.encode("ascii")
    repo.refs.set_symbolic_ref(b"HEAD", ref)


def rename_line(path: Path, old: str, new: str) -> None:
    repo = Repo(_p(path))
    old_ref = b"refs/heads/" + old.encode("utf-8")
    new_ref = b"refs/heads/" + new.encode("utf-8")
    if old_ref not in repo.refs:
        raise KeyError(old)
    repo.refs[new_ref] = repo.refs[old_ref]
    try:
        head_target = repo.refs.follow(b"HEAD")[0]
        if head_target == old_ref:
            repo.refs.set_symbolic_ref(b"HEAD", new_ref)
    except Exception:
        pass
    del repo.refs[old_ref]


def delete_line(path: Path, name: str) -> None:
    if name == "main":
        raise ValueError("正在用的这条进度不能删")
    repo = Repo(_p(path))
    ref = b"refs/heads/" + name.encode("utf-8")
    if ref not in repo.refs:
        raise KeyError(name)
    del repo.refs[ref]


def branch_exists(path: Path, name: str) -> bool:
    repo = Repo(_p(path))
    return b"refs/heads/" + name.encode("utf-8") in repo.refs


def delete_node(path: Path, commit_id: str) -> None:
    """删掉这一刻及其后续节点。起始存档不能删。"""
    repo = Repo(_p(path))
    target = commit_id.lower()
    include: list[bytes] = []
    for ref in repo.refs.keys():
        if ref.startswith(b"refs/heads/"):
            include.append(repo.refs[ref])
    if not include:
        raise ValueError("没有可删的进度")

    nodes: dict[str, object] = {}
    children: dict[str, list[str]] = {}
    for entry in Walker(repo.object_store, include):
        c = entry.commit
        hid = _hex(c.id)
        nodes[hid] = c
        children.setdefault(hid, [])
        for p in c.parents:
            children.setdefault(_hex(p), []).append(hid)

    if target not in nodes:
        raise KeyError("没有这一刻")
    if not getattr(nodes[target], "parents", None):
        raise ValueError("起始存档不能删")

    drop: set[str] = set()
    stack = [target]
    while stack:
        cur = stack.pop()
        if cur in drop:
            continue
        drop.add(cur)
        stack.extend(children.get(cur, []))

    def rewind(hid: str | None) -> str | None:
        seen: set[str] = set()
        while hid and hid not in seen:
            seen.add(hid)
            if hid not in drop:
                return hid
            pars = getattr(nodes.get(hid), "parents", None) if hid in nodes else None
            hid = _hex(pars[0]) if pars else None
        return None

    for ref in list(repo.refs.keys()):
        if not ref.startswith(b"refs/heads/"):
            continue
        new_tip = rewind(_hex(repo.refs[ref]))
        if not new_tip:
            if ref == b"refs/heads/main":
                raise ValueError("起始存档不能删")
            del repo.refs[ref]
        else:
            repo.refs[ref] = new_tip.encode("ascii")

    for ref in list(repo.refs.keys()):
        if not ref.startswith(b"refs/tags/"):
            continue
        pointed = repo.refs[ref]
        obj = repo[pointed]
        if getattr(obj, "object", None):
            pointed = obj.object[1]
        if _hex(pointed) in drop:
            del repo.refs[ref]

    try:
        hid = rewind(_hex(repo.head()))
        if hid:
            porcelain.reset(_p(path), "hard", treeish=hid)
            return
    except Exception:
        pass
    if b"refs/heads/main" in repo.refs:
        repo.refs.set_symbolic_ref(b"HEAD", b"refs/heads/main")
        porcelain.reset(_p(path), "hard", treeish=_hex(repo.refs[b"refs/heads/main"]))


def _commit_has_children(path: Path, commit_id: str) -> bool:
    repo = Repo(_p(path))
    hid = commit_id.lower()
    include = [repo.refs[r] for r in repo.refs.keys() if r.startswith(b"refs/heads/")]
    if not include:
        return False
    for entry in Walker(repo.object_store, include):
        for p in entry.commit.parents:
            if _hex(p) == hid:
                return True
    return False


def _retitle_leaf(path: Path, commit_id: str, message: str) -> str:
    """叶子节点改提交说明，图上的标题才会跟着变。有后续节点则不改历史。"""
    from dulwich.objectspec import parse_commit
    from dulwich.objects import Commit

    cid = commit_id.lower()
    if _commit_has_children(path, cid):
        return cid
    repo = Repo(_p(path))
    old = parse_commit(repo, cid.encode("ascii"))
    old_msg = old.message.decode("utf-8", errors="replace")
    if not old_msg.startswith("手动保存"):
        return cid
    c = Commit()
    c.tree = old.tree
    c.parents = old.parents
    c.author = old.author
    c.committer = old.committer
    c.commit_time = old.commit_time
    c.author_time = old.author_time
    c.commit_timezone = old.commit_timezone
    c.author_timezone = old.author_timezone
    c.encoding = old.encoding or b"UTF-8"
    c.message = message.encode("utf-8")
    repo.object_store.add_object(c)
    new_hex = _hex(c.id)
    for ref in list(repo.refs.keys()):
        if not ref.startswith(b"refs/heads/"):
            continue
        if _hex(repo.refs[ref]) == cid:
            repo.refs[ref] = new_hex.encode("ascii")
    try:
        if _hex(repo.head()) == cid:
            porcelain.reset(_p(path), "hard", treeish=new_hex)
    except Exception:
        pass
    return new_hex


def put_note(path: Path, commit_id: str, text: str) -> None:
    text = (text or "").strip()
    cid = commit_id.lower()
    if text:
        cid = _retitle_leaf(path, cid, text)
    porcelain.notes_add(_p(path), _sha_bytes(cid), text.encode("utf-8"))


def add_tag(path: Path, commit_id: str, name: str) -> None:
    porcelain.tag_create(_p(path), name, objectish=commit_id)


def _display_line(name: str) -> str:
    return "主线" if name == "main" else name


def latest_backup_time(path: Path) -> int | None:
    """Return the latest commit time across the game's backup branches."""
    times = []
    try:
        with Repo(_p(path)) as repo:
            for tip in set(repo.refs.as_dict(b"refs/heads").values()):
                try:
                    commit = repo[tip]
                except (KeyError, OSError):
                    continue
                if isinstance(commit, Commit):
                    times.append(commit.commit_time)
    except (NotGitRepository, OSError):
        return None
    return max(times, default=None)


def filter_auto_nodes(g: dict, hide_auto: bool) -> dict:
    """关掉时藏纯自动点。打开时画出所有自动存档。"""
    by_id = {n["id"]: n for n in g["nodes"]}
    tips = {ln["tip"] for ln in g["lines"]}
    keep = {
        n["id"]
        for n in g["nodes"]
        if (not n["auto"])
        or n.get("event_phase")
        or n.get("boss_milestone")
        or n.get("progress_milestones")
        or n["id"] in tips
        or not n["parents"]
        or (not hide_auto)
    }

    def nearest(start: str) -> str | None:
        cur = start
        seen: set[str] = set()
        while cur and cur not in seen:
            seen.add(cur)
            if cur in keep:
                return cur
            node = by_id.get(cur)
            if not node or not node["parents"]:
                return None
            cur = node["parents"][0]
        return None

    nodes = []
    for n in g["nodes"]:
        if n["id"] not in keep:
            continue
        parents = []
        for p in n["parents"]:
            np = nearest(p)
            if np and np not in parents and np != n["id"]:
                parents.append(np)
        nodes.append({**n, "parents": parents})
    return {**g, "nodes": nodes}


def graph(path: Path, hide_auto: bool, current_line: str) -> dict:
    repo = Repo(_p(path))
    lines = []
    include: list[bytes] = []
    for ref in repo.refs.keys():
        if ref.startswith(b"refs/heads/"):
            name = ref[len(b"refs/heads/") :].decode("utf-8", errors="replace")
            tip = repo.refs[ref]
            lines.append({"name": name, "tip": _hex(tip), "display": _display_line(name)})
            include.append(tip)

    tags_on: dict[str, list[str]] = {}
    for ref in repo.refs.keys():
        if ref.startswith(b"refs/tags/"):
            tname = ref[len(b"refs/tags/") :].decode("utf-8", errors="replace")
            target = repo.refs[ref]
            obj = repo[target]
            # 附注标签指向 tag 对象
            if getattr(obj, "object", None):
                target = obj.object[1]
            cid = _hex(target)
            tags_on.setdefault(cid, []).append(tname)
            include.append(target if len(target) == 20 else bytes.fromhex(cid))

    if not include:
        return {
            "nodes": [],
            "lines": lines,
            "current_line": current_line,
            "current_id": "",
        }

    nodes = []
    seen: set[str] = set()
    event_parents = set()
    event_markers = {"[event-before]": "before", "[event-after]": "after"}
    for entry in Walker(repo.object_store, include):
        commit = entry.commit
        cid = _hex(commit.id)
        if cid in seen:
            continue
        seen.add(cid)
        msg = commit.message.decode("utf-8", errors="replace").strip()
        note_raw = porcelain.notes_show(_p(path), commit.id)
        note = note_raw.decode("utf-8", errors="replace") if note_raw else ""
        auto = msg.startswith("[auto]")
        marker, _, event_label = msg.removeprefix("[auto] ").partition(" ")
        event_phase = event_markers.get(marker) if auto else None
        if event_phase == "after" and commit.parents:
            event_parents.add(_hex(commit.parents[0]))
        fork = msg.startswith("[fork]")
        if not fork and not auto and commit.parents:
            try:
                fork = repo[commit.parents[0]].tree == commit.tree
            except KeyError:
                fork = False
        nodes.append(
            {
                "id": cid,
                "parents": [_hex(p) for p in commit.parents],
                "time": int(commit.commit_time),
                "message": msg,
                "auto": auto,
                "fork": fork,
                "note": note,
                "tags": tags_on.get(cid, []),
            }
        )
        if event_phase:
            nodes[-1].update(event_phase=event_phase, event_label=event_label.strip())

    for node in nodes:
        if node["id"] in event_parents and "event_phase" not in node:
            node.update(event_phase="before", event_label="")

    current_id = ""
    try:
        current_id = _hex(repo.head())
    except Exception:
        current_id = ""
    if not current_id:
        for ln in lines:
            if ln["name"] == current_line:
                current_id = ln["tip"]
                break
        if not current_id and lines:
            current_id = lines[0]["tip"]

    raw = {
        "nodes": nodes,
        "lines": lines,
        "current_line": current_line,
        "current_id": current_id,
    }
    return filter_auto_nodes(raw, hide_auto)
