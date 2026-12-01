import { useState, useId } from 'react'
import { Library } from 'lucide-react'
import { demander, notifier } from '../lib/dialogue'
import ContenuMalle from '../components/ContenuMalle'
import { useSite } from '../contexts/SiteContext'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import {
  Package, Plus, Search, Edit, Trash2, X, CheckCircle2, AlertTriangle,
  Wrench, XCircle, Calendar, Shield, CalendarDays, Download, History,
} from 'lucide-react'
import { useSort } from '../hooks/useSort'
import SortHeader from '../components/SortHeader'
import { dateFr, montantFr } from '../lib/format'

interface Categorie { id: number; nom: string; duree_pret_defaut: number }
interface Item {
  id: number; categorie_id: number; nom: string; numero_serie: string | null
  code_barres: string | null; etat: string; date_achat: string | null
  date_fin_garantie: string | null; prix: number | null; marque: string | null
  modele: string | null; note: string | null; site_id: number | null
  categorie_nom: string; reservations?: any[]
}

const ETATS = [
  { value: 'fonctionnel',    label: 'Fonctionnel',    color: 'text-green-600 bg-green-50',   icon: CheckCircle2 },
  { value: 'en_panne',       label: 'En panne',       color: 'text-red-600 bg-red-50',       icon: AlertTriangle },
  { value: 'en_reparation',  label: 'En réparation',  color: 'text-amber-600 bg-amber-50',   icon: Wrench },
  { value: 'reforme',        label: 'Réformé',        color: 'text-gray-400 bg-gray-50',     icon: XCircle },
]

const EMPTY_ITEM = {
  categorie_id: '', nom: '', numero_serie: '', code_barres: '', etat: 'fonctionnel',
  date_achat: '', date_fin_garantie: '', prix: '', marque: '', modele: '', note: '', site_id: '',
}

function EtatBadge({ etat }: { etat: string }) {
  const s = ETATS.find(x => x.value === etat)
  if (!s) return <span className="text-xs text-gray-400">{etat}</span>
  const Icon = s.icon
  return (
    <span className={clsx('inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded-full font-medium', s.color)}>
      <Icon size={11} /> {s.label}
    </span>
  )
}

