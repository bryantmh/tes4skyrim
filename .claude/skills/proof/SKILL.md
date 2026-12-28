---
name: proof
description: >-
  Required for every task that fixes a bug or changes what the player sees. Says where to show it:
  a window picture for the converter's GUI, a render for a remodeled mesh, the game for the rest and
  when in doubt, nothing for wording alone. Capture the bug BEFORE touching code, fix, capture the same after,
  and verify both with `tools/live/proof.py`. Load at the start of every such session.
---

# Proof: see the bug, then see it gone

Proof is how YOU learn the bug and how the user knows a merge is safe. The before is where
diagnosis starts: if you cannot capture the bug, you do not understand it yet, and no code may
change (`.claude/hooks/proof_gate.py` refuses converter/runtime edits until the session's task has a
before). Every bug that shows in game shows in a frame, a short clip, or a chart of values read from the game.
Text drawn as an image is never proof.

## 0. Where does it show? The game is one place of four

Decide this first: use the cheapest place that really shows the change. **When in doubt, the game.**

| The change | Show it with |
|---|---|
| Wording, converter-only behavior, more data, a refactor, a commit | Nothing to picture: `proof exempt` (below) |
| The converter's window | `--where gui`: a picture of the window, before and after |
| The shape, texture or material of a mesh, a Redguard remodel above all | `--where render`: `assets/redguard/visual_overhaul/review.py <model>` (beside its Redguard source) or `python -m tools.nif.nif_render` on the shipped NIF, from every side |
| Anything the game itself decides | The game |

The game decides, so a render proves nothing about: behavior, scripts, AI, dialogue, timing, sound; animation and
leaf swing; collision and how a thing drops or is held; a mesh worn or skinned on a body; transparency, glow and
other shader flags; how a thing sits in the world (floating, sunk, wrong scale, LOD); a crash. A mesh the converter
itself changed (`nif_converter.py`, collision, skin) also goes to the game, since the change reaches meshes you did not render.
Record window pictures and renders with `proof add --kind gui|render`.

The user has stopped sessions for opening the game when nothing in it could show
the change ([the record](../../../docs/audits/hook_gate_census.md#when-the-user-asked-why-the-game-was-open)).
**No game, no instance, no wait for one**, only `proof exempt --task <task> --why "..."` (no `start` needed)
and its `NO PROOF:` line in the reply, for:

- **Wording alone**: a name, description, message, label, tooltip, objective line, log line or spelling. Read
  the new text back from the built file (or the source, for the GUI) and give old and new in the reply. It is not
  wording alone when the text never appears, appears at the wrong moment or on the wrong thing, may not fit its
  box, uses new characters or a new font, or something looks the text up (a script, a condition, an icon rule).
- **Converter-only behavior**: a log line, warning, fallback, error or speed. Run the converter or its tool
  both ways and quote the output.
- **More data for a system already verified in game** (new rows in a working table): check the built data.
- **A refactor or a speed-up**: show the output is identical.

Also:

- **The user sent a screenshot of the bug: that is the before.** After `proof start`, run `proof add --task <task> --phase before --name
  <view> --kind user --file <their file> --shows "..."`. Do not retake it; capture only the after.
- **Asked only to commit: commit.** No new in-game check first; they have already confirmed it.
- The user said not to look in game: that settles it, quote them in `--why`.

## 1. Start the task (it prints prior work: read it before probing)

- **A case failed in a run** (the usual way in autonomous work):
  `python -m tools.live.proof start --task <task> --from-failure <case> --cases <folder> --instance N`
  The bug is the failure, the repro is `--from <case> --to <case>`, and the harness's failure frame
  is the before. If it says there is no frame, run step 2.
- **Anything else:** `proof start --task <task> --bug "<what the player sees>" --repro "<exact steps>"`,
  with `--case X --cases <folder>` when a case reaches the moment (extend the case that does; never
  write a throwaway one), or `--where gui|render` by the table above.

## 2. Capture the before

- **From the case:** `proof run --task <task> --phase before --instance N --token T`. The case's
  `shot <name> [-- <what it shows>]` and `clip <name> <seconds> [-- ...]` steps capture as they run, and
  a failure captures its own moment. Add those steps to the case where the bug happens (a proven
  questline accepts added `shot`/`clip`/check steps).
- **On a kept game** (`--keep`), adjusted through the bridge, never by relaunching:
  - `proof shot --task <task> --phase before --name <view> --instance N --token T --shows "<what in it is the bug>"`
  - a moment that passes quickly: `proof shot ... --burst 8 --every 0.25`, read the frames, then
    `proof pick ... --index <i>`;
  - motion or timing: `proof clip ... --seconds 4 --shows "..."` (a low-res GIF);
  - a value over time (a position, a timer): `proof sample ... --ref <FormID|player> --read "GetPos z" --seconds 10 --shows "..."`.
- **Read every item.** It must show the bug itself. If not, the bug is not reproduced: fix the repro.

## 3. Fix, build, then capture the after

Build every stage you touched (CLAUDE.md's table) and `test_instance build` again. Then the same
capture as the before: `proof run --task <task> --phase after ...` (it captures when the case reaches
the step the before failed at, so both halves show the same moment), or the same `shot`/`clip`/`sample`
with the same `--name` at the same spot.

## 4. Check and show

`python -m tools.live.proof check --task <task>`. `PROOF INCOMPLETE` means you are not done. Read
every `compare_*` (a `.gif` for clips): the after must show the bug gone, as the source game does.
Paste the links `check` printed with the case's pass count ("3/3 from checkpoint"), send each
compare with SendUserFile, and never delete the proof folder.

## Many bugs in one session

One task per bug. Every edit is charged to the task a `proof` command last named, so switch tasks by
running a proof command for the one you work on. A turn may end only when every task with changes
under it is either checked (compare links in the reply), written `PROOF PENDING: <task> -- <next step>`,
or exempt (`NO PROOF: ...` quoted). After a compaction the session summary lists every task and what
it still needs.
