#!/bin/bash
##############################################################################
# QuadriSIGB — Installation complète sur VPS vierge
# Usage: curl -sSL https://raw.githubusercontent.com/quadrifoglio-ai/QuadriSIGB-libre/main/install.sh | bash -s -- --domain sigb.mabibliotheque.fr --email admin@mabibliotheque.fr --nom "Bibliothèque municipale"
##############################################################################
set -euo pipefail

# ── Paramètres ───────────────────────────────────────────────────────────────

DOMAIN=""
EMAIL=""
NOM_BIB="Ma bibliothèque"
DB_PASS=$(openssl rand -hex 16)
SECRET_KEY=$(openssl rand -hex 32)
MEILI_KEY=$(openssl rand -hex 16)
SIP2_ACS_PASSWORD=$(openssl rand -hex 16)
ADMIN_USER="admin"
ADMIN_PASS=$(openssl rand -base64 12 | tr -d '=+/')
INSTALL_GAC=false
INSTALL_BIBSOLVER=false
SMTP_HOST=""
SMTP_PORT="587"
SMTP_USER=""
SMTP_PASS=""
QSIGB_ENV="prod"

while [[ $# -gt 0 ]]; do
  case $1 in
    --domain) DOMAIN="$2"; shift 2 ;;
    --email) EMAIL="$2"; shift 2 ;;
    --nom) NOM_BIB="$2"; shift 2 ;;
    --admin-pass) ADMIN_PASS="$2"; shift 2 ;;
    --with-gac) INSTALL_GAC=true; shift ;;
    --with-bibsolver) INSTALL_BIBSOLVER=true; shift ;;
    --smtp-host) SMTP_HOST="$2"; shift 2 ;;
    --smtp-port) SMTP_PORT="$2"; shift 2 ;;
    --smtp-user) SMTP_USER="$2"; shift 2 ;;
    --smtp-pass) SMTP_PASS="$2"; shift 2 ;;
    --env) QSIGB_ENV="$2"; shift 2 ;;
    *) echo "Option inconnue: $1"; exit 1 ;;
  esac
done

if [ -z "$DOMAIN" ] || [ -z "$EMAIL" ]; then
  echo "Usage: $0 --domain sigb.exemple.fr --email admin@exemple.fr [options]"
  echo ""
  echo "Options:"
  echo "  --nom \"Nom bibliothèque\"   Nom affiché (défaut: Ma bibliothèque)"
  echo "  --admin-pass PASSWORD       Mot de passe admin (défaut: généré)"
  echo "  --with-gac                  Installer le module Action culturelle"
  echo "  --with-bibsolver            Installer le module Planning RH"
  echo "  --smtp-host HOST            Serveur SMTP pour les notifications"
  echo "  --smtp-port PORT            Port SMTP (défaut: 587)"
  echo "  --smtp-user USER            Utilisateur SMTP"
  echo "  --smtp-pass PASS            Mot de passe SMTP"
  echo "  --env prod|preprod          Environnement applicatif (défaut: prod)"
  exit 1
fi

echo "╔══════════════════════════════════════════════════════════╗"
echo "║          QuadriSIGB — Installation automatique          ║"
echo "╠══════════════════════════════════════════════════════════╣"
echo "║  Domaine : $DOMAIN"
echo "║  Email   : $EMAIL"
echo "║  Nom     : $NOM_BIB"
echo "║  Admin   : $ADMIN_USER / $ADMIN_PASS"
echo "║  GAC     : $INSTALL_GAC"
echo "║  Solver  : $INSTALL_BIBSOLVER"
echo "╚══════════════════════════════════════════════════════════╝"
echo ""

# ── 1. Prérequis système ────────────────────────────────────────────────────

echo "→ Installation des prérequis..."
apt-get update -qq
apt-get install -y -qq curl git ca-certificates gnupg lsb-release ufw

# Docker
if ! command -v docker &>/dev/null; then
  echo "→ Installation de Docker..."
  curl -fsSL https://get.docker.com | sh
  systemctl enable docker
  systemctl start docker
fi

# Docker Compose plugin
if ! docker compose version &>/dev/null; then
  echo "→ Installation de Docker Compose..."
  apt-get install -y -qq docker-compose-plugin
fi

# ── 2. Firewall ─────────────────────────────────────────────────────────────

echo "→ Configuration du firewall..."
ufw allow 22/tcp
ufw allow 80/tcp
ufw allow 443/tcp
ufw --force enable

