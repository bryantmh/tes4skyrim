---
name: proof
description: >-
  Required for every task that fixes a bug or changes behavior: reproduce the bug in game BEFORE
  touching code, screenshot it as the "before", then after the fix screenshot the same spot as the
  "after" and verify both with `tools/live/proof.py`. Load at the start of every such session.
---

# Proof: before and after, every time

No fix is reported without a checked before/after pair. The tool does the bookkeeping and refuses
blank frames, missing pairs, identical images and an "after" taken on the same build as its "before".

## 1. Before any code change: reproduce and shoot the bug

1. Write down the bug and the **exact** steps that show it. Then start the proof
   (`<task>` is a short slug such as `nehrim_door_crash`):

   ```bash
   python -m tools.live.proof start --task <task> --bug "<what the player sees>" --repro "<exact steps>"
   ```

2. Reproduce it on a headless instance (load the **test-instances** skill for the commands):
   - `checkout` → `build --mod <output folder>` → reach the moment one of these ways:
     - a quest case: `questtest`/`mwtest --cases <folder> --from X --to X --fast --keep`
       (`--from X --to X` from the nearest checkpoint; never a throwaway case);
     - no case: `launch`, then bridge console lines (`coc <cell>`, `player.placeatme <id>`, ...).
   - Point the camera at the subject: third person or `tfc`; side and top views when it helps.

3. Shoot it. Take one shot per view, each with its own `--name`:

   ```bash
   python -m tools.live.proof shot --task <task> --phase before --name main --instance N --token T
   ```

4. **Read the image.** It must show the bug itself. If it doesn't, the bug isn't reproduced
   yet: fix the reproduction and update `--repro` (`start --force`). No theory, no code before this.

   Can't reproduce it? Stop and report what you tried; don't fix blind.

Proof that isn't in game (a GUI window, a mesh render): make the image your own way and record it
with `proof add --task <task> --phase before --name <view> --file <png>`.

## 2. Fix, then build

Make the fix, run targeted tests, then build every stage you touched (CLAUDE.md's table). Then
`test_instance build` again: the instance keeps the old files until you do.

## 3. After: same steps, same spot

1. Relaunch and follow the **same** `--repro` steps and camera as the before shot.
2. Shoot each view under the name its before shot used:

   ```bash
   python -m tools.live.proof shot --task <task> --phase after --name main --instance N --token T
   ```

3. Check and get the report links:

   ```bash
   python -m tools.live.proof check --task <task>
   ```

   `PROOF INCOMPLETE` means you aren't done. Fix the listed problem and shoot again.

4. **Read every `compare_<name>.png`.** The after must show the bug gone and match the source
   game's behavior. If it still looks wrong, keep working; don't report it.
5. Check the instance back in. Paste the links that `check` printed into your reply, along with the
   pass count of any case ("3/3 from checkpoint"), and send each `compare_*.png` with SendUserFile.
   Never delete the proof folder.

`.claude/hooks/proof_gate.py` enforces this. A turn can't end while a `compare_*.png` link that
`check` printed during the turn is missing from your reply, or while your reply links an image file
that doesn't exist.
