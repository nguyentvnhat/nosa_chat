#!/usr/bin/env bash
# Send the chat's email through a Gmail or Google Workspace account, on
# a VPS installed by install-new.sh.  Asks for the account's app
# password (https://myaccount.google.com/apppasswords) and sends a test
# email.  Rerun to change the account or the password.
#
#   scp tools/nosa/set-email.sh root@<ip>:/tmp/
#   ssh -t root@<ip> bash /tmp/set-email.sh <sender@domain> <test-recipient>
set -euo pipefail

SENDER=${1:?usage: set-email.sh <sender@domain> <test-recipient>}
TEST_TO=${2:?usage: set-email.sh <sender@domain> <test-recipient>}
cd /opt/zulip/docker-zulip

read -r -s -p "App password của $SENDER (16 ký tự, không hiện khi gõ): " PASSWORD
echo
PASSWORD=${PASSWORD// /}
if [ ${#PASSWORD} != 16 ]; then
    echo "!! App password phải có 16 ký tự." >&2
    exit 1
fi

sed -i "s|^ZULIP__EMAIL_PASSWORD=.*|ZULIP__EMAIL_PASSWORD=$PASSWORD|" .env
# The container copies secrets from .env into /data/zulip-secrets.conf
# only on its first start, so later changes go there directly.
docker compose exec -T zulip sh -c "
    sed -i '/^email_password *=/d' /data/zulip-secrets.conf &&
    echo 'email_password = $PASSWORD' >>/data/zulip-secrets.conf" </dev/null
# Gmail rewrites any other From address to the account's own, so all
# email goes out from the account itself.
python3 - "$SENDER" <<'PY'
import sys

sender = sys.argv[1]
settings = {
    "SETTING_EMAIL_HOST": "smtp.gmail.com",
    "SETTING_EMAIL_HOST_USER": sender,
    "SETTING_EMAIL_PORT": "587",
    "SETTING_EMAIL_USE_TLS": "True",
    "SETTING_EMAIL_USE_SSL": "False",
    "SETTING_NOREPLY_EMAIL_ADDRESS": sender,
    "SETTING_ADD_TOKENS_TO_NOREPLY_ADDRESS": "False",
}
with open("compose.override.yaml") as f:
    lines = [line for line in f.read().splitlines() if line.strip().split(":")[0] not in settings]
anchor = next(i for i, line in enumerate(lines) if line.startswith("      TRUST_GATEWAY_IP:"))
lines[anchor + 1 : anchor + 1] = [f'      {key}: "{value}"' for key, value in settings.items()]
with open("compose.override.yaml", "w") as f:
    f.write("\n".join(lines) + "\n")
PY
docker compose config --quiet

echo "== Khởi động lại chat (gián đoạn khoảng 1 phút)"
# Secrets are read only when the container is created.
docker compose up -d --force-recreate --wait zulip </dev/null

echo "== Gửi email thử tới $TEST_TO"
docker compose exec -T -u zulip zulip \
    /home/zulip/deployments/current/manage.py send_test_email "$TEST_TO" </dev/null
echo "DONE: kiểm tra hộp thư $TEST_TO (cả mục Spam)."
