import { useState } from 'react'
import axios from 'axios'
import { Archive, Search, ExternalLink, ChevronRight } from 'lucide-react'

/**
 * Portail patrimonial : recherche et affichage des fonds décrits en EAD
 * importés. Gardé côté API par `ead_public_actif` :
 * si le module est désactivé, les requêtes renvoient 404 et la page l'indique.
 */
interface Hit {
  id: number
  fonds_id: number
  niveau: string
  unitid: string | null
  unittitle: string
  unitdate: string | null
  dao_href: string | null
  fonds_titre: string
}
interface Composant {
  id: number
  parent_id: number | null
  niveau: string
  unitid: string | null
  unittitle: string
  unitdate: string | null
  physdesc: string | null
  scopecontent: string | null
  dao_href: string | null
}

export default function PublicPatrimoine() {
  const [q, setQ] = useState('')
  const [hits, setHits] = useState<Hit[] | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [fonds, setFonds] = useState<{ titre: string; composants: Composant[] } | null>(null)

  const chercher = async (e: React.FormEvent) => {
    e.preventDefault()
    if (q.trim().length < 2) return
    setLoading(true); setError(null); setFonds(null)
    try {
      const r = await axios.get(`/api/ead/public/recherche?q=${encodeURIComponent(q.trim())}`)
      setHits(r.data.items)
    } catch (err: any) {
      setError(err.response?.status === 404 ? 'Le fonds patrimonial n\'est pas disponible.' : 'Erreur de recherche.')
      setHits(null)
    } finally { setLoading(false) }
  }

  const ouvrirFonds = async (fid: number) => {
    setLoading(true); setError(null)
    try {
      const r = await axios.get(`/api/ead/public/fonds/${fid}`)
      setFonds({ titre: r.data.fonds.titre, composants: r.data.composants })
    } catch { setError('Impossible d\'ouvrir cet instrument de recherche.') }
    finally { setLoading(false) }
  }

  // Indentation hiérarchique : profondeur = nb d'ancêtres via parent_id.
  const profondeur = (c: Composant, all: Composant[]): number => {
    let d = 0, cur = c
    const byId = new Map(all.map(x => [x.id, x]))
    while (cur.parent_id != null) { const p = byId.get(cur.parent_id); if (!p) break; cur = p; d++ }
    return d
  }

  return (
    <div className="max-w-4xl mx-auto px-4 py-8">
      <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2 mb-2">
        <Archive size={24} className="text-primary" /> Fonds patrimoniaux
      </h1>
      <p className="text-sm text-gray-500 mb-6">
        Explorez les fonds d'archives et collections patrimoniales décrits selon la norme EAD.
      </p>

      <form onSubmit={chercher} className="flex gap-2 mb-6">
        <div className="relative flex-1">
          <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
          <input value={q} onChange={e => setQ(e.target.value)}
            placeholder="Rechercher dans les fonds patrimoniaux…"
            className="w-full pl-9 pr-3 py-2.5 rounded-xl border border-gray-200 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary" />
        </div>
        <button type="submit" disabled={loading || q.trim().length < 2}
          className="px-5 py-2.5 bg-primary text-white rounded-xl text-sm font-medium hover:bg-primary/90 disabled:opacity-50">
          Rechercher
        </button>
      </form>

      {error && <div className="p-3 bg-amber-50 border border-amber-100 rounded-xl text-sm text-amber-800 mb-4">{error}</div>}
      {loading && <p className="text-sm text-gray-400">Chargement…</p>}

      {fonds && (
        <div className="border border-gray-200 rounded-xl bg-white p-4 mb-6">
          <button onClick={() => setFonds(null)} className="text-xs text-gray-400 hover:text-gray-700 mb-3">← Retour aux résultats</button>
          <h2 className="text-lg font-semibold text-gray-900 mb-3">{fonds.titre}</h2>
          <ul className="space-y-1">
            {fonds.composants.map(c => (
              <li key={c.id} style={{ marginLeft: profondeur(c, fonds.composants) * 18 }}
                className="text-sm border-l-2 border-gray-100 pl-3 py-1">
                <div className="flex items-start gap-1.5">
                  {profondeur(c, fonds.composants) > 0 && <ChevronRight size={13} className="text-gray-300 mt-0.5 shrink-0" />}
                  <div>
                    <span className="font-medium text-gray-800">{c.unittitle}</span>
                    {c.unitdate && <span className="text-gray-400"> · {c.unitdate}</span>}
                    {c.unitid && <span className="text-xs text-gray-400"> [{c.unitid}]</span>}
                    {c.scopecontent && <div className="text-xs text-gray-500 mt-0.5">{c.scopecontent}</div>}
                    {c.dao_href && (
                      <a href={c.dao_href} target="_blank" rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 text-xs text-primary hover:underline mt-0.5">
                        <ExternalLink size={11} /> Document numérisé
                      </a>
                    )}
                  </div>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}

      {!fonds && hits && (
        hits.length === 0 ? (
          <p className="text-sm text-gray-400">Aucun résultat.</p>
        ) : (
          <div className="space-y-2">
            <p className="text-xs text-gray-400">{hits.length} résultat(s)</p>
            {hits.map(h => (
              <button key={h.id} onClick={() => ouvrirFonds(h.fonds_id)}
                className="w-full text-left border border-gray-200 rounded-xl px-4 py-3 bg-white hover:border-primary/40 transition-colors">
                <div className="text-sm font-medium text-gray-800">{h.unittitle}
                  {h.unitdate && <span className="text-gray-400 font-normal"> · {h.unitdate}</span>}
                </div>
                <div className="text-xs text-gray-400 mt-0.5">
                  {h.niveau} · {h.fonds_titre}{h.unitid && <> · {h.unitid}</>}
                </div>
              </button>
            ))}
          </div>
        )
      )}
    </div>
  )
}
