#!/usr/bin/env bash
# Install the API, static files, nginx site, and systemd unit on this host.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"

DOMAIN="${VT_DOMAIN:-verifieds.zeke.locker}"
WEBROOT="${VT_WEBROOT:-/var/www/$DOMAIN}"
OPT="${VT_OPT:-/opt/VerifiedTracker}"
DATA="${VT_DATA_DIR:-/var/lib/verified-tracker}"
SITE_AVAILABLE="/etc/nginx/sites-available/$DOMAIN"
SITE_ENABLED="/etc/nginx/sites-enabled/$DOMAIN"
NGINX_SRC="$HERE/nginx/verifieds.zeke.locker.conf"
SERVICE_SRC="$HERE/systemd/verified-tracker.service"
SERVICE_DST="/etc/systemd/system/verified-tracker.service"
EMAIL="${CERTBOT_EMAIL:-}"

echo "==> Syncing app to $OPT"
sudo mkdir -p "$OPT" "$WEBROOT" "$DATA"
sudo rsync -a --delete \
  --exclude '.git' \
  --exclude 'data/' \
  --exclude '.venv' \
  --exclude '__pycache__' \
  "$HERE/" "$OPT/"

echo "==> Publishing static site"
sudo rsync -a --delete "$HERE/public/" "$WEBROOT/"

echo "==> Permissions"
sudo chown -R root:root "$OPT"
sudo chmod -R a+rX "$OPT"
sudo chown -R www-data:www-data "$DATA"
sudo chown -R www-data:www-data "$WEBROOT"
sudo chmod 755 "$DATA"

echo "==> nginx site"
if ! sudo test -f "$SITE_AVAILABLE"; then
  sudo sed "s/verifieds\.zeke\.locker/$DOMAIN/g" "$NGINX_SRC" | sudo tee "$SITE_AVAILABLE" >/dev/null
elif sudo test -d "/etc/letsencrypt/live/$DOMAIN"; then
  echo "Leaving existing TLS nginx config in place"
else
  sudo sed "s/verifieds\.zeke\.locker/$DOMAIN/g" "$NGINX_SRC" | sudo tee "$SITE_AVAILABLE" >/dev/null
fi
sudo ln -sfn "$SITE_AVAILABLE" "$SITE_ENABLED"
sudo nginx -t
sudo systemctl reload nginx

echo "==> systemd service"
sudo cp "$SERVICE_SRC" "$SERVICE_DST"
sudo systemctl daemon-reload
sudo systemctl enable verified-tracker
sudo systemctl restart verified-tracker
sleep 1
sudo systemctl --no-pager --full status verified-tracker | head -20 || true

echo "==> Local health"
curl -fsS "http://127.0.0.1:8792/health" || true
echo

if [[ -n "$EMAIL" ]] && sudo test -d "/etc/letsencrypt/live/$DOMAIN" \
  && ! sudo grep -q "ssl_certificate" "$SITE_AVAILABLE" 2>/dev/null; then
  echo "==> Re-attaching existing TLS certificate"
  sudo certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos -m "$EMAIL" --redirect || true
elif [[ -n "$EMAIL" ]] && curl -fsS --connect-timeout 5 --resolve "$DOMAIN:80:127.0.0.1" \
    "http://$DOMAIN/health" >/dev/null 2>&1; then
  if ! sudo test -d "/etc/letsencrypt/live/$DOMAIN"; then
    echo "==> Requesting TLS certificate"
    sudo certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos -m "$EMAIL" --redirect || true
  else
    echo "==> TLS certificate already present"
  fi
elif [[ -z "$EMAIL" ]]; then
  echo "Set CERTBOT_EMAIL to issue or re-attach a Let's Encrypt cert, e.g.:"
  echo "  CERTBOT_EMAIL=you@example.com bash install.sh"
else
  echo "DNS for $DOMAIN is not answering here yet. Later run:"
  echo "  sudo certbot --nginx -d $DOMAIN --non-interactive --agree-tos -m $EMAIL --redirect"
fi

echo
echo "Done."
echo "  Site:    $WEBROOT"
echo "  App:     $OPT"
echo "  Data:    $DATA"
echo "  Service: systemctl status verified-tracker"