# ── 3. Cloner le projet ─────────────────────────────────────────────────────

INSTALL_DIR="/opt/quadrisigb"
echo "→ Installation dans $INSTALL_DIR..."

if [ -d "$INSTALL_DIR" ]; then
  echo "  (dossier existant, mise à jour)"
  cd "$INSTALL_DIR" && git pull origin main
else
  git clone https://github.com/quadrifoglio-ai/QuadriSIGB-libre.git "$INSTALL_DIR"
fi
cd "$INSTALL_DIR"

# ── 4. Fichier .env ─────────────────────────────────────────────────────────

echo "→ Configuration de l'environnement..."
cat > .env << EOF
QSIGB_ENV=$QSIGB_ENV
DB_PASS=$DB_PASS
SECRET_KEY=$SECRET_KEY
MEILI_KEY=$MEILI_KEY
SIP2_ACS_PASSWORD=$SIP2_ACS_PASSWORD
NOM_BIBLIOTHEQUE=$NOM_BIB
PUBLIC_BASE_URL=https://$DOMAIN
QSIGB_MANDATAIRES_CONFIANCE=1
SMTP_HOST=$SMTP_HOST
SMTP_PORT=$SMTP_PORT
SMTP_USER=$SMTP_USER
SMTP_PASS=$SMTP_PASS
SMTP_FROM=$EMAIL
EOF

# ── 5. Reverse proxy nginx ──────────────────────────────────────────────────

echo "→ Configuration du reverse proxy..."
mkdir -p nginx/conf.d certbot/conf certbot/www

