# Kick Miner

Self-hosted miner for **Kick.com drops**, with a web UI. It "watches" streams for you
without downloading any video, claims finished drops automatically and lets you choose
which games to farm, in which order. Runs fine on a Raspberry Pi (arm64).

Based on [kick-miner-pro](https://github.com/Ab-code520/kick-miner-pro) by Ab-code520 (MIT).

> **Disclaimer:** this is an unofficial tool that uses Kick's internal, undocumented API.
> Automated watching may be against Kick's terms of service. Use it on your own account
> and at your own risk. It can stop working whenever Kick changes its API.

## Features

- **Game priority list** - farm only the games you want, top to bottom
  (e.g. `Rust > Return Of The King`), or "list first, then any game".
- Streamer-specific (team) drops are preferred; general drops use any live stream of the game.
- Leaves a stream when its campaign has nothing left to earn, when it goes offline or
  switches to a game you did not pick, and moves to a higher-priority game as soon as one
  is available (checked every 3 minutes; the time of the last check is shown in Status).
- Automatic claiming, then moves on to the next campaign. While waiting for new campaigns
  it checks every 5 minutes and claims finished drops that were not claimed yet.
- Inventory view with progress of every campaign.
- Web UI in the style of Twitch Drops Miner: status, campaign progress, log, channel
  table with manual **Switch**, priority channels, cookie import from the browser.
- No video traffic - only small API requests and a viewer websocket.

## Quick start (Docker)

```yaml
# compose.yaml
services:
  kick-miner:
    image: ghcr.io/<your-github-user>/<this-repo>:latest
    container_name: kick-miner
    restart: unless-stopped
    ports:
      - "3200:3200"
    volumes:
      - ./data:/app/data
    environment:
      - TZ=Europe/London
```

```bash
mkdir -p data
docker compose up -d
```

Open `http://<server-ip>:3200`. Images are built for `linux/amd64` and `linux/arm64`
by the GitHub Actions workflow in this repository.

To build locally instead of pulling: replace `image:` with `build: .`.

## Logging in

Kick has no public login API for drops, so the miner uses your existing browser session:

1. Log in to kick.com in your browser.
2. Export the kick.com cookies in Netscape format, e.g. with
   [Get cookies.txt LOCALLY](https://github.com/kairi003/Get-cookies.txt-LOCALLY)
   (export **only the current site**, not all cookies).
3. In the web UI: **Main → Import cookies**, then choose the file or paste its content.
   (Alternatively save it as `data/cookies.txt` and restart the container.)

Treat `cookies.txt` like a password - anyone with it can use your Kick account.
Logging out of kick.com in that browser invalidates the session.

## Settings

| Setting | Where | Notes |
|---|---|---|
| Game priority | Settings tab | Empty list = all games |
| Mode | Settings tab | *Only games in the list* or *List first, then any game* |
| Auto-claim | Settings tab | On by default |
| `KICK_ONLY_CATEGORY` | env var | Optional fallback, e.g. `Rust` or `Rust,Fortnite`, used when the list in Settings is empty |
| `TZ` | env var | Time zone for logs |
| `KICK_MINER_REPO` | env var | Optional `owner/repo` on GitHub to show update notices |

Runtime data (cookies, settings, logs) lives in `data/` and is ignored by git.

## Before you link your accounts

Drops are only delivered if the game account is linked to Kick
(for Rust: [kick.facepunch.com](https://kick.facepunch.com)).

## License

MIT - see [LICENSE](LICENSE).
