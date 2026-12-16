const api = () => window.pywebview.api;

let items = [];
let steamGames = [];
let addingFolder = false;
let selectedId = null;
let graphData = null;
let selectedNode = null;
let livePreview = false;
let liveRevision = null;
let checkingLiveRevision = false;
let showGraph = false;
let historyLimit = 12;
let graphLoadId = 0;
let summaryKey = "";
let summaryLoadId = 0;
let summarySlots = [];
let summaryRegionRoute = null;
let openRouteArea = null;
let summaryAchievements = [];
let summaryCollections = [];
let summarySlotIndex = null;
let summaryLayout = {};
let hideAuto = localStorage.getItem("gb-auto-notes") === "0";
let showRemarks = localStorage.getItem("gb-remarks") !== "0";
let curveEdges = localStorage.getItem("gb-curve") !== "0";
let showSide = localStorage.getItem("gb-side") !== "0";
let cam = { x: 40, y: 40, k: 1 };
let graphSize = { w: 1, h: 1 };
let nodePos = {};
let lastFitItem = null;
let startIds = new Set();

const $ = (id) => document.getElementById(id);

let swallowEnterUntil = 0;
let updatePromptPending = false;
let changingBackupLocation = false;

function presentUpdatePrompt() {
  if (!updatePromptPending || changingBackupLocation || $("settingsPanel").open ||
      $("stateExportPanel").open || !$("dlg").hidden || !$("busy").hidden) return;
  updatePromptPending = false;
  $("menu").hidden = true;
  $("updatePanel").showModal();
}

function ask(opts) {
  return new Promise((resolve) => {
    $("menu").hidden = true;
    const box = $("dlg");
    const inp = $("dlgInput");
    const cancel = $("dlgCancel");
    $("dlgMsg").textContent = opts.message;
    const isPrompt = opts.kind === "prompt";
    const isAlert = opts.kind === "alert";
    $("dlgOk").textContent = opts.okLabel || "确定";
    cancel.textContent = opts.cancelLabel || "取消";
    inp.hidden = !isPrompt;
    cancel.hidden = isAlert;
    if (isPrompt) inp.value = opts.value || "";
    box.hidden = false;
    (isPrompt ? inp : opts.focusCancel ? cancel : $("dlgOk")).focus();
    if (isPrompt) inp.select();
    let done = false;
    const finish = (val) => {
      if (done) return;
      done = true;
      box.hidden = true;
      window.removeEventListener("keydown", onKey, true);
      window.removeEventListener("keyup", onKey, true);
      $("dlgOk").onclick = null;
      cancel.onclick = null;
      box.onclick = null;
      swallowEnterUntil = Date.now() + 600;
      const ae = document.activeElement;
      if (ae && ae.blur) ae.blur();
      resolve(val);
      setTimeout(presentUpdatePrompt, 0);
    };
    const onKey = (e) => {
      if (e.key === "Escape") {
        e.preventDefault();
        e.stopImmediatePropagation();
        if (e.type === "keydown") finish(isAlert ? undefined : isPrompt ? null : false);
      } else if (e.key === "Enter" && !e.isComposing && e.keyCode !== 229) {
        e.preventDefault();
        e.stopImmediatePropagation();
        if (e.type !== "keydown" || e.repeat) return;
        if (document.activeElement === cancel) {
          finish(isPrompt ? null : false);
          return;
        }
        finish(isPrompt ? inp.value : isAlert ? undefined : true);
      }
    };
    window.addEventListener("keydown", onKey, true);
    window.addEventListener("keyup", onKey, true);
    $("dlgOk").onclick = (e) => {
      if (opts.focusCancel && e.detail > 1) return;
      finish(isPrompt ? inp.value : isAlert ? undefined : true);
    };
    cancel.onclick = () => finish(isPrompt ? null : false);
    box.onclick = (e) => {
      if (e.target === box) finish(isPrompt ? null : isAlert ? undefined : false);
    };
  });
}
function askYes(msg) {
  return ask({ kind: "confirm", message: msg });
}
function askText(msg, def) {
  return ask({ kind: "prompt", message: msg, value: def });
}
function askOk(msg) {
  return ask({ kind: "alert", message: msg });
}

function setBusy(on, text) {
  if (text) $("busyText").textContent = text;
  $("busy").hidden = !on;
  if (!on) setTimeout(presentUpdatePrompt, 0);
}

function onReady(fn) {
  if (window.pywebview) fn();
  else window.addEventListener("pywebviewready", fn);
}

onReady(async () => {
  try {
    const version = await api().app_version();
    if (version) {
      document.querySelector(".brand-version").textContent = version;
      document.title = `存档助手 ${version}`;
    }
  } catch {}
});

async function showAvailableUpdate(manual = false) {
  const check = $("settingsCheckUpdate");
  if (check.disabled) return;
  const feedback = $("settingsUpdateStatus");
  const supportFeedback = $("settingsSupportUpdateStatus");
  check.disabled = true;
  updatePromptPending = false;
  feedback.hidden = false;
  feedback.textContent = "正在检查应用更新…";
  if (manual) {
    supportFeedback.hidden = false;
    supportFeedback.textContent = "正在检查插件更新…";
  }
  let message = "";
  try {
    const [appCheck, supportCheck] = await Promise.allSettled([
      api().check_update(),
      manual ? api().check_support_update() : null,
    ]);
    let supportMessage = "";
    if (manual) {
      const plugins = supportCheck.value;
      if (!plugins || plugins.error) {
        supportMessage = plugins?.error || "暂时无法检查插件更新，请稍后重试。";
      } else {
        const updated = plugins.updated.map(({name, version}) => `${name} v${version}`);
        supportMessage = updated.length ? `插件已更新并启用 ${updated.join("、")}` : "没有可安装的插件更新。";
        if (plugins.failed.length) {
          const failed = `${plugins.failed.length} 个插件更新未能启用。`;
          supportMessage = updated.length ? `${supportMessage}。 ${failed}` : failed;
        }
        if (updated.length) refreshGameSupport();
      }
      supportFeedback.textContent = supportMessage;
    }
    const result = appCheck.value;
    if (!result) {
      message = "暂时无法检查应用更新，请稍后重试。";
    } else if (result.error) {
      message = result.error;
    } else if (result.release) {
      if (manual && $("settingsPanel").open) $("settingsPanel").close();
      showUpdatePrompt(result.release, result.ready, supportMessage);
    } else {
      message = `当前应用版本 ${result.current}，没有可安装的应用更新。`;
    }
  } catch {
    message = "暂时无法检查更新，请稍后重试。";
    if (manual) supportFeedback.textContent = "暂时无法检查插件更新，请稍后重试。";
  } finally {
    check.disabled = false;
    feedback.textContent = manual ? message : "";
    feedback.hidden = !feedback.textContent;
  }
}

function showUpdatePrompt(release, ready, supportMessage) {
  const panel = $("updatePanel");
  const update = $("updateNow");
  const later = $("updateLater");
  const status = $("updateStatus");
  const download = $("updateDownload");
  const progress = $("updateProgress");
  const bytes = $("updateBytes");
  $("updateVersion").textContent = `发现新版本 ${release.version}`;
  $("updateSupportStatus").textContent = supportMessage;
  $("updateSupportStatus").hidden = !supportMessage;
  $("updateNotesBody").textContent = release.notes?.trim() || "此版本没有填写更新说明。";
  progress.max = release.size;
  status.hidden = download.hidden = true;
  update.hidden = later.hidden = false;
  update.textContent = ready ? "安装更新" : "立即更新";
  later.onclick = () => panel.close();

  let updating = false;
  panel.oncancel = (event) => {
    if (updating) event.preventDefault();
  };
  update.onclick = async () => {
    updating = true;
    update.hidden = later.hidden = true;
    status.hidden = false;
    status.focus();
    try {
      if (!ready) {
        download.hidden = false;
        progress.value = 0;
        bytes.textContent = `0% · 0 B / ${formatBytes(release.size)}`;
        status.textContent = "正在下载更新…";
        let downloading = true;
        const timer = setInterval(async () => {
          try {
            const state = await api().update_progress();
            if (!downloading) return;
            progress.value = state.received;
            const percent = Math.floor(state.received * 100 / release.size);
            bytes.textContent = `${percent}% · ${formatBytes(state.received)} / ${formatBytes(release.size)}`;
            if (state.phase === "verifying") status.textContent = "正在校验并解包…";
          } catch {}
        }, 250);
        try {
          const result = await api().download_update();
          if (!result.ok) throw new Error(result.error);
          ready = true;
        } finally {
          downloading = false;
          clearInterval(timer);
        }
      }
      progress.value = release.size;
      bytes.textContent = `100% · ${formatBytes(release.size)} / ${formatBytes(release.size)}`;
      status.textContent = "正在安装，完成后将自动重启…";
      // Yield a frame so the installation status is visible before the native window closes.
      await new Promise((resolve) => setTimeout(resolve, 150));
      const result = await api().install_update();
      if (!result.ok) {
        ready = Boolean(result.retry_install);
        throw new Error(result.error);
      }
    } catch (error) {
      updating = false;
      status.textContent = error.message || "更新失败，请重试。";
      update.textContent = "重试";
      update.hidden = later.hidden = false;
      update.focus();
    }
  };
  updatePromptPending = true;
  presentUpdatePrompt();
}

function formatBytes(n) {
  n = Math.max(0, Number(n) || 0);
  if (n < 1024) return n + " B";
  if (n < 1024 * 1024) return (n / 1024).toFixed(1) + " KB";
  if (n < 1024 * 1024 * 1024) return (n / (1024 * 1024)).toFixed(1) + " MB";
  return (n / (1024 * 1024 * 1024)).toFixed(1) + " GB";
}

async function refreshItems() {
  items = await api().list_items();
  renderSteamGames();
  const ul = $("itemList");
  const focusedId = ul.contains(document.activeElement) ? document.activeElement.dataset.itemId : null;
  ul.innerHTML = "";
  items.forEach((it) => {
    const li = document.createElement("li");
    li.className = "item";
    const name = it.display_name || it.name;
    const size = it.size_text || formatBytes(it.size_bytes);
    const detail = !it.available ? "找不到存档文件夹" : it.paused ? `已暂停 · ${size}` : `备份 ${size}`;
    const state = !it.available ? "missing" : it.paused ? "paused" : "watching";
    const summaryIcon = it.summary_supported ? `
      <svg class="item-summary-icon" viewBox="0 0 16 16" role="img" aria-label="支持存档摘要">
        <title>支持存档摘要</title>
        <path d="M4 1.75h5l3 3v9.5H4z M9 1.75v3h3 M6 7h4 M6 9.5h4 M6 12h3" />
      </svg>` : "";
    const button = gameCard(name, it.icon, detail, summaryIcon, state);
    button.dataset.itemId = it.id;
    button.title = [name, name !== it.name ? it.name : "", it.path].filter(Boolean).join("\n");
    if (it.id === selectedId) button.setAttribute("aria-current", "true");
    button.onclick = () => selectItem(it.id);
    li.append(button);
    li.oncontextmenu = (e) => {
      e.preventDefault();
      showMenu(e.clientX, e.clientY, [
        { label: "打开存档文件夹", run: async () => {
          const r = await api().open_item_folder(it.id);
          if (!r.ok) await askOk(r.error);
        } },
        { label: "改名字", run: () => renameItem(it.id, name) },
        { label: it.paused ? "继续自动备份" : "暂停自动备份", run: async () => {
          const r = await api().pause_item(it.id, !it.paused);
          if (!r.ok) return askOk(r.error);
          await refreshItems();
          await loadGraph();
        } },
        { label: "生成游戏总结", run: () => showRecap(it.id, name) },
        { label: "删除", run: () => removeItem(it.id, name) },
      ]);
    };
    ul.appendChild(li);
    if (it.id === focusedId) button.focus({preventScroll: true});
  });
  const totalEl = $("sideTotal");
  if (totalEl) {
    const total = items.reduce((s, it) => s + (Number(it.size_bytes) || 0), 0);
    totalEl.hidden = items.length === 0;
    totalEl.replaceChildren();
    if (items.length) {
      const label = document.createElement("span");
      label.textContent = `${items.length} 个游戏 · 总占用`;
      const value = document.createElement("strong");
      value.textContent = formatBytes(total);
      totalEl.append(label, value);
    }
  }
  if (!selectedId && items[0]) selectItem(items[0].id);
  else if (items.length === 0) {
    selectedId = null;
    resetWorkspace("从左侧选择 Steam 游戏，或手动添加。选好存档文件夹后即开始备份。", true);
  }
}

async function selectItem(id) {
  if (selectedId !== id) {
    summarySlotIndex = null;
    showGraph = false;
    historyLimit = 12;
    $("showAllHistory").checked = false;
    resetWorkspace("正在读取备份历史…");
  }
  selectedId = id;
  selectedNode = null;
  livePreview = false;
  await refreshItems();
  await loadGraph();
}

function resetWorkspace(message, canAdd = false) {
  graphData = null;
  hideSaveSummary();
  setSaveTabsAvailable();
  $("graphPane").hidden = true;
  $("graphWrap").hidden = true;
  $("workspaceHeader").hidden = true;
  $("recentHistory").hidden = true;
  $("workspaceStatus").textContent = message;
  $("btnAddBig").hidden = !canAdd;
  $("empty").hidden = false;
}

async function loadGraph() {
  if (!selectedId) return;
  const itemId = selectedId;
  const request = ++graphLoadId;
  let g;
  try {
    g = await api().graph(itemId, showGraph && hideAuto);
  } catch {
    g = {ok: false, error: "暂时无法读取备份历史。"};
  }
  if (request !== graphLoadId || itemId !== selectedId) return;
  if (!g.ok || !g.current_id) {
    resetWorkspace(g.error || "这个游戏还没有可浏览的备份。");
    return;
  }
  const expandedProgressNodes = hideAuto && graphData?.boss_indexing && !g.boss_indexing
    && graphData.nodes.length !== g.nodes.length;
  graphData = g;
  if (selectedNode) {
    const node = g.nodes.find((n) => n.id === selectedNode.id);
    selectedNode = node || (showGraph && hideAuto ? selectedNode : null);
  }
  $("empty").hidden = true;
  setSaveTabsAvailable(g);
  renderWorkspace();
  if (showGraph && (lastFitItem !== selectedId || expandedProgressNodes)) {
    lastFitItem = selectedId;
    fitView();
  }
}

function currentPreview(g) {
  return selectedNode || g.nodes.find((node) => node.id === g.current_id);
}

function renderWorkspace() {
  const g = graphData;
  if (!g) return;
  const viewingLive = livePreview && !selectedNode && !showGraph;
  const node = viewingLive ? null : currentPreview(g);
  const history = node && node.id !== g.current_id;
  $("workspaceHeader").hidden = false;
  $("workspaceTitle").textContent = items.find((it) => it.id === selectedId)?.display_name || g.item_name;
  const badge = $("workspaceBadge");
  const stateKind = viewingLive ? "live" : node ? (history ? "history" : "current") : "";
  badge.hidden = !stateKind;
  badge.dataset.kind = stateKind;
  badge.textContent = viewingLive ? "游戏当前存档" : history ? "历史备份" : "当前备份";
  $("workspaceTime").textContent = !viewingLive && node ? formatTime(node.time) : "";
  $("btnRestoreSnapshot").hidden = !history;
  $("liveSummaryControls").hidden = showGraph || !g.summary_supported;
  $("btnShowGraph").textContent = showGraph ? (g.summary_supported ? "返回游戏进度" : "返回存档历史") : "查看分支树";
  $("btnShowGraph").setAttribute("aria-expanded", String(showGraph));
  $("graphPane").hidden = $("graphWrap").hidden = $("btnFit").hidden = !showGraph;
  $("recentHistory").hidden = showGraph;
  if (showGraph) {
    hideSaveSummary();
    renderGraph(g);
  } else {
    renderHistory(g, node);
    loadSaveSummary(g);
  }
}

function relativeTime(t) {
  if (!t) return "";
  const sec = Math.max(0, Date.now() / 1000 - t);
  if (sec < 60) return "刚刚";
  if (sec < 3600) return `${Math.floor(sec / 60)} 分钟前`;
  if (sec < 86400) return `${Math.floor(sec / 3600)} 小时前`;
  if (sec < 86400 * 30) return `${Math.floor(sec / 86400)} 天前`;
  return "";
}

