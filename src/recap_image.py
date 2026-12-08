"""把总结报告渲染成一张长图（借助系统自带的 Edge 无头模式，不需要额外依赖）。"""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
from pathlib import Path

WIDTH = 860
MAX_PIXELS = 16000
_HEIGHT = re.compile(r"<title>H(\d+)</title>")

# 长图里没有滚动：让所有内容直接显示，去掉全屏留白、飘动的火星和滚动提示。
_PATCH = """<style>
html{scroll-snap-type:none}.slide{min-height:0!important;padding-top:56px!important;padding-bottom:56px!important}
.rv{opacity:1!important;transform:none!important;transition:none!important}.embers,.hint{display:none!important}
</style><script>
document.querySelectorAll('[data-count]').forEach(function(n){n.textContent=(+n.dataset.count).toLocaleString('zh-CN')});
window.addEventListener('load',function(){setTimeout(function(){document.title='H'+document.documentElement.scrollHeight},300)});
</script>"""


def find_edge() -> Path | None:
    roots = [os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")]
    for root in filter(None, roots):
        path = Path(root) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
        if path.is_file():
            return path
    return None


def _run(edge: Path, profile: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(edge), "--headless", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
         f"--user-data-dir={profile}", "--virtual-time-budget=4000", *args],
        capture_output=True, timeout=90, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def render_long_image(html: str, destination: Path) -> None:
    edge = find_edge()
    if edge is None:
        raise RuntimeError("没有找到 Microsoft Edge，无法生成长图。可以先保存成网页文件。")
    patched = html.replace("<body>", "<body><script>document.documentElement.classList.add('static')</script>", 1)
    patched = patched.replace("</body>", _PATCH + "</body>", 1)
    with tempfile.TemporaryDirectory(prefix="gamebackup-recap-") as directory:
        folder = Path(directory)
        page = folder / "recap.html"
        page.write_text(patched, encoding="utf-8")
        profile = folder / "profile"
        url = page.as_uri()
        try:
            measured = _run(edge, profile, "--dump-dom", f"--window-size={WIDTH},900", url)
            found = _HEIGHT.search(measured.stdout.decode("utf-8", "replace"))
            if not found:
                raise RuntimeError("无法测量报告高度，长图没有生成。")
            height = int(found.group(1)) + 8
            scale = 2 if height * 2 <= MAX_PIXELS else 1
            if height > MAX_PIXELS:
                raise RuntimeError("报告内容过长，暂时无法导出为长图。")
            out = folder / "recap.png"
            _run(edge, profile, f"--screenshot={out}", f"--force-device-scale-factor={scale}",
                 f"--window-size={WIDTH},{height}", url)
            if not out.is_file() or out.stat().st_size == 0:
                raise RuntimeError("Edge 没有生成图片，请重试。")
            destination.write_bytes(out.read_bytes())
        except subprocess.TimeoutExpired as error:
            raise RuntimeError("生成长图超时，请重试。") from error
