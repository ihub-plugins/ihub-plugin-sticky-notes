package main

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"strings"
	"testing"
)

func TestStoreCRUDAndChecklist(t *testing.T) {
	tmp := t.TempDir()
	s, err := newStickyStore(filepath.Join(tmp, "notes.db"))
	if err != nil {
		t.Fatal(err)
	}
	defer s.Close()

	note, err := s.CreateNote("购物清单", "- [ ] 牛奶\n- [x] 面包", "sage", "dots", true, "md", false, []string{"生活", "生活", "  家庭  "})
	if err != nil {
		t.Fatalf("create failed: %v", err)
	}
	chk := note["checklist"].(map[string]any)
	if chk["total"] != 2 || chk["done"] != 1 {
		t.Fatalf("checklist mismatch: %+v", chk)
	}
	if !note["on_wall"].(bool) || note["color"] != "sage" || note["span"] != "md" {
		t.Fatalf("note fields mismatch: %+v", note)
	}

	id := int64(note["id"].(int64))
	updated, err := s.ToggleCheck(id, 0)
	if err != nil || updated["checklist"].(map[string]any)["done"] != 2 {
		t.Fatalf("toggle check failed: %+v %v", updated, err)
	}

	// Archiving must force off wall.
	upd, _ := s.UpdateNote(id, map[string]any{"archived": true})
	if upd["on_wall"] != false || upd["archived"] != true {
		t.Fatalf("archive should clear on_wall: %+v", upd)
	}

	// Archive keeps on_wall=0 -> /tile/cells emits board fallback card.
	origStore := globalStore
	globalStore = s
	defer func() { globalStore = origStore }()

	mux := NewHandler()
	rec := httptest.NewRecorder()
	r := httptest.NewRequest(http.MethodGet, "/tile/cells", nil)
	r.Header.Set("X-IHub-Locale", "zh-CN")
	mux.ServeHTTP(rec, r)
	var resp struct {
		Cells []map[string]any `json:"cells"`
	}
	_ = json.Unmarshal(rec.Body.Bytes(), &resp)
	if len(resp.Cells) != 1 || resp.Cells[0]["id"] != "sticky-notes.board" {
		t.Fatalf("expected board fallback tile when no wall notes: %s", rec.Body.String())
	}

	// Put back on wall and verify note tile id + embed.data fields.
	_, _ = s.UpdateNote(id, map[string]any{"archived": false, "on_wall": true})
	rec2 := httptest.NewRecorder()
	mux.ServeHTTP(rec2, httptest.NewRequest(http.MethodGet, "/tile/cells", nil))
	_ = json.Unmarshal(rec2.Body.Bytes(), &resp)
	if len(resp.Cells) != 1 {
		t.Fatalf("expected 1 wall note tile, got %s", rec2.Body.String())
	}
	c := resp.Cells[0]
	if c["zone"] != "todo" || c["embed"] == nil {
		t.Fatalf("unexpected wall note tile: %+v", c)
	}
	ed := c["embed"].(map[string]any)["data"].(map[string]any)
	if ed["empty"] != false || ed["labels"] == nil {
		t.Fatalf("embed.data mismatch: %+v", ed)
	}

	// Toggle via HTTP sync routes.
	reqSync := httptest.NewRequest(http.MethodPost, "/api/sticky-notes/notes/"+anyIntStr(id)+"/sync", nil)
	recSync := httptest.NewRecorder()
	mux.ServeHTTP(recSync, reqSync)
	if recSync.Code != 200 || !strings.Contains(recSync.Body.String(), `"ok":true`) {
		t.Fatalf("sync route failed: %d %s", recSync.Code, recSync.Body.String())
	}

	// CLI checklist creation & list-detail fields
	reqCreate := httptest.NewRequest(http.MethodPost, "/api/sticky-notes/notes", strings.NewReader(`{"title":"买菜","content":"牛奶\n鸡蛋","checklist":true}`))
	reqCreate.Header.Set("X-IHub-Locale", "zh-CN")
	recCreate := httptest.NewRecorder()
	mux.ServeHTTP(recCreate, reqCreate)
	if recCreate.Code != 200 || !strings.Contains(recCreate.Body.String(), "- [ ] 牛奶") || !strings.Contains(recCreate.Body.String(), `"text":"✓ 已新建便利贴`) {
		t.Fatalf("checklist CLI create failed: %d %s", recCreate.Code, recCreate.Body.String())
	}

	reqList := httptest.NewRequest(http.MethodGet, "/api/sticky-notes/notes?q=买菜", nil)
	recList := httptest.NewRecorder()
	mux.ServeHTTP(recList, reqList)
	if recList.Code != 200 || !strings.Contains(recList.Body.String(), `"detail":"# 买菜`) || !strings.Contains(recList.Body.String(), `"badge":"0/2"`) {
		t.Fatalf("list-detail fields missing: %d %s", recList.Code, recList.Body.String())
	}

	// Delete
	deleted, _ := s.DeleteNote(id)
	if !deleted {
		t.Fatal("delete should return true")
	}
	gone, _ := s.GetNote(id)
	if gone != nil {
		t.Fatal("note should be gone after delete")
	}
}
