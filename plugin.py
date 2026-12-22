"""ihub Sticky Notes plugin — tactile stationery notes with live Information Wall cards.

Each note with `on_wall=True` is emitted dynamically as its own Bento card on the ihub
Information Wall (`TOOL_META["tiles"]`), rendered through a sandboxed stationery embed card
with 6 curated paper tints, subtle corner fold, optional dot/ruled paper texture, direct
in-wall editing, interactive checklist toggling, and quick note creation.
"""

from __future__ import annotations

import pathlib
import sys
import time
from typing import Any

from fastapi.responses import Response

from ihub.plugin_api import ToolError, clip, ok, translator

_HERE = pathlib.Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from sticky_store import (  # noqa: E402
    StickyStore,
    host_theme,
    read_plugin_config,
)

t = translator("sticky-notes")

_PANEL_DIR = _HERE / "panel"
_ALLOWED_ASSETS: dict[str, str] = {
    "style.css": "text/css; charset=utf-8",
    "app.js": "application/javascript; charset=utf-8",
}

_STORE: StickyStore | None = None


def _get_store() -> StickyStore:
    global _STORE
    if _STORE is None:
        _STORE = StickyStore()
    return _STORE


def _parse_id(note_id: Any) -> int:
    try:
        return int(note_id)
    except (TypeError, ValueError):
        raise ToolError(t("err.not_found", note_id=note_id))


# ---- Embedded Information Wall Card HTML -------------------------------------

