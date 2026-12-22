# ihub-plugin-sticky-notes

Tactile stationery sticky notes plugin for [ihub](https://github.com/inkandcoin/ihub), built to live directly on your ihub Information Wall.

## Features

- **Live Information Wall Cards**: Every note marked **On Wall** becomes its own Bento card on the ihub Information Wall (with custom `sm` / `md` / `lg` span, soft stationery tint, corner fold). Edit the title and body, tick checklists, switch paper color, or jot a new note directly on the wall — changes save automatically and stay in sync with the panel.
- **6 Curated Paper Tints**: Butter (笺黄), Sage (苔青), Mist (雾蓝), Blush (绯纸), Lavender (藕荷), and Paper (棉纸), carefully tuned for both Ink & Coin dark and light themes.
- **3 Paper Textures**: Plain, Dots, and Ruled.
- **Interactive Checklists**: Start any line with `- [ ] ` to get live progress bars on both the Information Wall card and the panel's Checklist View.
- **Full ihub Integration**: HTTP API, MCP tools (`sticky_notes_list`, `sticky_notes_create`, `sticky_notes_update`, `sticky_notes_delete`), and CLI commands (`ihub sticky ...`).

## Install Locally

```bash
ihub plugin install /Users/yifeitao/Projects/ihub/ihub-plugin-sticky-notes --id sticky-notes
```
