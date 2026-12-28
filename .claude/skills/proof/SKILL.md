---
name: proof
description: >-
  Required for every task that fixes a bug or changes behavior: capture the bug in game BEFORE
  touching code (a still, a clip, or a chart of game values), fix, capture the same moment after,
  and verify both with `tools/live/proof.py`. Load at the start of every such session.
---

# Proof: see the bug, then see it gone

Proof is how YOU learn the bug and how the user knows a merge is safe. The before is where
diagnosis starts: if you cannot capture the bug, you do not understand it yet, and no code may
change (`.claude/hooks/proof_gate.py` refuses converter/runtime edits until the session's task has a
before). Every in-game bug shows in a frame, a short clip, or a chart of values read from the game.
Text drawn as an image is never proof.

## 1. Start the task (it prints prior work: read it before probing)

- **A case failed in a run** (the usual way in autonomous work):
  `python -m tools.live.proof start --task <task> --from-failure <case> --cases <folder> --instance N`
  The bug is the failure, the repro is `--from <case> --to <case>`, and the harness's failure frame
  is the before. If it says there is no frame, run step 2.
- **Anything else:** `proof start --task <task> --bug "<what the player sees>" --repro "<exact steps>"`,
  with `--case X --cases <folder>` when a case reaches the moment (extend the case that does; never
  write a throwaway one). `--where gui|render` only when there is no game moment at all.
- No behavior to show (a refactor, a speed-up): `proof exempt --task <task> --why "..."`, and quote the
  printed `NO PROOF:` line in your reply.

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
