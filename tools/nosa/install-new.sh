#!/usr/bin/env bash
# Install Uway Chat (chat, agent and /viec/) on a fresh Ubuntu VPS that
# runs nothing else.  Every VPS runs the same images; only the domain,
# the secrets and the data differ.
#
# Run as root, from a file (docker compose exec reads stdin):
#   scp tools/nosa/install-new.sh root@<ip>:/tmp/
#   ssh -t root@<ip> bash /tmp/install-new.sh <domain> <admin-email>
#
# Run it twice: the first run installs the chat and prints a link to
# create the organization; after creating it, the second run sets up
# the Trợ lý bot, the agent and /viec/.  Safe to rerun; secrets,
# databases and the bot are kept.
set -euo pipefail

DOMAIN=${1:?usage: install-new.sh <domain> <admin-email>}
ADMIN_EMAIL=${2:?usage: install-new.sh <domain> <admin-email>}
ZULIP_IMAGE=ghcr.io/nguyentvnhat/nosa-chat:${NOSA_ZULIP_TAG:-604ce9d}
AGENT_IMAGE=ghcr.io/nguyentvnhat/nosa-chat:${NOSA_AGENT_TAG:-agent-8e9df77}
DIR=/opt/zulip/docker-zulip
ENV_FILE=/etc/nosa/agent.env

if [ "$(id -u)" != 0 ]; then
    echo "Chạy bằng root." >&2
    exit 1
fi
MY_IP=$(curl -4 -fsS ifconfig.me)
DNS_IP=$(getent ahostsv4 "$DOMAIN" | awk 'NR==1 {print $1}')
if [ "$MY_IP" != "$DNS_IP" ]; then
    echo "!! $DOMAIN trỏ về '$DNS_IP', không phải IP của máy này ($MY_IP)." >&2
    exit 1
fi

echo "== 1/8 Cài Docker, nginx, certbot"
if ! command -v docker >/dev/null; then
    curl -fsSL https://get.docker.com | sh
fi
DEBIAN_FRONTEND=noninteractive apt-get install -y -q nginx certbot python3-certbot-nginx >/dev/null
if ufw status 2>/dev/null | grep -q 'Status: active'; then
    ufw allow 'Nginx Full' >/dev/null
fi

echo "== 2/8 Tải docker-zulip vào $DIR"
mkdir -p /opt/zulip/backups
[ -d "$DIR/.git" ] || git clone -q https://github.com/zulip/docker-zulip.git "$DIR"
cd "$DIR"

echo "== 3/8 Tạo mật khẩu và cấu hình (giữ nguyên nếu đã có)"
if [ ! -f .env ]; then
    umask 077
    cat >.env <<ENV
ZULIP__POSTGRES_PASSWORD=$(openssl rand -hex 24)
ZULIP__MEMCACHED_PASSWORD=$(openssl rand -hex 24)
ZULIP__RABBITMQ_PASSWORD=$(openssl rand -hex 24)
ZULIP__REDIS_PASSWORD=$(openssl rand -hex 24)
ZULIP__SECRET_KEY=$(openssl rand -hex 32)
ZULIP__EMAIL_PASSWORD=
ENV
    umask 022
fi
if [ ! -f compose.override.yaml ]; then
    cat >compose.override.yaml <<YAML
secrets:
  zulip__postgres_password:
    environment: "ZULIP__POSTGRES_PASSWORD"
  zulip__memcached_password:
    environment: "ZULIP__MEMCACHED_PASSWORD"
  zulip__rabbitmq_password:
    environment: "ZULIP__RABBITMQ_PASSWORD"
  zulip__redis_password:
    environment: "ZULIP__REDIS_PASSWORD"
  zulip__secret_key:
    environment: "ZULIP__SECRET_KEY"
  zulip__email_password:
    environment: "ZULIP__EMAIL_PASSWORD"

services:
  zulip:
    image: "$ZULIP_IMAGE"
    ports: !override
      - "127.0.0.1:8080:80"
    environment:
      SETTING_EXTERNAL_HOST: "$DOMAIN"
      SETTING_ZULIP_ADMINISTRATOR: "$ADMIN_EMAIL"
      TRUST_GATEWAY_IP: "True"
YAML
fi
docker compose config --quiet

echo "== 4/8 Khởi động chat (lần đầu mất vài phút)"
docker compose pull -q
docker compose up -d --wait </dev/null

echo "== 5/8 nginx và chứng chỉ SSL cho $DOMAIN"
if [ ! -e /etc/letsencrypt/live/"$DOMAIN" ]; then
    cat >/etc/nginx/sites-available/nosa.conf <<NGINX
