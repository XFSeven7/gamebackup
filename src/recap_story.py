"""把游戏故事数据渲染成可滚动、可保存的「年度总结」风格网页（单文件，无外部依赖）。"""

from __future__ import annotations

import random
from html import escape

from recap import LINK_SCRIPT, thanks_sentence

CSS = """
:root{color-scheme:dark;--bg:#0a0807;--ink:#efe6d2;--dim:#9b9181;--ember:#ff8a3d;--gold:#e2b96f;--blood:#c2382e;--line:#2a221b}
*{box-sizing:border-box}html{scroll-snap-type:y proximity;scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--ink);overflow-x:hidden;
font:16px/1.7 "Noto Serif SC","Source Han Serif SC","Songti SC","SimSun","Microsoft YaHei",serif}
.embers{position:fixed;inset:0;pointer-events:none;z-index:0;overflow:hidden}
.embers i{position:absolute;bottom:-20px;width:var(--s);height:var(--s);border-radius:50%;background:var(--ember);
box-shadow:0 0 12px 3px rgba(255,138,61,.7);opacity:0;animation:rise var(--d) linear var(--w) infinite}
@keyframes rise{0%{transform:translate(0,0);opacity:0}10%{opacity:.9}100%{transform:translate(var(--x),-105vh);opacity:0}}
.slide{position:relative;z-index:1;min-height:100vh;display:flex;flex-direction:column;justify-content:center;
padding:72px max(24px,calc(50% - 360px));scroll-snap-align:start;
background:radial-gradient(ellipse 80% 55% at 50% 105%,rgba(255,110,30,.16),transparent 70%)}
.kicker{letter-spacing:.35em;font-size:13px;color:var(--gold);text-transform:uppercase;margin:0 0 18px}
h1,h2{margin:0;font-weight:700;line-height:1.2}
h1{font-size:clamp(40px,9vw,76px);background:linear-gradient(180deg,#fff2d6,#ffb060 60%,#e5612a);
-webkit-background-clip:text;background-clip:text;color:transparent;filter:drop-shadow(0 0 24px rgba(255,120,40,.35))}
h2{font-size:clamp(22px,4.5vw,32px)}
.sub{color:var(--dim);margin:14px 0 0}
.big{font-size:clamp(72px,19vw,168px);font-weight:800;line-height:1;margin:6px 0;font-variant-numeric:tabular-nums;
background:linear-gradient(180deg,#fff0cf,var(--ember) 70%,#b3411c);-webkit-background-clip:text;background-clip:text;color:transparent;
filter:drop-shadow(0 0 30px rgba(255,120,40,.3))}
.big.red{background:linear-gradient(180deg,#ffd9d2,#e5493b 65%,#7a1912);-webkit-background-clip:text;background-clip:text;
filter:drop-shadow(0 0 30px rgba(220,60,40,.35))}
.big{white-space:nowrap}.big small{font-size:.28em;margin-left:.2em;-webkit-text-fill-color:var(--dim)}
.lead{font-size:clamp(18px,3.4vw,24px);margin:0}.lead b{color:var(--ember)}
.chips{display:flex;flex-wrap:wrap;gap:10px;margin-top:28px}
.chip{border:1px solid var(--line);background:rgba(255,255,255,.03);border-radius:999px;padding:6px 16px;color:var(--dim);font-size:14px}
.chip b{color:var(--ink);font-weight:600}
.gicon{display:flex;align-items:center;gap:14px;margin:0 0 22px}
.gicon img{width:56px;height:56px;border-radius:14px;border:1px solid rgba(226,185,111,.5);box-shadow:0 0 0 4px rgba(255,138,61,.08),0 0 28px rgba(255,138,61,.45)}
.gicon span{color:var(--gold);letter-spacing:.3em;font-size:13px}
.flame{width:120px;height:150px;margin:0 0 28px;filter:drop-shadow(0 0 22px rgba(255,120,40,.7))}
.flame .f{transform-origin:50% 100%;animation:flick 1.8s ease-in-out infinite alternate}
.flame .f2{animation-duration:1.3s}
@keyframes flick{from{transform:scale(1,.94) skewX(-2deg)}to{transform:scale(.95,1.04) skewX(2deg)}}
.card{border:1px solid var(--line);background:linear-gradient(180deg,rgba(255,255,255,.045),rgba(255,255,255,.015));
border-radius:14px;padding:20px 22px;margin-top:26px}
.chart{width:100%;height:auto;display:block;margin-top:24px}
.chart text{fill:var(--dim);font-size:11px;font-family:inherit}.chart .lab{fill:var(--ink);font-size:12px;paint-order:stroke;stroke:#0a0807;stroke-width:4px}
.hard{display:flex;gap:18px;align-items:baseline;flex-wrap:wrap}
.tl{list-style:none;margin:28px 0 0;padding:0 0 0 22px;border-left:2px solid var(--line)}
.tl li{position:relative;margin:0 0 18px;padding-left:10px}
.tl li::before{content:"";position:absolute;left:-30px;top:9px;width:12px;height:12px;border-radius:50%;
background:var(--ember);box-shadow:0 0 12px var(--ember)}
.tl li.j::before{background:var(--gold);box-shadow:0 0 14px var(--gold);border-radius:3px;transform:rotate(45deg)}
.tl time{display:block;color:var(--dim);font-size:13px}.tl b{font-size:18px}
.tl .meta{color:var(--dim);font-size:13px}
.bar{height:5px;margin-top:6px;border-radius:3px;background:linear-gradient(90deg,var(--blood),#ff7a4d);box-shadow:0 0 10px rgba(220,70,50,.5)}
.tl .tough b{color:#ff9a7a}
.plat{background:linear-gradient(100deg,#8a98a8,#f4f7fb 30%,#aab6c4 55%,#ffffff 75%,#8a98a8);background-size:220% 100%;
-webkit-background-clip:text;background-clip:text;color:transparent;animation:shine 5s linear infinite;
filter:drop-shadow(0 0 22px rgba(190,215,255,.45))}
@keyframes shine{to{background-position:-220% 0}}
.medal{width:110px;height:110px;margin:0 0 24px;filter:drop-shadow(0 0 24px rgba(190,215,255,.55))}
.facts{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:12px;margin-top:26px}
.facts .card{margin:0;padding:14px 16px}.facts .card span{display:block;color:var(--dim);font-size:12px}
.facts .card b{display:block;font-size:19px;margin-top:2px;overflow-wrap:anywhere}
.cmps{margin-top:26px;display:grid;gap:18px}
.cmp{display:grid;grid-template-columns:5.5em 1fr 7em;gap:6px 12px;align-items:center}
.cmp b{grid-row:span 2}.cmp span{color:var(--dim);font-size:13px;text-align:right}.cmp em{grid-column:2/4;color:var(--gold);font-size:12px;font-style:normal}
.track{position:relative;height:8px;border-radius:4px;background:rgba(255,255,255,.07)}
.fill{height:100%;border-radius:4px;background:linear-gradient(90deg,#8a6a2a,var(--gold));box-shadow:0 0 10px rgba(226,185,111,.4)}
.fill.red{background:linear-gradient(90deg,var(--blood),#ff7a4d);box-shadow:0 0 10px rgba(220,70,50,.5)}
.stats{margin-top:26px;display:grid;gap:12px}
.stat{display:grid;grid-template-columns:4.5em 1fr 7em;gap:12px;align-items:center}
.stat span{color:var(--dim);font-size:13px;text-align:right;font-variant-numeric:tabular-nums}
.stat .track i{position:absolute;top:-4px;width:2px;height:16px;background:var(--ink);opacity:.7}
.hours{display:flex;align-items:flex-end;gap:3px;height:140px;margin-top:26px}
.hours i{flex:1;background:linear-gradient(180deg,var(--ember),#7b2a10);border-radius:3px 3px 0 0;min-height:3px}
.hours i.peak{background:linear-gradient(180deg,#fff0cf,var(--ember));box-shadow:0 0 14px rgba(255,138,61,.7)}
.axis{display:flex;justify-content:space-between;color:var(--dim);font-size:12px;margin-top:6px}
.receipt{font-family:"Cascadia Mono","Consolas","SimSun",monospace;max-width:420px;margin:28px 0 0;padding:24px 26px;
background:#f1e8d3;color:#2a2118;border-radius:4px;box-shadow:0 20px 50px rgba(0,0,0,.6),0 0 40px rgba(255,138,61,.15);
transform:rotate(-1.2deg)}
.receipt h3{margin:0 0 10px;text-align:center;letter-spacing:.2em;font-size:16px}
.receipt .r{display:flex;justify-content:space-between;gap:12px;border-bottom:1px dashed #b7a98d;padding:5px 0;font-size:14px}
.receipt p{margin:14px 0 0;text-align:center;font-size:12px;color:#6a5b44}
.note{color:var(--dim);font-size:12.5px;margin-top:34px;max-width:560px}
.thanks{margin-top:40px;color:var(--ink);font-size:15px;line-height:2}.thanks a{color:var(--ember);text-decoration:none;border-bottom:1px solid rgba(255,138,61,.5)}.thanks a:hover{color:#ffc07a}
.hint{position:absolute;bottom:22px;left:50%;transform:translateX(-50%);color:var(--dim);font-size:12px;letter-spacing:.3em;animation:bob 2s ease-in-out infinite}
@keyframes bob{50%{transform:translate(-50%,6px)}}
.js .rv{opacity:0;transform:translateY(26px);transition:opacity .9s ease,transform .9s ease}
.js .rv.in{opacity:1;transform:none}.js .rv.d1{transition-delay:.15s}.js .rv.d2{transition-delay:.3s}.js .rv.d3{transition-delay:.45s}
@media (prefers-reduced-motion:reduce){html{scroll-behavior:auto}.embers,.flame .f,.hint{animation:none}.js .rv{opacity:1;transform:none;transition:none}}
"""

