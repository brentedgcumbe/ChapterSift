# ChapterSift setup and review guide

Version v1.0.0-beta.1 · [Illustrated PDF](ChapterSift-Guide.pdf) · [Repository](https://github.com/brentedgcumbe/ChapterSift)

Use this text companion for search, step-by-step setup and AI assistance. Page numbers match the PDF.

<a id="p2"></a>

## 2. Choose your path

The offline preview takes no setup. Start on page 5 if Docker is already running and you want to connect your own library.

- [How it works](#p3) — Follow one book from wishlist to download.
- [Try the demo](#p4) — Walk through a simulated approval.
- [Install with Docker](#p5) — Start on macOS, Windows, Linux or a NAS.
- [Remote access](#p6) — Connect from a second computer.
- [Library access](#p7) — Create the owner login and test the API.
- [Search settings](#p8) — Set the domain and request limits.
- [Search only](#p9) — Review and copy a magnet manually.
- [qBittorrent](#p10) — Verify the audiobooks category.
- [Transmission](#p11) — Use an RPC login and destination folder.
- [Deluge](#p12) — Connect to a running Deluge Web daemon.
- [Search and compare](#p13) — Choose a title, check an edition, approve once.
- [Duplicate checks](#p15) — Handle previous and pending submissions.
- [History](#p16) — Recover from an uncertain handoff.
- [Support and upkeep](#p17) — Diagnose, restart, update or reset access.
- [Beta checklist](#p19) — Record what passed and report problems.
- [Report an issue](#p20) — File a bug or suggest an improvement.
- [Diagnostics](#p21) — Preview and share a troubleshooting log.
- [AI handoff](#p22) — Use the step-by-step text version safely.
- [Optional alerts](#p23) — Set up SMTP email or an Apprise URL.
- [Technical reference](#p25) — Check interfaces and test coverage.

> **What to download**  
> Get **ChapterSift-v1.0.0-beta.1.zip** from the [GitHub pre-release](https://github.com/brentedgcumbe/ChapterSift/releases/tag/v1.0.0-beta.1). Extract it completely before opening the files. Keep the folder together.

<a id="p3"></a>

## 3. Where each decision happens

ChapterSift reads the wanted list. You choose what to search and whether to send one specific result to a download client.

**01  /  Choose a search**

LazyLibrarian (Wanted audio titles) → You select titles (Check the boxes) → AudioBookBay (Search on request)

**02  /  Review the result**

ChapterSift (Compare candidates) → You approve one (Check the edition) → Download client (Category or folder)

**03  /  After approval**

Download client (Resume if paused) → Existing process (Copy completed files) → Your library (For example, Audiobookshelf)

Selecting titles and approving an edition are separate choices. Searching never sends a result to a download client.

### What stays on your server

A single Docker container serves the page and runs the searches. Its data volume saves the wanted list, cached matches, connection settings and decision history. No audiobook folder mount is needed.

ChapterSift treats LazyLibrarian’s audio status as the source of truth. It neither scans your files nor updates your wishlist. The optional filing step belongs to your existing setup.


> **Before searching**  
> Confirm that the source permits your use and that you have permission to download the edition. The container uses its own network route. It does not inherit a VPN from another service.

<a id="p4"></a>

## 4. Try it without credentials

Open **Preview.html** in a browser. The six books and edition details are examples. This file works without Docker.

![The Time Machine is selected. Two sample editions are available, with narration, duration and size in the result panel.](images/wanted.png)

The checkboxes choose searches. Select a title itself to inspect the results.

1. **Compare editions.** Select The Time Machine. Use the arrow beside “1 of 2” to view a title-only match. Go back to the first result.
2. **Try approval.** Choose Review approval, then Cancel. Open it again and choose Simulate approval. Nothing is sent.
3. **Check History.** Find the simulated decision. Return to Wanted, choose Refresh to reset the demo, then try another title.


> **Ready to use your library?**  
> Open the running Docker app on page 5. In the standalone preview, Connect services only shows instructions. It never asks for a key or password.

<a id="p5"></a>

## 5. Start the Docker app

Use a 64-bit x86 or ARM computer with current Docker, Linux containers and Docker Compose. The first build downloads dependencies.

### 1. Extract the entire package

Find the folder that contains `compose.yaml` and `Dockerfile`. Keep the `finder` directory beside them. Copying the Compose file by itself leaves out the app.

### 2. Choose a launch method

| Platform | Action |
| --- | --- |
| macOS | Start Docker Desktop and open **Start.command**. |
| Windows | Start Docker Desktop in Linux container mode and open **Start.cmd**. |
| Linux or NAS | Open a terminal on the Docker host in the extracted folder. Run the command below. |
| Any platform | If a launcher is unavailable, use the same terminal command. |

```sh
docker compose up -d --build
```

### 3. Open the page

On the Docker host, visit [http://localhost:8787](http://localhost:8787). On another computer follow [page 6](#p6) first. Choose **Connect services** when you see Demo mode.

```sh
docker compose ps
```


> **Success check**  
> The **finder** service reports running or healthy and the page shows sample books. A dashboard, Python installation and separate database are unnecessary.

<a id="p6"></a>

## 6. Open a server or NAS install

Use this page if Docker and your browser run on different machines. If you are already on the Docker computer, continue to page 7.

**Local port forwarding**

Your browser (localhost:8787) → SSH tunnel (Your server login) → Docker host (127.0.0.1:8787)

The SSH connection carries browser traffic. The server still makes its own requests to the library and search source.

### Use an existing SSH login

1. **On the server,** run the Compose command from page 5. Confirm that the service is running.
2. **On your computer,** replace `user` and `server` below with the SSH account and hostname. Enter the command in a terminal and leave it open.

```sh
ssh -N -L 8787:127.0.0.1:8787 user@server
```

Now open [http://localhost:8787](http://localhost:8787). Closing that terminal closes the tunnel. The container keeps running on the server.

### Link from a dashboard

Use a link that opens a new tab. A localhost link works only on the host or on a computer with its own tunnel. For regular access across devices, use a dedicated private HTTPS hostname and follow the reverse proxy instructions in README.md.


> **Keep the port private**  
> The default binding is 127.0.0.1. Do not forward port 8787 from your router. Use a current Docker version and a trusted host.

<a id="p7"></a>

## 7. Connect LazyLibrarian

Choose **Connect services** in the running app. Have the library address and a read-only API key ready. Keep the key out of chats and screenshots.

![Owner setup with New ChapterSift password and Confirm password fields.](images/access.png)

### 1. Protect the app

Create a unique password with at least 12 characters. Enter it twice and choose **Create password**.

Save it in a password manager. One owner can change settings and approve results.

### 2. Test the library connection

1. Open LazyLibrarian’s **Config**. Under **Interface**, find the API section, enable API access, save and copy the **API Read-Only key**.
2. Enter the base URL and the key. Use a private hostname or IP address with the published port. A Docker service name works on a shared network.
3. Choose **Test & continue**. Check the wanted count against LazyLibrarian’s audiobook view. Zero can be correct if only ebooks are wanted.

![Example LazyLibrarian URL on a shared network with the API key masked and Test and continue button.](images/library.png)


> **Which localhost?**  
> In your browser, localhost opens ChapterSift. Inside the container it refers to ChapterSift itself. Use the library host address for a separate service.

<a id="p8"></a>

## 8. Set the search source

Enter the HTTPS home address of the AudioBookBay site you normally use. Leave out account details, search terms, ports and page paths.

![The search source form displays the wanted count and an empty AudioBookBay domain field.](images/source.png)

1. **Check the count.** The green message confirms that the library responded. It does not confirm site access.
2. **Enter the domain.** Choose Continue to check its format. No search request is made during setup.
3. **Keep the defaults for the first test.** Change them later in Settings under Adjust limits and cache.

| Setting | Default behavior |
| --- | --- |
| Search size | 5 selected titles, up to 3 candidate details per title. |
| Request budget | Up to 20 pages per run, one at a time, 30 seconds apart. |
| Saved results | 7 days for matches and 3 days for empty searches. |


> **Why the wait?**  
> A title with three result pages needs four requests, or about 90 seconds of waits plus network time. A block, redirect or unfamiliar response stops the run.

<a id="p9"></a>

## 9. Start in search-only mode

Choose this route to check real search results before configuring a download client. You can switch modes later without re-entering the library key.

![Choose how to approve screen with Search only selected and Connect a download client as the alternative.](images/choose.png)

### Review without submitting

1. Leave **Search only** selected. Choose **Save & open**. Check for the Search only indicator in the header.
2. Use the instructions on [page 13](#p13) to find a result. Verify the source, edition and narrator.
3. If the info hash is valid, choose **Copy magnet for manual review**. Copying alone starts nothing.
4. To proceed manually, paste it into your client, choose the category or folder and verify the save path. Manual additions are outside this app’s history.

![A sample result shows its source page, info hash, manual copy link and dismissal action.](images/manual.png)


> **To connect later**  
> Open Settings, test the existing library connection and continue to the last step. Switching an existing connection back to Search only removes the saved client login.

<a id="p10"></a>

## 10. Connect qBittorrent

Direct approval sends only the edition you confirm. Before setup, check that the case-sensitive category `audiobooks` routes to the expected folder.

![qBittorrent setup with Web UI URL, username, masked password and Start approved items paused enabled.](images/qb.png)

1. Select **Connect a download client**. Choose **qBittorrent**.
2. Enter its Web UI address. Include the port exposed by the download host, even if a VPN container publishes it.
3. Enter your Web UI login. Keep **Start approved items paused** checked.
4. Choose **Test & save**. The app checks the login, API version and category. No torrent is added.

### Check the destination before resuming

ChapterSift requests automatic torrent management for the approved item. qBittorrent resolves the folder from its own configuration. A category check cannot prove that your library watches the correct path.

In the qBittorrent Web UI, inspect the first paused item. If the category or location is wrong, leave it stopped and check the routing before continuing.


> **Password handling**  
> Use HTTPS across untrusted networks. The app keeps settings in the Docker volume. If you change the server address or username, enter the password again.

<a id="p11"></a>

## 11. Connect Transmission

Use this path for Transmission 3 or 4 with RPC enabled. ChapterSift sends each approved item to the folder you specify.

![Transmission connection form with the RPC host, login, destination folder and paused option.](images/transmission.png)

1. Choose **Connect a download client**, then **Transmission**.
2. Enter the base URL, for example `http://transmission:9091`. The app adds `/transmission/rpc`. Include any reverse proxy prefix.
3. Enter the RPC username and password. Leave both empty only if authentication is already disabled.
4. Set **Destination folder** to an existing absolute path on the client. For example, use `/downloads/audiobooks` if that is how Transmission sees it.
5. Keep **Start approved items paused** checked. Choose **Test & save**.

### Verify the first stopped item

The connection test checks the RPC session and version. It cannot test write access to the folder. After approving one permitted item, open Transmission. Check the destination and stopped state before starting the transfer.


> **If the connection fails**  
> Check the RPC address, credentials and existing client access rules. The setup check adds no item and leaves the client’s global preferences unchanged.

<a id="p12"></a>

## 12. Connect Deluge

Use Deluge Web with a connected Deluge 2 daemon. Choose the daemon in Deluge first. ChapterSift will not start one or switch hosts.

![Deluge form with a web address, masked Web UI password, destination folder and paused option.](images/deluge.png)

1. Choose **Connect a download client**, then **Deluge**.
2. Enter the Deluge Web address, such as `http://deluge:8112`. The app adds `/json`. Use the Web UI port, not the daemon port.
3. Enter your **Web UI password**. Deluge Web uses a password without a username.
4. Set a writable **Destination folder** as the daemon sees it. For example, use `/downloads/audiobooks`.
5. Keep **Start approved items paused** checked. Choose **Test & save**.

### Check the destination on the daemon

For each approved item, ChapterSift sets the download folder and disables Move completed on that item. Global defaults stay unchanged. Confirm the first paused item’s location in Deluge before resuming.


> **If the daemon changes**  
> The app checks the saved connection before adding a magnet. If the daemon has changed, inspect Deluge Web and test the intended host in Settings again. For a held submission, reconnect the original host.

<a id="p13"></a>

## 13. Search one wanted title

In the running app, select Refresh. ChapterSift reads the audio status from LazyLibrarian without starting its own provider searches.

![Two wanted books in a test library. The checked Time Machine row will be searched. The other title remains unselected.](images/search.png)

In this example only The Time Machine is checked. Your list comes from LazyLibrarian.

1. **Filter the list.** Search by title or author, or use the status menu. Checkboxes select titles for the next run. A highlighted row shows which title you are inspecting.
2. **Check the number.** Filters can hide checked titles. Use Clear selection if needed, then choose **Search selected (1)** for this test.
3. **Watch progress.** The app shows completed titles, page requests and a countdown during waits. Stop search cancels after the current request. Closing the tab leaves the run active.
4. **Open the result.** Select a row to inspect it. On a phone, tap All titles to return. A partial result means the run ended before all details were collected.


> **If no titles appear**  
> Check the audiobook status in LazyLibrarian. An ebook marked Wanted does not qualify by itself. ChapterSift has no access to library files.

<a id="p14"></a>

## 14. Approve one edition

Compare the source listing with the wanted book. A text match is a clue. It cannot establish the correct narrator, edition or audio quality.

![Phone view with edition arrows, match explanation, narrator, language, format, duration, size and the Review approval button.](images/mobile.png)

### Read the candidate

Use the arrows to move between results. Check for an abridgment, translation, collection or similarly named title. Follow **View source** when more detail is needed.

A title-only warning means the author could not be verified. A missing or invalid hash prevents approval. If you do not want this result, choose **Dismiss this result**.

For a connected account, choose **Review approval**. Check the client and destination. Use Cancel to return without submitting.

### Make the final choice

**Approve paused** asks the client to hold the item. **Approve & start** requests immediate download when you have turned off the pause setting.

Approve only a result you have permission to download. Wait for the response and check History.

![The final confirmation identifies one result, its info hash, the audiobooks category and paused behavior.](images/approve.png)

<a id="p15"></a>

## 15. Avoid duplicate downloads

A wanted flag tells ChapterSift what to show. It cannot prove that the audio file is absent. A finished book may stay on the list until LazyLibrarian updates its status.

![Approval dialog for a different edition. The possible duplicate message shows the earlier client and status. Approval stays disabled until the user confirms a library check.](images/duplicate.png)

### When you see a warning

1. Open **History** and check the previous result. Check your download client and library for an existing copy.
2. If you already have the edition you want, cancel. Correct the audio status in LazyLibrarian if needed and select **Refresh**.
3. If you deliberately want another edition, check the extra confirmation box and review the destination. An unresolved submission must be checked first.

### What ChapterSift checks

| Signal | What happens |
| --- | --- |
| Wanted status | The app reads the current wanted list again before sending. A changed or removed record stops approval. |
| Same torrent hash | It checks the active client and its own history. A known submission cannot be sent again automatically or by double-clicking. |
| Different hash | A previous submission for the same library ID, or a matching normalized title and author, triggers a warning. A pending result blocks another approval. |


> **What it cannot see**  
> ChapterSift does not scan files or query Audiobookshelf. Manual additions, downloads from other tools and copies in a different installation can escape these checks. There is no automatic search or retry loop.

<a id="p16"></a>

## 16. Verify the handoff

Open History after approval. The entry records what ChapterSift could verify in the client. Download progress and final filing are separate checks.

![A confirmed sample decision shows the selected title, a source link and the info hash.](images/history.png)

| Status | What to do next |
| --- | --- |
| Confirmed | Check the category or folder in the client. Resume a paused item there when ready. |
| Already present | The hash existed before submission. No second item was added. Inspect the existing entry. |
| Check category or Check folder | The item is present. Check its actual destination in the client. ChapterSift leaves the item in place. |
| Dismissed | Select Restore if you want to review this candidate again. |
| Unconfirmed | A response was lost or the hash was not yet visible. Do not submit it again. Follow the check below. |

**Unconfirmed result**

Check the Web UI (Look up the hash) → Check again (Read-only lookup) → Review the status (No automatic retry)

If the hash is present, leave the hold in place until the check confirms it. If absent, verify manually and wait at least one minute after submission before clearing the hold. A new approval is still required.

<a id="p17"></a>

## 17. Find the first failed step

Start at the top. Stop when the expected result differs from what you see. Keep credentials, private hostnames and personal reading lists out of public reports.

```sh
docker compose ps
docker compose logs --tail 30 finder
```

| Symptom | Check in this order |
| --- | --- |
| No Compose file | Extract the ZIP completely. Run the commands in the directory with compose.yaml and Dockerfile. A stack editor needs the full build context. |
| Page won’t open | Start Docker. Check the finder service and port. Use localhost on the Docker host or open the SSH tunnel on page 6. |
| Port in use | Copy .env.example to .env, set FINDER_PORT=8788 and run docker compose up -d again. Use port 8788 in the browser and adjust the server port in the tunnel. |
| Library test fails | Check the published port, base path and trusted TLS certificate. Use the final URL without a redirect. Verify API access and the read-only key. |
| Empty library | Use Refresh. Confirm that the audio edition is Wanted and the API returns AudioStatus. Check that filters are clear. |
| Search stops | Read the reason. A request cap is expected. After a block or unknown page, stop and check the site manually later. Do not rotate domains or proxies. |
| Approval disabled | Check for Search only, an invalid hash, a dismissed result, an existing decision or a running search. Inspect History. |
| Client test fails | Verify address and login. Check the qBittorrent category, Transmission RPC or connected Deluge daemon. Use Search only if needed. |
| Handoff uncertain | Use History and Check again. Confirm the hash in the client before you clear a hold. |


> **Safe diagnostic details**  
> Record the version, operating system, failed step, expected behavior and a redacted message. Never attach .env, private screenshots, a settings key or a volume backup.

<a id="p18"></a>

## 18. Keep settings across restarts

The installation uses one Docker volume. A restart ends sign-in sessions and interrupts active searches. It preserves saved settings, cached results and decisions.

### Stop and start

Wait for active approvals to finish. Run these commands in the installed folder when you want to stop and later restart the service.

```sh
docker compose stop
docker compose start
```

### Reset an owner password

Use an interactive terminal on the Docker host. The service must be stopped. Type the new password twice at the prompts. No password belongs on the command line.

```sh
docker compose stop finder
docker compose run --rm --no-deps finder python -m finder.password
docker compose up -d
```

### Back up and update

1. Stop the service. Back up the complete `finder-data` named volume using your Docker host’s volume backup tools. Keep a private copy of any local .env settings.
2. Extract the new release into a clean folder. Keep the same Docker host, Compose project name and volume. Restore local overrides if used.
3. Run `docker compose up -d --build`. Sign in and check History. If an unexpected first-run screen appears, check the volume before configuring a new owner.


> **Protect the entire volume**  
> Do not use `docker compose down -v` to restart. It removes volumes. The database and its settings encryption key live together. Anyone with the volume can access the saved credentials.

<a id="p19"></a>

## 19. Test one complete path

Choose a title you have permission to download. Record the first failure and any steps you skip.

| Check | Expected result |
| --- | --- |
| 01  Preview | Simulate approval in Preview.html. Check the example in History. |
| 02  Startup | Start the container. Open ChapterSift and look for Demo mode. |
| 03  Import | Check a wanted audiobook and an ebook-only request. Only the audiobook appears in Wanted. |
| 04  Search | Select a single title. Observe the countdown. A match, an empty result or a clear stop message appears. |
| 05  Review | Inspect the listing, dismiss it, then restore it from History. Open approval and cancel. No submission occurs. |
| 06  Approve | For a permitted result, approve paused once. Verify exactly one item in the chosen client and confirm the category or folder. |
| 07  File | If appropriate, resume it manually. Verify the completed copy in the library. The original stays available to seed if configured. |
| 08  Restart | Restart ChapterSift. Confirm that settings and History return after sign-in. |
| 09  Alerts | Optional. Check for one test message before saving. See [pages 23–24](#p23). |

### Report a problem

```text
Version: v1.0.0-beta.1
Host OS / CPU / Docker Compose version:
LazyLibrarian / download client versions:
Step number and action:
Expected result / actual result:
Redacted message / steps not tested:
```

See [page 20](#p20) to file a report. Remove private details before posting to [GitHub Issues](https://github.com/brentedgcumbe/ChapterSift/issues).

<a id="p20"></a>

## 20. Report an issue on GitHub

Use one issue per problem. A clear example lets the maintainer reproduce it without access to your system.

**From report to fix**

Tester (Report the problem) → Maintainer (Investigate and fix) → Tester (Retest the new build)

Use the same issue for follow-up evidence and retest results.

1. **Search first.** Sign in to GitHub and open [ChapterSift Issues](https://github.com/brentedgcumbe/ChapterSift/issues). Search for the symptom. Add new evidence to an existing report if it describes the same problem.
2. **Choose New issue.** Select [Bug report](https://github.com/brentedgcumbe/ChapterSift/issues/new?template=bug.yml) for a failure or guide error. Select [Feature request](https://github.com/brentedgcumbe/ChapterSift/issues/new?template=feature.yml) for an improvement. Give it a specific title, such as “Next result stays on the first edition in Preview.”
3. **Describe what happened.** Use the outline on [page 19](#p19). Include the version, setup, exact steps, expected result and actual result. Mark simulated and untested steps. Never repeat an uncertain approval for a report.
4. **Review and submit.** Attach a reviewed [diagnostic report](#p21) if useful. Create the issue and share its number with the maintainer. After a fix, reply with the new version and outcome.

### If an AI assistant is helping

Ask it to draft the report from redacted details. Review the draft before authorizing it to post. If it cannot access GitHub, paste the text into the form yourself.

An issue does not start an AI session. The maintainer can ask a connected assistant, “Review ChapterSift issue #123. Reproduce it with sample data, add a regression test, fix the cause and report the results.”


> **Public report**  
> Leave out secrets, private addresses, reading lists, magnets, hashes, raw logs, configuration files and unreviewed screenshots. Tell the owner privately about security concerns.

<a id="p21"></a>

## 21. Share a diagnostic report

Sign in to the Docker app. Diagnostics works during setup once you have created the owner password. The offline preview has no live log.

![Diagnostics window with a time range, event preview, refresh and copy controls, and a Download diagnostics button.](images/diagnostics.png)

1. **Open Diagnostics** at the bottom of the page. Choose the shortest time range that includes the problem. The default is 24 hours.
2. **Read the preview.** Check the step, outcome and HTTP status. Use Refresh preview after a new test.
3. **Save the report.** Select Download diagnostics for a text file or Copy report for a short excerpt.
4. **Review before sharing.** Attach the file to the [bug report](#p20) only if you are comfortable making it public. No upload happens automatically.

### What the file contains

`ChapterSift-diagnostics.txt` lists the app version, runtime, CPU architecture and up to 250 events, newest first. Age is measured in seconds before the snapshot. A dash means no upstream HTTP status was recorded.

For example, `library_read | access_denied | 403` means the library denied access. Check the API key locally. A `source_challenge` means stop and check the site manually. For `unconfirmed`, check History before doing anything else.


> **Six-month retention**  
> ChapterSift removes events after six calendar months. It checks at startup, hourly, and when writing or exporting events. Approval history is separate. You control downloaded copies, backups and attachments. The report excludes credentials, addresses, book details and torrent identifiers.

<a id="p22"></a>

## 22. Work with an AI assistant

Give your assistant this PDF or the companion docs/Guide.md. All critical actions and checks are written as text. Use the screenshots to confirm the screen you see.

### A prompt you can copy


> **Setup request**  
> “Help me set up ChapterSift v1.0.0-beta.1. Start by identifying whether Docker runs locally or on a server. Give one step at a time, say what success looks like and stop at the first mismatch. Leave credentials, test messages and each download approval to me. Use only the redacted details I provide.”

### A safe sequence for troubleshooting

1. **Identify the environment.** Ask for OS, CPU architecture, Docker Compose version and whether the browser is on the host. Ask for the failing page and step.
2. **Check the local service.** Start with docker compose ps. Review the safe fields on [page 21](#p21) if needed. Check that the URL matches the chosen route.
3. **Separate the connections.** Test the read-only library first. Confirm the wanted count. Have the owner choose the source domain. Test the download client only if requested.
4. **Preserve human control.** Searches, test alerts, approvals, clearing holds and resuming downloads each need permission. A test result does not authorize the next action.
5. **Report evidence.** Distinguish simulated outcomes, observed service responses and untested stages. If uncertain, use History and the client’s own status.


> **Never paste into an AI chat**  
> Keep passwords, API keys, Apprise URLs, session cookies, raw logs, library exports, private addresses, .env, settings.key and volume backups private.

<a id="p23"></a>

## 23. Get alerts by email

Alerts are off by default. Sign in and open **Alerts** at the bottom of the Docker app. To use an Apprise URL instead, see [page 24](#p24).

![SMTP form with server, connection, port, sender, recipient, login and three event options. Example addresses only.](images/alerts.png)

1. **Choose SMTP email.** Enter the hostname. Match your provider’s settings, usually STARTTLS on 587 or TLS on 465.
2. **Enter the addresses.** Set From and To. Add your mail login and app password if required.
3. **Choose events.** Select at least one of the three options below.
4. **Send test alert.** Verify receipt of the real test message, then select **Save alerts** to enable notifications.

### What triggers a message?

| Alert | What happened and what to check |
| --- | --- |
| Results ready | A completed search has a valid, undecided match from a fresh lookup. Open Wanted. Empty and fully cached searches stay quiet. |
| Search stopped | A request limit, site block, error or interrupted run stopped the search. Check progress. A manual cancellation stays quiet. |
| Check a submission | A submission is unconfirmed or the category, folder or paused state needs checking. Open History and inspect the client before acting. |

Leave both login fields blank for an anonymous relay. No encryption disables login and sends mail in clear text. Use it only on a trusted private network.


> **Protect the login**  
> A blank password keeps the current login if the server, port, connection and username match. Save **Off** to clear it. See [Apprise email settings](https://appriseit.com/services/email/).

<a id="p24"></a>

## 24. Use an Apprise URL

Enter one service URL directly, or connect an existing Apprise API server to reach multiple channels. Direct connections need no extra container.

![Apprise URL selected, with a private URL input, event checkboxes and separate test and save controls.](images/apprise.png)

1. **Open Alerts** in the signed-in app. Select **Apprise URL** and paste your service URL. Use an address Docker can reach.
2. **Select events.** See [page 23](#p23) for the three choices. The saved URL stays hidden. Leave it blank to reuse it.
3. **Send test alert.** Confirm receipt before selecting **Save alerts**. The test alone leaves the old settings in place.

### Example for a saved Apprise API configuration

```text
apprises://alerts.example.org/config-key
```

Replace the host and key. HTTPS protects the request. Older servers may need `?version=1`, which moves the key from a header into the URL path. See the [Apprise API guide](https://appriseit.com/services/apprise_api/).

Direct options include ntfy, Gotify, Discord, Slack, Telegram, Pushover, secure email and JSON webhooks. Use the [Apprise format](https://appriseit.com/services/) for your service. Keep URLs and tokens out of reports and AI chats.

### If a message fails

Check the address, login, port and TLS. Look for `delivery_failed` or `queue_full` in [Diagnostics](#p21). A failed alert is never replayed and cannot trigger a download.


> **What leaves ChapterSift**  
> Providers see the recipient, time and a fixed message without book details, links or logs. Saving **Off** clears the destination. A message already in transit may still arrive.

<a id="p25"></a>

## 25. Interfaces and test coverage

ChapterSift v1.0.0-beta.1 is a single-owner Docker application. The table names the components an operator or assistant may need to check.

| Component | Contract |
| --- | --- |
| Application | Service finder, container port 8787, health check GET /health. Frontend assets are bundled. One worker owns /data. |
| LazyLibrarian | Form POST to /api with getAllBooks and audiostatus=Wanted. Each returned AudioStatus is checked. No write commands. |
| Search source | First HTML results page for the selected title, then limited same-origin detail pages. A valid 40-digit hexadecimal v1 hash is required for a magnet. |
| qBittorrent | Web API v2 checks the audiobooks category and hash. Paused requests use paused on 4.x and stopped on 5.x. |
| Transmission | RPC checks the session and hash. The add uses the specified download directory and pause setting. |
| Deluge | Web JSON-RPC checks the active daemon and hash. Approval uses the selected folder and pause setting. |
| Storage | SQLite stores local records. Credentials use an encrypted settings value and a key in the same volume. No library files are mounted. |

### What was tested

Isolated tests used sample records in LazyLibrarian, local HTML fixtures and paused test items in qBittorrent 4.5.2 and 5.1.0, Transmission 4.1.5 and Deluge 2.2.0. Tests also covered Chromium, WebKit, a local SMTP server and Apprise API with a local receiver.

Verify the live source, notification provider, dashboard, downloads and final filing path on your system.

### Primary references

[Install Compose](https://docs.docker.com/compose/install/) · [Port publishing](https://docs.docker.com/engine/network/port-publishing/) · [OpenSSH](https://man.openbsd.org/ssh.1) · [LazyLibrarian API](https://lazylibrarian.gitlab.io/api/)

[qBittorrent 4.x](https://github.com/qbittorrent/qBittorrent/wiki/WebUI-API-%28qBittorrent-4.1%29) · [qBittorrent 5.x](https://github.com/qbittorrent/qBittorrent/wiki/WebUI-API-%28qBittorrent-5.0%29) · [Transmission RPC](https://github.com/transmission/transmission/blob/main/docs/rpc-spec.md) · [Deluge Web](https://deluge.readthedocs.io/en/latest/reference/webapi.html) · [Beta release](https://github.com/brentedgcumbe/ChapterSift/releases/tag/v1.0.0-beta.1) · [Text guide](https://github.com/brentedgcumbe/ChapterSift/blob/main/docs/Guide.md)

