---
name: file-workbench
description: Use when building or modifying the local 文件工作台 Flask app.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [flask, desktop-app, file-processing, hermes-integration]
    related_skills: [image-table-ocr-to-excel]
---

# 文件工作台 (File Workbench) development

## When to Use

Use when the user asks to build, fix, or extend the local 文件工作台 Flask desktop app at `C:\Users\LUH10\Desktop\workbench\` (double-click `run_workbench.cmd`, port 7654) — e.g. upload/compare/extract/standard-check/transform/table-AI features, its chat-run AI integration, or its `templates/index.html` frontend. Not for the standalone OCR script (see `image-table-ocr-to-excel`).

Local Flask desktop app: left upload + checkbox file list, center feature tabs, right `#aiResults` confirm panel, bottom Excel export bar. The user asks for small, targeted changes and expects every change actually run and verified before delivery.

## Layout
- `workbench_server.py` — Flask backend: in-memory `FILES` registry (stem → meta, rebuilt by `_scan_uploads()` at startup), text/table extractors, `/api/*` routes, `ai_chat()` AI dispatcher.
- `templates/index.html` — single-page frontend (vanilla JS, no build step).
- `run_workbench.cmd` — user-facing launcher (PY312 full path + `workbench_server.py [port]`).

## Run / test loop
1. Start: `C:/Users/LUH10/AppData/Local/Programs/Python/Python312/python.exe workbench_server.py 7654` (bare `python` is the Hermes venv — never use it). It opens the browser automatically; stop it by killing the PID from `netstat -ano | grep 7654 | grep LISTENING` with `taskkill -F -PID <pid>`.
2. The backend has NO auto-reloader: after every edit to `workbench_server.py`, kill and restart the server before retesting, or you test stale code and chase phantom failures.
3. Write API tests as `.py` files with write_file (UTF-8) and run with PY312. Never put Chinese text in git-bash heredocs / `bash -c` strings — bytes get mangled. git-bash `curl` fails against localhost — use Python `urllib.request`, and catch `HTTPError` so JSON error bodies (404/400) are readable instead of raising.
4. Verify UI changes with browser_exec against `http://127.0.0.1:7654/`; drive the real tab flow and end at the export step to prove the whole chain. Reusable API-level check: `scripts/smoke_test.py` in this skill.
5. Cleanup before delivery: remove only test fixtures/scripts you created, leave the user's own uploads untouched, stop the background server, free the port.

## AI integration (Hermes chat-run)
Backend calls the local Hermes Agent via the Ekko Studio chat-run HTTP API on port 8648: login `POST /api/auth/login` → JWT, then `POST /api/studio/chat-run/runs` with `Authorization: Bearer <jwt>` and body `{"input", "model": "Kimi-K3", "provider": "custom", "source": "cli", "timeout_ms"}`. Model name MUST be bare `Kimi-K3` — catalog-style ids like `custom:paratera-kimi-k3/Kimi-K3` return HTTP 400. Full recipe and pitfalls: `references/chat-run-api.md`.

## Frontend invariants (keep when editing index.html)
- Every file-picker row is `<div class="row" id="row-xxx">` containing exactly one `<select>`; `setupPicker(rowId)` attaches the path-input + drop handling. A new tab with a file picker needs a row id AND an entry in the `setupPicker` list, or it silently loses drag/path support.
- `fillSelects()` rebuilds all selects on every refresh; it records and restores current selections first — keep that pattern or user selections reset after each upload.
- Export consumes only `currentTable` (2-D array). Any feature whose result should be exportable MUST set `currentTable` and render via `showRight()`, with a 「确认，移到右侧」button in the center pane (compare results are converted to a table for this reason).
- Right panel is a per-item review queue (`reviewItems[]` with `decision` accept/reject/null), NOT a static table. Every feature that ends in the right panel must convert its result into items and call `renderReview()` — compare (diff groups), extract (one item per record, editable fields), standard (one item per check, non-符合 default null), transform (single text item), tableAI (one item per row). Export buttons live inside the review toolbar (`exportReview('rejected'|'accepted')`); the bottom export bar exports only items with a decision.
- Never call `alert()` from async handlers: a modal blocks all page JS, and browser automation then times out on every evaluate (dialog only dismissible via CDP `Page.handleJavaScriptDialog`). Show errors in an inline `.status` element instead.
- Never evaluate a bare `asyncFn()` call from browser automation — awaitPromise on a long-running AI call wedges the browser-harness daemon for good; use `js("asyncFn(); 'ok'")` (fire-and-forget string return), then poll the DOM in a separate call.
- Same-name uploads overwrite in place (stable file id) by design — do not reintroduce `_1` suffixing, or compare/extract keep reading the old file while preview shows the new one.

## Backend pitfalls
- After patching route code with the patch tool, re-read the route region before running: inserted lines can merge with the previous function's tail, producing two half-functions that still compile.
- Endpoints that copy an arbitrary user path into `uploads/`: skip the copy when source and destination resolve to the same file (`src.resolve() != dest.resolve()`), else `shutil.copy2` raises WinError 32 on the self-copy.
- The backend has NO auto-reloader: after any edit to `workbench_server.py`, kill the PID (`netstat -ano | grep 7654 | grep LISTENING`) and restart, or you test stale code and chase phantom failures.
- Backend has NO auto-reloader: after every edit to `workbench_server.py`, kill and restart the server before retesting, or you test stale code and chase phantom failures.
- Endpoints that copy an arbitrary user path into `uploads/`: skip the copy when source and destination resolve to the same file (`src.resolve() != dest.resolve()`), else `shutil.copy2` raises WinError 32 on the self-copy.
- Sanitize stems with `re.sub(r"[^\w\u4e00-\u9fff.-]", "_", stem)` to keep Chinese filenames intact (werkzeug `secure_filename` strips them).

## Verify before delivering
- API level: round-trip each changed endpoint with a real file.
- UI level: browser-drive the changed tab through to the right panel + export path.
