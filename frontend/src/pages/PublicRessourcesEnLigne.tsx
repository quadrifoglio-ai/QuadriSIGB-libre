import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import axios from 'axios'
import { clsx } from 'clsx'
import { ExternalLink, Search } from 'lucide-react'

// Page publique des ressources en ligne : liste alphabétique et liste thématique.
//
// Elle ne montre que l'accessible. Un bouquet non actif, échu, ou dont le titre
// n'est pas dans la sélection n'apparaît pas : le calcul est fait côté serveur par
// le résolveur, cette page ne fait que l'afficher.
//
// Module « Ressources électroniques » éteint : la route répond 404, la page
// affiche un message neutre au lieu d'une erreur technique.

const LETTRES = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'.split('')
const PAR_PAGE = 100

interface Ressource {
  id: number
  publication_title: string
  publisher_name?: string
  depuis?: string
  jusqu_a?: string
  nb_bouquets: number
  notice_id?: number
}

export default function PublicRessourcesEnLigne() {
  const [lettre, setLettre] = useState<string>('')
  const [recherche, setRecherche] = useState('')
  const [discipline, setDiscipline] = useState('')
  const [page, setPage] = useState(1)

  const { data: disciplines = [] } = useQuery<{ discipline: string; nb_bouquets: number }[]>({
    queryKey: ['public-re-disciplines'],
    queryFn: () => axios.get('/api/public/re/disciplines').then(r => r.data),
    retry: false,
  })

  const params = { lettre: lettre || undefined, recherche: recherche || undefined,
                   discipline: discipline || undefined, page, par_page: PAR_PAGE }
  const { data, isLoading, isError } = useQuery<any>({
    queryKey: ['public-re-ressources', params],
    queryFn: () => axios.get('/api/public/re/ressources', { params }).then(r => r.data),
    retry: false,
  })

  const ressources: Ressource[] = data?.ressources ?? []
  const total = data?.total ?? 0
  const pages = Math.max(1, Math.ceil(total / PAR_PAGE))

  const reinitialiser = (maj: () => void) => { maj(); setPage(1) }

  if (isError) {
    return (
      <div className="max-w-5xl mx-auto px-4 py-10">
        <h1 className="text-2xl font-bold text-gray-900 mb-2">Ressources en ligne</h1>
        <p className="text-sm text-gray-500">
          Cette rubrique n'est pas disponible actuellement.
        </p>
      </div>
    )
  }

  return (
    <div className="max-w-5xl mx-auto px-4 py-10">
      <h1 className="text-2xl font-bold text-gray-900 mb-1">Ressources en ligne</h1>
      <p className="text-sm text-gray-600 mb-6">
        Revues et livres numériques auxquels la bibliothèque donne accès. La période indiquée
        est celle sur laquelle vous pouvez compter.
      </p>

      <div className="flex flex-wrap items-center gap-2 mb-4">
        <div className="relative">
          <Search size={15} className="absolute left-3 top-2.5 text-gray-400" />
          <input value={recherche}
            onChange={e => reinitialiser(() => setRecherche(e.target.value))}
            placeholder="Titre ou éditeur" aria-label="Rechercher une ressource"
            className="pl-9 pr-3 py-2 text-sm border border-gray-200 rounded-xl w-72" />
        </div>
        {disciplines.length > 0 && (
          <select value={discipline}
            onChange={e => reinitialiser(() => setDiscipline(e.target.value))}
            aria-label="Filtrer par discipline"
            className="px-3 py-2 text-sm border border-gray-200 rounded-xl">
            <option value="">Toutes les disciplines</option>
            {disciplines.map(d => (
              <option key={d.discipline} value={d.discipline}>{d.discipline}</option>
            ))}
          </select>
        )}
      </div>

      <div className="flex flex-wrap gap-1 mb-6">
        <button onClick={() => reinitialiser(() => setLettre(''))}
          className={clsx('px-2.5 py-1 text-sm font-medium rounded-lg',
            lettre === '' ? 'bg-primary text-white' : 'text-gray-600 hover:bg-gray-100')}>
          Toutes
        </button>
        {LETTRES.map(l => (
          <button key={l} onClick={() => reinitialiser(() => setLettre(l))}
            aria-label={`Ressources commençant par ${l}`}
            className={clsx('w-8 py-1 text-sm font-medium rounded-lg',
              lettre === l ? 'bg-primary text-white' : 'text-gray-600 hover:bg-gray-100')}>
            {l}
          </button>
        ))}
      </div>

      {isLoading && <p className="text-sm text-gray-400">Chargement…</p>}

      {!isLoading && ressources.length === 0 && (
        <p className="text-sm text-gray-500">
          Aucune ressource ne correspond à cette recherche.
        </p>
      )}

      <ul className="divide-y divide-gray-100 rounded-xl border border-gray-200 bg-white overflow-hidden">
        {ressources.map(r => (
          <li key={r.id} className="px-4 py-3 hover:bg-gray-50/60">
            <div className="flex flex-wrap items-baseline gap-2">
              {r.notice_id ? (
                <Link to={`/catalogue/${r.notice_id}`}
                  className="text-sm font-medium text-gray-900 hover:text-primary">
                  {r.publication_title}
                </Link>
              ) : (
                <span className="text-sm font-medium text-gray-900">{r.publication_title}</span>
              )}
              {r.nb_bouquets > 1 && (
                <span className="text-xs text-gray-400">{r.nb_bouquets} accès</span>
              )}
            </div>
            <p className="text-xs text-gray-500 mt-0.5">
              {r.publisher_name}
              {(r.depuis || r.jusqu_a) && (
                <>
                  {r.publisher_name && ' · '}
                  {r.depuis ? `depuis ${r.depuis}` : ''}
                  {r.jusqu_a ? ` jusqu'à ${r.jusqu_a}` : r.depuis ? ', en cours' : ''}
                </>
              )}
            </p>
          </li>
        ))}
      </ul>

      {total > 0 && (
        <div className="flex items-center justify-between mt-4 text-sm text-gray-500">
          <span>
            {total} ressource{total > 1 ? 's' : ''} accessible{total > 1 ? 's' : ''}
          </span>
          {pages > 1 && (
            <div className="flex items-center gap-2">
              <button disabled={page <= 1} onClick={() => setPage(p => p - 1)}
                className="px-3 py-1.5 border border-gray-200 rounded-lg disabled:opacity-40">
                Précédent
              </button>
              <span>page {page} sur {pages}</span>
              <button disabled={page >= pages} onClick={() => setPage(p => p + 1)}
                className="px-3 py-1.5 border border-gray-200 rounded-lg disabled:opacity-40">
                Suivant
              </button>
            </div>
          )}
        </div>
      )}

      <p className="mt-8 text-xs text-gray-400 flex items-start gap-1.5">
        <ExternalLink size={13} className="mt-0.5 shrink-0" />
        <span>
          L'accès au texte intégral se fait depuis la notice de la revue ou du livre.
          Depuis l'extérieur de l'établissement, une authentification peut être demandée.
        </span>
      </p>
    </div>
  )
}
