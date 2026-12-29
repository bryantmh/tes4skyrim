#!/usr/bin/env python3
"""Once a day, hand whatever is new on GitHub and Discord to one Opus session; start none when nothing is.

    python tools/misc/daily_triage.py check              # list what is new; starts nothing, saves nothing
    python tools/misc/daily_triage.py run                # the daily job: check, then Opus when something is new
    python tools/misc/daily_triage.py install [--at 09:00]   # the Windows scheduled task that runs it
    python tools/misc/daily_triage.py start-from <ISO time>  # look for news from this moment on

See: docs/reference/daily_triage.md
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from core.subprocess_flags import POPEN_FLAGS
from tools.misc import discord_bugs

GITHUB_REPO = "bryantmh/tes4skyrim"
#: The account the maintainer and the daily session both post from; its comments and PRs are never news.
OWN_LOGIN = "bryantmh"
FORUM = "bug-reports"
#: The GitHub branch that mirrors local master, which the session's PRs go against.
MIRROR = "next"
#: Seconds GitHub gets to mark PRs merged once the mirror has moved.
MERGE_WAIT = 30
#: State, each day's news, and each session's report.
WORK_DIR = REPO / "logs" / "daily_triage"
STATE_FILE = WORK_DIR / "state.json"
PROMPT_FILE = Path(__file__).with_name("daily_triage_prompt.md")
#: The session's own checkout, so the shared working tree is never touched.
WORKTREE = REPO.parent / "tesconversion-daily"
EXTENSIONS = Path.home() / ".vscode" / "extensions"
TASK_NAME = "TESConversion daily triage"
#: Discord ids count milliseconds from this Unix time, shifted left by 22 bits.
DISCORD_EPOCH_MS = 1420070400000


def when(stamp: str) -> datetime:
    """An API timestamp as an aware datetime."""
    return datetime.fromisoformat(stamp)


def event(kind: str, where: str, author: str, at: str, text: str, url: str) -> dict:
    """One piece of news."""
    return {"kind": kind, "where": where, "author": author, "at": at, "text": text or "", "url": url}


def gh_list(path: str) -> list:
    """Every page of one GitHub list endpoint."""
    done = subprocess.run(["gh", "api", "--paginate", "--slurp", f"repos/{GITHUB_REPO}/{path}"],
                          capture_output=True, text=True, encoding="utf-8", timeout=300, check=False, **POPEN_FLAGS)
    if done.returncode:
        sys.exit(f"GitHub {path}: {done.stderr.strip()}")
    return [item for page in json.loads(done.stdout) for item in page]


def is_outside(user: dict) -> bool:
    """Whether a GitHub user is someone other than this project's own account or a bot."""
    return bool(user) and user["login"] != OWN_LOGIN and user.get("type") != "Bot"


def item_events(items: list, since: datetime) -> list:
    """New issues, other people's new PRs, and PRs merged, from the issues endpoint."""
    out = []
    for item in items:
        pull = item.get("pull_request")
        where = f"{'PR' if pull else 'issue'} #{item['number']}: {item['title']}"
        login = (item["user"] or {}).get("login", "ghost")
        if when(item["created_at"]) > since and (not pull or is_outside(item["user"])):
            out.append(event("new PR" if pull else "new issue", where, login, item["created_at"], item["body"],
                             item["html_url"]))
        merged = pull and pull.get("merged_at")
        if merged and when(merged) > since:
            out.append(event("PR merged", where, login, merged, item["body"], item["html_url"]))
    return out


def comment_events(comments: list, since: datetime, stamp: str = "created_at") -> list:
    """Other people's comments or reviews written after `since`."""
    return [event("GitHub comment", c["html_url"].split("#")[0], c["user"]["login"], c[stamp], c["body"], c["html_url"])
            for c in comments if c.get(stamp) and is_outside(c["user"]) and when(c[stamp]) > since]


def push_events(pulls: list, heads: dict) -> list:
    """Other people's open PRs whose newest commit differs from the one last seen."""
    return [event("new commits on a PR", f"PR #{p['number']}: {p['title']}", p["user"]["login"], p["updated_at"],
                  f"The PR's head is now {p['head']['sha']}; it was {heads[str(p['number'])]}.", p["html_url"])
            for p in pulls
            if is_outside(p["user"]) and heads.get(str(p["number"]), p["head"]["sha"]) != p["head"]["sha"]]


