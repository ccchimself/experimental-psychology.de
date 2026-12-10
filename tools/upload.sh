#!/usr/bin/env bash
# Upload the built site (_site/) to a web space via SFTP (IONOS Linux hosting)
# or FTPS. Called by the GitHub workflow; reads its settings from:
#   SFTP_HOST, SFTP_USER, LFTP_PASSWORD (the password), SFTP_DIR (target folder),
#   PROTO (sftp | ftps)
# Files are added or overwritten, never deleted on the server.
set -euo pipefail
: "${SFTP_HOST:?secret SFTP_HOST is missing}"
: "${SFTP_USER:?secret SFTP_USER is missing}"
: "${LFTP_PASSWORD:?secret SFTP_PASSWORD is missing}"
PROTO="${PROTO:-sftp}"
DIR="${SFTP_DIR:-.}"
export LFTP_PASSWORD
lftp -c "
set sftp:auto-confirm yes;
set ftp:ssl-force true;
set net:max-retries 3;
set net:timeout 30;
set net:reconnect-interval-base 5;
open --env-password -u '${SFTP_USER}' ${PROTO}://${SFTP_HOST};
mkdir -p -f '${DIR}';
mirror --reverse --no-perms --parallel=4 --verbose=1 _site/ '${DIR}';
"
echo "Uploaded _site/ to ${PROTO}://${SFTP_HOST}/${DIR}"
