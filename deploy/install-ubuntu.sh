#!/usr/bin/env bash
set -Eeuo pipefail

REPO_URL="https://github.com/uxurx7rh7e7xr73uue73e8/-PompNetmohammadpanelvpn-.git"
DEFAULT_BRANCH="pompnet-real-xray-core"
APP_DIR="/opt/pompnet"
ENV_DIR="/etc/pompnet"
ENV_FILE="${ENV_DIR}/pompnet.env"
DATA_DIR="/var/lib/pompnet/data"
XRAY_DIR="/var/lib/pompnet-xray"
DOMAIN=""
EMAIL=""
BRANCH="${POMP_NET_BRANCH:-$DEFAULT_BRANCH}"

fail() { echo "ERROR: $*" >&2; exit 1; }
info() { echo; echo "==> $*"; }

[[ "$(id -u)" -eq 0 ]] || fail "Run as root: sudo bash deploy/install-ubuntu.sh"
[[ -r /etc/os-release ]] || fail "Cannot identify operating system."
. /etc/os-release
[[ "${ID:-}" == "ubuntu" ]] || fail "This installer currently supports Ubuntu only."
[[ "${VERSION_ID:-}" == "22.04" || "${VERSION_ID:-}" == "24.04" ]] || fail "Use Ubuntu 22.04 or 24.04."

[[ ! -e "$APP_DIR" ]] || fail "$APP_DIR already exists. Installer will not overwrite an existing installation."
[[ ! -e "$XRAY_DIR" ]] || fail "$XRAY_DIR already exists. Refusing to touch existing Xray data."
[[ ! -e "$ENV_DIR" ]] || fail "$ENV_DIR already exists. Refusing to overwrite existing panel settings."
[[ ! -e /usr/local/bin/xray ]] || fail "/usr/local/bin/xray already exists. Existing Xray binary was left untouched."
[[ ! -e /etc/systemd/system/pompnet-panel.service && ! -e /etc/systemd/system/pompnet-xray.service ]] || fail "An existing POMP NET systemd unit is present."
[[ ! -e /etc/nginx/conf.d/pompnet-xray-map.conf ]] || fail "An existing POMP NET Nginx map path is present; refusing to replace it."
[[ ! -e /etc/nginx/sites-available/pompnet ]] || fail "An existing POMP NET Nginx site is present; refusing to replace it."
if command -v docker >/dev/null 2>&1 && docker ps --format '{{.Names}} {{.Image}}' 2>/dev/null | grep -Eiq 'pasarguard|marzban'; then
  fail "A PasarGuard/Marzban container is running. This standalone installer refuses to alter or compete with it."
fi
if command -v ss >/dev/null 2>&1; then
  if ss -ltnH '( sport = :443 )' | grep -q .; then fail "TCP 443 is already occupied. Existing services were left untouched."; fi
  if ss -ltnH '( sport = :80 )' | grep -q .; then fail "TCP 80 is already occupied. Existing services were left untouched."; fi
  if ss -ltnH '( sport = :8000 )' | grep -q .; then fail "TCP 8000 is already occupied; panel backend would conflict."; fi
  if ss -ltnH '( sport = :10085 )' | grep -q .; then fail "TCP 10085 is already occupied; Xray API would conflict."; fi
  if ss -ltnH '( sport = :21000 )' | grep -q .; then fail "TCP 21000 is already occupied; first Xray inbound port would conflict."; fi
fi

read -rp "دامنه‌ای که به IP همین VPS وصل شده (مثلاً vpn.example.com): " DOMAIN
read -rp "ایمیل معتبر برای گواهی TLS: " EMAIL
read -rp "شاخه GitHub [${BRANCH}]: " INPUT_BRANCH
BRANCH="${INPUT_BRANCH:-$BRANCH}"
[[ "$DOMAIN" =~ ^([A-Za-z0-9-]+\.)+[A-Za-z]{2,}$ ]] || fail "Invalid domain name."
[[ "$EMAIL" =~ ^[^[:space:]@]+@[^[:space:]@]+\.[^[:space:]@]+$ ]] || fail "Invalid email address."
getent ahostsv4 "$DOMAIN" >/dev/null || fail "Domain has no resolvable IPv4 address. Set DNS A record to this VPS first."

