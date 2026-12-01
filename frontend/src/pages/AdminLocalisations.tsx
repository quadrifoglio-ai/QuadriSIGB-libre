import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Plus, Trash2, MapPin, Building2, Pencil, Check, X, CornerDownRight, FolderTree } from 'lucide-react'

interface Site { id: number; nom: string; code: string }
interface Noeud {
  id: number; site_id: number; parent_id: number | null
  code: string; libelle: string; position: number; profondeur: number; path: string; actif: number
  enfants: Noeud[]
}

export default function AdminLocalisations() {
  const qc = useQueryClient()
  const [siteId, setSiteId] = useState<number | ''>('')
  const [error, setError] = useState('')
  const [newRoot, setNewRoot] = useState('')

  const { data: sites = [] } = useQuery<Site[]>({
    queryKey: ['sites'],
    queryFn: () => axios.get('/api/sites').then(r => r.data),
  })

  const { data, refetch } = useQuery<{ arbre: Noeud[]; noeuds: Noeud[] }>({
    queryKey: ['localisations-tree', siteId || null],
    queryFn: () => axios.get('/api/localisations', { params: { site_id: siteId } }).then(r => r.data),
    enabled: !!siteId,
  })
  const arbre = data?.arbre ?? []
  const noeuds = data?.noeuds ?? []

  const onErr = (e: any) => setError(e.response?.data?.detail ?? 'Erreur')
  const ok = () => { setError(''); refetch(); qc.invalidateQueries({ queryKey: ['localisations-tree'] }) }

  const createMut = useMutation({
    mutationFn: (d: { site_id: number; parent_id: number | null; libelle: string }) =>
      axios.post('/api/localisations', d),
    onSuccess: ok, onError: onErr,
  })
  const updateMut = useMutation({
    mutationFn: ({ id, body }: { id: number; body: any }) => axios.put(`/api/localisations/${id}`, body),
    onSuccess: ok, onError: onErr,
  })
  const deleteMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/localisations/${id}`),
    onSuccess: ok, onError: onErr,
  })

  return (
    <div className="p-8 max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
          <FolderTree size={22} className="text-primary" /> Localisations
        </h1>
        <p className="text-sm text-gray-400 mt-1">
          Arborescence des localisations par bibliothèque, sur autant de niveaux que nécessaire.
          Les exemplaires sont rattachés au nœud le plus fin.
        </p>
      </div>

      {/* Sélecteur de site */}
      <div className="flex items-center gap-2">
        <Building2 size={16} className="text-gray-400" />
        <select value={siteId} onChange={e => { setSiteId(e.target.value ? Number(e.target.value) : ''); setError('') }}
          className="border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30">
          <option value="">Choisir une bibliothèque</option>
          {sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
        </select>
      </div>

      {error && (
        <div className="bg-red-50 border border-red-200 text-red-600 text-sm rounded-lg px-3 py-2">{error}</div>
      )}

      {siteId && (
        <div className="bg-white rounded-2xl border border-gray-200 p-5 space-y-1">
          {arbre.length === 0 && <p className="text-sm text-gray-400 py-4">Aucune localisation. Ajoutez une racine ci-dessous.</p>}
          {arbre.map(n => (
            <NoeudRow key={n.id} noeud={n} noeuds={noeuds}
              onCreate={(parent_id, libelle) => createMut.mutate({ site_id: Number(siteId), parent_id, libelle })}
              onRename={(id, libelle) => updateMut.mutate({ id, body: { libelle } })}
              onMove={(id, parent_id) => updateMut.mutate({ id, body: { parent_id, move: true } })}
              onDelete={id => deleteMut.mutate(id)} />
          ))}

          {/* Ajouter une racine */}
          <div className="flex items-center gap-2 pt-3 mt-2 border-t border-gray-100">
            <input value={newRoot} onChange={e => setNewRoot(e.target.value)}
              placeholder="Nouvelle localisation racine (ex. Adulte, Jeunesse, Magasins…)"
              className="flex-1 border border-gray-200 rounded-lg px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
            <button disabled={!newRoot.trim()}
              onClick={() => { createMut.mutate({ site_id: Number(siteId), parent_id: null, libelle: newRoot.trim() }); setNewRoot('') }}
              className="flex items-center gap-1.5 bg-primary text-white px-3 py-1.5 rounded-lg text-sm hover:bg-primary/90 disabled:opacity-40">
              <Plus size={14} /> Racine
            </button>
          </div>
        </div>
      )}
    </div>
  )
}

function NoeudRow({ noeud, noeuds, onCreate, onRename, onMove, onDelete }: {
  noeud: Noeud; noeuds: Noeud[]
  onCreate: (parentId: number, libelle: string) => void
  onRename: (id: number, libelle: string) => void
  onMove: (id: number, parentId: number | null) => void
  onDelete: (id: number) => void
}) {
  const [editing, setEditing] = useState(false)
  const [label, setLabel] = useState(noeud.libelle)
  const [adding, setAdding] = useState(false)
  const [childLabel, setChildLabel] = useState('')
  const [moving, setMoving] = useState(false)

  // Parents candidats : tous les nœuds sauf soi-même et ses descendants (anti-cycle)
  const candidats = noeuds.filter(n => n.id !== noeud.id && !n.path.startsWith(noeud.path))

  return (
    <div style={{ marginLeft: (noeud.profondeur - 1) * 18 }}>
      <div className="flex items-center gap-1.5 py-1 group">
        <CornerDownRight size={13} className={noeud.profondeur > 1 ? 'text-gray-300' : 'text-transparent'} />
        {editing ? (
          <>
            <input value={label} onChange={e => setLabel(e.target.value)} autoFocus
              className="border border-gray-200 rounded px-2 py-0.5 text-sm" />
            <button onClick={() => { onRename(noeud.id, label.trim()); setEditing(false) }} className="text-green-600"><Check size={14} /></button>
            <button onClick={() => { setLabel(noeud.libelle); setEditing(false) }} className="text-gray-400"><X size={14} /></button>
          </>
        ) : (
          <>
            <MapPin size={13} className="text-primary/60" />
            <span className="text-sm text-gray-800">{noeud.libelle}</span>
            {noeud.code ? <span className="text-xs text-gray-400">[{noeud.code}]</span> : null}
            <div className="ml-auto flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
              <button title="Ajouter une sous-localisation" onClick={() => setAdding(!adding)} className="p-1 rounded hover:bg-primary/5 text-gray-400 hover:text-primary"><Plus size={13} /></button>
              <button title="Renommer" onClick={() => setEditing(true)} className="p-1 rounded hover:bg-gray-100 text-gray-400 hover:text-gray-700"><Pencil size={12} /></button>
              <button title="Déplacer" onClick={() => setMoving(!moving)} className="p-1 rounded hover:bg-gray-100 text-gray-400 hover:text-gray-700"><CornerDownRight size={12} /></button>
              <button title="Supprimer" onClick={() => onDelete(noeud.id)} className="p-1 rounded hover:bg-red-50 text-gray-300 hover:text-red-400"><Trash2 size={12} /></button>
            </div>
          </>
        )}
      </div>

      {moving && (
        <div className="flex items-center gap-2 py-1 pl-6 text-xs">
          <span className="text-gray-400">Déplacer sous :</span>
          <select defaultValue="" onChange={e => { onMove(noeud.id, e.target.value === 'root' ? null : Number(e.target.value)); setMoving(false) }}
            className="border border-gray-200 rounded px-2 py-1">
            <option value="" disabled>Choisir</option>
            <option value="root">(racine)</option>
            {candidats.map(c => <option key={c.id} value={c.id}>{'· '.repeat(c.profondeur - 1)}{c.libelle}</option>)}
          </select>
        </div>
      )}

      {adding && (
        <div className="flex items-center gap-2 py-1 pl-6">
          <input value={childLabel} onChange={e => setChildLabel(e.target.value)} autoFocus
            placeholder="Sous-localisation…" className="border border-gray-200 rounded px-2 py-0.5 text-sm" />
          <button onClick={() => { if (childLabel.trim()) { onCreate(noeud.id, childLabel.trim()); setChildLabel(''); setAdding(false) } }} className="text-green-600"><Check size={14} /></button>
          <button onClick={() => { setChildLabel(''); setAdding(false) }} className="text-gray-400"><X size={14} /></button>
        </div>
      )}

      {noeud.enfants?.map(c => (
        <NoeudRow key={c.id} noeud={c} noeuds={noeuds} onCreate={onCreate} onRename={onRename} onMove={onMove} onDelete={onDelete} />
      ))}
    </div>
  )
}
