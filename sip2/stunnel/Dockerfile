FROM alpine:3.19
RUN apk add --no-cache stunnel openssl
COPY stunnel.conf /app/stunnel.conf
COPY entrypoint.sh /entrypoint.sh
# Le dossier appartient au compte 10001 : un volume neuf en hérite, le certificat s'y crée.
RUN chmod +x /entrypoint.sh && mkdir -p /certs && chown 10001:10001 /certs && chmod 700 /certs
VOLUME ["/certs"]
USER 10001:10001
EXPOSE 1995
HEALTHCHECK --interval=30s --timeout=5s --retries=3 --start-period=20s \
  CMD ["nc", "-z", "127.0.0.1", "1995"]
ENTRYPOINT ["/entrypoint.sh"]
