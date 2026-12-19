# YouTube release bot

Poll one public YouTube Atom feed and send new titles and watch links to one Discord channel. Python 3.11+ with SQLite, standard library only.

## Try it offline

From the project folder in PowerShell, use an installed Python 3.11+ or the bundled interpreter on this machine.

```powershell
$python = "$HOME\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
# On a machine with Python on PATH use $python = "python"
& $python bot.py --demo
& $python -m unittest -v
```

The demo uses an in-memory database and ignores live settings. It seeds seed.xml silently, simulates one post for Lighting & shadows from upload.xml, then skips the repeat. The renamed trailer keeps its original ID.

## Live operation

Use the channel ID beginning with UC and a standard incoming webhook URL copied from Discord (discord.com, no query parameters). The URL grants posting access. Keep it in a secret store or enter it at the masked prompt. No .env loader is used.

```powershell
$env:YOUTUBE_CHANNEL_ID = Read-Host "YouTube channel ID"
$env:DISCORD_WEBHOOK_URL = [System.Net.NetworkCredential]::new("", (Read-Host "Discord webhook URL" -AsSecureString)).Password
& $python bot.py --watch
```

Stop with Ctrl+C. Clear the secret with `Remove-Item Env:DISCORD_WEBHOOK_URL`. For one live check use `& $python bot.py --once` with the same variables. Either live mode can post. Run one instance at a time.

- The first valid snapshot, even an empty one, establishes the baseline. Keep release.sqlite3 beside the script across restarts. Use a separate directory for another channel.
- Every 60 seconds, unseen IDs enter a durable queue ordered by publication time. A failed item holds up later items. Queued items survive feed rotation and resume on the next valid fetch.
- Discord mentions are disabled. Only a message ID returned with wait=true marks delivery. A lost response or crash before the database commit can cause a duplicate on retry. The bot favors retrying over silently losing an alert.
- Watch mode backs off from 30 seconds to 15 minutes on network errors, invalid data, 408 and server errors. It also observes longer numeric 429 retry delays. Other HTTP errors stop the bot. Single checks exit nonzero on failure.
- The feed is a limited snapshot. Uploads can be delayed or missed during long outages. A previously unseen older video, Short or scheduled stream appearing in the feed can trigger an alert. The bot does not verify playback availability.
