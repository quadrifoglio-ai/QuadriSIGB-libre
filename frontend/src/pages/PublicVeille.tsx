import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Search, Calendar, MapPin, Folder, Loader2, ChevronRight, X, Mail, CreditCard } from 'lucide-react'
import { api } from '../lib/api'
import RegionMapFr, { REGIONS_FR } from '../components/RegionMapFr'

interface Dossier {
  id: number
  code: string
  nom: string
  description?: string
  couleur?: string
  ordre: number
  nb_actualites?: number
}

interface Actualite {
  id: number
  titre: string
  resume?: string
  date_publication: string
  region_code?: string
  dossier_id?: number
  dossier_nom?: string
  dossier_code?: string
  sous_thematique_nom?: string
  image_url?: string
  public_freemium: boolean
}

export default function PublicVeille() {
  const [params, setParams] = useSearchParams()
  const dossierFilter = params.get('dossier') ? parseInt(params.get('dossier') as string) : null
  const region = params.get('region') || ''
  const q = params.get('q') || ''

  const [dossiers, setDossiers] = useState<Dossier[]>([])
  const [items, setItems] = useState<Actualite[]>([])
  const [regionCounts, setRegionCounts] = useState<Record<string, number>>({})
  const [loadingItems, setLoadingItems] = useState(true)
  const [searchTerm, setSearchTerm] = useState(q)

  useEffect(() => {
    api.get<Dossier[]>('/public/veille/dossiers').then(r => setDossiers(r.data))
  }, [])

  useEffect(() => {
    const qs = new URLSearchParams()
    if (dossierFilter) qs.set('dossier_id', String(dossierFilter))
    api.get<Record<string, number>>(`/public/veille/regions/counts?${qs.toString()}`)
      .then(r => setRegionCounts(r.data))
  }, [dossierFilter])

  useEffect(() => {
    setLoadingItems(true)
    const qs = new URLSearchParams()
    if (dossierFilter) qs.set('dossier_id', String(dossierFilter))
    if (region) qs.set('region_code', region)
    qs.set('limit', '20')
    // Si l'utilisateur a saisi une recherche : Meilisearch (full-text tolérant
    // aux fautes, classement par pertinence). Sinon : endpoint SQL classique
    // pour le listing par date décroissante.
    if (q) {
      qs.set('q', q)
      api.get<{ hits: Actualite[] }>(`/public/veille/recherche?${qs.toString()}`)
        .then(r => setItems(r.data.hits || []))
        .finally(() => setLoadingItems(false))
    } else {
      api.get<Actualite[]>(`/public/veille/actualites?${qs.toString()}`)
        .then(r => setItems(r.data))
        .finally(() => setLoadingItems(false))
    }
  }, [dossierFilter, region, q])

  const submitSearch = (e: React.FormEvent) => {
    e.preventDefault()
    const next = new URLSearchParams(params)
    if (searchTerm) next.set('q', searchTerm); else next.delete('q')
    setParams(next)
  }

  const setRegion = (code: string | null) => {
    const next = new URLSearchParams(params)
    if (code) next.set('region', code); else next.delete('region')
    setParams(next)
  }

  const setDossier = (id: number | null) => {
    const next = new URLSearchParams(params)
    if (id) next.set('dossier', String(id)); else next.delete('dossier')
    setParams(next)
  }

  const dossierActif = dossierFilter ? dossiers.find(d => d.id === dossierFilter) : null
  const regionActiveNom = region && (REGIONS_FR as any)[region]?.nom

  return (
    <div className="min-h-screen bg-gray-50">
      <header className="bg-white border-b border-gray-200">
        <div className="max-w-6xl mx-auto px-4 py-6">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h1 className="text-2xl font-bold text-gray-900">Veille documentaire</h1>
              <p className="text-sm text-gray-500 mt-1">Actualités, études, ressources thématiques régionalisées.</p>
            </div>
            <div className="flex flex-wrap gap-2">
              <Link
                to="/veille/tarifs"
                className="inline-flex items-center gap-2 px-4 py-2 bg-primary text-white text-sm font-medium rounded-lg hover:bg-primary/90"
              >
                <CreditCard size={14} /> S'abonner
              </Link>
              <Link
                to="/veille/abonnement"
                className="inline-flex items-center gap-2 px-4 py-2 border border-primary text-primary text-sm font-medium rounded-lg hover:bg-primary/5"
              >
                <Mail size={14} /> Recevoir les alertes
              </Link>
            </div>
          </div>
          <form onSubmit={submitSearch} className="mt-4 max-w-md flex">
            <div className="relative flex-1">
              <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
              <input
                value={searchTerm}
                onChange={e => setSearchTerm(e.target.value)}
                placeholder="Rechercher dans les actualités…"
                className="w-full pl-10 pr-3 py-2 text-sm border border-gray-200 rounded-l-lg focus:outline-none focus:border-primary"
              />
            </div>
            <button type="submit" className="px-4 py-2 bg-primary text-white text-sm font-medium rounded-r-lg hover:bg-primary/90">Rechercher</button>
          </form>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-4 py-6 space-y-8">
        {(dossierActif || regionActiveNom || q) && (
          <div className="flex flex-wrap gap-2 items-center text-sm">
            <span className="text-gray-500">Filtres :</span>
            {dossierActif && <FilterChip label={`Dossier : ${dossierActif.nom}`} onClear={() => setDossier(null)} />}
            {regionActiveNom && <FilterChip label={`Région : ${regionActiveNom}`} onClear={() => setRegion(null)} />}
            {q && <FilterChip label={`Recherche : "${q}"`} onClear={() => { setSearchTerm(''); const next = new URLSearchParams(params); next.delete('q'); setParams(next) }} />}
          </div>
        )}

        <section className="grid grid-cols-1 md:grid-cols-2 gap-6 items-start">
          <div className="bg-white rounded-xl border border-gray-200 p-5">
            <h2 className="text-base font-semibold text-gray-900 mb-1">Par région</h2>
            <p className="text-xs text-gray-500 mb-3">Cliquer une région pour filtrer les actualités la concernant.</p>
            <RegionMapFr selected={region || null} counts={regionCounts} onSelect={setRegion} />
          </div>

          <div>
            <h2 className="text-base font-semibold text-gray-900 mb-3">Dossiers thématiques</h2>
            <div className="grid grid-cols-2 gap-3">
              {dossiers.map(d => {
                const active = dossierFilter === d.id
                return (
                  <button
                    key={d.id}
                    onClick={() => setDossier(active ? null : d.id)}
                    className={`text-left bg-white rounded-xl border p-4 transition ${active ? 'border-primary ring-2 ring-primary/20' : 'border-gray-200 hover:border-primary/50'}`}
                  >
                    <div className="flex items-start gap-2">
                      {d.couleur && <span className="w-3 h-3 rounded-full mt-1 shrink-0" style={{ background: d.couleur }} />}
                      <div className="flex-1">
                        <div className="text-sm font-semibold text-gray-900">{d.nom}</div>
                        {d.description && <div className="text-xs text-gray-500 mt-1 line-clamp-2">{d.description}</div>}
                        <div className="text-xs text-gray-400 mt-1.5">{d.nb_actualites ?? 0} actualité{(d.nb_actualites ?? 0) > 1 ? 's' : ''}</div>
                      </div>
                      <ChevronRight size={14} className="text-gray-400 shrink-0 mt-1" />
                    </div>
                  </button>
                )
              })}
              {dossiers.length === 0 && (
                <div className="col-span-2 text-sm text-gray-400 italic">Aucun dossier publié pour le moment.</div>
              )}
            </div>
          </div>
        </section>

        <section>
          <h2 className="text-base font-semibold text-gray-900 mb-3">
            {dossierActif || regionActiveNom || q ? 'Actualités correspondantes' : 'Dernières actualités'}
          </h2>
          {loadingItems ? (
            <div className="text-sm text-gray-500"><Loader2 className="inline animate-spin mr-2" size={14} />Chargement…</div>
          ) : items.length === 0 ? (
            <div className="bg-white rounded-xl border border-gray-200 p-8 text-center text-gray-400 text-sm">
              Aucune actualité ne correspond à ce filtre.
            </div>
          ) : (
            <ul className="space-y-3">
              {items.map(a => (
                <li key={a.id}>
                  <Link to={`/veille/${a.id}`} className="block bg-white rounded-xl border border-gray-200 p-5 hover:border-primary/50 transition">
                    <div className="flex items-center gap-3 text-xs text-gray-500 mb-2">
                      <span className="inline-flex items-center gap-1"><Calendar size={12} /> {new Date(a.date_publication).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' })}</span>
                      {a.dossier_nom && <span className="inline-flex items-center gap-1"><Folder size={12} /> {a.dossier_nom}</span>}
                      {a.region_code && <span className="inline-flex items-center gap-1"><MapPin size={12} /> {(REGIONS_FR as any)[a.region_code]?.nom || a.region_code}</span>}
                    </div>
                    <h3 className="text-base font-semibold text-gray-900">{a.titre}</h3>
                    {a.resume && <p className="text-sm text-gray-600 mt-2 line-clamp-3">{a.resume}</p>}
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>
      </main>
    </div>
  )
}

function FilterChip({ label, onClear }: { label: string; onClear: () => void }) {
  return (
    <span className="inline-flex items-center gap-1.5 bg-primary/10 text-primary px-3 py-1 rounded-full text-xs font-medium">
      {label}
      <button onClick={onClear} className="hover:bg-primary/20 rounded-full p-0.5"><X size={11} /></button>
    </span>
  )
}
