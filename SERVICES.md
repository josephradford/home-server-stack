# Services

A comprehensive catalog of all services in this homelab stack - running, planned, and under consideration.

## Access Methods

All services are accessible via domain-based routing through Traefik:

1. **Domain-based (Primary):** `https://servicename.${DOMAIN}`

Some services also expose direct ports for emergency/operational access:

2. **Direct Access (Emergency/Operational):** `http://SERVER_IP:PORT`
   - Used when Traefik is unavailable (AdGuard only)
   - Not intended for regular use

---

## Running

Currently deployed and active services.

### Management Services

#### Traefik Dashboard
- **Purpose:** Reverse proxy management
- **Access:** https://traefik.${DOMAIN}
- **Authentication:** Basic auth (admin / configured password)
- **Features:**
  - View active routers
  - Monitor service health
  - Check SSL certificates
  - View access logs

#### Fail2ban
- **Purpose:** Intrusion prevention (brute-force/scanner detection, automated bans)
- **Access:** No web UI (runs as security sidecar)
- **Authentication:** N/A

### Core Services

#### AdGuard Home
- **Purpose:** Network-wide ad blocking and DNS server
- **Access:** https://adguard.${DOMAIN}
- **Direct Access:** http://SERVER_IP:8888 (emergency access if Traefik fails)
- **Port:** 8888 (admin), 53 (DNS)
- **Authentication:** Set during initial setup

### Dashboard

#### Homepage
- **Purpose:** Unified dashboard with service widgets, system monitoring, and custom integrations
- **Access:** https://homepage.${DOMAIN}
- **Authentication:** IP-restricted (local network / VPN only)
- **Features:**
  - Service health status and uptime
  - Docker container resource monitoring (CPU, RAM, network)
  - BOM weather, Transport NSW departures, TomTom traffic
  - Google Calendar integration
  - ISP latency & packet loss (via blackbox_exporter) and UDR7 router stats (via unpoller)
  - External outage status: infra bellwethers (Cloudflare, AWS, GCP, Azure) and personal dependencies (Gmail, iCloud, GitHub, Docker Hub)

#### Homepage API
- **Purpose:** Custom backend providing integrations for Homepage widgets
- **Access:** https://homepage-api.${DOMAIN}
- **Authentication:** IP-restricted (local network / VPN only)

### Monitoring Stack

#### Grafana
- **Purpose:** Metrics visualization and dashboards
- **Access:** https://grafana.${DOMAIN}
- **Port:** 3000 (internal)
- **Authentication:** admin / GRAFANA_PASSWORD

#### Prometheus
- **Purpose:** Metrics collection and alerting
- **Access:** https://prometheus.${DOMAIN}
- **Port:** 9090 (container network only; no host port)
- **Authentication:** None (VPN-protected)

#### Alertmanager
- **Purpose:** Alert routing and management — delivers by email (`ALERT_SMTP_*` / `ALERT_EMAIL_*` in `.env`)
- **Access:** https://alerts.${DOMAIN}
- **Port:** 9093 (container network only; no host port)
- **Authentication:** None (VPN-protected)
- **Config:** generated from `monitoring/alertmanager/alertmanager.yml.example` by `scripts/monitoring/configure-alertmanager.sh` (runs automatically via `make setup`/`start`/`update`) — the real file is git-ignored since it holds SMTP credentials

#### Node Exporter
- **Purpose:** System metrics exporter
- **Port:** 9100 (internal only)

#### cAdvisor
- **Purpose:** Container metrics
- **Port:** 8080 (internal only)

#### blackbox-exporter
- **Purpose:** ICMP probes for router + ISP latency/packet-loss (feeds the Homepage "Network Health" widget), a DNS probe that resolves a real name against AdGuard (`AdGuardDNSFailing` alert), and a DNS probe for a blocked ad domain that expects `0.0.0.0` (feeds the "Ad blocking" row on the Network Health tile and the `AdGuardBlockingOff` warning)
- **Port:** 9115 (internal only)
- **Config:** `monitoring/blackbox/blackbox.yml` (probe modules `icmp`, `dns_a`, `dns_blocked`); probe targets are set in `monitoring/prometheus/prometheus.yml`'s `blackbox-icmp`, `blackbox-dns` and `blackbox-dns-blocking` jobs — update the router IP in `blackbox-icmp` if it differs from the default `192.168.1.1`

