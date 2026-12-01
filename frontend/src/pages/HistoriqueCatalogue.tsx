/**
 * Interrogation de l'historique du catalogue.
 *
 * Répond à une question courante en catalogage partagé : retrouver toutes les
 * notices qu'une personne a modifiées, sur une période, et voir ce qu'elle y a
 * changé. Les
 * mêmes filtres s'appliquent aux notices bibliographiques et aux autorités.
 *
 * L'écran ne fait que lire : la trace s'écrit au fil des modifications, elle ne
 * se corrige pas depuis l'interface.
 */
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import axios from 'axios'
import { History, Search, User, ExternalLink } from 'lucide-react'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'

interface Ligne {
  id: number
  entite_id: number
  action: string
  champ: string | null
  ancienne_valeur: string | null
  nouvelle_valeur: string | null
  origine: string
  agent_login: string | null
  motif: string | null
  created_at: string
}

interface Intervenant {
  agent_login: string
  interventions: number
  derniere: string
}

const ACTIONS = [
  ['', 'Toutes les actions'],
  ['creation', 'Création'],
  ['modification', 'Modification'],
  ['suppression', 'Suppression'],
  ['restauration', 'Restauration'],
  ['fusion', 'Fusion'],
  ['import', 'Import'],
  ['moissonnage', 'Moissonnage'],
  ['suppression_exemplaire', 'Exemplaire supprimé'],
]

const LIBELLE_ACTION: Record<string, string> = Object.fromEntries(
  ACTIONS.filter(([c]) => c).map(([c, l]) => [c, l]),
)

function dateLisible(valeur: string): string {
  if (!valeur) return ''
  const d = new Date(valeur)
  return isNaN(d.getTime())
    ? valeur
    : d.toLocaleString('fr-FR', { day: '2-digit', month: '2-digit', year: 'numeric',
                                  hour: '2-digit', minute: '2-digit' })
}

