(() => {
  const COLORS = ["butter", "sage", "mist", "blush", "lavender", "paper"];
  const PATTERNS = ["plain", "dots", "ruled"];
  const SPANS = ["sm", "md", "lg"];

  const STRINGS = {
    en: {
      searchPlaceholder: "Search sticky notes…",
      tabAll: "All",
      tabWall: "On Wall",
      tabArchived: "Archived",
      appTitle: "Sticky Notes",
      newNote: "New Note",
      createFirst: "Create First Note",
      emptyBoard: "No sticky notes here yet.",
      emptyEditorTitle: "Pick a sticky note or create a new one",
      emptyEditorHint: "Pin any note to the ihub Information Wall to keep reminders and checklists right in view.",
      titlePlaceholder: "Note title…",
      contentPlaceholder: "Write something…\nTip: start a line with `- [ ] ` for an interactive checklist.",
      tagsPlaceholder: "Tags (comma separated)…",
      pat_plain: "Plain",
      pat_dots: "Dots",
      pat_ruled: "Ruled",
      span_sm: "S",
      span_md: "M",
      span_lg: "L",
      onWall: "On Wall",
      pinToWall: "Pin to Wall",
      pinToDesktop: "Pin to Desktop",
      desktopPinnedMsg: "Opened as desktop sticky card",
      wallBadge: "Wall",
      addCheck: "+ Checklist",
      modePreview: "Checklist View",
      modeEdit: "Markdown",
      delete: "Delete",
      confirmDelete: "Confirm?",
      saved: "Saved",
      saving: "Saving…",
      createdMsg: "New sticky note created",
      wallOnMsg: "Pinned to Information Wall",
      wallOffMsg: "Removed from Information Wall",
      archivedMsg: "Note archived",
      restoredMsg: "Note restored",
      deletedMsg: "Note deleted",
      wallTip: "Notes marked On Wall appear live as stationery cards on your ihub Information Wall.",
      counts: "{wall} on wall · {active} active",
      untitled: "Untitled",
      checklistDone: "{done}/{total} done",
      failed: "Request failed",
    },
    "zh-CN": {
      searchPlaceholder: "搜索便利贴标题、正文或标签…",
      tabAll: "全部",
      tabWall: "已上墙",
      tabArchived: "已归档",
      appTitle: "便利贴",
      newNote: "新建便利贴",
      createFirst: "新建第一张便利贴",
      emptyBoard: "这里还没有便利贴。",
      emptyEditorTitle: "选择一张便利贴，或直接新建",
      emptyEditorHint: "将任意便利贴设为「贴到信息墙」，它就会以质感纸卡形式实时展示在 ihub 信息墙上。",
      titlePlaceholder: "便利贴标题…",
      contentPlaceholder: "写点什么…\n提示：以 `- [ ] ` 开头的行会自动变成可勾选待办清单。",
      tagsPlaceholder: "标签（英文逗号分隔）…",
      pat_plain: "素纸",
      pat_dots: "点阵",
      pat_ruled: "横线",
      span_sm: "小",
      span_md: "中",
      span_lg: "大",
      onWall: "已在信息墙",
      pinToWall: "贴到信息墙",
      pinToDesktop: "贴到桌面",
      desktopPinnedMsg: "已撕出为桌面便利贴",
      wallBadge: "信息墙",
      addCheck: "+ 待办项",
      modePreview: "互动清单",
      modeEdit: "源码编辑",
      delete: "删除",
      confirmDelete: "确认删除？",
      saved: "已自动保存",
      saving: "保存中…",
      createdMsg: "已新建便利贴",
      wallOnMsg: "已贴到信息墙",
      wallOffMsg: "已从信息墙取下",
      archivedMsg: "已归档",
      restoredMsg: "已恢复到活跃列表",
      deletedMsg: "已删除便利贴",
      wallTip: "开启「贴到信息墙」的便利贴会以独立纸面卡片形式实时展示在 ihub 信息墙上。",
      counts: "{wall} 张上墙 · 共 {active} 张",
      untitled: "未命名便利贴",
      checklistDone: "已完成 {done}/{total}",
      failed: "操作失败",
    },
  };

  const state = {
    lang: "zh-CN",
    theme: "dark",
    notes: [],
    counts: { active: 0, wall: 0, archived: 0 },
    config: { default_color: "butter", default_pattern: "plain" },
    view: "all", // all | wall | archived
    colorFilter: "",
    q: "",
    selectedId: null,
    previewMode: true,
    deleteArmed: false,
    deleteTimer: null,
    saveTimer: null,
  };

  const bc = typeof BroadcastChannel !== "undefined" ? new BroadcastChannel("ihub-sticky-notes") : null;
  function broadcastNoteChange(id) {
    if (bc && id) bc.postMessage({ type: "note-updated", id, updated_at: Date.now() });
  }
  function popoutNoteToDesktop(note) {
    if (!note) return;
    const path = `card.html?id=${note.id}`;
    const payload = {
      type: "ihub:popout",
      path,
      title: note.title || t("untitled"),
      width: 290,
      height: 315,
      frameless: true,
      always_on_top: true,
      state_key: `sticky-notes:${note.id}`,
    };
    if (window.parent !== window) {
      let targetOrigin = "*";
      try {
        if (document.referrer) targetOrigin = new URL(document.referrer).origin;
      } catch {}
      window.parent.postMessage(payload, targetOrigin);
    } else {
      window.open(path, `sticky-card-${note.id}`, "popup,width=290,height=315");
    }
    toast(t("desktopPinnedMsg"));
  }

  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function t(key, vars = {}) {
    const dict = STRINGS[state.lang] || STRINGS.en;
    const raw = dict[key] || STRINGS.en[key] || key;
    return raw.replace(/\{(\w+)\}/g, (_, k) => (k in vars ? String(vars[k]) : `{${k}}`));
  }

  function applyTheme(theme) {
    const val = theme === "light" ? "light" : "dark";
    state.theme = val;
    document.documentElement.dataset.theme = val;
    document.documentElement.style.colorScheme = val;
  }

  function toast(msg, kind = "ok") {
    const el = document.createElement("div");
    el.className = `toast ${kind}`;
    el.textContent = msg;
    $("toasts").appendChild(el);
    setTimeout(() => el.remove(), 1900);
  }

  async function api(path, opts = {}) {
    const res = await fetch(path, {
      cache: "no-store",
      headers: opts.body ? { "Content-Type": "application/json" } : undefined,
      ...opts,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || data.ok === false) throw new Error(data.error || t("failed"));
    return data;
  }

  function currentNote() {
    return state.notes.find((n) => n.id === state.selectedId) || null;
  }

  function inlineFmt(str) {
    let out = esc(str);
    out = out.replace(/`([^`]+)`/g, "<code>$1</code>");
    out = out.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    return out;
  }

  function formatStamp(ts) {
    try {
      return new Date(ts * 1000).toLocaleString(state.lang === "zh-CN" ? "zh-CN" : "en-US", {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
    } catch {
      return "";
    }
  }

  function paintStatic() {
    document.documentElement.lang = state.lang;
    $("searchInput").placeholder = t("searchPlaceholder");
    $("titleInput").placeholder = t("titlePlaceholder");
    $("contentInput").placeholder = t("contentPlaceholder");
    $("tagsInput").placeholder = t("tagsPlaceholder");
    document.querySelectorAll("[data-t]").forEach((el) => {
      el.textContent = t(el.dataset.t);
    });
    paintTabs();
    paintColorFilters();
    paintStatusCounts();
  }

  function paintTabs() {
    const tabs = [
      { id: "all", label: `${t("tabAll")} (${state.counts.active || 0})` },
      { id: "wall", label: `${t("tabWall")} (${state.counts.wall || 0})` },
      { id: "archived", label: `${t("tabArchived")} (${state.counts.archived || 0})` },
    ];
    $("viewTabs").innerHTML = tabs
      .map(
        (tb) =>
          `<button type="button" role="tab" class="tab-btn" data-tab="${tb.id}" aria-selected="${
            state.view === tb.id
          }">${esc(tb.label)}</button>`
      )
      .join("");
  }

  function paintColorFilters() {
    $("colorFilters").innerHTML = COLORS.map(
      (c) =>
        `<button type="button" class="swatch ${state.colorFilter === c ? "is-active" : ""}" data-c="${c}" data-filter-color="${c}" title="${c}"></button>`
    ).join("");
  }

  function paintStatusCounts() {
    $("statusCounts").textContent = t("counts", {
      wall: state.counts.wall || 0,
      active: state.counts.active || 0,
    });
  }

  function renderBoard() {
    const board = $("noteBoard");
    if (!state.notes.length) {
      board.innerHTML = `<div class="board-empty">${esc(t("emptyBoard"))}</div>`;
      return;
    }
    board.innerHTML = state.notes
      .map((n) => {
        const selected = n.id === state.selectedId;
        const chk = n.checklist || { total: 0, done: 0 };
        const prog = chk.total > 0 ? `<span class="mini-prog">✓ ${chk.done}/${chk.total}</span>` : "";
        return `
          <article class="note-card ${selected ? "is-selected" : ""}" data-id="${n.id}" data-color="${esc(
          n.color
        )}" data-pattern="${esc(n.pattern)}">
            <div class="note-card-head">
              <div class="note-card-title">${esc(n.title || t("untitled"))}</div>
              ${n.on_wall ? `<span class="wall-tag">${esc(t("wallBadge"))}</span>` : ""}
            </div>
            <div class="note-card-body">${esc(n.content || n.preview || "")}</div>
            <div class="note-card-foot">
              ${prog || `<span>${esc((n.tags || []).slice(0, 2).map((x) => "#" + x).join(" "))}</span>`}
              <span>${esc(formatStamp(n.updated_at))}</span>
            </div>
          </article>
        `;
      })
      .join("");
  }

  function renderEditor() {
    const note = currentNote();
    if (!note) {
      $("emptyEditor").hidden = false;
      $("paperEditor").hidden = true;
      return;
    }
    $("emptyEditor").hidden = true;
    const ed = $("paperEditor");
    ed.hidden = false;
    ed.dataset.color = note.color || "butter";
    ed.dataset.pattern = note.pattern || "plain";

    $("editorSwatches").innerHTML = COLORS.map(
      (c) =>
        `<button type="button" class="swatch ${note.color === c ? "is-active" : ""}" data-c="${c}" data-set-color="${c}" title="${c}"></button>`
    ).join("");

    $("patternSeg").innerHTML = PATTERNS.map(
      (p) =>
        `<button type="button" data-set-pattern="${p}" aria-pressed="${note.pattern === p}">${esc(
          t("pat_" + p)
        )}</button>`
    ).join("");

    $("spanSeg").innerHTML = SPANS.map(
      (s) =>
        `<button type="button" data-set-span="${s}" aria-pressed="${note.span === s}">${esc(
          t("span_" + s)
        )}</button>`
    ).join("");
    $("spanSeg").hidden = !note.on_wall;

    const wallBtn = $("wallToggleBtn");
    wallBtn.classList.toggle("is-on", Boolean(note.on_wall));
    wallBtn.textContent = note.on_wall ? `★ ${t("onWall")}` : `+ ${t("pinToWall")}`;
    $("desktopPopBtn").textContent = `↗ ${t("pinToDesktop")}`;

    if (document.activeElement !== $("titleInput")) $("titleInput").value = note.title || "";
    if (document.activeElement !== $("contentInput")) $("contentInput").value = note.content || "";
    if (document.activeElement !== $("tagsInput")) $("tagsInput").value = (note.tags || []).join(", ");

    $("modeToggleBtn").textContent = state.previewMode ? t("modeEdit") : t("modePreview");
    $("contentInput").hidden = state.previewMode;
    $("previewView").hidden = !state.previewMode;

    const chk = note.checklist || { total: 0, done: 0 };
    if (chk.total > 0) {
      $("checklistBar").hidden = false;
      $("checklistLabel").textContent = t("checklistDone", { done: chk.done, total: chk.total });
      $("checklistFill").style.width = `${Math.round((chk.done / chk.total) * 100)}%`;
    } else {
      $("checklistBar").hidden = true;
    }

    if (state.previewMode) {
      renderPreview(note);
    }

    $("pinBtn").classList.toggle("is-on", Boolean(note.pinned));
    $("archiveBtn").classList.toggle("is-on", Boolean(note.archived));
    $("deleteBtn").textContent = state.deleteArmed ? t("confirmDelete") : t("delete");
    $("deleteBtn").classList.toggle("btn-danger-armed", state.deleteArmed);
  }

  function renderPreview(note, focusIdx = -1) {
    const rawLines = String(note.content || "").split(/\r?\n/);
    const lines = rawLines.map((raw) => {
      const m = raw.match(/^\s*[-*]\s*\[([ xX])\]\s?(.*)$/);
      if (m) return { kind: "check", done: m[1].toLowerCase() === "x", text: m[2] };
      return { kind: "text", text: raw };
    });
    if (!lines.length) lines.push({ kind: "text", text: "" });
    const serialize = () =>
      lines.map((l) => (l.kind === "check" ? `- [${l.done ? "x" : " "}] ${l.text}` : l.text)).join("\n");

    const container = $("previewView");
    container.innerHTML = "";
    lines.forEach((line, idx) => {
      const row = document.createElement("div");
      row.className = "prev-chk" + (line.kind === "check" && line.done ? " done" : "");

      if (line.kind === "check") {
        const box = document.createElement("span");
        box.className = "prev-box";
        box.textContent = line.done ? "✓" : "";
        box.addEventListener("click", (e) => {
          e.stopPropagation();
          toggleCheckLine(idx);
        });
        row.appendChild(box);
      }

      const inp = document.createElement("input");
      inp.type = "text";
      inp.className = "prev-inp";
      inp.value = line.text;
      inp.placeholder = line.kind === "check" ? t("addCheck") : idx === 0 ? t("contentPlaceholder").split("\n")[0] : "";
      inp.addEventListener("input", () => {
        lines[idx].text = inp.value;
        if (line.kind === "text" && /^\s*[-*]\s*\[([ xX])\]\s/.test(inp.value)) {
          const m = inp.value.match(/^\s*[-*]\s*\[([ xX])\]\s(.*)$/);
          if (m) {
            lines[idx] = { kind: "check", done: m[1].toLowerCase() === "x", text: m[2] };
            note.content = serialize();
            $("contentInput").value = note.content;
            scheduleAutosave();
            renderPreview(note, idx);
            return;
          }
        }
        note.content = serialize();
        $("contentInput").value = note.content;
        scheduleAutosave();
      });
      inp.addEventListener("keydown", (e) => {
        if (e.isComposing || e.keyCode === 229) return;
        if (e.key === "Enter") {
          e.preventDefault();
          lines.splice(idx + 1, 0, { kind: line.kind === "check" ? "check" : "text", done: false, text: "" });
          note.content = serialize();
          $("contentInput").value = note.content;
          scheduleAutosave();
          renderPreview(note, idx + 1);
        } else if (e.key === "Backspace" && inp.value === "" && lines.length > 1) {
          e.preventDefault();
          if (line.kind === "check") {
            lines[idx] = { kind: "text", text: "" };
            note.content = serialize();
            $("contentInput").value = note.content;
            scheduleAutosave();
            renderPreview(note, idx);
          } else {
            lines.splice(idx, 1);
            note.content = serialize();
            $("contentInput").value = note.content;
            scheduleAutosave();
            renderPreview(note, Math.max(0, idx - 1));
          }
        } else if (e.key === "ArrowUp" && idx > 0) {
          e.preventDefault();
          container.querySelectorAll(".prev-inp")[idx - 1]?.focus();
        } else if (e.key === "ArrowDown" && idx < lines.length - 1) {
          e.preventDefault();
          container.querySelectorAll(".prev-inp")[idx + 1]?.focus();
        }
      });
      row.appendChild(inp);
      container.appendChild(row);
    });

    if (focusIdx >= 0) {
      const inputs = container.querySelectorAll(".prev-inp");
      const target = inputs[Math.min(focusIdx, inputs.length - 1)];
      if (target) {
        target.focus();
        target.selectionStart = target.selectionEnd = target.value.length;
      }
    }
  }

  async function loadNotes({ keepSelection = true } = {}) {
    const params = new URLSearchParams();
    if (state.q.trim()) params.set("q", state.q.trim());
    if (state.colorFilter) params.set("color", state.colorFilter);
    if (state.view === "wall") params.set("on_wall", "true");
    if (state.view === "archived") params.set("archived", "true");
    params.set("limit", "200");

    try {
      const data = await api(`/api/sticky-notes/notes?${params.toString()}`);
      state.notes = data.items || [];
      state.counts = data.counts || state.counts;
      if (!keepSelection || !state.notes.some((n) => n.id === state.selectedId)) {
        state.selectedId = state.notes.length ? state.notes[0].id : null;
      }
      paintTabs();
      paintStatusCounts();
      renderBoard();
      renderEditor();
    } catch (err) {
      toast(err.message, "err");
    }
  }

  async function createNewNote() {
    try {
      const res = await api("/api/sticky-notes/notes", {
        method: "POST",
        body: JSON.stringify({
          title: "",
          content: "- [ ] ",
          color: state.colorFilter || state.config.default_color || "butter",
          pattern: state.config.default_pattern || "plain",
          on_wall: true,
          span: "sm",
          tags: [],
        }),
      });
      if (state.view === "archived") state.view = "all";
      state.previewMode = false;
      state.selectedId = res.note.id;
      toast(t("createdMsg"));
      await loadNotes();
      $("titleInput").focus();
    } catch (err) {
      toast(err.message, "err");
    }
  }

  async function patchNote(id, body, { silent = false } = {}) {
    $("saveState").textContent = t("saving");
    try {
      const res = await api(`/api/sticky-notes/notes/${id}/update`, {
        method: "POST",
        body: JSON.stringify(body),
      });
      const idx = state.notes.findIndex((n) => n.id === id);
      if (idx >= 0 && res.note) {
        state.notes[idx] = res.note;
      }
      broadcastNoteChange(id);
      $("saveState").textContent = t("saved");
      if (!silent) {
        await loadNotes();
      } else {
        renderBoard();
        const note = currentNote();
        if (note) {
          const chk = note.checklist || { total: 0, done: 0 };
          if (chk.total > 0) {
            $("checklistBar").hidden = false;
            $("checklistLabel").textContent = t("checklistDone", { done: chk.done, total: chk.total });
            $("checklistFill").style.width = `${Math.round((chk.done / chk.total) * 100)}%`;
          } else {
            $("checklistBar").hidden = true;
          }
        }
      }
    } catch (err) {
      $("saveState").textContent = "";
      toast(err.message, "err");
    }
  }

  function scheduleAutosave() {
    const note = currentNote();
    if (!note) return;
    $("saveState").textContent = t("saving");
    clearTimeout(state.saveTimer);
    const id = note.id;
    // Capture the values for this note now: the user can switch notes before the timer fires.
    const tags = $("tagsInput")
      .value.split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    const snapshot = {
      title: $("titleInput").value,
      content: $("contentInput").value,
      tags,
    };
    state.saveTimer = setTimeout(() => {
      patchNote(id, snapshot, { silent: true });
    }, 350);
  }

  async function toggleCheckLine(lineIndex) {
    const note = currentNote();
    if (!note) return;
    try {
      const res = await api(`/api/sticky-notes/notes/${note.id}/toggle-check`, {
        method: "POST",
        body: JSON.stringify({ line_index: lineIndex }),
      });
      const idx = state.notes.findIndex((n) => n.id === note.id);
      if (idx >= 0 && res.note) state.notes[idx] = res.note;
      broadcastNoteChange(note.id);
      renderBoard();
      renderEditor();
    } catch (err) {
      toast(err.message, "err");
    }
  }

  async function deleteCurrent() {
    const note = currentNote();
    if (!note) return;
    if (!state.deleteArmed) {
      state.deleteArmed = true;
      renderEditor();
      clearTimeout(state.deleteTimer);
      state.deleteTimer = setTimeout(() => {
        state.deleteArmed = false;
        renderEditor();
      }, 3000);
      return;
    }
    clearTimeout(state.deleteTimer);
    state.deleteArmed = false;
    try {
      await api(`/api/sticky-notes/notes/${note.id}`, { method: "DELETE" });
      state.selectedId = null;
      toast(t("deletedMsg"));
      await loadNotes({ keepSelection: false });
    } catch (err) {
      toast(err.message, "err");
    }
  }

  // ---- Events ----
  let searchTimer = null;
  $("searchInput").addEventListener("input", (e) => {
    state.q = e.target.value;
    $("clearSearchBtn").hidden = !state.q;
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => loadNotes(), 140);
  });
  $("clearSearchBtn").addEventListener("click", () => {
    state.q = "";
    $("searchInput").value = "";
    $("clearSearchBtn").hidden = true;
    loadNotes();
  });

  $("viewTabs").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-tab]");
    if (!btn) return;
    state.view = btn.dataset.tab;
    loadNotes();
  });

  $("colorFilters").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-filter-color]");
    if (!btn) return;
    const c = btn.dataset.filterColor;
    state.colorFilter = state.colorFilter === c ? "" : c;
    paintColorFilters();
    loadNotes();
  });

  $("newNoteBtn").addEventListener("click", createNewNote);
  $("emptyNewBtn").addEventListener("click", createNewNote);

  $("noteBoard").addEventListener("click", (e) => {
    const card = e.target.closest(".note-card");
    if (!card) return;
    const id = Number(card.dataset.id);
    if (state.selectedId !== id) {
      state.selectedId = id;
      state.deleteArmed = false;
      renderBoard();
      renderEditor();
    }
  });

  $("editorSwatches").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-set-color]");
    const note = currentNote();
    if (!btn || !note) return;
    patchNote(note.id, { color: btn.dataset.setColor });
  });

  $("patternSeg").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-set-pattern]");
    const note = currentNote();
    if (!btn || !note) return;
    patchNote(note.id, { pattern: btn.dataset.setPattern });
  });

  $("spanSeg").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-set-span]");
    const note = currentNote();
    if (!btn || !note) return;
    patchNote(note.id, { span: btn.dataset.setSpan });
  });

  $("desktopPopBtn").addEventListener("click", () => {
    popoutNoteToDesktop(currentNote());
  });

  $("wallToggleBtn").addEventListener("click", async () => {
    const note = currentNote();
    if (!note) return;
    const next = !note.on_wall;
    await patchNote(note.id, { on_wall: next });
    toast(next ? t("wallOnMsg") : t("wallOffMsg"));
  });

  $("addCheckBtn").addEventListener("click", () => {
    const note = currentNote();
    if (!note) return;
    const prefix = note.content && !note.content.endsWith("\n") ? "\n" : "";
    note.content = (note.content || "") + prefix + "- [ ] ";
    $("contentInput").value = note.content;
    if (state.previewMode) {
      const count = note.content.split(/\r?\n/).length;
      renderPreview(note, count - 1);
    } else {
      const ta = $("contentInput");
      ta.focus();
      ta.selectionStart = ta.selectionEnd = ta.value.length;
    }
    scheduleAutosave();
  });

  $("contentInput").addEventListener("keydown", (e) => {
    if (e.isComposing || e.keyCode === 229) return;
    if (e.key === "Enter") {
      const ta = $("contentInput");
      const pos = ta.selectionStart;
      const before = ta.value.slice(0, pos);
      const lineStart = before.lastIndexOf("\n") + 1;
      const curLine = before.slice(lineStart);
      if (/^\s*[-*]\s*\[[ xX]\]\s/.test(curLine)) {
        e.preventDefault();
        const insert = "\n- [ ] ";
        ta.value = ta.value.slice(0, pos) + insert + ta.value.slice(ta.selectionEnd);
        ta.selectionStart = ta.selectionEnd = pos + insert.length;
        scheduleAutosave();
      }
    }
  });

  $("modeToggleBtn").addEventListener("click", () => {
    state.previewMode = !state.previewMode;
    renderEditor();
  });

  $("previewView").addEventListener("click", (e) => {
    const row = e.target.closest("[data-toggle-line]");
    if (!row) return;
    toggleCheckLine(Number(row.dataset.toggleLine));
  });

  $("titleInput").addEventListener("input", scheduleAutosave);
  $("contentInput").addEventListener("input", scheduleAutosave);
  $("tagsInput").addEventListener("input", scheduleAutosave);

  $("pinBtn").addEventListener("click", () => {
    const note = currentNote();
    if (!note) return;
    patchNote(note.id, { pinned: !note.pinned });
  });

  $("archiveBtn").addEventListener("click", async () => {
    const note = currentNote();
    if (!note) return;
    const next = !note.archived;
    await patchNote(note.id, { archived: next });
    toast(next ? t("archivedMsg") : t("restoredMsg"));
  });

  $("deleteBtn").addEventListener("click", deleteCurrent);

  // The workbench posts its own day/night choice (the app theme is independent of the OS and the
  // panel sits on its own origin, so same-origin storage events never reach here).
  let hostTheme = "";
  window.addEventListener("message", (e) => {
    if (e.source !== window.parent) return;
    const m = e.data;
    if (!m || typeof m !== "object" || m.type !== "ihub:theme") return;
    if (m.theme !== "light" && m.theme !== "dark") return;
    hostTheme = m.theme;
    applyTheme(m.theme);
  });

  if (bc) {
    bc.addEventListener("message", (e) => {
      const m = e.data;
      if (m && m.type === "note-updated") {
        loadNotes({ keepSelection: true });
      }
    });
  }

  window.addEventListener("storage", (e) => {
    if (e.key === "ihub.lang" && e.newValue) {
      state.lang = String(e.newValue).toLowerCase().startsWith("zh") ? "zh-CN" : "en";
      paintStatic();
      renderBoard();
      renderEditor();
    }
    if ((e.key === "ihub.theme" || e.key === "theme") && e.newValue) {
      applyTheme(String(e.newValue).toLowerCase());
    }
  });

  async function bootstrap() {
    const prefersLight = window.matchMedia && window.matchMedia("(prefers-color-scheme: light)").matches;
    applyTheme(prefersLight ? "light" : "dark");
    try {
      const [settingsRes, statusRes] = await Promise.all([
        fetch("/api/settings", { cache: "no-store" }).catch(() => null),
        fetch("/api/sticky-notes/status", { cache: "no-store" }).catch(() => null),
      ]);
      if (settingsRes && settingsRes.ok) {
        const payload = await settingsRes.json();
        const settings = payload.settings || payload || {};
        state.lang = String(settings.ui_language || "").toLowerCase().startsWith("zh") ? "zh-CN" : "en";
      } else {
        state.lang = (navigator.language || "").toLowerCase().startsWith("zh") ? "zh-CN" : "en";
      }
      if (statusRes && statusRes.ok) {
        const status = await statusRes.json();
        if (!hostTheme && (status.theme === "light" || status.theme === "dark")) applyTheme(status.theme);
        if (status.config) state.config = status.config;
      }
    } catch {}

    const params = new URLSearchParams(location.search);
    if (params.get("note")) {
      state.selectedId = Number(params.get("note"));
    }

    paintStatic();
    await loadNotes();
  }

  bootstrap();
})();
