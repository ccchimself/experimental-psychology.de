#!/usr/bin/env bash
# Upload the built site (_site/) to a web space via FTPS (e.g. ALL-INKL),
# SFTP (e.g. IONOS) or plain FTP. Called by the GitHub workflow; reads its settings from:
#   SFTP_HOST, SFTP_USER, LFTP_PASSWORD (the password), SFTP_DIR (target folder),
#   PROTO (ftps | sftp | ftp), optional SFTP_PORT
# Files are added or overwritten, never deleted on the server.
set -uo pipefail

fail() { echo "::error::$1"; exit 1; }

[ -n "${SFTP_HOST:-}" ]     || fail "Secret SFTP_HOST is missing or empty."
[ -n "${SFTP_USER:-}" ]     || fail "Secret SFTP_USER is missing or empty."
[ -n "${LFTP_PASSWORD:-}" ] || fail "Secret SFTP_PASSWORD is missing or empty."

PROTO="${PROTO:-sftp}"
DIR="${SFTP_DIR:-.}"

# Tidy the host: people often paste "sftp://host", "host:22", "host/" or spaces.
HOST="$(printf '%s' "$SFTP_HOST" | tr -d '[:space:]')"
HOST="${HOST#*://}"; HOST="${HOST%%/*}"
PORT="${SFTP_PORT:-}"
if [[ "$HOST" == *:* ]]; then PORT="${PORT:-${HOST##*:}}"; HOST="${HOST%%:*}"; fi
if [ -z "$PORT" ]; then [ "$PROTO" = "sftp" ] && PORT=22 || PORT=21; fi
USER_="$(printf '%s' "$SFTP_USER" | tr -d '[:space:]')"
DIR="$(printf '%s' "$DIR" | tr -d '[:space:]')"; DIR="${DIR:-.}"

echo "Target: ${PROTO}, port ${PORT}, folder '${DIR}' (host and user are hidden by GitHub)"

# 1. Can we reach the server at all?
if ! timeout 15 bash -c "</dev/tcp/${HOST}/${PORT}" 2>/dev/null; then
  fail "Cannot reach the server on port ${PORT}. Check SFTP_HOST: it must be only the server name from IONOS (SFTP & SSH), e.g. w0123456.kasserver.com (ALL-INKL) or access123456789.webspace-data.io (IONOS), without ftp:// and without a port."
fi
echo "✓ Server reachable"

# 2. Trust the server's host key (avoids the interactive 'yes/no' question).
if [ "$PROTO" = "sftp" ]; then
  mkdir -p ~/.ssh && chmod 700 ~/.ssh
  ssh-keyscan -p "$PORT" -T 15 "$HOST" >> ~/.ssh/known_hosts 2>/dev/null || true
  chmod 600 ~/.ssh/known_hosts 2>/dev/null || true
fi

# lftp: "ftps://" means implicit TLS (port 990). Most hosts (e.g. ALL-INKL) use
# explicit TLS on port 21, so we connect with ftp:// and force TLS.
SCHEME="$PROTO"; SSL=true
case "$PROTO" in
  ftps) [ "$PORT" = 990 ] || SCHEME=ftp ;;
  ftp)  SSL=false; echo "::warning::Plain FTP is unencrypted; use ftps if your host supports it." ;;
esac

export LFTP_PASSWORD
SETTINGS="set cmd:fail-exit yes; set sftp:auto-confirm yes; set ftp:ssl-force ${SSL}; set ftp:ssl-protect-data ${SSL}; set ftp:passive-mode true;
set net:max-retries 2; set net:timeout 30; set net:reconnect-interval-base 5;
set sftp:connect-program 'ssh -a -x -o StrictHostKeyChecking=accept-new -o PreferredAuthentications=password,keyboard-interactive -o PubkeyAuthentication=no';"

# 3. Log in and list the folder (clear error if user or password is wrong).
if ! OUT="$(lftp -c "${SETTINGS} open --env-password -u '${USER_}' -p ${PORT} ${SCHEME}://${HOST}; cls -1 . | head -n 5" 2>&1)"; then
  echo "$OUT" | sed 's/^/  /'
  fail "Login failed. Check SFTP_USER (ALL-INKL: the FTP login, e.g. w0123456 or f0123456) and SFTP_PASSWORD (the password of that FTP account, not your KAS/customer login)."
fi
echo "✓ Logged in"

# 4. Upload.
lftp -c "${SETTINGS}
open --env-password -u '${USER_}' -p ${PORT} ${SCHEME}://${HOST};
mkdir -p -f '${DIR}';
mirror --reverse --no-perms --parallel=4 --verbose=1 _site/ '${DIR}';
" || fail "Upload failed after login (see the lines above)."

echo "✓ Uploaded _site/ to folder '${DIR}'"