function historyTitle(node, g) {
  const progress = node.progress_milestones?.find(({text}) => text)?.text;
  return node.note || node.tags?.[0] || formatEventMilestone(node, g.support_layout?.branch_labels) ||
    (node.boss_milestone && formatBossMilestone(node.boss_milestone, new Set())) || progress ||
    (!node.parents?.length ? "首次备份" : node.auto ? "自动备份" : shortMsg(node.message) || "手动保存");
}

function renderHistory(g, preview) {
  const list = $("historyList");
  const focused = list.contains(document.activeElement) ? document.activeElement.dataset.nodeId : null;
  const all = !g.summary_supported || $("showAllHistory").checked;
  const nodes = g.nodes.filter((node) => all || node.id === g.current_id || node.id === preview?.id ||
    !node.auto || !node.parents?.length || node.note || node.tags?.length ||
    node.event_phase || node.boss_milestone || node.progress_milestones?.length);
  nodes.sort((a, b) => Number(b.id === g.current_id) - Number(a.id === g.current_id) || b.time - a.time);
  const rows = nodes.slice(0, historyLimit);
  if (preview && !rows.some((node) => node.id === preview.id)) rows.push(preview);
  $("historyHeading").textContent = g.summary_supported ? "近期存档" : "存档历史";
  $("historyFilter").hidden = !g.summary_supported;
  $("btnMoreHistory").hidden = nodes.length <= historyLimit;
  $("historyStatus").hidden = Boolean(rows.length);
  $("historyStatus").textContent = rows.length ? "" : "还没有可浏览的备份。";
  list.replaceChildren(...rows.map((node) => {
    const li = document.createElement("li");
    const button = document.createElement("button");
    const title = document.createElement("strong");
    const time = document.createElement("time");
    button.type = "button";
    button.className = "history-row";
    button.dataset.nodeId = node.id;
    if (node.id === preview?.id) button.setAttribute("aria-current", "true");
    const isCurrent = node.id === g.current_id;
    const milestone = Boolean(node.note || node.tags?.length || node.event_phase || node.boss_milestone ||
      node.progress_milestones?.length);
    const kind = isCurrent ? "current" : milestone ? "milestone" : node.auto ? "auto" : "manual";
    button.dataset.kind = kind;
    title.textContent = historyTitle(node, g);
    time.textContent = formatTime(node.time);
    if (node.time) time.dateTime = new Date(node.time * 1000).toISOString();
    const meta = document.createElement("span");
    meta.className = "history-meta";
    const rel = relativeTime(node.time);
    if (rel) {
      const relEl = document.createElement("span");
      relEl.className = "history-rel";
      relEl.textContent = rel;
      meta.append(relEl);
    }
    const tag = {current: "当前", milestone: "里程碑", auto: "自动备份", manual: "手动"}[kind];
    const chip = document.createElement("span");
    chip.className = "history-chip";
    chip.textContent = tag;
    meta.append(chip);
    const dot = document.createElement("span");
    dot.className = "history-dot";
    dot.setAttribute("aria-hidden", "true");
    button.append(dot, title, meta, time);
    button.onclick = () => {
      livePreview = false;
      selectedNode = node.id === g.current_id ? null : node;
      $("saveSummary").scrollTop = 0;
      renderWorkspace();
    };
    li.append(button);
    return li;
  }));
  if (focused) {
    Array.from(list.querySelectorAll("button")).find((button) => button.dataset.nodeId === focused)
      ?.focus({preventScroll: true});
  }
}

const saveTabs = Array.from($("saveSummaryTabs").querySelectorAll('[role="tab"]'));

function supportText(group, key, fallback) {
  const text = group?.[key];
  return typeof text === "string" && text.trim() ? text : fallback;
}

function activateSaveTab(tabId) {
  if ($("saveSummaryTabs").hidden || $(tabId).hidden) tabId = "tabSaveOverview";
  const changed = $(tabId).getAttribute("aria-selected") !== "true";
  for (const tab of saveTabs) {
    const active = tab.id === tabId;
    tab.setAttribute("aria-selected", String(active));
    tab.tabIndex = active ? 0 : -1;
    $(tab.getAttribute("aria-controls")).hidden = !active;
  }
  if (changed) $("saveSummary").scrollTop = 0;
  if (changed && tabId === "tabRegionRoute") revealRegionRouteSelection();
}

function setSaveTabsAvailable(graph = {}, layout = graph.support_layout) {
  const tabs = layout?.tabs;
  const legacy = Boolean(graph.current_id && graph.boss_progress_supported);
  const boss = Boolean(graph.current_id && (legacy || supportText(tabs, "boss", "")));
  const achievements = Boolean(graph.current_id &&
    ((graph.achievement_progress_supported ?? legacy) || supportText(tabs, "achievements", "")));
  const exploration = graph.current_id && supportText(tabs, "exploration", "");
  const quests = graph.current_id && supportText(tabs, "quests", "");
  const route = graph.current_id && supportText(tabs, "route", "");
  const inventory = graph.current_id && supportText(tabs, "inventory", "");
  const character = graph.current_id && supportText(tabs, "character", "");
  const onimushaProgress = graph.current_id && supportText(tabs, "onimushaProgress", "");
  $("saveSummaryTabs").hidden = !boss && !achievements && !exploration && !quests && !route && !inventory && !character && !onimushaProgress;
  $("btnBossProgress").hidden = $("tabBossProgress").hidden = !boss;
  $("tabExploration").hidden = !exploration;
  $("tabNpcQuests").hidden = !quests;
  $("tabRegionRoute").hidden = !route;
  $("tabAchievements").hidden = !achievements;
  $("tabSaveInventory").hidden = !inventory;
  $("tabSaveCharacter").hidden = !character;
  $("tabOnimushaProgress").hidden = !onimushaProgress;
  $("tabSaveOverview").textContent = supportText(tabs, "overview", "概览");
  $("btnBossProgress").textContent = $("tabBossProgress").textContent = supportText(tabs, "boss", "Boss 进度");
  if (exploration) $("tabExploration").textContent = exploration;
  if (quests) $("tabNpcQuests").textContent = quests;
  if (route) $("tabRegionRoute").textContent = route;
  if (inventory) $("tabSaveInventory").textContent = inventory;
  if (character) $("tabSaveCharacter").textContent = character;
  if (onimushaProgress) $("tabOnimushaProgress").textContent = onimushaProgress;
  $("tabAchievements").textContent = supportText(tabs, "achievements", "成就");
  $("saveSummary").setAttribute("aria-label", supportText(layout?.labels, "heading", "游戏进度"));
  activateSaveTab(saveTabs.find((tab) => tab.getAttribute("aria-selected") === "true")?.id || "tabSaveOverview");
}

function achievementStar(label) {
  const title = escapeHtml(label);
  return `<span class="achievement-star" role="img" aria-label="成就：${title}" title="${title}">
    <svg viewBox="0 0 16 16" aria-hidden="true"><path d="m8 1 2.12 4.31 4.76.69-3.44 3.35.81 4.74L8 11.85l-4.25 2.24.81-4.74L1.12 6l4.76-.69z"/></svg>
  </span>`;
}

function renderBossProgress(bosses, unlockedCount, history = []) {
  const labels = summaryLayout?.labels;
  const order = supportText(labels, "bossOrder", "剧情顺序");
  const complete = supportText(labels, "bossCompleted", "已解锁");
  const pending = supportText(labels, "bossPending", "未解锁");
  const unknown = bosses.filter(({unlocked}) => unlocked === null).length;
  $("bossProgressStatus").textContent = bosses.length
    ? `${order} · ${supportText(labels, "bossCompleted", "再战已解锁")} ${unlockedCount}/${bosses.length}${unknown ? ` · ${unknown} 项未确认` : ""}`
    : supportText(labels, "bossUnavailable", "这份存档没有可读取的 Boss 进度。");
  const summary = $("bossProgressSummary");
  if (summary) {
    summary.hidden = !bosses.length;
    const pct = bosses.length ? Math.round((unlockedCount / bosses.length) * 100) : 0;
    summary.innerHTML = `<div class="boss-count"><strong>${unlockedCount}</strong><span>/ ${bosses.length}</span></div>
      <div class="boss-count-label">${escapeHtml(supportText(labels, "bossCompleted", "已击败"))} · ${pct}%${unknown ? ` · ${unknown} 项未确认` : ""}</div>
      <div class="boss-bar" role="progressbar" aria-valuemin="0" aria-valuemax="${bosses.length}" aria-valuenow="${unlockedCount}"><span style="width:${pct}%"></span></div>`;
  }
  $("bossProgressRetry").hidden = true;
  $("bossProgressList").setAttribute("aria-label", `${$("tabBossProgress").textContent} · ${order}`);
  $("bossProgressList").innerHTML = bosses.map(({name, display_name, unlocked, group, detail, achievement, location}, index) => `
    ${group && group !== bosses[index - 1]?.group
        ? `<li class="boss-timeline-group">${escapeHtml(group)}</li>` : ""}
    <li class="boss-timeline-event"${unlocked ? " data-unlocked" : ""}>
      <div><strong>${escapeHtml(location ? name : display_name || name)}${achievement ? achievementStar(`击败${display_name || name}`) : ""}</strong>
        ${location ? `<small class="boss-timeline-location">${escapeHtml(location)}</small>` : ""}</div>
      <span class="boss-timeline-state${detail ? " boss-timeline-detail" : ""}${unlocked ? " is-done" : unlocked === null ? " is-unknown" : ""}">${escapeHtml(detail || (unlocked === null ? "未确认" : unlocked ? complete : pending))}</span>
    </li>`).join("");
  $("bossHistory").hidden = !history.length;
  $("bossHistory").open = false;
  const victories = history.filter(({unlocked}) => unlocked === true);
  $("bossHistoryHeading").textContent = `历周目击败记录（${victories.length}/${history.length}）`;
  $("bossHistoryNames").textContent = victories.map(({name}) => name).join("、") || "暂无可确认记录。";
}

function renderBossDeathTimeline(timeline) {
  $("bossDeathTimeline").hidden = !timeline;
  if (!timeline) return;
  $("bossDeathTimelineHeading").textContent = `死亡区间（合计 ${timeline.total.toLocaleString()} 次）`;
  $("bossDeathTimelineBody").innerHTML = `
    <p class="save-summary-meta">${timeline.current ? "截至所选存档，涵盖各周目。" : "所选存档的死亡次数未知，统计截至末份可读备份。"}
      同一份备份首次确认多个胜利时，合为一个进度点。</p>
    <table aria-label="相邻进度点之间的死亡次数">
      <thead><tr><th scope="col">起点</th><th scope="col">终点</th><th scope="col">死亡次数</th></tr></thead>
      <tbody>${timeline.intervals.map(({start, end, count}) => `<tr><td>${escapeHtml(start)}</td>
        <td>${escapeHtml(end)}</td><td>${count.toLocaleString()} 次</td></tr>`).join("")}</tbody>
    </table>`;
}

function renderBossSlot(slot, selectedJourney) {
  const journeys = slot.boss_journeys || [];
  const current = slot.facts?.当前周目;
  const chooser = $("bossJourney");
  const scope = JSON.stringify([...JSON.parse(summaryKey || "[]").slice(0, 2), slot.index, slot.label]);
  const prior = selectedJourney ?? (chooser.dataset.scope === scope ? chooser.value : current);
  chooser.dataset.scope = scope;
  const choices = journeys.map(({journey}) => new Option(`第 ${journey} 周目`, journey));
  if (journeys.length && !current) choices.unshift(new Option("所选存档 · 周目未知", ""));
  chooser.replaceChildren(...choices);
  chooser.value = String(prior ?? "");
  if (chooser.selectedIndex < 0 && choices.length) chooser.selectedIndex = 0;
  $("bossJourneyLabel").hidden = !choices.length;
  const journey = journeys.find((row) => String(row.journey) === chooser.value);
  const hint = $("bossJourneyHint");
  hint.hidden = !Array.isArray(slot.boss_journeys) || !graphData?.boss_indexing;
  hint.textContent = "正在读取历史备份，周目和死亡区间会自动补齐。";
  const bosses = journey?.bosses || slot.boss_progress || [];
  renderBossDeathTimeline(slot.boss_death_timeline);
  renderBossProgress(bosses, bosses.filter((boss) => boss.unlocked).length, slot.boss_history);
}

function renderAchievements(achievements) {
  summaryAchievements = achievements;
  const labels = summaryLayout?.labels;
  const unlocked = achievements.filter((entry) => entry.unlocked).length;
  const unknown = achievements.filter((entry) => entry.unlocked === null).length;
  const readable = unknown < achievements.length;
  $("achievementStatus").textContent = readable
    ? `${supportText(labels, "achievementScope", "本地成就")} · 已解锁 ${unlocked}/${achievements.length}${unknown ? ` · ${unknown} 项未读取` : ""}`
    : supportText(labels, "achievementUnavailable", "这份存档没有可读取的成就进度。");
  $("achievementRetry").hidden = true;
  $("achievementFilters").hidden = !readable;
  $("achievementList").innerHTML = achievements.map(renderAchievementRow).join("");
  updateAchievementOverview();
  applyAchievementFilter();
}

function updateAchievementOverview() {
  const box = $("achievementOverview");
  const known = summaryAchievements.filter((entry) => entry.unlocked !== null);
  if (!known.length) {
    box.hidden = true;
    box.replaceChildren();
    return;
  }
  const done = known.filter((entry) => entry.unlocked).length;
  const percent = Math.round(done / known.length * 100);
  box.hidden = false;
  box.innerHTML = `
    <div class="achievement-ring" style="--p:${percent}" aria-hidden="true"><b>${percent}%</b></div>
    <div class="achievement-overview-text">
      <span class="achievement-overview-label">成就完成度</span>
      <strong class="achievement-overview-count"><span>${done}</span> / ${summaryAchievements.length}</strong>
      <span class="achievement-overview-sub">还差 ${known.length - done} 项${known.length < summaryAchievements.length ? ` · ${summaryAchievements.length - known.length} 项未读取` : ""}</span>
    </div>`;
}

function renderAchievementRow({name, description, target, value, unlocked, unlocked_at}) {
  const status = unlocked ? "已解锁" : unlocked === null ? "状态未读取" : value === null ? "无进度记录" :
    target === 1 ? "未解锁" : `${value}/${target}`;
  const bar = value === null
    ? '<span class="achievement-track" aria-hidden="true"></span>'
    : `<progress class="achievement-track" aria-label="${escapeHtml(name)}" value="${value}" max="${target}"></progress>`;
  return `
    <li class="achievement-row" data-completion="${unlocked === null ? "unknown" : unlocked ? "complete" : "incomplete"}">
      <span class="achievement-medal" aria-hidden="true">${unlocked ? "✓" : unlocked === null ? "?" : "★"}</span>
      <div class="achievement-body">
        <div class="achievement-title"><strong>${escapeHtml(name)}</strong><span>${status}</span></div>
        <p>${escapeHtml(description)}</p>
        ${unlocked_at && !description.includes(unlocked_at) ? `<p class="achievement-time">解锁于 ${escapeHtml(unlocked_at)}</p>` : ""}
        ${bar}
      </div>
    </li>`;
}

function applyAchievementFilter() {
  if (summaryCollections.length) {
    renderAchievementCollections(summaryCollections);
    return;
  }
  const filters = $("achievementFilters");
  const filter = filters.hidden ? "all" : filters.querySelector("input:checked").value;
  let visible = 0;
  for (const row of $("achievementList").children) {
    row.hidden = filter !== "all" && row.dataset.completion !== filter;
    if (!row.hidden) visible++;
  }
  const empty = $("achievementEmpty");
  empty.hidden = filter === "all" || visible > 0;
  empty.textContent = empty.hidden ? "" : filter === "complete" ? "没有已完成的成就。" : "没有未完成的成就。";
}

