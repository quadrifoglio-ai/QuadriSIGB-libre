# Connexion automatique sur la première console : le poste démarre directement sur l'écran de session.
if [ -z "${DISPLAY:-}" ] && [ "$(tty)" = "/dev/tty1" ]; then
  exec startx -- -nolisten tcp vt1
fi
