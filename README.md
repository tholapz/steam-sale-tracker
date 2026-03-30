# Steam Sale Tracker

Monitors your Steam wishlist every 6 hours and sends a **Telegram notification** when any game reaches or drops below its all-time historical low price (via [IsThereAnyDeal](https://isthereanydeal.com)).

## How It Works

```
APScheduler (every 6h)
  │
  ├── Steam API  ──►  IWishlistService/GetWishlist  ──►  list of App IDs
  │
  ├── ITAD API   ──►  /lookup/id/shop/61/v1          ──►  ITAD UUIDs
  │              ──►  /games/overview/v2              ──►  current price + historical low
  │
  ├── SQLite     ──►  check last_notified_price       ──►  skip if already notified
  │
  └── Telegram   ──►  sendMessage                    ──►  alert with price details
```

Notification deduplication: a game triggers an alert when `current_price ≤ historical_low` **and** the current price differs from `last_notified_price` in SQLite. This prevents repeat spam while re-alerting if the price drops further.

---

## Prerequisites

| Requirement | Notes |
|---|---|
| Docker + Docker Compose | On your VPS (any Linux distro) |
| GitHub account | For GHCR image hosting + Actions CI/CD |
| Steam account | Wishlist must be set to **Public** |
| IsThereAnyDeal account | Free tier is sufficient |
| Telegram account | To create a bot via @BotFather |
| Cloudflare account | Free tier is sufficient; used for secure tunnel |

---

## Step 1 — Get Your API Keys

### Steam Web API Key

1. Go to [https://steamcommunity.com/dev/apikey](https://steamcommunity.com/dev/apikey)
2. Log in and register a domain name (any value, e.g. `localhost`)
3. Copy the generated key → **`STEAM_WEB_API_KEY`**

**Important:** Your Steam wishlist must be set to **Public**:
- Steam → Profile → Edit Profile → Privacy Settings → Game Details → **Public**

### Steam ID (SteamID64)

1. Go to [https://www.steamidfinder.com](https://www.steamidfinder.com)
2. Enter your Steam profile URL or username
3. Copy the **SteamID64** (17-digit number) → **`STEAM_ID`**

### IsThereAnyDeal API Key

1. Go to [https://isthereanydeal.com/dev/app/](https://isthereanydeal.com/dev/app/)
2. Sign in and register a new application (name: `steam-sale-tracker`, type: personal)
3. Copy the API key → **`ITAD_API_KEY`**

### Telegram Bot

**Create the bot:**
1. Open Telegram and search for **@BotFather**
2. Send `/newbot`
3. Follow the prompts (choose a name and username)
4. Copy the token (format: `123456789:ABCdef...`) → **`TELEGRAM_BOT_TOKEN`**

**Find your Chat ID:**
1. Send any message to your new bot
2. Open this URL in a browser (replace `<TOKEN>` with your bot token):
   ```
   https://api.telegram.org/bot<TOKEN>/getUpdates
   ```
3. In the JSON response, find `"chat": {"id": 987654321, ...}` → **`TELEGRAM_CHAT_ID`**

> **Tip:** For group notifications, add the bot to a group and use the group's chat ID (negative number, e.g. `-1001234567890`).

---

## Step 2 — Cloudflare Tunnel Setup

The Cloudflare Tunnel keeps your VPS off the public internet — no open inbound ports required.

1. Log in at [https://one.dash.cloudflare.com](https://one.dash.cloudflare.com)
2. In the left sidebar: **Networks → Tunnels**
3. Click **Create a tunnel** → choose **Cloudflared** as the connector
4. Give the tunnel a name (e.g. `steam-tracker-vps`)
5. On the next screen, select **Docker** — you will see a command like:
   ```
   docker run cloudflare/cloudflared:latest tunnel --no-autoupdate run --token eyJhI...
   ```
6. Copy the long token value after `--token` → **`TUNNEL_TOKEN`**
7. (Optional) Under **Public Hostname**, add a route if you want a web UI in the future

> The `tunnel` service in `docker-compose.yml` uses this token. No firewall rules or open ports are needed on your VPS.

---

## Step 3 — VPS Setup (Alibaba Cloud ECS)

SSH into your VPS as root and run the following:

### Install Docker

```bash
curl -fsSL https://get.docker.com | sh
systemctl enable --now docker
```

### Create a Dedicated Deploy User

```bash
useradd -m -s /bin/bash deploy
usermod -aG docker deploy
```

### Add the SSH Public Key for the Deploy User

Generate a keypair on your local machine (if you don't have one):
```bash
ssh-keygen -t ed25519 -C "github-actions-deploy" -f ~/.ssh/steam_tracker_deploy
```

Then on the VPS:
```bash
mkdir -p /home/deploy/.ssh
# Paste the contents of ~/.ssh/steam_tracker_deploy.pub below:
echo "ssh-ed25519 AAAA... github-actions-deploy" >> /home/deploy/.ssh/authorized_keys
chmod 700 /home/deploy/.ssh
chmod 600 /home/deploy/.ssh/authorized_keys
chown -R deploy:deploy /home/deploy/.ssh
```

### Clone and Configure the App

```bash
mkdir -p /opt/steam-sale-tracker
chown deploy:deploy /opt/steam-sale-tracker

# Switch to deploy user
su - deploy
cd /opt/steam-sale-tracker
git clone https://github.com/YOUR_USERNAME/steam-sale-tracker.git .

# Create the data directory for SQLite persistence
mkdir -p data

# Configure environment
cp .env.example .env
nano .env        # Fill in all required values
```

### First Manual Deploy

```bash
export GITHUB_REPOSITORY=YOUR_USERNAME/steam-sale-tracker
docker compose pull
docker compose up -d
docker compose logs -f app    # Verify it starts cleanly
```

---

## Step 4 — GitHub Repository Secrets

Navigate to your GitHub repository → **Settings → Secrets and variables → Actions → New repository secret** and add:

| Secret | Value | Where to Find |
|---|---|---|
| `STEAM_WEB_API_KEY` | Your Steam Web API key | [steamcommunity.com/dev/apikey](https://steamcommunity.com/dev/apikey) |
| `STEAM_ID` | 17-digit SteamID64 | [steamidfinder.com](https://www.steamidfinder.com) |
| `ITAD_API_KEY` | IsThereAnyDeal API key | [isthereanydeal.com/dev/app/](https://isthereanydeal.com/dev/app/) |
| `TELEGRAM_BOT_TOKEN` | Bot token from @BotFather | See Step 1 |
| `TELEGRAM_CHAT_ID` | Your chat/group ID | `getUpdates` API call |
| `TUNNEL_TOKEN` | Cloudflare Tunnel token | See Step 2 |
| `SSH_PRIVATE_KEY` | Private key for deploy user | `~/.ssh/steam_tracker_deploy` (local machine) |
| `SERVER_IP` | Public IP of your VPS | Alibaba Cloud ECS console |

---

## Step 5 — GHCR Package Visibility

After your first push to `main`, GitHub Actions will build and push the Docker image to the GitHub Container Registry (GHCR). By default, the package is **private**.

**Option A (Recommended) — Make the package public:**
1. Go to your GitHub profile → **Packages** → `steam-sale-tracker`
2. **Package settings → Change visibility → Public**

This allows the VPS to `docker compose pull` without authentication.

**Option B — Keep it private with a token:**
1. Create a Personal Access Token (PAT) with `read:packages` scope at [github.com/settings/tokens](https://github.com/settings/tokens)
2. Add it as a secret `CR_PAT` in your repository
3. Add this step to the deploy job's SSH script on your VPS:
   ```bash
   echo "$CR_PAT" | docker login ghcr.io -u YOUR_GITHUB_USERNAME --password-stdin
   ```

---

## Local Development

### Requirements

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) package manager

### Setup

```bash
# Install uv (if not already installed)
curl -LsSf https://astral.sh/uv/install.sh | sh

# Clone and install dependencies
git clone https://github.com/YOUR_USERNAME/steam-sale-tracker.git
cd steam-sale-tracker
uv sync

# Configure environment
cp .env.example .env
# Edit .env and fill in real values

# Create data directory
mkdir -p data

# Run the tracker (executes first check immediately, then every 6h)
uv run python -m steam_sale_tracker.main
```

---

## Environment Variables Reference

| Variable | Default | Required | Description |
|---|---|---|---|
| `STEAM_WEB_API_KEY` | — | Yes | Steam Web API key |
| `STEAM_ID` | — | Yes | Your 17-digit SteamID64 |
| `ITAD_API_KEY` | — | Yes | IsThereAnyDeal API key |
| `TELEGRAM_BOT_TOKEN` | — | Yes | Telegram bot token from @BotFather |
| `TELEGRAM_CHAT_ID` | — | Yes | Telegram chat or group ID for notifications |
| `TUNNEL_TOKEN` | — | Yes | Cloudflare Tunnel token |
| `CHECK_INTERVAL_HOURS` | `6` | No | Price check frequency in hours |
| `DB_PATH` | `/data/tracker.db` | No | Path to SQLite database file |

---

## Troubleshooting

| Symptom | Likely Cause | Fix |
|---|---|---|
| Wishlist returns 0 games | Steam wishlist is private | Set wishlist to Public in Steam Privacy Settings |
| Telegram 400 Bad Request | Wrong `TELEGRAM_CHAT_ID` | Call `getUpdates` to find the correct ID; ensure you messaged the bot first |
| `docker compose pull` fails with 401 | GHCR package is private | Make the package public or set up CR_PAT login (see Step 5) |
| ITAD returns no prices | Game not tracked on ITAD | Some niche/region-locked titles are absent; nothing to do |
| Container exits immediately | Missing required env var | Check `docker compose logs app` for the pydantic validation error |
| SSH deploy fails | Wrong key or user | Verify `SERVER_IP`, `SSH_PRIVATE_KEY`, and that the `deploy` user exists on the VPS |
