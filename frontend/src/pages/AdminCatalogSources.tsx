import { useState, useId } from 'react'
import { demander } from '../lib/dialogue'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import { Plus, Trash2, Edit2, Check, X, ToggleLeft, ToggleRight, RefreshCw, Globe } from 'lucide-react'

interface CatalogSource {
  id: number; nom: string; protocole: string; host: string; port: number
  database_name: string; username?: string; record_syntax: string; charset: string
  sru_version: string; sru_schema: string
  cql_isbn: string; cql_issn: string; cql_titre: string; cql_auteur: string
  actif: boolean; federe_public: boolean; position: number; zones_ecartees?: string | null
}

const EMPTY: Omit<CatalogSource, 'id'> = {
  nom: '', protocole: 'sru', host: '', port: 210, database_name: 'TOUT',
  username: '', record_syntax: 'UNIMARC', charset: 'UTF-8',
  sru_version: '1.1', sru_schema: 'unimarcxchange',
  cql_isbn: 'bib.isbn', cql_issn: 'bib.issn', cql_titre: 'bib.title', cql_auteur: 'bib.author',
  actif: true, federe_public: false, position: 0,
}

export default function AdminCatalogSources() {
  const uid = useId()
  const qc = useQueryClient()
  const [editing, setEditing] = useState<Partial<CatalogSource> | null>(null)
  const [showForm, setShowForm] = useState(false)

  const { data: sources = [], isLoading } = useQuery<CatalogSource[]>({
    queryKey: ['admin-catalog-sources'],
    queryFn: () => axios.get('/api/admin/catalog-sources').then(r => r.data),
  })

  const saveMut = useMutation({
    mutationFn: (data: Partial<CatalogSource>) =>
      data.id
        ? axios.put(`/api/admin/catalog-sources/${data.id}`, data)
        : axios.post('/api/admin/catalog-sources', data),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['admin-catalog-sources'] }); qc.invalidateQueries({ queryKey: ['catalog-sources'] }); setShowForm(false); setEditing(null) },
  })

  const deleteMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/admin/catalog-sources/${id}`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['admin-catalog-sources'] }); qc.invalidateQueries({ queryKey: ['catalog-sources'] }) },
  })

  const toggleMut = useMutation({
    mutationFn: (id: number) => axios.patch(`/api/admin/catalog-sources/${id}/toggle`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['admin-catalog-sources'] }); qc.invalidateQueries({ queryKey: ['catalog-sources'] }) },
  })

  const [form, setForm] = useState<Partial<CatalogSource>>({})
  const f = (k: keyof CatalogSource) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setForm(x => ({ ...x, [k]: e.target.value }))

  const { data: presets = [] } = useQuery<any[]>({
    queryKey: ['catalog-presets'],
    queryFn: () => axios.get('/api/admin/catalog-sources/presets').then(r => r.data),
  })

  function ajouterPreset(cle: string) {
    const p = presets.find(x => x.cle === cle)
    if (!p) return
    const { cle: _c, note: _n, ...vals } = p
    setForm({ ...EMPTY, ...vals, actif: true })
    setEditing(null); setShowForm(true)
  }

  function openCreate() { setForm({ ...EMPTY }); setEditing(null); setShowForm(true) }
  function openEdit(s: CatalogSource) { setForm({ ...s }); setEditing(s); setShowForm(true) }

  return (
    <div className="p-6 max-w-4xl">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h2 className="text-lg font-bold text-gray-900">Sources Z39.50 / SRU</h2>
          <p className="text-sm text-gray-400 mt-0.5">Catalogues externes pour la dérivation de notices</p>
        </div>
        <div className="flex items-center gap-2">
          {presets.length > 0 && (
            <select defaultValue="" onChange={e => { if (e.target.value) { ajouterPreset(e.target.value); e.target.value = '' } }}
              className="px-3 py-2 border border-gray-200 rounded-lg text-sm bg-white"
              title="Ajouter un réservoir standardisé pré-configuré">
              <option value="">Réservoir standard…</option>
              {presets.map(p => <option key={p.cle} value={p.cle}>{p.nom}</option>)}
            </select>
          )}
          <button onClick={openCreate}
            className="flex items-center gap-2 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90">
            <Plus size={14} /> Nouvelle source
          </button>
        </div>
      </div>

      {isLoading ? (
        <div className="text-gray-300 flex items-center gap-2"><RefreshCw size={16} className="animate-spin"/> Chargement…</div>
      ) : (
        <div className="space-y-3">
          {sources.map(s => (
            <div key={s.id} className={clsx(
              'bg-white border rounded-xl p-4 flex items-center gap-4 transition-opacity',
              !s.actif && 'opacity-50'
            )}>
              <Globe size={16} className="text-primary shrink-0" />
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2">
                  <span className="font-semibold text-sm text-gray-900">{s.nom}</span>
                  <span className={clsx('text-xs font-mono px-2 py-0.5 rounded',
                    s.protocole === 'sru' ? 'bg-blue-100 text-blue-700' : 'bg-purple-100 text-purple-700'
                  )}>
                    {s.protocole.toUpperCase()}
                  </span>
                  {!s.actif && <span className="text-xs text-gray-400 border border-gray-200 px-2 py-0.5 rounded">Désactivée</span>}
                </div>
                <p className="text-xs text-gray-400 mt-0.5 font-mono truncate">
                  {s.host}{s.protocole === 'z3950' ? `:${s.port}` : ''} · {s.database_name} · {s.record_syntax}
                </p>
              </div>
              <div className="flex items-center gap-1 shrink-0">
                <button onClick={() => toggleMut.mutate(s.id)}
                  className="p-2 rounded-lg text-gray-400 hover:bg-gray-50 transition-colors" title={s.actif ? 'Désactiver' : 'Activer'}>
                  {s.actif ? <ToggleRight size={16} className="text-green-500"/> : <ToggleLeft size={16}/>}
                </button>
                <button onClick={() => openEdit(s)} aria-label={`Modifier ${s.nom}`}
                  className="p-2 rounded-lg text-gray-400 hover:bg-gray-50 hover:text-primary transition-colors">
                  <Edit2 size={14}/>
                </button>
                <button onClick={async () => { if (await demander('Supprimer cette source ?', 'Supprimer')) deleteMut.mutate(s.id) }}
                  className="p-2 rounded-lg text-gray-400 hover:bg-red-50 hover:text-red-500 transition-colors">
                  <Trash2 size={14}/>
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Modal formulaire */}
      {showForm && (
        <div className="fixed inset-0 bg-black/40 z-50 flex items-center justify-center p-4" onClick={() => setShowForm(false)}>
          <div className="bg-white rounded-2xl shadow-2xl w-full max-w-xl max-h-[90vh] overflow-y-auto" onClick={e => e.stopPropagation()}>
            <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100">
              <h3 className="font-bold text-gray-900">{editing ? 'Modifier la source' : 'Nouvelle source'}</h3>
              <button onClick={() => setShowForm(false)} className="text-gray-400 hover:text-gray-600"><X size={16}/></button>
            </div>
            <div className="px-6 py-5 space-y-4">
              <div>
                <label htmlFor={`${uid}-1`} className="text-xs font-medium text-gray-600 block mb-1">Nom affiché *</label>
                <input id={`${uid}-1`} value={form.nom ?? ''} onChange={f('nom')} className="input w-full" placeholder="ex : BnF : Bibliothèque nationale de France"/>
                <label className="flex items-center gap-2 mt-3 text-xs font-medium text-gray-600">
                  <input type="checkbox" checked={!!form.federe_public}
                    onChange={e => setForm(x => ({ ...x, federe_public: e.target.checked }))}/>
                  Exposer cette source dans la recherche fédérée publique du portail
                </label>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor={`${uid}-2`} className="text-xs font-medium text-gray-600 block mb-1">Protocole</label>
                  <select id={`${uid}-2`} value={form.protocole ?? 'sru'} onChange={f('protocole')} className="input w-full">
                    <option value="sru">SRU (HTTP)</option>
                    <option value="z3950">Z39.50</option>
                  </select>
                </div>
                <div>
                  <label htmlFor={`${uid}-3`} className="text-xs font-medium text-gray-600 block mb-1">Format des notices</label>
                  <select id={`${uid}-3`} value={form.record_syntax ?? 'UNIMARC'} onChange={f('record_syntax')} className="input w-full">
                    <option value="UNIMARC">UNIMARC</option>
                    <option value="MARC21">MARC 21</option>
                  </select>
                </div>
              </div>

              <div className={clsx('grid gap-3', form.protocole === 'z3950' ? 'grid-cols-3' : 'grid-cols-1')}>
                <div className={form.protocole === 'z3950' ? 'col-span-2' : ''}>
                  <label htmlFor={`${uid}-4`} className="text-xs font-medium text-gray-600 block mb-1">
                    {form.protocole === 'sru' ? 'URL SRU *' : 'Hôte Z39.50 *'}
                  </label>
                  <input id={`${uid}-4`} value={form.host ?? ''} onChange={f('host')} className="input w-full"
                    placeholder={form.protocole === 'sru' ? 'http://catalogue.bnf.fr/api/SRU' : 'z3950.bnf.fr'}/>
                </div>
                {form.protocole === 'z3950' && (
                  <div>
                    <label htmlFor={`${uid}-5`} className="text-xs font-medium text-gray-600 block mb-1">Port</label>
                    <input id={`${uid}-5`} type="number" value={form.port ?? 210} onChange={f('port')} className="input w-full"/>
                  </div>
                )}
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor={`${uid}-6`} className="text-xs font-medium text-gray-600 block mb-1">Base / Database</label>
                  <input id={`${uid}-6`} value={form.database_name ?? 'TOUT'} onChange={f('database_name')} className="input w-full" placeholder="TOUT"/>
                </div>
                <div>
                  <label htmlFor={`${uid}-7`} className="text-xs font-medium text-gray-600 block mb-1">
                    {form.protocole === 'sru' ? 'Schema SRU' : 'Syntaxe record'}
                  </label>
                  <input id={`${uid}-7`} value={form.sru_schema ?? 'unimarcxchange'} onChange={f('sru_schema')} className="input w-full"/>
                </div>
              </div>

              <div className="border border-dashed border-gray-200 rounded-xl p-4 space-y-3">
                <p className="text-xs font-semibold text-gray-400 uppercase tracking-wider">Champs de recherche CQL / PQF</p>
                <div className="grid grid-cols-2 gap-3">
                  {[
                    {key: 'cql_isbn', label: 'ISBN'},
                    {key: 'cql_issn', label: 'ISSN'},
                    {key: 'cql_titre', label: 'Titre'},
                    {key: 'cql_auteur', label: 'Auteur'},
                  ].map(({key, label}) => (
                    <div key={key}>
                      <label htmlFor={`${uid}-${key}`} className="text-xs text-gray-400 block mb-1">{label}</label>
                      <input id={`${uid}-${key}`} value={(form as any)[key] ?? ''} onChange={f(key as keyof CatalogSource)} className="input w-full font-mono text-xs"/>
                    </div>
                  ))}
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor={`${uid}-8`} className="text-xs font-medium text-gray-600 block mb-1">Identifiant (optionnel)</label>
                  <input id={`${uid}-8`} value={form.username ?? ''} onChange={f('username')} className="input w-full" placeholder="Login"/>
                </div>
                <div>
                  <label htmlFor={`${uid}-9`} className="text-xs font-medium text-gray-600 block mb-1">Position</label>
                  <input id={`${uid}-9`} type="number" value={form.position ?? 0} onChange={f('position')} className="input w-full"/>
                </div>
                <div className="col-span-2">
                  <label htmlFor={`${uid}-ec`} className="text-xs text-gray-500 block mb-1">Zones à écarter à l'import</label>
                  <input id={`${uid}-ec`} value={form.zones_ecartees ?? ''} onChange={e => setForm(x => ({ ...x, zones_ecartees: e.target.value }))} placeholder="Exemples : 610, 9xx" className="input w-full"/>
                  <p className="text-xs text-gray-400 mt-1">Une dérivation depuis cette source n'apporte pas ces zones. Le « x » vaut tout chiffre.</p>
                </div>
              </div>

              <label className="flex items-center gap-2 cursor-pointer">
                <input type="checkbox" checked={form.actif ?? true} onChange={e => setForm(x => ({ ...x, actif: e.target.checked }))} className="rounded"/>
                <span className="text-sm text-gray-700">Source active (visible dans le catalogage)</span>
              </label>
            </div>

            <div className="flex justify-end gap-2 px-6 py-4 border-t border-gray-100">
              <button onClick={() => setShowForm(false)} className="px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50">Annuler</button>
              <button onClick={() => saveMut.mutate(form)} disabled={!form.nom || !form.host || saveMut.isPending}
                className="px-5 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40 flex items-center gap-2">
                {saveMut.isPending ? <RefreshCw size={13} className="animate-spin"/> : <Check size={13}/>}
                Enregistrer
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