function renderAchievementCollections(collections = []) {
  summaryCollections = collections;
  const layout = $("achievementLayout");
  const navigation = $("achievementCategories");
  const sidebar = $("achievementNavigation");
  const checklist = $("collectionList");
  const account = $("achievementAccount");
  const filters = $("achievementFilters");
  const split = collections.length > 0;
  updateAchievementOverview();
  layout.classList.toggle("collection-split", split);
  sidebar.hidden = !split;
  account.hidden = split;
  if (!split) {
    if (filters.parentElement !== account) account.insertBefore(filters, $("achievementResults"));
    checklist.hidden = true;
    return;
  }

  if (filters.parentElement !== sidebar) sidebar.prepend(filters);
  filters.hidden = false;
  const filter = filters.querySelector("input:checked").value;
  const matched = new Set();
  const categories = collections.map((collection) => {
    const steam = summaryAchievements.find((entry) =>
      (collection.achievement_id && entry.id === collection.achievement_id) || entry.name === collection.name);
    if (steam) matched.add(steam);
    return {...collection, id: steam?.id || collection.achievement_id, steam,
      badge: collection.value === null ? "未确认" : "",
      unlocked: steam?.unlocked ?? (collection.steam_only_unlock ? null : collection.value >= collection.target)};
  });
  categories.push(...summaryAchievements.filter((entry) => !matched.has(entry))
    .map((entry) => ({id: entry.id, name: entry.name, unlocked: entry.unlocked,
      steam: entry, badge: entry.unlocked ? "已完成" : entry.unlocked === null ? "未读取" : ""})));
  const visible = categories.filter(({unlocked}) =>
    filter === "all" || unlocked === (filter === "complete"));
  $("achievementNavigationEmpty").hidden = visible.length > 0;
  checklist.hidden = !visible.length;
  if (!visible.length) {
    navigation.replaceChildren();
    return;
  }
  renderCollectionNavigation(navigation, visible, checklist.id, (category) => {
    checklist.classList.toggle("is-character-collection", Boolean(category.items));
    if (!category.items) {
      checklist.innerHTML = `<ul>${renderAchievementRow(category.steam)}</ul>`;
      return;
    }
    const ownership = checklist.querySelector("input:checked")?.value ?? "all";
    const journey = category.completion_journey
      ? `最早第 ${category.completion_journey} 周目收齐。 `
      : "";
    const steam = category.steam;
    const status = steam?.unlocked === true ? "Steam 已解锁" :
      steam?.unlocked === false ? "Steam 未解锁" : steam || category.steam_only_unlock ? "Steam 解锁状态未读取" : "";
    const date = steam?.unlocked_at ? ` · ${escapeHtml(steam.unlocked_at)}` : "";
    const storage = category.value === null ? "这份存档的道具持有情况未确认。" :
      supportText(summaryLayout?.labels, "achievementStorage", "按背包和无底箱统计。");
    checklist.innerHTML = `<h2 id="collectionHeading">${escapeHtml(category.name)}</h2>
      ${steam?.description ? `<p class="save-summary-meta">${escapeHtml(steam.description)}</p>` : ""}
      <p class="save-summary-meta">${journey}${escapeHtml(storage)}</p>
      ${status ? `<p class="save-summary-meta">${status}${date}</p>` : ""}
      ${renderCollectionChecklist(category, "achievement-collection-filter", ownership)}`;
    applyCollectionFilter(checklist);
  });
}

function switchExplorationView() {
  const views = $("explorationViews");
  const view = summaryLayout?.labels?.explorationView === "bonfires" ? "bonfires" :
    views.hidden ? "items" : views.querySelector("input:checked").value;
  $("explorationLayout").hidden = view !== "items" || $("explorationLayout").dataset.available !== "true";
  $("explorationStatus").hidden = view !== "items";
  $("explorationVisited").hidden = view !== "areas";
  $("explorationBonfires").hidden = view !== "bonfires";
}

function renderExploration(areas, world) {
  const pickedUp = areas?.reduce((total, area) => total + area.value, 0);
  const locations = areas?.reduce((total, area) => total + area.target, 0);
  $("explorationStatus").textContent = locations
    ? `${supportText(summaryLayout?.labels, "explorationScope", "本周目")} · 已拾取 ${pickedUp}/${locations} 处`
    : "这份存档没有可读取的探索收集进度。";
  $("explorationRetry").hidden = true;
  $("explorationLayout").dataset.available = String(Boolean(locations));
  $("explorationViews").hidden = !world || summaryLayout?.labels?.explorationView === "bonfires";
  const visited = world?.areas;
  $("explorationVisited").innerHTML = visited ? `<p class="save-summary-meta">已记录 ${visited.length} 个子区域</p>
    <ol class="visited-area-list">${visited.map(({name}) => `<li>${escapeHtml(name)}</li>`).join("")}</ol>`
    : '<p class="save-summary-meta">这份存档没有可读取的到访记录。</p>';
  const bonfires = world?.bonfires;
  const fireOrder = (fire) => fire.discovered === true ? 0 : fire.discovered === false ? 1 : 2;
  const fireRows = [...(bonfires || [])].sort((a, b) => fireOrder(a) - fireOrder(b)).map((fire) => {
    const progress = [
      fire.discovered === true ? "已点燃" : fire.discovered === false ? "未点燃" : null,
      fire.warp_unlocked === true ? "已解锁传送点" : fire.warp_unlocked === false ? "传送点未解锁" : null,
      fire.discovered === true && Number.isFinite(fire.kindling) ? `注火 ${fire.kindling} 级` : null,
      Number.isFinite(fire.intensity) ? `热度 ${fire.intensity}` : null,
      fire.ascetics > 0 ? `添火 ${fire.ascetics} 次` : null,
      fire.id != null && world?.last_rested?.id === fire.id ? "上次休息" : null,
    ].filter(Boolean).join(" · ");
    const name = fire.area ? `${fire.area} · ${fire.name}` : fire.name;
    return [name, progress || "状态未确认"];
  });
  const warp = world?.warp_available;
  $("explorationBonfires").innerHTML = fireRows.length
    ? `<p class="save-summary-meta">已确认点燃 ${bonfires.filter((fire) => fire.discovered === true).length} 处${typeof warp === "boolean" ? ` · 当前位置传送菜单${warp ? "可用" : "不可用"}` : ""}</p>${renderCharacterRows(fireRows)}`
    : '<p class="save-summary-meta">这份存档没有可读取的篝火记录。</p>';
  switchExplorationView();
  if (!locations) return;

  const regions = $("explorationAreas");
  const checklist = $("explorationItems");
  renderCollectionNavigation(regions, areas, checklist.id, (area) => {
    const filter = checklist.querySelector("input:checked")?.value ?? "all";
    checklist.innerHTML = `<h2 id="explorationAreaHeading">${escapeHtml(area.name)}</h2>
      ${renderCollectionChecklist(area, "exploration-filter", filter, true)}`;
    applyCollectionFilter(checklist);
  });
}

