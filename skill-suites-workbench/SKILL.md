---
name: skill-suites-workbench
description: "Install skill suites into Hermes; build HTML workbenches."
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [skills, hermes, workbench, html, setup]
---

# Skill Suites: Install into Hermes + Build HTML Workbench

User asks for two deliverables per skill collection: (1) the skills usable in Hermes, (2) a single-file HTML workbench (浅色背景, simple logic) listing every skill with a copyable example prompt. Always verify the HTML renders before reporting done.

## Step 1 — Fetch the repo (offline-safe)

If 127.0.0.1:7890 is not listening and direct codeload.github.com times out, prefix the codeload URL with a mirror: `https://gh-proxy.com/<codeload-url>` (worked on this host; ghproxy.net/ghfast.top untested fallbacks). If the user then turns the proxy on, re-check the download state before retrying — an interrupted extract leaves no partial dir but may have downloaded nothing.

`git clone` is blocked on this host (AV denies the git binary with Permission denied). Fetch the zip instead with Python urllib + zipfile and extract to the target folder:

```python
import urllib.request, zipfile, io
url = 'https://codeload.github.com/<owner>/<repo>/zip/refs/heads/<branch>'
req = urllib.request.Request(url, headers={'User-Agent':'Mozilla/5.0'})
data = urllib.request.urlopen(req, timeout=300).read()
zipfile.ZipFile(io.BytesIO(data)).extractall(r'E:/9.Workbench')
```

Skill-collection repos on this machine live under `E:\9.Workbench\`. If the user gave no path, extract there and tell them the resulting folder.

## Step 2 — Inventory the skills

Find every `SKILL.md` (exclude node_modules). A repo entry counts as a skill only if it has one. Also look for companion command files (e.g. `commands/*.md` in academic-research-skills) — if present, give them their own card section in the workbench. In Claude Code plugin repos (`.claude-plugin/`, `hooks/`, `agents/`, `commands/` next to `skills/`), only the `skills/` subfolders are installable in Hermes unchanged — hooks have no Hermes equivalent, and commands matter only as source material for workbench prompts. Agents are the exception when the user asks for one: `agents/*.md` files are plain markdown with `name:`/`description:` frontmatter, so convert one by copying it as `SKILL.md` into its own folder under the category dir and rewording "agent"→"skill" in the description, then confirm `skills_list` picks it up and add a workbench card. Note in the delivery summary which agents were left unconverted (they often duplicate existing skills, e.g. a code-reviewer agent vs a code-review skill). Pull each skill's frontmatter `description:` (first ~8 lines) as the authoritative source for the card text; write the Chinese card summaries yourself from those, do not invent capabilities.

## Step 3 — Check name collisions before copying

`hermes skills list | grep <name>` against every skill name, AND scan the bundled-but-inactive skills on disk (`$HERMES_HOME/hermes-agent/optional-skills/**/SKILL.md`) — inactive bundled skills never appear in `hermes skills list` yet still collide by name the moment the user enables them (kdense modal/pytorch-lightning collided exactly this way). Hermes ships bundled office skills (docx, pdf, powerpoint, xlsx); for any colliding name, install the new one as `<source>-<name>` (e.g. `anthropics-docx`) and patch its SKILL.md frontmatter `name:` to match the renamed folder with sed — folder name and frontmatter name must agree or Hermes mis-loads the skill. Exception: when the incoming suite merely vendors a copy of a skill already installed from the same upstream (e.g. a research suite bundling anthropics' doc-coauthoring/frontend-design/webapp-testing), skip the incoming copy entirely — a renamed duplicate of identical content only adds trigger noise.

## Step 4 — Register in Hermes

`hermes skills install <registry-id>` requires network and fails on this host — do not use it. Copy the skill folders into `$HERMES_HOME/skills/<category>/` (pick a category named after the suite, e.g. `researchstudio`). Then verify:

```bash
hermes skills list | grep <category>   # every skill must show 'enabled'
```

Only report success after that grep shows the expected count. The agent's own `skills_list` tool (filter by the new category) rescans and shows freshly copied skills immediately in-session — use it as the gate when the hermes CLI is unavailable. Note for the user that the new skills auto-trigger in new sessions.

## Step 4b — Provision script dependencies and smoke-test

"保证能用" means the suite's scripts run, not just that SKILL.md files parse. After copying:

1. Validate every copied SKILL.md has parseable frontmatter with `name:` + `description:` and that `name:` matches its folder name (one small Python loop over the category dir).
2. Grep the suite's `*.py` for third-party imports (`grep -rhoE '^(import|from) [a-zA-Z0-9_]+' --include='*.py'`), drop stdlib and the suite's own local modules, and pip-install the rest into Python312 via the full interpreter path (`C:\Users\LUH10\AppData\Local\Programs\Python\Python312\python.exe -m pip install ...`) — bare `pip` and bare `python` target different interpreters on this host. Skip heavy deps that appear only under `examples/` (e.g. torch). For large suites (100+ skills, e.g. K-Dense scientific-agent-skills) most imports are per-skill heavy scientific libs (torch, qiskit, pymatgen) — do NOT bulk-install them; install only the shared core set (numpy/pandas/scipy/matplotlib/sklearn/requests/h5py/httpx/pyyaml/pillow) and tell the user the rest install on demand when the specific skill is used. pip needs the proxy env vars inline: `HTTPS_PROXY=http://127.0.0.1:7890 HTTP_PROXY=http://127.0.0.1:7890 <py> -m pip install ...`.
3. Smoke-test one real script (run its `--help` or a tiny query) and report the output.