JS = """
document.documentElement.classList.add('js');
const run=n=>{const to=+n.dataset.count,t0=performance.now(),dur=1400;
if(document.documentElement.classList.contains('static')){n.textContent=to.toLocaleString('zh-CN');return}
(function f(t){const k=Math.min(1,(t-t0)/dur),v=Math.round(to*(1-Math.pow(1-k,3)));
n.textContent=v.toLocaleString('zh-CN');if(k<1)requestAnimationFrame(f)})(t0)};
const io=new IntersectionObserver(es=>es.forEach(e=>{if(!e.isIntersecting)return;
e.target.classList.add('in');e.target.querySelectorAll('[data-count]').forEach(run);
io.unobserve(e.target)}),{threshold:.15});
document.querySelectorAll('.rv').forEach(n=>io.observe(n));
"""


def _duration(seconds: int) -> str:
    hours, rest = divmod(max(0, int(seconds)), 3600)
    minutes = rest // 60
    if hours and minutes:
        return f"{hours} 小时 {minutes} 分"
    return f"{hours} 小时" if hours else f"{minutes} 分钟"


def _embers() -> str:
    rnd = random.Random(7)
    return "".join(
        f'<i style="left:{rnd.uniform(0, 100):.1f}%;--s:{rnd.uniform(2, 5):.1f}px;--d:{rnd.uniform(9, 18):.1f}s;'
        f'--w:{-rnd.uniform(0, 16):.1f}s;--x:{rnd.uniform(-60, 60):.0f}px"></i>' for _ in range(26))


