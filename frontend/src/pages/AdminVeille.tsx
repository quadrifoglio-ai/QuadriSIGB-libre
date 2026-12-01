import { useEffect, useState } from 'react'
import { Plus, Trash2, Edit2, Save, X, FileText, FolderOpen, Loader2, AlertTriangle, Eye } from 'lucide-react'
import { api } from '../lib/api'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'
import { demander } from '../lib/dialogue'

type Statut = 'brouillon' | 'publie' | 'archive'

interface Dossier {
  id: number
  code: string
  nom: string
  description?: string
  couleur?: string
  icone?: string
  ordre: number
  actif: boolean
}

interface Actualite {
  id: number
  titre: string
  resume?: string
  contenu?: string
  sources?: { url: string; titre?: string; date?: string }[]
  date_publication: string
  region_code?: string
  dossier_id?: number
  sous_thematique_id?: number
  dossier_nom?: string
  sous_thematique_nom?: string
  statut: Statut
  image_url?: string
  public_freemium: boolean
}

const STATUT_LABELS: Record<Statut, string> = {
  brouillon: 'Brouillon',
  publie: 'Publié',
  archive: 'Archivé',
}

export default function AdminVeille() {
  const [tab, setTab] = useState<'actualites' | 'dossiers'>('actualites')
  return (
    <div className="p-6 max-w-6xl">
      <h1 className="text-xl font-semibold text-gray-900 mb-1">Veille : Actualités et dossiers</h1>
      <p className="text-sm text-gray-500 mb-4">
        Module de publication de fil de veille : actualités courtes, classées par dossiers thématiques et régions, avec filtrage et recherche pour le public.
      </p>
      <div className="flex gap-2 border-b border-gray-200 mb-5">
        <TabButton active={tab === 'actualites'} onClick={() => setTab('actualites')} icon={<FileText size={14} />}>
          Actualités
        </TabButton>
        <TabButton active={tab === 'dossiers'} onClick={() => setTab('dossiers')} icon={<FolderOpen size={14} />}>
          Dossiers thématiques
        </TabButton>
      </div>
      {tab === 'actualites' ? <ActualitesPanel /> : <DossiersPanel />}
    </div>
  )
}

function TabButton({ active, onClick, icon, children }: { active: boolean; onClick: () => void; icon: React.ReactNode; children: React.ReactNode }) {
  return (
    <button
      onClick={onClick}
      className={`px-4 py-2 text-sm font-medium flex items-center gap-2 border-b-2 -mb-px transition ${
        active ? 'border-primary text-primary' : 'border-transparent text-gray-500 hover:text-gray-800'
      }`}
    >
      {icon} {children}
    </button>
  )
}

// ─────────── Dossiers ───────────

