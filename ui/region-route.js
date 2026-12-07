function revealRegionRouteSelection() {
  const scroll = document.getElementById("regionRouteScroll");
  const node = scroll.querySelector('[aria-pressed="true"]');
  if (!node || !scroll.clientHeight) return;
  scroll.scrollLeft = node.offsetLeft - scroll.clientWidth / 2;
  if (node.offsetTop < scroll.scrollTop) scroll.scrollTop = node.offsetTop - 12;
  const end = node.offsetTop + node.offsetHeight;
  if (end > scroll.scrollTop + scroll.clientHeight) scroll.scrollTop = end - scroll.clientHeight + 12;
}

function renderRegionRoute(guide, slot, openNpc, message = "这份存档没有可读取的推图路线。") {
  const status = $("regionRouteStatus");
  const content = $("regionRouteGuide");
  const phases = $("regionRoutePhases");
  const map = $("regionRouteMap");
  const detail = $("regionRouteDetail");
  const recommended = $("regionRouteRecommended");
  if ($("routeNpcPanel").open) {
    $("npcPortraitPanel").close();
    $("npcDialoguePanel").close();
    $("routeNpcPanel").close();
  }
  content.hidden = !guide?.nodes?.length;
  status.hidden = !content.hidden;
  status.textContent = content.hidden ? message : "";
  if (content.hidden) {
    phases.replaceChildren();
    map.replaceChildren();
    detail.replaceChildren();
    detail.onclick = null;
    recommended.onclick = null;
    return;
  }

  const nodes = new Map(guide.nodes.map((node) => [node.id, node]));
  const npcNames = new Map((slot.npc_quests || []).map(({id, name}) => [id, name]));
  const formatText = routeNpcText(guide.npc_aliases, slot.npc_quests);
  detail.onclick = (event) => {
    if (event.target.closest(".region-route-back")) {
      revealRegionRouteSelection();
      map.querySelector('[aria-pressed="true"]')?.focus({preventScroll: true});
      return;
    }
    const link = event.target.closest("button[data-npc]");
    if (link) openNpc?.(link.dataset.npc);
  };
  let phase = -1;
  const makeButton = (text, action) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = text;
    button.onclick = action;
    return button;
  };
  const tabs = guide.phases.map((label, index) => makeButton(label, () => {
    const first = guide.nodes.find((node) => node.phase === index);
    if (first) select(first, true);
  }));
  phases.replaceChildren(...tabs);

  const suggested = nodes.get(slot.region_route_next);
  recommended.hidden = !suggested;
  if (suggested) {
    recommended.textContent = `建议推进 · ${suggested.name}`;
    recommended.onclick = () => select(suggested, true);
  }

  const rowHeight = 116;
  const top = 14;
  function draw(nextPhase) {
    phase = nextPhase;
    tabs.forEach((tab, index) => tab.setAttribute("aria-pressed", String(index === phase)));
    const visible = guide.nodes.filter((node) => node.phase === phase);
    const height = top + (Math.max(...visible.map((node) => node.row)) + 1) * rowHeight;
    map.style.height = `${height}px`;
    map.innerHTML = `<svg aria-hidden="true" viewBox="0 0 500 ${height}" preserveAspectRatio="none">
      <defs><marker id="regionRouteArrow" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto">
        <path d="M0 0 L6 3 L0 6 Z" fill="currentColor"></path>
      </marker></defs></svg>`;
    const svg = map.firstElementChild;
    for (const from of visible) {
      for (const [target, optional] of from.next) {
        const to = nodes.get(target);
        if (to?.phase !== phase) continue;
        const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
        path.setAttribute("d", routeConnection(from, to, rowHeight, top));
        path.setAttribute("class", optional ? "region-route-edge optional" : "region-route-edge");
        path.setAttribute("marker-end", "url(#regionRouteArrow)");
        svg.append(path);
      }
      const button = makeButton(from.name, () => select(from, false));
      button.className = from.optional ? "region-route-node optional" : "region-route-node";
      button.dataset.id = from.id;
      button.style.left = `${(from.column + 0.5) * 20}%`;
      button.style.top = `${top + from.row * rowHeight}px`;
      const name = document.createElement("strong");
      const summary = document.createElement("small");
      name.textContent = from.name;
      summary.textContent = from.summary;
      button.replaceChildren(name, summary);
      const tagText = from === suggested ? "推荐" : slot.region_route_progress?.[from.id]?.length ? "已确认" : from.optional ? "可选" : "";
      if (tagText) {
        const tag = document.createElement("span");
        tag.className = `region-route-tag${from === suggested ? " is-current" : tagText === "已确认" ? " is-done" : ""}`;
        tag.setAttribute("aria-hidden", "true");
        tag.textContent = tagText;
        button.append(tag);
      }
      if (from === suggested) button.setAttribute("aria-current", "step");
      map.append(button);
    }
  }

  function select(node, reveal) {
    if (node.phase !== phase) draw(node.phase);
    for (const button of map.querySelectorAll(".region-route-node")) {
      button.setAttribute("aria-pressed", String(button.dataset.id === node.id));
    }
    const list = (heading, rows) => `<h3>${heading}</h3><ul>${rows.map((row) => `<li>${formatText(row)}</li>`).join("")}</ul>`;
    const confirmed = slot.region_route_progress?.[node.id];
    const npcs = node.npc_locations?.map(([id, name, location]) => {
      const key = npcNames.get(id);
      const heading = key ? `<button class="route-npc-link" data-npc="${escapeHtml(key)}" type="button"
        aria-haspopup="dialog">${escapeHtml(name)}</button>` : `<strong>${escapeHtml(name)}</strong>`;
      return `<li>${heading}<p>${formatText(location)}</p></li>`;
    });
    detail.innerHTML = `<div class="region-route-heading"><h2>${formatText(node.name)}</h2>
      ${node.npc_locations ? '<button type="button" class="region-route-back">返回路线图</button>' : ""}</div>
      <p class="save-summary-meta">${formatText(node.summary)}</p>
      ${renderRoutePreparation(node.preparation)}
      ${confirmed?.length ? list("存档已确认", confirmed) : ""}
      ${node.warnings?.length ? `<section class="region-route-warnings">${list("容易错过", node.warnings)}</section>` : ""}
      ${list("区域目标", node.tasks)}
      ${node.checklist?.length ? list("关键收集与成就", node.checklist) : ""}
      ${renderRegionAcquisitions(slot.achievement_collections, node.id, !!node.checklist)}
      ${npcs?.length ? `<h3>本区域的 NPC</h3><ul class="region-route-people">${npcs.join("")}</ul>` : ""}
      ${renderRouteAssistance(guide.boss_assistance?.[node.assistance], formatText, guide.summon_note)}
      ${!npcs?.length && node.npcs.length ? list("NPC 与支线", node.npcs) : ""}
      ${node.note ? `<p class="region-route-note">${formatText(node.note)}</p>` : ""}`;
    if (node.next.length) {
      const heading = document.createElement("h3");
      heading.textContent = "下一站与可选分支";
      const next = document.createElement("div");
      next.className = "region-route-next";
      for (const [id, optional] of node.next) {
        const target = nodes.get(id);
        if (target) next.append(makeButton(`${optional ? "可选 · " : ""}${target.name}`, () => {
          select(target, true);
          detail.querySelector("h2").focus({preventScroll: true});
        }));
      }
      detail.append(heading, next);
    }
    detail.querySelector("h2").tabIndex = -1;
    detail.scrollTop = 0;
    if (reveal) revealRegionRouteSelection();
  }

  select(suggested || guide.nodes[0], true);
  return (area) => {
    const node = nodes.get(area);
    if (!node) return;
    select(node, true);
    detail.querySelector("h2").focus({preventScroll: true});
  };
}

