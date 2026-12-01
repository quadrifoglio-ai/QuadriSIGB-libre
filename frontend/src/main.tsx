// Police servie avec l'application : les quatre graisses employées par l'interface
// sont installées en paquet, ce qui supprime toute requête vers un domaine tiers.
import '@fontsource/inter/400.css'
import '@fontsource/inter/500.css'
import '@fontsource/inter/600.css'
import '@fontsource/inter/700.css'
import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import App from './App'
import { AuthProvider } from './contexts/AuthContext'
import { SiteProvider } from './contexts/SiteContext'
import { OfflineProvider } from './contexts/OfflineContext'
import PwaUpdateBanner from './components/PwaUpdateBanner'
import PreprodBanner from './components/PreprodBanner'
import './index.css'
import './lib/erreurs'
import { installerRechargementApresMiseEnLigne } from './lib/rechargement_version'

// Une mise en ligne remplace les morceaux des pages : l'onglet resté ouvert se recharge au lieu de rester blanc.
installerRechargementApresMiseEnLigne(window)

const queryClient = new QueryClient()

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AuthProvider>
          <SiteProvider>
            <OfflineProvider>
              <PreprodBanner />
              <App />
              <PwaUpdateBanner />
            </OfflineProvider>
          </SiteProvider>
        </AuthProvider>
      </BrowserRouter>
    </QueryClientProvider>
  </React.StrictMode>
)
