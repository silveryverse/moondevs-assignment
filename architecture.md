# Release bot architecture

## Data flow and polling

    YouTube Atom feed -> parse_feed -> poll -> SQLite queue -> deliver -> Discord
                                                ^                         |
                                                +----- message ID --------+

One Python process watches one channel. `--once` runs one live poll. `--watch` waits 60 seconds after each successful poll. The parser checks the channel and entries before saving anything. The feed is a rolling snapshot, so an outage can hide uploads that leave the feed between polls.

## SQLite state and ordering

The first valid feed, even an empty one, binds the database to the channel in `source`. Existing videos enter `videos` as `seed` without triggering posts.

Later polls commit unseen IDs as `pending` before sending. The video ID is the primary key. Repeated entries and title edits update only the title. Pending rows survive restarts and feed rotation. After each valid fetch the bot processes them oldest first, breaking publication-time ties by ID. Run one instance per database.

## Delivery and retries

The webhook receives the title and canonical YouTube watch link with mentions disabled. The bot requests `wait=true` and commits each row as `sent` only after HTTP 200 with a message ID. A failure leaves that row pending and blocks later rows.

Watch mode doubles the retry delay from 30 seconds up to 15 minutes for network failures, parsing errors, missing confirmations, HTTP 408 and server errors. For 429 it honors a longer numeric retry delay. Other unexpected HTTP statuses stop the process. Single polls exit on failure.

Discord may accept a post before a timeout or a crash preceding the SQLite commit. Retrying can duplicate that post. Exactly-once delivery is therefore unavailable.

## Credentials

Live runs read `YOUTUBE_CHANNEL_ID` and `DISCORD_WEBHOOK_URL` from the environment. The public feed needs no API key. The webhook URL grants posting access. Keep it out of source control, logs and screenshots.

## Offline checks

`--demo` uses in-memory SQLite and prints simulated posts. It seeds, detects one upload and replays the same feed. Tests use local databases and mocked HTTP calls. Neither verifies live feed availability or Discord permissions.

## Directory map

- `bot.py` runs the CLI, polling, storage and delivery.
- `seed.xml` and `upload.xml` supply sample feeds.
- `test_bot.py` covers parsing, ordering, restarts, duplicates and delivery errors.
- `README.md` lists setup and run commands.
- `release.sqlite3` holds live state and is excluded by `.gitignore`.