function renderRegionAcquisitions(collections = [], area, showSpellProgress = false) {
  const local = collections.map(({name, items}) => ({
    name,
    items: items.filter(({acquisition}) => acquisition?.areas?.includes(area)),
  })).filter(({items}) => items.length);
  if (!local.length) return "";
  const count = local.reduce((total, {items}) => total + items.length, 0);
  return `<details class="region-route-acquisitions">
    <summary>${showSpellProgress ? "本区域可取得或兑换的成就法术" : "本区域的成就道具"}（${count}）</summary>
    ${local.map(({name, items}) => `<h3>${escapeHtml(name)}</h3>
      <ul>${items.map((item) => `<li><strong>${escapeHtml(itemDisplayName(item))}</strong>${
        item.earliest_journey > 1 ? ` · 第 ${item.earliest_journey} 周目起` : ""
      }${showSpellProgress && typeof item.owned === "boolean" ? (item.owned ? " · 已持有" : " · 尚未持有") : ""} · ${escapeHtml(item.acquisition.hint)}</li>`).join("")}</ul>`).join("")}
  </details>`;
}

function renderRoutePreparation(preparation) {
  if (!preparation) return "";
  const range = ([min, max], prefix = "") => escapeHtml(min === max
    ? `${prefix}${min}`
    : `${prefix}${min}–${prefix}${max}`);
  return `<h3>一周目单人推图参考</h3>
    <dl class="save-summary-facts">
      <div><dt>推荐角色等级</dt><dd>${range(preparation.level)}</dd></div>
      <div><dt>普通武器强化</dt><dd>${range(preparation.weapon, "+")}</dd></div>
    </dl>`;
}