server {
    listen 80;
    server_name $DOMAIN;
    client_max_body_size 100m;
    proxy_set_header Host \$host;
    proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto \$scheme;
    proxy_buffering off;
    proxy_read_timeout 20m;

    location /viec/ {
        proxy_pass http://127.0.0.1:9999/viec/;
    }
    location / {
        proxy_pass http://127.0.0.1:8080;
    }
}
NGINX
    ln -sf /etc/nginx/sites-available/nosa.conf /etc/nginx/sites-enabled/nosa.conf
    rm -f /etc/nginx/sites-enabled/default
    nginx -t
    systemctl reload nginx
    certbot --nginx -n --agree-tos --redirect -m "$ADMIN_EMAIL" -d "$DOMAIN"
fi
echo "   Kiểm tra: $(curl -s -o /dev/null -w '%{http_code}' "https://$DOMAIN/login/") (200 là được)"

manage() {
    docker compose exec -T -u zulip zulip /home/zulip/deployments/current/manage.py "$@" </dev/null
}
REALMS=$(manage shell -c '
from django.conf import settings
from zerver.models import Realm
print(Realm.objects.exclude(string_id=settings.SYSTEM_BOT_REALM).filter(deactivated=False).count())
' | tail -1)
if [ "$REALMS" = 0 ]; then
    echo
    echo "Chat đã chạy. Mở link sau để tạo tổ chức, rồi chạy lại đúng lệnh này để cài Agent và /viec/:"
    manage generate_realm_creation_link | grep -o 'https://[^ ]*'
    exit 0
fi

echo "== 6/8 Tạo bot Trợ lý (nếu chưa có)"
docker pull -q "$AGENT_IMAGE"
BOT_LINE=$(manage shell -c '
from django.conf import settings
from zerver.actions.create_user import do_create_user
from zerver.models import Realm, UserProfile
realms = list(Realm.objects.exclude(string_id=settings.SYSTEM_BOT_REALM).filter(deactivated=False))
assert len(realms) == 1, [r.string_id for r in realms]
realm = realms[0]
email = f"tro-ly-bot@{realm.get_bot_domain()}"
bot = UserProfile.objects.filter(realm=realm, delivery_email__iexact=email).first()
if bot is None:
    owner = realm.get_human_owner_users().order_by("id").first()
    bot = do_create_user(email, None, realm, "Trợ lý", bot_type=UserProfile.DEFAULT_BOT, bot_owner=owner, acting_user=owner)
print("NOSA_BOT", bot.delivery_email, bot.api_key)
' | grep '^NOSA_BOT ')
BOT_EMAIL=$(echo "$BOT_LINE" | cut -d' ' -f2)
BOT_KEY=$(echo "$BOT_LINE" | cut -d' ' -f3)
echo "   $BOT_EMAIL"

echo "== 7/8 Database và cấu hình Agent ($ENV_FILE)"
if [ ! -f "$ENV_FILE" ]; then
    mkdir -p /etc/nosa
    umask 077
    cat >"$ENV_FILE" <<ENV
NOSA_AGENT_DB_NAME=nosa_agent
NOSA_AGENT_DB_USER=nosa_agent
NOSA_AGENT_DB_PASSWORD=$(openssl rand -hex 24)
NOSA_AGENT_DB_HOST=database
NOSA_AGENT_DB_PORT=5432
ZULIP_SITE=https://$DOMAIN
ZULIP_BOT_EMAIL=$BOT_EMAIL
ZULIP_BOT_API_KEY=$BOT_KEY
NOSA_SECRET_KEY=$(openssl rand -base64 32)
NOSA_AGENT_LOG_LEVEL=INFO
NOSA_VIEC_PORT=9999
ENV
    umask 022
fi
docker run --rm --entrypoint cat "$AGENT_IMAGE" /app/scripts/create_db.sh >/tmp/nosa-create-db.sh
NOSA_AGENT_DB_PASSWORD=$(sed -n 's/^NOSA_AGENT_DB_PASSWORD=//p' "$ENV_FILE") \
PSQL="docker compose exec -T database psql -U zulip -d postgres" \
    bash /tmp/nosa-create-db.sh

echo "== 8/8 Chạy Agent và ứng dụng Việc"
cat >compose.nosa.yaml <<YAML
services:
  nosa-agent:
    image: "$AGENT_IMAGE"
    restart: unless-stopped
    init: true
    command: ["run"]
    env_file: $ENV_FILE
    depends_on: [database, zulip]
  nosa-viec:
    image: "$AGENT_IMAGE"
    restart: unless-stopped
    init: true
    command: ["web"]
    env_file: $ENV_FILE
    environment:
      NOSA_VIEC_HOST: "0.0.0.0"
    ports:
      - "127.0.0.1:9999:9999"
    depends_on: [database]
YAML
grep -q '^COMPOSE_FILE=' .env || echo 'COMPOSE_FILE=compose.yaml:compose.override.yaml:compose.nosa.yaml' >>.env
docker compose config --quiet
docker compose run --rm --no-deps nosa-viec migrate </dev/null
docker compose up -d nosa-agent nosa-viec </dev/null
sleep 5
echo "   Kiểm tra /viec/: $(curl -s -o /dev/null -w '%{http_code}' "https://$DOMAIN/viec/") (200 là được)"
docker compose ps
echo "DONE: https://$DOMAIN"
