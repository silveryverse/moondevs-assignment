"""One public YouTube channel to one Discord webhook."""
import argparse
import http.client as http
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import time
import xml.etree.ElementTree as ET
from contextlib import closing
from datetime import datetime

ROOT = Path(__file__).resolve().parent
ATOM = "{http://www.w3.org/2005/Atom}"
YT = "{http://www.youtube.com/xml/schemas/2015}"


def parse_feed(xml, channel):
    feed = ET.fromstring(xml)
    # YouTube sometimes omits UC on the feed itself.
    feed_id = feed.findtext(YT + "channelId")
    if feed.tag != ATOM + "feed" or feed_id not in (channel, channel.removeprefix("UC")):
        raise ValueError("Unexpected feed")
    videos = {}
    for item in feed.findall(ATOM + "entry"):
        key = item.findtext(YT + "videoId", "")
        title = item.findtext(ATOM + "title", "").strip()
        published = datetime.fromisoformat(item.findtext(ATOM + "published", ""))
        if not re.fullmatch(r"[\w-]{11}", key, re.ASCII) or not title or not published.tzinfo:
            raise ValueError("Invalid entry")
        if item.findtext(YT + "channelId", channel) != channel:
            raise ValueError("Wrong channel")
        videos[key] = (key, title, published.timestamp())
    return list(videos.values())


def poll(db, channel, xml, send):
    videos = parse_feed(xml, channel)
    db.execute("CREATE TABLE IF NOT EXISTS source (channel TEXT PRIMARY KEY)")
    db.execute("""CREATE TABLE IF NOT EXISTS videos (
        id TEXT PRIMARY KEY, title TEXT, published REAL, state TEXT)""")
    with db:
        source = db.execute("SELECT channel FROM source").fetchone()
        if source and source[0] != channel:
            raise ValueError("Database belongs to another channel")
        if not source:
            db.execute("INSERT INTO source VALUES (?)", (channel,))
        for key, title, stamp in videos:
            db.execute("""INSERT INTO videos VALUES (?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET title=excluded.title""",
                       (key, title, stamp, "pending" if source else "seed"))
    if not source:
        print(f"Seeded {len(videos)} existing videos. No posts.")
        return

    queue = db.execute("""SELECT id,title FROM videos WHERE state='pending'
                          ORDER BY published,id""").fetchall()
    if not queue:
        print("No new uploads. Skipped known IDs.")
    for key, title in queue:
        send(f"{title}\nhttps://www.youtube.com/watch?v={key}")
        with db:
            db.execute("UPDATE videos SET state='sent' WHERE id=?", (key,))
        print("Confirmed", key)


class RetryLater(Exception):
    def __init__(self, delay):
        self.delay = delay


def request(host, path, payload=None):
    body = json.dumps(payload) if payload else None
    with closing(http.HTTPSConnection(host, timeout=15)) as conn:
        conn.request("POST" if payload else "GET", path, body,
                     {"Content-Type": "application/json", "User-Agent": "StudioReleaseBot/1.0"})
        response = conn.getresponse()
        data = response.read()
        if response.status == 429:
            delay = response.getheader("Retry-After")
            try:
                seconds = float(delay or json.loads(data)["retry_after"])
            except (KeyError, TypeError, ValueError):
                seconds = 60
            raise RetryLater(max(1, seconds) if math.isfinite(seconds) else 60)
        if response.status >= 500 or response.status == 408:
            raise RetryLater(30)
        if response.status != 200:
            raise SystemExit(f"HTTP {response.status}. Check configuration and permissions.")
        return data


def deliver(path, content):
    result = json.loads(request("discord.com", path + "?wait=true",
                                {"content": content, "allowed_mentions": {"parse": []}}))
    if not isinstance(result, dict) or not result.get("id"):
        raise ValueError("Missing confirmation")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true", help="run offline samples")
    mode.add_argument("--once", action="store_true", help="one live poll")
    mode.add_argument("--watch", action="store_true", help="poll every 60 seconds")
    args = parser.parse_args()
    if args.demo:
        with closing(sqlite3.connect(":memory:")) as db:
            for name in ("seed", "upload", "upload"):
                print("Reading", name + ".xml")
                poll(db, "demo", (ROOT / (name + ".xml")).read_bytes(),
                     lambda msg: print("[simulated Discord]", msg))
        return

    channel = os.getenv("YOUTUBE_CHANNEL_ID", "")
    hook = re.fullmatch(r"https://discord\.com(/api/webhooks/[0-9]+/[\w.-]+)",
                        os.getenv("DISCORD_WEBHOOK_URL", ""), re.ASCII)
    if not hook or not re.fullmatch(r"UC[\w-]{22}", channel, re.ASCII):
        parser.error("Check YOUTUBE_CHANNEL_ID and DISCORD_WEBHOOK_URL")
    backoff = 30
    with closing(sqlite3.connect(ROOT / "release.sqlite3")) as db:
        while True:
            try:
                xml = request("www.youtube.com", "/feeds/videos.xml?channel_id=" + channel)
                poll(db, channel, xml, lambda msg: deliver(hook[1], msg))
            except (RetryLater, OSError, http.HTTPException, ET.ParseError, ValueError) as error:
                delay = max(backoff, getattr(error, "delay", 0))
                print(f"Poll incomplete. Delivery may be uncertain. Retry after {delay:g}s.")
                if args.once:
                    raise SystemExit(1)
                time.sleep(delay)
                backoff = min(backoff * 2, 900)
            else:
                if args.once:
                    return
                backoff = 30
                time.sleep(60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except sqlite3.Error:
        raise SystemExit("Database error. Check storage and permissions.") from None
