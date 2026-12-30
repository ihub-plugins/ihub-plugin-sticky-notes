# Sticky Notes plugin for ihub (Go)

Standalone pure-Go external plugin for ihub: tactile stationery sticky notes with live interactive
Information Wall embed cards, 6 paper tints, checklist toggling and quick note creation.

独立的纯 Go 外部插件（内嵌 `modernc.org/sqlite` 纯 Go 存储，无需 cgo），通过标准插件协议与 ihub 通信。

## Build, test, install

```bash
make test       # temp-dir SQLite CRUD, checklist, archive & wall tile tests
make build      # bundle in dist/sticky-notes/
make install    # installs into ~/.ihub/plugins/sticky-notes via ihub plugin install
```

## Data & Endpoints

Shares the legacy database file unchanged: `~/.ihub/data/sticky-notes/notes.db` (`IHUB_CONFIG_DIR` honored).

- `GET /api/sticky-notes/notes`, `POST /api/sticky-notes/notes`
- `POST /api/sticky-notes/notes/{id}/update` / `/sync` / `/toggle-check`
- `DELETE /api/sticky-notes/notes/{id}`
- `GET /api/sticky-notes/status`
- `GET /api/sticky-notes/assets/{style.css|app.js}`

Wall tiles: `sticky-notes.note.<id>` for on-wall notes (or `sticky-notes.board` empty-state card).

## License

MIT.
