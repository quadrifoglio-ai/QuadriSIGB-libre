import { useState, useMemo, useId } from 'react'
import { demander } from '../lib/dialogue'
import { useSite } from '../contexts/SiteContext'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import { ChevronLeft, ChevronRight, Plus, X, Calendar, Package, CheckCircle2, Clock, Ban } from 'lucide-react'

interface Categorie { id: number; nom: string }
interface Reservation {
  id: number; item_id: number; usager_id: number | null; reserveur_login: string
  date_debut: string; date_fin: string; motif: string; statut: string
  item_nom: string; categorie_nom: string
}

const COULEURS = ['bg-blue-100 text-blue-700', 'bg-green-100 text-green-700', 'bg-purple-100 text-purple-700',
  'bg-amber-100 text-amber-700', 'bg-pink-100 text-pink-700', 'bg-teal-100 text-teal-700']

function lundi(d: Date): Date {
  const r = new Date(d); r.setDate(r.getDate() - ((r.getDay() + 6) % 7)); return r
}
function addDays(d: Date, n: number): Date { const r = new Date(d); r.setDate(r.getDate() + n); return r }
function fmt(d: Date): string { return d.toISOString().slice(0, 10) }
function fmtJour(d: Date): string { return d.toLocaleDateString('fr-FR', { weekday: 'short', day: 'numeric', month: 'short' }) }

