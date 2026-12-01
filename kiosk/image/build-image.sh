#!/bin/bash
# Construit l'image de démarrage réseau des postes publics.
#
# À exécuter en administrateur sur le serveur de démarrage, jamais sur le serveur
# du SIGB : il faut Docker, squashfs-tools et environ cinq gigaoctets libres.
#
#   sudo ./build-image.sh --serveur https://sigb.exemple.fr \
#        [--proxy 192.168.50.1:3128] [--debian trixie] [--sortie ../pxe]
#
# L'image, commune à tous les postes et servie sans contrôle, ne porte aucun secret.
# Chaque poste reçoit le sien à son enrôlement, depuis l'onglet Postes de QuadriKiosk.
# Produit, sous le dossier de sortie :
#   www/filesystem.squashfs   tftpboot/vmlinuz   tftpboot/initramfs.img
set -euo pipefail

ICI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVEUR="" PROXY="" DEBIAN="trixie" SORTIE="$ICI/../pxe"
ETIQUETTE="quadrikiosk-image:construction"

while [ $# -gt 0 ]; do
  case "$1" in
    --serveur) SERVEUR="$2"; shift 2 ;;
    --proxy) PROXY="$2"; shift 2 ;;
    --debian) DEBIAN="$2"; shift 2 ;;
    --sortie) SORTIE="$2"; shift 2 ;;
    *) echo "Option inconnue : $1" >&2; exit 2 ;;
  esac
done

[ -n "$SERVEUR" ] || { echo "Indiquez --serveur." >&2; exit 2; }
case "$SERVEUR" in http://*|https://*) ;; *) echo "--serveur attend une adresse http(s)." >&2; exit 2 ;; esac
[ "$(id -u)" -eq 0 ] || { echo "Lancez ce script en administrateur." >&2; exit 1; }
for outil in docker mksquashfs tar; do
  command -v "$outil" >/dev/null || { echo "Outil absent : $outil" >&2; exit 1; }
done

TRAVAIL="$(mktemp -d /var/tmp/quadrikiosk.XXXXXX)"
CONTENEUR=""
nettoyer() {
  [ -z "$CONTENEUR" ] || docker rm -f "$CONTENEUR" >/dev/null 2>&1 || true
  rm -rf "$TRAVAIL"
}
trap nettoyer EXIT

echo "Assemblage du système Debian $DEBIAN (dix à quinze minutes la première fois)."
docker build --build-arg "DEBIAN=$DEBIAN" -t "$ETIQUETTE" "$ICI"

echo "Extraction de l'arborescence."
CONTENEUR="$(docker create "$ETIQUETTE" /bin/true)"
RACINE="$TRAVAIL/racine"
mkdir -p "$RACINE"
docker export "$CONTENEUR" | tar -x -C "$RACINE" --numeric-owner

install -d -m 0755 "$RACINE/etc/quadrikiosk"
{
  printf 'KIOSK_SERVER=%s\n' "${SERVEUR%/}"
  printf 'KIOSK_PROXY=%s\n' "$PROXY"
} > "$RACINE/etc/quadrikiosk/kiosk.conf"
chmod 0644 "$RACINE/etc/quadrikiosk/kiosk.conf"

if [ -n "$PROXY" ]; then
  # Le proxy se pose par politique de Chromium : l'usager ne peut pas l'enlever.
  sed -i "s#\"ProxyMode\": \"direct\"#\"ProxyMode\": \"fixed_servers\", \"ProxyServer\": \"$PROXY\"#" \
    "$RACINE/etc/chromium/policies/managed/quadrikiosk.json"
fi

: > "$RACINE/etc/machine-id"
rm -f "$RACINE/.dockerenv"

mkdir -p "$SORTIE/www" "$SORTIE/tftpboot"
cp -L "$RACINE"/boot/vmlinuz-* "$SORTIE/tftpboot/vmlinuz"
cp -L "$RACINE"/boot/initrd.img-* "$SORTIE/tftpboot/initramfs.img"
chmod 0644 "$SORTIE/tftpboot/vmlinuz" "$SORTIE/tftpboot/initramfs.img"

echo "Compression en squashfs."
rm -f "$SORTIE/www/filesystem.squashfs"
mksquashfs "$RACINE" "$SORTIE/www/filesystem.squashfs" -comp xz -noappend -e boot
chmod 0644 "$SORTIE/www/filesystem.squashfs"

ls -lh "$SORTIE/www/filesystem.squashfs" "$SORTIE/tftpboot/vmlinuz" "$SORTIE/tftpboot/initramfs.img"
echo "Image construite. Redémarrez les postes pour qu'ils la chargent."