_FLAME = ('<svg class="flame" viewBox="0 0 120 150" aria-hidden="true"><defs><linearGradient id="fg" x1="0" y1="1" x2="0" y2="0">'
          '<stop offset="0" stop-color="#d63d12"/><stop offset=".55" stop-color="#ff8a3d"/><stop offset="1" stop-color="#ffe9a8"/>'
          '</linearGradient></defs><path class="f" d="M60 8C70 38 98 52 98 92c0 24-17 40-38 40S22 116 22 92c0-18 10-28 18-40 4 14 10 18 14 18-6-28 0-48 6-62z" fill="url(#fg)"/>'
          '<path class="f f2" d="M60 66c8 16 22 24 22 42 0 12-9 20-22 20s-22-8-22-20c0-12 8-18 12-28 2 8 6 10 8 10-2-14 0-20 2-24z" fill="#fff1c2" opacity=".85"/>'
          '<path d="M60 4v128" stroke="#2b1b10" stroke-width="3" opacity=".0"/>'
          '<path d="M30 140h60M60 132v8" stroke="#7a6a52" stroke-width="3" stroke-linecap="round"/></svg>')


def _slide(kicker, body, extra="") -> str:
    return f'<section class="slide{extra}"><p class="kicker rv">{escape(kicker)}</p>{body}</section>'


def _chart(story) -> str:
    series = [(h, d) for h, d, _ in story["series"] if d is not None]
    if len(series) < 2:
        return ""
    w, h, left, bottom, top = 800, 320, 44, 34, 18
    min_x, max_x = series[0][0], max(series[-1][0], series[0][0] + 0.1)
    min_y, max_y = series[0][1], max(series[-1][1], series[0][1] + 1)
    if max_y - min_y < 5 or max_x - min_x < 0.5:
        return ""  # 记录的范围太小，画出来没有意义

    def x(v): return left + (w - left - 12) * (v - min_x) / (max_x - min_x)
    def y(v): return h - bottom - (h - bottom - top) * (v - min_y) / (max_y - min_y)

    line = " ".join(f"{'M' if i == 0 else 'L'}{x(a):.1f} {y(b):.1f}" for i, (a, b) in enumerate(series))
    area = f"{line} L{x(series[-1][0]):.1f} {h - bottom} L{x(series[0][0]):.1f} {h - bottom} Z"
    grid = "".join(
        f'<line x1="{left}" x2="{w - 12}" y1="{y(min_y + (max_y - min_y) * k):.1f}" y2="{y(min_y + (max_y - min_y) * k):.1f}" stroke="#2a221b"/>'
        f'<text x="{left - 8}" y="{y(min_y + (max_y - min_y) * k) + 4:.1f}" text-anchor="end">{round(min_y + (max_y - min_y) * k)}</text>'
        for k in (0, .5, 1))
    ticks = "".join(f'<text x="{x(min_x + (max_x - min_x) * k):.1f}" y="{h - 10}" text-anchor="{a}">{min_x + (max_x - min_x) * k:.0f} 小时</text>'
                    for k, a in ((0, "start"), (.5, "middle"), (1, "end")))
    bosses = [e for e in story["events"] if e["kind"] == "boss" and e.get("total_deaths") is not None]
    ranked = sorted((e for e in bosses if e["deaths"] and not e["shared"]), key=lambda e: -e["deaths"])
    hardest = {id(e) for e in ranked[:3]}
    marks = ""
    for e in bosses:
        cx, cy = x(e["at_hours"]), y(e["total_deaths"])
        big = id(e) in hardest
        marks += f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{5 if big else 3}" fill="{"#ffe9a8" if big else "#ff8a3d"}" ' \
                 f'stroke="#0a0807" stroke-width="1.5"><title>{escape(e["name"])}</title></circle>'
        if big:
            anchor = "end" if cx > w * .7 else "start"
            dx = -10 if anchor == "end" else 10
            marks += f'<text class="lab" x="{cx + dx:.1f}" y="{cy - 10:.1f}" text-anchor="{anchor}">{escape(e["name"])}</text>'
    return (f'<svg class="chart rv d2" viewBox="0 0 {w} {h}" role="img" aria-label="累计死亡次数随游玩时长的变化">'
            '<defs><linearGradient id="ar" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#e5493b" stop-opacity=".55"/>'
            '<stop offset="1" stop-color="#e5493b" stop-opacity="0"/></linearGradient></defs>'
            f'{grid}<path d="{area}" fill="url(#ar)"/><path d="{line}" fill="none" stroke="#ff7a4d" stroke-width="2.5" '
            f'stroke-linejoin="round"/>{marks}{ticks}</svg>')


