#!/bin/sh
# Optional local launcher for macOS and Linux. No global install or shell profile edits.
set -eu
cd "$(dirname "$0")"
stop_with_message() {
    printf '\n%s\n' "$1" >&2
    if [ -t 0 ]; then printf 'Press Return to close. '; read -r _answer || true; fi
    exit 1
}
docker compose version >/dev/null 2>&1 || stop_with_message "Docker Compose is missing. See Start Here.pdf."
docker info >/dev/null 2>&1 || stop_with_message "Start Docker, wait until it is running and try again."
echo "Starting ChapterSift. The first build downloads the image and dependencies."
docker compose up -d --build || stop_with_message "Startup failed. Check the Docker message above. If the port is busy, set FINDER_PORT in .env to a free port such as 18788. See README.md."
# Ask Docker for the actual host port mapped to the internal service.
mapping=$(docker compose port finder 8787)
port=${mapping##*:}
echo "ChapterSift is mapped to $mapping"
case "$mapping" in
  127.0.0.1:*) ;;
  *) echo "Use the private address configured for this service."; exit 0 ;;
esac
url="http://localhost:$port"
count=0
until docker compose exec -T finder python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8787/health',timeout=3).read()" >/dev/null 2>&1; do
    count=$((count+1))
    [ "$count" -lt 30 ] || stop_with_message "ChapterSift hasn't started yet. Run docker compose logs --tail 30 finder."
    sleep 1
done
printf 'Open %s on this computer. Leave Docker running.\n' "$url"
if [ -n "${SSH_CONNECTION:-}" ]; then
    printf 'Remote host detected. On your computer, use ssh -N -L %s:127.0.0.1:%s user@server\n' "$port" "$port"
elif [ "$(uname -s)" = Darwin ]; then
    open "$url" || true
elif [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] && command -v xdg-open >/dev/null; then
    xdg-open "$url" || true
fi
