# Clause Drift Watch

![icon](assets/icon.png)

Compare two or more versions of a contract and see **which clauses changed meaning**, not just which words moved. Every flag comes with the reason: an obligation went from *shall* to *may*, a carve-out was added, a liability cap number changed, a negation appeared, a clause was removed. Renumbering and cosmetic edits are recognised and kept quiet.

## Quick start

You need Python 3.10 or newer ([python.org](https://www.python.org/downloads/)).

1. Download this repo (green **Code** button > **Download ZIP**, then unzip) or `git clone` it.
2. Double-click the launcher:
   - **Mac:** `Launch Clause Drift Watch.command`. The first time, right-click it and choose **Open** (macOS blocks unsigned scripts on a plain double-click). If it won't run, open Terminal in the folder and run `chmod +x "Launch Clause Drift Watch.command"`.
   - **Windows:** `Launch Clause Drift Watch.bat`
   - **Linux:** `./launch.sh` (or install `clausedriftwatch.desktop` in `~/.local/share/applications`)
3. The first run creates a private `.venv` (no third-party packages needed). Your browser opens the app at `http://127.0.0.1:8731` (the next free port if that one is busy). It only listens on your own computer.

Command line instead: `python -m clausedriftwatch serve` (add `--port N` or `--no-browser`).

The icon is in `assets/` (`icon.png`, `icon-1024.png`, `icon.icns` for Mac, `icon.ico` for Windows, `icon.svg`); rebuild it with `python scripts/make_icon.py` (needs Pillow).

## What it does

- Reads `.docx`, `.pdf` (needs `pdftotext` from poppler for PDFs), `.txt`, `.md` and `.html`, or pasted text.
- Splits each version into clauses (numbered headings, Markdown lists, or Common Paper style headings), then pairs clauses across versions by title and then by text similarity.
- Flags, with severity high/medium/low:
  - obligations weakened or strengthened (shall/must/will vs may/should/reasonable efforts)
  - negation added or removed
  - numbers, money, percentages and time periods changed
  - exception and carve-out language added or removed
  - qualifiers (material, reasonable, sole discretion), risk terms (indemnify, liability, terminate, exclusive)
  - which party carries an obligation
  - sentences added or removed, clauses added, removed or moved
- Cross-reference changes caused only by renumbering are suppressed.
- Prints a report you can save as HTML or print to PDF.

Command line: `python -m clausedriftwatch compare v1.docx v2.docx v3.docx --html report.html --json out.json --min medium`

## Real versus sample data

| Data | What it is |
|---|---|
| `samples/real-commonpaper/` | **Real** published contract versions from Common Paper (Cloud Service Agreement v1.0, v2, v3; Mutual NDA draft and v1.0), CC BY 4.0. Commit links are in `SOURCE.md`. |
| `samples/sample-synthetic/` | **Made-up** services agreement with planted changes, labelled SAMPLE, used for tests. |

On the real Common Paper CSA v2 to v3 change it catches the deleted "Increased Claims" sentence in the liability cap, the new confidentiality carve-out in the indirect-damages waiver, and the restructured indemnity section, while leaving more than 80 unchanged clauses unflagged.

## Privacy and limits

Everything runs locally; contract text never leaves your computer. It's a rule-based reviewer's aid, not legal advice: a lawyer should review flagged clauses, and a clean result doesn't guarantee nothing changed. Scanned PDFs with no text layer need OCR first.

## Tests

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt pytest ruff
ruff check . && pytest -q            # 12 tests
OFFLINE_ONLY=1 pytest -q             # skips anything that touches the network
```

GitHub Actions runs ruff and the offline tests on every push.

The Mac `.command` launcher was written and checked for syntax but was not run on a real Mac; the Linux launcher was run end to end.

## License

MIT. Common Paper sample texts are CC BY 4.0 and belong to Common Paper.
