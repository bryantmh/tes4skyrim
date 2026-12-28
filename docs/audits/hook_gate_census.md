# Hook and gate census, 2026-12-28

What the hooks in `.claude/hooks/` did in 256 session transcripts (2026-11-24 to 2026-12-28, 139,428 tool
calls), read from the recorded tool results, hook records and turn-end summaries.

## Blocks by gate

| Gate | Count | Finding |
|---|---|---|
| `safe_run.py` failed a command | 2,776 | 1,114 blamed files the session never named (1,060 of them named by another session within 10 minutes); 1,434 broke only rules an Edit may leave open until the turn ends. Fixed ([how](../reference/script_convert_architecture.md#a-command-answers-only-for-its-own-files)) |
| Code rules on Edit/Write | 321 of 9,696 | Scoped to the edit's own lines; no change |
| Proof owed at turn end | 107 | Repeats of proof already shown |
| `proof_gate.py` before an edit | 75 | Only sees Edit/Write. Since 12-20 about 990 session-files of source were written through Bash and 268 through Edit/Write (pattern match, approximate). Left so on purpose: 21 of the 22 sessions that wrote source only through Bash used the proof tool anyway, and a wider gate would stop everyone more often |
| `case_gate.py` | 21 | 6 real case edits, 14 false (the case was only read or copied out), 1 unfreeze and edit in one command. Fixed: only a write to the case itself counts; replayed, the 6 are blocked and the 15 pass |
| Auto mode gave no verdict | 150 | The wrapper rewrite changed the command after its review. Open |

Smaller faults, fixed the same day: a web image link was looked for on disk (25 blocks), `proof check` run through a shell
variable was not seen (54 runs), a `.md` edit answered for broken links anywhere in the tree (at least 30 of 104 blocks),
and `git log`, `sed -n` or `find` went through the wrapper (now about 27% of shell commands skip it).

Three transcripts hold a line of zero bytes, which made `proof_gate.py` read them as empty; it now skips such lines.

## Hooks that crash

About 16 hook runs died on an import because another session had half-saved a project file, and a hook that crashes checks
nothing. `.claude/settings.json` now starts every hook through `.claude/hooks/run_hook.py`, which tries again after 1, 2
and 4 seconds.

## When the user asked why the game was open

| Date, session | Task | What the user said | Why the session did it |
|---|---|---|---|
| 12-24 `dc6071a3` | 8,775 new objective lines in a working system | "no need to check in an instance. the system was already verified and we are only adding new lines" | The gate refused an edit to `tes5_import/generated/README.md` as source |
| 12-26 `10ada4b5` | Visual fixes reported with screenshots | "you don't need to capture a before image when I already gave you one" | `proof` accepted only frames the harness took |
| 12-26 `5f660b6b` | Wording of three start prompts | "why in the world could you POSSIBLY need a test instance for this?" | It loaded the `proof` skill, which asked for a capture |
| 12-26 `49c6a15d` | Move old boat models to scanned materials | "you don't need to look at them ingame" | It wanted to look before deciding what needed work |
| 12-27 `7a7f30f4` | A fallback in the converter's voice tools | "I asked for a simple CONVERTER GUI fallback. you don't need to be testing this ingame" | The task was opened as an in-game bug |
| 12-28 `42a8b80b` | Commit finished work | "I told you to commit. why are you waiting for an instance?" | It added a check of its own |

The user added (12-28) that Redguard remaster meshes "almost never had to actually be checked ingame": a render
proves them. The skill had allowed a render only "when there is no game moment at all", and of the proof tasks still in
`temp/`, 5 used renders, 29 the window and over 200 the game.

The `proof` skill now opens with this question, `proof exempt` works without `proof start`, a `.md` file is not
source, and a user's screenshot is recorded with `proof add --kind user`.
