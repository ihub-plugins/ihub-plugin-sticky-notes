package main

import (
	"encoding/json"
	"io"
	"log"
	"net/http"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"

	kit "ihub-plugin-sticky-notes/kit"
)

var globalStore *stickyStore

func getStore() *stickyStore {
	if globalStore == nil {
		s, err := newStickyStore("")
		if err != nil {
			panic(err)
		}
		globalStore = s
	}
	return globalStore
}

func wallLabels(locale string) map[string]any {
	return map[string]any{
		"edit":             tr(locale, "wall.edit", nil),
		"done":             tr(locale, "wall.done", nil),
		"titlePlaceholder": tr(locale, "wall.title_placeholder", nil),
		"bodyPlaceholder":  tr(locale, "wall.body_placeholder", nil),
		"addTodo":          tr(locale, "wall.add_todo", nil),
		"saving":           tr(locale, "wall.saving", nil),
		"saved":            tr(locale, "wall.saved", nil),
		"saveErr":          tr(locale, "wall.save_err", nil),
		"quickPlaceholder": tr(locale, "wall.quick_placeholder", nil),
		"quickSubmit":      tr(locale, "wall.quick_submit", nil),
	}
}

func formatStamp(ts float64) string {
	t := time.Unix(int64(ts), 0).In(time.Local)
	return t.Format("01-02 15:04")
}

func parseNoteID(raw string, locale string) (int64, bool) {
	id, err := strconv.ParseInt(raw, 10, 64)
	return id, err == nil
}

func writeNotFound(w http.ResponseWriter, locale string, rawID string) {
	kit.WriteJSON(w, http.StatusBadRequest, map[string]any{"ok": false, "error": tr(locale, "err.not_found", map[string]any{"note_id": rawID})})
}