def story_html(story: dict, receipt: dict) -> str:
    # 旧版解析包生成的故事没有后加的字段，补上默认值，避免页面生成失败。
    s = {"points": 2, "defeated": [], "highlights": [], "dense": True, "coverage": None, **story}
    hours = s["seconds"] / 3600
    deaths = s["deaths"]
    slides = []

    slides.append(
        f'<section class="slide"><div class="rv">{_FLAME}</div>'
        + (f'<div class="gicon rv d1"><img src="{escape(receipt["icon"], quote=True)}" alt="" width="56" height="56">'
           f'<span>{escape(s["game"])}</span></div>' if receipt.get("icon") else "")
        + f'<p class="kicker rv d1">{"" if receipt.get("icon") else escape(s["game"]) + " · "}旅途回顾</p><h1 class="rv d1">{escape(s["character"])}</h1>'
        + (f'<p class="sub rv d2">{escape(s["first"][:10])} — {escape(s["last"][:10])}，{s["span_days"]} 天里，'
           f'存档助手陪你记下了这段路。</p>' if s["points"] > 1 else
           f'<p class="sub rv d2">这是存档助手在 {escape(s["last"])} 读到的进度。目前只有这一份备份，'
           f'所以没有时间线；之后每次备份，这份回顾都会更完整。</p>')
        + '<div class="hint">向下滚动 ↓</div></section>')

    fire = s.get("campfire")
    chips = []
    if s["points"] > 1:
        chips.append(f"<span class='chip'><b>{s['active_days']}</b> 天{'点燃过篝火' if fire else '有游玩记录'}</span>")
    if s["sessions"] and s["points"] > 1:
        chips.append(f"<span class='chip'>共 <b>{s['sessions']}</b> 次出发</span>")
        chips.append(f"<span class='chip'>最长一次 <b>{_duration(s['longest_session']['seconds'])}</b></span>")
    if s["longest_day"] and s["longest_day"]["seconds"] > 3600:
        chips.append(f"<span class='chip'>最长的一天 <b>{escape(s['longest_day']['date'][5:])}</b> 玩了 "
                     f"<b>{_duration(s['longest_day']['seconds'])}</b></span>")
    if s["best_streak"] > 1:
        chips.append(f"<span class='chip'>最长连续 <b>{s['best_streak']}</b> 天</span>")
    if hours >= 1:
        big, unit = round(hours), "小时"
        lead = f'相当于不眠不休地玩了 <b>{hours / 24:.1f}</b> 天。'
    else:
        big, unit = max(1, round(s["seconds"] / 60)), "分钟"
        lead = "旅途才刚刚开始。"
    before = ""
    if s["points"] > 1 and s["seconds_before_record"] > 600:
        before = (f'<p class="sub rv d3">其中 {_duration(s["seconds_before_record"])} 发生在存档助手开始备份之前，'
                  '这部分只计入总时长。</p>')
    slides.append(_slide("你投入的时间", (
        f'<div class="big rv d1"><span data-count="{big}">{big}</span><small>{unit}</small></div>'
        f'<p class="lead rv d2">{lead}</p>'
        + (f'<div class="chips rv d3">{"".join(chips)}</div>' if chips else "") + before)))

    if deaths:
        per = f"{s['seconds'] / 60 / deaths:.1f}" if deaths else "—"
        worst = s["worst_day"]
        extra = (f"最艰难的一天是 <b>{escape(worst['date'])}</b>，那天你倒下了 <b>{worst['deaths']}</b> 次。"
                 if worst and worst["deaths"] >= 5 else "")
        slides.append(_slide("那些倒下的瞬间", (
            f'<div class="big red rv d1"><span data-count="{deaths}">{deaths}</span><small>次死亡</small></div>'
            f'<p class="lead rv d2">平均每 <b>{per}</b> 分钟就倒下一次，却每一次都又站了起来。</p>'
            f'<p class="sub rv d3">{extra}</p>')))
        chart = _chart(s)
        if chart:
            slides.append(_slide("坎坷的轨迹", (
                '<h2 class="rv d1">曲线最陡的地方，就是你最难的时候</h2>'
                '<p class="sub rv d2">横轴是游玩时长，纵轴是累计死亡。亮点是你击败的 Boss。</p>' + chart)))

    hard, slow = s["hardest"], s["slowest"]
    if hard and hard["deaths"]:
        extra = (f'<p class="sub rv d3">从上一场胜利走到这里用了 {_duration(hard["took"])}，'
                 f'在 {escape(hard["time"])} 迎来胜利。</p>')
        if slow and slow is not hard and slow["took"] > hard["took"]:
            extra += (f'<p class="sub rv d3">而最漫长的一段路，是通往「{escape(slow["name"])}」的 '
                      f'{_duration(slow["took"])}。</p>')
        slides.append(_slide("最煎熬的一段路", (
            f'<h2 class="rv d1">{escape(hard["name"])}</h2>'
            f'<div class="big red rv d1"><span data-count="{hard["deaths"]}">{hard["deaths"]}</span><small>次倒下</small></div>'
            f'<p class="lead rv d2">才迎来这场胜利。</p>'
            + extra)))

    bosses = [e for e in s["events"] if e["kind"] in ("boss", "journey")]
    if bosses:
        top = max([e["deaths"] or 0 for e in bosses if e["kind"] == "boss"] + [1])
        rows = []
        for e in bosses[-30:]:
            if e["kind"] == "journey":
                ending = f"，上一周目结局：{escape(e['ending'])}" if e.get("ending") and e["ending"] != "未记录" else ""
                rows.append(f'<li class="j rv"><time>{escape(e["time"])}</time><b>踏入第 {e["journey"]} 周目</b>'
                            f'<span class="meta">{ending}</span></li>')
                continue
            tough = (e["deaths"] or 0) >= max(5, top * .6)
            meta = [f"第 {e['journey']} 周目"]
            if e["deaths"] is not None and not e["shared"]:
                meta.append(f"途中倒下 {e['deaths']} 次")
            if not e["shared"]:
                meta.append(f"用时 {_duration(e['took'])}")
            if e["level"]:
                meta.append(f"Lv.{e['level']}")
            bar = (f'<div class="bar" style="width:{max(4, round((e["deaths"] or 0) / top * 100))}%"></div>'
                   if e["deaths"] else "")
            rows.append(f'<li class="rv{" tough" if tough else ""}"><time>{escape(e["time"])}</time>'
                        f'<b>击败了 {escape(e["name"])}</b><span class="meta"> · {" · ".join(meta)}</span>{bar}</li>')
        has_deaths = any(e.get("deaths") for e in bosses if e["kind"] == "boss")
        timeline_hint = '<p class="sub rv d2">红条越长，那一战之前的路越坎坷。</p>' if has_deaths else ""
        slides.append(_slide("你的战绩", (
            f'<h2 class="rv d1">{s["bosses_recorded"]} 场胜利，都有时间为证</h2>'
            f'{timeline_hint}<ul class="tl">{"".join(rows)}</ul>')))

    boss_events = [e for e in s["events"] if e["kind"] == "boss"]
    if not boss_events and s.get("defeated"):
        grouped = {}
        for row in s["defeated"]:
            grouped.setdefault(row.get("group") or "", []).append(row["name"])
        blocks = "".join(
            f'<div class="rv"><p class="sub">{escape(group)}</p><div class="chips">'
            + "".join(f"<span class='chip'><b>{escape(n)}</b></span>" for n in names) + "</div></div>"
            for group, names in list(grouped.items())[:14])
        why = "目前只有这一份备份，所以只能列出击败的名单，没有时间。" if s["points"] <= 1 else "这段备份记录里没有新增的击败。"
        if s["journey"] > 1:
            why += " Boss 记录按周目重置，这里只统计当前周目。"
        slides.append(_slide("你击败过的对手", (
            f'<h2 class="rv d1">{"本周目已有 " if s["journey"] > 1 else ""}{len(s["defeated"])} 位 Boss 倒在了你的手下</h2>{blocks}'
            f'<p class="note rv d3">{why}</p>')))

    if s["flawless"]:
        names = "、".join(escape(f["name"]) for f in s["flawless"][:10])
        slides.append(_slide("一战成名", (
            f'<div class="big rv d1"><span data-count="{len(s["flawless"])}">{len(s["flawless"])}</span><small>位 Boss</small></div>'
            f'<p class="lead rv d2">你一次都没倒下，就把它们送走了。</p>'
            f'<p class="sub rv d3">{names}{"……" if len(s["flawless"]) > 10 else ""}</p>')))

    if sum(s["hours"]) >= 3600:
        peak = max(range(24), key=lambda i: s["hours"][i])
        top_h = max(s["hours"]) or 1
        bars = "".join(f'<i{" class=peak" if i == peak else ""} style="height:{max(2, round(v / top_h * 100))}%" '
                       f'title="{i} 点"></i>' for i, v in enumerate(s["hours"]))
        night = "深夜" if peak >= 22 or peak < 5 else "清晨" if peak < 9 else "白天" if peak < 18 else "傍晚"
        slides.append(_slide("你的节奏", (
            f'<h2 class="rv d1">你最常在 <b style="color:var(--ember)">{peak}:00</b> 前后{"点燃篝火" if s.get("campfire") else "开始游戏"}</h2>'
            f'<p class="sub rv d2">一个典型的{night}玩家。</p>'
            f'<div class="hours rv d3">{bars}</div><div class="axis"><span>0 点</span><span>12 点</span><span>23 点</span></div>')))

    if s["latest_night"]:
        n = s["latest_night"]
        when = "凌晨" if n["hour"] < 6 else "深夜" if n["hour"] >= 22 else "晚上" if n["hour"] >= 18 else ""
        died = f"，那一晚倒下了 <b>{n['deaths']}</b> 次" if n["deaths"] else ""
        when_line = (f'{escape(n["date"])} 的{when}，你还没放下手柄。' if when
                     else f'{escape(n["date"])}，这是你玩到最晚的一次。')
        slides.append(_slide("最晚的一夜", (
            f'<div class="big rv d1" style="font-size:clamp(56px,15vw,132px)">{escape(n["end"])}</div>'
            f'<p class="lead rv d2">{when_line}</p>'
            f'<p class="sub rv d3">那一次从 {escape(n["start"])} 开始，连续玩了 {_duration(n["seconds"])}{died}。</p>')))

    comparable = [j for j in s["journeys"] if j["deaths"] is not None and j["seconds"] > 0]
    if len(comparable) >= 2:
        max_d = max(j["deaths"] for j in comparable) or 1
        max_s = max(j["seconds"] for j in comparable) or 1
        rows = "".join(
            f'<div class="cmp rv"><b>第 {j["journey"]} 周目</b>'
            f'<div class="track"><div class="fill red" style="width:{max(2, round(j["deaths"] / max_d * 100))}%"></div></div>'
            f'<span>死亡 {j["deaths"]}</span>'
            f'<div class="track"><div class="fill" style="width:{max(2, round(j["seconds"] / max_s * 100))}%"></div></div>'
            f'<span>{_duration(j["seconds"])}</span>'
            + (f'<em>结局：{escape(j["ending"])}</em>' if j["ending"] else "<em>进行中</em>") + "</div>"
            for j in comparable)
        done = [j for j in comparable if j["ending"]]
        verdict = ""
        if len(done) >= 2 and s["seconds_before_record"] < 1800 and done[0]["deaths"]                 and done[-1]["deaths"] < done[0]["deaths"]:
            first_j, last_j = done[0], done[-1]
            drop = round((1 - last_j["deaths"] / first_j["deaths"]) * 100)
            verdict = f'<p class="lead rv d2">第 {last_j["journey"]} 周目的死亡比第 {first_j["journey"]} 周目少了 <b>{drop}%</b>，你变强了。</p>'
        slides.append(_slide("周目对比", (
            '<h2 class="rv d1">同一段路，走第二遍就不一样了</h2>' + verdict
            + f'<div class="cmps">{rows}</div>'
            '<p class="sub rv d3">红条是死亡次数，金条是用时。只拿已通关的周目比较，进行中的周目仅供参考。</p>')))

    if s["build"] or s["level_end"]:
        build = s["build"] or []
        gains = [r for r in build if r["start"] is not None and r["end"] > r["start"]]
        top_gain = max(gains, key=lambda r: r["end"] - r["start"], default=None)
        has_start = any(r["start"] is not None for r in build)
        rows = "".join(
            f'<div class="stat rv"><b>{escape(r["name"])}</b><div class="track"><div class="fill" '
            f'style="width:{min(100, r["end"])}%"></div>'
            + (f'<i style="left:{min(100, r["start"])}%"></i>' if r["start"] is not None else "")
            + f'</div><span>{(str(r["start"]) + " → ") if r["start"] not in (None, r["end"]) else ""}{r["end"]}</span></div>'
            for r in build)
        level = ""
        if s["level_end"]:
            moved = s["level_start"] and s["level_end"] > s["level_start"]
            text = f'Lv.{s["level_start"]} → Lv.{s["level_end"]}' if moved else f'Lv.{s["level_end"]}'
            level = (f'<div class="big rv d1" style="font-size:clamp(40px,10vw,96px);white-space:normal">{text}</div>')
        gain = (f'<p class="lead rv d2">升得最多的是 <b>{escape(top_gain["name"])}</b>，加了 '
                f'{top_gain["end"] - top_gain["start"]} 点。</p>' if top_gain else "")
        if s["bosses_total"]:
            progress = f'已击败 {s["bosses_done"]} / {s["bosses_total"]} 个 Boss，'
        elif s["bosses_done"]:
            progress = f'已击败 {s["bosses_done"]} 个 Boss，'
        else:
            progress = ""
        slides.append(_slide("你的成长", (
            '<h2 class="rv d1">每一点属性，都是一路拼出来的</h2>' + level + gain
            + (f'<div class="stats">{rows}</div>' if rows else "")
            + f'<p class="sub rv d3">{progress}现在是第 {s["journey"]} 周目。'
            + ("竖线是记录开始时的属性。" if has_start else "") + '</p>')))

    if s.get("highlights"):
        cards = "".join(f'<div class="card rv"><span>{escape(h["label"])}</span><b>{escape(h["value"])}</b></div>'
                        for h in s["highlights"])
        slides.append(_slide("存档里的你", (
            '<h2 class="rv d1">这一刻的你，是这个样子</h2>'
            f'<div class="facts">{cards}</div>'
            '<p class="sub rv d3">这些数字都读自存档，是你当前的状态。</p>')))

    if s["weapons"]:
        w = s["weapons"]
        top = w["top"][0]
        rows = "".join(
            f'<li class="rv"><time>初次出现 {escape(x["first"])}</time><b>{escape(x["name"])}'
            + (f" +{x['plus']}" if x["plus"] else "") + f'</b><span class="meta"> · 陪你 {_duration(x["seconds"])}</span></li>'
            for x in w["top"])
        slides.append(_slide("本命武器", (
            f'<h2 class="rv d1">{escape(top["name"])}</h2>'
            f'<p class="lead rv d2">它陪你走了 <b>{_duration(top["seconds"])}</b>，是你拿在手里最久的一件。</p>'
            f'<ul class="tl">{rows}</ul>'
            f'<p class="sub rv d3">这段路上你一共用过 {w["distinct"]} 种手持装备；时长按存档里手上装备的记录估算。</p>')))

    reg = s["regions"]
    if reg and (reg["arrivals"] or reg["fires"]):
        rows = "".join(f'<li class="rv"><time>{escape(a["time"])}</time><b>初次踏入 {escape(a["region"])}</b></li>'
                       for a in reg["arrivals"][:14])
        fires = ""
        if reg["fires"] is not None:
            fires = f'<div class="chips rv d3"><span class="chip">共点燃 <b>{reg["fires"]}</b> 座篝火</span>'
            if s["collected"]:
                fires += f'<span class="chip">探索收集 <b>{s["collected"]["value"]}/{s["collected"]["target"]}</b></span>'
            fires += "</div>"
        before = (f'<p class="sub rv d2">开始记录之前，你已经去过 {reg["before_record"]} 个区域。</p>'
                  if reg["before_record"] else "")
        slides.append(_slide("你的足迹", (
            f'<h2 class="rv d1">走过 {reg["total"]} 个区域</h2>{before}{fires}'
            f'<ul class="tl">{rows}</ul>')))

    if s["covenants"]:
        rows = "".join(f'<li class="j rv"><time>{escape(c["time"])}</time><b>{escape(c["text"])}</b></li>'
                       for c in s["covenants"][-10:])
        slides.append(_slide("誓约之路", (
            '<h2 class="rv d1">你把信仰交给了谁</h2>' f'<ul class="tl">{rows}</ul>')))

    ach = s["achievements"]
    if ach and ach["recent"]:
        rows = "".join(
            f'<li class="rv"><time>{escape(a["time"])}</time><b>{escape(a["name"])}</b>'
            + (f'<span class="meta"> · {escape(a["description"])}</span>' if a["description"] else "") + "</li>"
            for a in ach["recent"])
        extra = ""
        if ach["busiest_day"]:
            extra = f'<span class="chip">最多的一天拿到 <b>{ach["busiest_day"]["count"]}</b> 个（{escape(ach["busiest_day"]["date"])}）</span>'
        slides.append(_slide("成就", (
            f'<div class="big rv d1"><span data-count="{ach["unlocked"]}">{ach["unlocked"]}</span><small>/ {ach["total"]} 个成就</small></div>'
            + (f'<div class="chips rv d2">{extra}</div>' if extra else "")
            + f'<p class="sub rv d2">最近解锁的 {len(ach["recent"])} 个：</p><ul class="tl">{rows}</ul>'
            '<p class="sub rv d3">成就记录属于你的 Steam 账号，包含备份开始之前拿到的。</p>')))

    if ach and ach["platinum"]:
        pl = ach["platinum"]
        last = (f"最后一个成就是「{escape(pl['name'])}」，在 <b>{escape(pl['time'])}</b> 解锁。"
                if pl["name"] and pl["dated"] else "全部成就都已解锁。")
        span = ""
        if pl["dated"] and pl["first"] and pl["time"]:
            span = (f'<p class="sub rv d3">从第一个成就（{escape(pl["first"][:10])}）到白金（{escape(pl["time"][:10])}），'
                    "这一路你都走完了。</p>")
        slides.append(_slide("白金", (
            '<svg class="medal rv" viewBox="0 0 100 100" aria-hidden="true"><defs><linearGradient id="pm" x1="0" y1="0" x2="1" y2="1">'
            '<stop offset="0" stop-color="#f7fbff"/><stop offset=".5" stop-color="#9fb0c4"/><stop offset="1" stop-color="#e8eef6"/>'
            '</linearGradient></defs><circle cx="50" cy="50" r="44" fill="none" stroke="url(#pm)" stroke-width="5"/>'
            '<circle cx="50" cy="50" r="33" fill="none" stroke="url(#pm)" stroke-width="2" opacity=".7"/>'
            '<path d="M50 24l7.5 16.5 18 2-13.4 12.2 3.8 17.8L50 63l-15.9 9.5 3.8-17.8L24.5 42.5l18-2z" fill="url(#pm)"/></svg>'
            '<h1 class="plat rv d1" style="font-size:clamp(48px,12vw,96px)">白金达成</h1>'
            f'<p class="lead rv d2">你解锁了全部 <b>{ach["total"]}</b> 个成就。{last}</p>' + span
            + '<p class="note rv d3">白金代表这款游戏在你 Steam 账号里的全部成就都已解锁。</p>')))

    if s["losses"]:
        rows = "".join(
            f'<li class="rv"><time>{escape(x["time"] or "记录开始前就已如此")}</time><b>{escape(x["name"])}</b>'
            f'<span class="meta"> · {escape(x["status"])}</span></li>' for x in s["losses"])
        slides.append(_slide("遗憾榜", (
            '<h2 class="rv d1">有些人，没能走到最后</h2>'
            '<p class="sub rv d2">只列出存档里能确认的当前状态；这是当前周目的情况。</p>'
            f'<ul class="tl">{rows}</ul>')))

    rows = [("角色", s["character"]), ("游玩时长", _duration(s["seconds"])),
            *([("死亡次数", str(deaths))] if deaths is not None else []),
            ("击败 Boss", (f'{s["bosses_done"]}/{s["bosses_total"]}' if s["bosses_total"] else str(s["bosses_done"]))),
            ("周目", str(s["journey"])),
            ("备份份数", str(receipt["backups"])), ("备份占用", receipt["repo_size"])]
    if receipt.get("source"):
        rows.insert(0, ("存档来源", receipt["source"]))
    if receipt.get("slot"):
        rows.insert(1, ("存档槽", receipt["slot"]))
    body = "".join(f'<div class="r"><span>{escape(k)}</span><span>{escape(v)}</span></div>' for k, v in rows)
    note = ""
    if s["points"] > 1 and (s["deaths_before_record"] or s["seconds_before_record"] > 600):
        died = f"、倒下 {s['deaths_before_record']} 次" if s["deaths_before_record"] is not None else ""
        note = (f"开始备份前，你已经玩了 {_duration(s['seconds_before_record'])}{died}，这部分不在时间线内。")
    sources = "、".join(["游玩时长", *(["死亡次数"] if deaths is not None else []),
                       *(["Boss 状态"] if s["bosses_done"] or s["bosses_total"] else [])])
    cov = s.get("coverage")
    if cov and not cov["complete"]:
        note += f" 为控制生成时间，从 {cov['distinct']} 份不同的备份里抽取了 {cov['snapshots']} 份，时间精度会粗一些。"
    slides.append(_slide("旅途小票", (
        f'<h2 class="rv d1">无论接下来去往何处，这段路都算数</h2>'
        f'<div class="receipt rv d2"><h3>— {"篝火小票" if s.get("campfire") else "旅途小票"} —</h3>{body}<p>{escape(receipt["generated_at"])} · 存档助手</p></div>'
        f'<p class="note rv d3">{"事件时间是存档助手备份第一次记录到该进度的时刻，" if s["points"] > 1 else ""}{escape(sources)}均来自存档本身。{escape(note)}</p>'
        f'<p class="thanks rv d3">{thanks_sentence()}</p>')))

    return ('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{escape(s["character"])} · 旅途回顾</title><style>{CSS}</style></head><body>'
            f'<div class="embers" aria-hidden="true">{_embers()}</div>{"".join(slides)}<script>{JS}{LINK_SCRIPT}</script></body></html>')