function DossiersPanel() {
  const [items, setItems] = useState<Dossier[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [editing, setEditing] = useState<Dossier | null>(null)
  const sDos = useSort<Dossier>(items)

  const load = async () => {
    setLoading(true)
    try {
      const r = await api.get<Dossier[]>('/admin/veille/dossiers')
      setItems(r.data)
      setError(null)
    } catch (e: any) {
      setError(e?.response?.data?.detail || e?.message || 'Erreur de chargement')
    } finally {
      setLoading(false)
    }
  }
  useEffect(() => { load() }, [])

  const save = async (d: Dossier) => {
    if (d.id) await api.put(`/admin/veille/dossiers/${d.id}`, d)
    else await api.post('/admin/veille/dossiers', d)
    setEditing(null)
    load()
  }
  const remove = async (id: number) => {
    if (!await demander('Supprimer ce dossier ? Les actualités rattachées resteront mais sans dossier.')) return
    await api.delete(`/admin/veille/dossiers/${id}`)
    load()
  }

  if (loading) return <div className="text-sm text-gray-500"><Loader2 className="inline animate-spin mr-2" size={14} />Chargement…</div>
  if (error) return <ErrorBox msg={error} />

  return (
    <div>
      <div className="flex justify-end mb-3">
        <button
          onClick={() => setEditing({ id: 0, code: '', nom: '', ordre: 0, actif: true })}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-primary text-white text-sm font-medium rounded-lg hover:bg-primary/90"
        >
          <Plus size={14} /> Nouveau dossier
        </button>
      </div>
      <table className="w-full text-sm bg-white rounded-xl overflow-hidden border border-gray-200">
        <thead className="bg-gray-50 text-xs uppercase text-gray-500">
          <tr>
            <SortHeader label="Ordre" sortKey="ordre" sort={sDos.sort} onSort={sDos.toggle} className="text-left px-3 py-2.5" />
            <SortHeader label="Code" sortKey="code" sort={sDos.sort} onSort={sDos.toggle} className="text-left px-3 py-2.5" />
            <SortHeader label="Nom" sortKey="nom" sort={sDos.sort} onSort={sDos.toggle} className="text-left px-3 py-2.5" />
            <SortHeader label="Couleur" sortKey="couleur" sort={sDos.sort} onSort={sDos.toggle} className="text-left px-3 py-2.5" />
            <SortHeader label="État" sortKey="actif" sort={sDos.sort} onSort={sDos.toggle} className="text-left px-3 py-2.5" />
            <th></th>
          </tr>
        </thead>
        <tbody>
          {sDos.sorted.map(d => (
            <tr key={d.id} className="border-t border-gray-100">
              <td className="px-3 py-2 text-gray-500">{d.ordre}</td>
              <td className="px-3 py-2 font-mono text-xs text-gray-700">{d.code}</td>
              <td className="px-3 py-2 font-medium text-gray-900">{d.nom}</td>
              <td className="px-3 py-2">{d.couleur && <span className="inline-block w-4 h-4 rounded" style={{ background: d.couleur }} />}</td>
              <td className="px-3 py-2">
                {d.actif
                  ? <span className="text-xs text-emerald-700 font-medium">Actif</span>
                  : <span className="text-xs text-gray-400">Inactif</span>}
              </td>
              <td className="px-3 py-2 text-right">
                <button onClick={() => setEditing(d)} className="text-gray-500 hover:text-primary p-1"><Edit2 size={14} /></button>
                <button onClick={() => remove(d.id)} className="text-gray-500 hover:text-red-600 p-1 ml-1"><Trash2 size={14} /></button>
              </td>
            </tr>
          ))}
          {items.length === 0 && (
            <tr><td colSpan={6} className="px-3 py-6 text-center text-gray-400 text-sm">Aucun dossier : créer le premier pour commencer.</td></tr>
          )}
        </tbody>
      </table>
      {editing && <DossierEditor value={editing} onCancel={() => setEditing(null)} onSave={save} />}
    </div>
  )
}

function DossierEditor({ value, onCancel, onSave }: { value: Dossier; onCancel: () => void; onSave: (d: Dossier) => void }) {
  const [d, setD] = useState<Dossier>(value)
  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
      <div className="bg-white rounded-2xl p-6 max-w-lg w-full">
        <h2 className="text-lg font-semibold mb-4">{d.id ? 'Modifier le dossier' : 'Nouveau dossier'}</h2>
        <div className="space-y-3">
          <Field label="Code (slug)"><input className="input" value={d.code} onChange={e => setD({ ...d, code: e.target.value })} /></Field>
          <Field label="Nom"><input className="input" value={d.nom} onChange={e => setD({ ...d, nom: e.target.value })} /></Field>
          <Field label="Description"><textarea className="input" rows={3} value={d.description || ''} onChange={e => setD({ ...d, description: e.target.value })} /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Couleur (hex)"><input className="input" value={d.couleur || ''} onChange={e => setD({ ...d, couleur: e.target.value })} placeholder="#1D6A96" /></Field>
            <Field label="Ordre"><input className="input" type="number" value={d.ordre} onChange={e => setD({ ...d, ordre: parseInt(e.target.value) || 0 })} /></Field>
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={d.actif} onChange={e => setD({ ...d, actif: e.target.checked })} />
            Actif (visible côté public)
          </label>
        </div>
        <div className="flex justify-end gap-2 mt-5">
          <button onClick={onCancel} className="px-4 py-2 text-sm text-gray-600 hover:text-gray-900"><X size={14} className="inline mr-1" /> Annuler</button>
          <button onClick={() => onSave(d)} className="px-4 py-2 bg-primary text-white text-sm font-medium rounded-lg"><Save size={14} className="inline mr-1" /> Enregistrer</button>
        </div>
      </div>
    </div>
  )
}

// ─────────── Actualités ───────────

