import { useState, useEffect, useCallback } from 'react'
import { ArrowLeftRight, ArrowUpRight, ArrowDownLeft, Plus, X, Search, RefreshCw, Trash2 } from 'lucide-react'
import { api } from '../lib/api'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'
import { demander } from '../lib/dialogue'

type Sens = 'sortant' | 'entrant'

const STATUTS: Record<string, { label: string; color: string; bg: string }> = {
  nouvelle:      { label: 'Nouvelle',        color: 'text-amber-700', bg: 'bg-amber-50 border-amber-200' },
  transmise:     { label: 'Transmise',       color: 'text-blue-700',  bg: 'bg-blue-50 border-blue-200' },
  acceptee:      { label: 'Acceptée',        color: 'text-green-700', bg: 'bg-green-50 border-green-200' },
  refusee:       { label: 'Refusée',         color: 'text-red-600',   bg: 'bg-red-50 border-red-200' },
  expediee:      { label: 'Expédiée',        color: 'text-indigo-700',bg: 'bg-indigo-50 border-indigo-200' },
  recue:         { label: 'Reçue (en prêt)', color: 'text-teal-700',  bg: 'bg-teal-50 border-teal-200' },
  retour_envoye: { label: 'Retour envoyé',   color: 'text-gray-600',  bg: 'bg-gray-50 border-gray-200' },
  cloturee:      { label: 'Clôturée',        color: 'text-gray-500',  bg: 'bg-gray-50 border-gray-200' },
  annulee:       { label: 'Annulée',         color: 'text-gray-400',  bg: 'bg-gray-50 border-gray-200' },
}
// Enchaînement proposé selon le sens (le suivi reste libre via le menu déroulant)
const NEXT: Record<Sens, Record<string, string[]>> = {
  sortant: {
    nouvelle: ['transmise', 'annulee'],
    transmise: ['acceptee', 'refusee'],
    acceptee: ['expediee'],
    expediee: ['recue'],
    recue: ['retour_envoye'],
    retour_envoye: ['cloturee'],
  },
  entrant: {
    nouvelle: ['acceptee', 'refusee'],
    acceptee: ['expediee', 'annulee'],
    expediee: ['retour_envoye'],
    retour_envoye: ['cloturee'],
  },
}

function StatutBadge({ statut }: { statut: string }) {
  const s = STATUTS[statut] || { label: statut, color: 'text-gray-500', bg: 'bg-gray-50' }
  return (
    <span className={`text-xs font-semibold px-2 py-0.5 rounded-full border ${s.bg} ${s.color}`}>{s.label}</span>
  )
}

function fmt(d: string | null) {
  return d ? new Date(d).toLocaleDateString('fr-FR') : ''
}