def open_heads(pulls: list) -> dict:
    """Each open PR's newest commit, by number."""
    return {str(p["number"]): p["head"]["sha"] for p in pulls}


def github_events(since: datetime, heads: dict) -> tuple:
    """(news, open PR heads by number) from GitHub."""
    stamp = since.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    items = gh_list(f"issues?state=all&per_page=100&since={stamp}")
    news = item_events(items, since)
    for path in ("issues/comments", "pulls/comments"):
        news += comment_events(gh_list(f"{path}?per_page=100&since={stamp}"), since)
    for item in items:
        if item.get("pull_request"):
            news += comment_events(gh_list(f"pulls/{item['number']}/reviews?per_page=100"), since, "submitted_at")
    pulls = gh_list("pulls?state=open&per_page=100")
    return news + push_events(pulls, heads), open_heads(pulls)


def message_events(thread: dict, messages: list, since: datetime) -> list:
    """A forum post's new messages, but for the bot's and the maintainer's replies in it."""
    out = []
    for msg in messages:
        opening = msg["id"] == thread["id"]
        own = msg["author"].get("bot") or (msg["author"]["username"] == OWN_LOGIN and not opening)
        if own or when(msg["timestamp"]) <= since:
            continue
        files = "".join(f"\n[attachment: {a['filename']}]" for a in msg["attachments"])
        out.append(event("new Discord post" if opening else "Discord reply",
                         f"Discord post {thread['id']}: {thread['name']}", discord_bugs.author_name(msg),
                         msg["timestamp"], msg["content"] + files,
                         f"https://discord.com/channels/{discord_bugs.DEFAULT_GUILD}/{thread['id']}/{msg['id']}"))
    return out


def discord_events(since: datetime) -> list:
    """News from every post of the bug report forum, archived ones included."""
    token = discord_bugs.bot_token()
    guild = discord_bugs.DEFAULT_GUILD
    first_id = (int(since.timestamp() * 1000) - DISCORD_EPOCH_MS) << 22
    news = []
    for thread in discord_bugs.forum_threads(discord_bugs.channel_id(FORUM, guild, token), guild, token, True):
        if int(thread.get("last_message_id") or thread["id"]) >= first_id:
            news += message_events(thread, discord_bugs.channel_messages(thread["id"], token, 1000), since)
    return news


def load_state() -> dict:
    """The last finished run's state; without one the job stops rather than replay every old report."""
    if not STATE_FILE.is_file():
        sys.exit(f"{STATE_FILE} is missing: run `daily_triage.py start-from <ISO time>` first")
    return json.loads(STATE_FILE.read_text(encoding="utf-8"))


def save_state(state: dict) -> None:
    """Replaces the state file in one step."""
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    part = STATE_FILE.with_suffix(".part")
    part.write_text(json.dumps(state, indent=1), encoding="utf-8")
    part.replace(STATE_FILE)


def collect() -> tuple:
    """(news oldest first, the state to save once it is handled)."""
    state = load_state()
    since = when(state["since"])
    started = datetime.now(timezone.utc).isoformat()
    news, heads = github_events(since, state["heads"])
    news = sorted(news + discord_events(since), key=lambda e: when(e["at"]))
    return news, {"since": started, "heads": heads}


def claude_program() -> str:
    """The claude program: on PATH, else the newest VS Code extension's own."""
    found = shutil.which("claude")
    if found:
        return found
    built_in = list(EXTENSIONS.glob("anthropic.claude-code-*/resources/native-binary/claude.exe"))
    if not built_in:
        sys.exit("no claude program on PATH or in the VS Code extension")
    return str(max(built_in, key=lambda p: [int(n) for n in re.findall(r"\d+", p.parts[-4])]))


def git(*args, cwd: Path = REPO) -> None:
    """Run one git command; a failure stops the job."""
    subprocess.run(["git", *args], cwd=cwd, check=True, timeout=600, **POPEN_FLAGS)


def publish_mirror() -> None:
    """Copies local master to the mirror branch, so GitHub marks the PRs merged into it."""
    git("push", "origin", f"+master:refs/heads/{MIRROR}")
    time.sleep(MERGE_WAIT)


