package main

import (
	"database/sql"
	"encoding/json"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"sync"
	"time"

	kit "ihub-plugin-sticky-notes/kit"
	_ "modernc.org/sqlite"
)

var (
	validColors   = []string{"butter", "sage", "mist", "blush", "lavender", "paper"}
	validPatterns = []string{"plain", "dots", "ruled"}
	validSpans    = []string{"sm", "md", "lg"}
	checkRe       = regexp.MustCompile(`^(\s*[-*]\s*\[)([ xX])(\]\s*)(.*)$`)
	bulletPrefixRe = regexp.MustCompile(`^[-*]\s*\[[ xX]\]\s*`)
	wallThemeRe   = regexp.MustCompile(`(?im)^\s*theme\s*:\s*['"]?(light|dark)['"]?\s*$`)
)

func inSet(val string, set []string) bool {
	for _, s := range set {
		if s == val {
			return true
		}
	}
	return false
}

func cleanColor(c, fallback string) string {
	v := strings.ToLower(strings.TrimSpace(c))
	if inSet(v, validColors) {
		return v
	}
	return fallback
}

func cleanPattern(p, fallback string) string {
	v := strings.ToLower(strings.TrimSpace(p))
	if inSet(v, validPatterns) {
		return v
	}
	return fallback
}

func cleanSpan(s, fallback string) string {
	v := strings.ToLower(strings.TrimSpace(s))
	if inSet(v, validSpans) {
		return v
	}
	return fallback
}

func cleanTags(tags []string) []string {
	out := []string{}
	for _, t := range tags {
		s := strings.TrimSpace(t)
		if s == "" {
			continue
		}
		seen := false
		for _, ex := range out {
			if ex == clipRunes(s, 24) {
				seen = true
				break
			}
		}
		if !seen {
			out = append(out, clipRunes(s, 24))
		}
		if len(out) >= 10 {
			break
		}
	}
	return out
}

func clipRunes(s string, n int) string {
	r := []rune(s)
	if len(r) <= n {
		return s
	}
	return string(r[:n])
}

func makePreview(content string, limit int) string {
	lines := []string{}
	for _, ln := range pyLines(content) {
		t := strings.TrimSpace(ln)
		if t == "" {
			continue
		}
		lines = append(lines, bulletPrefixRe.ReplaceAllString(t, "• "))
	}
	joined := strings.Join(lines, " · ")
	r := []rune(joined)
	if len(r) <= limit {
		return joined
	}
	return string(r[:limit-1]) + "…"
}

func parseChecklist(content string) map[string]any {
	total, done := 0, 0
	items := []map[string]any{}
	for idx, line := range pyLines(content) {
		if m := checkRe.FindStringSubmatch(line); m != nil {
			checked := strings.ToLower(m[2]) == "x"
			total++
			if checked {
				done++
			}
			items = append(items, map[string]any{"line": idx, "checked": checked, "text": strings.TrimSpace(m[4])})
		}
	}
	return map[string]any{"total": total, "done": done, "items": items}
}

func toggleChecklistLine(content string, lineIndex int) string {
	lines := pyLines(content)
	if lineIndex < 0 || lineIndex >= len(lines) {
		return content
	}
	m := checkRe.FindStringSubmatch(lines[lineIndex])
	if m == nil {
		return content
	}
	mark := "x"
	if strings.ToLower(m[2]) == "x" {
		mark = " "
	}
	lines[lineIndex] = m[1] + mark + m[3] + m[4]
	return strings.Join(lines, "\n")
}

func hostThemeSticky() string {
	dir := kit.ConfigRoot()
	if b, err := os.ReadFile(filepath.Join(dir, "wall.yaml")); err == nil {
		if m := wallThemeRe.FindStringSubmatch(string(b)); m != nil {
			return strings.ToLower(m[1])
		}
	}
	if b, err := os.ReadFile(filepath.Join(dir, "ihub.yaml")); err == nil {
		if m := wallThemeRe.FindStringSubmatch(string(b)); m != nil {
			return strings.ToLower(m[1])
		}
	}
	return ""
}

