#!/bin/bash
# Démarre l'image dans une machine virtuelle, sans réseau de démarrage ni poste physique.
#   ./test-vm.sh [dossier contenant www/ et tftpboot/]      Défaut : ./pxe
# Accès par VNC sur le port 5900 si la machine n'a pas d'écran.
set -euo pipefail

ICI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DOSSIER="${1:-$ICI/pxe}"
PORT=8099
for fichier in tftpboot/vmlinuz tftpboot/initramfs.img www/filesystem.squashfs; do
  [ -f "$DOSSIER/$fichier" ] || { echo "Fichier absent : $DOSSIER/$fichier. Construisez d'abord l'image." >&2; exit 1; }
done
command -v qemu-system-x86_64 >/dev/null || { echo "Installez qemu-system-x86." >&2; exit 1; }

python3 -m http.server "$PORT" --bind 127.0.0.1 --directory "$DOSSIER/www" >/dev/null 2>&1 &
SERVEUR=$!
trap 'kill "$SERVEUR"' EXIT

ACCELERATION=()
[ -w /dev/kvm ] && ACCELERATION=(-enable-kvm -cpu host)
AFFICHAGE=(-vnc :0)
[ -n "${DISPLAY:-}" ] && AFFICHAGE=()

qemu-system-x86_64 "${ACCELERATION[@]}" -m 4096 -smp 2 \
  -kernel "$DOSSIER/tftpboot/vmlinuz" -initrd "$DOSSIER/tftpboot/initramfs.img" \
  -append "boot=live fetch=http://10.0.2.2:$PORT/filesystem.squashfs ip=dhcp" \
  -nic user,model=virtio-net-pci "${AFFICHAGE[@]}"
