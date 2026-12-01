import { useState, useRef, useEffect } from 'react'
import axios from 'axios'
import { clsx } from 'clsx'
import { Link, Pencil, X } from 'lucide-react'
import { notifier, saisir } from '../lib/dialogue'
import { messageErreur } from '../lib/acquisitions'
import { TypeAutorite, TYPES_AUTORITE } from '../lib/unimarc_autorites'

interface AutoriteHit {
  id: number
  type_autorite: TypeAutorite
  forme_retenue: string
  idref?: string
}

interface Props {
  /** Zone biblio id (zones.id) pour créer/supprimer le lien */
  zoneId?: number
  /** Types d'autorités autorisés pour cette zone (ex: ['NP'] pour 700$a) */
  types: TypeAutorite[]
  /** Autorité actuellement liée (si déjà renseignée) */
  linked?: AutoriteHit | null
  /** Callback quand un lien est créé ou supprimé */
  onChange?: (autorite: AutoriteHit | null) => void
  /** Valeur texte de la sous-zone (pour pré-remplir la recherche) */
  initialQ?: string
}

// Zone de vedette de chaque type d'autorité en UNIMARC autorités.
const ZONE_VEDETTE: Record<string, string> = { NP: '200', NCA: '210', NG: '215', NF: '220', TU: '230', SC: '250', SF: '280' }

const TYPE_COLORS: Record<string, string> = {
  NP: 'bg-blue-100 text-blue-700', NCA: 'bg-purple-100 text-purple-700',
  NG: 'bg-green-100 text-green-700', NF: 'bg-cyan-100 text-cyan-700',
  TU: 'bg-orange-100 text-orange-700', VM: 'bg-yellow-100 text-yellow-700',
  SF: 'bg-gray-100 text-gray-600', SC: 'bg-red-100 text-red-700',
}

