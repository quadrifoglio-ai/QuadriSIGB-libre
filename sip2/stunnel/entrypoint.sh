#!/bin/sh
set -e
if [ ! -f /certs/server.pem ]; then
    echo "Generating self-signed SIP2 certificate..."
    openssl req -x509 -nodes -days 3650 -newkey rsa:2048         -keyout /certs/server.pem -out /certs/server.pem         -subj "/CN=quadrisigb-sip2/O=QuadriSIGB/C=FR"
    chmod 600 /certs/server.pem
    echo "Certificate ready."
fi
exec stunnel /app/stunnel.conf
