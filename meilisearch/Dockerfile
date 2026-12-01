# Moteur d'index sous un compte sans privilège. Le dossier appartient au compte 10001 dans
# l'image : un volume neuf en hérite, le moteur y écrit donc dès le premier démarrage.
FROM getmeili/meilisearch:v1.6@sha256:634e83ffe5bad15239fa26bd04d06bccb84a1f2f06ad8a35135b510711348792
RUN mkdir -p /meili_data && chown -R 10001:10001 /meili_data
# init: true place tini sous le processus 1 du conteneur.
ENV TINI_SUBREAPER=1
USER 10001:10001