function routeNpcText(aliases, quests) {
  if (!quests?.length) return escapeHtml;
  const names = new Map(quests.map(({name}) => [name, name]));
  for (const [alias, canonical] of Object.entries(aliases || {})) {
    if (alias && names.has(canonical) && !names.has(alias)) names.set(alias, canonical);
  }
  const parts = [...names.keys()].sort((a, b) => b.length - a.length);
  const pattern = new RegExp(parts.map((name) => name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|"), "g");
  return (text) => {
    let output = "";
    let end = 0;
    for (const match of text.matchAll(pattern)) {
      const [label] = match;
      output += escapeHtml(text.slice(end, match.index));
      output += `<button class="route-npc-link" data-npc="${escapeHtml(names.get(label))}" type="button"
        aria-haspopup="dialog">${escapeHtml(label)}</button>`;
      end = match.index + label.length;
    }
    return output + escapeHtml(text.slice(end));
  };
}

function renderRouteAssistance(assistance, formatText, summonNote = "召唤前需在篝火逆转活尸、恢复肉身，且该 Boss 尚未击败。") {
  if (!assistance) return "";
  const {boss, helpers, cutscene} = assistance;
  const locationLabel = cutscene ? "触发位置" : "召唤符位置";
  return `<h3>Boss 战协助 · ${escapeHtml(boss)}</h3>
    <p class="save-summary-meta">${cutscene ? "开战前事件" : escapeHtml(summonNote)}</p>
    <ul>${helpers.map(({npc, condition, location}) => `<li>
      <strong>${formatText(npc)}</strong>
      <div>条件：${formatText(condition)}</div>
      <div>${locationLabel}：${formatText(location)}</div>
    </li>`).join("")}</ul>`;
}

function routeConnection(from, to, rowHeight, top, nodeHeight = 78) {
  const half = nodeHeight / 2;
  const x = (node) => node.column * 100 + 50;
  const y = (node) => top + node.row * rowHeight;
  const edge = 47;
  if (from.row === to.row) {
    const direction = Math.sign(to.column - from.column);
    return `M${x(from) + direction * edge} ${y(from) + half} H${x(to) - direction * edge}`;
  }
  if (from.column === to.column && Math.abs(to.row - from.row) > 1) {
    const side = from.column === 4 ? -1 : 1;
    return `M${x(from) + side * edge} ${y(from) + half} H${x(from) + side * 51}
      V${y(to) + half} H${x(to) + side * edge}`;
  }
  if (to.row < from.row && to.column !== from.column) {
    const direction = Math.sign(to.column - from.column);
    return `M${x(from) + direction * edge} ${y(from) + half} H${x(from) + direction * 53}
      V${y(to) + half} H${x(to) - direction * edge}`;
  }
  const down = to.row > from.row;
  const start = y(from) + (down ? nodeHeight + 1 : 0);
  const end = y(to) + (down ? -2 : nodeHeight + 3);
  const mid = (start + end) / 2;
  return `M${x(from)} ${start} V${mid} H${x(to)} V${end}`;
}
