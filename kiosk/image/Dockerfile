# Système des postes publics. build-image.sh transforme le résultat en squashfs :
# ce conteneur ne tourne jamais, il sert seulement à assembler l'arborescence.
ARG DEBIAN=trixie
FROM debian:${DEBIAN}-slim

ENV DEBIAN_FRONTEND=noninteractive
RUN sed -i 's/^Components: main$/Components: main contrib non-free-firmware/' /etc/apt/sources.list.d/debian.sources \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
        systemd-sysv dbus dbus-x11 linux-image-amd64 live-boot live-boot-initramfs-tools initramfs-tools \
        network-manager firmware-realtek firmware-iwlwifi \
        xserver-xorg xinit openbox tint2 unclutter-xfixes x11-xserver-utils \
        chromium chromium-l10n \
        libreoffice-writer libreoffice-calc libreoffice-impress libreoffice-gtk3 libreoffice-l10n-fr \
        udisks2 polkitd \
        python3 procps util-linux locales console-setup keyboard-configuration \
        fonts-liberation fonts-dejavu-core \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Français, clavier AZERTY.
RUN sed -i 's/^# *fr_FR.UTF-8/fr_FR.UTF-8/' /etc/locale.gen && locale-gen \
    && printf 'LANG=fr_FR.UTF-8\n' > /etc/default/locale \
    && printf 'XKBMODEL="pc105"\nXKBLAYOUT="fr"\nXKBVARIANT=""\nXKBOPTIONS=""\nBACKSPACE="guess"\n' > /etc/default/keyboard

# L'usager du poste n'a aucun droit d'administration.
RUN useradd --create-home --uid 1000 --shell /bin/bash --groups audio,video,netdev,plugdev kiosk

COPY fichiers/ /
RUN chmod 0755 /usr/local/bin/kiosk-session /usr/local/bin/kiosk-launcher /usr/local/bin/kiosk-partition \
    && chown -R kiosk:kiosk /home/kiosk \
    && install -d -o kiosk -g kiosk -m 0700 /var/lib/quadrikiosk \
    && update-initramfs -u -k all \
    && systemctl enable NetworkManager quadrikiosk-partition