#### unpoller
- **Purpose:** Exports UDR7 metrics (gateway CPU/memory/temperature, uptime, WAN throughput, clients, Wi-Fi) to Prometheus. Feeds the UniFi Grafana dashboards and the Homepage "Router" tile (via `homepage-api` `/api/network/router`).
- **Access:** Internal only (`unpoller:9130` on the `homeserver` network; no Traefik route, no published port)
- **Config:** `UNIFI_URL` and `UNIFI_API_KEY` in `.env` (read-only Network application API key; see `.env.example`). Prometheus job `unpoller` in `monitoring/prometheus/prometheus.yml`. Dashboards in `monitoring/grafana/dashboards/unifi-*.json`.
- **Notes:** unpoller caches its output for a minute, so the job scrapes every 60s. If the Router tile shows empty values, check `docker logs unpoller` (authentication errors) and the `unpoller` target on the Prometheus targets page.

### Location Services

#### owntracks-recorder
- **Purpose:** Receives OwnTracks phone HTTP posts and serves location history API
- **Access:** https://owntracks.${DOMAIN}
- **Authentication:** IP-restricted via Traefik `admin-secure`

#### Radmap
- **Purpose:** Offline NSW topographic map PWA. nginx serves static files only (no backend); the phone downloads tile archives into IndexedDB, then works offline
- **Access:** https://radmap.${DOMAIN}
- **Authentication:** IP-restricted (local network / VPN only)
- **Image:** `ghcr.io/josephradford/radmap` (built from https://github.com/josephradford/radmap; nginx config is baked in)
- **Tiles:** the ~950 MB `.tiles` archives are not in the image or the repo. They live in `./data/radmap/tiles/` on the server (bind-mounted read-only); regenerate with `tools/download-tiles.mjs` in the radmap repo

### Backup Services

#### icloudpd (iCloud Photos)

One container using `icloudpd/icloudpd:1.32.3` downloads two iCloud photo
libraries to an external drive on a continuous watch loop, processing both
accounts sequentially. Exposes a web UI at `https://icloud.${DOMAIN}`
(home/VPN only) for password and 2FA entry — one account is prompted at a
time. Download-only — deletions in iCloud never propagate. Re-auth is
needed roughly every 2 months per account; `icloudpd` emails a notification
and the Homepage Backups tile shows the worse of the two accounts' status.
Full setup: `docs/icloud-photos-backup.md`.

#### Immich (Photo Viewer)

Self-hosted photo gallery (`immich-server`, `immich-machine-learning`,
`immich-postgres`, `immich-redis`) reading icloudpd's backups as a
read-only external library — never writes to the backup drive. Access:
`https://immich.${DOMAIN}` (home/VPN only). Machine learning (smart
search, face recognition) is deployed — verify its enabled/disabled state in
Administration → Machine Learning before registering libraries; can be
toggled at any time, no redeploy needed. Full setup:
`docs/immich-photo-viewer.md`.

#### Ebook Library (Calibre-Web-Automated)

Self-hosted EPUB/PDF library and Kobo sync server (`cwa`), fed by a daily
RSS digest of curated reading. Access: `https://books.${DOMAIN}` (home/VPN
only, plus CWA's own login). Includes a Kobo Sync API for wireless delivery
to a Kobo Clara BW over home Wi-Fi. The `digest` job in odd-jobs bundles new
posts from `config/library/feeds.txt` into one EPUB per day and drops it
into CWA's ingest folder for auto-import. Full setup:
`docs/ebook-library.md`.

#### Odd Jobs (sports fixture calendars)

Small AI-free service (`odd-jobs`) for deterministic life-admin jobs. The first job
scrapes official cricket fixtures once a day (04:00, plus once at start-up) and serves
them as subscribable calendars, one event per played day: Australia men's Tests,
NSW Sheffield Shield and Parramatta first grade. Sources: cricket.com.au series pages
and PlayHQ's anonymous GraphQL endpoint (both undocumented, so `make jobs-probe` checks
they still parse). Access: `https://jobs.${DOMAIN}` (home/VPN only). Subscribe in Apple
Calendar to `https://jobs.${DOMAIN}/<name>.ics` where `<name>` is `australia-tests`,
`nsw-shield` or `parramatta-first-grade`; the status page at `/` lists each job's last
run. Calendars are defined in `config/odd-jobs/calendars.yaml`. Australia Tests and the
NSW Shield use `discover: true` with the team's cricket.com.au `team_id` to find new tours
and seasons automatically (it asks the site's competitions API for the team's series this
year and next; throttled, with 429 retry), and `game_types` to keep only the wanted format.
`series: [...]` can still pin ids the API doesn't return. If a refresh fails the old calendar keeps being served and the `OddJobsStale`
alert fires after 3 days. Design: `docs/superpowers/specs/2026-10-07-odd-jobs-design.md`.

### Personal Data

#### Personal Data (health, screen time, browsing, podcasts)

`personal-data` stores data the owner's devices send: iPhone health (Health Auto Export app, `POST /ingest/health`) and Mac screen time, Safari/YouTube history and podcasts (collector in the dotfiles repo, `POST /ingest/usage`). It runs on its own PostgreSQL (`personal-data-postgres`, not shared with Immich); `personal-data-backup` writes a nightly `pg_dump` to `data/personal-data/backups` (newest 14 kept, local only). Rows older than one year are deleted nightly. Access: `https://data.${DOMAIN}` (home/VPN only) with a bearer token per use (ingest, summary, read); only `/health` is open, and `/metrics` is not routed through Traefik. Alerts (`PersonalData*`) fire when a source or the backup goes stale, including location (no OwnTracks fix for 48 hours). One-time directory prep is in `docker-compose.personal-data.yml`. Design: `docs/superpowers/specs/2026-12-01-personal-data-service-design.md`.

##### Restore

Run these on the server, inside the backup container (`docker exec -it personal-data-backup sh`):

```bash
export PGPASSWORD="$POSTGRES_PASSWORD"
H="-h personal-data-postgres -U personal_data"
ls -1t /backups/*.dump                      # newest first; pick one
f=/backups/personal-data-YYYY-MM-DD.dump
```

Check a backup without touching live data:

```bash
createdb $H restore_test
pg_restore $H --exit-on-error --dbname restore_test $f
psql $H -d restore_test -c '\dt'            # tables present
dropdb $H restore_test
```

To replace the live database, first `docker stop personal-data` on the server. This **deletes the current data**:

```bash
dropdb $H personal_data
createdb $H personal_data
pg_restore $H --exit-on-error --dbname personal_data $f
```

Then `docker start personal-data`.

### Kitchen Kiosk

#### Kitchen Kiosk API
- **Purpose:** Aggregates weather (via homepage-api), calendar, Immich photos, recipes, and radio presets for the kiosk frontend
- **Access:** https://kiosk-api.${DOMAIN}
- **Authentication:** IP-restricted (local network / VPN only; no rate limit, as the frontend polls continuously)
- **Presence:** reads the host ARP table (`/proc/net` mounted read-only) and sleeps the display when none of `KIOSK_PRESENCE_KNOWN_MACS` are on the network
- **Design:** `docs/superpowers/specs/2026-09-25-kitchen-kiosk-design.md`

#### Kitchen Kiosk Web
- **Purpose:** Static frontend served full-screen on the kitchen iPad via Safari "Add to Home Screen" + Guided Access
- **Access:** https://kiosk.${DOMAIN}
- **Authentication:** IP-restricted (local network / VPN only)

---

## Quick Reference

| Service | Domain | Legacy |
|---------|--------|--------|
| Traefik | https://traefik.${DOMAIN} | N/A |
| AdGuard | https://adguard.${DOMAIN} | http://IP:8888 |
| Homepage | https://homepage.${DOMAIN} | N/A |
| Homepage API | https://homepage-api.${DOMAIN} | N/A |
| Grafana | https://grafana.${DOMAIN} | N/A (Traefik only) |
| Prometheus | https://prometheus.${DOMAIN} | N/A (Traefik only) |
| Alertmanager | https://alerts.${DOMAIN} | N/A (Traefik only) |
| owntracks-recorder | https://owntracks.${DOMAIN} | N/A |
| Radmap | https://radmap.${DOMAIN} | N/A |
| icloudpd | https://icloud.${DOMAIN} | N/A |
| Immich | https://immich.${DOMAIN} | N/A |
| Ebook Library (CWA) | https://books.${DOMAIN} | N/A |
| Kitchen Kiosk API | https://kiosk-api.${DOMAIN} | N/A |
| Kitchen Kiosk | https://kiosk.${DOMAIN} | N/A |
| Odd Jobs | https://jobs.${DOMAIN} | N/A |

---

## Planned

Services queued for implementation.

### Application Services
- [ ] **[Glance](https://github.com/glanceapp/glance)** - Personal dashboard that puts all your feeds in one place
- [ ] **[HortusFox](https://github.com/danielbrendel/hortusfox-web)** - Collaborative plant management system
- [ ] **[Habitica](https://github.com/HabitRPG/habitica)** - Gamified habit and task tracker
- [ ] **[Bookwyrm](https://github.com/bookwyrm-social/bookwyrm)** - Social reading and book tracking platform
- [ ] **[Kiwix](https://github.com/kiwix)** - Offline content reader with ZIM file support for Wikipedia and educational content
- [ ] **[Jellyfin](https://github.com/jellyfin/jellyfin)** - The Free Software Media System for movies, TV shows, and music
- [ ] **[Navidrome](https://github.com/navidrome/navidrome)** - Modern Music Server and Streamer compatible with Subsonic/Airsonic (alternative to Jellyfin for music)
- [ ] **[Sonarr](https://github.com/Sonarr/Sonarr)** - Smart PVR for newsgroup and bittorrent users (TV show automation)
- [ ] **[Radarr](https://github.com/Radarr/Radarr)** - Movie organizer/manager for usenet and torrent users

### Infrastructure & Security
- [x] **Router upgrade** - Replaced the TP-Link Archer VR1600v with a UniFi Dream Router 7 (built-in Wi-Fi, native WireGuard VPN server, DHCP). WireGuard moved off this server onto the UDR7; AdGuard Home stays here as the LAN DNS. OPNsense remains a longer-term option once a spare mini-PC is available (e.g. after migrating the home server to a Mac mini).
- [x] **Router hardware stats on Homepage** (CPU, temp, uptime, clients) - Shipped via unpoller to Prometheus and a Homepage "Router" tile (Homepage shows four fields per tile; WAN throughput is on the linked Grafana dashboard and in `/api/network/router`), plus UniFi Grafana dashboards. The ISP latency + packet-loss widget uses blackbox_exporter.
- [ ] **[Ollama](https://github.com/ollama/ollama)** - Run large language models locally
- [ ] **[Watchtower](https://github.com/containrrr/watchtower)** - A process for automating Docker container base image updates
- [ ] **[SearXNG](https://github.com/searxng/searxng)** - Free internet metasearch engine which aggregates results from various search services
- [ ] **[CrowdSec](https://github.com/crowdsecurity/crowdsec)** - Open-source and participative security solution with crowdsourced protection against malicious IPs
- [ ] **[Nginx Proxy Manager](https://github.com/NginxProxyManager/nginx-proxy-manager)** - Docker container for managing Nginx proxy hosts with a simple, powerful interface (alternative to Traefik)
- [ ] **[Duplicati](https://github.com/duplicati/duplicati)** - Store securely encrypted backups in the cloud

## Won't Do

Services that are popular, I have considered, but decided they don't fit my use case.

- **[Calibre-Web](https://github.com/janeczku/calibre-web)** - Web app for browsing, reading and downloading eBooks stored in a Calibre database
- **[Gitea](https://github.com/go-gitea/gitea)** - Git with a cup of tea! Painless self-hosted all-in-one software development service
- **[Authentik](https://github.com/goauthentik/authentik)** - The authentication glue you need (Identity Provider and SSO)

## Tried & Removed

Services that were tested but didn't make the cut.

- **[OpenClaw](https://openclaw.ai)** - AI assistant accessible via Telegram/WhatsApp/Discord. Removed twice — first due to complex Docker deployment (Homebrew in container, interactive onboarding wizard incompatible with automated container lifecycle), then re-added with official Docker image but removed again.

---

**Legend:**
- Services in "Running" are currently deployed and active
- Services in "Planned" are queued for future implementation
- Move services to "Won't Do" if they don't fit the use case after consideration
- Document in "Tried & Removed" with reasons for future reference