cat > nginx/conf.d/quadrisigb.conf << NGINX_EOF
server {
    listen 80;
    server_name $DOMAIN;
    location /.well-known/acme-challenge/ { root /var/www/certbot; }
    location / { return 301 https://\$host\$request_uri; }
}
NGINX_EOF

# Créer le réseau Docker si nécessaire
docker network create quadrisigb_proxy 2>/dev/null || true

# Nginx container
cat > docker-compose.proxy.yml << PROXY_EOF
services:
  nginx-proxy:
    image: nginx:alpine
    container_name: quadrisigb-proxy
    restart: always
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./certbot/conf:/etc/letsencrypt:ro
      - ./nginx/conf.d:/etc/nginx/conf.d:ro
      - ./certbot/www:/var/www/certbot:ro
    networks:
      - default
      - quadrisigb_proxy

networks:
  quadrisigb_proxy:
    external: true
PROXY_EOF

# ── 6. Lancer les services ──────────────────────────────────────────────────

echo "→ Démarrage des services QuadriSIGB..."

# S'assurer que le réseau est accessible par les containers
sed -i '/^networks:/,$ d' docker-compose.yml 2>/dev/null || true
cat >> docker-compose.yml << NET_EOF

networks:
  default:
    name: quadrisigb_proxy
    external: true
NET_EOF

docker compose up -d --build
docker compose -f docker-compose.proxy.yml up -d

# Attendre que l'API soit prête
echo "→ Attente du démarrage de l'API..."
for i in $(seq 1 30); do
  if curl -s http://localhost:8561/api/health &>/dev/null; then break; fi
  sleep 2
done

# ── 7. Certificat SSL ───────────────────────────────────────────────────────

echo "→ Génération du certificat SSL..."
docker run --rm \
  -v "$INSTALL_DIR/certbot/conf:/etc/letsencrypt" \
  -v "$INSTALL_DIR/certbot/www:/var/www/certbot" \
  certbot/certbot certonly --webroot -w /var/www/certbot \
  -d "$DOMAIN" --non-interactive --agree-tos -m "$EMAIL"

# Ajouter le bloc HTTPS à nginx
cat > nginx/conf.d/quadrisigb.conf << NGINX_EOF
server {
    listen 80;
    server_name $DOMAIN;
    location /.well-known/acme-challenge/ { root /var/www/certbot; }
    location / { return 301 https://\$host\$request_uri; }
}
server {
    listen 443 ssl;
    server_name $DOMAIN;
    ssl_certificate /etc/letsencrypt/live/$DOMAIN/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/$DOMAIN/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers HIGH:!aNULL:!MD5;

    resolver 127.0.0.11 valid=10s;

    location / {
        set \$upstream quadrisigb-frontend;
        proxy_pass http://\$upstream:80;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }
    location /api/ {
        set \$upstream quadrisigb-api;
        proxy_pass http://\$upstream:8000;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_read_timeout 300s;
    }
    location /uploads/ {
        set \$upstream quadrisigb-api;
        proxy_pass http://\$upstream:8000/uploads/;
        proxy_set_header Host \$host;
        expires 7d;
    }
}
NGINX_EOF

docker restart quadrisigb-proxy

# ── 8. Créer l'utilisateur admin ────────────────────────────────────────────

echo "→ Création de l'utilisateur admin..."
sleep 3
docker exec quadrisigb-api python3 -c "
from auth import hash_password
from db import get_db_connection
conn = get_db_connection()
cur = conn.cursor()
pw = hash_password('$ADMIN_PASS')
cur.execute('''INSERT IGNORE INTO utilisateurs (login, password_hash, nom, prenom, role, actif)
VALUES (%s, %s, %s, %s, %s, 1)''', ('$ADMIN_USER', pw, 'Administrateur', '', 'admin_general'))
conn.commit()
cur.close()
conn.close()
print('OK')
"

# ── 9. Modules optionnels ───────────────────────────────────────────────────

if [ "$INSTALL_GAC" = true ]; then
  echo "→ Installation du module GAC (Action culturelle)..."
  GAC_DIR="/opt/gac"
  if [ ! -d "$GAC_DIR" ]; then
    git clone https://github.com/olivierhirsch2-art/GAC.git "$GAC_DIR" 2>/dev/null || echo "  ⚠ Repo GAC non disponible"
  fi
  if [ -d "$GAC_DIR" ]; then
    cd "$GAC_DIR"
    echo "QUADRISIGB_SECRET_KEY=$SECRET_KEY" >> .env
    docker compose up -d --build
    # Ajouter la conf nginx pour GAC
    GAC_DOMAIN="gac.${DOMAIN#sigb.}"
    echo "  → GAC sera accessible sur $GAC_DOMAIN (configurer le DNS)"
  fi
fi

if [ "$INSTALL_BIBSOLVER" = true ]; then
  echo "→ Installation du module Bibsolver (Planning RH)..."
  BS_DIR="/opt/bibsolver"
  if [ ! -d "$BS_DIR" ]; then
    git clone https://github.com/olivierhirsch2-art/Bibsolver.git "$BS_DIR" 2>/dev/null || echo "  ⚠ Repo Bibsolver non disponible"
  fi
  if [ -d "$BS_DIR" ]; then
    cd "$BS_DIR"
    echo "QUADRISIGB_SECRET_KEY=$SECRET_KEY" >> .env
    docker compose up -d --build
    BS_DOMAIN="planning.${DOMAIN#sigb.}"
    echo "  → Bibsolver sera accessible sur $BS_DOMAIN (configurer le DNS)"
  fi
fi

# ── 10. Cron pour renouvellement SSL ────────────────────────────────────────

echo "→ Configuration du renouvellement SSL automatique..."
(crontab -l 2>/dev/null; echo "0 3 * * 0 docker run --rm -v $INSTALL_DIR/certbot/conf:/etc/letsencrypt -v $INSTALL_DIR/certbot/www:/var/www/certbot certbot/certbot renew --quiet && docker restart quadrisigb-proxy") | sort -u | crontab -

# ── Résumé ───────────────────────────────────────────────────────────────────

echo ""
echo "╔══════════════════════════════════════════════════════════╗"
echo "║             Installation terminée !                     ║"
echo "╠══════════════════════════════════════════════════════════╣"
echo "║                                                         ║"
echo "║  URL     : https://$DOMAIN"
echo "║  Login   : $ADMIN_USER"
echo "║  Mot de passe : $ADMIN_PASS"
echo "║                                                         ║"
echo "║  Base de données : $DB_PASS"
echo "║  Secret JWT      : $SECRET_KEY"
echo "║  Clé Meilisearch : $MEILI_KEY"
echo "║                                                         ║"
echo "╚══════════════════════════════════════════════════════════╝"
echo ""
echo "⚠  CONSERVEZ CES INFORMATIONS EN LIEU SÛR"
echo ""
echo "Prochaines étapes :"
echo "  1. Configurer le DNS : $DOMAIN → $(curl -s ifconfig.me)"
echo "  2. Se connecter sur https://$DOMAIN"
echo "  3. Configurer les paramètres (SMTP, sites, etc.)"
echo "  4. Importer les données (notices, usagers)"
echo ""