export default function HistoriqueCatalogue() {
  const [entite, setEntite] = useState<'notice' | 'autorite'>('notice')
  const [agent, setAgent] = useState('')
  const [action, setAction] = useState('')
  const [champ, setChamp] = useState('')
  const [du, setDu] = useState('')
  const [au, setAu] = useState('')
  const [texte, setTexte] = useState('')
  const [criteres, setCriteres] = useState<Record<string, string>>({})

  const { data: intervenants = [] } = useQuery<Intervenant[]>({
    queryKey: ['historique-intervenants', entite],
    queryFn: () => axios.get('/api/historique/intervenants', { params: { entite } }).then(r => r.data),
  })

  const { data, isFetching } = useQuery<{ total: number; entites: number; lignes: Ligne[] }>({
    queryKey: ['historique-recherche', entite, criteres],
    queryFn: () => axios.get('/api/historique/recherche', {
      params: { entite, ...criteres },
    }).then(r => r.data),
  })

  const lancer = (e: React.FormEvent) => {
    e.preventDefault()
    const c: Record<string, string> = {}
    if (agent) c.agent = agent
    if (action) c.action = action
    if (champ.trim()) c.champ = champ.trim()
    if (du) c.du = `${du} 00:00:00`
    if (au) c.au = `${au} 23:59:59`
    if (texte.trim()) c.texte = texte.trim()
    setCriteres(c)
  }

  const lignes = data?.lignes ?? []
  const { sorted, sort, toggle } = useSort<Ligne>(lignes, 'created_at', 'desc')

  return (
    <div className="p-6 max-w-7xl">
      <div className="flex items-center gap-2 mb-1">
        <History size={18} className="text-primary" aria-hidden="true" />
        <h1 className="text-lg font-semibold text-gray-900">Historique du catalogue</h1>
      </div>
      <p className="text-sm text-gray-500 mb-5">
        Retrouver les interventions sur les notices et les autorités : qui a modifié
        quoi, quand, et quelle valeur a remplacé quelle autre.
      </p>

      <form onSubmit={lancer} className="bg-white border border-gray-100 rounded-xl p-4 mb-5">
        <div className="grid gap-3 md:grid-cols-3 lg:grid-cols-4">
          <div>
            <label htmlFor="h-entite" className="block text-xs text-gray-500 mb-1">Porte sur</label>
            <select id="h-entite" value={entite}
                    onChange={e => setEntite(e.target.value as 'notice' | 'autorite')}
                    className="w-full text-sm border border-gray-200 rounded-lg px-2 py-1.5">
              <option value="notice">Notices bibliographiques</option>
              <option value="autorite">Autorités</option>
            </select>
          </div>
          <div>
            <label htmlFor="h-agent" className="block text-xs text-gray-500 mb-1">Intervenant</label>
            <select id="h-agent" value={agent} onChange={e => setAgent(e.target.value)}
                    className="w-full text-sm border border-gray-200 rounded-lg px-2 py-1.5">
              <option value="">Tous</option>
              {intervenants.map(i => (
                <option key={i.agent_login} value={i.agent_login}>
                  {i.agent_login} ({i.interventions})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="h-action" className="block text-xs text-gray-500 mb-1">Action</label>
            <select id="h-action" value={action} onChange={e => setAction(e.target.value)}
                    className="w-full text-sm border border-gray-200 rounded-lg px-2 py-1.5">
              {ACTIONS.map(([c, l]) => <option key={c} value={c}>{l}</option>)}
            </select>
          </div>
          <div>
            <label htmlFor="h-champ" className="block text-xs text-gray-500 mb-1">
              Champ (ex. 200$a)
            </label>
            <input id="h-champ" value={champ} onChange={e => setChamp(e.target.value)}
                   placeholder="200$a"
                   className="w-full text-sm border border-gray-200 rounded-lg px-2 py-1.5 font-mono" />
          </div>
          <div>
            <label htmlFor="h-du" className="block text-xs text-gray-500 mb-1">Du</label>
            <input id="h-du" type="date" value={du} onChange={e => setDu(e.target.value)}
                   className="w-full text-sm border border-gray-200 rounded-lg px-2 py-1.5" />
          </div>
          <div>
            <label htmlFor="h-au" className="block text-xs text-gray-500 mb-1">Au</label>
            <input id="h-au" type="date" value={au} onChange={e => setAu(e.target.value)}
                   className="w-full text-sm border border-gray-200 rounded-lg px-2 py-1.5" />
          </div>
          <div className="lg:col-span-2">
            <label htmlFor="h-texte" className="block text-xs text-gray-500 mb-1">
              Valeur contenue (avant ou après)
            </label>
            <input id="h-texte" value={texte} onChange={e => setTexte(e.target.value)}
                   placeholder="un mot de la valeur modifiée"
                   className="w-full text-sm border border-gray-200 rounded-lg px-2 py-1.5" />
          </div>
        </div>
        <div className="mt-3 flex items-center gap-3">
          <button type="submit"
                  className="inline-flex items-center gap-1.5 bg-primary text-white text-sm font-medium px-4 py-1.5 rounded-lg hover:bg-primary/90">
            <Search size={14} aria-hidden="true" /> Rechercher
          </button>
          {data && (
            <span className="text-xs text-gray-500">
              {data.total} intervention{data.total > 1 ? 's' : ''} sur {data.entites}{' '}
              {entite === 'notice' ? 'notice(s)' : 'autorité(s)'}
              {isFetching && ' : recherche en cours…'}
            </span>
          )}
        </div>
      </form>

      <div className="bg-white border border-gray-100 rounded-xl overflow-x-auto">
        <table className="w-full text-xs">
          <caption className="sr-only">Interventions correspondant aux critères</caption>
          <thead>
            <tr className="text-left text-gray-500 border-b border-gray-200">
              <SortHeader label="Date" sortKey="created_at" sort={sort} onSort={toggle} className="py-2 px-3 font-medium" />
              <SortHeader label="Intervenant" sortKey="agent_login" sort={sort} onSort={toggle} className="py-2 px-3 font-medium" />
              <SortHeader label={entite === 'notice' ? 'Notice' : 'Autorité'} sortKey="entite_id" sort={sort} onSort={toggle} className="py-2 px-3 font-medium" />
              <SortHeader label="Action" sortKey="action" sort={sort} onSort={toggle} className="py-2 px-3 font-medium" />
              <SortHeader label="Champ" sortKey="champ" sort={sort} onSort={toggle} className="py-2 px-3 font-medium" />
              <SortHeader label="Avant" sortKey="ancienne_valeur" sort={sort} onSort={toggle} className="py-2 px-3 font-medium" />
              <SortHeader label="Après" sortKey="nouvelle_valeur" sort={sort} onSort={toggle} className="py-2 px-3 font-medium" />
            </tr>
          </thead>
          <tbody>
            {lignes.length === 0 && (
              <tr><td colSpan={7} className="py-6 px-3 text-center text-gray-400">
                Aucune intervention pour ces critères.
              </td></tr>
            )}
            {sorted.map(l => (
              <tr key={l.id} className="border-b border-gray-50 align-top">
                <td className="py-2 px-3 whitespace-nowrap text-gray-600">{dateLisible(l.created_at)}</td>
                <td className="py-2 px-3 whitespace-nowrap text-gray-700">
                  {l.agent_login
                    ? <span className="inline-flex items-center gap-1"><User size={12} aria-hidden="true" />{l.agent_login}</span>
                    : <span className="text-gray-400">Automate</span>}
                </td>
                <td className="py-2 px-3 whitespace-nowrap">
                  <Link to={entite === 'notice' ? `/notices/${l.entite_id}` : `/autorites/${l.entite_id}`}
                        className="inline-flex items-center gap-1 text-primary hover:underline">
                    #{l.entite_id} <ExternalLink size={11} aria-hidden="true" />
                  </Link>
                </td>
                <td className="py-2 px-3 whitespace-nowrap text-gray-700">
                  {LIBELLE_ACTION[l.action] ?? l.action}
                </td>
                <td className="py-2 px-3 font-mono text-gray-700">{l.champ ?? ''}</td>
                <td className="py-2 px-3 text-gray-500 max-w-[14rem] break-words">
                  {l.ancienne_valeur || <span className="text-gray-300">vide</span>}
                </td>
                <td className="py-2 px-3 text-gray-800 max-w-[14rem] break-words">
                  {l.nouvelle_valeur || <span className="text-gray-300">vide</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
