import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { ExternalLink, Globe } from 'lucide-react'
import { usePatronAuth } from '../../contexts/PublicAuthContext'
import { notifier } from '../../lib/dialogue'

interface Resultat {
  titre: string; auteur?: string; url?: string; image?: string; date?: string; genre?: string
  connecteur: string; connecteur_id: number; logo_url?: string
}

/** Résultats des plateformes de ressources raccordées, distingués des collections physiques. */
export default function RessourcesFederees({ requete }: { requete: string }) {
  const { token } = usePatronAuth()
  const q = requete.trim()
  const { data } = useQuery<{ actif: boolean; resultats: Resultat[]; en_echec: string[] }>({
    queryKey: ['ressources-federees', q],
    queryFn: () => axios.get('/api/public/ressources-numeriques/recherche', { params: { q } }).then(r => r.data),
    enabled: q.length >= 2,
    staleTime: 5 * 60 * 1000,
    retry: false,
  })
  if (!data?.actif || (data.resultats.length === 0 && data.en_echec.length === 0)) return null

  // Avec une session de lecteur, le serveur compose l'adresse qui évite une seconde identification.
  async function ouvrir(r: Resultat) {
    const fenetre = window.open('', '_blank')
    if (fenetre) fenetre.opener = null
    try {
      let adresse = r.url ?? ''
      if (token) {
        const reponse = await axios.get(`/api/public/ressources-numeriques/${r.connecteur_id}/acces`, {
          params: { cible: r.url ?? '' }, headers: { Authorization: `Bearer ${token}` },
        })
        adresse = reponse.data.url || adresse
      }
      if (fenetre) fenetre.location.href = adresse
      else window.location.href = adresse
    } catch {
      fenetre?.close()
      notifier("L'accès à cette ressource a échoué.", 'erreur')
    }
  }

  return (
    <section className="mt-8 border-t border-gray-100 pt-6" aria-labelledby="titre-ressources-federees">
      <h2 id="titre-ressources-federees" className="flex items-center gap-2 text-base font-semibold text-gray-900 mb-1">
        <Globe size={16} className="text-primary" aria-hidden /> Dans nos ressources numériques
      </h2>
      <p className="text-xs text-gray-600 mb-3">Ces documents sont consultables en ligne, chez les fournisseurs auxquels la bibliothèque est abonnée.</p>
      {data.en_echec.length > 0 && (
        <p className="text-xs text-gray-600 mb-3">Sans réponse pour le moment : {data.en_echec.join(', ')}.</p>
      )}
      <ul className="divide-y divide-gray-100">
        {data.resultats.map((r, i) => (
          <li key={`${r.connecteur_id}-${i}`} className="py-3 flex items-center gap-3">
            {r.logo_url
              ? <img src={r.logo_url} alt={r.connecteur} className="w-10 h-10 object-contain shrink-0" loading="lazy" />
              : <span className="w-10 h-10 shrink-0 rounded-lg bg-primary/10 flex items-center justify-center"><Globe size={16} className="text-primary" aria-hidden /></span>}
            <div className="min-w-0 flex-1">
              <p className="text-sm font-medium text-gray-900 truncate">{r.titre}</p>
              <p className="text-xs text-gray-600 truncate">{[r.auteur, r.genre, r.date, r.connecteur].filter(Boolean).join(' · ')}</p>
            </div>
            {r.url && (
              <button onClick={() => ouvrir(r)}
                className="shrink-0 inline-flex items-center gap-1.5 text-xs font-medium text-primary border border-primary/30 px-3 py-1.5 rounded-lg hover:bg-primary/5">
                <ExternalLink size={12} aria-hidden /> Accéder
                <span className="sr-only"> à {r.titre} (nouvel onglet)</span>
              </button>
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}