echo
echo "برای امنیت، رمز ادمین را خودت وارد کن. حداقل ۱۲ کاراکتر؛ فقط حروف انگلیسی، عدد و . _ @ % + = -"
while true; do
  read -rsp "رمز ادمین پنل: " ADMIN_PASSWORD; echo
  read -rsp "تکرار رمز ادمین: " ADMIN_PASSWORD_2; echo
  [[ "$ADMIN_PASSWORD" == "$ADMIN_PASSWORD_2" ]] || { echo "رمزها یکسان نیستند."; continue; }
  [[ "$ADMIN_PASSWORD" =~ ^[A-Za-z0-9._@%+=-]{12,}$ ]] || { echo "رمز با شرایط بالا سازگار نیست."; continue; }
  break
done
read -rsp "توکن ربات تلگرام (اختیاری؛ برای رد شدن Enter بزن): " BOT_TOKEN; echo
read -rp "Telegram admin IDs با کاما (اختیاری): " BOT_ADMIN_IDS
if [[ -n "$BOT_TOKEN" ]]; then
  [[ "$BOT_TOKEN" =~ ^[0-9]+:[A-Za-z0-9_-]+$ ]] || fail "Telegram bot token format is invalid."
  [[ "$BOT_ADMIN_IDS" =~ ^[0-9,]+$ ]] || fail "Telegram admin IDs must be numeric IDs separated by commas."
fi