export default function AutoriteAutocomplete({ zoneId, types, linked, onChange, initialQ = '' }: Props) {
  const [q, setQ] = useState(initialQ)
  const [results, setResults] = useState<AutoriteHit[]>([])
  const [open, setOpen] = useState(false)
  const [loading, setLoading] = useState(false)
  const [creation, setCreation] = useState(false)
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [])

  useEffect(() => {
    if (!q.trim() || q.length < 2) { setResults([]); return }
    const t = setTimeout(async () => {
      setLoading(true)
      try {
        const r = await axios.get('/api/autorites/autocomplete', {
          params: { q, type_autorite: types.join(','), limit: 8 }
        }).then(r => r.data)
        setResults(r)
        setOpen(true)
      } finally {
        setLoading(false)
      }
    }, 250)
    return () => clearTimeout(t)
  }, [q, types.join(',')])

  async function select(a: AutoriteHit) {
    setOpen(false)
    setQ(a.forme_retenue)
    if (zoneId) {
      await axios.post(`/api/autorites/${a.id}/link`, null, { params: { zone_id: zoneId } })
    }
    onChange?.(a)
  }

  async function creer() {
    // L'autorité se crée sans quitter la notice : forme retenue saisie, zone de vedette du type choisi.
    const type = types[0]
    const texte = q.trim()
    const virgule = texte.indexOf(',')
    const sous_zones = (type === 'NP' && virgule > 0)
      ? [{ code: 'a', valeur: texte.slice(0, virgule).trim(), position: 0 }, { code: 'b', valeur: texte.slice(virgule + 1).trim(), position: 1 }]
      : [{ code: 'a', valeur: texte, position: 0 }]
    setCreation(true)
    try {
      const a = await axios.post('/api/autorites', {
        type_autorite: type, statut: 'provisoire',
        zones: [{ code: ZONE_VEDETTE[type] ?? '200', ind1: ' ', ind2: ' ', position: 0, sous_zones }],
      }).then(r => r.data)
      await select({ id: a.id, type_autorite: type, forme_retenue: a.forme_retenue ?? texte })
      notifier('Autorité créée au statut provisoire.', 'succes')
    } catch (e) { notifier(messageErreur(e), 'erreur') } finally { setCreation(false) }
  }

  async function renommer(a: AutoriteHit) {
    const forme = await saisir('Modifier la forme retenue de cette autorité', a.forme_retenue)
    if (forme === null || !forme.trim() || forme.trim() === a.forme_retenue) return
    try {
      const fiche = await axios.get(`/api/autorites/${a.id}`).then(r => r.data)
      const zone = ZONE_VEDETTE[a.type_autorite] ?? '200'
      const zones = (fiche.zones ?? []).map((z: any) => z.code !== zone ? z : {
        ...z, sous_zones: (z.sous_zones ?? []).map((s: any) => s.code === 'a' ? { ...s, valeur: forme.trim() } : s),
      })
      const r = await axios.put(`/api/autorites/${a.id}`, { ...fiche, zones }).then(x => x.data)
      onChange?.({ ...a, forme_retenue: r?.forme_retenue ?? forme.trim() })
    } catch (e) { notifier(messageErreur(e), 'erreur') }
  }

  async function unlink() {
    if (zoneId) {
      await axios.delete(`/api/autorites/link/${zoneId}`)
    }
    setQ('')
    onChange?.(null)
  }

  if (linked) {
    return (
      <div className="flex items-center gap-1.5 mt-1">
        <span className={clsx('text-xs font-mono font-bold px-1.5 py-0.5 rounded', TYPE_COLORS[linked.type_autorite] ?? 'bg-gray-100 text-gray-600')}>
          {linked.type_autorite}
        </span>
        <span className="text-xs text-gray-600 font-medium">{linked.forme_retenue}</span>
        {linked.idref && (
          <a href={`https://www.idref.fr/${linked.idref}`} target="_blank" rel="noreferrer"
            className="text-xs text-blue-500 hover:underline flex items-center gap-0.5">
            <Link size={10} /> IdRef
          </a>
        )}
        <button onClick={() => renommer(linked)} aria-label={`Modifier ${linked.forme_retenue}`} title="Modifier cette autorité" className="text-gray-300 hover:text-primary ml-auto">
          <Pencil size={12} />
        </button>
        <button onClick={unlink} aria-label={`Délier ${linked.forme_retenue}`} className="text-gray-300 hover:text-red-400 transition-colors">
          <X size={12} />
        </button>
      </div>
    )
  }

  return (
    <div ref={ref} className="relative mt-1">
      <input
        value={q}
        onChange={e => setQ(e.target.value)}
        onFocus={() => q.length >= 2 && results.length > 0 && setOpen(true)}
        placeholder={`Lier autorité (${types.join('/')})`}
        className="w-full px-2 py-1 border border-dashed border-primary/40 rounded text-xs text-gray-500 focus:outline-none focus:border-primary focus:ring-1 focus:ring-primary/20 placeholder:text-gray-300"
      />
      {loading && <span className="absolute right-2 top-1/2 -translate-y-1/2 text-xs text-gray-300">…</span>}
      {q.trim().length >= 2 && !loading && !results.some(r => r.forme_retenue.toLocaleLowerCase('fr') === q.trim().toLocaleLowerCase('fr')) && (
        <button type="button" onClick={creer} disabled={creation} className="mt-1 text-xs text-primary hover:underline disabled:opacity-50">
          Créer l'autorité « {q.trim()} »{types.length > 1 ? ` (${TYPES_AUTORITE[types[0]] ?? types[0]})` : ''}
        </button>
      )}
      {open && results.length > 0 && (
        <div className="absolute z-50 top-full left-0 right-0 mt-1 bg-white border border-gray-200 rounded-xl shadow-xl overflow-hidden max-h-60 overflow-y-auto">
          {results.map(a => (
            <button key={a.id} onClick={() => select(a)}
              className="w-full text-left px-3 py-2 text-sm hover:bg-gray-50 flex items-center gap-2 border-b border-gray-50 last:border-0">
              <span className={clsx('text-xs font-mono font-bold px-1.5 py-0.5 rounded shrink-0', TYPE_COLORS[a.type_autorite] ?? 'bg-gray-100 text-gray-600')}>
                {a.type_autorite}
              </span>
              <span className="text-gray-700 truncate">{a.forme_retenue}</span>
              {a.idref && <span className="text-xs text-gray-300 shrink-0 ml-auto">IdRef</span>}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