WALL_CARD_HTML = r"""<!doctype html><meta charset="utf-8">
<style>
  :root {
    color-scheme: dark light;
    --bg: #2b2619; --bd: #4e4226; --ink: #f6f1e3; --muted: #b8ae97;
    --accent: #e6b85c; --fold: rgba(255,255,255,.07); --tex: rgba(255,255,255,.055);
    --tag-bg: rgba(255,255,255,.08); --hover: rgba(255,255,255,.07);
    --btn-bg: rgba(255,255,255,.09); --btn-hover: rgba(255,255,255,.16);
  }
  body.light {
    --bg: #fbf4dc; --bd: #e7d59c; --ink: #2a2416; --muted: #6e634b;
    --accent: #b47d19; --fold: rgba(0,0,0,.06); --tex: rgba(0,0,0,.055);
    --tag-bg: rgba(0,0,0,.06); --hover: rgba(0,0,0,.045);
    --btn-bg: rgba(0,0,0,.06); --btn-hover: rgba(0,0,0,.11);
  }
  body[data-color="sage"] { --bg:#182720; --bd:#2b4639; --ink:#ecf6ef; --muted:#9bb5a6; --accent:#5fd8a4; }
  body.light[data-color="sage"] { --bg:#eaf4ec; --bd:#bfd8c5; --ink:#172b20; --muted:#4f6b5b; --accent:#2b6e4a; }

  body[data-color="mist"] { --bg:#172330; --bd:#2b4058; --ink:#edf4fa; --muted:#9cb1c4; --accent:#9bb6cc; }
  body.light[data-color="mist"] { --bg:#e9f1f8; --bd:#bdd2e5; --ink:#162636; --muted:#506478; --accent:#1c3b57; }

  body[data-color="blush"] { --bg:#2b1b1f; --bd:#4c2d35; --ink:#faedf0; --muted:#c4a1a9; --accent:#f095a4; }
  body.light[data-color="blush"] { --bg:#faecee; --bd:#e6c2c8; --ink:#361820; --muted:#78515b; --accent:#9f3a4d; }

  body[data-color="lavender"] { --bg:#211d2e; --bd:#3b3354; --ink:#f2effa; --muted:#ada4c4; --accent:#bfaef2; }
  body.light[data-color="lavender"] { --bg:#f1eef9; --bd:#cfc5e8; --ink:#221b38; --muted:#5e5478; --accent:#5b4396; }

  body[data-color="paper"] { --bg:#202227; --bd:#353942; --ink:#f6f3ec; --muted:#a6a39b; --accent:#c5c2b8; }
  body.light[data-color="paper"] { --bg:#faf8f2; --bd:#dfd9cc; --ink:#1a1b1e; --muted:#5c5f66; --accent:#4e5158; }

  * { box-sizing: border-box; }
  [hidden] { display: none !important; }
  html, body { height: 100%; margin: 0; padding: 0; background: transparent; overflow: hidden; }
  body {
    font: 12.5px/1.55 -apple-system, BlinkMacSystemFont, "SF Pro Text", "PingFang SC", system-ui, sans-serif;
    -webkit-font-smoothing: antialiased;
    color: var(--ink);
  }
  .sheet {
    position: relative;
    height: 100%;
    padding: 10px 13px 9px;
    border-radius: 7px;
    background-color: var(--bg);
    border: 1px solid var(--bd);
    display: flex;
    flex-direction: column;
    gap: 6px;
    overflow: hidden;
    transition: background-color 160ms ease, border-color 160ms ease;
  }
  .sheet::before {
    content: "";
    position: absolute;
    top: 0; left: 0; right: 0;
    height: 2.5px;
    background: var(--accent);
    opacity: .68;
  }
  .sheet::after {
    content: "";
    position: absolute;
    top: 0; right: 0;
    width: 13px; height: 13px;
    background: linear-gradient(225deg, transparent 50%, var(--fold) 50%);
    pointer-events: none;
  }
  .sheet[data-pattern="dots"] {
    background-image: radial-gradient(var(--tex) 1px, transparent 1px);
    background-size: 14px 14px;
  }
  .sheet[data-pattern="ruled"] {
    background-image: repeating-linear-gradient(
      to bottom,
      transparent 0px,
      transparent 21px,
      var(--tex) 21px,
      var(--tex) 22px
    );
    background-position: 0 8px;
  }
  .head {
    display: flex;
    align-items: center;
    gap: 6px;
    padding-right: 8px;
    flex: none;
  }
  .title-input {
    flex: 1;
    min-width: 0;
    border: 0;
    outline: none;
    background: transparent;
    color: var(--ink);
    font: inherit;
    font-size: 13.5px;
    font-weight: 600;
    letter-spacing: -0.01em;
    padding: 1px 4px;
    margin-left: -4px;
    border-radius: 4px;
  }
  .title-input::placeholder { color: var(--muted); opacity: .7; font-weight: 500; }
  .title-input:hover, .title-input:focus { background: var(--hover); }
  .head-tools {
    display: flex;
    align-items: center;
    gap: 4px;
    flex: none;
  }
  .progress-pill {
    font-size: 10.5px;
    font-weight: 500;
    font-variant-numeric: tabular-nums;
    padding: 1px 6px;
    border-radius: 99px;
    background: var(--tag-bg);
    color: var(--accent);
  }
  .mini-btn {
    border: 0;
    background: var(--btn-bg);
    color: var(--muted);
    font: inherit;
    font-size: 10.5px;
    line-height: 1.2;
    padding: 2px 7px;
    border-radius: 5px;
    cursor: pointer;
    transition: background 120ms ease, color 120ms ease, opacity 120ms ease;
  }
  .mini-btn:hover { background: var(--btn-hover); color: var(--ink); }
  .mini-btn.active { background: var(--accent); color: var(--bg); font-weight: 600; }
  .edit-btn { opacity: .6; }
  .sheet:hover .edit-btn, .sheet.is-editing .edit-btn, .edit-btn:focus-visible { opacity: 1; }

  .bar-track {
    height: 3px;
    border-radius: 99px;
    background: var(--tag-bg);
    overflow: hidden;
    flex: none;
  }
  .bar-fill {
    height: 100%;
    border-radius: 99px;
    background: var(--accent);
    transition: width 180ms ease;
  }
  .body {
    flex: 1;
    min-height: 0;
    overflow-x: hidden;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 2px;
    cursor: text;
    scrollbar-width: thin;
  }
  .body::-webkit-scrollbar { width: 4px; }
  .body::-webkit-scrollbar-thumb { background: var(--tag-bg); border-radius: 4px; }
  .line {
    font-size: 12.5px;
    line-height: 1.5;
    word-break: break-word;
    overflow-wrap: anywhere;
    white-space: pre-wrap;
    padding: 0 2px;
    border-radius: 4px;
  }
  .line code {
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 11px;
    padding: 1px 4px;
    border-radius: 3px;
    background: var(--tag-bg);
  }
  .chk {
    display: flex;
    align-items: flex-start;
    gap: 6px;
    min-width: 0;
    font-size: 12.5px;
    line-height: 1.45;
    padding: 1px 2px;
    margin: 0;
    border-radius: 4px;
    cursor: pointer;
    user-select: none;
  }
  .chk:hover { background: var(--hover); }
  .chk .txt {
    min-width: 0;
    overflow-wrap: anywhere;
    word-break: break-word;
  }
  .box {
    width: 13.5px; height: 13.5px;
    margin-top: 2.5px;
    border-radius: 3.5px;
    border: 1.4px solid var(--accent);
    flex: none;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-size: 9px;
    font-weight: 700;
    transition: background 120ms ease;
  }
  .chk.done .box {
    background: var(--accent);
    color: var(--bg);
  }
  .chk.done .txt {
    text-decoration: line-through;
    color: var(--muted);
  }
  .placeholder-hint {
    color: var(--muted);
    opacity: .68;
    font-size: 12px;
    padding: 2px;
  }
  .editor {
    flex: 1;
    min-height: 0;
    width: 100%;
    border: 0;
    outline: none;
    resize: none;
    overflow-x: hidden;
    overflow-y: auto;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
    word-break: break-word;
    background: transparent;
    color: var(--ink);
    font: inherit;
    font-size: 12.5px;
    line-height: 1.55;
    padding: 0 2px;
    margin: 0;
    scrollbar-width: thin;
  }
  .editor::-webkit-scrollbar { width: 4px; }
  .editor::-webkit-scrollbar-thumb { background: var(--tag-bg); border-radius: 4px; }
  .editor::placeholder { color: var(--muted); opacity: .65; }

  .foot {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
    font-size: 10.5px;
    color: var(--muted);
    flex: none;
    min-height: 18px;
  }
  .foot-left {
    display: flex;
    align-items: center;
    gap: 5px;
    min-width: 0;
    overflow: hidden;
  }
  .dots {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    opacity: .22;
    transition: opacity 150ms ease;
  }
  .sheet:hover .dots, .sheet.is-editing .dots { opacity: 1; }
  .dot {
    width: 10px; height: 10px;
    border-radius: 99px;
    border: 1.5px solid transparent;
    padding: 0;
    cursor: pointer;
    transition: transform 120ms ease;
  }
  .dot:hover { transform: scale(1.2); }
  .dot.on { border-color: var(--ink); }
  .dot[data-c="butter"] { background: #e6c667; }
  .dot[data-c="sage"] { background: #6cc99b; }
  .dot[data-c="mist"] { background: #89aecb; }
  .dot[data-c="blush"] { background: #e396a3; }
  .dot[data-c="lavender"] { background: #b5a3e8; }
  .dot[data-c="paper"] { background: #b8b5ad; }

  .tags { display: flex; gap: 4px; overflow: hidden; }
  .tag {
    padding: 0 5px;
    border-radius: 4px;
    background: var(--tag-bg);
    white-space: nowrap;
  }
  .foot-right {
    display: flex;
    align-items: center;
    gap: 6px;
    flex: none;
  }
  .status-txt { font-size: 10.5px; color: var(--muted); white-space: nowrap; }
  .status-txt.err { color: #f87171; }

  .quick-wrap {
    flex: 1;
    min-height: 0;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  .quick-box {
    flex: 1;
    min-height: 44px;
    width: 100%;
    border: 1px dashed var(--bd);
    border-radius: 6px;
    outline: none;
    resize: none;
    overflow-x: hidden;
    overflow-y: auto;
    overflow-wrap: anywhere;
    word-break: break-word;
    background: var(--hover);
    color: var(--ink);
    font: inherit;
    font-size: 12.5px;
    line-height: 1.5;
    padding: 7px 9px;
  }
  .quick-box:focus { border-style: solid; border-color: var(--accent); }
  .quick-box::placeholder { color: var(--muted); opacity: .75; }
  .quick-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
  }
  .quick-bar .dots { opacity: .9; }
</style>
<div class="sheet" id="sheet" data-pattern="plain">
  <div class="head" id="head">
    <input class="title-input" id="titleInput" type="text" maxlength="120" />
    <div class="head-tools">
      <span class="progress-pill" id="prog" hidden></span>
      <button class="mini-btn edit-btn" id="editBtn" type="button"></button>
    </div>
  </div>
  <div class="bar-track" id="track" hidden><div class="bar-fill" id="fill"></div></div>
  <div class="body" id="body"></div>
  <textarea class="editor" id="editor" hidden></textarea>
  <div class="quick-wrap" id="quickWrap" hidden>
    <textarea class="quick-box" id="quickBox"></textarea>
    <div class="quick-bar">
      <div class="dots" id="quickDots"></div>
      <button class="mini-btn active" id="quickSubmit" type="button"></button>
    </div>
  </div>
  <div class="foot" id="foot">
    <div class="foot-left">
      <div class="dots" id="colorDots"></div>
      <div class="tags" id="tags"></div>
    </div>
    <div class="foot-right">
      <button class="mini-btn" id="todoBtn" type="button" hidden></button>
      <span class="status-txt" id="stamp"></span>
    </div>
  </div>
</div>
<script>
  const $ = (id) => document.getElementById(id)
  const COLORS = ['butter', 'sage', 'mist', 'blush', 'lavender', 'paper']
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
  function inlineFmt(str) {
    let out = esc(str)
    out = out.replace(/`([^`]+)`/g, '<code>$1</code>')
    out = out.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    return out
  }

  let seq = 0
  const pending = new Map()
  function callHost(method, path, body, refresh = true) {
    return new Promise((resolve, reject) => {
      const id = ++seq
      const timer = setTimeout(() => {
        pending.delete(id)
        reject(new Error('timeout'))
      }, 10000)
      pending.set(id, { resolve, reject, timer })
      parent.postMessage({ type: 'ihub:cell-action', id, method, path, body, refresh }, '*')
    })
  }

  const state = {
    empty: true,
    id: null,
    title: '',
    content: '',
    color: 'butter',
    pattern: 'plain',
    tags: [],
    stamp: '',
    editing: false,
    dirty: false,
    rev: 0,
    saving: 0,
    savedAt: 0,
    shownUpdatedAt: 0,
    quickColor: 'butter',
    labels: {
      edit: 'Edit',
      done: 'Done',
      titlePlaceholder: 'Title…',
      bodyPlaceholder: 'Write a note…',
      addTodo: '+ Task',
      saving: 'Saving…',
      saved: 'Saved',
      saveErr: 'Save failed',
      quickPlaceholder: 'Jot down a note…',
      quickSubmit: 'Stick to wall',
    },
  }

  let saveTimer = null
  let savedFlashTimer = null
  let quickErrTimer = null
  let writeChain = Promise.resolve()

  function enqueueWrite(task) {
    const run = writeChain.then(task, task)
    writeChain = run.catch(() => {})
    return run
  }

  function markDirty() {
    state.rev++
    state.dirty = true
  }

  function setStatus(text, isErr = false) {
    const el = $('stamp')
    el.textContent = text
    el.classList.toggle('err', isErr)
  }

  function flashSaved() {
    clearTimeout(savedFlashTimer)
    setStatus(state.labels.saved)
    savedFlashTimer = setTimeout(() => {
      if (state.saving === 0 && !state.dirty) setStatus(state.stamp || '')
    }, 1500)
  }

  function computeChecklist(text) {
    const lines = String(text || '').split(/\r?\n/)
    let total = 0, done = 0
    for (const raw of lines) {
      const m = raw.match(/^\s*[-*]\s*\[([ xX])\]\s*(.*)$/)
      if (m) {
        total++
        if (m[1].toLowerCase() === 'x') done++
      }
    }
    return { total, done }
  }

  function renderDots(container, current, onPick) {
    container.innerHTML = COLORS.map((c) =>
      `<button type="button" class="dot ${c === current ? 'on' : ''}" data-c="${c}" title="${c}" aria-label="${c}"></button>`
    ).join('')
    container.querySelectorAll('.dot').forEach((btn) => {
      btn.addEventListener('click', (e) => {
        e.stopPropagation()
        onPick(btn.dataset.c)
      })
    })
  }

  function pickQuickColor(c) {
    state.quickColor = c
    document.body.dataset.color = c
    renderDots($('quickDots'), state.quickColor, pickQuickColor)
  }

  function renderProgress() {
    const chk = computeChecklist(state.content)
    if (chk.total > 0) {
      $('prog').hidden = false
      $('prog').textContent = `${chk.done}/${chk.total}`
      $('track').hidden = false
      $('fill').style.width = `${Math.round((chk.done / chk.total) * 100)}%`
    } else {
      $('prog').hidden = true
      $('track').hidden = true
    }
  }

  function renderBody() {
    const rawText = String(state.content || '')
    if (!rawText.trim()) {
      $('body').innerHTML = `<div class="placeholder-hint">${esc(state.labels.bodyPlaceholder)}</div>`
      return
    }
    const lines = rawText.split(/\r?\n/)
    const html = []
    lines.forEach((raw, idx) => {
      const m = raw.match(/^\s*[-*]\s*\[([ xX])\]\s*(.*)$/)
      if (m) {
        const done = m[1].toLowerCase() === 'x'
        html.push(
          `<div class="chk ${done ? 'done' : ''}" data-line="${idx}" role="checkbox" aria-checked="${done}">` +
          `<span class="box">${done ? '✓' : ''}</span><span class="txt">${inlineFmt(m[2])}</span></div>`
        )
      } else if (!raw.trim()) {
        html.push('<div style="height:4px"></div>')
      } else {
        html.push(`<div class="line">${inlineFmt(raw)}</div>`)
      }
    })
    $('body').innerHTML = html.join('')
  }

  function setEditing(on) {
    if (state.empty) return
    state.editing = on
    $('sheet').classList.toggle('is-editing', on)
    $('body').hidden = on
    $('editor').hidden = !on
    $('todoBtn').hidden = !on
    $('editBtn').textContent = on ? state.labels.done : state.labels.edit
    $('editBtn').classList.toggle('active', on)
    if (on) {
      $('editor').value = state.content
      $('editor').focus()
      const end = $('editor').value.length
      $('editor').setSelectionRange(end, end)
    } else {
      renderBody()
      renderProgress()
      if (state.dirty) {
        void persistNow(true)
      }
    }
  }

  function persistNow(refresh = true) {
    if (state.empty || !state.id) return Promise.resolve()
    clearTimeout(saveTimer)
    saveTimer = null
    const noteId = state.id
    const rev = state.rev
    const payload = {
      title: state.title,
      content: state.content,
      color: state.color,
    }
    state.saving++
    setStatus(state.labels.saving)
    return enqueueWrite(async () => {
      try {
        const res = await callHost('POST', `/api/sticky-notes/notes/${noteId}/update`, payload, refresh)
        if (res && res.note && state.id === noteId) {
          if (typeof res.note.updated_at === 'number') {
            state.savedAt = Math.max(state.savedAt, res.note.updated_at)
            state.stamp = formatStamp(res.note.updated_at) || state.stamp
          }
          if (state.rev === rev) state.dirty = false
        }
      } catch {
        if (state.id === noteId && state.rev === rev) state.dirty = true
        setStatus(state.labels.saveErr, true)
      } finally {
        state.saving = Math.max(0, state.saving - 1)
        if (state.saving === 0 && !state.dirty) flashSaved()
      }
    })
  }

  function scheduleSave(refresh = false) {
    markDirty()
    clearTimeout(saveTimer)
    saveTimer = setTimeout(() => {
      void persistNow(refresh)
    }, 450)
  }

  function formatStamp(ts) {
    const n = Number(ts)
    if (!n) return ''
    const d = new Date(n * 1000)
    if (Number.isNaN(d.getTime())) return ''
    const pad = (x) => String(x).padStart(2, '0')
    return `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
  }

  function toggleCheckLine(idx) {
    if (state.empty || !state.id) return Promise.resolve()
    const lines = String(state.content || '').split(/\r?\n/)
    if (idx < 0 || idx >= lines.length) return Promise.resolve()
    const m = lines[idx].match(/^(\s*[-*]\s*\[)([ xX])(\]\s*.*)$/)
    if (!m) return Promise.resolve()
    lines[idx] = m[1] + (m[2].toLowerCase() === 'x' ? ' ' : 'x') + m[3]
    const noteId = state.id
    state.content = lines.join('\n')
    state.rev++
    state.dirty = true
    const rev = state.rev
    renderBody()
    renderProgress()
    state.saving++
    setStatus(state.labels.saving)
    return enqueueWrite(async () => {
      try {
        const res = await callHost('POST', `/api/sticky-notes/notes/${noteId}/toggle-check`, { line_index: idx }, true)
        if (res && res.note && state.id === noteId) {
          if (state.rev === rev) {
            state.content = res.note.content ?? state.content
            state.dirty = false
            if (!state.editing) {
              renderBody()
              renderProgress()
            }
          }
          if (typeof res.note.updated_at === 'number') {
            state.savedAt = Math.max(state.savedAt, res.note.updated_at)
            state.stamp = formatStamp(res.note.updated_at) || state.stamp
          }
        }
      } catch {
        if (state.id === noteId && state.rev === rev) state.dirty = true
        setStatus(state.labels.saveErr, true)
      } finally {
        state.saving = Math.max(0, state.saving - 1)
        if (state.saving === 0 && !state.dirty) flashSaved()
      }
    })
  }

  function pickColor(c) {
    if (state.empty || !state.id || c === state.color) return Promise.resolve()
    state.color = c
    document.body.dataset.color = c
    renderDots($('colorDots'), state.color, pickColor)
    markDirty()
    return persistNow(true)
  }

  async function createQuickNote() {
    const text = $('quickBox').value.trim()
    if (!text) {
      $('quickBox').focus()
      return
    }
    const lines = text.split(/\r?\n/)
    const title = lines.length > 1 ? lines[0].trim().slice(0, 60) : ''
    const content = lines.length > 1 ? lines.slice(1).join('\n').trim() : text
    $('quickSubmit').disabled = true
    try {
      await callHost('POST', '/api/sticky-notes/notes', {
        title,
        content,
        color: state.quickColor,
        on_wall: true,
      }, true)
      $('quickBox').value = ''
    } catch {
      clearTimeout(quickErrTimer)
      $('quickSubmit').textContent = state.labels.saveErr
      quickErrTimer = setTimeout(() => {
        if (state.empty) $('quickSubmit').textContent = state.labels.quickSubmit
      }, 1600)
    } finally {
      $('quickSubmit').disabled = false
    }
  }

  $('titleInput').addEventListener('input', (e) => {
    state.title = e.target.value
    scheduleSave(false)
  })
  $('titleInput').addEventListener('blur', () => {
    if (state.dirty) void persistNow(true)
  })
  $('titleInput').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      e.preventDefault()
      setEditing(true)
    }
  })

  $('editBtn').addEventListener('click', (e) => {
    e.stopPropagation()
    setEditing(!state.editing)
  })

  $('body').addEventListener('click', (e) => {
    const chk = e.target.closest('.chk')
    if (chk) {
      e.stopPropagation()
      void toggleCheckLine(Number(chk.dataset.line))
      return
    }
    setEditing(true)
  })

  $('editor').addEventListener('input', (e) => {
    state.content = e.target.value
    renderProgress()
    scheduleSave(false)
  })
  $('editor').addEventListener('blur', (e) => {
    if (e.relatedTarget === $('todoBtn') || e.relatedTarget === $('editBtn')) return
    setEditing(false)
  })
  $('editor').addEventListener('keydown', (e) => {
    if (e.key === 'Escape' || ((e.metaKey || e.ctrlKey) && e.key === 'Enter')) {
      e.preventDefault()
      setEditing(false)
    }
  })

  $('todoBtn').addEventListener('mousedown', (e) => e.preventDefault())
  $('todoBtn').addEventListener('click', () => {
    const ed = $('editor')
    const val = ed.value
    const prefix = val.length > 0 && !val.endsWith('\n') ? '\n- [ ] ' : '- [ ] '
    ed.value = val + prefix
    state.content = ed.value
    ed.focus()
    ed.setSelectionRange(ed.value.length, ed.value.length)
    renderProgress()
    scheduleSave(false)
  })

  $('quickSubmit').addEventListener('click', () => void createQuickNote())
  $('quickBox').addEventListener('keydown', (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
      e.preventDefault()
      void createQuickNote()
    }
  })

  function paintNoteDom() {
    const editing = state.editing
    document.body.dataset.color = state.color
    $('sheet').dataset.pattern = state.pattern || 'plain'
    $('quickWrap').hidden = true
    $('head').style.display = 'flex'
    $('foot').style.display = 'flex'
    $('body').hidden = editing
    $('editor').hidden = !editing
    $('todoBtn').hidden = !editing
    $('sheet').classList.toggle('is-editing', editing)
    $('titleInput').value = state.title
    $('titleInput').placeholder = state.labels.titlePlaceholder
    $('editor').placeholder = state.labels.bodyPlaceholder
    $('editBtn').textContent = editing ? state.labels.done : state.labels.edit
    $('editBtn').classList.toggle('active', editing)
    $('todoBtn').textContent = state.labels.addTodo
    renderProgress()
    renderBody()
    renderDots($('colorDots'), state.color, pickColor)
    $('tags').innerHTML = state.tags.slice(0, 2).map((x) => `<span class="tag">#${esc(x)}</span>`).join('')
    setStatus(state.stamp)
  }

  function syncNote(noteId) {
    if (!noteId) return Promise.resolve()
    return callHost('POST', `/api/sticky-notes/notes/${noteId}/sync`, {}, false)
      .then((res) => {
        const note = res && res.note
        if (!note || state.empty || state.id !== noteId) return
        if (state.editing || state.dirty || state.saving > 0) return
        const isFocused = document.activeElement === $('titleInput') ||
          document.activeElement === $('editor') ||
          document.activeElement === $('quickBox')
        if (isFocused) return
        const updated = Number(note.updated_at) || 0
        const nextTitle = note.title || ''
        const nextContent = note.content || ''
        const nextColor = note.color || 'butter'
        const nextPattern = note.pattern || 'plain'
        const nextTags = note.tags || []
        const same = nextTitle === state.title && nextContent === state.content &&
          nextColor === state.color && nextPattern === state.pattern &&
          JSON.stringify(nextTags) === JSON.stringify(state.tags)
        if (same) {
          state.shownUpdatedAt = Math.max(state.shownUpdatedAt, updated)
          state.savedAt = Math.max(state.savedAt, updated)
          return
        }
        if (updated && updated < state.savedAt - 0.001) return
        state.title = nextTitle
        state.content = nextContent
        state.color = nextColor
        state.pattern = nextPattern
        state.tags = nextTags
        state.stamp = formatStamp(note.updated_at) || state.stamp
        state.shownUpdatedAt = updated
        state.savedAt = Math.max(state.savedAt, updated)
        paintNoteDom()
      })
      .catch(() => {})
  }

  function paint(msg) {
    const d = msg.data || {}
    document.body.classList.toggle('light', msg.theme === 'light')
    if (d.labels) Object.assign(state.labels, d.labels)

    const isFocused = document.activeElement === $('titleInput') ||
      document.activeElement === $('editor') ||
      document.activeElement === $('quickBox')
    const sameNote = !d.empty && d.id != null && d.id === state.id

    // Never clobber an active edit or in-flight save for the same note.
    if (sameNote && (state.editing || state.dirty || state.saving > 0 || isFocused)) {
      return
    }

    // The host's wall cache can briefly push a snapshot from before our own save. Ignore it
    // instead of flashing the old content back; a newer snapshot from another editor still passes.
    const parsed = msg.cell && msg.cell.updated_at ? Date.parse(msg.cell.updated_at) : NaN
    const cellEpoch = Number.isFinite(parsed) ? parsed / 1000 : 0
    const incomingAt = typeof d.updated_at === 'number' ? d.updated_at : cellEpoch
    if (sameNote && state.savedAt && incomingAt && incomingAt < state.savedAt - 0.001) {
      const matchesSaved = (d.rawTitle ?? d.title ?? '') === state.title &&
        (d.content ?? '') === state.content &&
        (d.color || 'butter') === state.color
      if (!matchesSaved) return
    }

    state.empty = Boolean(d.empty)
    $('sheet').dataset.pattern = d.pattern || 'plain'

    if (state.empty) {
      clearTimeout(saveTimer)
      clearTimeout(quickErrTimer)
      saveTimer = null
      state.id = null
      state.editing = false
      state.dirty = false
      state.savedAt = 0
      state.shownUpdatedAt = 0
      $('sheet').classList.remove('is-editing')
      document.body.dataset.color = state.quickColor || d.color || 'butter'
      $('head').style.display = 'none'
      $('track').hidden = true
      $('body').hidden = true
      $('editor').hidden = true
      $('foot').style.display = 'none'
      $('quickWrap').hidden = false
      $('quickBox').placeholder = state.labels.quickPlaceholder
      $('quickSubmit').textContent = state.labels.quickSubmit
      renderDots($('quickDots'), state.quickColor, pickQuickColor)
      return
    }

    if (state.id !== d.id) {
      clearTimeout(saveTimer)
      saveTimer = null
      state.savedAt = 0
    }
    state.id = d.id
    state.title = d.rawTitle ?? d.title ?? ''
    state.content = d.content ?? ''
    state.color = d.color || 'butter'
    state.pattern = d.pattern || 'plain'
    state.tags = d.tags || []
    state.stamp = d.stamp || ''
    state.editing = false
    state.dirty = false
    state.shownUpdatedAt = incomingAt || 0
    if (incomingAt) state.savedAt = Math.max(state.savedAt, incomingAt)

    paintNoteDom()
    void syncNote(state.id)
  }

  addEventListener('message', (e) => {
    const m = e.data
    if (!m || typeof m !== 'object') return
    if (m.type === 'ihub:cell') {
      paint(m)
    } else if (m.type === 'ihub:cell-action-result') {
      const entry = pending.get(m.id)
      if (!entry) return
      clearTimeout(entry.timer)
      pending.delete(m.id)
      if (m.ok) entry.resolve(m.data)
      else entry.reject(new Error(m.error || 'action failed'))
    }
  })
</script>
"""