func readPluginConfig() map[string]any {
	cfg := map[string]any{"default_color": "butter", "default_pattern": "plain", "max_wall_notes": 8}
	raw, err := os.ReadFile(filepath.Join(kit.ConfigRoot(), "settings.json"))
	if err != nil {
		return cfg
	}
	var doc struct {
		Plugins map[string]map[string]any `json:"plugins"`
	}
	if json.Unmarshal(raw, &doc) != nil || doc.Plugins == nil {
		return cfg
	}
	sec := doc.Plugins["sticky-notes"]
	if sec == nil {
		return cfg
	}
	if c, _ := sec["default_color"].(string); inSet(c, validColors) {
		cfg["default_color"] = c
	}
	if p, _ := sec["default_pattern"].(string); inSet(p, validPatterns) {
		cfg["default_pattern"] = p
	}
	if mv, ok := sec["max_wall_notes"]; ok && mv != nil {
		switch n := mv.(type) {
		case float64:
			v := int(n)
			if v < 1 {
				v = 1
			}
			if v > 20 {
				v = 20
			}
			cfg["max_wall_notes"] = v
		}
	}
	return cfg
}

type stickyStore struct {
	mu  sync.Mutex
	db  *sql.DB
	dir string
}

func dbPath() string {
	return filepath.Join(kit.ConfigRoot(), "data", "sticky-notes", "notes.db")
}

func newStickyStore(customPath string) (*stickyStore, error) {
	p := customPath
	if p == "" {
		p = dbPath()
	}
	if err := os.MkdirAll(filepath.Dir(p), 0o755); err != nil {
		return nil, err
	}
	dsn := p + "?_pragma=busy_timeout(5000)&_pragma=journal_mode(WAL)&_pragma=synchronous(NORMAL)"
	db, err := sql.Open("sqlite", dsn)
	if err != nil {
		return nil, err
	}
	db.SetMaxOpenConns(1)
	s := &stickyStore{db: db, dir: filepath.Dir(p)}
	if err := s.initSchema(); err != nil {
		_ = db.Close()
		return nil, err
	}
	return s, nil
}

func (s *stickyStore) Close() { _ = s.db.Close() }

func (s *stickyStore) initSchema() error {
	_, err := s.db.Exec(`
CREATE TABLE IF NOT EXISTS sticky_notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL DEFAULT '',
    content TEXT NOT NULL DEFAULT '',
    color TEXT NOT NULL DEFAULT 'butter',
    pattern TEXT NOT NULL DEFAULT 'plain',
    on_wall INTEGER NOT NULL DEFAULT 1,
    span TEXT NOT NULL DEFAULT 'sm',
    pinned INTEGER NOT NULL DEFAULT 0,
    archived INTEGER NOT NULL DEFAULT 0,
    tags_json TEXT NOT NULL DEFAULT '[]',
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sticky_active ON sticky_notes(archived, pinned DESC, on_wall DESC, updated_at DESC);`)
	return err
}

type noteRow struct {
	ID         int64
	Title      string
	Content    string
	Color      string
	Pattern    string
	OnWall     int
	Span       string
	Pinned     int
	Archived   int
	TagsJSON   string
	SortOrder  int
	CreatedAt  float64
	UpdatedAt  float64
}

const cols = `id, title, content, color, pattern, on_wall, span, pinned, archived, tags_json, sort_order, created_at, updated_at`