function ActualitesPanel() {
  const [items, setItems] = useState<Actualite[]>([])
  const [dossiers, setDossiers] = useState<Dossier[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [filterStatut, setFilterStatut] = useState<string>('')
  const [editing, setEditing] = useState<Partial<Actualite> | null>(null)
  const sAct = useSort<Actualite>(items)

  const load = async () => {
    setLoading(true)
    try {
      const params = filterStatut ? `?statut=${filterStatut}` : ''
      const [a, d] = await Promise.all([
        api.get<Actualite[]>(`/admin/veille/actualites${params}`),
        api.get<Dossier[]>('/admin/veille/dossiers'),
      ])
      setItems(a.data)
      setDossiers(d.data)
      setError(null)
    } catch (e: any) {
      setError(e?.response?.data?.detail || e?.message || 'Erreur de chargement')
    } finally {
      setLoading(false)
    }
  }
  useEffect(() => { load() }, [filterStatut])

  const save = async (a: Partial<Actualite>) => {
    const payload = {
      titre: a.titre || '',
      resume: a.resume || null,
      contenu: a.contenu || null,
      sources: a.sources || [],
      date_publication: a.date_publication || null,
      region_code: a.region_code || null,
      dossier_id: a.dossier_id || null,
      sous_thematique_id: a.sous_thematique_id || null,
      statut: a.statut || 'brouillon',
      image_url: a.image_url || null,
      public_freemium: a.public_freemium ?? true,
    }
    if (a.id) await api.put(`/admin/veille/actualites/${a.id}`, payload)
    else await api.post('/admin/veille/actualites', payload)
    setEditing(null)
    load()
  }
  const remove = async (id: number) => {
    if (!await demander('Supprimer définitivement cette actualité ?')) return
    await api.delete(`/admin/veille/actualites/${id}`)
    load()
  }

  if (loading) return <div className="text-sm text-gray-500"><Loader2 className="inline animate-spin mr-2" size={14} />Chargement…</div>
  if (error) return <ErrorBox msg={error} />

  return (
    <div>
      <div className="flex justify-between items-center mb-3">
        <select value={filterStatut} onChange={e => setFilterStatut(e.target.value)} className="text-sm border border-gray-200 rounded-lg px-3 py-1.5">
          <option value="">Tous les statuts</option>
          <option value="brouillon">Brouillons</option>
          <option value="publie">Publiés</option>
          <option value="archive">Archivés</option>
        </select>
        <button
          onClick={() => setEditing({ titre: '', statut: 'brouillon', public_freemium: true, sources: [] })}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-primary text-white text-sm font-medium rounded-lg hover:bg-primary/90"
        >
          <Plus size={14} /> Nouvelle actualité
        </button>
      </div>
      <table className="w-full text-sm bg-white rounded-xl overflow-hidden border border-gray-200">
        <thead className="bg-gray-50 text-xs uppercase text-gray-500">
          <tr>
            <SortHeader label="Date" sortKey="date_publication" sort={sAct.sort} onSort={sAct.toggle} className="text-left px-3 py-2.5" />
            <SortHeader label="Titre" sortKey="titre" sort={sAct.sort} onSort={sAct.toggle} className="text-left px-3 py-2.5" />
            <SortHeader label="Dossier" sortKey="dossier_nom" sort={sAct.sort} onSort={sAct.toggle} className="text-left px-3 py-2.5" />
            <SortHeader label="Région" sortKey="region_code" sort={sAct.sort} onSort={sAct.toggle} className="text-left px-3 py-2.5" />
            <SortHeader label="Statut" sortKey="statut" sort={sAct.sort} onSort={sAct.toggle} className="text-left px-3 py-2.5" />
            <th></th>
          </tr>
        </thead>
        <tbody>
          {sAct.sorted.map(a => (
            <tr key={a.id} className="border-t border-gray-100">
              <td className="px-3 py-2 text-gray-500 whitespace-nowrap">{new Date(a.date_publication).toLocaleDateString('fr-FR')}</td>
              <td className="px-3 py-2 font-medium text-gray-900">{a.titre}</td>
              <td className="px-3 py-2 text-gray-600">{a.dossier_nom || ''}</td>
              <td className="px-3 py-2 text-gray-600">{a.region_code || ''}</td>
              <td className="px-3 py-2">
                <StatutBadge statut={a.statut} />
              </td>
              <td className="px-3 py-2 text-right whitespace-nowrap">
                {a.statut === 'publie' && (
                  <a href={`/veille/${a.id}`} target="_blank" rel="noopener noreferrer" className="text-gray-500 hover:text-primary p-1"><Eye size={14} /></a>
                )}
                <button onClick={() => setEditing(a)} className="text-gray-500 hover:text-primary p-1"><Edit2 size={14} /></button>
                <button onClick={() => remove(a.id)} className="text-gray-500 hover:text-red-600 p-1 ml-1"><Trash2 size={14} /></button>
              </td>
            </tr>
          ))}
          {items.length === 0 && (
            <tr><td colSpan={6} className="px-3 py-6 text-center text-gray-400 text-sm">Aucune actualité.</td></tr>
          )}
        </tbody>
      </table>
      {editing && <ActualiteEditor value={editing} dossiers={dossiers} onCancel={() => setEditing(null)} onSave={save} />}
    </div>
  )
}

function ActualiteEditor({ value, dossiers, onCancel, onSave }: { value: Partial<Actualite>; dossiers: Dossier[]; onCancel: () => void; onSave: (a: Partial<Actualite>) => void }) {
  const [a, setA] = useState<Partial<Actualite>>(value)
  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
      <div className="bg-white rounded-2xl p-6 max-w-2xl w-full max-h-[90vh] overflow-y-auto">
        <h2 className="text-lg font-semibold mb-4">{a.id ? 'Modifier l\'actualité' : 'Nouvelle actualité'}</h2>
        <div className="space-y-3">
          <Field label="Titre"><input className="input" value={a.titre || ''} onChange={e => setA({ ...a, titre: e.target.value })} /></Field>
          <Field label="Résumé (2-3 phrases)"><textarea className="input" rows={3} value={a.resume || ''} onChange={e => setA({ ...a, resume: e.target.value })} /></Field>
          <Field label="Contenu (HTML autorisé)"><textarea className="input" rows={6} value={a.contenu || ''} onChange={e => setA({ ...a, contenu: e.target.value })} /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Dossier">
              <select className="input" value={a.dossier_id || ''} onChange={e => setA({ ...a, dossier_id: e.target.value ? parseInt(e.target.value) : undefined })}>
                <option value="">Aucun</option>
                {dossiers.map(d => <option key={d.id} value={d.id}>{d.nom}</option>)}
              </select>
            </Field>
            <Field label="Région (code INSEE ou FR / EU)">
              <input className="input" value={a.region_code || ''} onChange={e => setA({ ...a, region_code: e.target.value })} placeholder="FR, IDF, ARA…" />
            </Field>
          </div>
          <Field label="Date de publication">
            <input className="input" type="datetime-local" value={a.date_publication ? a.date_publication.slice(0, 16) : ''} onChange={e => setA({ ...a, date_publication: e.target.value })} />
          </Field>
          <Field label="URL image illustration"><input className="input" value={a.image_url || ''} onChange={e => setA({ ...a, image_url: e.target.value })} placeholder="https://…" /></Field>
          <Field label="Sources (une URL par ligne)">
            <textarea
              className="input"
              rows={3}
              value={(a.sources || []).map(s => s.url).join('\n')}
              onChange={e => setA({ ...a, sources: e.target.value.split('\n').filter(l => l.trim()).map(url => ({ url: url.trim() })) })}
            />
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Statut">
              <select className="input" value={a.statut || 'brouillon'} onChange={e => setA({ ...a, statut: e.target.value as Statut })}>
                <option value="brouillon">Brouillon</option>
                <option value="publie">Publié</option>
                <option value="archive">Archivé</option>
              </select>
            </Field>
            <label className="flex items-center gap-2 text-sm pt-7">
              <input type="checkbox" checked={a.public_freemium ?? true} onChange={e => setA({ ...a, public_freemium: e.target.checked })} />
              Accessible aux non-abonnés
            </label>
          </div>
        </div>
        <div className="flex justify-end gap-2 mt-5">
          <button onClick={onCancel} className="px-4 py-2 text-sm text-gray-600 hover:text-gray-900"><X size={14} className="inline mr-1" /> Annuler</button>
          <button onClick={() => onSave(a)} className="px-4 py-2 bg-primary text-white text-sm font-medium rounded-lg"><Save size={14} className="inline mr-1" /> Enregistrer</button>
        </div>
      </div>
    </div>
  )
}

function StatutBadge({ statut }: { statut: Statut }) {
  const styles = {
    brouillon: 'bg-gray-100 text-gray-600',
    publie: 'bg-emerald-100 text-emerald-700',
    archive: 'bg-amber-100 text-amber-700',
  }
  return <span className={`inline-block text-xs font-medium px-2 py-0.5 rounded-full ${styles[statut]}`}>{STATUT_LABELS[statut]}</span>
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="block text-xs font-medium text-gray-600 mb-1">{label}</span>
      {children}
    </label>
  )
}

function ErrorBox({ msg }: { msg: string }) {
  return <div className="bg-red-50 border border-red-200 rounded-lg p-3 text-red-700 text-sm flex items-center gap-2"><AlertTriangle size={14} /> {msg}</div>
}