export default function MaterielInventaire() {
  const uid = useId()
  const qc = useQueryClient()
  const [q, setQ] = useState('')
  const [filtreCategorie, setFiltreCategorie] = useState('')
  const [filtreEtat, setFiltreEtat] = useState('')
  const [modal, setModal] = useState<Item | typeof EMPTY_ITEM | null>(null)
  const [form, setForm] = useState({ ...EMPTY_ITEM })
  const [selected, setSelected] = useState<Set<number>>(new Set())
  const [malle, setMalle] = useState<{ id: number; nom: string } | null>(null)
  const [showResaLot, setShowResaLot] = useState(false)
  const [resaForm, setResaForm] = useState({ date_debut: '', date_fin: '', motif: '', reserveur_login: '', site_destinataire_id: '' })
  const { sitesAgent: sitesDest } = useSite()
  const [maintenanceItemId, setMaintenanceItemId] = useState<number | null>(null)
  const [maintForm, setMaintForm] = useState({ type_intervention: 'panne', description: '', cout: '', prestataire: '' })

  const { data: agents = [] } = useQuery<{ id: number; login: string; nom: string; prenom: string }[]>({
    queryKey: ['materiel-agents'],
    queryFn: () => axios.get('/api/materiel/agents').then(r => r.data),
  })

  const { data: categories = [] } = useQuery<Categorie[]>({
    queryKey: ['materiel-categories'],
    queryFn: () => axios.get('/api/materiel/categories').then(r => r.data),
  })

  const { data, isFetching } = useQuery({
    queryKey: ['materiel-items', q, filtreCategorie, filtreEtat],
    queryFn: () => axios.get('/api/materiel/items', {
      params: { q: q || undefined, categorie_id: filtreCategorie || undefined, etat: filtreEtat || undefined }
    }).then(r => r.data),
  })

  const saveMut = useMutation({
    mutationFn: (body: any) => {
      const payload = {
        ...body,
        categorie_id: Number(body.categorie_id),
        prix: body.prix ? Number(body.prix) : null,
        site_id: body.site_id ? Number(body.site_id) : null,
        date_achat: body.date_achat || null,
        date_fin_garantie: body.date_fin_garantie || null,
        code_barres: body.code_barres || null,
        numero_serie: body.numero_serie || null,
      }
      return 'id' in modal! && (modal as Item).id
        ? axios.put(`/api/materiel/items/${(modal as Item).id}`, payload)
        : axios.post('/api/materiel/items', payload)
    },
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['materiel-items'] }); setModal(null) },
  })

  const { data: maintenanceData = [] } = useQuery({
    queryKey: ['materiel-maintenance', maintenanceItemId],
    queryFn: () => axios.get(`/api/materiel/items/${maintenanceItemId}/maintenance`).then(r => r.data),
    enabled: !!maintenanceItemId,
  })
  const addMaintMut = useMutation({
    mutationFn: () => axios.post(`/api/materiel/items/${maintenanceItemId}/maintenance`, {
      type_intervention: maintForm.type_intervention, description: maintForm.description,
      cout: maintForm.cout ? Number(maintForm.cout) : null, prestataire: maintForm.prestataire || null,
    }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['materiel-maintenance', maintenanceItemId] }); setMaintForm(f => ({ ...f, description: '', cout: '', prestataire: '' })) },
  })
  const delMaintMut = useMutation({
    mutationFn: (mid: number) => axios.delete(`/api/materiel/items/${maintenanceItemId}/maintenance/${mid}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['materiel-maintenance', maintenanceItemId] }),
  })

  const resaLotMut = useMutation({
    mutationFn: (body: any) => axios.post('/api/materiel/reservations/lot', {
      item_ids: body.item_ids, date_debut: body.date_debut, date_fin: body.date_fin,
      motif: body.motif, reserveur_login: body.reserveur_login || undefined,
      site_destinataire_id: body.site_destinataire_id ? Number(body.site_destinataire_id) : undefined,
    }),
    onSuccess: (r) => {
      const d = r.data
      const msg = `${d.total} réservation${d.total > 1 ? 's' : ''} créée${d.total > 1 ? 's' : ''}`
        + (d.conflits.length > 0 ? ` (${d.conflits.length} conflit${d.conflits.length > 1 ? 's' : ''})` : '')
      notifier(msg, d.conflits.length > 0 ? 'erreur' : 'succes')
      setShowResaLot(false); setSelected(new Set())
    },
  })

  const deleteMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/materiel/items/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['materiel-items'] }),
  })

  const openEdit = (item: Item) => {
    setForm({
      categorie_id: String(item.categorie_id), nom: item.nom, numero_serie: item.numero_serie ?? '',
      code_barres: item.code_barres ?? '', etat: item.etat, date_achat: item.date_achat ?? '',
      date_fin_garantie: item.date_fin_garantie ?? '', prix: item.prix ? String(item.prix) : '',
      marque: item.marque ?? '', modele: item.modele ?? '', note: item.note ?? '',
      site_id: item.site_id ? String(item.site_id) : '',
    })
    setModal(item)
  }
  const openNew = () => {
    setForm({ ...EMPTY_ITEM, categorie_id: categories.length > 0 ? String(categories[0].id) : '' })
    setModal(EMPTY_ITEM)
  }

  const f = (field: string) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
    setForm(prev => ({ ...prev, [field]: e.target.value }))

  const { sorted: sortedItems, sort, toggle } = useSort((data?.items ?? []) as Item[], 'nom')
  const toggleSelect = (id: number) => setSelected(s => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n })
  const toggleAllSelect = () => {
    const ids = sortedItems.map(i => i.id)
    setSelected(s => ids.every(id => s.has(id)) ? new Set() : new Set(ids))
  }
  const today = new Date().toISOString().slice(0, 10)
  const inputCls = "w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary"

  return (
    <div className="p-8 max-w-6xl mx-auto">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
            <Package size={24} className="text-primary" /> Inventaire matériel
          </h1>
          <p className="text-sm text-gray-400 mt-1">{data?.total ?? 0} équipement{(data?.total ?? 0) !== 1 ? 's' : ''}</p>
        </div>
        <div className="flex items-center gap-2">
          <button onClick={() => {
            const params = new URLSearchParams()
            if (filtreCategorie) params.set('categorie_id', filtreCategorie)
            if (filtreEtat) params.set('etat', filtreEtat)
            window.open(`/api/materiel/items/export-csv?${params}`, '_blank')
          }} className="flex items-center gap-1.5 border border-gray-200 text-gray-600 px-3 py-2 rounded-lg text-sm hover:bg-gray-50">
            <Download size={13} className="text-primary" /> Export CSV
          </button>
          {selected.size > 0 && (
            <button onClick={() => {
              const today = new Date().toISOString().slice(0, 10)
              const fin = new Date(); fin.setDate(fin.getDate() + 7)
              setResaForm({ date_debut: today, date_fin: fin.toISOString().slice(0, 10), motif: '', reserveur_login: '', site_destinataire_id: '' })
              setShowResaLot(true)
            }}
              className="flex items-center gap-2 border border-primary text-primary px-4 py-2 rounded-lg text-sm font-medium hover:bg-primary/5">
              <CalendarDays size={15} /> Réserver {selected.size} item{selected.size > 1 ? 's' : ''}
            </button>
          )}
          <button onClick={openNew}
            className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium shadow-btn hover:bg-primary/90">
            <Plus size={15} /> Nouvel équipement
          </button>
        </div>
      </div>

      {/* Filtres */}
      <div className="bg-white rounded-2xl shadow-card p-4 mb-6 flex gap-3 items-end">
        <div className="flex-1">
          <label htmlFor={`${uid}-recherche`} className="text-xs text-gray-500 mb-1 block">Rechercher</label>
          <div className="relative">
            <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
            <input id={`${uid}-recherche`} value={q} onChange={e => setQ(e.target.value)} placeholder="Nom, marque, n° série, code-barres…"
              className="w-full pl-9 pr-3 py-2.5 border border-gray-200 rounded-xl text-sm focus:outline-none focus:border-primary" />
          </div>
        </div>
        <div className="w-44">
          <label htmlFor={`${uid}-1`} className="text-xs text-gray-500 mb-1 block">Catégorie</label>
          <select id={`${uid}-1`} value={filtreCategorie} onChange={e => setFiltreCategorie(e.target.value)}
            className="w-full border border-gray-200 rounded-xl px-3 py-2.5 text-sm">
            <option value="">Toutes</option>
            {categories.map(c => <option key={c.id} value={c.id}>{c.nom}</option>)}
          </select>
        </div>
        <div className="w-40">
          <label htmlFor={`${uid}-2`} className="text-xs text-gray-500 mb-1 block">État</label>
          <select id={`${uid}-2`} value={filtreEtat} onChange={e => setFiltreEtat(e.target.value)}
            className="w-full border border-gray-200 rounded-xl px-3 py-2.5 text-sm">
            <option value="">Tous</option>
            {ETATS.map(s => <option key={s.value} value={s.value}>{s.label}</option>)}
          </select>
        </div>
      </div>

      {/* Liste */}
      {isFetching && <div className="text-center py-8 text-gray-400 text-sm">Chargement…</div>}
      {data && !isFetching && (
        <div className="bg-white rounded-2xl shadow-card overflow-hidden">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-gray-100 text-xs text-gray-500 uppercase tracking-wide">
                <th className="px-4 py-3 w-8">
                  <input type="checkbox" onChange={toggleAllSelect}
                    checked={sortedItems.length > 0 && sortedItems.every(i => selected.has(i.id))} className="rounded" />
                </th>
                <SortHeader label="Nom" sortKey="nom" sort={sort} onSort={toggle} />
                <SortHeader label="Catégorie" sortKey="categorie_nom" sort={sort} onSort={toggle} />
                <SortHeader label="Marque / Modèle" sortKey="marque" sort={sort} onSort={toggle} />
                <SortHeader label="N° série" sortKey="numero_serie" sort={sort} onSort={toggle} />
                <SortHeader label="État" sortKey="etat" sort={sort} onSort={toggle} />
                <SortHeader label="Garantie" sortKey="date_fin_garantie" sort={sort} onSort={toggle} />
                <th className="px-4 py-3"></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-50">
              {sortedItems.map((item: Item) => {
                const garantieExpiree = item.date_fin_garantie && item.date_fin_garantie < today
                return (
                  <tr key={item.id} className={clsx("hover:bg-gray-50", selected.has(item.id) && "bg-primary/5")}>
                    <td className="px-4 py-3 w-8">
                      <input type="checkbox" checked={selected.has(item.id)} onChange={() => toggleSelect(item.id)}
                        onClick={e => e.stopPropagation()} className="rounded" />
                    </td>
                    <td className="px-4 py-3">
                      <p className="font-medium text-gray-900">{item.nom}</p>
                      {item.code_barres && <p className="text-xs text-gray-400 font-mono">{item.code_barres}</p>}
                    </td>
                    <td className="px-4 py-3">
                      <span className="text-xs bg-primary/10 text-primary px-2 py-0.5 rounded-full">{item.categorie_nom}</span>
                    </td>
                    <td className="px-4 py-3 text-gray-600 text-xs">
                      {[item.marque, item.modele].filter(Boolean).join(' ') || ''}
                    </td>
                    <td className="px-4 py-3 text-xs text-gray-500 font-mono">{item.numero_serie || ''}</td>
                    <td className="px-4 py-3"><EtatBadge etat={item.etat} /></td>
                    <td className="px-4 py-3">
                      {item.date_fin_garantie ? (
                        <span className={clsx('text-xs flex items-center gap-1',
                          garantieExpiree ? 'text-red-400' : 'text-green-500')}>
                          <Shield size={10} />
                          {garantieExpiree ? 'Expirée' : item.date_fin_garantie}
                        </span>
                      ) : <span className="text-xs text-gray-300">-</span>}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-1 justify-end">
                        <button onClick={() => setMaintenanceItemId(item.id)} className="p-1.5 rounded hover:bg-gray-100 text-gray-400 hover:text-amber-500" title="Maintenance">
                          <History size={14} />
                        </button>
                        <button onClick={() => openEdit(item)} className="p-1.5 rounded hover:bg-gray-100 text-gray-400 hover:text-primary" title="Modifier">
                          <Edit size={14} />
                        </button>
                        <button onClick={() => setMalle({ id: item.id, nom: item.nom })} aria-label={`Contenu de ${item.nom}`}
                          className="p-1.5 rounded hover:bg-gray-100 text-gray-400 hover:text-primary" title="Contenu : notices liées">
                          <Library size={14} />
                        </button>
                        <button onClick={async () => { if (await demander(`Supprimer « ${item.nom} » ?`, 'Supprimer')) deleteMut.mutate(item.id) }}
                          className="p-1.5 rounded hover:bg-red-50 text-gray-400 hover:text-red-500" title="Supprimer">
                          <Trash2 size={14} />
                        </button>
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
          {data.items.length === 0 && (
            <div className="py-16 text-center text-gray-300 text-sm">
              <Package size={40} className="mx-auto mb-3 opacity-30" />
              Aucun équipement trouvé
            </div>
          )}
        </div>
      )}

      {malle && <ContenuMalle itemId={malle.id} nom={malle.nom} onClose={() => setMalle(null)} />}
      {/* Modal créer/modifier */}
      {modal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={() => setModal(null)}>
          <div className="bg-white rounded-2xl shadow-2xl p-6 max-w-lg w-full mx-4 max-h-[85vh] overflow-y-auto" onClick={e => e.stopPropagation()}>
            <div className="flex items-center justify-between mb-4">
              <h2 className="font-semibold text-gray-900">{'id' in modal ? 'Modifier' : 'Nouvel'} équipement</h2>
              <button onClick={() => setModal(null)} className="p-1 rounded hover:bg-gray-100 text-gray-400"><X size={16} /></button>
            </div>
            <div className="space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor={`${uid}-3`} className="text-xs text-gray-500 mb-1 block">Catégorie *</label>
                  <select id={`${uid}-3`} value={form.categorie_id} onChange={f('categorie_id')} className={inputCls}>
                    <option value="">Choisir</option>
                    {categories.map(c => <option key={c.id} value={c.id}>{c.nom}</option>)}
                  </select>
                </div>
                <div>
                  <label htmlFor={`${uid}-4`} className="text-xs text-gray-500 mb-1 block">État</label>
                  <select id={`${uid}-4`} value={form.etat} onChange={f('etat')} className={inputCls}>
                    {ETATS.map(s => <option key={s.value} value={s.value}>{s.label}</option>)}
                  </select>
                </div>
              </div>
              <div>
                <label htmlFor={`${uid}-5`} className="text-xs text-gray-500 mb-1 block">Nom *</label>
                <input id={`${uid}-5`} value={form.nom} onChange={f('nom')} className={inputCls} autoFocus />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor={`${uid}-6`} className="text-xs text-gray-500 mb-1 block">Marque</label>
                  <input id={`${uid}-6`} value={form.marque} onChange={f('marque')} className={inputCls} />
                </div>
                <div>
                  <label htmlFor={`${uid}-7`} className="text-xs text-gray-500 mb-1 block">Modèle</label>
                  <input id={`${uid}-7`} value={form.modele} onChange={f('modele')} className={inputCls} />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor={`${uid}-8`} className="text-xs text-gray-500 mb-1 block">N° série</label>
                  <input id={`${uid}-8`} value={form.numero_serie} onChange={f('numero_serie')} className={inputCls} />
                </div>
                <div>
                  <label htmlFor={`${uid}-9`} className="text-xs text-gray-500 mb-1 block">Code-barres</label>
                  <input id={`${uid}-9`} value={form.code_barres} onChange={f('code_barres')} className={inputCls} />
                </div>
              </div>
              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label htmlFor={`${uid}-10`} className="text-xs text-gray-500 mb-1 block">Date d'achat</label>
                  <input id={`${uid}-10`} type="date" value={form.date_achat} onChange={f('date_achat')} className={inputCls} />
                </div>
                <div>
                  <label htmlFor={`${uid}-11`} className="text-xs text-gray-500 mb-1 block">Fin garantie</label>
                  <input id={`${uid}-11`} type="date" value={form.date_fin_garantie} onChange={f('date_fin_garantie')} className={inputCls} />
                </div>
                <div>
                  <label htmlFor={`${uid}-12`} className="text-xs text-gray-500 mb-1 block">Prix</label>
                  <input id={`${uid}-12`} type="number" step="0.01" value={form.prix} onChange={f('prix')} className={inputCls} />
                </div>
              </div>
              <div>
                <label htmlFor={`${uid}-13`} className="text-xs text-gray-500 mb-1 block">Note</label>
                <textarea id={`${uid}-13`} value={form.note} onChange={f('note')} rows={2} className={inputCls + ' resize-none'} />
              </div>
              <div className="flex gap-3 pt-2">
                <button onClick={() => setModal(null)} className="flex-1 px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50">Annuler</button>
                <button onClick={() => saveMut.mutate(form)} disabled={!form.nom.trim() || !form.categorie_id}
                  className="flex-1 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">
                  Enregistrer
                </button>
              </div>
            </div>
            {saveMut.isError && <p className="mt-2 text-xs text-red-500">{(saveMut.error as any)?.response?.data?.detail ?? 'Erreur'}</p>}
          </div>
        </div>
      )}

      {/* Dialog réservation en lot */}
      {showResaLot && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={() => setShowResaLot(false)}>
          <div className="bg-white rounded-2xl shadow-2xl p-6 max-w-md w-full mx-4" onClick={e => e.stopPropagation()}>
            <div className="flex items-center justify-between mb-4">
              <h2 className="font-semibold text-gray-900">Réserver {selected.size} équipement{selected.size > 1 ? 's' : ''}</h2>
              <button onClick={() => setShowResaLot(false)} className="p-1 rounded hover:bg-gray-100 text-gray-400"><X size={16} /></button>
            </div>
            <div className="mb-3 max-h-32 overflow-y-auto bg-gray-50 rounded-lg p-2 space-y-1">
              {sortedItems.filter(i => selected.has(i.id)).map(i => (
                <div key={i.id} className="text-xs text-gray-600 flex items-center gap-2">
                  <Package size={10} className="text-primary shrink-0" /> {i.nom}
                  <span className="text-gray-400">({i.categorie_nom})</span>
                </div>
              ))}
            </div>
            <div className="space-y-3">
              <div>
                <label htmlFor={`${uid}-14`} className="text-xs text-gray-500 mb-1 block">Réservé par</label>
                <select id={`${uid}-14`} value={resaForm.reserveur_login} onChange={e => setResaForm(f => ({ ...f, reserveur_login: e.target.value }))}
                  className={inputCls}>
                  <option value="">Moi-même</option>
                  {agents.map(a => <option key={a.id} value={a.login}>{a.nom} {a.prenom} ({a.login})</option>)}
                </select>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor={`${uid}-15`} className="text-xs text-gray-500 mb-1 block">Du *</label>
                  <input id={`${uid}-15`} type="date" value={resaForm.date_debut} onChange={e => setResaForm(f => ({ ...f, date_debut: e.target.value }))} className={inputCls} />
                </div>
                <div>
                  <label htmlFor={`${uid}-16`} className="text-xs text-gray-500 mb-1 block">Au *</label>
                  <input id={`${uid}-16`} type="date" value={resaForm.date_fin} onChange={e => setResaForm(f => ({ ...f, date_fin: e.target.value }))} className={inputCls} />
                </div>
              </div>
              <div>
                <label htmlFor={`${uid}-dest`} className="text-xs text-gray-500 mb-1 block">Bibliothèque destinataire</label>
                <select id={`${uid}-dest`} value={resaForm.site_destinataire_id} onChange={e => setResaForm(f => ({ ...f, site_destinataire_id: e.target.value }))} className={inputCls}>
                  <option value="">Non précisée</option>
                  {sitesDest.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
                </select>
              </div>
              <div>
                <label htmlFor={`${uid}-17`} className="text-xs text-gray-500 mb-1 block">Motif</label>
                <input id={`${uid}-17`} value={resaForm.motif} onChange={e => setResaForm(f => ({ ...f, motif: e.target.value }))}
                  placeholder="Animation, classe, formation…" className={inputCls} />
              </div>
              <div className="flex gap-3 pt-2">
                <button onClick={() => setShowResaLot(false)} className="flex-1 px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50">Annuler</button>
                <button onClick={() => resaLotMut.mutate({ item_ids: [...selected], ...resaForm })}
                  disabled={!resaForm.date_debut || !resaForm.date_fin || resaLotMut.isPending}
                  className="flex-1 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">
                  {resaLotMut.isPending ? 'En cours…' : 'Réserver tout'}
                </button>
              </div>
            </div>
            {resaLotMut.isError && <p className="mt-2 text-xs text-red-500">{(resaLotMut.error as any)?.response?.data?.detail ?? 'Erreur'}</p>}
          </div>
        </div>
      )}

      {/* Dialog maintenance */}
      {maintenanceItemId && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={() => setMaintenanceItemId(null)}>
          <div className="bg-white rounded-2xl shadow-2xl p-6 max-w-lg w-full mx-4 max-h-[85vh] overflow-y-auto" onClick={e => e.stopPropagation()}>
            <div className="flex items-center justify-between mb-4">
              <h2 className="font-semibold text-gray-900 flex items-center gap-2">
                <Wrench size={16} className="text-amber-500" /> Historique maintenance
              </h2>
              <button onClick={() => setMaintenanceItemId(null)} className="p-1 rounded hover:bg-gray-100 text-gray-400"><X size={16} /></button>
            </div>

            {/* Formulaire ajout */}
            <div className="bg-gray-50 rounded-xl p-4 mb-4 space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor={`${uid}-18`} className="text-xs text-gray-500 mb-1 block">Type</label>
                  <select id={`${uid}-18`} value={maintForm.type_intervention} onChange={e => setMaintForm(f => ({ ...f, type_intervention: e.target.value }))}
                    className={inputCls}>
                    <option value="panne">Panne</option>
                    <option value="reparation">Réparation</option>
                    <option value="maintenance_preventive">Maintenance préventive</option>
                    <option value="autre">Autre</option>
                  </select>
                </div>
                <div>
                  <label htmlFor={`${uid}-19`} className="text-xs text-gray-500 mb-1 block">Coût</label>
                  <input id={`${uid}-19`} type="number" step="0.01" value={maintForm.cout} onChange={e => setMaintForm(f => ({ ...f, cout: e.target.value }))}
                    placeholder="€" className={inputCls} />
                </div>
              </div>
              <div>
                <label htmlFor={`${uid}-20`} className="text-xs text-gray-500 mb-1 block">Description *</label>
                <input id={`${uid}-20`} value={maintForm.description} onChange={e => setMaintForm(f => ({ ...f, description: e.target.value }))}
                  placeholder="Décrire l'intervention…" className={inputCls} />
              </div>
              <div>
                <label htmlFor={`${uid}-21`} className="text-xs text-gray-500 mb-1 block">Prestataire</label>
                <input id={`${uid}-21`} value={maintForm.prestataire} onChange={e => setMaintForm(f => ({ ...f, prestataire: e.target.value }))}
                  placeholder="Nom du réparateur…" className={inputCls} />
              </div>
              <button onClick={() => addMaintMut.mutate()} disabled={!maintForm.description.trim()}
                className="w-full px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">
                Ajouter l'intervention
              </button>
            </div>

            {/* Liste */}
            <div className="space-y-2">
              {(maintenanceData as any[]).map((m: any) => (
                <div key={m.id} className="flex items-start gap-3 bg-white border border-gray-100 rounded-lg px-4 py-3">
                  <Wrench size={13} className="text-amber-400 mt-0.5 shrink-0" />
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-medium bg-amber-50 text-amber-600 px-1.5 py-0.5 rounded">{m.type_intervention}</span>
                      {m.cout && <span className="text-xs text-gray-400">{montantFr(m.cout)}</span>}
                    </div>
                    <p className="text-sm text-gray-700 mt-1">{m.description}</p>
                    <p className="text-xs text-gray-400 mt-0.5">
                      {m.prestataire && <>{m.prestataire} · </>}
                      {m.created_by} · {dateFr(m.created_at)}
                    </p>
                  </div>
                  <button onClick={() => delMaintMut.mutate(m.id)} className="p-1 rounded hover:bg-red-50 text-gray-300 hover:text-red-400">
                    <X size={13} />
                  </button>
                </div>
              ))}
              {(maintenanceData as any[]).length === 0 && (
                <p className="text-center text-gray-300 text-sm py-6">Aucune intervention enregistrée</p>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
