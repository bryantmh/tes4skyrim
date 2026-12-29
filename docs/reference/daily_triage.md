# Daily triage

**Code:** `tools/misc/daily_triage.py`, `tools/misc/daily_triage_prompt.md`

A Windows scheduled task ("TESConversion daily triage", 9:00) runs `daily_triage.py run`. The check is plain code;
Opus starts only when it finds something.

## What counts as new

- a new issue (the maintainer's own too), or someone else's new PR
- someone else's comment, review or review comment
- a new commit on someone else's open PR
- any PR merged, so that the report it fixed gets closed
- a new post in Discord's `bug-reports` forum, or a reply to one, archived posts included

Comments, PRs and Discord replies by `bryantmh`, and anything a bot writes, are never news: the session posts from
those accounts and would wake itself. Edits are not seen.

## Skipped days and failures

`logs/daily_triage/state.json` holds the time of the last run that finished, and the newest commit of each open PR. A
run covers everything after that time, however long ago. It moves on only when there was nothing new or the session
finished, so a failed check or session is covered by the next run. A PC that was off at 9:00 runs the job when it is
back. With no state file the job stops; `start-from <time>` writes one.

## <a id="next"></a>PRs go against `next`

Pushing `master` publishes a release, so local `master` runs far ahead of GitHub's. Each run first copies local
`master` to the GitHub branch `next` (a forced push of that branch alone; committed work becomes public there, and no
release or tag starts from it). The session starts from local `master` and opens its PRs against `next`, so a PR shows
only its own change.

To take a PR: `git fetch`, then `git merge origin/<its branch>` on local `master`. The next run moves `next`, GitHub
marks the PR merged, and the session closes the report it fixed. A squash or cherry-pick makes a new commit, which
GitHub does not recognize; close such a PR by hand. Do not press Merge on GitHub: the next run would overwrite it.

## The session

It works in its own checkout, `../tesconversion-daily`, with its own `export/` and `output/`, in auto permission mode.
The prompt file says what it may do: PRs from `daily/*` branches, comments, reviews, closing reports; never `master`.

## <a id="proof"></a>Proof is in the PR's description

**Code:** `tools/misc/pr_proof.py`

Each PR's description ends with its before and after pictures; a second run replaces them. GitHub's API takes no attachments, so the pictures are
committed to the `proof` branch (stills as JPEG), which shares no history with `master`, and the description shows them from there.
Deleting that branch breaks the pictures in every PR.

## Files in `logs/daily_triage/`

`runs.log` has a line per run. Per session: `<time>.md` its report, `<time>-news.json` what it was given,
`<time>-session.json` the raw answer. `images/` holds the pictures the reports link.

`check` lists what is new without starting anything. Turn the job off with
`Disable-ScheduledTask "TESConversion daily triage"`.
