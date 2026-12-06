# Instructions for Claude sessions working on this repository

**New session? Read `PROJECT_STATUS.md` first**: current state, backlog, decisions, what the owner still
has to test, known gaps. Read the rest only where you need it, never whole:
- `docs/CHANGELOG.md`: every change, newest first.
- `docs/PARITY_LOG.md`: the history viewer's round-by-round parity notes, newest first.
- `docs/BACKLOG_DONE.md`: the full request, design and results of built backlog items.
- `HANDOFF.md`: the owner's context, facts about their server, file-format research, pitfalls.

## Standing rule from the project owner: always update and upload the documents

After **every** completed change (code, fix, feature, or docs), in the same piece of work:

1. Update `PROJECT_STATUS.md`: the feature-status table, the backlog (move or annotate items),
   decisions log, known gaps, the "Ready for the owner to test" list (items stay until the owner
   confirms them), and the "Last updated" line (the date and the latest few pieces of work only).
   Add the changelog entry at the top of `docs/CHANGELOG.md`, and a viewer parity round's notes at
   the top of `docs/PARITY_LOG.md`.
2. Update the user docs the change touches (`README.md`, `docs/*.md`). Every user-visible option
   or behaviour must be documented.
3. Run the tests (`python -m pytest tests`; GUI tests: `xvfb-run -a python3 -m unittest tests.test_mcsm`).
4. Commit and push to the working branch (see `PROJECT_STATUS.md` → How to work on it), so the
   documents on GitHub are always current. After pushing, check that the "Build installer"
   GitHub Actions run passes.

New feature requests from the owner go into the `PROJECT_STATUS.md` backlog immediately, with the
request in their words, a proposed design, and open questions, even before work starts. When an
item is built, move its long text to `docs/BACKLOG_DONE.md` and leave a short entry (status, what
is still open).

## Working economically (owner's request: fewer tokens and less context, nothing else changed)

- Big files (`mcsm/assets/web/history.html` ~9,000 lines, `PROJECT_STATUS.md`, `docs/PARITY_LOG.md`,
  `docs/CHANGELOG.md`, `docs/BACKLOG_DONE.md`, `tests/test_mcsm.py`): find the place with `grep -n`
  (cap the output: `| head`, `-m`, `cut -c1-200`) and read only those lines (`sed -n a,bp` or Read
  with offset/limit). Never print a whole big file or a whole long line.
- Keep lines short in docs and code (no single-line lists that grow forever: they flood every
  search). Comments with history go one item per line.
- Edit with small patch scripts (exact-match replacements that assert each match once) rather
  than re-reading files; batch related edits into one script.
- Run the tests quietly and gate the commit on them in the same command:
  `out=$(python -m unittest test_mcsm 2>&1); bad=$(echo "$out" | grep -E "^(ERROR|FAIL):" | grep -v test_parse_tz | wc -l)`,
  commit only when `bad` is 0 (`test_parse_tz` needs tzdata on Windows).
- In the browser, check with small scripts that return numbers or short facts; take a screenshot
  only to judge a look, at a reduced scale, and crop (zoom) to the part that matters.

## Project conventions

- Runtime code uses the Python standard library only (no new dependencies without asking).
- Store times as timezone-aware UTC; convert at the edges.
- Never store or export player IP addresses or the RCON password; mask secrets in outputs.
- New data sources: reader returns plain data → wire into `mcsm/analyzer.py` → model in
  `mcsm/models.py` → render in the report → fixture + test in `tests/`.
- The GUI (`mcsm/gui.py`) is a thin shell that calls `mcsm/cli.py` `run_*`/`start_*`
  functions; add CLI options first, then GUI fields.
