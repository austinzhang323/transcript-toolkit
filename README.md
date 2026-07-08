# Interview Transcript Toolkit

Python scripts for processing interview subtitle files exported from an NLE (e.g. Premiere) with auto-generated captions. Convert `.srt` files to readable transcripts, fix speech-to-text errors with editable rules, strip non-speech annotations, and validate subtitle structure.

## Requirements

- Python 3.9 or newer
- No third-party packages for SRT post-processing (stdlib only)
- Optional transcription: `pip install -r requirements.txt` and **ffmpeg** on PATH

## Transcription (optional)

Transcribe audio or video files to `.srt` and `.txt` using local [faster-whisper](https://github.com/SYSTRAN/faster-whisper). Interview audio stays on your machine; no cloud API required.

### Setup

```bash
# macOS: decode mp3/m4a/mp4 audio
brew install ffmpeg

# Python dependencies (transcription only)
pip install -r requirements.txt
```

The first run downloads a Whisper model (size depends on `--model`; `base` is ~150 MB).

### CLI

```bash
python3 scripts/transcribe_audio.py path/to/interview.mp3 \
  --chars-per-line 42 \
  --max-lines 2 \
  --gap-frames 2 \
  --fps 23.976 \
  --model base \
  --language en \
  --also-txt \
  --apply-corrections \
  --corrections config/corrections.json \
  --validate
```

| Option | Default | Description |
|--------|---------|-------------|
| `--chars-per-line` | `42` | Max characters per subtitle line |
| `--max-lines` | `2` | Max lines per cue |
| `--gap-frames` | `2` | Min frames between cue end and next start |
| `--fps` | `23.976` | Sequence frame rate for frame→time conversion |
| `--model` | `base` | Whisper model (`tiny`, `base`, `small`, `medium`, …) |
| `--language` | auto | ISO code or auto-detect |
| `--also-txt` / `--no-also-txt` | on | Write `.txt` alongside `.srt` |
| `--pause-threshold` | `1.5` | Paragraph breaks in `.txt` |
| `--apply-corrections` | off | Run [`config/corrections.json`](config/corrections.json) after transcribe |
| `--validate` | off | Run SRT validator on output |

Outputs are written next to the source file (or `--output-dir`): `interview.srt`, `interview.txt`, and optionally `interview.corrected.srt`.

### Running the web UI

The toolkit runs as a **local web app** — a Python server on `localhost` plus a browser interface. It reads and writes your project folder on disk (same workflow as before, no file uploads).

**Setup:**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-web.txt

# Optional: transcription tab
pip install -r requirements.txt
brew install ffmpeg   # macOS
```

**Launch:**

```bash
chmod +x scripts/run_web.sh
./scripts/run_web.sh
```

This starts the server at `http://127.0.0.1:8000` and opens your browser. `./scripts/run_gui.sh` is a legacy alias for the same command.

**Development** (hot reload for the React UI):

```bash
# Terminal 1
python3 run_web.py

# Terminal 2
cd web/frontend && npm install && npm run dev
```

Open `http://localhost:5173` — Vite proxies `/api` to port 8000.

**Production-like** (single server serves the built UI):

```bash
cd web/frontend && npm run build
python3 run_web.py
```

**Tabs:**

| Tab | Purpose |
|-----|---------|
| **Pipeline** | Run All — README steps 1–4 (convert, correct, regen TXT, validate) |
| **Convert** / **Correct** / **Validate** | Individual tools with CLI-equivalent options |
| **Filter** | Trim SRT to review script (pick script from project list) |
| **Speed Up** | Retime subtitles for sped-up NLE clips (e.g. 120%) |
| **Transcribe** | Whisper audio → SRT (optional; requires `faster-whisper`) |

Enter your **project folder** path at the top (must contain `interviews/` and `config/`). The last project is saved to `~/.transcript_toolkit.json`.

### Building a macOS .app

Builds a launcher that starts the web server and opens your browser:

```bash
chmod +x scripts/build_app.sh
./scripts/build_app.sh
```

Output: `dist/Transcript Toolkit.app` (requires frontend build + `requirements-web.txt`).

If Gatekeeper blocks the app locally:

```bash
xattr -cr "dist/Transcript Toolkit.app"
```

For distribution, codesign the app bundle.

### Local interview data

Interview `.srt` files and derived outputs are **not committed** to git (see `.gitignore`). After cloning, add your subtitle files under `interviews/{Name}/` — see [`interviews/README.md`](interviews/README.md).

The web UI needs a project folder containing `interviews/` and `config/`. Your real data stays on your machine; automated tests use a synthetic fixture at `tests/fixtures/minimal-project/`.

### Testing

**Python unit tests** (uses the fixture project by default):

```bash
pip install -r requirements-web.txt
python3 -m unittest discover -s tests -v
```

To run against your local interview data instead:

```bash
TRANSCRIPT_TOOLKIT_TEST_PROJECT=/path/to/transcript-toolkit python3 -m unittest discover -s tests -v
```

**Playwright E2E** (builds the frontend, starts the server on port 8000):

```bash
cd web/frontend && npm ci && npm run build
cd ../../e2e && npm ci && npx playwright install chromium
npm test
```

The server loads the fixture project via `TRANSCRIPT_TOOLKIT_PROJECT` (set automatically in `e2e/playwright.config.ts`). Use `npm run test:ui` for the interactive debugger.

**CI:** GitHub Actions runs both Python tests and Playwright on push/PR (see [`.github/workflows/ci.yml`](.github/workflows/ci.yml)).

### Git setup

```bash
git init
git add .
git status   # verify no .srt (except tests/fixtures/), .venv, or node_modules are staged
git commit -m "Initial commit"
```

### Suggested workflow after transcription

```bash
python3 scripts/transcribe_audio.py interviews/Tyler/recording.mp3 --apply-corrections --validate
python3 scripts/srt_to_txt.py --input-dir interviews/Tyler --force
python3 scripts/filter_srt_by_script.py ...
```

---

## Interview files

This project contains five interview subtitle sets:

| File prefix | Interviewee |
|-------------|-------------|
| `Sharing_Boss` | Boss |
| `Sharing_MaryEliz` | Mary Eliz |
| `Sharing_Phyu` | Phyu |
| `Sharing_Shine` | Shine |
| `Sharing_Tyler` | Tyler |

Each interview lives in `interviews/{Name}/` and produces sidecar outputs alongside the source file:

- `interviews/Tyler/Sharing_Tyler.srt` — source subtitles (never modified)
- `interviews/Tyler/Sharing_Tyler.txt` — plain-text transcript
- `interviews/Tyler/Sharing_Tyler.corrected.srt` — corrected subtitles
- `interviews/Tyler/Sharing_Tyler.corrected.txt` — corrected transcript

## Recommended workflow

Run these from the project folder:

```bash
# 1. Convert SRT → plain text (paragraph breaks on pauses > 1.5s)
python3 scripts/srt_to_txt.py --input-dir interviews --recursive

# 2. Apply transcript corrections from config/corrections.json
python3 scripts/apply_corrections.py \
  --input-dir interviews --recursive --force --remove-bracket-lines \
  --corrections config/corrections.json

# Optional: preview all changes in terminal and/or HTML before writing
python3 scripts/apply_corrections.py \
  --input-dir interviews --recursive --dry-run --show-changes \
  --corrections config/corrections.json \
  --report-html reports/corrections-report.html

# 3. Regenerate corrected plain-text transcripts (optional, if you want .corrected.txt from .corrected.srt)
python3 scripts/srt_to_txt.py --input-dir interviews --recursive --force --remove-bracket-lines

# 4. Validate source .srt files
python3 scripts/validate_srt.py --input-dir interviews --recursive
```

Use `--dry-run --verbose` on `apply_corrections.py` to preview replacements before writing.

---

## 1. SRT → plain text (`srt_to_txt.py`)

Converts SubRip (`.srt`) subtitle files into readable plain-text transcripts.

### What the output looks like

Each `.txt` file contains:

- Dialogue text only (no cue numbers or timestamps)
- HTML tags stripped (e.g. `<b>`, `</b>`)
- Short caption fragments joined into sentences within a paragraph
- Paragraph breaks when the pause between cues exceeds 1.5 seconds (configurable)
- `[BLANK_AUDIO]` cues skipped by default

**Example input (SRT):**

```
5
01:00:09,500 --> 01:00:12,666
<b>My name is Shaiminka, and I'm from
Sam care University, and</b>

6
01:00:13,125 --> 01:00:15,000
<b>I'm currently a fresh graduate.</b>

7
01:00:16,041 --> 01:00:20,166
<b>All right, can you tell us how
you came to follow Jesus?</b>
```

**Example output (TXT, after corrections):**

```
My name is Shine Minkha, and I'm from CMKL University, and I'm currently a fresh graduate.

All right, can you tell us how you came to follow Jesus?
```

The blank line between paragraphs appears when the gap between cues exceeds the pause threshold (default 1.5 seconds).

### Command-line options

| Option | Default | Description |
|--------|---------|-------------|
| `--input-dir PATH` | `.` | Folder to scan for `.srt` files |
| `--output-dir PATH` | (none) | Write all `.txt` files to this folder instead of next to each `.srt` |
| `--recursive` | off | Also search subfolders for `.srt` files |
| `--pause-threshold SECONDS` | `1.5` | Insert a paragraph break when the gap between cues exceeds this value |
| `--force` | off | Re-convert and overwrite existing `.txt` files |
| `--remove-bracket-lines` | off | Skip cues and output lines containing `[` (e.g. `[laughter]`, `[sound effect]`) |

### Usage examples

```bash
# Convert all .srt files under interviews/
python3 scripts/srt_to_txt.py --input-dir interviews --recursive

# Strip bracket annotations and overwrite existing .txt files
python3 scripts/srt_to_txt.py --input-dir interviews --recursive --remove-bracket-lines --force

# More / fewer paragraph breaks
python3 scripts/srt_to_txt.py --input-dir interviews --recursive --pause-threshold 2
python3 scripts/srt_to_txt.py --input-dir interviews --recursive --pause-threshold 5
```

By default, if the target `.txt` already exists, the script skips that file. Use `--force` when you have updated `.srt` files and want to regenerate transcripts.

---

## 2. Transcript corrections (`apply_corrections.py`)

Fixes common speech-to-text errors using rules in [`config/corrections.json`](config/corrections.json). Works on both **`.txt`** transcripts and **`.srt`** subtitle files.

Source files are left untouched. Corrected output is written as sidecar files (e.g. `Sharing_Tyler.corrected.txt` or `Sharing_Tyler.corrected.srt`).

For `.srt` files, corrections apply only to dialogue lines — cue numbers and timestamps are preserved unless you use `--remove-bracket-lines`, which drops bracket lines, removes empty cues, and renumbers the file.

### Bracket annotations

Auto-generated captions often include non-speech markers in square brackets:

- `[laughter]`
- `[sound effect]`
- `[BLANK_AUDIO]`

By default, `srt_to_txt.py` only skips `[BLANK_AUDIO]`. Use `--remove-bracket-lines` on either script to drop **any** line containing `[`.

On `.srt` files with `--remove-bracket-lines`, entire cues are removed if all their dialogue lines contain brackets, and remaining cues are renumbered.

### Enabled correction rules (summary)

Rules are defined in `config/corrections.json`. Currently enabled fixes include:

| Category | Examples |
|----------|----------|
| Names | `Shaiminka` → `Shine Minkha`, `Alice` → `Eliz`, `Piu` → `Phyu`, `Gonyan` → `Goh Nyan` |
| Universities | `Sam care University` → `CMKL University`, `Renfrew University` → `Rangsit University`, `KMLCL` → `KMITL` |
| Ministries / terms | `ISME` / `ISMB` → `ISMP`, `RAF` → `RIF`, `Chachi Bidi` → `ChatGPT` |
| Context-sensitive | `matters` → `mentors` when near `ISMP`, `devotion`, etc. |
| Mary Eliz fixes | `lost ship` → `lost sheep`, `cybership` → `worship`, `bar back` → `Bible Camp`, and others |

Set `"enabled": false` on any rule to disable it without deleting it. Uncertain fixes should stay disabled until verified against the video.

### Rule types

| Type | Use for | Example |
|------|---------|---------|
| `glossary` | Simple find-and-replace | `ISME` → `ISMP` |
| `regex` | Patterns glossary cannot express | `\bBible cam\b` → `Bible camp` |
| `context` | Replace only when nearby text matches | `matters` → `mentors` when near `ISMP` or `devotion` |

Each rule has an `id`, `enabled` flag, and type-specific fields. Rules run in file order.

**Glossary example:**

```json
{
  "id": "shaiminka-to-shine-minkha",
  "type": "glossary",
  "find": "Shaiminka",
  "replace": "Shine Minkha",
  "whole_word": true,
  "case_sensitive": true,
  "enabled": true
}
```

**Context example:**

```json
{
  "id": "matters-to-mentors",
  "type": "context",
  "find": "matters",
  "replace": "mentors",
  "whole_word": true,
  "window": 40,
  "near": ["ISMP", "ISMB", "devotion", "guidance"],
  "enabled": true
}
```

- `window` — characters before/after the match to search for context terms
- `near` — replacement allowed if any listed term appears in the window
- Optional `before` / `after` — restrict search to left or right side only

### Command-line options

| Option | Default | Description |
|--------|---------|-------------|
| `--input-dir PATH` | `.` | Folder to scan for `.txt` and `.srt` files |
| `--output-dir PATH` | (none) | Write corrected files to this folder |
| `--corrections PATH` | `corrections.json` | Path to rules file (use `config/corrections.json` in this project) |
| `--recursive` | off | Search subfolders |
| `--force` | off | Overwrite existing `.corrected.txt` / `.corrected.srt` files |
| `--dry-run` | off | Preview changes without writing files |
| `--verbose` | off | Log each individual replacement |
| `--remove-bracket-lines` | off | Remove lines containing `[` from output; renumbers SRT cues |
| `--show-changes` | off | Print a formatted change report to stdout after processing |
| `--report-html PATH` | off | Write a standalone HTML change report (e.g. `corrections-report.html`) |

### Change reports

Use `--show-changes` and/or `--report-html` to review every replacement in a readable format. Progress logs still go to stderr; the terminal report goes to stdout so you can redirect it:

```bash
python3 scripts/apply_corrections.py \
  --input-dir interviews --recursive --dry-run --show-changes \
  --corrections config/corrections.json \
  --report-html reports/corrections-report.html
```

**Terminal report** (`--show-changes`) — per file:

1. Summary table of rule ID → count
2. Grouped details: each change shows `before → after`, SRT cue/timestamp (or line number for `.txt`), and a short context snippet

**HTML report** (`--report-html`) — single shareable file with:

- Run metadata (timestamp, rules file, dry-run flag)
- Per-file summary tables
- Collapsible `<details>` sections per rule with strikethrough/insert styling

Both flags work with `--dry-run` (preview without writing corrected files). Files with no changes are omitted. When both `.srt` and `.txt` are processed for the same interview, changes appear in both sections — reviewing the `.srt` report is usually enough for subtitle QA.

### Usage examples

```bash
# Apply corrections to all .txt and .srt files
python3 scripts/apply_corrections.py --input-dir interviews --recursive \
  --corrections config/corrections.json

# Apply corrections and strip bracket annotations
python3 scripts/apply_corrections.py --input-dir interviews --recursive --force \
  --corrections config/corrections.json --remove-bracket-lines

# Preview changes without writing
python3 scripts/apply_corrections.py --input-dir interviews --recursive --dry-run --verbose \
  --corrections config/corrections.json

# Full change report (terminal + HTML)
python3 scripts/apply_corrections.py --input-dir interviews --recursive --dry-run --show-changes \
  --corrections config/corrections.json \
  --report-html reports/corrections-report.html

# Save terminal report to a file
python3 scripts/apply_corrections.py --input-dir interviews --recursive --dry-run --show-changes \
  --corrections config/corrections.json > reports/corrections-report.txt

# Regenerate after editing config/corrections.json
python3 scripts/apply_corrections.py --input-dir interviews --recursive --force \
  --corrections config/corrections.json
```

By default, `*.corrected.txt` and `*.corrected.srt` files are excluded from input and skipped on re-run unless `--force` is used.

---

## 3. Validate SRT files (`validate_srt.py`)

Checks subtitle files for structural problems and malformed caption tags (e.g. `sound effect]` missing the opening `[`).

```bash
# Validate all source .srt files under interviews/
python3 scripts/validate_srt.py --input-dir interviews --recursive

# Validate specific files
python3 scripts/validate_srt.py interviews/MaryEliz/Sharing_MaryEliz.srt interviews/Shine/Sharing_Shine.srt
```

The validator reports:

- Invalid or overlapping timestamps
- Index gaps and missing dialogue
- Malformed caption markers (`sound effect]`, unclosed `[...]`)
- Unbalanced `<b>` tags within a cue

`*.corrected.srt` files are excluded when scanning a directory. Exit code `0` means all files are clean; `1` means one or more issues were found.

---

## 4. Filter SRT by edited script (`filter_srt_by_script.py`)

Trims a full source `.srt` to only the cues that appear in a final edited review script. Useful after paper-editing an interview: map kept dialogue back to subtitle cues and export a trimmed `.srt` for the cut timeline.

### Review script format (single interview)

Plain-text files with one kept section per line, prefixed with `*`:

```
Boss
* I'm from a Buddhist family… we would regularly visit temples…
* Well, my journey… I was doing pretty well in university...
```

- Each `*` line is a kept block from the final edit.
- Ellipses (`…` or `...`) mark **cuts within** a kept block. The tool splits on ellipses, matches each fragment to the source SRT, and drops cues in the gaps.
- Manual script fixes (e.g. `Luis` vs `Lewis`, `hard` vs `heart`) are handled via fuzzy word matching and a small built-in alias map.

You can also pass an edited-sequence `.srt` exported from Premiere as `--script`; the tool will match cues by text overlap.

### Review script format (multi-interview)

Scripts with multiple interviewees use speaker headings and optional voiceover blocks:

| Line type | Example | Action |
|-----------|---------|--------|
| Narration | `[JASON]`, `[TING]` | Ignored for SRT output; listed in report as reference |
| Speaker heading | `Phyu`, `Mary`, `Eliz` | Routes following `*` bullets to the correct source SRT |
| Kept dialogue | `* One of our professors just noticed…` | Matched and filtered (same as single-interview) |

Map speakers to source SRT files in [`config/speaker-groups.json`](config/speaker-groups.json):

```json
{
  "Sharing_Phyu.srt": ["Phyu"],
  "Sharing_MaryEliz.srt": ["Mary", "Eliz"]
}
```

When the script has speaker headings and this file is present, the tool auto-detects multi mode: `--srt` is not required. It writes one `{stem}.kept.srt` per group, plus per-file reports. Use `--combined-report` for a single HTML summary across all outputs.

```bash
python3 scripts/filter_srt_by_script.py \
  --script "review-scripts/RSU Phyu Mary Eliz Review Script MASTER.txt" \
  --input-dir interviews \
  --speaker-groups config/speaker-groups.json \
  --use-corrected \
  --report-html \
  --combined-report reports/RSU-Phyu-MaryEliz.cut-report.html
```

Expected outputs for the RSU script: `interviews/Phyu/Sharing_Phyu.kept.srt` (6 Phyu bullets), `interviews/MaryEliz/Sharing_MaryEliz.kept.srt` (Mary + Eliz bullets combined), narration blocks in reports only.

### Usage (single interview)

```bash
python3 scripts/filter_srt_by_script.py \
  --srt interviews/Boss/Sharing_Boss.srt \
  --script "review-scripts/Boss Review Script MASTER.txt" \
  --use-corrected
```

Outputs are written next to the source SRT in `interviews/Boss/` (e.g. `Sharing_Boss.kept.srt`, `Sharing_Boss.cut-report.txt`).

### Command-line options

| Option | Default | Description |
|--------|---------|-------------|
| `--srt` | (required in single mode) | Full source `.srt` file |
| `--script` | (required) | Edited review script (`.txt` with `*` bullets) or edited `.srt` |
| `--input-dir` | `.` | Folder containing `Sharing_*.srt` files (multi mode; searches subfolders) |
| `--speaker-groups` | `speaker-groups.json` in `--input-dir` if present | JSON mapping SRT filenames to speaker names (use `config/speaker-groups.json`) |
| `--combined-report` | (none) | Optional combined HTML/txt summary across multi outputs |
| `--output` | `{srt_stem}.kept.srt` | Trimmed SRT output path (single mode) |
| `--report` | `{srt_stem}.cut-report.txt` | Human-readable match report |
| `--report-html` | (none) | Optional standalone HTML match report |
| `--use-corrected` | off | Match against `.corrected.srt` sidecar when present |
| `--min-word-ratio` | `0.5` | Fraction of cue words that must match a fragment |
| `--min-match-ratio` | `0.55` | Minimum fragment word coverage to accept a match |
| `--min-fragment-words` | `4` | Skip script fragments shorter than this many words |
| `--no-ellipsis-trim` | off | Match whole bullets only; ignore ellipsis gaps |
| `--dry-run` | off | Write report only; do not write trimmed SRT |

### Outputs

**Single interview** (files in `interviews/Boss/`):

- `Sharing_Boss.kept.srt` — kept cues only, original timestamps preserved, renumbered
- `Sharing_Boss.cut-report.txt` — per-bullet fragment matches, intra-bullet gap cuts, major cut blocks, and review flags
- `Sharing_Boss.cut-report.html` — same report as HTML for browser review (optional, via `--report-html`)

**Multi interview** (files in each interview folder):

- `interviews/Phyu/Sharing_Phyu.kept.srt`, `interviews/MaryEliz/Sharing_MaryEliz.kept.srt`, etc.
- Per-file `.cut-report.txt` / `.cut-report.html` with speaker labels (`Phyu — Bullet 1`, …) and a **Voiceover (not from SRT)** section for `[JASON]` / `[TING]` blocks
- Optional `reports/RSU-Phyu-MaryEliz.cut-report.html` combined summary (`--combined-report`)

Validate the trimmed file with `validate_srt.py` before importing into your NLE.

---

## 5. Speed up SRT timestamps (`speed_up_srt.py`)

Retimes subtitle timestamps to match a sped-up or slowed-down video clip in your NLE (e.g. 120% speed in Premiere). The first subtitle's start time is the anchor — it stays unchanged, and all later timestamps compress or expand relative to that point.

**Retime formula:** `new_time = anchor + (old_time - anchor) / (speed / 100)`

Source files are left untouched. Output is written as a sidecar (e.g. `Sharing_Tyler.speed120.srt`).

### Usage examples

```bash
# Single file at 120% speed
python3 scripts/speed_up_srt.py --speed 120 interviews/Tyler/Sharing_Tyler.srt

# Multiple files
python3 scripts/speed_up_srt.py --speed 120 \
  interviews/Tyler/Sharing_Tyler.srt \
  interviews/Boss/Sharing_Boss.srt

# Custom output path (single file only)
python3 scripts/speed_up_srt.py --speed 120 \
  interviews/Tyler/Sharing_Tyler.srt \
  --output interviews/Tyler/Sharing_Tyler_fast.srt

# Preview without writing
python3 scripts/speed_up_srt.py --speed 120 --dry-run interviews/Tyler/Sharing_Tyler.srt
```

### Command-line options

| Option | Default | Description |
|--------|---------|-------------|
| `files` (positional) | — | One or more `.srt` files to retime |
| `--speed PERCENT` | (required) | Playback speed as percent (`120` = 1.2× faster, `80` = 0.8× slower) |
| `--output PATH` | (none) | Output path (only valid with exactly one input file) |
| `--force` | off | Overwrite existing output files |
| `--dry-run` | off | Preview output paths without writing files |

### Suggested workflow

After applying corrections, retime subtitles before importing into a sped-up Premiere sequence:

```bash
python3 scripts/apply_corrections.py --input-dir interviews --recursive --force \
  --corrections config/corrections.json

python3 scripts/speed_up_srt.py --speed 120 \
  interviews/Tyler/Sharing_Tyler.corrected.srt

python3 scripts/validate_srt.py interviews/Tyler/Sharing_Tyler.corrected.speed120.srt
```

---

## Console output

Progress and errors are printed to **stderr** (not stdout), so you can pipe or redirect output separately if needed.

**Successful conversion:**

```
Found 5 .srt file(s) in /path/to/Project
[1/5] Converting Sharing_Tyler.srt -> Sharing_Tyler.txt ... ok (1 paragraphs, 207 cues)
Done: 1 succeeded, 4 skipped
```

**Corrections with bracket removal:**

```
[3/10] Correcting Sharing_MaryEliz.srt -> Sharing_MaryEliz.corrected.srt ... ok (34 replacements (...), 3 bracket line(s) removed)
```

**Change report (stdout, with `--show-changes`):**

```
Sharing_MaryEliz.srt
--------------------
Total changes: 37, 3 bracket line(s) removed

Rule                             Count
-------------------------------- -----
alice-to-eliz                       14
...

Details:
  [alice-to-eliz] (14)
    "Alice" -> "Eliz"  (cue 19 @ 01:00:43,666 --> 01:00:44,458)
      My name is Eliz. I study civil engineering...
```

**Skipped (output already exists):**

```
[2/5] Converting Sharing_Shine.srt -> Sharing_Shine.txt ... skipped (already exists)
```

**Failed (batch continues with remaining files):**

```
[3/5] Converting broken.srt ... FAILED
  Error: invalid timestamp: "not a timestamp"
Done: 2 succeeded, 1 skipped, 1 failed
```

## Exit codes

| Code | Meaning |
|------|---------|
| `0` | All operations succeeded (skipped files are not counted as failures) |
| `1` | One or more failures, or no input files were found |

## Tuning paragraph breaks

The `--pause-threshold` setting controls when a blank line is inserted between groups of cues:

- **Lower value (e.g. `2`)** — more paragraph breaks; useful if Q&A turns have shorter pauses
- **Higher value (e.g. `5`)** — fewer paragraph breaks; keeps more of the interview in longer blocks
- **Default (`1.5`)** — works well for Premiere auto-captions, where most within-speech gaps are under 1 second and pauses above ~1.5 seconds often mark Q&A turns
- **Higher value (e.g. `3`)** — fewer, longer paragraphs; often collapses whole interviews into one block with these captions

## Project layout

```
Project/
├── README.md
├── run_web.py
├── requirements.txt
├── requirements-web.txt
├── toolkit/
│   ├── convert.py, corrections.py, validate.py, filter.py, speed_up.py
│   ├── pipeline.py, progress.py, project.py, srt_utils.py
│   ├── subtitle_format.py, transcribe.py, run_transcribe.py
│   └── web/                      # FastAPI server + job runner
├── web/frontend/                 # React UI (Vite)
├── tests/
│   ├── fixtures/minimal-project/   # Synthetic project for CI (committed)
│   ├── test_smoke.py
│   ├── test_subtitle_format.py
│   └── test_web_api.py
├── e2e/                            # Playwright TypeScript E2E tests
│   ├── playwright.config.ts
│   └── tests/
├── .github/workflows/ci.yml
├── config/
│   ├── corrections.json          # Transcript correction rules
│   └── speaker-groups.json       # Multi-interview speaker → SRT mapping (optional)
├── review-scripts/
│   ├── Boss Review Script MASTER.txt
│   └── RSU Phyu Mary Eliz Review Script MASTER.txt
├── reports/
│   ├── corrections-report.html
│   └── RSU-Phyu-MaryEliz.cut-report.html
├── interviews/
│   ├── Boss/
│   │   ├── Sharing_Boss.srt          # Source subtitle files
│   │   ├── Sharing_Boss.txt
│   │   ├── Sharing_Boss.corrected.srt
│   │   ├── Sharing_Boss.corrected.txt
│   │   ├── Sharing_Boss.kept.srt
│   │   ├── Sharing_Boss.kept.txt
│   │   ├── Sharing_Boss.cut-report.txt
│   │   └── Sharing_Boss.cut-report.html
│   ├── MaryEliz/
│   ├── Phyu/
│   ├── Shine/
│   └── Tyler/
└── scripts/
    ├── srt_to_txt.py
    ├── apply_corrections.py
    ├── filter_srt_by_script.py
    ├── speed_up_srt.py
    ├── validate_srt.py
    ├── transcribe_audio.py
    ├── run_web.sh
    ├── run_gui.sh          # alias for run_web.sh
    └── build_app.sh
```

Root entry points:

- `run_web.py` — web UI server (Pipeline, per-tool tabs, Transcribe)
- `requirements.txt` — optional faster-whisper dependency
- `requirements-web.txt` — FastAPI + uvicorn for the web UI
- `requirements-build.txt` — PyInstaller (build-time only)
- `transcript_toolkit.spec` — macOS .app spec (web launcher)
- `toolkit/` — shared `run_*` modules and `web/` API

## Troubleshooting

**No `.srt` files found**

Make sure `--input-dir` points to the folder containing your `.srt` files (typically `interviews` with `--recursive`), or pass explicit file paths.

**All files show as skipped**

The matching output file already exists. Delete the files you want to regenerate, or run with `--force`.

**Corrections not updating**

Run `apply_corrections.py` with `--force`. Edited rules in `config/corrections.json` do not re-apply to existing `.corrected.*` sidecars otherwise.

**Bracket annotations still in output**

Add `--remove-bracket-lines` when running `apply_corrections.py` or `srt_to_txt.py`.

**Paragraphs feel wrong**

Try adjusting `--pause-threshold`. Re-exported `.srt` files from your editor may also have different timing gaps.

**Garbled or missing characters**

All scripts read and write UTF-8. If a source `.srt` uses a different encoding, convert it to UTF-8 before running.
