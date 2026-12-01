#!/bin/bash
# Installe le serveur de démarrage réseau : dnsmasq (DHCP et TFTP) et nginx (image).
#
#   sudo ./installer-serveur-pxe.sh --interface enp2s0 --ip 192.168.50.1 \
#        --plage 192.168.50.100,192.168.50.200 [--dns 192.168.50.1] [--dossier /srv/quadrikiosk]
#
# dnsmasq distribue des adresses : réservez-lui un sous-réseau dédié aux postes.
# Sur un réseau qui a déjà son DHCP, il entrerait en conflit avec lui.
set -euo pipefail

ICI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INTERFACE="" IP="" PLAGE="" DNS="" DOSSIER="/srv/quadrikiosk"

while [ $# -gt 0 ]; do
  case "$1" in
    --interface) INTERFACE="$2"; shift 2 ;;
    --ip) IP="$2"; shift 2 ;;
    --plage) PLAGE="$2"; shift 2 ;;
    --dns) DNS="$2"; shift 2 ;;
    --dossier) DOSSIER="$2"; shift 2 ;;
    *) echo "Option inconnue : $1" >&2; exit 2 ;;
  esac
done
[ -n "$INTERFACE" ] && [ -n "$IP" ] && [ -n "$PLAGE" ] \
  || { echo "Indiquez --interface, --ip et --plage." >&2; exit 2; }
[ "$(id -u)" -eq 0 ] || { echo "Lancez ce script en administrateur." >&2; exit 1; }
DNS="${DNS:-$IP}"

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y dnsmasq nginx pxelinux syslinux-common syslinux-efi squashfs-tools

install -d "$DOSSIER/tftpboot/pxelinux.cfg" "$DOSSIER/tftpboot/efi64/pxelinux.cfg" "$DOSSIER/www"
cp /usr/lib/PXELINUX/pxelinux.0 /usr/lib/syslinux/modules/bios/ldlinux.c32 "$DOSSIER/tftpboot/"
cp /usr/lib/SYSLINUX.EFI/efi64/syslinux.efi /usr/lib/syslinux/modules/efi64/ldlinux.e64 "$DOSSIER/tftpboot/efi64/"

remplacer() {
  sed -e "s#@INTERFACE@#$INTERFACE#g" -e "s#@IP@#$IP#g" -e "s#@PLAGE@#$PLAGE#g" \
      -e "s#@DNS@#$DNS#g" -e "s#@DOSSIER@#$DOSSIER#g" "$1"
}
remplacer "$ICI/pxelinux.modele" > "$DOSSIER/tftpboot/pxelinux.cfg/default"
sed -e 's#^  KERNEL vmlinuz#  KERNEL ../vmlinuz#' -e 's#initrd=initramfs.img#initrd=../initramfs.img#' \
  "$DOSSIER/tftpboot/pxelinux.cfg/default" > "$DOSSIER/tftpboot/efi64/pxelinux.cfg/default"
remplacer "$ICI/dnsmasq.modele" > /etc/dnsmasq.d/quadrikiosk.conf
remplacer "$ICI/nginx.modele" > /etc/nginx/sites-available/quadrikiosk
ln -sf /etc/nginx/sites-available/quadrikiosk /etc/nginx/sites-enabled/quadrikiosk
rm -f /etc/nginx/sites-enabled/default
touch /etc/dnsmasq.d/quadrikiosk-postes.conf

systemctl enable --now dnsmasq nginx
systemctl restart dnsmasq nginx

cat <<FIN
Serveur prêt.
1. Construisez l'image : sudo ../image/build-image.sh --sortie $DOSSIER --serveur https://…
2. Collez la configuration de l'onglet Démarrage réseau dans /etc/dnsmasq.d/quadrikiosk-postes.conf
   puis lancez : sudo systemctl restart dnsmasq
3. Activez le démarrage réseau dans le BIOS ou l'UEFI de chaque poste.
4. Sur chaque poste, créez une petite partition étiquetée QKPOSTE : mkfs.ext4 -L QKPOSTE /dev/sdXn
   Elle garde le secret du poste d'un démarrage à l'autre. Sans elle, le poste s'enrôle à chaque démarrage.
5. Enrôlez chaque poste : onglet Postes de QuadriKiosk, puis saisie du code sur l'écran du poste.
FIN