export default function MaterielCalendrier() {
  const uid = useId()
  const qc = useQueryClient()
  const [semaineLundi, setSemaineLundi] = useState(() => lundi(new Date()))
  const [modal, setModal] = useState<{ item_id?: number; date_debut?: string; date_fin?: string } | null>(null)
  const [form, setForm] = useState({ item_id: '', date_debut: '', date_fin: '', motif: '', reserveur_login: '', site_destinataire_id: '' })
  const { sitesAgent: sitesDest } = useSite()
  const [filtreCategorie, setFiltreCategorie] = useState('')

  const dateDebut = fmt(semaineLundi)
  const dateFin = fmt(addDays(semaineLundi, 6))
  const jours = Array.from({ length: 7 }, (_, i) => addDays(semaineLundi, i))

  const { data: categories = [] } = useQuery<Categorie[]>({
    queryKey: ['materiel-categories'],
    queryFn: () => axios.get('/api/materiel/categories').then(r => r.data),
  })

  const { data: items } = useQuery({
    queryKey: ['materiel-items-cal', filtreCategorie],
    queryFn: () => axios.get('/api/materiel/items', {
      params: { etat: 'fonctionnel', categorie_id: filtreCategorie || undefined, limit: 500 }
    }).then(r => r.data),
  })

  const { data: agents = [] } = useQuery<{ id: number; login: string; nom: string; prenom: string }[]>({
    queryKey: ['materiel-agents'],
    queryFn: () => axios.get('/api/materiel/agents').then(r => r.data),
  })

  const { data: reservations = [] } = useQuery<Reservation[]>({
    queryKey: ['materiel-resas', dateDebut, dateFin],
    queryFn: () => axios.get('/api/materiel/reservations', {
      params: { date_debut: dateDebut, date_fin: dateFin }
    }).then(r => r.data),
  })

  const createMut = useMutation({
    mutationFn: (body: any) => axios.post('/api/materiel/reservations', {
      item_id: Number(body.item_id), date_debut: body.date_debut, date_fin: body.date_fin,
      motif: body.motif, reserveur_login: body.reserveur_login || undefined,
      site_destinataire_id: body.site_destinataire_id ? Number(body.site_destinataire_id) : null,
    }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['materiel-resas'] }); setModal(null) },
  })

  const statusMut = useMutation({
    mutationFn: ({ id, statut }: { id: number; statut: string }) =>
      axios.patch(`/api/materiel/reservations/${id}?statut=${statut}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['materiel-resas'] }),
  })

  // Map catégorie → couleur
  const catColors = useMemo(() => {
    const map: Record<string, string> = {}
    categories.forEach((c, i) => { map[c.nom] = COULEURS[i % COULEURS.length] })
    return map
  }, [categories])

  const itemsList = items?.items ?? []

  const openNewResa = (itemId?: number, jour?: Date) => {
    setForm({
      item_id: itemId ? String(itemId) : '',
      date_debut: jour ? fmt(jour) : fmt(new Date()),
      date_fin: jour ? fmt(addDays(jour, 6)) : fmt(addDays(new Date(), 6)),
      motif: '', reserveur_login: '', site_destinataire_id: '',
    })
    setModal({})
  }

  return (
    <div className="p-8">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
            <Calendar size={24} className="text-primary" /> Réservations matériel
          </h1>
          <p className="text-sm text-gray-400 mt-1">Semaine du {fmtJour(semaineLundi)} au {fmtJour(addDays(semaineLundi, 6))}</p>
        </div>
        <div className="flex items-center gap-3">
          <select value={filtreCategorie} onChange={e => setFiltreCategorie(e.target.value)}
            className="border border-gray-200 rounded-lg px-3 py-2 text-sm">
            <option value="">Toutes catégories</option>
            {categories.map(c => <option key={c.id} value={c.id}>{c.nom}</option>)}
          </select>
          <div className="flex items-center gap-1">
            <button onClick={() => setSemaineLundi(addDays(semaineLundi, -7))}
              className="p-2 rounded-lg border border-gray-200 hover:bg-gray-50"><ChevronLeft size={16} /></button>
            <button onClick={() => setSemaineLundi(lundi(new Date()))}
              className="px-3 py-2 border border-gray-200 rounded-lg text-sm hover:bg-gray-50">Aujourd'hui</button>
            <button onClick={() => setSemaineLundi(addDays(semaineLundi, 7))}
              className="p-2 rounded-lg border border-gray-200 hover:bg-gray-50"><ChevronRight size={16} /></button>
          </div>
          <button onClick={() => openNewResa()}
            className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium shadow-btn hover:bg-primary/90">
            <Plus size={15} /> Réserver
          </button>
        </div>
      </div>

      {/* Grille calendrier */}
      <div className="bg-white rounded-2xl shadow-card overflow-hidden">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-gray-200">
              <th className="px-3 py-3 text-left text-xs text-gray-500 font-medium w-48">Équipement</th>
              {jours.map(j => (
                <th key={fmt(j)} className={clsx('px-2 py-3 text-center text-xs font-medium min-w-[100px]',
                  fmt(j) === fmt(new Date()) ? 'text-primary bg-primary/5' : 'text-gray-500')}>
                  {fmtJour(j)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-50">
            {itemsList.map((item: any) => {
              const itemResas = reservations.filter(r => r.item_id === item.id && r.statut !== 'annulee')
              return (
                <tr key={item.id} className="hover:bg-gray-50/50">
                  <td className="px-3 py-2">
                    <p className="font-medium text-gray-800 text-xs truncate">{item.nom}</p>
                    <p className="text-[10px] text-gray-400">{item.categorie_nom}</p>
                  </td>
                  {jours.map(j => {
                    const js = fmt(j)
                    const resa = itemResas.find(r => r.date_debut <= js && r.date_fin >= js)
                    const color = resa ? catColors[resa.categorie_nom] ?? COULEURS[0] : ''
                    return (
                      <td key={js} className="px-1 py-1 text-center">
                        {resa ? (
                          <div className={clsx('rounded px-1.5 py-1 text-[10px] font-medium cursor-pointer', color)}
                            title={`${resa.motif || 'Réservé'} (${resa.reserveur_login})`}
                            onClick={async () => {
                              if (resa.statut === 'reservee' && await demander('Passer cette réservation en cours ?', 'Passer en cours'))
                                statusMut.mutate({ id: resa.id, statut: 'en_cours' })
                              else if (resa.statut === 'en_cours' && await demander('Marquer comme rendu ?', 'Marquer rendu'))
                                statusMut.mutate({ id: resa.id, statut: 'rendue' })
                            }}>
                            {resa.statut === 'en_cours' ? <Clock size={9} className="inline mr-0.5" /> : null}
                            {resa.motif?.slice(0, 12) || (resa.statut === 'en_cours' ? 'En cours' : 'Réservé')}
                          </div>
                        ) : (
                          <button onClick={() => openNewResa(item.id, j)}
                            className="w-full h-6 rounded hover:bg-primary/5 transition-colors" />
                        )}
                      </td>
                    )
                  })}
                </tr>
              )
            })}
          </tbody>
        </table>
        {itemsList.length === 0 && (
          <div className="py-16 text-center text-gray-300 text-sm">
            <Package size={40} className="mx-auto mb-3 opacity-30" />
            Aucun équipement fonctionnel
          </div>
        )}
      </div>

      {/* Légende statuts */}
      <div className="flex items-center gap-4 mt-3 text-xs text-gray-400">
        <span className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-blue-100 border border-blue-200" /> Réservé</span>
        <span className="flex items-center gap-1"><Clock size={10} /> En cours</span>
        <span>Cliquer sur une réservation pour changer son statut</span>
      </div>

      {/* Modal nouvelle réservation */}
      {modal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={() => setModal(null)}>
          <div className="bg-white rounded-2xl shadow-2xl p-6 max-w-md w-full mx-4" onClick={e => e.stopPropagation()}>
            <div className="flex items-center justify-between mb-4">
              <h2 className="font-semibold text-gray-900">Nouvelle réservation</h2>
              <button onClick={() => setModal(null)} className="p-1 rounded hover:bg-gray-100 text-gray-400"><X size={16} /></button>
            </div>
            <div className="space-y-3">
              <div>
                <label htmlFor={`${uid}-1`} className="text-xs text-gray-500 mb-1 block">Équipement *</label>
                <select id={`${uid}-1`} value={form.item_id} onChange={e => setForm(f => ({ ...f, item_id: e.target.value }))}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary">
                  <option value="">Choisir</option>
                  {itemsList.map((i: any) => <option key={i.id} value={i.id}>{i.nom} ({i.categorie_nom})</option>)}
                </select>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor={`${uid}-2`} className="text-xs text-gray-500 mb-1 block">Du *</label>
                  <input id={`${uid}-2`} type="date" value={form.date_debut} onChange={e => setForm(f => ({ ...f, date_debut: e.target.value }))}
                    className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
                </div>
                <div>
                  <label htmlFor={`${uid}-3`} className="text-xs text-gray-500 mb-1 block">Au *</label>
                  <input id={`${uid}-3`} type="date" value={form.date_fin} onChange={e => setForm(f => ({ ...f, date_fin: e.target.value }))}
                    className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
                </div>
              </div>
              <div>
                <label htmlFor={`${uid}-4`} className="text-xs text-gray-500 mb-1 block">Réservé par</label>
                <select id={`${uid}-4`} value={form.reserveur_login} onChange={e => setForm(f => ({ ...f, reserveur_login: e.target.value }))}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary">
                  <option value="">Moi-même</option>
                  {agents.map(a => (
                    <option key={a.id} value={a.login}>{a.nom} {a.prenom} ({a.login})</option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor={`${uid}-dest`} className="text-xs text-gray-500 mb-1 block">Bibliothèque destinataire</label>
                <select id={`${uid}-dest`} value={form.site_destinataire_id} onChange={e => setForm(f => ({ ...f, site_destinataire_id: e.target.value }))}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary">
                  <option value="">Non précisée</option>
                  {sitesDest.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
                </select>
              </div>
              <div>
                <label htmlFor={`${uid}-5`} className="text-xs text-gray-500 mb-1 block">Motif</label>
                <input id={`${uid}-5`} value={form.motif} onChange={e => setForm(f => ({ ...f, motif: e.target.value }))}
                  placeholder="Animation, classe, formation…"
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
              </div>
              <div className="flex gap-3 pt-2">
                <button onClick={() => setModal(null)} className="flex-1 px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50">Annuler</button>
                <button onClick={() => createMut.mutate(form)} disabled={!form.item_id || !form.date_debut || !form.date_fin}
                  className="flex-1 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">Réserver</button>
              </div>
            </div>
            {createMut.isError && <p className="mt-2 text-xs text-red-500">{(createMut.error as any)?.response?.data?.detail ?? 'Erreur'}</p>}
          </div>
        </div>
      )}
    </div>
  )
}
