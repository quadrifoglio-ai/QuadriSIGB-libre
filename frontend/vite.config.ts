import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { VitePWA } from 'vite-plugin-pwa'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

// La version affichée dans l'application vient du manifeste du paquet : une seule
// source, que la publication d'une nouvelle version suffit à mettre à jour.
const { version } = JSON.parse(
  readFileSync(fileURLToPath(new URL('./package.json', import.meta.url)), 'utf-8'),
)

export default defineConfig({
  define: {
    __APP_VERSION__: JSON.stringify(version),
  },
  plugins: [
    react(),
    VitePWA({
      registerType: 'autoUpdate',
      manifest: {
        name: 'Ma bibliothèque',
        short_name: 'Bibliothèque',
        description: 'Catalogue et compte lecteur',
        theme_color: '#0F2A3D',
        background_color: '#F0F6FB',
        display: 'standalone',
        start_url: '/',
        scope: '/',
        icons: [
          { src: '/pwa-192x192.png', sizes: '192x192', type: 'image/png' },
          { src: '/pwa-512x512.png', sizes: '512x512', type: 'image/png' },
          { src: '/pwa-512x512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
      },
      workbox: {
        maximumFileSizeToCacheInBytes: 4 * 1024 * 1024,
        // Faible débit : la première visite ne précharge que le socle (page, feuille de style,
        // point d'entrée, icônes). Chaque autre morceau entre au cache à son premier usage,
        // par la règle « assets » ci-dessous, et reste ensuite disponible hors connexion.
        globPatterns: ['index.html', 'assets/index-*.{js,css}', '*.{ico,png,svg,webmanifest}'],
        // Anti page blanche après déploiement : on purge les anciens précaches
        // et le nouveau service worker prend la main immédiatement (pas d'index périmé).
        cleanupOutdatedCaches: true,
        skipWaiting: true,
        clientsClaim: true,
        navigateFallback: '/index.html',
        // Réception des notifications : le gestionnaire est servi à part, sans toucher à la stratégie de cache.
        importScripts: ['/sw-push.js'],
        navigateFallbackDenylist: [/^\/api\//, /^\/uploads\//],
        runtimeCaching: [
          {
            // Morceaux de l'application : noms à empreinte, donc immuables.
            urlPattern: ({ url }) => url.pathname.startsWith('/assets/'),
            handler: 'CacheFirst',
            options: { cacheName: 'morceaux-application', expiration: { maxEntries: 600, maxAgeSeconds: 90 * 24 * 60 * 60 } },
          },
          {
            // Consultation sans connexion : l'agenda et ce qu'il faut pour l'afficher restent
            // lisibles après une première visite. Le catalogue et le compte demandent le réseau.
            urlPattern: ({ url }) => /^\/api\/public\/(agenda(\/|$)|params$|nav$|sites$|reseau$|application\/modules$)/.test(url.pathname)
              && !url.pathname.endsWith('.ics'),
            handler: 'NetworkFirst',
            method: 'GET',
            options: { cacheName: 'agenda-hors-ligne', networkTimeoutSeconds: 4,
                       expiration: { maxEntries: 80, maxAgeSeconds: 14 * 24 * 60 * 60 } },
          },
          {
            urlPattern: ({ url }) => url.pathname.startsWith('/uploads/agenda/'),
            handler: 'CacheFirst',
            options: { cacheName: 'agenda-images', expiration: { maxEntries: 60, maxAgeSeconds: 30 * 24 * 60 * 60 } },
          },
          {
            // Le document HTML en NetworkFirst : tant qu'on est en ligne, on sert
            // toujours l'index frais (donc les bons hash de bundles) ; repli cache hors ligne.
            urlPattern: ({ request }) => request.mode === 'navigate',
            handler: 'NetworkFirst',
            options: { cacheName: 'html-pages', networkTimeoutSeconds: 3, expiration: { maxEntries: 20 } },
          },
          {
            urlPattern: /^https:\/\/fonts\.(?:googleapis|gstatic)\.com\/.*/i,
            handler: 'CacheFirst',
            options: { cacheName: 'google-fonts', expiration: { maxEntries: 10, maxAgeSeconds: 365 * 24 * 60 * 60 } },
          },
        ],
      },
    }),
  ],
  resolve: {
    alias: { "@": "/app/src" },
  },
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://quadrisigb-api:8000',
        changeOrigin: true,
      },
    },
  },
})