func scanRow(row *sql.Row) (*noteRow, error) {
	var r noteRow
	err := row.Scan(&r.ID, &r.Title, &r.Content, &r.Color, &r.Pattern, &r.OnWall, &r.Span, &r.Pinned, &r.Archived, &r.TagsJSON, &r.SortOrder, &r.CreatedAt, &r.UpdatedAt)
	if err == sql.ErrNoRows {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	return &r, nil
}

func rowToMap(r *noteRow) map[string]any {
	var tags []string
	_ = json.Unmarshal([]byte(r.TagsJSON), &tags)
	tagsOut := []string{}
	for _, t := range tags {
		if strings.TrimSpace(t) != "" {
			tagsOut = append(tagsOut, t)
		}
	}
	chk := parseChecklist(r.Content)
	return map[string]any{
		"id": r.ID, "title": r.Title, "content": r.Content, "preview": makePreview(r.Content, 160),
		"color": cleanColor(r.Color, "butter"), "pattern": cleanPattern(r.Pattern, "plain"),
		"on_wall": r.OnWall != 0, "span": cleanSpan(r.Span, "sm"),
		"pinned": r.Pinned != 0, "archived": r.Archived != 0,
		"tags": tagsOut,
		"checklist": map[string]any{"total": chk["total"], "done": chk["done"]},
		"created_at": r.CreatedAt, "updated_at": r.UpdatedAt,
	}
}

func (s *stickyStore) queryNotes(where string, args ...any) ([]map[string]any, error) {
	rows, err := s.db.Query(`SELECT `+cols+` FROM sticky_notes `+where, args...)
	if err != nil {
		return nil, err
	}
	defer func() { _ = rows.Close() }()
	out := []map[string]any{}
	for rows.Next() {
		var r noteRow
		if err := rows.Scan(&r.ID, &r.Title, &r.Content, &r.Color, &r.Pattern, &r.OnWall, &r.Span, &r.Pinned, &r.Archived, &r.TagsJSON, &r.SortOrder, &r.CreatedAt, &r.UpdatedAt); err != nil {
			return nil, err
		}
		out = append(out, rowToMap(&r))
	}
	return out, rows.Err()
}

func (s *stickyStore) getNoteLocked(noteID int64) (*noteRow, error) {
	return scanRow(s.db.QueryRow(`SELECT `+cols+` FROM sticky_notes WHERE id = ?`, noteID))
}

func (s *stickyStore) GetNote(id int64) (map[string]any, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	r, err := s.getNoteLocked(id)
	if err != nil || r == nil {
		return nil, err
	}
	return rowToMap(r), nil
}

func (s *stickyStore) ListNotes(q, color string, onWall *bool, archived bool, limit int) (map[string]any, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	clauses := []string{"archived = ?"}
	args := []any{btoi(archived)}
	if inSet(color, validColors) {
		clauses = append(clauses, "color = ?")
		args = append(args, color)
	}
	if onWall != nil && *onWall {
		clauses = append(clauses, "on_wall = 1")
	}
	if strings.TrimSpace(q) != "" {
		like := "%" + strings.TrimSpace(q) + "%"
		clauses = append(clauses, "(title LIKE ? OR content LIKE ? OR tags_json LIKE ?)")
		args = append(args, like, like, like)
	}
	if limit <= 0 {
		limit = 100
	}
	args = append(args, limit)
	where := "WHERE " + strings.Join(clauses, " AND ")
	items, err := s.queryNotes(where+" ORDER BY pinned DESC, on_wall DESC, updated_at DESC LIMIT ?", args...)
	if err != nil {
		return nil, err
	}
	var activeTotal, wallTotal, archivedTotal int
	_ = s.db.QueryRow("SELECT COUNT(*) FROM sticky_notes WHERE archived = 0").Scan(&activeTotal)
	_ = s.db.QueryRow("SELECT COUNT(*) FROM sticky_notes WHERE archived = 0 AND on_wall = 1").Scan(&wallTotal)
	_ = s.db.QueryRow("SELECT COUNT(*) FROM sticky_notes WHERE archived = 1").Scan(&archivedTotal)
	return map[string]any{
		"counts": map[string]any{"active": activeTotal, "wall": wallTotal, "archived": archivedTotal},
		"items":  items,
	}, nil
}

func (s *stickyStore) WallNotes(limit int) ([]map[string]any, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	if limit <= 0 {
		limit = 8
	}
	return s.queryNotes("WHERE archived = 0 AND on_wall = 1 ORDER BY pinned DESC, updated_at DESC LIMIT ?", limit)
}

func btoi(b bool) int {
	if b {
		return 1
	}
	return 0
}

func (s *stickyStore) CreateNote(title, content, color, pattern string, onWall bool, span string, pinned bool, tags []string) (map[string]any, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	cfg := readPluginConfig()
	cleanTitle := clipRunes(strings.TrimSpace(title), 80)
	if cleanTitle == "" && strings.TrimSpace(content) == "" {
		return nil, os.ErrInvalid
	}
	c := cleanColor(color, strVal(cfg["default_color"]))
	p := cleanPattern(pattern, strVal(cfg["default_pattern"]))
	sp := cleanSpan(span, "sm")
	tj, _ := json.Marshal(cleanTags(tags))
	now := float64(time.Now().UnixNano()) / 1e9
	res, err := s.db.Exec(`INSERT INTO sticky_notes (title, content, color, pattern, on_wall, span, pinned, archived, tags_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)`,
		cleanTitle, content, c, p, btoi(onWall), sp, btoi(pinned), string(tj), now, now)
	if err != nil {
		return nil, err
	}
	id, _ := res.LastInsertId()
	r, err := s.getNoteLocked(id)
	if r == nil {
		return nil, err
	}
	return rowToMap(r), err
}

func (s *stickyStore) UpdateNote(id int64, body map[string]any) (map[string]any, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	r, err := s.getNoteLocked(id)
	if err != nil || r == nil {
		return nil, err
	}
	newTitle, newContent, newColor, newPattern, newSpan := r.Title, r.Content, r.Color, r.Pattern, r.Span
	newOnWall, newPinned, newArchived := r.OnWall, r.Pinned, r.Archived
	newTagsJSON := r.TagsJSON

	if v, exists := body["title"]; exists && v != nil {
		newTitle = clipRunes(strings.TrimSpace(strVal(v)), 80)
	}
	if v, exists := body["content"]; exists && v != nil {
		newContent = strVal(v)
	}
	if v, exists := body["color"]; exists && v != nil {
		newColor = cleanColor(strVal(v), r.Color)
	}
	if v, exists := body["pattern"]; exists && v != nil {
		newPattern = cleanPattern(strVal(v), r.Pattern)
	}
	if v, exists := body["on_wall"]; exists && v != nil {
		if b, ok := v.(bool); ok {
			newOnWall = btoi(b)
		}
	}
	if v, exists := body["span"]; exists && v != nil {
		newSpan = cleanSpan(strVal(v), r.Span)
	}
	if v, exists := body["pinned"]; exists && v != nil {
		if b, ok := v.(bool); ok {
			newPinned = btoi(b)
		}
	}
	if v, exists := body["archived"]; exists && v != nil {
		if b, ok := v.(bool); ok {
			newArchived = btoi(b)
		}
	}
	if newArchived != 0 {
		newOnWall = 0
	}
	if v, exists := body["tags"]; exists && v != nil {
		if arr, ok := v.([]any); ok {
			tags := []string{}
			for _, x := range arr {
				if s2, ok := x.(string); ok {
					tags = append(tags, s2)
				}
			}
			tj, _ := json.Marshal(cleanTags(tags))
			newTagsJSON = string(tj)
		}
	}
	now := float64(time.Now().UnixNano()) / 1e9
	_, err = s.db.Exec(`UPDATE sticky_notes SET title=?, content=?, color=?, pattern=?, on_wall=?, span=?, pinned=?, archived=?, tags_json=?, updated_at=? WHERE id=?`,
		newTitle, newContent, newColor, newPattern, newOnWall, newSpan, newPinned, newArchived, newTagsJSON, now, id)
	if err != nil {
		return nil, err
	}
	updated, _ := s.getNoteLocked(id)
	return rowToMap(updated), nil
}

func (s *stickyStore) ToggleCheck(id int64, lineIndex int) (map[string]any, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	r, err := s.getNoteLocked(id)
	if err != nil || r == nil {
		return nil, err
	}
	nextContent := toggleChecklistLine(r.Content, lineIndex)
	now := float64(time.Now().UnixNano()) / 1e9
	if _, err := s.db.Exec(`UPDATE sticky_notes SET content=?, updated_at=? WHERE id=?`, nextContent, now, id); err != nil {
		return nil, err
	}
	u, _ := s.getNoteLocked(id)
	return rowToMap(u), nil
}

func (s *stickyStore) DeleteNote(id int64) (bool, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	res, err := s.db.Exec(`DELETE FROM sticky_notes WHERE id = ?`, id)
	if err != nil {
		return false, err
	}
	n, _ := res.RowsAffected()
	return n > 0, nil
}

func strVal(v any) string {
	s, _ := v.(string)
	return s
}