export default function Peb() {
  const [sens, setSens] = useState<Sens>('sortant')
  const [statut, setStatut] = useState('')
  const [search, setSearch] = useState('')
  const [rows, setRows] = useState<any[]>([])
  const [loading, setLoading] = useState(false)
  const [showForm, setShowForm] = useState(false)
  const [err, setErr] = useState('')
  const { sorted, sort, toggle } = useSort<any>(rows)

  const load = useCallback(async () => {
    setLoading(true); setErr('')
    try {
      const { data } = await api.get('/peb', { params: { sens, statut: statut || undefined, search: search || undefined } })
      setRows(data)
    } catch (e: any) {
      setErr(e?.response?.data?.detail || 'Erreur de chargement')
    } finally {
      setLoading(false)
    }
  }, [sens, statut, search])

  useEffect(() => { load() }, [load])

  async function changeStatut(id: number, s: string) {
    try { await api.post(`/peb/${id}/statut`, { statut: s }); load() }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Erreur') }
  }
  async function supprimer(id: number) {
    if (!await demander('Supprimer cette demande PEB ?')) return
    try { await api.delete(`/peb/${id}`); load() }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Erreur') }
  }

  return (
    <div className="p-6 max-w-6xl mx-auto">
      <div className="flex items-center justify-between mb-4">
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2">
          <ArrowLeftRight className="text-primary" /> Prêt entre bibliothèques
        </h1>
        <button onClick={() => setShowForm(true)} className="flex items-center gap-1 bg-primary text-white px-3 py-2 rounded-lg text-sm font-semibold hover:opacity-90">
          <Plus size={16} /> Nouvelle demande
        </button>
      </div>

      {/* Onglets sens */}
      <div className="flex gap-2 mb-4">
        <button onClick={() => setSens('sortant')}
          className={`flex items-center gap-1 px-4 py-2 rounded-lg text-sm font-semibold border ${sens === 'sortant' ? 'bg-primary text-white border-primary' : 'bg-white text-gray-600 border-gray-200'}`}>
          <ArrowUpRight size={16} /> Sortantes <span className="opacity-70">(nous empruntons)</span>
        </button>
        <button onClick={() => setSens('entrant')}
          className={`flex items-center gap-1 px-4 py-2 rounded-lg text-sm font-semibold border ${sens === 'entrant' ? 'bg-primary text-white border-primary' : 'bg-white text-gray-600 border-gray-200'}`}>
          <ArrowDownLeft size={16} /> Entrantes <span className="opacity-70">(on nous emprunte)</span>
        </button>
      </div>

      {/* Filtres */}
      <div className="flex flex-wrap gap-2 mb-3">
        <div className="relative flex-1 min-w-[200px]">
          <Search size={16} className="absolute left-3 top-2.5 text-gray-400" />
          <input value={search} onChange={e => setSearch(e.target.value)} placeholder="Titre, auteur, partenaire, référence…"
            className="w-full pl-9 pr-3 py-2 border border-gray-200 rounded-lg text-sm" />
        </div>
        <select value={statut} onChange={e => setStatut(e.target.value)} className="border border-gray-200 rounded-lg text-sm px-3">
          <option value="">Tous les statuts</option>
          {Object.entries(STATUTS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
        </select>
        <button onClick={load} className="flex items-center gap-1 border border-gray-200 rounded-lg px-3 text-sm text-gray-600">
          <RefreshCw size={14} /> Actualiser
        </button>
      </div>

      {err && <div className="bg-red-50 border border-red-200 text-red-700 text-sm px-3 py-2 rounded-lg mb-3">{err}</div>}

      <div className="bg-white border border-gray-200 rounded-xl overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-gray-500 text-xs uppercase">
            <tr>
              <SortHeader label="Document" sortKey="titre_affiche" sort={sort} onSort={toggle} className="text-left px-3 py-2" />
              <th className="text-left px-3 py-2">{sens === 'sortant' ? 'Demandeur' : 'Bib. demandeuse'}</th>
              <SortHeader label="Partenaire" sortKey="partenaire" sort={sort} onSort={toggle} className="text-left px-3 py-2" />
              <SortHeader label="Demande" sortKey="date_demande" sort={sort} onSort={toggle} className="text-left px-3 py-2" />
              <SortHeader label="Retour prévu" sortKey="date_retour_prevue" sort={sort} onSort={toggle} className="text-left px-3 py-2" />
              <SortHeader label="Statut" sortKey="statut" sort={sort} onSort={toggle} className="text-left px-3 py-2" />
              <th className="px-3 py-2"></th>
            </tr>
          </thead>
          <tbody>
            {loading && <tr><td colSpan={7} className="text-center py-6 text-gray-400">Chargement…</td></tr>}
            {!loading && rows.length === 0 && <tr><td colSpan={7} className="text-center py-6 text-gray-400">Aucune demande</td></tr>}
            {sorted.map(r => (
              <tr key={r.id} className="border-t border-gray-100 hover:bg-gray-50">
                <td className="px-3 py-2">
                  <div className="font-medium text-gray-900">{r.titre_affiche}</div>
                  <div className="text-xs text-gray-500">{r.auteur_affiche}{r.isbn ? ` · ${r.isbn}` : ''}</div>
                </td>
                <td className="px-3 py-2 text-gray-700">
                  {sens === 'sortant'
                    ? (r.usager_nom ? `${r.usager_prenom || ''} ${r.usager_nom} (${r.usager_numero || ''})` : '')
                    : (r.partenaire || '')}
                </td>
                <td className="px-3 py-2 text-gray-700">{r.partenaire || ''}{r.reference_externe ? <div className="text-xs text-gray-400">réf. {r.reference_externe}</div> : null}</td>
                <td className="px-3 py-2 text-gray-600">{fmt(r.date_demande)}</td>
                <td className="px-3 py-2 text-gray-600">{fmt(r.date_retour_prevue)}</td>
                <td className="px-3 py-2"><StatutBadge statut={r.statut} /></td>
                <td className="px-3 py-2">
                  <div className="flex items-center gap-1 justify-end">
                    {(NEXT[sens][r.statut] || []).map(s => (
                      <button key={s} onClick={() => changeStatut(r.id, s)}
                        className="text-xs px-2 py-1 rounded border border-gray-200 text-gray-600 hover:bg-gray-100">
                        → {STATUTS[s].label}
                      </button>
                    ))}
                    <button onClick={() => supprimer(r.id)} className="text-gray-300 hover:text-red-500 p-1"><Trash2 size={14} /></button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {showForm && <PebForm sens={sens} onClose={() => setShowForm(false)} onSaved={() => { setShowForm(false); load() }} />}
    </div>
  )
}

function PebForm({ sens, onClose, onSaved }: { sens: Sens; onClose: () => void; onSaved: () => void }) {
  const [f, setF] = useState<any>({ sens, titre: '', auteur: '', isbn: '', usager_id: '', partenaire: '', partenaire_contact: '', reference_externe: '', date_retour_prevue: '', notes: '' })
  const [saving, setSaving] = useState(false)
  const [err, setErr] = useState('')
  const set = (k: string, v: any) => setF((p: any) => ({ ...p, [k]: v }))

  async function save() {
    setSaving(true); setErr('')
    try {
      const payload: any = { ...f }
      payload.usager_id = f.usager_id ? Number(f.usager_id) : null
      if (!payload.date_retour_prevue) delete payload.date_retour_prevue
      await api.post('/peb', payload)
      onSaved()
    } catch (e: any) {
      setErr(e?.response?.data?.detail || 'Erreur à l\'enregistrement'); setSaving(false)
    }
  }

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4" onClick={onClose}>
      <div className="bg-white rounded-xl shadow-xl w-full max-w-lg p-5" onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-lg font-bold">Demande {sens === 'sortant' ? 'sortante' : 'entrante'}</h2>
          <button onClick={onClose}><X size={20} className="text-gray-400" /></button>
        </div>
        {err && <div className="bg-red-50 border border-red-200 text-red-700 text-sm px-3 py-2 rounded-lg mb-3">{err}</div>}
        <div className="space-y-3">
          <Field label="Titre du document"><input className="input" value={f.titre} onChange={e => set('titre', e.target.value)} placeholder="Titre (ou laisser vide si lié au catalogue)" /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Auteur"><input className="input" value={f.auteur} onChange={e => set('auteur', e.target.value)} /></Field>
            <Field label="ISBN"><input className="input" value={f.isbn} onChange={e => set('isbn', e.target.value)} /></Field>
          </div>
          {sens === 'sortant'
            ? <Field label="N° usager demandeur (id)"><input className="input" value={f.usager_id} onChange={e => set('usager_id', e.target.value)} placeholder="identifiant interne de l'usager" /></Field>
            : null}
          <div className="grid grid-cols-2 gap-3">
            <Field label={sens === 'sortant' ? 'Bibliothèque fournisseuse' : 'Bibliothèque demandeuse'}><input className="input" value={f.partenaire} onChange={e => set('partenaire', e.target.value)} /></Field>
            <Field label="Contact partenaire"><input className="input" value={f.partenaire_contact} onChange={e => set('partenaire_contact', e.target.value)} /></Field>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Référence externe"><input className="input" value={f.reference_externe} onChange={e => set('reference_externe', e.target.value)} placeholder="n° Sudoc-PEB…" /></Field>
            <Field label="Retour prévu le"><input type="date" className="input" value={f.date_retour_prevue} onChange={e => set('date_retour_prevue', e.target.value)} /></Field>
          </div>
          <Field label="Notes"><textarea className="input" rows={2} value={f.notes} onChange={e => set('notes', e.target.value)} /></Field>
        </div>
        <div className="flex justify-end gap-2 mt-5">
          <button onClick={onClose} className="px-4 py-2 text-sm text-gray-600">Annuler</button>
          <button onClick={save} disabled={saving} className="px-4 py-2 bg-primary text-white rounded-lg text-sm font-semibold disabled:opacity-50">
            {saving ? 'Enregistrement…' : 'Créer la demande'}
          </button>
        </div>
      </div>
    </div>
  )
}

function Field({ label, children }: { label: string; children: any }) {
  return (
    <label className="block">
      <span className="text-xs font-semibold text-gray-500">{label}</span>
      {children}
    </label>
  )
}