def ready_worktree() -> None:
    """Puts the session's checkout on local master; it is made the first time."""
    git("fetch", "origin")
    if WORKTREE.exists():
        git("switch", "--detach", "master", cwd=WORKTREE)
    else:
        git("worktree", "add", "--detach", str(WORKTREE), "master")


def run_session(news: list, label: str) -> bool:
    """One Opus session over the news; True when it finished. Its report is saved as `<label>.md`."""
    news_file = WORK_DIR / f"{label}-news.json"
    news_file.write_text(json.dumps(news, indent=1, ensure_ascii=False), encoding="utf-8")
    prompt = PROMPT_FILE.read_text(encoding="utf-8")
    for key, value in (("{NEWS}", news_file), ("{REPO}", REPO), ("{WORKTREE}", WORKTREE)):
        prompt = prompt.replace(key, value.as_posix())
    ready_worktree()
    done = subprocess.run([claude_program(), "-p", "--model", "opus", "--permission-mode", "auto", "--name",
                           f"daily triage {label}", "--add-dir", str(REPO), "--output-format", "json"],
                          cwd=WORKTREE, input=prompt, capture_output=True, text=True, encoding="utf-8", check=False,
                          **POPEN_FLAGS)
    (WORK_DIR / f"{label}-session.json").write_text(done.stdout + done.stderr, encoding="utf-8")
    result = json.loads(done.stdout) if done.returncode == 0 else {"is_error": True}
    if result.get("is_error"):
        return False
    (WORK_DIR / f"{label}.md").write_text(result["result"], encoding="utf-8")
    return True


def cmd_check(_args) -> int:
    """Print what is new."""
    news, _state = collect()
    for e in news:
        print(f"{e['at'][:16]}  {e['kind']:20} {e['author']:24} {e['where']}")
    print(f"{len(news)} new since {load_state()['since']}")
    return 0


def log_run(label: str, text: str) -> None:
    """Add one line to the job's history."""
    with (WORK_DIR / "runs.log").open("a", encoding="utf-8") as log:
        log.write(f"{label}  {text}\n")


def cmd_run(_args) -> int:
    """The daily job; whatever fails leaves the state alone, so the next run covers the same news."""
    label = datetime.now().strftime("%Y-%m-%d-%H%M")
    try:
        publish_mirror()
        news, state = collect()
        ok = not news or run_session(news, label)
    except (Exception, SystemExit) as err:
        log_run(label, f"FAILED: {err!r}")
        raise
    if ok:
        save_state(state)
    log_run(label, f"{len(news)} new  {'done' if ok else 'SESSION FAILED'}")
    return 0 if ok else 1


def cmd_start_from(args) -> int:
    """Set the moment news starts from, with the open PRs as they are now."""
    since = when(args.time).astimezone(timezone.utc)
    save_state({"since": since.isoformat(), "heads": open_heads(gh_list("pulls?state=open&per_page=100"))})
    print(f"news starts from {since.isoformat()}")
    return 0


def cmd_install(args) -> int:
    """Register the daily task: on the user's desktop, late when the PC was off, never two at once."""
    python = Path(sys.executable).with_name("pythonw.exe")
    script = (f"$a = New-ScheduledTaskAction -Execute '{python}' -Argument '\"{Path(__file__).resolve()}\" run' "
              f"-WorkingDirectory '{REPO}'; $t = New-ScheduledTaskTrigger -Daily -At '{args.at}'; "
              "$s = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew "
              "-AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 20); "
              f"Register-ScheduledTask -TaskName '{TASK_NAME}' -Action $a -Trigger $t -Settings $s -Force")
    return subprocess.run(["powershell", "-NoProfile", "-Command", script], check=False, **POPEN_FLAGS).returncode


def main() -> int:
    """Parse arguments and run one subcommand."""
    if sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    sub.add_parser("run")
    sub.add_parser("install").add_argument("--at", default="09:00")
    sub.add_parser("start-from").add_argument("time")
    args = parser.parse_args()
    return {"check": cmd_check, "run": cmd_run, "install": cmd_install, "start-from": cmd_start_from}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