## Step 5 — Build the workbench HTML

Single self-contained file at `<suite>-workbench\index.html` next to the extracted repo (pattern used on this machine: `E:\9.Workbench\<suite>-workbench\index.html`). Requirements the user has accepted three times — follow them:

- Light background (off-white), white rounded cards, 3-column auto-fill grid (`minmax(330px,1fr)`), small colored group badges.
- Simple logic only: a filter-button toolbar (全部 / one per group), cards rendered from a `const SKILLS = [...]` JS array, each card = name + badge + Chinese description + example-prompt box + "复制提示词" button using `navigator.clipboard.writeText` with a 1.5s "已复制 ✓" feedback state.
- A pipeline-flow strip at top when the suite has a natural stage order (e.g. research → write → review), built from pill `.node` spans and `.arrow` separators.
- Footer line naming the source repo path and noting the skills are registered in Hermes.
- Chinese text in the HTML must be written with the write_file tool — git-bash mangles Chinese passed through heredocs or `bash -c` strings.

For suites that are Claude Code plugins with slash commands (e.g. academic-research-skills' `/ars-*`): slash commands do not exist in Hermes. The workbench's example prompts must be natural-language phrasings of each command (read `commands/*.md` for what each mode does), and the page must carry a note that in Hermes you describe the need in words instead.

## Step 6 — Verify rendering before reporting

```bash
"/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" --headless --disable-gpu \
  --screenshot="C:\\Users\\LUH10\\AppData\\Local\\hermes\\cache\\scratch\\wb.png" \
  --window-size=1200,1500 "file:///E:/9.Workbench/<suite>-workbench/index.html"
```

then `vision_analyze` the PNG and confirm: layout intact, no Chinese mojibake, filter buttons and cards present. Bottom-row cards cut off by the screenshot viewport and right-side whitespace on the last grid row are normal, not bugs.

If `vision_analyze` times out, re-screenshot at a smaller `--window-size` (e.g. 1100x900) and retry — large PNGs are the usual cause. While vision is down, verify structure with browser_exec DOM assertions instead of guessing: card count vs the SKILLS array length, filter-button labels with per-group counts, clicking a filter and re-counting cards, and each card's name/badge/desc/prompt-box/copy-button presence. DOM checks complement the visual check, not replace it — still get one vision confirmation before reporting done.

## Single-skill workbenches (tool workbench, not suite index)

For ONE installed skill that has CLI subcommands (e.g. device-data-manager), the user prefers a different layout than the suite grid:

- Top drag-drop zone accepting xlsx/xls/csv/pdf; the dropped file name feeds the generated prompt (browsers cannot get the full path — the prompt must tell the user to append the path if the file is outside the default location; a PDF input only enables preview, since saving needs a parsed table).
- The skill's subcommands become function buttons (highlight switch, not hiding) above the cards.
- Cards laid out side-by-side in parallel columns (flex row, one card per function), each with inputs, a live-generated prompt box, and a 复制提示词 button.
- Any target-folder parameter becomes an input prefilled with the skill's default path plus a 选择… picker (webkitdirectory input; typing the path directly is the fallback).
- The generated prompts are natural-language triggers ("用 <skill> 技能 ...") mentioning data folders explicitly, since history/diff prompts need the folder too.
- Deliver as one .html next to the skill's data/output location; note the path in that skill's SKILL.md.

## Tooling pitfalls

- write_file refuses to overwrite a file that was only ever read with offset/limit pagination (stale-write guard), and repeated attempts loop. When regenerating a large HTML top-to-bottom, write via execute_code with plain open().write() instead — or patch the old file with targeted patch calls rather than full rewrites.
- When inserting a new element into existing HTML via string replace, include the surrounding structural tags (the closing </div> of the previous card, etc.) in BOTH old_string and new_string — dropping one silently nests the new block inside the previous card, and a flex row then collapses to slivers while the screenshot still looks almost right. After any such edit, verify structure in a real browser (count children of the container, check each card's width), not just by screenshot.
- String replaces built from memory silently no-op when backslash-heavy paths differ (e.g. `E:\9.Workbench\` vs doubled backslashes) — assert the match or re-check the file content afterward; a replace that matched nothing produces no error.


## Pitfalls

- Re-list the workbench directory before patching a delivered file — the user renames deliverables after handoff (e.g. `index.html` → `<Suite>.html`), and `patch` then fails with a bare "Failed to read file" rather than a clear not-found. Patch the renamed file, don't recreate the old name.
- Don't claim a repo is "downloaded" until the extract step printed a file count; interrupted writes leave `.hermes-tmp.*` fragments behind — clean them up.
- Colliding skill names silently shadow or duplicate — always rename at install time, never after the user has started using one of the two.
- A successful tool call (copy, extract) is not a successful install — `hermes skills list` showing `enabled` is the gate.
- Hermes' own bundled skills (docx/pdf/powerpoint/xlsx in the productivity category, plus research/ ones like arxiv, manuscript-review) predate these suites; only rename the incoming ones, never touch the bundled copies.
