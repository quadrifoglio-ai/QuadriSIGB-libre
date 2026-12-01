FROM node:22-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci --legacy-peer-deps
COPY . .
RUN npm run build

FROM nginx:alpine@sha256:5616878291a2eed594aee8db4dade5878cf7edcb475e59193904b198d9b830de
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
# Sans root : ni directive user, ni fichier de processus hors de /tmp. Docker autorise par
# défaut l'écoute sur le port 80 sans capacité, à tout compte du conteneur.
RUN sed -i '/^user /d;/^pid /d' /etc/nginx/nginx.conf
USER 10001:10001
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=5s --retries=3 --start-period=20s \
  CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1/index.html"]
CMD ["nginx", "-g", "pid /tmp/nginx.pid; daemon off;"]