func NewHandler() http.Handler {
	mux := http.NewServeMux()

	mux.HandleFunc("GET /api/settings", func(w http.ResponseWriter, r *http.Request) {
		kit.WriteJSON(w, http.StatusOK, map[string]any{"ok": true, "settings": map[string]any{"ui_language": kit.ConfiguredLocale()}})
	})

	mux.HandleFunc("GET /tile/cells", func(w http.ResponseWriter, r *http.Request) {
		locale := kit.Locale(r)
		cfg := readPluginConfig()
		maxWall := 8
		if v, ok := cfg["max_wall_notes"].(int); ok {
			maxWall = v
		}
		notes, _ := getStore().WallNotes(maxWall)
		labels := wallLabels(locale)
		now := time.Now().Unix()
		cells := []kit.Cell{}

		if len(notes) == 0 {
			cells = append(cells, kit.Cell{
				ID: "sticky-notes.board", Zone: "todo", Order: 20, Title: tr(locale, "tile.board.title", nil),
				Source: "sticky-notes", StaleAfter: 120, Href: "/?tool=sticky-notes", Status: "ok",
				Summary: tr(locale, "tile.empty_summary", nil), UpdatedAt: now,
				Embed: &kit.CellEmbed{HTML: wallCardHTML, Data: map[string]any{
					"empty": true, "color": "butter", "pattern": "dots",
					"emptyTitle": tr(locale, "tile.empty_summary", nil), "emptyHint": tr(locale, "tile.empty_hint", nil),
					"labels": labels,
				}},
			})
			kit.WriteJSON(w, http.StatusOK, map[string]any{"cells": cells})
			return
		}

		for i, summaryNote := range notes {
			nid := intVal(summaryNote["id"])
			noteMap, err := getStore().GetNote(int64(nid))
			cellID := "sticky-notes.note." + anyIntStr(nid)
			rawTitle := strVal(summaryNote["title"])
			if rawTitle == "" {
				rawTitle = strVal(summaryNote["preview"])
			}
			if rawTitle == "" {
				rawTitle = tr(locale, "tile.untitled", nil)
			}
			zone := "todo"
			href := "/?tool=sticky-notes&note=" + anyIntStr(nid)
			cell := kit.Cell{
				ID: cellID, Zone: zone, Order: 20 + i, Title: clip(rawTitle, 16), Source: "sticky-notes",
				StaleAfter: 120, Href: href, Status: "ok", UpdatedAt: now,
			}
			if err != nil || noteMap == nil || boolVal(noteMap["archived"]) || !boolVal(noteMap["on_wall"]) {
				cell.Summary = tr(locale, "tile.empty_summary", nil)
				cell.Embed = &kit.CellEmbed{HTML: wallCardHTML, Data: map[string]any{
					"empty": true, "color": "paper", "pattern": "plain",
					"emptyTitle": tr(locale, "tile.empty_summary", nil), "emptyHint": tr(locale, "tile.empty_hint", nil),
					"labels": labels,
				}}
				cells = append(cells, cell)
				continue
			}
			chk := mapMap(noteMap["checklist"])
			chkTotal, _ := strconv.Atoi(anyIntStr(chk["total"]))
			chkDone, _ := strconv.Atoi(anyIntStr(chk["done"]))
			var summary string
			if chkTotal > 0 {
				summary = tr(locale, "tile.checklist_summary", map[string]any{"done": chkDone, "total": chkTotal})
			} else {
				s := firstNonEmptyStr(strVal(noteMap["preview"]), strVal(noteMap["title"]), tr(locale, "tile.untitled", nil))
				summary = clip(s, 80)
			}
			cell.Summary = clip(summary, 80)
			title := strVal(noteMap["title"])
			if title == "" {
				title = tr(locale, "tile.untitled", nil)
			}
			tags, _ := noteMap["tags"].([]string)
			if tags == nil {
				tags = []string{}
			}
			cell.Embed = &kit.CellEmbed{HTML: wallCardHTML, Data: map[string]any{
				"empty": false, "id": noteMap["id"], "title": title, "rawTitle": noteMap["title"],
				"content": noteMap["content"], "color": noteMap["color"], "pattern": noteMap["pattern"],
				"tags": tags, "checklist": chk, "updated_at": noteMap["updated_at"],
				"stamp": formatStamp(numFloat(noteMap["updated_at"])), "labels": labels,
			}}
			cells = append(cells, cell)
		}
		kit.WriteJSON(w, http.StatusOK, map[string]any{"cells": cells})
	})

	mux.HandleFunc("GET /api/sticky-notes/notes", func(w http.ResponseWriter, r *http.Request) {
		locale := kit.Locale(r)
		q := r.URL.Query()
		limit := 100
		if n, err := strconv.Atoi(q.Get("limit")); err == nil {
			limit = n
		}
		var onWall *bool
		if q.Get("on_wall") == "true" || q.Get("on_wall") == "1" {
			b := true
			onWall = &b
		}
		archived := q.Get("archived") == "true" || q.Get("archived") == "1"
		data, err := getStore().ListNotes(q.Get("q"), q.Get("color"), onWall, archived, limit)
		if err != nil {
			kit.WriteJSON(w, http.StatusInternalServerError, map[string]any{"ok": false, "error": err.Error()})
			return
		}
		rawItems, _ := data["items"].([]map[string]any)
		var textLines []string
		for _, item := range rawItems {
			title := stringsTrim(strVal(item["title"]))
			preview := stringsTrim(strVal(item["preview"]))
			content := strVal(item["content"])
			if title == "" {
				title = clip(preview, 32)
			}
			if title == "" {
				title = tr(locale, "tile.untitled", nil)
			}
			chk := mapMap(item["checklist"])
			chkTotal := intVal(chk["total"])
			chkDone := intVal(chk["done"])
			badge := strVal(item["color"])
			if chkTotal > 0 {
				badge = anyIntStr(chkDone) + "/" + anyIntStr(chkTotal)
			}
			item["subtitle"] = clip(preview, 80)
			item["badge"] = badge
			item["copy"] = stringsTrim(content)
			if item["copy"] == "" {
				item["copy"] = title
			}
			item["detail"] = "# " + title + "\n\n" + content
			textLines = append(textLines, "["+anyIntStr(intVal(item["id"]))+"] "+title+" — "+clip(preview, 60))
		}
		textOut := strings.Join(textLines, "\n")
		if textOut == "" {
			if kit.IsZh(locale) {
				textOut = "没有找到匹配的便利贴。"
			} else {
				textOut = "No sticky notes found."
			}
		}
		out := map[string]any{"ok": true, "counts": data["counts"], "items": rawItems, "text": textOut}
		kit.WriteJSON(w, http.StatusOK, out)
	})

	mux.HandleFunc("POST /api/sticky-notes/notes", func(w http.ResponseWriter, r *http.Request) {
		locale := kit.Locale(r)
		var body map[string]any
		if !decodeBody(w, r, &body) {
			return
		}
		title, content := strVal(body["title"]), strVal(body["content"])
		if stringsTrim(title) == "" && stringsTrim(content) == "" {
			kit.WriteJSON(w, http.StatusBadRequest, map[string]any{"ok": false, "error": tr(locale, "err.empty", nil)})
			return
		}
		if boolVal(body["checklist"]) && stringsTrim(content) != "" {
			lines := strings.Split(content, "\n")
			for i, l := range lines {
				trimmed := strings.TrimSpace(l)
				if trimmed == "" || strings.HasPrefix(trimmed, "- [") || strings.HasPrefix(trimmed, "* [") {
					continue
				}
				lines[i] = "- [ ] " + trimmed
			}
			content = strings.Join(lines, "\n")
		}
		onWall := true
		if v, exists := body["on_wall"]; exists && v != nil {
			if b, ok := v.(bool); ok {
				onWall = b
			}
		}
		tags := []string{}
		if arr, ok := body["tags"].([]any); ok {
			for _, x := range arr {
				tags = append(tags, strVal(x))
			}
		}
		note, err := getStore().CreateNote(title, content, strVal(body["color"]), strVal(body["pattern"]), onWall, strVal(body["span"]), false, tags)
		if err != nil {
			kit.WriteJSON(w, http.StatusBadRequest, map[string]any{"ok": false, "error": tr(locale, "err.empty", nil)})
			return
		}
		preview := clip(firstNonEmptyStr(title, stringsTrim(content)), 48)
		var createdText string
		if kit.IsZh(locale) {
			createdText = "✓ 已新建便利贴 #" + anyIntStr(intVal(note["id"])) + "：" + preview
		} else {
			createdText = "✓ Created sticky note #" + anyIntStr(intVal(note["id"])) + ": " + preview
		}
		kit.WriteJSON(w, http.StatusOK, map[string]any{"ok": true, "note": note, "text": createdText})
	})

	mux.HandleFunc("POST /api/sticky-notes/notes/{note_id}/update", func(w http.ResponseWriter, r *http.Request) {
		locale := kit.Locale(r)
		rawID := r.PathValue("note_id")
		id, err := strconv.ParseInt(rawID, 10, 64)
		if err != nil {
			writeNotFound(w, locale, rawID)
			return
		}
		var body map[string]any
		if !decodeBody(w, r, &body) {
			return
		}
		note, _ := getStore().UpdateNote(id, body)
		if note == nil {
			writeNotFound(w, locale, rawID)
			return
		}
		kit.WriteJSON(w, http.StatusOK, map[string]any{"ok": true, "note": note})
	})

	mux.HandleFunc("POST /api/sticky-notes/notes/{note_id}/sync", func(w http.ResponseWriter, r *http.Request) {
		locale := kit.Locale(r)
		rawID := r.PathValue("note_id")
		id, err := strconv.ParseInt(rawID, 10, 64)
		if err != nil {
			writeNotFound(w, locale, rawID)
			return
		}
		note, _ := getStore().GetNote(id)
		if note == nil {
			writeNotFound(w, locale, rawID)
			return
		}
		kit.WriteJSON(w, http.StatusOK, map[string]any{"ok": true, "note": note})
	})

	mux.HandleFunc("POST /api/sticky-notes/notes/{note_id}/toggle-check", func(w http.ResponseWriter, r *http.Request) {
		locale := kit.Locale(r)
		rawID := r.PathValue("note_id")
		id, err := strconv.ParseInt(rawID, 10, 64)
		if err != nil {
			writeNotFound(w, locale, rawID)
			return
		}
		var body struct {
			LineIndex int `json:"line_index"`
		}
		_ = json.NewDecoder(io.LimitReader(r.Body, 4096)).Decode(&body)
		note, _ := getStore().ToggleCheck(id, body.LineIndex)
		if note == nil {
			writeNotFound(w, locale, rawID)
			return
		}
		kit.WriteJSON(w, http.StatusOK, map[string]any{"ok": true, "note": note})
	})

	mux.HandleFunc("DELETE /api/sticky-notes/notes/{note_id}", func(w http.ResponseWriter, r *http.Request) {
		locale := kit.Locale(r)
		rawID := r.PathValue("note_id")
		id, err := strconv.ParseInt(rawID, 10, 64)
		if err != nil {
			writeNotFound(w, locale, rawID)
			return
		}
		ok, _ := getStore().DeleteNote(id)
		if !ok {
			writeNotFound(w, locale, rawID)
			return
		}
		kit.WriteJSON(w, http.StatusOK, map[string]any{"ok": true, "deleted": id})
	})

	mux.HandleFunc("GET /api/sticky-notes/status", func(w http.ResponseWriter, r *http.Request) {
		data, err := getStore().ListNotes("", "", nil, false, 1)
		if err != nil {
			kit.WriteJSON(w, http.StatusInternalServerError, map[string]any{"ok": false, "error": err.Error()})
			return
		}
		kit.WriteJSON(w, http.StatusOK, map[string]any{
			"ok": true, "counts": data["counts"], "config": readPluginConfig(), "theme": hostThemeSticky(),
		})
	})

	mux.HandleFunc("GET /api/sticky-notes/assets/{name}", func(w http.ResponseWriter, r *http.Request) {
		locale := kit.Locale(r)
		media := map[string]string{"style.css": "text/css; charset=utf-8", "app.js": "application/javascript; charset=utf-8"}
		name := r.PathValue("name")
		ct, ok := media[name]
		if !ok {
			kit.WriteJSON(w, http.StatusBadRequest, map[string]any{"ok": false, "error": tr(locale, "err.bad_asset", nil)})
			return
		}
		dir := os.Getenv("IHUB_PLUGIN_DIR")
		if dir == "" {
			dir = "."
		}
		raw, err := os.ReadFile(filepath.Join(dir, "panel", name))
		if err != nil {
			kit.WriteJSON(w, http.StatusBadRequest, map[string]any{"ok": false, "error": tr(locale, "err.bad_asset", nil)})
			return
		}
		w.Header().Set("Content-Type", ct)
		w.Header().Set("Cache-Control", "no-store")
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write(raw)
	})

	return mux
}

