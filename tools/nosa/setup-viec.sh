#!/usr/bin/env bash
# One-time setup of the agent and the Việc app on the staging VPS, next
# to docker-zulip: creates the Trợ lý bot, the nosa_agent database and
# /etc/nosa/agent.env, runs both agent containers from compose.nosa.yaml
# and proxies /viec/ from Apache.  Safe to rerun; existing bot, database
# and env file are kept.
#
# Run on the VPS from a file, not a pipe (docker compose exec reads stdin):
#   curl -fsSLo /tmp/setup-viec.sh <raw URL> && sudo bash /tmp/setup-viec.sh
set -euo pipefail
cd /opt/zulip/docker-zulip
AGENT_IMAGE=ghcr.io/nguyentvnhat/nosa-chat:agent-8c78971
SITE=https://chat.uway.asia
ENV_FILE=/etc/nosa/agent.env

echo "== 1/7 Tìm cấu hình Apache của chat.uway.asia"
CONFS=()
while IFS= read -r f; do
    if grep -qE '^\s*ProxyPass\s+/\s' "$f"; then CONFS+=("$(readlink -f "$f")"); fi
done < <(grep -l 'chat.uway.asia' /etc/apache2/sites-enabled/*)
if [ ${#CONFS[@]} -eq 0 ]; then
    echo "!! Không thấy dòng 'ProxyPass / ...' cho chat.uway.asia. Gửi kết quả lệnh sau cho Claude:"
    echo "   grep -n . \$(grep -l chat.uway.asia /etc/apache2/sites-enabled/*)"
    exit 1
fi
printf '   %s\n' "${CONFS[@]}"

echo "== 2/7 Tải image Agent"
docker pull -q "$AGENT_IMAGE"

echo "== 3/7 Tạo bot Trợ lý (nếu chưa có)"
BOT_PY='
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
'
BOT_LINE=$(docker compose exec -T -u zulip zulip \
    /home/zulip/deployments/current/manage.py shell -c "$BOT_PY" </dev/null | grep '^NOSA_BOT ')
BOT_EMAIL=$(echo "$BOT_LINE" | cut -d' ' -f2)
BOT_KEY=$(echo "$BOT_LINE" | cut -d' ' -f3)
echo "   $BOT_EMAIL"

echo "== 4/7 Ghi cấu hình $ENV_FILE (giữ nguyên nếu đã có)"
if [ ! -f "$ENV_FILE" ]; then
    mkdir -p /etc/nosa
    umask 077
    cat >"$ENV_FILE" <<ENV
NOSA_AGENT_DB_NAME=nosa_agent
NOSA_AGENT_DB_USER=nosa_agent
NOSA_AGENT_DB_PASSWORD=$(openssl rand -hex 24)
NOSA_AGENT_DB_HOST=database
NOSA_AGENT_DB_PORT=5432
ZULIP_SITE=$SITE
ZULIP_BOT_EMAIL=$BOT_EMAIL
ZULIP_BOT_API_KEY=$BOT_KEY
NOSA_SECRET_KEY=$(openssl rand -base64 32)
NOSA_AGENT_LOG_LEVEL=INFO
NOSA_VIEC_PORT=9999
ENV
    umask 022
fi
# Added after the first release of this script (ADR-016).
if ! grep -q '^NOSA_SECRET_KEY=.' "$ENV_FILE"; then
    echo "NOSA_SECRET_KEY=$(openssl rand -base64 32)" >>"$ENV_FILE"
fi
chmod 600 "$ENV_FILE"

echo "== 5/7 Tạo database nosa_agent"
docker run --rm --entrypoint cat "$AGENT_IMAGE" /app/scripts/create_db.sh >/tmp/nosa-create-db.sh
NOSA_AGENT_DB_PASSWORD=$(sed -n 's/^NOSA_AGENT_DB_PASSWORD=//p' "$ENV_FILE") \
PSQL="docker compose exec -T database psql -U zulip -d postgres" \
    bash /tmp/nosa-create-db.sh

echo "== 6/7 Chạy Agent và ứng dụng Việc"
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
if [ -z "$(docker compose ps -q nosa-viec)" ] && ss -ltnH 'sport = :9999' | grep -q .; then
    echo "!! Cổng 9999 trên VPS đang bị chương trình khác dùng:"
    ss -ltnp 'sport = :9999'
    exit 1
fi
docker compose run --rm --no-deps nosa-viec migrate </dev/null
docker compose up -d nosa-agent nosa-viec </dev/null
sleep 5
curl -fsS -o /dev/null http://127.0.0.1:9999/viec/ || {
    docker compose logs --tail 40 nosa-viec nosa-agent
    exit 1
}

echo "== 7/7 Thêm /viec/ vào Apache"
for f in "${CONFS[@]}"; do
    grep -q '/viec/' "$f" && continue
    cp "$f" "$f.bak-$(date +%Y%m%d-%H%M%S)"
    sed -i '/^\s*ProxyPass\s\+\/\s/i\    ProxyPass /viec/ http://127.0.0.1:9999/viec/ flushpackets=on\n    ProxyPassReverse /viec/ http://127.0.0.1:9999/viec/' "$f"
    grep -qi '^\s*ProxyPreserveHost\s\+On' "$f" || echo "!! $f thiếu 'ProxyPreserveHost On'; báo Claude."
done
apache2ctl configtest
systemctl reload apache2
sleep 2
echo "Kiểm tra: $(curl -s -o /dev/null -w '%{http_code}' "$SITE/viec/") (200 là được)"
docker compose ps nosa-agent nosa-viec
echo "DONE"
