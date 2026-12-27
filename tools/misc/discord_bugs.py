#!/usr/bin/env python3
"""Read, answer and close bug reports and help threads on the project's Discord server.

    python tools/misc/discord_bugs.py list [--forum bug-reports] [--all]
    python tools/misc/discord_bugs.py show <thread id | title substring> [--no-download]
    python tools/misc/discord_bugs.py channel question-and-answer [--author NAME] [--grep RE] [--limit N]
    python tools/misc/discord_bugs.py reply <thread id> <text file>
    python tools/misc/discord_bugs.py close <thread id> [--tag Fixed] [--message <text file>]

The bot token comes from $DISCORD_BOT_TOKEN or the repo's gitignored `.env`.
`show` saves attachments to temp/discord/<thread id>/ and prints their paths.
A closed post is not locked: any reply opens it again. `close` needs Manage Threads.
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
API = "https://discord.com/api/v10"
#: The project's server ("TES Auto-Convert"); override with --guild.
DEFAULT_GUILD = "1534596230204756180"
#: Where `show` saves a thread's attachments, one folder per thread.
DOWNLOAD_ROOT = REPO / "temp" / "discord"
#: The most tags Discord lets one post carry.
MAX_TAGS = 5
#: The reaction that marks a closed post: a green checkmark, URL-encoded.
CHECKMARK = "%E2%9C%85"


def bot_token():
    """Return the bot token from the environment or the repo's `.env`."""
    token = os.environ.get("DISCORD_BOT_TOKEN")
    env_file = REPO / ".env"
    if not token and env_file.is_file():
        match = re.search(r'^DISCORD_BOT_TOKEN\s*=\s*"?([^"\s]+)', env_file.read_text(), re.M)
        token = match and match.group(1)
    if not token:
        sys.exit("DISCORD_BOT_TOKEN is not set (environment or .env)")
    return token


def _request(url, token):
    """Build an authenticated request; Discord requires a DiscordBot user agent."""
    return urllib.request.Request(url, headers={
        "Authorization": f"Bot {token}", "User-Agent": "DiscordBot (tes-bug-reader, 1.0)"})


def api_get(path, token, params=None):
    """GET one API path as JSON, waiting out rate limits."""
    query = "&".join(f"{k}={v}" for k, v in (params or {}).items() if v is not None)
    url = f"{API}{path}" + (f"?{query}" if query else "")
    for _ in range(5):
        try:
            with urllib.request.urlopen(_request(url, token), timeout=30) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as err:
            if err.code != 429:
                sys.exit(f"Discord API {err.code} on {path}: {err.read().decode(errors='replace')}")
            time.sleep(float(json.load(err).get("retry_after", 1)) + 0.1)
    sys.exit(f"Discord API kept rate-limiting {path}")


def api_send(method, path, token, body):
    """Send `body` as JSON to one API path; return the JSON answer, None when it is empty."""
    req = _request(f"{API}{path}", token)
    req.method, req.data = method, json.dumps(body).encode()
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read() or "null")
    except urllib.error.HTTPError as err:
        sys.exit(f"Discord API {err.code} on {method} {path}: {err.read().decode(errors='replace')}")


def channels_by_name(guild, token):
    """Map every channel name in the server to its channel object."""
    return {c["name"]: c for c in api_get(f"/guilds/{guild}/channels", token)}


def channel_id(name_or_id, guild, token):
    """Resolve a channel name (or pass through a numeric id)."""
    if name_or_id.isdigit():
        return name_or_id
    found = channels_by_name(guild, token).get(name_or_id)
    if not found:
        sys.exit(f"no channel named {name_or_id!r}")
    return found["id"]


def archived_threads(forum_id, token):
    """Yield every archived public thread of a forum, newest first."""
    before = None
    while True:
        page = api_get(f"/channels/{forum_id}/threads/archived/public", token,
                       {"limit": 100, "before": before})
        yield from page["threads"]
        if not page.get("has_more") or not page["threads"]:
            return
        before = page["threads"][-1]["thread_metadata"]["archive_timestamp"]


def forum_threads(forum_id, guild, token, include_archived):
    """Return the forum's threads (open ones, plus archived when asked), newest first."""
    active = api_get(f"/guilds/{guild}/threads/active", token)["threads"]
    threads = [t for t in active if t.get("parent_id") == forum_id]
    if include_archived:
        threads += list(archived_threads(forum_id, token))
    return sorted(threads, key=lambda t: int(t["id"]), reverse=True)


def channel_messages(chan_id, token, limit):
    """Return up to `limit` most recent messages of a channel or thread, oldest first."""
    messages, before = [], None
    while len(messages) < limit:
        page = api_get(f"/channels/{chan_id}/messages", token,
                       {"limit": min(100, limit - len(messages)), "before": before})
        messages += page
        if len(page) < 100:
            break
        before = page[-1]["id"]
    return messages[::-1]


def author_name(msg):
    """Return the display name and username of a message's author."""
    author = msg["author"]
    shown = author.get("global_name") or author["username"]
    return shown if shown == author["username"] else f"{shown} ({author['username']})"


def download(url, dest, token):
    """Save one attachment to `dest` unless it is already there."""
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(_request(url, token), timeout=60) as resp:
            dest.write_bytes(resp.read())
    return dest