def _wall_labels() -> dict[str, str]:
    return {
        "edit": t("wall.edit"),
        "done": t("wall.done"),
        "titlePlaceholder": t("wall.title_placeholder"),
        "bodyPlaceholder": t("wall.body_placeholder"),
        "addTodo": t("wall.add_todo"),
        "saving": t("wall.saving"),
        "saved": t("wall.saved"),
        "saveErr": t("wall.save_err"),
        "quickPlaceholder": t("wall.quick_placeholder"),
        "quickSubmit": t("wall.quick_submit"),
    }


def _format_stamp(ts: float) -> str:
    try:
        return time.strftime("%m-%d %H:%M", time.localtime(ts))
    except Exception:
        return ""


# ---- Dynamic Wall Tiles Producer ---------------------------------------------


def _tiles() -> list[dict[str, Any]]:
    cfg = read_plugin_config()
    notes = _get_store().wall_notes(limit=int(cfg["max_wall_notes"]))
    if not notes:
        return [
            {
                "id": "sticky-notes.board",
                "zone": "todo",
                "order": 20,
                "title": t("tile.board.title"),
                "source": "sticky-notes",
                "stale_after": 120,
                "refresh": 10,
                "href": "/?tool=sticky-notes",
                "group": "sticky-notes",
                "span": "sm",
                "fetch": _fetch_tiles,
            }
        ]

    specs: list[dict[str, Any]] = []
    for idx, note in enumerate(notes):
        raw_title = note["title"] or note["preview"] or t("tile.untitled")
        specs.append(
            {
                "id": f"sticky-notes.note.{note['id']}",
                "zone": "todo",
                "order": 20 + idx,
                "title": clip(raw_title, 16),
                "source": "sticky-notes",
                "stale_after": 120,
                "refresh": 10,
                "href": f"/?tool=sticky-notes&note={note['id']}",
                "group": "sticky-notes",
                "span": note["span"],
                "params": {"note_id": note["id"]},
                "fetch": _fetch_tiles,
            }
        )
    return specs