info "Installing system packages"
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends git curl unzip ca-certificates python3 python3-venv python3-dev build-essential nginx certbot openssl sudo acl
for site in /etc/nginx/sites-enabled/*; do
  [[ -e "$site" ]] || continue
  [[ "$site" == "/etc/nginx/sites-enabled/default" ]] || fail "Another enabled Nginx site exists ($site). This installer requires a clean Nginx host."
done

info "Installing official Xray Core binary"
ARCH="$(uname -m)"
case "$ARCH" in
  x86_64|amd64) XRAY_ASSET="Xray-linux-64.zip" ;;
  aarch64|arm64) XRAY_ASSET="Xray-linux-arm64-v8a.zip" ;;
  *) fail "Unsupported CPU architecture: $ARCH" ;;
esac
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT
curl -fL --retry 3 "https://github.com/XTLS/Xray-core/releases/latest/download/$XRAY_ASSET" -o "$TMP_DIR/xray.zip"
unzip -oq "$TMP_DIR/xray.zip" xray -d "$TMP_DIR"
install -m 0755 "$TMP_DIR/xray" /usr/local/bin/xray
/usr/local/bin/xray version

info "Creating isolated POMP NET service accounts"
getent group pompnet-xray >/dev/null || groupadd --system pompnet-xray
id xray >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin xray
id pompnet >/dev/null 2>&1 || useradd --system --home-dir "$APP_DIR" --no-create-home --shell /usr/sbin/nologin pompnet
usermod -aG pompnet-xray xray
usermod -aG pompnet-xray pompnet
install -d -o root -g pompnet-xray -m 2770 "$XRAY_DIR"
setfacl -m u:www-data:--x "$XRAY_DIR"
install -d -o pompnet -g pompnet -m 0750 "$DATA_DIR"
install -d -o root -g root -m 0755 "$ENV_DIR"
install -d -o root -g root -m 0755 /var/www/certbot

info "Fetching POMP NET MOHAMMAD source: $BRANCH"
git clone --depth 1 --branch "$BRANCH" "$REPO_URL" "$APP_DIR"
chown -R root:root "$APP_DIR"
python3 -m venv "$APP_DIR/venv"
"$APP_DIR/venv/bin/pip" install --upgrade pip
"$APP_DIR/venv/bin/pip" install -r "$APP_DIR/requirements.txt"

SECRET_KEY="$(openssl rand -hex 32)"
umask 077
cat > "$ENV_FILE" <<EOF
DATA_DIR=$DATA_DIR
PORT=8000
ADMIN_USERNAME=admin
ADMIN_PASSWORD=$ADMIN_PASSWORD
SECRET_KEY=$SECRET_KEY
XRAY_BINARY=/usr/local/bin/xray
XRAY_CONFIG=$XRAY_DIR/config.json
XRAY_NGINX_MAP=$XRAY_DIR/nginx-map.conf
XRAY_SERVICE=pompnet-xray
XRAY_CONFIG_GROUP=pompnet-xray
XRAY_CONFIG_MODE=0640
XRAY_NGINX_MAP_GROUP=www-data
XRAY_NGINX_MAP_MODE=0640
XRAY_PUBLIC_PORT=443
XRAY_API_SERVER=127.0.0.1:10085
XRAY_API_PORT=10085
XRAY_USAGE_STATE=$DATA_DIR/xray-usage.json
XRAY_RECONCILE_INTERVAL=30
XRAY_AUTO_APPLY=1
XRAY_NGINX_ROUTING_READY=1
NGINX_SERVICE=nginx
TELEGRAM_BOT_TOKEN=$BOT_TOKEN
TELEGRAM_ADMIN_IDS=$BOT_ADMIN_IDS
EOF
chmod 0600 "$ENV_FILE"
chown root:root "$ENV_FILE"
unset ADMIN_PASSWORD ADMIN_PASSWORD_2 SECRET_KEY BOT_TOKEN

info "Installing systemd services"
install -m 0644 "$APP_DIR/deploy/pompnet-xray.service" /etc/systemd/system/pompnet-xray.service
cat > /etc/systemd/system/pompnet-panel.service <<EOF
[Unit]
Description=POMP NET MOHAMMAD VPN Panel
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=pompnet
Group=pompnet-xray
SupplementaryGroups=pompnet www-data
WorkingDirectory=$APP_DIR
EnvironmentFile=$ENV_FILE
ExecStart=$APP_DIR/venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000
Restart=always
RestartSec=4
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=$DATA_DIR $XRAY_DIR

[Install]
WantedBy=multi-user.target
EOF

SYSTEMCTL_PATH="$(command -v systemctl)"
NGINX_PATH="$(command -v nginx)"
cat > /etc/sudoers.d/pompnet-xray <<EOF
pompnet ALL=(root) NOPASSWD: $SYSTEMCTL_PATH restart pompnet-xray, $SYSTEMCTL_PATH reload nginx, $NGINX_PATH -t
EOF
chmod 0440 /etc/sudoers.d/pompnet-xray
visudo -cf /etc/sudoers.d/pompnet-xray

info "Preparing Nginx map and issuing a real TLS certificate"
cat > "$XRAY_DIR/nginx-map.conf" <<'EOF'
map $uri $pompnet_xray_backend {
    default 127.0.0.1:9;
}
EOF
chown root:www-data "$XRAY_DIR/nginx-map.conf"
chmod 0640 "$XRAY_DIR/nginx-map.conf"
ln -sfn "$XRAY_DIR/nginx-map.conf" /etc/nginx/conf.d/pompnet-xray-map.conf

cat > "/etc/nginx/sites-available/pompnet" <<EOF
server {
    listen 80;
    server_name $DOMAIN;
    location /.well-known/acme-challenge/ { root /var/www/certbot; }
    location / { return 301 https://\$host\$request_uri; }
}
EOF
ln -sfn /etc/nginx/sites-available/pompnet /etc/nginx/sites-enabled/pompnet
nginx -t
systemctl enable --now nginx
certbot certonly --non-interactive --agree-tos --email "$EMAIL" --webroot -w /var/www/certbot -d "$DOMAIN"
mkdir -p /etc/letsencrypt/renewal-hooks/deploy
cat > /etc/letsencrypt/renewal-hooks/deploy/pompnet-reload-nginx <<'HOOK'
#!/usr/bin/env bash
systemctl reload nginx
HOOK
chmod 0755 /etc/letsencrypt/renewal-hooks/deploy/pompnet-reload-nginx
systemctl enable --now certbot.timer 2>/dev/null || true

cat > "/etc/nginx/sites-available/pompnet" <<EOF
server {
    listen 80;
    server_name $DOMAIN;
    location /.well-known/acme-challenge/ { root /var/www/certbot; }
    location / { return 301 https://\$host\$request_uri; }
}
server {
    listen 443 ssl http2;
    server_name $DOMAIN;
    ssl_certificate /etc/letsencrypt/live/$DOMAIN/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/$DOMAIN/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_prefer_server_ciphers off;

    location ~ ^/(ws|xhttp-siz10)/ {
        proxy_pass http://\$pompnet_xray_backend;
        proxy_http_version 1.1;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_buffering off;
        proxy_read_timeout 3600s;
        proxy_send_timeout 3600s;
    }
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto https;
    }
}
EOF
nginx -t
systemctl reload nginx

info "Preparing the first isolated Xray config"
systemctl daemon-reload
systemctl enable pompnet-xray
sudo -u pompnet env \
  XRAY_BINARY=/usr/local/bin/xray \
  XRAY_CONFIG="$XRAY_DIR/config.json" \
  XRAY_NGINX_MAP="$XRAY_DIR/nginx-map.conf" \
  XRAY_SERVICE=pompnet-xray \
  XRAY_CONFIG_GROUP=pompnet-xray \
  XRAY_CONFIG_MODE=0640 \
  XRAY_NGINX_MAP_GROUP=www-data \
  XRAY_NGINX_MAP_MODE=0640 \
  XRAY_PUBLIC_PORT=443 \
  XRAY_API_SERVER=127.0.0.1:10085 \
  XRAY_API_PORT=10085 \
  XRAY_NGINX_ROUTING_READY=1 \
  NGINX_SERVICE=nginx \
  "$APP_DIR/venv/bin/python" -c 'import asyncio; from xray_core import apply_xray_config; r=asyncio.run(apply_xray_config({})); print(r); raise SystemExit(0 if r.get("ok") else 1)'

info "Starting the POMP NET panel"
systemctl daemon-reload
systemctl enable --now pompnet-panel
systemctl restart pompnet-panel
sleep 3
systemctl is-active --quiet pompnet-panel || { journalctl -u pompnet-panel -n 80 --no-pager; fail "Panel service did not start."; }
systemctl is-active --quiet pompnet-xray || { journalctl -u pompnet-xray -n 80 --no-pager; fail "Xray service did not start."; }
systemctl is-active --quiet nginx || fail "Nginx is not active."
curl -fsS "https://$DOMAIN/login" >/dev/null || fail "HTTPS login check failed."

if command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | grep -q "Status: active"; then
  ufw allow 80/tcp
  ufw allow 443/tcp
fi

echo
echo "======================================================"
echo "POMP NET MOHAMMAD installation completed."
echo "Panel: https://$DOMAIN/login"
echo "Username: admin"
echo "Xray service: $(systemctl is-active pompnet-xray)"
echo "Panel service: $(systemctl is-active pompnet-panel)"
echo "Nginx service: $(systemctl is-active nginx)"
echo
echo "This confirms local service startup and HTTPS login only."
echo "Create a test user, then test its subscription from v2rayNG on an external network."
echo "Public reachability also requires TCP 80/443 allowed in your VPS provider firewall."
echo "Telegram is enabled only if a valid bot token was supplied."
echo "======================================================"
