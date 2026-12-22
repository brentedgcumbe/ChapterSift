# ChapterSift

ChapterSift is a small Docker web app for reviewing wanted audiobooks from LazyLibrarian. Choose the books to search on AudioBookBay, compare editions and approve one result at a time. Use **Search only** or connect one download client. ChapterSift supports qBittorrent, Transmission and Deluge.

**[Download beta 2](https://github.com/brentedgcumbe/ChapterSift/releases/tag/v1.0.0-beta.2)** · [Quick start](Start%20Here.pdf) · [Illustrated guide](docs/ChapterSift-Guide.pdf) · [Text guide for people and AI](docs/Guide.md) · [Alerts](docs/Guide.md#p23) · [Testing checklist](docs/Guide.md#p19)

Choose **ChapterSift-v1.0.0-beta.2.zip** under Assets and extract it completely. This is a test build. Live source compatibility and your final filing path need checking on your system.

![ChapterSift sample library with a wanted list and an edition ready for review](docs/images/wanted.png)

## Try it offline

Start with **Start Here.pdf**. **Preview.html** works offline with fictional results and public-domain book titles. The preview cannot connect to your services or add torrents. Refresh resets the sample decisions.

## Install once

Use a current Docker installation with Compose v2 or newer, Linux containers and a 64-bit x86 or ARM host. The UI is included. No host Python, Node, database, dashboard plugin, library mount or configuration edits are needed. Internet access is needed for the first image build. If you're using a NAS, use a shell or deployment tool that supports local Docker builds from the entire folder.

Extract the ZIP into its own folder. On Windows with Docker Desktop running, open Start.cmd. On macOS, open Start.command. On Linux you can run `sh Start.command`. If the launcher is unavailable, use a terminal in the directory with compose.yaml.

```sh
docker compose up -d --build
```

Open [http://localhost:18787](http://localhost:18787) once the container starts. For a server, use the SSH option below. Click **Connect services**, create a private ChapterSift password and test LazyLibrarian. Choose **Search only** to start without a client. The tests read the wanted list and check the optional client connection. They do not contact AudioBookBay or add downloads.

**Keep the default private binding.** Use a trusted host. The first person to complete local setup becomes the owner. Create the password before sharing access. A single ChapterSift owner can change settings and approve downloads. There is no anonymous live access, multiuser permission model or dashboard single sign-on.

### Upgrading from the first beta

The default address is now **http://localhost:18787**. The Docker host publishes port **18787** and forwards it to port **8787** inside the container. This leaves the host’s port 8787 available for another service.

1. Finish any active approvals. Stop the old installation with `docker compose stop` and back up its named data volume and any private `.env` file.
2. Extract the new ZIP in a clean folder. Keep the same Docker host, Compose project name and data volume. If you have a custom `.env`, copy it over. An explicit `FINDER_PORT` still takes precedence. Set it to `18787` or remove the override to adopt the new default.
3. From the new folder run `docker compose up -d --build`. Check the actual published address with `docker compose port finder 8787`. The default result is `127.0.0.1:18787`.
4. Update bookmarks, dashboard links, SSH tunnels and any reverse proxy that connects to the host port. Sign in again and check History. If you see a first-run password prompt unexpectedly, check the project name and volume before continuing.

## Set the service addresses

* **LazyLibrarian** — Use its base URL, including any path prefix. Under Config / Interface, find the API section. Enable access, save and copy the **API Read-Only key**. Run Test & continue. ChapterSift sends a form POST with `getAllBooks` and `audiostatus=Wanted`. It checks AudioStatus on each response. It never calls LazyLibrarian's search or write methods. The wanted flag is the source of truth for missing titles. ChapterSift cannot inspect your library files.
* **AudioBookBay** — Enter the verified HTTPS home address or domain you normally use. No account, cookie, alternate domain or proxy is required by ChapterSift. Only search where permitted. The source adapter expects public HTML. Login walls, challenges, rate limits, redirects and unfamiliar pages stop the run. Don't repeatedly retry a block. Domain validation during setup checks syntax only.

### Choose one download client (optional)

Select **Connect a download client** and use the Web UI address that Docker can reach. Leave **Start approved items paused** on. Setup can check the connection and required fields. Only the client can confirm folder access and the final path. Switching back to **Search only** clears the saved client login.

* **[qBittorrent](docs/Guide.md#p10)** — Enter the download host address with its published Web UI port, username and password. The existing case-sensitive category must be `audiobooks`. Verify its save path before enabling submissions. ChapterSift requests automatic torrent management for the one approved item. It supplies no save path and never changes categories or global preferences. Leave **Start approved items paused** on for the first handoff. Use the Web UI to check the effective destination and resume it manually. Any existing copy process can then file the download in a library such as Audiobookshelf.
* **[Transmission](docs/Guide.md#p11)** — Enter the base address, for example `http://transmission:9091`. ChapterSift appends `/transmission/rpc`. Use both RPC credentials, or leave both empty if authentication is already disabled. Set an absolute destination such as `/downloads/audiobooks` on the client. The approved item uses that directory. Tested on Transmission 4.1.5.
* **[Deluge](docs/Guide.md#p12)** — Connect to your intended daemon in Deluge Web first. Enter the Web address, for example `http://deluge:8112`, and the Web UI password. ChapterSift checks the active daemon and stops if it changes. Enter the absolute path as the daemon sees it. The item uses that folder and has Move completed turned off for that one item. Tested on Deluge 2.2.0.

### Network addresses

Use private hostnames or LAN addresses reachable from the container. A service name such as `http://lazylibrarian:5299` works on a shared Docker network. A published host port, for example `http://192.168.1.20:5299`, is usually simpler across separate Compose projects. Inside ChapterSift, localhost points back to ChapterSift. On Docker Desktop, `host.docker.internal` can reach services on the Docker computer. Use HTTPS for credentials on untrusted connections. Server certificates must be trusted.

ChapterSift uses normal container networking for outgoing requests. It has no control over VPN, firewall, proxy or DNS rules. It does not automatically inherit your download client's VPN. If the searches must use a specific route, confirm the container's existing network arrangement before searching. All fonts are bundled locally. ChapterSift has no telemetry or automatic polling of indexers.

## Search and review

1. **Refresh** reads LazyLibrarian. Check the boxes for wanted titles, then choose **Search selected**. Clicking a title shows details. On narrow screens, tap the title to open the result, then **All titles** to return.
2. Leave the tab open for progress, or return later. **Stop search** cancels the run after the current request. Closing the tab does not cancel it. Re-select unfinished titles to resume using cached pages. An interrupted search never restarts itself.
3. Use the result arrows. Review the title, author, source and available edition details yourself. A match label means the title words and author name appear in the result. It cannot verify the narrator, content, quality or rights. Only download material you have permission to use.
4. **Search only** lets you copy a valid magnet manually. When you do so, set the category or folder in your client yourself. In connected mode use **Review approval**, then **Approve paused** or **Approve & start**. Each approval covers one hash. There is no bulk approval. Dismissed results stay visible with their status. Restore them in **History**.
5. ChapterSift refreshes wanted status and checks the active client for the exact hash before submitting. A duplicate is recorded without a second add. **Confirmed** means the hash appeared in the client with the expected category or folder. Check the Web UI for progress, destination and completion. ChapterSift never deletes, moves or resumes torrents.
6. If the reply was uncertain, look in the client and use **History → Check again**. This checks the hash without submitting. If it is absent, wait at least a minute and verify manually before clearing the hold. A new approval is still required. A confirmed hash stays locked against resubmission in this installation. If you deliberately remove one later, manage that exception in the download client.

### Avoiding duplicates

ChapterSift never runs an automatic search or resubmission loop. Before an approval it checks the current LazyLibrarian record, the hash in local history and the active client's queue. For a different hash, an earlier submission with the same library ID or a matching normalized title and author triggers **Possible duplicate**. Check the library before explicitly choosing another edition. If the previous submission is still unresolved, **History → Check again** takes priority. The hold survives restarts and client changes. Return to the original client and destination to resolve it.

LazyLibrarian can keep a completed title marked Wanted. ChapterSift does not write to LazyLibrarian, inspect files or query Audiobookshelf. Manual copies, work handled by other applications, another ChapterSift installation and mismatched metadata can escape these checks. Verify your library and update the wanted status where appropriate. See the [illustrated duplicate checks](docs/Guide.md#p15).

### Search limits

Default limits are five selected titles, three candidate detail pages per title, 20 page requests per run and 30 seconds between requests. Results are reused for seven days and empty searches for three days. Adjust these in **Settings → AudioBookBay → Adjust limits and cache**. A full 20-request run includes about 9½ minutes of waits. Search requests use the title and first results page. Candidates with title and author are ranked first, then shared title words, with M4B as a tie-breaker. All languages are allowed. A valid 40-character hexadecimal v1 hash is required. Only simple tracker addresses from the source are considered. Availability and current markup can change.

## Optional alerts

ChapterSift includes [Apprise](https://appriseit.com/). Alerts are off by default. They work in the running Docker app, including **Search only** mode. You can use SMTP or connect directly to a supported service without installing a separate notification server.

1. Sign in and click **Alerts** at the bottom of the page. Choose one destination.
2. For **SMTP email**, enter a hostname such as `smtp.example.org`, the connection type and port, one From address and one To address. Use your provider's settings. STARTTLS defaults to 587 and TLS to 465. Enter both the username and password for authentication. Leave both blank for an anonymous relay. **No encryption** disables login and sends mail in clear text. Use it only on a trusted private network. See [email setup with a screenshot](docs/Guide.md#p23).
3. For **Apprise URL**, paste a single [service URL](https://appriseit.com/services/). For example, replace the host and configuration key in `apprises://alerts.example.org/config-key` to use an existing [Apprise API server](https://appriseit.com/services/apprise_api/). One saved configuration there can reach several recipients. See [URL setup](docs/Guide.md#p24).
4. Choose the events to receive. **Send test alert** sends one real message to the entered destination without saving the form. Check the destination, then choose **Save alerts**. Saving checks the format and stores the settings. It does not send a test or prove receipt.
5. To edit event choices, leave the saved URL or password blank. The app reuses a password only for the same server, port, connection and username. To clear the destination and login, select **Off** and **Save alerts**.

| Event | When ChapterSift sends it |
| --- | --- |
| Results ready | Once after a completed search with a valid, undecided result from a fresh lookup. No alerts for empty or fully cached searches. |
| Search stopped | A limit, site block, interruption or error stopped a run. Cancelling a search yourself stays quiet. |
| Check a submission | A handoff is unconfirmed or needs a category, folder or pause check. Look at History and the download client. ChapterSift does not monitor download completion. |

The URL field supports Apprise API (`apprise`, `apprises`), ntfy (`ntfy`, `ntfys`), Gotify (`gotify`, `gotifys`), Slack (`slack`), Discord (`discord`), Telegram (`tgram`), Pushover (`pover`), secure email (`mailtos`) and JSON webhooks (`json`, `jsons`). Use a trusted, final address that Docker can reach. Prefer encrypted destinations. Keep the whole URL private. Apprise API uses a configuration header by default. Older servers may need `?version=1`, which exposes the key in the URL path to access logs.

Messages contain a fixed event description. They omit titles, authors, download links, hashes and logs. The destination provider can see message timing and routing information. The settings are encrypted with the same local key as the other service credentials. Passwords and Apprise URLs are never returned by the settings API.

Delivery is best effort. A separate worker handles up to six pending or active events, with a 15-second limit on each attempt. ChapterSift never automatically retries a failed alert or a download. Queued messages can be dropped on restart or after a settings change. A message already in transit may still arrive. In **Diagnostics**, look for `alert_test`, `alert_ready`, `alert_stopped` or `alert_attention` with `ok`, `delivery_failed` or `queue_full`. A successful send means the receiving service accepted it. Check the final inbox or channel yourself.

## Remote server, NAS or dashboard

Run Compose on the Docker host. If you have SSH access, run this on the computer with your browser and keep the terminal open. Replace user and server with your account and host.

```sh
ssh -N -L 18787:127.0.0.1:18787 user@server
```

Visit [localhost on the browser computer](http://localhost:18787). Closing the terminal closes the tunnel. The first port in the command is for your browser. The last port is the published port on the Docker host. For a custom port such as 18788 on both ends, use `ssh -N -L 18788:127.0.0.1:18788 user@server` and open `http://localhost:18788`.

For an existing **dashboard**, add a link opening ChapterSift in a new tab. Use the URL reachable by that browser. ChapterSift blocks framing, so use a normal link. No dashboard files or API credentials are needed.

For an existing **private HTTPS reverse proxy** on the same host, finish localhost setup first. Edit your .env file or create it from .env.example. Leave FINDER_BIND at 127.0.0.1. Set FINDER_ORIGIN to the exact external HTTPS origin, for example `https://finder.example.net`. Use a dedicated hostname at the site root with no path prefix. Forward to http://127.0.0.1:18787 and preserve the original Host and Origin headers. Reject unexpected hostnames at the proxy. Run `docker compose up -d` after edits. Use a modern Docker version and keep the listener off the public internet. See [Docker's port publishing guidance](https://docs.docker.com/engine/network/port-publishing/) for the locality caveat on engines before 28.

## Troubleshooting and maintenance

| Symptom | Try this |
| --- | --- |
| Missing compose.yaml | Extract the full ZIP and open the folder containing Dockerfile and compose.yaml. Pasting YAML alone into a stack editor omits the build context. |
| Port 18787 is busy | Edit `.env` or copy `.env.example` to `.env` if needed. Choose a free port, for example `FINDER_PORT=18788`. Run `docker compose up -d` and open `http://localhost:18788`. Adjust any tunnel or proxy too. |
| Old bookmark opens the wrong app | Run `docker compose port finder 8787` in the ChapterSift folder. Open the reported host port. Check for a `FINDER_PORT` override in your shell or `.env`. |
| URL or login check fails | Check the published port, protocol and prefix. Use the final address with no redirect. Verify service access from Docker. Avoid repeated failed logins. For Deluge, check its active daemon. |
| Empty list | Check LazyLibrarian’s audiobook status, not just the ebook wishlist. Use Refresh. Versions that omit AudioStatus require a compatible API. |
| Unexpected source page | Check the domain and availability manually. A source redesign may require updating finder/source.py. Cached matches are separate from fresh searches. |
| Wrong folder | Keep the item stopped and check the qBittorrent category or the client-side destination folder in Transmission or Deluge. ChapterSift does not alter your file layout. |
| Alert missing | Verify the destination, port, access, event choices and TLS settings. Check spam or provider filters. Open Diagnostics and check for delivery_failed or queue_full. |
| Browser reports an expired session | Sign in again. Sessions end after 12 hours or a service restart. Use History before repeating an approval. |
| Container fails to start | Run `docker compose ps` and `docker compose logs --tail 30 finder`. Use a single replica and a local Docker named volume with write access for UID 10001. |

**Password recovery.** From the installed folder on the Docker host, use an interactive terminal. This changes the ChapterSift login without removing settings or history.

```sh
docker compose stop finder
docker compose run --rm --no-deps finder python -m finder.password
docker compose up -d
```

**Stop and restart.** Use `docker compose stop` and `docker compose start`. For updates keep the same Compose project name and volume, back up first and run `docker compose up -d --build` from the new folder. Do not use `down -v` if you want to keep data. Use a different project name with `docker compose -p` and port for an independent installation.

**Data and privacy.** The private /data volume holds the SQLite database, cache, history and settings key. Back up the entire stopped volume as sensitive data. API credentials are encrypted in the database, with the key in the same volume. A Docker host administrator or anyone with that backup can read them. The password is stored as a salted verifier. Wanted titles and decisions are stored locally. ChapterSift sends only the selected search title to the configured source and only approved magnets to the active client. If you set up alerts or send a test, ChapterSift contacts the chosen notification service. Links open directly in your browser. Never send the volume, API responses with secrets or real account details to someone else. The original ZIP contains no account data.

## Feedback and bug reports

Use [GitHub Issues](https://github.com/brentedgcumbe/ChapterSift/issues) for bugs, documentation problems and feature ideas. Search first, then open one issue per problem. Page 20 of the [full guide](docs/Guide.md#p20) and the [reporting instructions](CONTRIBUTING.md) cover reports from people and AI assistants. This repository is public. Remove private details before posting.

### Optional diagnostic report

Once you have created the owner password, sign in and choose **Diagnostics** at the bottom of the page. This also works while connecting a service for the first time. Choose the smallest time window that includes the problem, review the preview and select **Download diagnostics**. You can attach the reviewed `ChapterSift-diagnostics.txt` to a bug report. **Copy report** is available for sharing an excerpt. Uploads are always manual. For an offline preview or startup failure, use the written report outline instead. Never post raw container logs.

The snapshot includes the app and runtime versions, CPU architecture and the newest 250 events in the selected period. Events use fixed step and outcome codes, relative ages in seconds and optional upstream HTTP statuses. A dash means no HTTP status was captured. The exporter excludes configuration values, account details, service addresses, titles, magnets, hashes, raw errors and session data. Review the file before making it public because it still shows approximate activity and system details.

The diagnostic log lives in the local data volume. Events expire six calendar months after creation, using UTC and the last day of the target month where needed. Cleanup runs at startup, hourly, and during event writes and exports. After downtime, expired events are purged when the app starts again. This leaves approval history, duplicate protection and cache rules intact. Backups, downloaded files, Docker's own logs and attachments are outside that cleanup. See [page 21 of the guide](docs/Guide.md#p21) for examples.

## Developer notes

Use the [full source repository](https://github.com/brentedgcumbe/ChapterSift) for development and tests.

The Python FastAPI service runs a single worker with a file lock and SQLite. The React UI and local fonts are compiled into finder/static. Node is optional for development. On Linux or macOS, use Python 3.12 in a virtual environment and run `python -m pip install -r requirements-dev.txt` followed by `python -m pytest -q`. Tests use synthetic local data. No active services are required. To rebuild the bundled UI, use Node 24 and pnpm 11 from the ui folder.

```sh
pnpm install --frozen-lockfile
pnpm run lint
pnpm run build
python3 preview.py
```

API references include [Apprise email](https://appriseit.com/services/email/), [LazyLibrarian](https://lazylibrarian.gitlab.io/api/), [its configuration](https://lazylibrarian.gitlab.io/config_interface/), [qBittorrent 4.x](https://github.com/qbittorrent/qBittorrent/wiki/WebUI-API-%28qBittorrent-4.1%29) [qBittorrent 5.x](https://github.com/qbittorrent/qBittorrent/wiki/WebUI-API-%28qBittorrent-5.0%29), [Transmission RPC](https://github.com/transmission/transmission/blob/main/docs/rpc-spec.md) and [Deluge Web](https://deluge.readthedocs.io/en/latest/reference/webapi.html). See [Compose installation](https://docs.docker.com/compose/install/), [Compose networking](https://docs.docker.com/compose/how-tos/networking/) and the [OpenSSH client manual](https://man.openbsd.org/ssh.1) for deployment details. Bundled UI licenses are in THIRD-PARTY.txt.