def _fetch_tiles(specs: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    store = _get_store()
    labels = _wall_labels()
    out: dict[str, dict[str, Any]] = {}
    for spec in specs:
        cid = spec["id"]
        note_id = (spec.get("params") or {}).get("note_id")
        if note_id is None:
            out[cid] = ok(
                summary=t("tile.empty_summary"),
                status="ok",
                updated_at=time.time(),
                embed={
                    "html": WALL_CARD_HTML,
                    "data": {
                        "empty": True,
                        "color": "butter",
                        "pattern": "dots",
                        "emptyTitle": t("tile.empty_summary"),
                        "emptyHint": t("tile.empty_hint"),
                        "labels": labels,
                    },
                },
            )
            continue

        note = store.get_note(int(note_id))
        if note is None or note["archived"] or not note["on_wall"]:
            out[cid] = ok(
                summary=t("tile.empty_summary"),
                status="ok",
                updated_at=time.time(),
                embed={
                    "html": WALL_CARD_HTML,
                    "data": {
                        "empty": True,
                        "color": "paper",
                        "pattern": "plain",
                        "emptyTitle": t("tile.empty_summary"),
                        "emptyHint": t("tile.empty_hint"),
                        "labels": labels,
                    },
                },
            )
            continue

        chk = note["checklist"]
        if chk["total"] > 0:
            summary = t("tile.checklist_summary", done=chk["done"], total=chk["total"])
        else:
            summary = clip(note["preview"] or note["title"] or t("tile.untitled"), 80)

        out[cid] = ok(
            summary=summary,
            status="ok",
            # updated_at is the freshness clock of the fetch contract ("last successful sync"), not
            # the note's edit time: an unchanged note is still fresh data every refresh. The edit
            # time stays in embed.data.updated_at for the card's stamp/conflict check.
            updated_at=time.time(),
            embed={
                "html": WALL_CARD_HTML,
                "data": {
                    "empty": False,
                    "id": note["id"],
                    "title": note["title"] or t("tile.untitled"),
                    "rawTitle": note["title"],
                    "content": note["content"],
                    "color": note["color"],
                    "pattern": note["pattern"],
                    "tags": note["tags"],
                    "checklist": chk,
                    "updated_at": note["updated_at"],
                    "stamp": _format_stamp(note["updated_at"]),
                    "labels": labels,
                },
            },
        )
    return out


# ---- HTTP routes -------------------------------------------------------------


def _route_list(
    q: str = "",
    color: str = "",
    on_wall: bool = False,
    archived: bool = False,
    limit: int = 100,
) -> dict[str, Any]:
    data = _get_store().list_notes(
        q=q,
        color=color,
        on_wall=True if on_wall else None,
        archived=archived,
        limit=limit,
    )
    return {"ok": True, **data}


def _route_create(payload) -> dict[str, Any]:
    title = str(getattr(payload, "title", "") or "")
    content = str(getattr(payload, "content", "") or "")
    if not title.strip() and not content.strip():
        raise ToolError(t("err.empty"))
    note = _get_store().create_note(
        title=title,
        content=content,
        color=getattr(payload, "color", None),
        pattern=getattr(payload, "pattern", None),
        on_wall=bool(getattr(payload, "on_wall", True)),
        span=getattr(payload, "span", None),
        tags=list(getattr(payload, "tags", None) or []),
    )
    return {"ok": True, "note": note}


def _route_update(note_id: str, payload) -> dict[str, Any]:
    nid = _parse_id(note_id)
    note = _get_store().update_note(
        nid,
        title=getattr(payload, "title", None),
        content=getattr(payload, "content", None),
        color=getattr(payload, "color", None),
        pattern=getattr(payload, "pattern", None),
        on_wall=getattr(payload, "on_wall", None),
        span=getattr(payload, "span", None),
        pinned=getattr(payload, "pinned", None),
        archived=getattr(payload, "archived", None),
        tags=getattr(payload, "tags", None),
    )
    if note is None:
        raise ToolError(t("err.not_found", note_id=note_id))
    return {"ok": True, "note": note}


def _route_sync(note_id: str) -> dict[str, Any]:
    """Latest saved state for one note, used by a wall card to bypass the dashboard cache."""
    note = _get_store().get_note(_parse_id(note_id))
    if note is None:
        raise ToolError(t("err.not_found", note_id=note_id))
    return {"ok": True, "note": note}


def _route_toggle_check(note_id: str, payload) -> dict[str, Any]:
    nid = _parse_id(note_id)
    line_index = int(getattr(payload, "line_index", -1))
    note = _get_store().toggle_check(nid, line_index)
    if note is None:
        raise ToolError(t("err.not_found", note_id=note_id))
    return {"ok": True, "note": note}


def _route_delete(note_id: str) -> dict[str, Any]:
    nid = _parse_id(note_id)
    if not _get_store().delete_note(nid):
        raise ToolError(t("err.not_found", note_id=note_id))
    return {"ok": True, "deleted": nid}


def _route_status() -> dict[str, Any]:
    data = _get_store().list_notes(limit=1)
    return {
        "ok": True,
        "counts": data["counts"],
        "config": read_plugin_config(),
        "theme": host_theme(),
    }


def _route_asset(name: str):
    media = _ALLOWED_ASSETS.get(name)
    if not media:
        raise ToolError(t("err.bad_asset"))
    path = _PANEL_DIR / name
    if not path.is_file():
        raise ToolError(t("err.bad_asset"))
    return Response(
        content=path.read_text(encoding="utf-8"),
        media_type=media,
        headers={"Cache-Control": "no-store"},
    )


# ---- MCP face ----------------------------------------------------------------


def mcp_list(q: str = "", on_wall: bool = False, limit: int = 20) -> dict[str, Any]:
    data = _get_store().list_notes(q=q, on_wall=True if on_wall else None, limit=limit)
    return {"ok": True, **data}


def mcp_create(content: str, title: str = "", color: str = "butter", on_wall: bool = True) -> dict[str, Any]:
    if not (title or "").strip() and not (content or "").strip():
        raise ToolError(t("err.empty"))
    note = _get_store().create_note(title=title, content=content, color=color, on_wall=on_wall)
    return {"ok": True, "note": note}


def mcp_update(
    note_id: int,
    title: str | None = None,
    content: str | None = None,
    color: str | None = None,
    on_wall: bool | None = None,
) -> dict[str, Any]:
    note = _get_store().update_note(int(note_id), title=title, content=content, color=color, on_wall=on_wall)
    if note is None:
        raise ToolError(t("err.not_found", note_id=note_id))
    return {"ok": True, "note": note}


def mcp_delete(note_id: int) -> dict[str, Any]:
    if not _get_store().delete_note(int(note_id)):
        raise ToolError(t("err.not_found", note_id=note_id))
    return {"ok": True, "deleted": int(note_id)}


# ---- CLI face ----------------------------------------------------------------


def _cli_list(q: str = "", json_out: bool = False):
    data = _get_store().list_notes(q=q or "", limit=50)
    if json_out:
        return {"ok": True, **data}
    if not data["items"]:
        print(t("cli.msg.empty"))
        return 0
    for note in data["items"]:
        wall_mark = "W" if note["on_wall"] else " "
        title = note["title"] or clip(note["preview"], 48)
        print(f"[{wall_mark}] #{note['id']:<4} ({note['color']:<8}) {title}")
    return 0


def _cli_new(content: list[str], title: str = "", color: str = "butter", json_out: bool = False):
    text = " ".join(content).strip()
    if not text and not title.strip():
        raise ToolError(t("err.empty"))
    note = _get_store().create_note(title=title, content=text, color=color, on_wall=True)
    if json_out:
        return {"ok": True, "note": note}
    print(t("cli.msg.created", note_id=note["id"]))
    return 0


def _cli_wall(note_id: int, json_out: bool = False):
    store = _get_store()
    existing = store.get_note(int(note_id))
    if existing is None:
        raise ToolError(t("err.not_found", note_id=note_id))
    updated = store.update_note(int(note_id), on_wall=not existing["on_wall"])
    if json_out:
        return {"ok": True, "note": updated}
    key = "cli.msg.wall_on" if updated["on_wall"] else "cli.msg.wall_off"
    print(t(key, note_id=note_id))
    return 0


def _cli_archive(note_id: int, json_out: bool = False):
    updated = _get_store().update_note(int(note_id), archived=True)
    if updated is None:
        raise ToolError(t("err.not_found", note_id=note_id))
    if json_out:
        return {"ok": True, "note": updated}
    print(t("cli.msg.archived", note_id=note_id))
    return 0


def _cli_delete(note_id: int, json_out: bool = False):
    if not _get_store().delete_note(int(note_id)):
        raise ToolError(t("err.not_found", note_id=note_id))
    if json_out:
        return {"ok": True, "deleted": int(note_id)}
    print(t("cli.msg.deleted", note_id=note_id))
    return 0


def _status() -> str:
    try:
        counts = _get_store().list_notes(limit=1)["counts"]
        if counts["active"] == 0:
            return t("status.empty")
        return t("status.active", wall=counts["wall"], active=counts["active"])
    except Exception:
        return ""


TOOL_META = {
    "ready": lambda: True,
    "status": _status,
    "tiles": _tiles,
}
