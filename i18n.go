package main

import (
	_ "embed"
	"encoding/json"
	"fmt"
	"strings"

	kit "ihub-plugin-sticky-notes/kit"
)

//go:embed locales/zh-CN.json
var zhRaw []byte

//go:embed locales/en.json
var enRaw []byte

//go:embed wall_card.html
var wallCardHTML string

var catZH, catEN map[string]string

func init() {
	_ = json.Unmarshal(zhRaw, &catZH)
	_ = json.Unmarshal(enRaw, &catEN)
}

func tr(locale, key string, vars map[string]any) string {
	s := ""
	if kit.IsZh(locale) {
		s = catZH[key]
	}
	if s == "" {
		s = catEN[key]
	}
	if s == "" {
		s = key
	}
	for k, v := range vars {
		s = strings.ReplaceAll(s, "{"+k+"}", fmt.Sprint(v))
	}
	return s
}

func clip(s string, limit int) string {
	r := []rune(s)
	if len(r) <= limit {
		return s
	}
	return string(r[:maxInt(limit-1, 0)]) + "…"
}

func maxInt(a, b int) int {
	if a > b {
		return a
	}
	return b
}

func pyLines(content string) []string {
	n := strings.ReplaceAll(content, "\r\n", "\n")
	n = strings.ReplaceAll(n, "\r", "\n")
	if n == "" {
		return nil
	}
	parts := strings.Split(n, "\n")
	if len(parts) > 0 && parts[len(parts)-1] == "" {
		parts = parts[:len(parts)-1]
	}
	return parts
}