func decodeBody(w http.ResponseWriter, r *http.Request, dst any) bool {
	if err := json.NewDecoder(io.LimitReader(r.Body, 512*1024)).Decode(dst); err != nil && err != io.EOF {
		kit.WriteJSON(w, http.StatusBadRequest, map[string]any{"ok": false, "error": err.Error()})
		return false
	}
	return true
}

func firstNonEmptyStr(vals ...string) string {
	for _, v := range vals {
		if v != "" {
			return v
		}
	}
	return ""
}

func mapMap(v any) map[string]any {
	m, _ := v.(map[string]any)
	if m == nil {
		return map[string]any{}
	}
	return m
}

func numFloat(v any) float64 {
	switch x := v.(type) {
	case float64:
		return x
	case int:
		return float64(x)
	case int64:
		return float64(x)
	default:
		return 0
	}
}

func anyIntStr(v any) string {
	switch x := v.(type) {
	case int64:
		return strconv.FormatInt(x, 10)
	case int:
		return strconv.Itoa(x)
	case float64:
		return strconv.Itoa(int(x))
	default:
		return "0"
	}
}

func intVal(v any) int {
	switch x := v.(type) {
	case int:
		return x
	case int64:
		return int(x)
	case float64:
		return int(x)
	default:
		return 0
	}
}

func boolVal(v any) bool {
	b, _ := v.(bool)
	return b
}

func stringsTrim(s string) string { return strings.TrimSpace(s) }

func main() {
	s, err := newStickyStore("")
	if err != nil {
		log.Fatal(err)
	}
	globalStore = s
	if err := kit.Run("sticky-notes", NewHandler()); err != nil {
		log.Fatal(err)
	}
}
