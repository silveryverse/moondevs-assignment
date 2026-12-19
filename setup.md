# Set up the YouTube release bot in PowerShell

## 1. Try it offline

Use Python 3.11 or newer with SQLite. No packages or accounts are needed for the demo. Open PowerShell and run these lines in the same window.

```powershell
Set-Location -LiteralPath 'D:\opencode\codex\Moon Devs assignment'
$python = "$HOME\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if (-not (Test-Path -LiteralPath $python)) { $python = "python" }
& $python --version
& $python bot.py --demo
```

If Python is missing, install Python 3.11+ on PATH and reopen PowerShell. The demo loads sample feeds, simulates one post for **Lighting & shadows**, then prints `No new uploads. Skipped known IDs.` It never contacts Discord or changes live data. Stop here for an offline test.

## 2. Prepare a live test channel

- **YouTube**. Sign in as the channel's primary owner. Open your profile picture > Settings > Advanced settings. Copy **Channel ID** (24 characters starting with `UC`). For another public channel, use the ID after `/channel/` if available. An @handle won't work. [YouTube channel ID help](https://support.google.com/youtube/answer/3250431?hl=en)
- **Discord**. In a server where you can manage webhooks, open Server Settings > Integrations > Webhooks. Create a webhook, select a test text channel, save changes and click **Copy Webhook URL**. No bot account is required. [Discord webhook guide](https://support.discord.com/hc/en-us/articles/228383668-Intro-to-Webhooks)

**Never share or commit the webhook URL.** Anyone with it can post. Paste the unmodified URL only at the masked prompt below. These settings last for this PowerShell session.

```powershell
$env:YOUTUBE_CHANNEL_ID = Read-Host "Paste the UC channel ID"
$env:DISCORD_WEBHOOK_URL = [System.Net.NetworkCredential]::new("", (Read-Host "Paste the Discord webhook URL" -AsSecureString)).Password
```

## 3. Record existing videos

Check for an existing database before the first live poll.

```powershell
Test-Path .\release.sqlite3
```

If this returns `True`, live commands can send queued items. For a fresh test, copy the script to a separate empty folder and run it there. Keep the original database.

With a fresh folder, run one poll.

```powershell
& $python bot.py --once
```

Expect `Seeded N existing videos. No posts.` This saves the current feed without testing Discord delivery. Both live commands can post after this point.

## 4. Watch for new uploads

```powershell
& $python bot.py --watch
```

Leave one instance running. It checks immediately and every 60 seconds after a successful poll. Wait for the next public upload. When it appears in the feed, look for `Confirmed <video ID>` and the title and watch link in the test channel. Known IDs are skipped. An older video appearing in the feed for the first time can still trigger an alert.

Press **Ctrl+C** to stop. Keep `release.sqlite3` beside the script across restarts. Close PowerShell or run `Remove-Item Env:DISCORD_WEBHOOK_URL` to clear the secret from this session.