def print_message(msg, save_dir, token):
    """Print one message with its attachments (saved under `save_dir` when given)."""
    stamp = msg["timestamp"][:16].replace("T", " ")
    reply = msg.get("referenced_message")
    print(f"--- {stamp}  {author_name(msg)}  [{msg['id']}]")
    if reply:
        print(f"    (reply to {author_name(reply)}: {reply['content'][:80]!r})")
    if msg["content"]:
        print(msg["content"])
    for att in msg["attachments"]:
        where = att["url"]
        if save_dir:
            where = download(att["url"], save_dir / f"{att['id']}_{att['filename']}", token)
            where = where.relative_to(REPO).as_posix()
        print(f"    [attachment] {att['filename']} ({att['size']:,} bytes) -> {where}")
    for embed in msg.get("embeds", []):
        print(f"    [embed] {embed.get('title') or ''} {embed.get('url') or ''}".rstrip())


def cmd_list(args, token):
    """List the forum's report threads."""
    forum = channel_id(args.forum, args.guild, token)
    for t in forum_threads(forum, args.guild, token, args.all):
        state = "archived" if t["thread_metadata"].get("archived") else "open"
        created = t["thread_metadata"].get("create_timestamp", "")[:10]
        print(f"{t['id']}  {created}  {state:8}  {t.get('message_count', 0):3} msgs  {t['name']}")


def find_thread(query, forum, guild, token):
    """Resolve a thread id or a title substring to one thread id."""
    if query.isdigit():
        return query
    hits = [t for t in forum_threads(forum, guild, token, True) if query.lower() in t["name"].lower()]
    if len(hits) != 1:
        names = "\n".join(f"  {t['id']}  {t['name']}" for t in hits)
        sys.exit(f"{len(hits)} threads match {query!r}" + (f":\n{names}" if hits else ""))
    return hits[0]["id"]


def cmd_show(args, token):
    """Print a whole report thread and save its attachments."""
    forum = channel_id(args.forum, args.guild, token)
    thread_id = find_thread(args.thread, forum, args.guild, token)
    thread = api_get(f"/channels/{thread_id}", token)
    print(f"=== {thread['name']}  [{thread_id}]")
    save_dir = None if args.no_download else DOWNLOAD_ROOT / thread_id
    for msg in channel_messages(thread_id, token, args.limit):
        print_message(msg, save_dir, token)


def cmd_channel(args, token):
    """Print a text channel's recent messages, optionally filtered."""
    chan = channel_id(args.channel, args.guild, token)
    pattern = re.compile(args.grep, re.I) if args.grep else None
    save_dir = None if args.no_download else DOWNLOAD_ROOT / chan
    for msg in channel_messages(chan, token, args.limit):
        if args.author and args.author.lower() not in author_name(msg).lower():
            continue
        if pattern and not pattern.search(msg["content"]):
            continue
        print_message(msg, save_dir, token)


def post_file(thread_id, path, token):
    """Post a text file's contents to a thread, pinging nobody."""
    text = Path(path).read_text(encoding="utf-8").strip()
    api_send("POST", f"/channels/{thread_id}/messages", token, {"content": text, "allowed_mentions": {"parse": []}})


def cmd_reply(args, token):
    """Answer one thread."""
    post_file(args.thread, args.message, token)
    print(f"replied to {args.thread}")


def cmd_close(args, token):
    """Answer (optionally), tag, checkmark and close one forum post, leaving it unlocked."""
    thread = api_get(f"/channels/{args.thread}", token)
    tags = {t["name"]: t["id"] for t in api_get(f"/channels/{thread['parent_id']}", token)["available_tags"]}
    if args.tag not in tags:
        sys.exit(f"no tag {args.tag!r}; the forum has {', '.join(tags)}")
    kept = [t for t in thread.get("applied_tags", []) if t not in (tags[args.tag], tags.get("New"))]
    if args.message:
        post_file(args.thread, args.message, token)
    api_send("PATCH", f"/channels/{args.thread}", token,
             {"archived": False, "applied_tags": [tags[args.tag], *kept][:MAX_TAGS]})
    api_send("PUT", f"/channels/{args.thread}/messages/{args.thread}/reactions/{CHECKMARK}/@me", token, {})
    done = api_send("PATCH", f"/channels/{args.thread}", token, {"archived": True})
    print(f"closed={done['thread_metadata']['archived']}  {args.tag}  {done['name']}")


def main():
    """Parse arguments and run one subcommand."""
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--guild", default=DEFAULT_GUILD)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_list = sub.add_parser("list", help="list report threads")
    p_list.add_argument("--forum", default="bug-reports")
    p_list.add_argument("--all", action="store_true", help="include archived threads")
    p_show = sub.add_parser("show", help="print one thread and save its attachments")
    p_show.add_argument("thread")
    p_show.add_argument("--forum", default="bug-reports")
    p_show.add_argument("--limit", type=int, default=500)
    p_show.add_argument("--no-download", action="store_true")
    p_chan = sub.add_parser("channel", help="print a text channel's recent messages")
    p_chan.add_argument("channel")
    p_chan.add_argument("--author")
    p_chan.add_argument("--grep")
    p_chan.add_argument("--limit", type=int, default=100)
    p_chan.add_argument("--no-download", action="store_true")
    p_reply = sub.add_parser("reply", help="answer one thread")
    p_reply.add_argument("thread")
    p_reply.add_argument("message", help="text file to post")
    p_close = sub.add_parser("close", help="tag and close one forum post")
    p_close.add_argument("thread")
    p_close.add_argument("--tag", default="Fixed")
    p_close.add_argument("--message", help="text file to post first")
    args = parser.parse_args()
    {"list": cmd_list, "show": cmd_show, "channel": cmd_channel, "reply": cmd_reply, "close": cmd_close}[args.cmd](args, bot_token())


if __name__ == "__main__":
    main()