function renderNpcQuests(slot) {
  const quests = slot.npc_quests;
  const routes = slot.npc_quest_routes || [];
  const dialogueScope = supportText(summaryLayout?.labels, "npcDialogueScope", "");
  const questScope = supportText(summaryLayout?.labels, "npcScope", dialogueScope ? "" : "本周目已确认状态");
  const statusCount = questScope && quests?.length ? ` · ${questScope} ${quests.filter(({status}) => status).length} 位` : "";
  const dialogueCount = dialogueScope && quests?.length ? ` · ${dialogueScope} ${quests.filter(({dialogue}) => dialogue).length} 位` : "";
  $("npcQuestStatus").textContent = quests?.length
    ? `${quests[0].kaathe_order === undefined ? "" : "按推荐相遇顺序 · "}共 ${quests.length} 位 NPC${statusCount}${dialogueCount}`
    : "这份存档没有可读取的 NPC 支线进度。";
  $("npcQuestRetry").hidden = true;
  $("npcQuestGuide").hidden = !routes.length || !quests?.length;
  $("npcQuestLayout").hidden = !quests?.length;
  if (!quests?.length) return;

  const details = $("npcQuestDetails");
  const list = $("npcQuestList");
  const search = $("npcQuestSearch");
  const searchLabel = quests.some(({guide_locations}) => guide_locations?.length) ? "搜索 NPC 名字或区域" : "搜索 NPC 名字";
  search.placeholder = searchLabel;
  search.setAttribute("aria-label", searchLabel);
  const empty = $("npcQuestSearchEmpty");
  const track = $("npcQuestTrack");
  const tracks = new Set(routes.map(({track}) => track));
  const options = [["sif", "优先希夫特殊开场"], ["kaathe", "优先卡斯与吸魂鬼誓约"]]
    .filter(([value]) => tracks.has(value))
    .map(([value, label]) => new Option(label, value));
  track.replaceChildren(...options);
  track.parentElement.hidden = options.length < 2;
  const preferred = localStorage.getItem("gb-npc-track");
  if (options.some(({value}) => value === preferred)) track.value = preferred;
  const routeGuide = supportText(summaryLayout?.labels, "npcGuide", "现在优先做");
  $("npcQuestPriorityHeading").textContent = routeGuide;
  const key = "gb-npc-steps:" + JSON.stringify([
    ...JSON.parse(summaryKey || "[]").slice(0, 2), slot.index, slot.facts?.角色 || slot.name, slot.facts?.当前周目,
  ]);
  const checked = new Set(JSON.parse(localStorage.getItem(key) || "[]"));
  const stepKey = (route, step) => route.id + "/" + step.id;
  const complete = (route, step) => step.done || checked.has(stepKey(route, step));

  const renderPriorities = () => {
    const next = routes.filter((route) => !route.blocked && (!route.track || route.track === track.value))
      .map((route) => ({route, step: route.steps.find((step) => step.priority > 0 && !step.missed && !complete(route, step))}))
      .filter(({step}) => step)
      .sort((a, b) => b.step.priority - a.step.priority)
      .slice(0, 3);
    const rows = next.map(({route, step}) => {
      const item = document.createElement("li");
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = route.names[0];
      button.onclick = () => {
        const quest = quests.find(({name}) => name === route.names[0]);
        const findEntry = () => [...list.querySelectorAll("button[data-key]")]
          .find(({dataset}) => dataset.key === (quest?.id || route.names[0]));
        if (search.value && !findEntry()) {
          search.value = "";
          renderList();
        }
        const entry = findEntry();
        entry?.click();
        entry?.focus();
      };
      item.className = step.risk ? "npc-priority is-risk" : "npc-priority";
      const text = document.createElement("span");
      text.className = "npc-priority-text";
      text.textContent = step.risk || step.text;
      item.append(button, text);
      return item;
    });
    $("npcQuestPriorities").replaceChildren(...rows);
    $("npcQuestGuide").hidden = !routes.length || (dialogueScope && !rows.length);
    $("npcQuestPriorityEmpty").hidden = rows.length > 0;
  };
  renderPriorities();

  const npcProgressLabel = (quest) => {
    const own = routes.filter(({names}) => names.includes(quest.name));
    const open = own.flatMap((route) => route.steps.filter((step) => !step.missed && !complete(route, step)).map((step) => ({route, step})));
    if (own.some(({blocked}) => blocked) || open.some(({step}) => step.past_deadline)) return "有风险";
    if (own.length && !open.length) return "已完成";
    if (own.length && own.some((route) => route.steps.some((step) => complete(route, step)))) return "进行中";
    return quest.dialogue ? "已对话" : "";
  };
  const entries = quests.map((quest) => ({
    ...quest,
    display_name: quest.dlc ? `${quest.name} (DLC)` : quest.name,
    badge: quest.supported === false ? "暂不支持" : quest.guide_only || quest.status || (dialogueScope && quest.dialogue) ? "" : "未确认",
    highlight: npcProgressLabel(quest),
    subtitle: quest.current_location ? quest.location : "",
  }));
  const showDetails = ({name, display_name, description, status, location, current_location, badge, dialogue,
                        dialogue_url, dialogue_anchor, dialogue_reference, portrait_url, guide_locations, guide_only},
    target = details) => {
    const note = badge === "暂不支持" ? "暂未支持从存档读取该 NPC 的状态。"
      : "这份存档没有可以确认该 NPC 阶段的记录。";
    const guides = routes.filter(({names}) => names.includes(name));
    const archive = typeof dialogue_url === "string" &&
      dialogue_url.startsWith("https://leminerva.github.io/Dark-Souls-Documents/dialogue.html?");
    const wiki = typeof dialogue_reference === "string" && (
      /^https:\/\/(?:darksouls3\.wikidot\.com\/npc:[a-z0-9-]+#(?:dialogue|toc[0-9]+)|darksouls3\.wiki\.fextralife\.com\/[a-z0-9+_%'-]+#[a-z0-9_-]+)$/i.test(dialogue_reference) ||
      /^https:\/\/wiki\.biligame\.com\/eldenring\/[^/?#]+(?:#[^/?#]+)?$/.test(dialogue_reference));
    const reference = archive ? '<button type="button" class="npc-dialogue-open" aria-haspopup="dialog">查看台词</button>' :
      wiki ? `<a class="npc-dialogue-link" href="${escapeHtml(dialogue_reference)}" target="_blank" rel="noopener noreferrer">查看台词 ↗</a>` : "";
    const inDialog = target !== details;
    const headingId = inDialog ? "routeNpcHeading" : "npcQuestHeading";
    const close = inDialog ? '<form method="dialog"><button type="submit" autofocus>关闭</button></form>' : "";
    target.innerHTML = `<div class="npc-quest-title">
      <h2 id="${headingId}">${escapeHtml(display_name)}</h2>${reference}${close}</div>
      ${description ? `<p class="npc-quest-bio">${escapeHtml(description)}</p>` : ""}
      ${guide_only ? "" : `<dl class="save-summary-facts">
        <div><dt>${escapeHtml(supportText(summaryLayout?.labels, "npcStatus", dialogueScope ? "奖励记录" : "存档状态"))}</dt><dd>${escapeHtml(status || badge || "未确认")}</dd></div>
        ${current_location === undefined ? "" : `<div><dt>当前所在</dt><dd>${escapeHtml(current_location || "未确认")}</dd></div>`}
        ${location && !current_location ? `<div><dt>相关区域</dt><dd>${escapeHtml(location)}</dd></div>` : ""}
        ${dialogue === undefined ? "" : `<div><dt>对话记录</dt>
          <dd>${dialogue ? "已确认对话" : dialogue === null ? "暂不支持判断" : "没有可确认的记录"}
            ${dialogue ? `<small class="npc-dialogue-evidence">${escapeHtml(dialogue)}</small>` : ""}</dd></div>`}
      </dl>`}
      ${status || dialogueScope ? "" : `<p class="save-summary-meta">${note}</p>`}
      ${guide_locations?.length ? `<details class="npc-guide-locations" ${guides.length ? "" : "open"}>
        <summary>出现位置（${guide_locations.length}）</summary>
        <ul>${guide_locations.map(({area, name, detail}) => `<li>
          <button type="button" class="route-npc-link" data-guide-area="${escapeHtml(area)}">${escapeHtml(name)}</button>
          ${escapeHtml(detail)}</li>`).join("")}</ul></details>` : ""}
      ${guides.map((route) => `<section class="npc-guide-route">
        <h3>${escapeHtml(route.goal)}</h3>
        ${route.note ? `<p class="save-summary-meta">${escapeHtml(route.note)}</p>` : ""}
        ${route.blocked ? '<p class="npc-quest-blocked">存档显示这条推荐路线已中断。</p>' : ""}
        <ol class="npc-quest-steps">${route.steps.map((step, index) => {
          const done = complete(route, step);
          const state = step.done ? "存档确认" : done ? "已手动标记" : step.missed ? "窗口已过" : "手动标记";
          return `<li><label><input type="checkbox" data-route="${escapeHtml(route.id)}" data-step="${index}" ${done ? "checked" : ""}
            ${step.done || (step.missed && !done) ? "disabled" : ""}><span>${escapeHtml(step.text)}
            <small data-step-state>${state}</small></span></label>
            ${step.recorded && !step.done ? '<p class="npc-step-record">存档有对应事件记录，可核对这一步的其余操作。</p>' : ""}
            ${step.area_name ? `<button type="button" class="route-npc-link npc-step-area" data-guide-area="${escapeHtml(step.area)}">${escapeHtml(step.area_name)}</button>` : ""}
            ${step.risk ? `<p class="npc-step-risk">易错过 · ${escapeHtml(step.risk)}</p>` : ""}
            ${step.past_deadline ? `<p class="npc-step-risk" data-deadline ${done ? "hidden" : ""}>存档已击败${escapeHtml(step.past_deadline)}，请核对是否赶上这一步。</p>` : ""}</li>`;
        }).join("")}</ol></section>`).join("")}`;
    target.firstElementChild.prepend(createNpcPortrait(display_name, portrait_url));
    if (archive) target.querySelector(".npc-dialogue-open").onclick = () => showNpcDialogue(display_name, dialogue_url, dialogue_anchor);
    target.scrollTop = 0;
    target.onclick = (event) => {
      const area = event.target.closest("button[data-guide-area]");
      if (!area || !openRouteArea) return;
      if (inDialog) $("routeNpcPanel").close();
      activateSaveTab("tabRegionRoute");
      openRouteArea(area.dataset.guideArea);
    };
    target.onchange = (event) => {
      const input = event.target.closest("input[data-step]");
      const route = guides.find(({id}) => id === input?.dataset.route);
      const step = route?.steps[Number(input?.dataset.step)];
      if (!step) return;
      if (input.checked) checked.add(stepKey(route, step));
      else checked.delete(stepKey(route, step));
      if (checked.size) localStorage.setItem(key, JSON.stringify([...checked]));
      else localStorage.removeItem(key);
      const other = inDialog ? details : $("routeNpcDetails");
      const matching = [...other.querySelectorAll("input[data-step]")].find((candidate) =>
        candidate.dataset.route === route.id && candidate.dataset.step === input.dataset.step);
      for (const control of [input, matching].filter(Boolean)) {
        control.checked = input.checked;
        const row = control.closest("li");
        row.querySelector("[data-step-state]").textContent = input.checked ? "已手动标记" : "手动标记";
        const warning = row.querySelector("[data-deadline]");
        if (warning) warning.hidden = input.checked;
      }
      renderPriorities();
    };
  };
  const aliases = Object.entries(summaryRegionRoute?.npc_aliases || {});
  const renderList = () => {
    const query = search.value.trim().toLowerCase();
    const matches = entries.filter(({name, guide_locations}) => name.toLowerCase().includes(query) ||
      guide_locations?.some(({name: area}) => area.toLowerCase().includes(query)) ||
      aliases.some(([alias, canonical]) => canonical === name && alias.toLowerCase().includes(query)));
    empty.hidden = matches.length > 0;
    details.hidden = !matches.length;
    if (!matches.length) {
      list.replaceChildren();
      return;
    }
    const ordered = track.value === "kaathe" && entries[0].kaathe_order !== undefined
      ? matches.sort((a, b) => a.kaathe_order - b.kaathe_order)
      : matches;
    const listOrder = [...ordered.filter((entry) => !entry.dlc), ...ordered.filter((entry) => entry.dlc)];
    renderCollectionNavigation(list, listOrder, details.id, (entry) => showDetails(entry),
      ({display_name, portrait_url}) => createNpcPortrait(display_name, portrait_url, "lazy"));
  };
  search.oninput = () => {
    list.scrollTop = 0;
    renderList();
  };
  track.onchange = () => {
    localStorage.setItem("gb-npc-track", track.value);
    renderPriorities();
    renderList();
  };
  renderList();
  return (name) => {
    const entry = entries.find((quest) => quest.name === name);
    if (!entry) return;
    const panel = $("routeNpcPanel");
    showDetails(entry, $("routeNpcDetails"));
    if (!panel.open) panel.showModal();
    panel.scrollTop = 0;
  };
}

const npcPortraitArchives = new Map();

function createNpcPortrait(name, url, loading = "eager") {
  const archive = typeof url === "string" &&
    /^https:\/\/leminerva\.github\.io\/Dark-Souls-Documents\/icons\/dialogue([12])\/([a-z0-9_-]+)\.webp$/.exec(url);
  const direct = typeof url === "string" && (
    /^https:\/\/leminerva\.github\.io\/Dark-Souls-Documents\/icons\/dialogue3\/[a-z0-9_-]+\.webp$/.test(url) ||
    /^https:\/\/darksouls3\.wdfiles\.com\/local--files\/npc-image:[a-z0-9-]+\/[a-z0-9_.-]+\.(?:jpe?g|png|webp)$/i.test(url) ||
    ["https://static0.fextralifeimages.com/file/darksouls3/a/a3/Londor_pale_shade.png",
      "https://static0.fextralifeimages.com/file/darksouls3/7/75/Old_wolf_of_farron.png",
      "https://static0.fextralifeimages.com/file/darksouls3/d/d2/Filianore_npc.png"].includes(url) ||
    /^https:\/\/static0\.fextralifeimages\.com\/file\/eldenring\/(?:thumb\/)?[0-9a-f]\/[0-9a-f]{2}\/(?:[a-z0-9_%().+'-]+\/\d+px-)?[a-z0-9_%().+'-]+\.(?:jpe?g|png|webp)$/i.test(url) ||
    /^https:\/\/eldenring\.wiki\.gg\/images\/thumb\/[a-z0-9_%().+'-]+\/\d+px-[a-z0-9_%().+'-]+\.(?:jpe?g|png|webp)(?:\?[0-9a-f]+)?$/i.test(url));
  const portrait = document.createElement(archive || direct ? "button" : "span");
  portrait.className = "npc-quest-portrait";
  if (archive || direct) {
    portrait.type = "button";
    portrait.disabled = true;
    portrait.setAttribute("aria-label", `放大${name}的头像`);
    portrait.setAttribute("aria-haspopup", "dialog");
    const image = document.createElement("img");
    image.alt = "";
    image.loading = loading;
    image.addEventListener("load", () => {
      image.classList.add("loaded");
      portrait.disabled = false;
      portrait.title = "放大头像";
    }, {once: true});
    portrait.onclick = () => {
      $("npcPortraitHeading").textContent = name;
      $("npcPortraitImage").src = image.src;
      $("npcPortraitPanel").showModal();
    };
    portrait.append(image);
    if (direct) {
      image.referrerPolicy = "no-referrer";
      image.src = url;
    } else {
      const [, game, kind] = archive;
      if (!npcPortraitArchives.has(game)) {
        const cached = api().npc_portraits(game).catch(() => ({}));
        const download = cached.then(() => api().download_npc_archive(game)).catch(() => ({}));
        npcPortraitArchives.set(game, {cached, download});
      }
      const {cached, download} = npcPortraitArchives.get(game);
      cached.then(async (local) => {
        const source = local[kind] || (await download)[kind];
        if (portrait.isConnected && source) image.src = source;
      });
    }
  }
  return portrait;
}

let npcDialogueRequest = 0;

async function showNpcDialogue(name, url, anchor) {
  const panel = $("npcDialoguePanel");
  const lines = $("npcDialogueLines");
  const triggers = $("npcDialogueTriggers");
  $("npcDialogueHeading").textContent = name;
  const request = ++npcDialogueRequest;
  triggers.replaceChildren();
  lines.onscroll = null;
  lines.textContent = "正在读取台词…";
  lines.scrollTop = 0;
  panel.showModal();
  const result = await api().npc_dialogue(url).catch(() => null);
  if (request !== npcDialogueRequest || !panel.open) return;
  if (!result) {
    lines.textContent = "本地还没有这份台词，请联网后重试。";
    return;
  }
  let currentTrigger;
  let jumpTop;
  const selectTrigger = (button) => {
    if (button === currentTrigger) return;
    currentTrigger?.removeAttribute("aria-current");
    currentTrigger = button;
    button.setAttribute("aria-current", "location");
    button.scrollIntoView({block: "nearest"});
  };
  const jump = (row) => {
    lines.scrollTop += row.getBoundingClientRect().top - lines.getBoundingClientRect().top;
    jumpTop = lines.scrollTop;
  };
  const sections = [];
  let stage;
  let stageTrigger;
  lines.replaceChildren(...result.lines.map((line) => {
    const row = document.createElement(line.heading ? "h3" : "p");
    row.textContent = line.text;
    row.classList.toggle("npc-dialogue-unused", line.unused);
    const isStage = line.index === result.stage_index;
    if (isStage) {
      row.classList.add("npc-dialogue-stage");
      stage = row;
    }
    if (line.heading) {
      const item = document.createElement("li");
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = line.text;
      button.setAttribute("aria-controls", lines.id);
      button.onclick = () => {
        selectTrigger(button);
        jump(row);
      };
      if (isStage) {
        button.classList.add("npc-dialogue-stage");
        const badge = document.createElement("small");
        badge.textContent = {confirmed: "已确认对话", related: "相关对话"}[anchor] || "存档阶段";
        button.append(badge);
        stageTrigger = button;
      }
      item.append(button);
      sections.push({row, button, item});
    }
    return row;
  }));
  if (!sections.length) {
    const notice = document.createElement("li");
    notice.textContent = "档案未标注触发条件";
    triggers.append(notice);
  } else {
    triggers.replaceChildren(...sections.map(({item}) => item));
    selectTrigger(stageTrigger || sections[0].button);
    lines.onscroll = () => {
      if (lines.scrollTop === jumpTop) return;
      jumpTop = undefined;
      const top = lines.getBoundingClientRect().top;
      const scrollEnd = lines.scrollHeight - lines.clientHeight;
      const section = scrollEnd > 0 && lines.scrollTop >= scrollEnd - 1
        ? sections.at(-1)
        : sections.findLast(({row}) => row.getBoundingClientRect().top <= top + 1) || sections[0];
      selectTrigger(section.button);
    };
  }
  if (stage) jump(stage);
}

function renderCollectionNavigation(list, entries, controls, onSelect, renderLeading) {
  const selected = list.querySelector('[aria-pressed="true"]')?.dataset.key;
  const buttons = entries.map((entry) => {
    const {id, name, display_name = name, value, target, badge, highlight, subtitle} = entry;
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.key = id || name;
    button.setAttribute("aria-controls", controls);
    const meta = badge || (Number.isFinite(target) ? `${value}/${target}` : "");
    const marker = highlight ? `<span class="collection-highlight">${escapeHtml(highlight)}</span>` : "";
    button.innerHTML = `<span>${escapeHtml(display_name)}</span>${marker || meta
      ? `<span class="collection-count">${marker}${escapeHtml(meta)}</span>` : ""}
      ${subtitle ? `<span class="collection-subtitle">${escapeHtml(subtitle)}</span>` : ""}
      ${Number.isFinite(target) && target > 0 && Number.isFinite(value) ? `<span class="collection-meter${value >= target ? " is-full" : ""}" style="--p:${Math.min(100, Math.round(value / target * 100))}" aria-hidden="true"></span>` : ""}`;
    return button;
  });
  const select = (index) => {
    for (const [position, button] of buttons.entries()) {
      button.setAttribute("aria-pressed", String(position === index));
    }
    onSelect(entries[index]);
  };
  list.replaceChildren(...buttons.map((button, index) => {
    const row = document.createElement("li");
    if (renderLeading) row.append(renderLeading(entries[index]));
    row.append(button);
    button.onclick = () => select(index);
    return row;
  }));
  select(Math.max(0, buttons.findIndex((button) => button.dataset.key === selected)));
}

function itemDisplayName({name, dlc}) {
  return dlc ? `${name} (DLC)` : name;
}

function renderCollectionChecklist({name, value, target, items}, filterName, filter, exploration = false) {
  const owned = exploration ? "已拾取" : "已取得";
  const missing = exploration ? "未拾取" : "缺少";
  const missingFilter = exploration && items.some((item) => item.partial) ? "未收齐" : missing;
  const title = escapeHtml(name);
  return `
    ${value === null ? "" : `<div class="collection-summary"><strong>${value}<small>/${target}</small></strong><progress class="achievement-track" aria-label="${title}收集进度" value="${value}" max="${target}"></progress></div>`}
    <div class="collection-filter achievement-filters" role="radiogroup" aria-label="按${exploration ? "拾取" : "拥有"}状态筛选${title}道具">
      ${[["all", "全部"], ["missing", missingFilter], ["owned", owned]].map(([key, label]) =>
        `<label><input type="radio" name="${filterName}" value="${key}"${filter === key ? " checked" : ""}><span>${label}</span></label>`).join("")}
    </div>
    <div class="collection-table-scroll" role="region" aria-label="${title}${exploration ? "拾取列表" : "道具列表"}" tabindex="0">
    <table class="collection-items" aria-label="${title}道具清单">
      <thead><tr><th scope="col">${exploration ? "拾取点" : "道具"}</th>${exploration ? "" : '<th scope="col">最早可得</th>'}<th scope="col">状态</th></tr></thead>
      <tbody>${items.map((item) => `
        <tr data-ownership="${item.owned === null ? "unknown" : item.owned ? "owned" : "missing"}">
          <td>${escapeHtml(itemDisplayName(item))}${item.achievement ? achievementStar(item.achievement) : ""}
            ${item.acquisition?.hint ? `<small>获取 · ${escapeHtml(item.acquisition.hint)}</small>` : ""}
            ${item.journey_note ? `<small>${escapeHtml(item.journey_note)}</small>` : ""}</td>
          ${exploration ? "" : `<td>${item.earliest_journey ? `第 ${item.earliest_journey} 周目` : "—"}</td>`}
          <td><span class="own-badge">${item.owned === null ? "未确认" : item.owned ? owned : item.partial ? "部分拾取" : missing}</span></td>
        </tr>`).join("")}</tbody>
    </table>
    <p class="collection-empty save-summary-meta" role="status" hidden>没有符合筛选条件的道具。</p>
    </div>`;
}

function applyCollectionFilter(detail) {
  const filter = detail.querySelector("input:checked").value;
  let visible = false;
  for (const row of detail.querySelectorAll("tbody tr")) {
    row.hidden = filter !== "all" && row.dataset.ownership !== filter;
    visible ||= !row.hidden;
  }
  detail.querySelector("table").hidden = !visible;
  detail.querySelector(".collection-empty").hidden = visible;
}

for (const id of ["collectionList", "explorationItems"]) {
  $(id).addEventListener("change", () => applyCollectionFilter($(id)));
}

function hideSaveSummary() {
  $("saveSummary").hidden = true;
  setLiveRevision(null);
  $("btnRefreshLiveSummary").disabled = false;
  summaryKey = "";
  summaryLoadId++;
}

function showSaveSummaryMessage(message, retry = false) {
  $("btnExportGameState").disabled = true;
  summaryRegionRoute = null;
  openRouteArea = null;
  renderRegionRoute(null, {}, null, message);
  $("saveSummaryStatus").textContent = message;
  $("saveSummaryStatus").hidden = false;
  $("saveSummaryRetry").hidden = !retry;
  $("bossProgressStatus").textContent = message;
  $("bossProgressRetry").hidden = !retry;
  $("bossProgressList").replaceChildren();
  $("bossJourneyLabel").hidden = true;
  $("bossJourneyHint").hidden = true;
  $("bossDeathTimeline").hidden = true;
  $("bossHistory").hidden = true;
  renderExploration(null, null);
  $("explorationStatus").textContent = message;
  $("explorationRetry").hidden = !retry;
  $("explorationLayout").hidden = true;
  $("npcQuestStatus").textContent = message;
  $("npcQuestRetry").hidden = !retry;
  $("npcQuestLayout").hidden = true;
  $("npcQuestGuide").hidden = true;
  $("achievementStatus").textContent = message;
  summaryAchievements = [];
  renderAchievementCollections();
  $("achievementContext").hidden = true;
  $("achievementRetry").hidden = !retry;
  $("achievementFilters").hidden = true;
  $("achievementEmpty").hidden = true;
  $("achievementList").replaceChildren();
  $("saveSummarySlotLabel").hidden = true;
  $("saveSummaryBody").replaceChildren();
  renderSaveInventory(null, message);
  renderSaveCharacter({}, message);
  renderOnimushaProgress({}, message, retry);
}

function formatSummaryDelta(delta) {
  return delta > 0 ? "+" + delta.toLocaleString() : delta.toLocaleString();
}

function formatSummaryValue(value) {
  return typeof value === "number" ? value.toLocaleString() : value;
}

function renderCharacterRows(rows, cards = false) {
  return `<dl class="character-detail-list${cards ? " is-cards" : ""}">${rows.map(([name, detail]) =>
    `<div><dt>${escapeHtml(name)}</dt><dd>${escapeHtml(detail)}</dd></div>`).join("")}</dl>`;
}

function switchCharacterView() {
  const view = $("saveCharacterViews").querySelector("input:checked").value;
  for (const section of $("saveCharacterDetails").children) {
    section.hidden = section.id !== `character-${view}`;
  }
}

function renderSaveCharacter({loadout, covenants, gestures, spell_collection}, message = "这份存档没有可读取的角色详情。") {
  const status = $("saveCharacterStatus");
  const details = $("saveCharacterDetails");
  const available = Boolean(loadout?.equipment || loadout?.spells || covenants || gestures || spell_collection?.length);
  const equipmentOnly = summaryLayout?.labels?.characterView === "equipment";
  const views = $("saveCharacterViews");
  views.hidden = !available || equipmentOnly;
  if (equipmentOnly) views.querySelector('input[value="equipment"]').checked = true;
  status.hidden = available;
  status.textContent = available ? "" : message;
  if (!available) {
    details.replaceChildren();
    return;
  }
  const equipment = loadout?.equipment?.map((item) => [item.slot, [
    itemDisplayName(item) || "未装备",
    Number.isFinite(item.level) ? `等级 ${item.level}` : null,
    Number.isFinite(item.durability) ? `耐久 ${item.durability}` : null,
  ].filter(Boolean).join(" · ")]);
  const spells = loadout?.spells?.map((item) =>
    [item.slot, `${itemDisplayName(item)}${Number.isFinite(item.uses) ? ` · 施放次数 ${item.uses}` : ""}`]);
  const pledges = covenants?.map(({name, active, joined, offerings, rank}) => [name, [
    active ? "当前誓约" : joined === true ? "已开放加入" : joined === false ? "未开放加入" : "状态未确认",
    Number.isFinite(rank) && joined !== false ? `阶级 +${rank}` : null,
    Number.isFinite(offerings) && joined !== false ? `献祭 ${offerings}` : null,
  ].filter(Boolean).join(" · ")]);
  const gestureRows = gestures?.map(({name, unlocked}) => [name, unlocked ? "已学会" : "未学会"]);
  const gestureCount = gestures?.length ? `已解锁 ${gestures.filter(({unlocked}) => unlocked).length}/${gestures.length}` : "";
  details.innerHTML = [
    ["equipment", "装备", equipment, "未读取到当前装备。"],
    ["covenants", "誓约", pledges, "未读取到誓约数据。"],
    ["gestures", "动作", gestureRows, "未读取到肢体动作数据。", gestureCount],
  ].map(([id, title, rows, empty, count]) => `<section id="character-${id}" aria-label="${title}" hidden>
    ${count ? `<p class="save-summary-meta">${count}</p>` : ""}
    ${rows?.length ? renderCharacterRows(rows, true) : `<p class="save-summary-meta">${empty}</p>`}</section>`).join("");
  details.insertAdjacentHTML("beforeend", `<section id="character-spells" aria-label="法术" hidden>
    ${renderCharacterSpells(spell_collection, spells)}</section>`);
  switchCharacterView();
}

function renderOnimushaProgress({onimusha_progress: progress, goal}, message = "", retry = false) {
  const status = $("onimushaProgressStatus");
  const body = $("onimushaProgressBody");
  status.textContent = message;
  status.hidden = !message;
  $("onimushaProgressRetry").hidden = !retry;
  if (!progress) {
    body.replaceChildren();
    return;
  }
  const {mission, missions, dialogue, new_dialogue: newDialogue} = progress;
  const missionRows = (rows, name) => rows.length ? `<details class="save-summary-section">
    <summary>${name}（${rows.length}）</summary>
    <ul>${rows.map((row) => `<li><span>${escapeHtml(row.name)}</span>
      ${row.new ? '<span class="save-summary-number">新增完成</span>' : ""}</li>`).join("")}</ul>
    </details>` : "";
  const completed = (missions?.filter((row) => row.completed === true) || [])
    .sort((a, b) => Number(b.new) - Number(a.new));
  const newlyCompleted = completed.filter((row) => row.new).length;
  const dialogueGroups = (dialogue || []).map(({name, scenes}) =>
    ({name, scenes, added: scenes.filter((scene) => scene.new).length}))
    .sort((a, b) => b.added - a.added);
  const sceneCount = dialogueGroups.reduce((count, group) => count + group.scenes.length, 0);

  body.innerHTML = `
    <section aria-labelledby="oniMissionsHeading">
      <h2 id="oniMissionsHeading">任务清单</h2>
      ${mission ? `<div class="save-summary-goal-card">
        <p class="save-summary-meta">当前任务${mission.completed ? " · 已有完成记录" : ""}</p>
        <p class="save-summary-goal">${escapeHtml(mission.name)}</p>
        ${goal ? `<p class="save-summary-meta">${escapeHtml(goal)}</p>` : ""}
      </div>` : ""}
      ${missions ? `
        <p class="save-summary-meta">已记录完成 ${completed.length} 项${newlyCompleted ? ` · 较上一备份新增 ${newlyCompleted} 项` : ""}</p>
        ${missionRows(completed, "已完成")}
        ${missionRows(missions.filter((row) => row.completed === false), "暂无完成记录")}
      ` : '<p class="save-summary-meta">这份存档的任务完成状态未确认。</p>'}
    </section>
    <section aria-labelledby="oniDialogueHeading">
      <h2 id="oniDialogueHeading">对话进度</h2>
      ${dialogue ? `
        <p class="save-summary-meta">已记录 ${sceneCount} 个场景${newDialogue === null ? "" : ` · 较上一备份新增 ${newDialogue} 个`}</p>
        ${dialogueGroups.map(({name, scenes, added}) => `<details class="save-summary-section">
            <summary>${escapeHtml(name)}（${scenes.length}${added ? `，新增 ${added}` : ""}）</summary>
            <ul>${scenes.map((scene) => `<li><span title="${escapeHtml(scene.id || "")}">${escapeHtml(scene.name)}</span>
              ${scene.new ? '<span class="save-summary-number">新增</span>' : ""}</li>`).join("")}</ul>
          </details>`).join("")}
      ` : '<p class="save-summary-meta">这份存档的对话进度未确认。</p>'}
    </section>`;
}

function renderCharacterSpells(collection, memorized) {
  const total = collection?.reduce((sum, group) => sum + group.target, 0);
  const acquired = collection?.reduce((sum, group) => sum + group.value, 0);
  return `
    ${total ? `<p class="save-summary-meta">已获取 ${acquired}/${total} 种 · ${escapeHtml(supportText(summaryLayout?.labels, "spellStorage", "含背包与无底木箱中的法术"))}</p>`
      : '<p class="save-summary-meta">未读取到法术收集进度。</p>'}
    ${memorized?.length ? `<h2>已记忆法术</h2>${renderCharacterRows(memorized, true)}`
      : `<p class="save-summary-meta">${memorized ? "尚未记忆法术。" : "未读取到法术记忆栏。"}</p>`}
    ${(collection || []).map(({name, items, value, target}) => `
      <h2>${escapeHtml(name)} <span>${value}/${target}</span></h2>
      <table class="collection-items" aria-label="${escapeHtml(name)}获取状态"><tbody>${items.map((item) => `
        <tr data-ownership="${item.owned ? "owned" : "missing"}"><th scope="row">${escapeHtml(itemDisplayName(item))}</th>
        <td><span class="own-badge">${item.owned ? "已获取" : "未获取"}</span></td></tr>`).join("")}</tbody></table>`).join("")}`;
}

function switchInventoryPlace() {
  const places = $("saveInventoryPlaces");
  const pouch = places.querySelector("input:checked").value === "pouch";
  $("saveInventoryPouch").hidden = places.hidden || !pouch;
  $("saveInventoryBox").hidden = places.hidden || pouch;
}

function renderSaveInventory(inventory, message = "这份存档没有可读取的物品清单。") {
  const status = $("saveInventoryStatus");
  status.textContent = inventory ? "" : message;
  status.hidden = Boolean(inventory);
  $("saveInventoryPlaces").hidden = !inventory;
  for (const [id, groups, empty] of [
    ["saveInventoryPouch", inventory?.pouch, "背包里没有物品。"],
    ["saveInventoryBox", inventory?.box, "木箱里没有物品。"],
  ]) {
    const container = $(id);
    container.innerHTML = groups?.length ? `
      <div class="achievement-filters inventory-categories" role="radiogroup" aria-label="物品类别">
        <label><input type="radio" name="${id}Category" value="all" checked><span>全部</span></label>
        ${groups.map(({name}, index) => `<label><input type="radio" name="${id}Category" value="${index}"><span>${escapeHtml(name)}</span></label>`).join("")}
      </div>
      <table class="collection-items" aria-label="${container.getAttribute("aria-label")}">
      <thead><tr><th scope="col">物品</th><th scope="col">数量</th></tr></thead>
      ${groups.map(({name, items}, index) => `<tbody data-category="${index}">
        <tr class="inventory-category"><th scope="rowgroup" colspan="2">${escapeHtml(name)}</th></tr>
        ${items.map((item) => `<tr><td>${escapeHtml(itemDisplayName(item))}</td><td>${escapeHtml(formatSummaryValue(item.quantity))}</td></tr>`).join("")}
      </tbody>`).join("")}
    </table>` : groups ? `<p class="save-summary-meta">${empty}</p>` : "";
    container.onchange = (event) => {
      const category = event.target.value;
      for (const group of container.querySelectorAll("tbody[data-category]")) {
        group.hidden = category !== "all" && group.dataset.category !== category;
      }
    };
  }
  switchInventoryPlace();
}

function renderSaveSlot(slot) {
  renderAchievementCollections(slot.achievement_collections);
  renderExploration(slot.exploration_collections, slot.world_progress);
  const openNpc = renderNpcQuests(slot);
  openRouteArea = renderRegionRoute(summaryRegionRoute, slot, openNpc);
  renderSaveInventory(slot.inventory);
  renderSaveCharacter(slot);
  renderOnimushaProgress(slot);
  $("achievementContext").textContent = slot.achievement_context || "";
  $("achievementContext").hidden = !slot.achievement_context;
  const label = (key, fallback) => escapeHtml(supportText(summaryLayout?.labels, key, fallback));
  const difficulty = typeof slot.difficulty === "string"
    ? slot.difficulty.replace(/<\/?(?:ICON|COLOR)\b[^>]*>/gi, "").trim()
    : slot.difficulty;
  const facts = [
    ["游玩时长", slot.play_time],
    [slot.facts ? "重生点" : "地点", slot.location],
    ["难度", difficulty],
    ["游戏保存时间", slot.saved_at],
  ].filter(([, value]) => value);
  if (Number.isFinite(slot.souls)) {
    facts.push(["红魂", slot.souls.toLocaleString()]);
  }
  facts.push(...Object.entries(slot.facts || {}));
  const carried = (slot.items || []).filter((item) => item.quantity > 0);
  const changed = (slot.items || []).filter((item) => Number.isFinite(item.delta) && item.delta !== 0);
  const changes = [];
  if (slot.previous_goal && slot.previous_goal !== slot.goal) {
    changes.push(`<li><span>上一版目标</span><span>${escapeHtml(slot.previous_goal)}</span></li>`);
  }
  if (Number.isFinite(slot.souls_delta) && slot.souls_delta !== 0) {
    changes.push(`<li><span>红魂</span><span class="save-summary-number">${formatSummaryDelta(slot.souls_delta)}</span></li>`);
  }
  for (const {label, before, after} of slot.changes || []) {
    const change = `${formatSummaryValue(before)} → ${formatSummaryValue(after)}`;
    changes.push(`<li><span>${escapeHtml(label)}</span><span>${escapeHtml(change)}</span></li>`);
  }
  if (slot.boss_unlocked?.length) {
    changes.push(`<li><span>${label("bossChange", "新增 Boss 再战")}</span><span>${escapeHtml(slot.boss_unlocked.join("、"))}</span></li>`);
  }
  for (const item of changed) {
    changes.push(`<li><span>${escapeHtml(itemDisplayName(item))}</span><span class="save-summary-number">${formatSummaryDelta(item.delta)}</span></li>`);
  }
  const changeContent = !slot.has_previous ? "<p>没有可对照的同一存档槽。</p>" :
    changes.length ? `<ul>${changes.join("")}</ul>` : "<p>已显示的字段与上一版相同。</p>";
  const bosses = slot.boss_progress || [];
  const unlocked = bosses.filter((boss) => boss.unlocked).map((boss) => boss.display_name || boss.name);
  const locked = bosses.filter((boss) => boss.unlocked === false).map((boss) => boss.display_name || boss.name);
  const unknown = bosses.filter((boss) => boss.unlocked === null).length;
  renderBossSlot(slot);
  const sections = {
    goal: slot.facts ? "" : `<div class="save-summary-goal-card"><p class="save-summary-meta">${label("goal", "当前目标")}</p>
    <p class="save-summary-goal">${escapeHtml(slot.goal || "暂无目标记录")}</p></div>`,
    facts: `${supportText(summaryLayout?.labels, "facts", "") ? `<p class="save-summary-meta">${label("facts", "")}</p>` : ""}
    <dl class="save-summary-facts">${facts.map(([label, value]) =>
      `<div class="fact-card"><dt>${escapeHtml(label)}</dt><dd>${escapeHtml(formatSummaryValue(value))}</dd></div>`
    ).join("")}</dl>`,
    boss: bosses.length ? `<details class="save-summary-section">
      <summary>${label("boss", "Boss 再战进度")}（${unlocked.length}/${bosses.length}）</summary>
      <p>${label("bossCompleted", "已解锁")}：${escapeHtml(unlocked.join("、") || "无")}</p>
      <p>${label("bossPending", "尚未解锁")}：${escapeHtml(locked.join("、") || "无")}</p>
      ${unknown ? `<p>${unknown} 项未确认</p>` : ""}
    </details>` : "",
    changes: `<details class="save-summary-section" open>
      <summary>${label("changes", "与上一备份的变化")}</summary>
      <div class="save-summary-delta">${changeContent}</div>
    </details>`,
    inventory: slot.items ? `<details class="save-summary-section">
      <summary>${label("inventory", "背包")}（${carried.length} 种）</summary>
      ${carried.length ? `<ul>${carried.map((item) =>
        `<li><span>${escapeHtml(itemDisplayName(item))}</span><span class="save-summary-number">×${item.quantity.toLocaleString()}</span></li>`
      ).join("")}</ul>` : "<p>这个存档槽没有携带物品。</p>"}
    </details>` : "",
  };
  const configured = Array.isArray(summaryLayout?.sections) ? summaryLayout.sections : [];
  const order = new Set([...configured.filter((key) => Object.hasOwn(sections, key)), ...Object.keys(sections)]);
  $("saveSummaryBody").innerHTML = Array.from(order, (key) => sections[key]).join("");
}

async function loadSaveSummary(g) {
  const itemId = selectedId;
  const viewingLive = livePreview && !selectedNode;
  const node = currentPreview(g);
  if (!g.summary_supported || !itemId || (!viewingLive && !node)) {
    hideSaveSummary();
    return;
  }
  const key = JSON.stringify([itemId, viewingLive ? "live" : node.id, g.support_version || "", Boolean(g.boss_indexing)]);
  if (summaryKey === key) return;
  summaryKey = key;
  const request = ++summaryLoadId;
  $("saveSummary").hidden = false;
  setLiveRevision(null);
  $("btnRefreshLiveSummary").disabled = viewingLive;
  showSaveSummaryMessage(viewingLive ? "正在分析游戏当前存档…" : "正在读取这版存档…");
  let result;
  try {
    result = viewingLive ? await api().live_summary(itemId) : await api().node_summary(itemId, node.id);
  } catch {
    result = { ok: false, error: "暂时无法读取这版存档。" };
  }
  if (request !== summaryLoadId) return;
  $("btnRefreshLiveSummary").disabled = false;
  if (!result?.ok) {
    showSaveSummaryMessage(result?.error || "暂时无法读取这版存档。", true);
    return;
  }
  summaryLayout = result.support_layout || g.support_layout || {};
  setSaveTabsAvailable(g, summaryLayout);
  summarySlots = result.slots || [];
  summaryRegionRoute = result.region_route || null;
  if (!summarySlots.length) {
    showSaveSummaryMessage("这版备份没有可读取的存档槽。");
    if (result.achievements) renderAchievements(result.achievements);
    return;
  }
  renderAchievements(result.achievements || []);
  $("saveSummaryStatus").hidden = true;
  const select = $("saveSummarySlot");
  select.replaceChildren(...summarySlots.map((slot) => new Option(slot.label, slot.index)));
  $("saveSummarySlotLabel").hidden = summarySlots.length === 1;
  const slot = summarySlots.find((entry) => entry.index === summarySlotIndex) || summarySlots[0];
  select.value = slot.index;
  summarySlotIndex = slot.index;
  renderSaveSlot(slot);
  $("btnExportGameState").disabled = false;
  if (viewingLive && result.revision) setLiveRevision({itemId, revision: result.revision});
}

function setLiveRevision(revision) {
  liveRevision = revision;
  $("liveSummaryStatus").hidden = !revision;
}

async function checkLiveFreshness() {
  const current = liveRevision;
  if (!current || checkingLiveRevision) return;
  checkingLiveRevision = true;
  try {
    const fresh = await api().live_summary_is_current(current.itemId, current.revision);
    if (liveRevision === current && !fresh) setLiveRevision(null);
  } catch {
    if (liveRevision === current) setLiveRevision(null);
  } finally {
    checkingLiveRevision = false;
  }
}

const PROGRESS_LABEL_LENGTH = 24;
const PROGRESS_LABEL_WIDTH = 350;

function hasWideMilestone(node, branchLabels) {
  return node.event_phase === "after" || Boolean(node.progress_milestones?.length) ||
    (node.boss_milestone && formatBossMilestone(node.boss_milestone, new Set()).length > 14) ||
    (node.event_phase === "before" && supportText(branchLabels, "before", "").length > 10);
}

function layout(g) {
  const nodes = (g.nodes || []).slice().sort((a, b) => b.time - a.time);
  const visible = new Set(nodes.map((n) => n.id));
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const kids = new Map();
  nodes.forEach((n) => {
    const pid = (n.parents || []).find((p) => visible.has(p));
    if (!pid) return;
    if (!kids.has(pid)) kids.set(pid, []);
    kids.get(pid).push(n);
  });
  const sortNodes = (arr) => {
    arr.sort((a, b) => a.time - b.time || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
  };
  kids.forEach(sortNodes);
  const kidsOrdered = (id) => {
    const cs = kids.get(id) || [];
    return [...cs.filter((c) => !c.fork), ...cs.filter((c) => c.fork)];
  };
  const roots = nodes.filter((n) => !(n.parents || []).some((p) => visible.has(p)));
  sortNodes(roots);

  const widthOf = {};
  const width = (id) => {
    if (widthOf[id] != null) return widthOf[id];
    const cs = kidsOrdered(id);
    if (!cs.length) return (widthOf[id] = 1);
    const forkW = cs.filter((c) => c.fork).reduce((s, c) => s + width(c.id), 0);
    const cont = cs.filter((c) => !c.fork);
    if (!cont.length) return (widthOf[id] = 1 + forkW);
    return (widthOf[id] = cont.reduce((s, c) => s + width(c.id), 0) + forkW);
  };
  roots.forEach((r) => width(r.id));

  const colOf = {};
  const place = (id, left) => {
    const cs = kidsOrdered(id);
    const cont = cs.filter((c) => !c.fork);
    if (!cs.length) {
      colOf[id] = left;
      return;
    }
    if (!cont.length) {
      colOf[id] = left;
      let x = left + 1;
      cs.forEach((c) => {
        place(c.id, x);
        x += width(c.id);
      });
      return;
    }
    let x = left;
    cs.forEach((c) => {
      place(c.id, x);
      x += width(c.id);
    });
    colOf[id] = colOf[cont[0].id];
  };
  let left = 0;
  roots.forEach((r) => {
    place(r.id, left);
    left += width(r.id);
  });

  const genOf = {};
  const gen = (id) => {
    if (genOf[id] != null) return genOf[id];
    const n = byId.get(id);
    const pid = (n?.parents || []).find((p) => visible.has(p));
    if (!pid) return (genOf[id] = 0);
    return (genOf[id] = n.fork ? gen(pid) : gen(pid) + 1);
  };
  nodes.forEach((n) => gen(n.id));
  const maxG = Math.max(0, ...Object.values(genOf), 0);

  const rowOf = {};
  nodes.forEach((n) => {
    rowOf[n.id] = maxG - genOf[n.id];
    if (colOf[n.id] === undefined) colOf[n.id] = 0;
  });
  const colVals = Object.values(colOf);
  const cols = colVals.length ? Math.max(...colVals) + 1 : 1;
  const COL_GAP = 36;
  const FORK_GAP = 200;
  const gapAfter = Array.from({ length: Math.max(cols, 1) }, () => COL_GAP);
  const rightmostCol = new Map();
  nodes.forEach((n) => {
    const row = rowOf[n.id];
    rightmostCol.set(row, Math.max(rightmostCol.get(row) ?? 0, colOf[n.id]));
  });
  nodes.forEach((n) => {
    const col = colOf[n.id];
    if (col >= rightmostCol.get(rowOf[n.id])) return;
    const gap = hasWideMilestone(n, g.support_layout?.branch_labels) ? PROGRESS_LABEL_WIDTH : FORK_GAP;
    gapAfter[col] = Math.max(gapAfter[col], gap);
  });
  const colX = [0];
  for (let i = 1; i < cols; i++) colX[i] = colX[i - 1] + gapAfter[i - 1];
  return { nodes, colOf, rowOf, cols, colX };
}

function layoutKey(g) {
  const nodes = (g.nodes || [])
    .map((n) => `${n.id}:${(n.parents || []).join(",")}:${hasWideMilestone(n, g.support_layout?.branch_labels)}`)
    .sort()
    .join("|");
  return nodes;
}

let layoutCache = { key: "", value: null };

function getLayout(g) {
  const k = layoutKey(g);
  const nodes = (g.nodes || []).slice().sort((a, b) => b.time - a.time);
  // 位置可以复用；节点上的备注必须用这一次的数据，否则改备注画面不刷新。
  if (layoutCache.key === k && layoutCache.value) {
    return { ...layoutCache.value, nodes };
  }
  const value = layout(g);
  layoutCache = { key: k, value };
  return value;
}

function edgePath(x1, y1, x2, y2, curve) {
  if (x1 === x2) return `M ${x1} ${y1} L ${x2} ${y2}`;
  if (y1 === y2) return `M ${x1} ${y1} L ${x2} ${y2}`;
  if (!curve) return `M ${x1} ${y1} L ${x1} ${y2} L ${x2} ${y2}`;
  const r = Math.min(12, Math.abs(y2 - y1) / 2, Math.abs(x2 - x1) / 2);
  if (r < 2) return `M ${x1} ${y1} L ${x1} ${y2} L ${x2} ${y2}`;
  const sx = x2 > x1 ? 1 : -1;
  return `M ${x1} ${y1} L ${x1} ${y2 - r} Q ${x1} ${y2} ${x1 + sx * r} ${y2} L ${x2} ${y2}`;
}

function onCurrentLine(g) {
  const set = new Set();
  const byId = new Map((g.nodes || []).map((n) => [n.id, n]));
  let cur = g.current_id;
  while (cur && !set.has(cur)) {
    set.add(cur);
    cur = byId.get(cur)?.parents?.[0];
  }
  return set;
}

function onNodeLine(nodes, nodeId) {
  const set = new Set();
  if (!nodeId) return set;
  const byId = new Map(nodes.map((n) => [n.id, n]));
  let cur = nodeId;
  while (cur && !set.has(cur)) {
    set.add(cur);
    cur = (byId.get(cur)?.parents || []).find((p) => byId.has(p));
  }
  return set;
}

function applyCam() {
  const camEl = $("graphCam");
  const pane = $("graphPane");
  if (pane) {
    pane.style.backgroundSize = `${22 * cam.k}px ${22 * cam.k}px`;
    pane.style.backgroundPosition = `${cam.x}px ${cam.y}px`;
  }
  if (camEl) camEl.setAttribute("transform", `translate(${cam.x} ${cam.y}) scale(${cam.k})`);
}

function fitView() {
  const pane = $("graphPane");
  if (!pane) return;
  const pad = 48;
  const pts = Object.values(nodePos);
  let minX = 0, maxX = graphSize.w, minY = 0, maxY = graphSize.h;
  if (pts.length) {
    minX = Math.min(...pts.map((p) => p.x)) - 20;
    maxX = Math.max(...pts.map((p) => p.right));
    minY = Math.min(...pts.map((p) => p.y)) - 40;
    maxY = Math.max(...pts.map((p) => p.bottom));
  }
  const cw = Math.max(maxX - minX, 1);
  const ch = Math.max(maxY - minY, 1);
  const kw = (pane.clientWidth - pad * 2) / cw;
  const kh = (pane.clientHeight - pad * 2) / ch;
  cam.k = Math.min(Math.max(Math.min(kw, kh), 0.2), 1.8);
  const cx = (minX + maxX) / 2;
  const cy = (minY + maxY) / 2;
  cam.x = pane.clientWidth / 2 - cx * cam.k;
  cam.y = pane.clientHeight / 2 - cy * cam.k;
  applyCam();
}

function panToNode(id) {
  const p = nodePos[id];
  const pane = $("graphPane");
  if (!p || !pane) return;
  cam.x = pane.clientWidth / 2 - p.x * cam.k;
  cam.y = pane.clientHeight / 2 - p.y * cam.k;
  applyCam();
}

function bindCanvas() {
  const pane = $("graphPane");
  pane.title = "拖动空白处移动分支树，滚轮缩放";
  let panStart = null;
  let didPan = false;

  pane.addEventListener("mousedown", (e) => {
    if (e.target.closest?.(".graph-tools, button")) return;
    if (e.button !== 1 && (e.button !== 0 || e.target.closest?.(".node"))) return;
    e.preventDefault();
    didPan = false;
    panStart = { x: e.clientX, y: e.clientY, camX: cam.x, camY: cam.y, buttonMask: e.button === 0 ? 1 : 4 };
  });
  window.addEventListener("mousemove", (e) => {
    if (!panStart) return;
    if (!(e.buttons & panStart.buttonMask)) {
      stopPan();
      return;
    }
    const dx = e.clientX - panStart.x;
    const dy = e.clientY - panStart.y;
    if (!didPan && Math.abs(dx) + Math.abs(dy) <= 2) return;
    didPan = true;
    pane.classList.add("panning");
    cam.x = panStart.camX + dx;
    cam.y = panStart.camY + dy;
    applyCam();
  });
  const stopPan = () => {
    if (!panStart) return;
    panStart = null;
    pane.classList.remove("panning");
    setTimeout(() => {
      didPan = false;
    }, 0);
  };
  window.addEventListener("mouseup", stopPan);
  window.addEventListener("blur", stopPan);
  pane.addEventListener("wheel", (e) => {
    if ($("graphWrap").hidden) return;
    e.preventDefault();
    const rect = pane.getBoundingClientRect();
    const mx = e.clientX - rect.left;
    const my = e.clientY - rect.top;
    const factor = e.deltaY > 0 ? 0.9 : 1.1;
    const nk = Math.min(4, Math.max(0.15, cam.k * factor));
    const wx = (mx - cam.x) / cam.k;
    const wy = (my - cam.y) / cam.k;
    cam.k = nk;
    cam.x = mx - wx * nk;
    cam.y = my - wy * nk;
    applyCam();
  }, { passive: false });
  $("btnFit").onclick = (e) => {
    e.stopPropagation();
    fitView();
  };
  pane.addEventListener("click", (e) => {
    if (e.target.closest?.(".graph-tools, button") || didPan || !selectedNode || !graphData) return;
    selectedNode = null;
    renderWorkspace();
  });
  let fitMaxTimer = 0;
  let wasMax = false;
  const looksMax = () =>
    screen.availWidth - window.innerWidth <= 24 &&
    screen.availHeight - window.innerHeight <= 96;
  window.addEventListener("resize", () => {
    clearTimeout(fitMaxTimer);
    fitMaxTimer = setTimeout(() => {
      const maxed = looksMax();
      const became = maxed && !wasMax;
      wasMax = maxed;
      if (!became || $("graphWrap").hidden || !graphData) return;
      fitView();
    }, 80);
  });
}

function renderGraph(g) {
  $("bossIndexStatus").hidden = !g.boss_indexing;
  const { nodes, colOf, rowOf, cols, colX } = getLayout(g);
  const current = onCurrentLine(g);
  const picked = selectedNode ? onNodeLine(nodes, selectedNode.id) : new Set();
  const PAD_TOP = 44;
  const PAD_BOTTOM = 32;
  const PAD_LEFT = 24;
  const COL_W = 36;
  const ROW_H = 56;
  const LABEL_W = 300;
  const LINE_H = 18;
  const rowVals = Object.values(rowOf);
  const rows = rowVals.length ? Math.max(...rowVals) + 1 : 1;
  const lastX = cols ? (colX && colX[cols - 1] != null ? colX[cols - 1] : (cols - 1) * COL_W) : 0;
  const rowExtra = Array(rows).fill(0);
  const nodeLabels = new Map();
  const branchLabels = g.support_layout?.branch_labels;
  nodes.forEach((n) => {
    const reasons = new Set(n.event_phase === "after" && n.event_label ? n.event_label.split("；") : []);
    const event = formatEventMilestone(n, branchLabels);
    const boss = n.boss_milestone ? formatBossMilestone(n.boss_milestone, reasons) : "";
    const progress = (n.progress_milestones || []).map(({text}) => text)
      .filter((text) => !reasons.has(text.replace(/^战斗成就：/, "成就解锁：")));
    const milestones = [event, boss, ...progress].filter(Boolean);
    const showRemark = !milestones.length || Boolean(n.note || n.tags?.length);
    const extra = (milestones.length + Number(showRemark) - 1) * LINE_H;
    nodeLabels.set(n.id, { milestones, showRemark, extra, wide: hasWideMilestone(n, branchLabels) });
    const row = rowOf[n.id];
    rowExtra[row] = Math.max(rowExtra[row], extra);
  });
  const rowY = [PAD_TOP];
  rowExtra.forEach((extra, row) => {
    rowY.push(rowY[row] + ROW_H + extra);
  });
  const W = Math.max(400, PAD_LEFT + lastX + LABEL_W);
  const H = Math.max(220, rowY[rows] + PAD_BOTTOM);
  const svg = $("graph");
  svg.removeAttribute("viewBox");
  svg.removeAttribute("width");
  svg.removeAttribute("height");
  svg.classList.toggle("hide-remarks", !showRemarks);
  svg.setAttribute("overflow", "visible");
  const x = (id) => PAD_LEFT + ((colX && colX[colOf[id]]) != null ? colX[colOf[id]] : colOf[id] * COL_W);
  const y = (id) => rowY[rowOf[id]];
  graphSize = { w: W, h: H };
  nodePos = {};
  nodes.forEach((n) => {
    const { wide, extra } = nodeLabels.get(n.id);
    nodePos[n.id] = {
      x: x(n.id),
      y: y(n.id),
      right: x(n.id) + (wide ? PROGRESS_LABEL_WIDTH : 210),
      bottom: y(n.id) + 28 + extra,
    };
  });
  let edges = "";
  nodes.forEach((n) => {
    (n.parents || []).forEach((p) => {
      if (rowOf[p] === undefined) return;
      const onPicked = picked.has(n.id) && picked.has(p);
      const hi = current.has(n.id) && current.has(p);
      const d = edgePath(x(n.id), y(n.id), x(p), y(p), curveEdges);
      edges += `<path class="edge${onPicked ? " picked" : hi ? " cur" : ""}" d="${d}" fill="none" />`;
    });
  });
  startIds = new Set();
  nodes.forEach((n) => {
    if (!(n.parents || []).some((p) => rowOf[p] !== undefined)) startIds.add(n.id);
  });
  if (!startIds.size && nodes.length) {
    const oldest = nodes.reduce((a, b) => (a.time <= b.time ? a : b));
    startIds.add(oldest.id);
  }
  let dots = "";
  nodes.forEach((n) => {
    const sel = selectedNode && selectedNode.id === n.id;
    const isCur = n.id === g.current_id;
    const isStart = startIds.has(n.id);
    const onPicked = picked.has(n.id);
    const { milestones, showRemark, extra, wide } = nodeLabels.get(n.id);
    const hasMilestone = milestones.length > 0;
    const r = isCur ? 9 : n.auto && !hasMilestone ? 4.5 : 7;
    const kind = isCur ? "is-current" : hasMilestone ? "is-milestone" : isStart ? "is-start" : "is-plain";
    const remark = isStart ? "起始存档" : nodeRemark(n);
    const labelX = x(n.id) + 14;
    const labelY = y(n.id) - 4;
    const milestoneText = milestones.map((text, i) => {
      const label = wide ? clip(text, PROGRESS_LABEL_LENGTH) : text;
      return `<text class="milestone-mark" x="${labelX}" y="${labelY + i * LINE_H}" font-size="13" font-weight="700">${escapeHtml(label)}</text>`;
    }).join("");
    const title = `<title>${escapeHtml([remark, formatTime(n.time), ...milestones].filter(Boolean).join("\n"))}</title>`;
    const badge = isCur ? "正在用" : "";
    const curTxt = badge ? `<text x="${labelX}" y="${y(n.id) - 22}" class="cur-badge" font-size="12" font-weight="700" text-rendering="geometricPrecision">${badge}</text>` : "";
    dots += `<g class="node${n.auto ? " auto" : ""}${hasMilestone ? " milestone" : ""}${sel ? " selected" : ""}${onPicked ? " on-line" : ""}" id="n-${n.id}" data-id="${n.id}">
      ${title}
      ${isCur ? `<circle class="halo" cx="${x(n.id)}" cy="${y(n.id)}" r="${r + 6}" />` : ""}
      ${sel ? `<circle class="sel-ring" cx="${x(n.id)}" cy="${y(n.id)}" r="${r + 5}" />` : ""}
      <circle class="dot ${kind}" cx="${x(n.id)}" cy="${y(n.id)}" r="${r}" />
      ${curTxt}
      ${milestoneText}
      ${showRemark ? `<text class="remark" x="${labelX}" y="${labelY + extra}" font-size="13" font-weight="${sel ? 700 : 600}" text-rendering="geometricPrecision">${escapeHtml(remark)}</text>` : ""}
      <text class="node-time" x="${labelX}" y="${y(n.id) + 14 + extra}" font-size="12" text-rendering="geometricPrecision">${escapeHtml(formatTime(n.time))}</text>
    </g>`;
  });
  svg.innerHTML = `<g id="graphCam" transform="translate(${cam.x} ${cam.y}) scale(${cam.k})">${edges}${dots}</g>`;
  svg.querySelectorAll("g.node").forEach((el) => {
    el.addEventListener("click", (e) => {
      e.stopPropagation();
      selectedNode = nodes.find((n) => n.id === el.dataset.id);
      renderWorkspace();
    });
    el.addEventListener("dblclick", () => {
      restore();
    });
    el.addEventListener("contextmenu", (e) => {
      e.preventDefault();
      const node = nodes.find((n) => n.id === el.dataset.id);
      selectedNode = node;
      renderWorkspace();
      const acts = [
        { label: "恢复这份存档", run: restore },
        { label: "新建分支", run: newLine },
        { label: "生成游戏总结", run: () => showRecap(selectedId, $("workspaceTitle").textContent, node.id) },
      ];
      if (g.summary_supported) {
        acts.unshift({label: "查看游戏进度", run: () => {
          selectedNode = node;
          livePreview = false;
          showGraph = false;
          activateSaveTab("tabSaveOverview");
          $("saveSummary").scrollTop = 0;
          loadGraph();
        }});
      }
      if (!startIds.has(el.dataset.id)) {
        acts.push({ label: "备注", run: noteNode });
        acts.push({ label: "删除", run: deleteNode });
      }
      showMenu(e.clientX, e.clientY, acts);
    });
  });
}

function formatEventMilestone({event_phase, event_label}, labels) {
  if (event_phase === "before") return supportText(labels, "before", "事件前存档");
  if (event_phase !== "after") return "";
  const label = supportText(labels, "after", event_label ? "事件后" : "事件后存档");
  return event_label ? `${label} · ${event_label}` : label;
}

function formatBossMilestone({names, defeated}, reasons) {
  const victories = defeated.filter((name) => !reasons.has(`击败：${name}`));
  const unlocked = names.filter((name) => !defeated.includes(name) && !reasons.has(`再战解锁：${name}`));
  return [
    victories.length ? `击败：${victories.join("、")}` : "",
    unlocked.length ? `再战解锁：${unlocked.join("、")}` : "",
  ].filter(Boolean).join(" · ");
}

function gameCard(name, icon, detail, badge = "", state = "") {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "game-card";
  if (state) button.dataset.state = state;
  button.innerHTML = `
    <span class="game-card-art" aria-hidden="true">
      ${escapeHtml(Array.from(name.trim())[0] || "存")}
      ${icon ? `<img src="${escapeHtml(icon)}" alt="" width="32" height="32">` : ""}
    </span>
    <span class="game-card-content">
      <span class="item-name"><span>${escapeHtml(name)}</span>${badge}</span>
      <span class="game-card-detail">${escapeHtml(detail)}</span>
    </span>
    ${state ? `<span class="game-card-state" aria-hidden="true"></span>` : ""}`;
  button.querySelector("img")?.addEventListener("error", (event) => event.currentTarget.remove());
  return button;
}

function renderSteamGames() {
  const list = $("steamGameList");
  list.replaceChildren();
  for (const game of steamGames) {
    const item = items.find((it) => it.steam_app_id === game.app_id);
    const row = document.createElement("li");
    const shortcut = gameCard(game.display_name || game.name, game.icon,
      item ? "查看存档" : game.save_path ? "跟踪存档" : "手动选存档");
    shortcut.title = [game.name, item ? "打开已有存档跟踪" : game.save_path || "未找到可确认的本地存档目录"].join("\n");
    shortcut.onclick = () => item ? selectItem(item.id) : addFolder(game);
    row.appendChild(shortcut);
    list.appendChild(row);
  }
}

async function scanSteamGames() {
  const button = $("btnScanSteam");
  const status = $("steamScanStatus");
  button.disabled = true;
  status.hidden = false;
  status.textContent = "正在扫描…";
  try {
    steamGames = await api().scan_steam_games();
    renderSteamGames();
    status.hidden = steamGames.length > 0;
    status.textContent = steamGames.length ? "" : "没找到已安装的 Steam 游戏";
  } catch (e) {
    status.textContent = "Steam 扫描失败，可点刷新重试";
  } finally {
    button.disabled = false;
  }
}

async function addFolder(game) {
  if (addingFolder) return;
  addingFolder = true;
  try {
    let path = game?.save_path || await api().pick_folder();
    if (!path) return;
    if (game) {
      path = (await askText(`确认「${game.display_name || game.name}」的存档文件夹`, path))?.trim();
      if (!path) return;
    }
    const base = path.split(/[/\\]/).filter(Boolean).pop() || "存档";
    const name = game?.display_name || game?.name || await askText("给这个游戏起个名字，方便以后找", base);
    if (name === null) return;
    const appId = game?.app_id || "";
    setBusy(true, "正在检查存档文件夹…");
    let r = await api().add_folder(path, name, appId);
    if (r.confirm_large_folder) {
      setBusy(false);
      const confirmed = await ask({
        kind: "confirm",
        message: `存档文件夹超过 500 MB，请确认选中了实际存档所在的文件夹。\n\n${r.confirm_large_folder}`,
        okLabel: "继续备份",
        cancelLabel: "取消",
        focusCancel: true,
      });
      if (!confirmed) return;
      setBusy(true, "正在准备首次备份…");
      r = await api().add_folder(r.confirm_large_folder, name, appId, true);
    }
    if (!r.ok) return askOk(r.error);
    await selectItem(r.item.id);
  } catch (e) {
    return askOk("无法打开存档跟踪，请重试。");
  } finally {
    setBusy(false);
    addingFolder = false;
  }
}

async function refreshGameSupport() {
  const status = $("gameSupportStatus");
  const list = $("gameSupportList");
  try {
    const packs = await api().game_support?.();
    if (!Array.isArray(packs)) throw new Error();
    list.innerHTML = packs.map(({name, version, notes, source}) => `
      <li class="game-support-item">
        <div class="game-support-title">
          <strong>${escapeHtml(name)}</strong>
          <span class="settings-muted">v${escapeHtml(version)} · ${source === "downloaded" ? "已更新" : "内置"}</span>
        </div>
        ${notes ? `<p>${escapeHtml(notes)}</p>` : ""}
      </li>
    `).join("");
    status.hidden = packs.length > 0;
    status.textContent = packs.length ? "" : "当前没有可用的游戏支持包。";
  } catch {
    status.hidden = false;
    status.textContent = "暂时无法读取游戏支持列表。";
  }
}

async function openSettings() {
  const panel = $("settingsPanel");
  if (panel.open) return;
  const path = $("settingsLocation");
  const move = $("settingsMove");
  const supportStatus = $("gameSupportStatus");
  path.textContent = "正在读取备份位置…";
  move.disabled = true;
  $("gameSupportList").replaceChildren();
  supportStatus.hidden = false;
  supportStatus.textContent = "正在读取游戏支持列表…";
  panel.showModal();
  refreshGameSupport();
  try {
    const location = await api().backup_location();
    path.textContent = location.path;
    move.onclick = () => changeBackupLocation(location);
    move.disabled = false;
  } catch {
    path.textContent = "暂时无法读取备份位置。";
  }
}

async function changeBackupLocation(location) {
  changingBackupLocation = true;
  $("settingsPanel").close();
  try {
    const destination = await api().pick_folder(location.path);
    if (!destination || destination === location.path) return;
    const confirmed = await ask({
      kind: "confirm",
      message: `将全部备份迁移到以下空文件夹？\n${destination}`,
      okLabel: "迁移备份",
    });
    if (!confirmed) return;

    setBusy(true, "正在迁移并校验备份…");
    let result;
    try {
      result = await api().move_backup_location(destination);
    } finally {
      setBusy(false);
    }
    if (!result.ok) return askOk(result.error);
    await refreshItems();
    if (selectedId) await loadGraph();
    await askOk(result.warning || `备份已迁移到\n${result.path}`);
  } catch {
    await askOk("无法完成备份位置操作，请在设置中查看当前路径。");
  } finally {
    changingBackupLocation = false;
    presentUpdatePrompt();
  }
}

async function renameItem(id, old) {
  const name = await askText("游戏叫什么名字？", old);
  if (!name) return;
  const r = await api().rename_item(id, name);
  if (!r.ok) return askOk(r.error);
  await refreshItems();
}

let recapHtml = "";
let recapName = "";
let recapRequest;

$("btnGameRecap").onclick = () => showRecap(selectedId, $("workspaceTitle").textContent);

async function showRecap(id, name, target = null) {
  if (!id) return;
  const slotIndex = id === selectedId ? summarySlotIndex : null;
  if (target === null && id === selectedId && graphData) {
    target = livePreview && !selectedNode && !showGraph ? "live" : currentPreview(graphData)?.id || null;
  }
  const request = recapRequest = Symbol();
  const panel = $("recapPanel");
  const status = $("recapStatus");
  const frame = $("recapFrame");
  const save = $("btnSaveRecap");
  const saveImage = $("btnSaveRecapImage");
  const bar = $("recapProgress");
  frame.hidden = save.disabled = saveImage.disabled = true;
  status.textContent = "正在整理游戏总结…";
  bar.value = 0;
  bar.hidden = false;
  if (!panel.open) panel.showModal();
  let polling = true;
  const poll = async () => {
    while (polling && panel.open && request === recapRequest) {
      try {
        const state = await api().recap_progress();
        if (polling && request === recapRequest && state?.phase) {
          bar.value = Math.round(state.fraction * 100);
          status.textContent = `${state.phase} · ${bar.value}%`;
        }
      } catch {}
      await new Promise((resolve) => setTimeout(resolve, 250));
    }
  };
  poll();
  try {
    const r = await api().game_recap(id, target, slotIndex);
    polling = false;
    if (request !== recapRequest) return;
    bar.hidden = true;
    if (!panel.open) return;
    if (!r.ok) {
      status.textContent = r.error;
      return;
    }
    recapHtml = r.html;
    recapName = r.name || name;
    frame.srcdoc = r.html;
    frame.hidden = save.disabled = saveImage.disabled = false;
    status.textContent = "可以保存成长图或网页留作纪念，之后清理备份也不会丢。";
  } catch {
    polling = false;
    if (request !== recapRequest) return;
    bar.hidden = true;
    if (panel.open) status.textContent = "暂时无法生成游戏总结，请重试。";
  }
}

$("btnSaveRecapImage").onclick = async () => {
  const button = $("btnSaveRecapImage");
  const status = $("recapStatus");
  button.disabled = true;
  status.textContent = "请选择保存位置…";
  try {
    const pending = api().save_game_recap_image(recapHtml, recapName);
    const timer = setTimeout(() => { status.textContent = "正在生成长图，请稍候…"; }, 1200);
    const r = await pending;
    clearTimeout(timer);
    if (!r.ok) status.textContent = r.error;
    else status.textContent = r.cancelled ? "已取消。" : `已保存 ${r.name}。`;
  } catch {
    status.textContent = "暂时无法生成长图，请重试。";
  } finally {
    button.disabled = false;
  }
};

window.addEventListener("message", (event) => {
  if (event.source !== $("recapFrame").contentWindow || event.data?.gamebackupOpen !== "repository") return;
  $("repositoryLink").click();
});

$("btnSaveRecap").onclick = async () => {
  const button = $("btnSaveRecap");
  const status = $("recapStatus");
  button.disabled = true;
  try {
    const r = await api().save_game_recap(recapHtml, recapName);
    if (!r.ok) status.textContent = r.error;
    else if (!r.cancelled) status.textContent = `已保存 ${r.name}。`;
  } catch {
    status.textContent = "暂时无法保存文件，请重试。";
  } finally {
    button.disabled = false;
  }
};

async function removeItem(id, name) {
  const proceed = await ask({
    kind: "confirm",
    message: `将从「我的游戏」移除「${name}」并删除它的全部备份。游戏原存档会保留。\n\n要继续吗？`,
    okLabel: "继续",
  });
  if (!proceed) return;
  if (await ask({
    kind: "confirm",
    message: `删除后「${name}」的进度记录将无法找回。要先生成一份游戏总结留作纪念吗？`,
    okLabel: "先看总结",
    cancelLabel: "直接删除",
  })) return showRecap(id, name);
  const confirmed = await ask({
    kind: "confirm",
    message: `永久删除「${name}」的全部备份？此操作无法撤销。`,
    okLabel: "永久删除",
    focusCancel: true,
  });
  if (!confirmed) return;
  const r = await api().remove_item(id);
  if (!r.ok) return askOk(r.error);
  if (selectedId === id) {
    selectedId = null;
    selectedNode = null;
    graphData = null;
    lastFitItem = null;
    hideSaveSummary();
    summarySlotIndex = null;
  }
  await refreshItems();
  if (selectedId) await loadGraph();
}

async function restore() {
  if (!selectedId || !selectedNode) return;
  const itemId = selectedId;
  const node = selectedNode;
  const time = formatTime(node.time);
  if (!(await askYes(`将恢复到 ${time} 的备份。切换前请退出游戏。\n\n现在已经退出游戏了吗？`))) return;
  if (!(await askYes("会先把你现在的进度另外存一份，再切换到这一刻。如果开了 Steam 云存档，Steam 有可能又把存档改回去。"))) return;
  setBusy(true, "正在切换进度…");
  try {
    const r = await api().restore(itemId, node.id, true);
    if (!r.ok) return askOk(r.error);
    if (selectedId === itemId) selectedNode = null;
    await refreshItems();
    await loadGraph();
  } finally {
    setBusy(false);
  }
}

async function newLine() {
  if (!selectedId || !selectedNode) return;
  if (!(await askYes("新建分支会复制这一刻，并切换过去。请先退出游戏。\n\n现在已经退出游戏了吗？"))) return;
  const name = await askText("这条分支叫什么？", "新进度");
  if (!name) return;
  setBusy(true, "正在切换进度…");
  try {
    const r = await api().create_line(selectedId, selectedNode.id, name);
    if (!r.ok) return askOk(r.error);
    selectedNode = null;
    await refreshItems();
    await loadGraph();
  } finally {
    setBusy(false);
  }
}

async function noteNode() {
  if (!selectedId || !selectedNode) return;
  if (startIds.has(selectedNode.id)) return;
  const text = await askText("写一句备注，比如刚打完哪个 Boss", selectedNode.note || nodeRemark(selectedNode));
  if (text === null) return;
  const r = await api().set_note(selectedId, selectedNode.id, text);
  if (!r.ok) return askOk(r.error);
  await loadGraph();
}

async function deleteNode() {
  if (!selectedId || !selectedNode) return;
  if (startIds.has(selectedNode.id)) return;
  if (!(await askYes("会删掉这一刻的备份，以及从这里长出来的后续备份。\n\n删了无法恢复。游戏里的存档文件不会被删。\n\n确定删除？"))) return;
  const r = await api().delete_node(selectedId, selectedNode.id);
  if (!r.ok) return askOk(r.error);
  selectedNode = null;
  await refreshItems();
  await loadGraph();
}

async function simplifyGraph() {
  const itemId = selectedId;
  if (!itemId || !showGraph) return;
  const button = $("btnSimplifyGraph");
  if (button.disabled) return;
  button.disabled = true;
  try {
    const preview = await api().simplify_graph(itemId);
    if (!preview.ok) return askOk(preview.error);
    if (itemId !== selectedId || !showGraph) return;
    if (!preview.reclaimable) {
      return askOk(preview.unverified ? "没有可安全删除的自动存档。进度无法确认的节点及其相邻存档已保留。" : "没有可简化的自动存档。");
    }
    const description = preview.count
      ? `将删除 ${preview.count} 份普通自动存档并回收空间。每条分支的最新存档、关键节点及其前一份普通自动存档会保留。${
        preview.unverified ? "\n进度无法确认的节点及其相邻存档会保留。" : ""
      }`
      : "没有需要删除的自动存档。可以回收之前已从备份历史移除的存档数据。";
    const confirmed = await ask({
      kind: "confirm",
      message: `${description}\n\n回收的数据无法恢复。确定继续？`,
      okLabel: preview.count ? "删除并回收" : "回收空间",
      focusCancel: true,
    });
    if (!confirmed || itemId !== selectedId || !showGraph) return;
    setBusy(true, "正在回收备份空间…");
    const result = await api().simplify_graph(itemId, preview.plan);
    if (!result.ok) return askOk(result.error);
    if (result.count) {
      selectedNode = null;
      lastFitItem = null;
      hideAuto = false;
      $("showAuto").checked = true;
    }
    await refreshItems();
    if (result.count) await loadGraph();
    const removed = result.count ? `已删除 ${result.count} 份普通自动存档。\n` : "";
    const reclaimed = result.reclaimed_bytes ? `已回收 ${formatBytes(result.reclaimed_bytes)}。` : "本次未释放磁盘空间。";
    return askOk(`${removed}${reclaimed}${result.warning ? `\n${result.warning}` : ""}`);
  } catch {
    return askOk("暂时无法简化分支，请重新读取分支后再试。");
  } finally {
    setBusy(false);
    button.disabled = false;
  }
}

function showMenu(x, y, actions) {
  const menu = $("menu");
  menu.innerHTML = "";
  actions.forEach((a) => {
    const li = document.createElement("li");
    li.textContent = a.label;
    li.onclick = () => {
      menu.hidden = true;
      a.run();
    };
    menu.appendChild(li);
  });
  menu.style.left = x + "px";
  menu.style.top = y + "px";
  menu.hidden = false;
}

function formatTime(t) {
  if (!t) return "";
  const d = new Date(t * 1000);
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
}

function nodeRemark(n) {
  let s = "";
  if (n.note) s = n.note;
  else if (n.tags && n.tags[0]) s = n.tags[0];
  else if (n.auto) s = "存档";
  else s = shortMsg(n.message) || "存档";
  s = String(s)
    .replace(/^(自动存档|手动保存)\s*/, "")
    .replace(/^(自动|手动)\s*[-–—]?\s*/, "")
    .replace(/\s*[（(](自动|手动)[）)]\s*$/, "");
  const mark = n.auto ? "(自动)" : "(手动)";
  return clip(s || "存档", 20 - mark.length) + mark;
}

function clip(s, n) {
  s = String(s || "");
  return s.length > n ? s.slice(0, n) + "…" : s;
}

function shortMsg(s) {
  s = (s || "").replace(/^\[(?:auto|fork)\]\s*/, "");
  return s;
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

document.addEventListener("click", () => {
  $("menu").hidden = true;
});
$("btnAdd").onclick = () => addFolder();
$("btnAddBig").onclick = () => addFolder();
$("btnScanSteam").onclick = scanSteamGames;
$("btnSettings").onclick = openSettings;
$("npcPortraitPanel").onclick = (event) => {
  if (event.target !== $("npcPortraitImage")) event.currentTarget.close();
};
function closeDialogOnBackdrop(event) {
  const panel = event.currentTarget;
  if (event.target !== panel) return;
  const {left, right, top, bottom} = panel.getBoundingClientRect();
  if (event.clientX < left || event.clientX >= right || event.clientY < top || event.clientY >= bottom) panel.close();
}
$("npcDialoguePanel").onclick = closeDialogOnBackdrop;
$("routeNpcPanel").onclick = closeDialogOnBackdrop;
$("settingsCheckUpdate").onclick = () => showAvailableUpdate(true);
$("settingsClose").onclick = () => $("settingsPanel").close();
$("settingsPanel").addEventListener("close", presentUpdatePrompt);
for (const tab of saveTabs) tab.onclick = () => activateSaveTab(tab.id);
$("explorationViews").onchange = () => {
  switchExplorationView();
  $("saveSummary").scrollTop = 0;
};
$("saveCharacterViews").onchange = () => {
  switchCharacterView();
  $("saveSummary").scrollTop = 0;
};
$("saveInventoryPlaces").onchange = () => {
  switchInventoryPlace();
  $("saveSummary").scrollTop = 0;
};
$("achievementFilters").addEventListener("change", applyAchievementFilter);
$("saveSummaryTabs").addEventListener("keydown", (e) => {
  const visible = saveTabs.filter((tab) => !tab.hidden);
  const index = visible.indexOf(e.target);
  if (index < 0 || !["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
  e.preventDefault();
  let next = 0;
  if (e.key === "End") next = visible.length - 1;
  if (e.key === "ArrowRight") next = (index + 1) % visible.length;
  if (e.key === "ArrowLeft") next = (index + visible.length - 1) % visible.length;
  activateSaveTab(visible[next].id);
  visible[next].focus();
});
$("btnRestoreSnapshot").onclick = restore;
$("btnSimplifyGraph").onclick = simplifyGraph;
$("btnShowGraph").onclick = async () => {
  if (!graphData) return;
  showGraph = !showGraph;
  if (showGraph) lastFitItem = null;
  await loadGraph();
};
$("showAllHistory").onchange = () => {
  historyLimit = 12;
  if (graphData) renderHistory(graphData, currentPreview(graphData));
};
$("btnMoreHistory").onclick = () => {
  if (!graphData) return;
  const previouslyVisible = historyLimit;
  historyLimit += 24;
  renderHistory(graphData, currentPreview(graphData));
  $("historyList").querySelectorAll("button")[previouslyVisible]?.focus();
};
$("btnBossProgress").onclick = async () => {
  showGraph = false;
  await loadGraph();
  if ($("tabBossProgress").hidden) return;
  activateSaveTab("tabBossProgress");
  $("tabBossProgress").focus();
};
$("saveSummaryRetry").onclick = $("bossProgressRetry").onclick = $("explorationRetry").onclick =
  $("npcQuestRetry").onclick = $("onimushaProgressRetry").onclick = $("achievementRetry").onclick = () => {
  if (!graphData) return;
  summaryKey = "";
  loadSaveSummary(graphData);
};
$("btnRefreshLiveSummary").onclick = () => {
  if (!graphData?.summary_supported || showGraph) return;
  livePreview = true;
  selectedNode = null;
  summaryKey = "";
  renderWorkspace();
};
$("btnExportGameState").onclick = async () => {
  const panel = $("stateExportPanel");
  const status = $("stateExportStatus");
  const preview = $("stateExportText");
  const copy = $("btnCopyGameState");
  const save = $("btnSaveGameState");
  const request = new AbortController();
  panel.addEventListener("close", () => {
    request.abort();
    presentUpdatePrompt();
  }, {once: true});
  preview.hidden = copy.disabled = save.disabled = true;
  preview.value = "";
  status.textContent = "正在读取游戏当前存档…";
  panel.showModal();
  try {
    const result = await api().export_game_state(selectedId, summarySlotIndex);
    if (request.signal.aborted || !panel.open) return;
    if (!result.ok) {
      status.textContent = result.error;
      return;
    }
    preview.value = result.text;
    preview.hidden = copy.disabled = save.disabled = false;
    status.textContent = "复制后可粘贴到问答 AI，也可以把 Markdown 文件作为附件发送。";
  } catch {
    if (!request.signal.aborted && panel.open) status.textContent = "暂时无法导出游戏状态，请重试。";
  }
};
$("btnCopyGameState").onclick = async () => {
  const preview = $("stateExportText");
  const status = $("stateExportStatus");
  try {
    await navigator.clipboard.writeText(preview.value);
    status.textContent = "已复制游戏状态。";
  } catch {
    preview.focus();
    preview.select();
    status.textContent = document.execCommand("copy") ? "已复制游戏状态。" : "文本已选中，按 Ctrl+C 复制。";
  }
};
$("btnSaveGameState").onclick = async () => {
  const button = $("btnSaveGameState");
  const status = $("stateExportStatus");
  button.disabled = true;
  try {
    const result = await api().save_game_state_export($("stateExportText").value);
    if (!result.ok) status.textContent = result.error;
    else if (!result.cancelled) status.textContent = `已保存 ${result.name}。`;
  } catch {
    status.textContent = "暂时无法保存文件，请重试。";
  } finally {
    button.disabled = false;
  }
};
$("saveSummarySlot").onchange = (e) => {
  const slot = summarySlots.find((entry) => String(entry.index) === e.target.value);
  if (!slot) return;
  summarySlotIndex = slot.index;
  renderSaveSlot(slot);
};
$("bossJourney").onchange = (event) => {
  const slot = summarySlots.find((entry) => entry.index === summarySlotIndex);
  if (slot) renderBossSlot(slot, event.target.value);
};
$("btnSaveNow").onclick = async () => {
  if (Date.now() < swallowEnterUntil || !$("busy").hidden) return;
  if (!selectedId) return askOk("先选一个游戏");
  $("btnSaveNow").blur();
  setBusy(true, "正在保存…");
  try {
    const r = await api().save_now(selectedId);
    if (!r.ok) return askOk(r.error);
    if (r.skipped) return askOk("现在和上一版一样，没有新进度要存");
    selectedNode = null;
    await refreshItems();
    await loadGraph();
  } finally {
    setBusy(false);
    $("btnSaveNow").blur();
  }
};
$("showAuto").checked = !hideAuto;
$("showAuto").onchange = (e) => {
  hideAuto = !e.target.checked;
  localStorage.setItem("gb-auto-notes", hideAuto ? "0" : "1");
  lastFitItem = null;
  loadGraph();
};
$("showRemarks").checked = showRemarks;
$("showRemarks").onchange = (e) => {
  showRemarks = e.target.checked;
  localStorage.setItem("gb-remarks", showRemarks ? "1" : "0");
  if (showGraph && graphData) renderGraph(graphData);
};
function syncEdgeButtons() {
  $("btnCurve").classList.toggle("on", curveEdges);
  $("btnStraight").classList.toggle("on", !curveEdges);
}
function setCurveEdges(on) {
  curveEdges = on;
  localStorage.setItem("gb-curve", on ? "1" : "0");
  syncEdgeButtons();
  if (showGraph && graphData) renderGraph(graphData);
}
$("btnCurve").onclick = () => setCurveEdges(true);
$("btnStraight").onclick = () => setCurveEdges(false);
syncEdgeButtons();
let allPaused = false;
$("btnPauseAll").onclick = async () => {
  allPaused = !allPaused;
  const r = await api().pause_all(allPaused);
  $("pauseLabel").textContent = r.paused ? "已暂停 · 点击继续" : "自动备份中";
  $("btnPauseAll").dataset.state = r.paused ? "paused" : "running";
  $("btnPauseAll").setAttribute("aria-pressed", String(!!r.paused));
};
function syncSide() {
  $("side").hidden = !showSide;
  $("sideResize").hidden = !showSide;
  document.querySelector("main").classList.toggle("side-off", !showSide);
  $("btnSide").setAttribute("aria-expanded", String(showSide));
  $("btnSide").title = showSide ? "隐藏游戏列表" : "显示游戏列表";
  localStorage.setItem("gb-side", showSide ? "1" : "0");
  if (graphData && !$("graphWrap").hidden) fitView();
}
$("btnSide").onclick = () => {
  showSide = !showSide;
  syncSide();
};

function bindSideResize() {
  const handle = $("sideResize");
  const main = handle.closest("main");
  const key = "gb-side-width";
  const stored = Number(localStorage.getItem(key));
  let preferred = Number.isFinite(stored) && stored > 0 ? stored : null;
  let activePointer = null;
  let offset = 0;
  let current, minimum, maximum;

  function applyWidth() {
    const available = main.clientWidth;
    maximum = Math.max(0, Math.min(420, Math.floor(available * 0.45), available - 260));
    minimum = Math.min(140, maximum);
    const fallback = parseInt(getComputedStyle(main).getPropertyValue("--side-default"), 10);
    current = Math.min(maximum, Math.max(minimum, preferred ?? fallback));
    main.style.setProperty("--side-width", `${current}px`);
    handle.setAttribute("aria-valuemin", minimum);
    handle.setAttribute("aria-valuemax", maximum);
    handle.setAttribute("aria-valuenow", current);
    handle.setAttribute("aria-valuetext", `${current} 像素`);
  }

  function finish() {
    if (preferred === null) localStorage.removeItem(key);
    else localStorage.setItem(key, preferred);
    if (graphData && !$("graphWrap").hidden) fitView();
  }

  handle.addEventListener("pointerdown", (e) => {
    if (e.button !== 0 || activePointer !== null) return;
    activePointer = e.pointerId;
    offset = e.clientX - current;
    handle.setPointerCapture(e.pointerId);
    main.classList.add("side-resizing");
  });
  handle.addEventListener("pointermove", (e) => {
    if (activePointer !== e.pointerId) return;
    const width = Math.min(maximum, Math.max(minimum, Math.round(e.clientX - offset)));
    if (width === current) return;
    preferred = width;
    applyWidth();
  });
  handle.addEventListener("lostpointercapture", (e) => {
    if (activePointer !== e.pointerId) return;
    activePointer = null;
    main.classList.remove("side-resizing");
    finish();
  });
  handle.addEventListener("keydown", (e) => {
    const widths = {ArrowLeft: current - 16, ArrowRight: current + 16, Home: minimum, End: maximum};
    if (!Object.hasOwn(widths, e.key)) return;
    e.preventDefault();
    preferred = Math.min(maximum, Math.max(minimum, widths[e.key]));
    applyWidth();
    finish();
  });
  handle.addEventListener("dblclick", () => {
    preferred = null;
    applyWidth();
    finish();
  });
  window.addEventListener("resize", applyWidth);
  applyWidth();
}

syncSide();
bindSideResize();

let graphRev = 0;
async function pullGraphIfChanged() {
  const settingsOpen = $("settingsPanel").open;
  if (!$("busy").hidden || (!selectedId && !settingsOpen)) return;
  const r = await api().graph_rev();
  if (r.rev === graphRev) return;
  graphRev = r.rev;
  if (settingsOpen) refreshGameSupport();
  if (!selectedId) return;
  await refreshItems();
  await loadGraph();
}

onReady(async () => {
  bindCanvas();
  showAvailableUpdate();
  scanSteamGames();
  await refreshItems();
  if (api().update_ready) await api().update_ready();
  if (selectedId) await loadGraph();
  try {
    if (!graphData?.boss_indexing) graphRev = (await api().graph_rev()).rev;
  } catch (e) {}
  setInterval(() => {
    checkLiveFreshness();
    pullGraphIfChanged();
  }, 2000);
});
