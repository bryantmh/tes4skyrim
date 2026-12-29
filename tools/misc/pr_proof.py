#!/usr/bin/env python3
"""Show proof pictures in a GitHub PR's description.

    python tools/misc/pr_proof.py <PR number> <text file> <image or gif>...

The text file says what the pictures show; a proof section already there is replaced. GitHub's API takes no
attachments, so the pictures are committed to the repo's `proof` branch, which no other branch contains.
See: docs/reference/daily_triage.md#proof
"""
import argparse
import base64
import io
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from core.subprocess_flags import POPEN_FLAGS

GITHUB_REPO = "bryantmh/tes4skyrim"
BRANCH = "proof"
#: The widest a still is shown; a side by side of two 1440p frames stays readable.
MAX_WIDTH = 2560
#: What encloses the proof section in a description; unseen on the page.
START, END = "<!-- proof -->", "<!-- /proof -->"


def run(*cmd, stdin: str = None) -> str:
    """One command's output; a failure stops the script with its message."""
    done = subprocess.run(cmd, cwd=REPO, input=stdin, capture_output=True, text=True, encoding="utf-8", check=False,
                          timeout=300, **POPEN_FLAGS)
    if done.returncode:
        sys.exit(f"{' '.join(cmd[:4])}: {done.stderr.strip()}")
    return done.stdout.strip()


def ready_branch() -> None:
    """Makes the proof branch the first time: one empty commit with no parent."""
    if run("git", "ls-remote", "origin", f"refs/heads/{BRANCH}"):
        return
    tree = run("git", "mktree", stdin="")
    commit = run("git", "commit-tree", tree, "-m", "Pictures shown in pull requests")
    run("git", "push", "origin", f"{commit}:refs/heads/{BRANCH}")


def web_copy(path: Path) -> tuple:
    """(file name, bytes) to upload: a GIF as it is, a still as a JPEG no wider than MAX_WIDTH."""
    if path.suffix.lower() == ".gif":
        return path.name, path.read_bytes()
    with Image.open(path) as image:
        still = image.convert("RGB")
    still.thumbnail((MAX_WIDTH, MAX_WIDTH))
    out = io.BytesIO()
    still.save(out, "JPEG", quality=88)
    return path.with_suffix(".jpg").name, out.getvalue()


def upload(folder: str, path: Path) -> str:
    """Commits one picture to the proof branch, as this repo's git author; its markdown."""
    name, data = web_copy(path)
    author = {"name": run("git", "config", "user.name"), "email": run("git", "config", "user.email")}
    body = {"message": f"{folder}: {name}", "branch": BRANCH, "content": base64.b64encode(data).decode(),
            "committer": author, "author": author}
    answer = run("gh", "api", "-X", "PUT", f"repos/{GITHUB_REPO}/contents/{folder}/{name}", "--input", "-",
                 stdin=json.dumps(body))
    return f"![{path.stem}]({json.loads(answer)['content']['download_url']})"


def with_proof(body: str, proof: str) -> str:
    """A PR description with its proof section set to `proof`: replaced where it stands, else added at the end."""
    section = f"{START}\n## Proof\n\n{proof}\n{END}"
    if START in body and END in body:
        return body[:body.index(START)] + section + body[body.index(END) + len(END):]
    return f"{body.strip()}\n\n{section}"


def main() -> int:
    """Upload the pictures and write them into the description."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pr", type=int)
    parser.add_argument("text", type=Path)
    parser.add_argument("images", type=Path, nargs="+")
    args = parser.parse_args()
    text = args.text.read_text(encoding="utf-8").strip()
    ready_branch()
    folder = f"pr-{args.pr}/{datetime.now(timezone.utc):%Y%m%d-%H%M%S}"
    pictures = [upload(folder, image) for image in args.images]
    body = run("gh", "pr", "view", str(args.pr), "--repo", GITHUB_REPO, "--json", "body", "--jq", ".body")
    print(run("gh", "pr", "edit", str(args.pr), "--repo", GITHUB_REPO, "--body-file", "-",
              stdin=with_proof(body, "\n\n".join([text, *pictures]))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
