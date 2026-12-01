import { useState, useRef } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import { Tag, Plus, Edit, Trash2, X, ChevronDown, ChevronRight, Download, Upload, Save, FileText } from 'lucide-react'
import { demander, notifier } from '../lib/dialogue'

interface Terme {
  id: number; thesaurus_id: number; parent_id: number | null; niveau: number
  libelle: string; code: string; note: string; position: number; children: Terme[]
}
interface Thesaurus { id: number; nom: string; description: string; actif: boolean; created_at: string }

const inputCls = "w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary"

export default function AdminThesaurus() {
  const qc = useQueryClient()
  const [activeTab, setActiveTab] = useState<number | null>(null)
  const [newThesaurus, setNewThesaurus] = useState(false)
  const [thForm, setThForm] = useState({ nom: '', description: '' })
  const [editingThId, setEditingThId] = useState<number | null>(null)
  const fileRef = useRef<HTMLInputElement>(null)

  const { data: thesauri = [] } = useQuery<Thesaurus[]>({
    queryKey: ['thesauri'],
    queryFn: () => axios.get('/api/thesaurus').then(r => r.data),
  })

  // Auto-select first tab
  const selectedId = activeTab ?? thesauri[0]?.id ?? null

  const { data: termes = [] } = useQuery<Terme[]>({
    queryKey: ['thesaurus-termes', selectedId],
    queryFn: () => axios.get(`/api/thesaurus/${selectedId}/termes`).then(r => r.data),
    enabled: !!selectedId,
  })

  const totalTermes = (() => {
    let count = 0
    const walk = (nodes: Terme[]) => { for (const n of nodes) { count++; walk(n.children) } }
    walk(termes)
    return count
  })()

  // Thesaurus mutations
  const createThMut = useMutation({
    mutationFn: (body: { nom: string; description: string }) => axios.post('/api/thesaurus', body),
    onSuccess: (r) => { qc.invalidateQueries({ queryKey: ['thesauri'] }); setNewThesaurus(false); setActiveTab(r.data.id) },
  })
  const updateThMut = useMutation({
    mutationFn: ({ id, body }: { id: number; body: { nom: string; description: string } }) =>
      axios.put(`/api/thesaurus/${id}`, body),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['thesauri'] }); setEditingThId(null) },
  })
  const deleteThMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/thesaurus/${id}`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['thesauri'] }); setActiveTab(null) },
  })

  // Terme mutations
  const createTermeMut = useMutation({
    mutationFn: (body: { thesaurus_id: number; libelle: string; parent_id?: number | null; code?: string; note?: string }) =>
      axios.post(`/api/thesaurus/${body.thesaurus_id}/termes`, body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['thesaurus-termes'] }),
  })
  const updateTermeMut = useMutation({
    mutationFn: ({ id, body }: { id: number; body: Record<string, unknown> }) =>
      axios.put(`/api/thesaurus/termes/${id}`, body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['thesaurus-termes'] }),
  })
  const deleteTermeMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/thesaurus/termes/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['thesaurus-termes'] }),
  })

  const importMut = useMutation({
    mutationFn: (file: File) => {
      const fd = new FormData()
      fd.append('file', file)
      return axios.post(`/api/thesaurus/${selectedId}/import`, fd)
    },
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ['thesaurus-termes'] })
      notifier(`Import terminé : ${r.data.added} terme(s) ajouté(s)`, 'succes')
    },
  })

  const handleExport = (format: string) => {
    window.open(`/api/thesaurus/${selectedId}/export?format=${format}`, '_blank')
  }

  const handleImport = () => {
    fileRef.current?.click()
  }

  const onFileSelected = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (file) importMut.mutate(file)
    e.target.value = ''
  }

  return (
    <div className="p-8 max-w-5xl mx-auto">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
            <Tag size={24} className="text-primary" /> Thesaurus
          </h1>
          <p className="text-sm text-gray-400 mt-1">Vocabulaires controles pour le catalogage</p>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex items-center gap-2 border-b border-gray-100 mb-6">
        {thesauri.map(th => (
          <button key={th.id} onClick={() => { setActiveTab(th.id); setEditingThId(null) }}
            className={clsx(
              'px-4 py-2.5 text-sm font-medium border-b-2 transition-colors -mb-px',
              selectedId === th.id
                ? 'border-primary text-primary'
                : 'border-transparent text-gray-400 hover:text-gray-700',
            )}>
            {editingThId === th.id ? (
              <div className="flex items-center gap-2" onClick={e => e.stopPropagation()}>
                <input value={thForm.nom} onChange={e => setThForm(f => ({ ...f, nom: e.target.value }))}
                  className="border border-gray-200 rounded px-2 py-1 text-sm w-32 focus:outline-none focus:border-primary"
                  autoFocus onKeyDown={e => { if (e.key === 'Enter') updateThMut.mutate({ id: th.id, body: thForm }) }} />
                <button onClick={() => updateThMut.mutate({ id: th.id, body: thForm })}
                  className="text-primary hover:text-primary/80"><Save size={13} /></button>
                <button onClick={() => setEditingThId(null)} className="text-gray-400 hover:text-gray-600"><X size={13} /></button>
              </div>
            ) : (
              <span className="flex items-center gap-2">
                {th.nom}
                <button onClick={e => { e.stopPropagation(); setEditingThId(th.id); setThForm({ nom: th.nom, description: th.description }) }}
                  className="opacity-0 group-hover:opacity-100 text-gray-400 hover:text-primary p-0.5"><Edit size={11} /></button>
              </span>
            )}
          </button>
        ))}
        {newThesaurus ? (
          <div className="flex items-center gap-2 px-2">
            <input value={thForm.nom} onChange={e => setThForm(f => ({ ...f, nom: e.target.value }))}
              placeholder="Nom du thesaurus" autoFocus
              className="border border-gray-200 rounded px-2 py-1 text-sm w-40 focus:outline-none focus:border-primary"
              onKeyDown={e => { if (e.key === 'Enter' && thForm.nom.trim()) createThMut.mutate(thForm) }} />
            <button onClick={() => { if (thForm.nom.trim()) createThMut.mutate(thForm) }}
              disabled={!thForm.nom.trim()} className="text-primary hover:text-primary/80 disabled:opacity-40"><Save size={14} /></button>
            <button onClick={() => setNewThesaurus(false)} className="text-gray-400 hover:text-gray-600"><X size={14} /></button>
          </div>
        ) : (
          <button onClick={() => { setNewThesaurus(true); setThForm({ nom: '', description: '' }) }}
            className="flex items-center gap-1 px-3 py-2.5 text-sm text-gray-400 hover:text-primary">
            <Plus size={14} /> Nouveau thesaurus
          </button>
        )}
      </div>

      {selectedId && (
        <>
          {/* Toolbar */}
          <div className="flex items-center justify-between mb-4">
            <p className="text-xs text-gray-400">{totalTermes} terme{totalTermes !== 1 ? 's' : ''} au total</p>
            <div className="flex items-center gap-2">
              <input ref={fileRef} type="file" accept=".csv,.json" className="hidden" onChange={onFileSelected} />
              <button onClick={handleImport}
                className="flex items-center gap-1.5 text-xs border border-gray-200 text-gray-600 px-3 py-1.5 rounded-lg hover:bg-gray-50">
                <Upload size={13} /> Importer
              </button>
              <button onClick={() => handleExport('csv')}
                className="flex items-center gap-1.5 text-xs border border-gray-200 text-gray-600 px-3 py-1.5 rounded-lg hover:bg-gray-50">
                <Download size={13} /> CSV
              </button>
              <button onClick={() => handleExport('json')}
                className="flex items-center gap-1.5 text-xs border border-gray-200 text-gray-600 px-3 py-1.5 rounded-lg hover:bg-gray-50">
                <FileText size={13} /> JSON
              </button>
              <button onClick={async () => { if (await demander('Supprimer ce thesaurus et tous ses termes ?')) deleteThMut.mutate(selectedId) }}
                className="flex items-center gap-1.5 text-xs border border-red-200 text-red-500 px-3 py-1.5 rounded-lg hover:bg-red-50">
                <Trash2 size={13} /> Supprimer
              </button>
            </div>
          </div>

          {/* Tree */}
          <div className="bg-white rounded-2xl shadow-card border border-gray-100 p-5">
            <TermeTree
              nodes={termes}
              thesaurusId={selectedId}
              depth={0}
              onCreate={(parentId, libelle, code, note) => createTermeMut.mutate({
                thesaurus_id: selectedId, libelle, parent_id: parentId, code, note,
              })}
              onUpdate={(id, body) => updateTermeMut.mutate({ id, body })}
              onDelete={async id => { if (await demander('Supprimer ce terme et ses sous-termes ?')) deleteTermeMut.mutate(id) }}
            />
            <AddTermeInline
              depth={0}
              onAdd={(libelle, code, note) => createTermeMut.mutate({
                thesaurus_id: selectedId, libelle, parent_id: null, code, note,
              })}
            />
          </div>
        </>
      )}

      {!selectedId && thesauri.length === 0 && (
        <div className="py-16 text-center text-gray-300 text-sm">
          <Tag size={40} className="mx-auto mb-3 opacity-30" />
          Aucun thesaurus. Commencez par en creer un.
        </div>
      )}
    </div>
  )
}


function TermeTree({
  nodes, thesaurusId, depth, onCreate, onUpdate, onDelete,
}: {
  nodes: Terme[]; thesaurusId: number; depth: number
  onCreate: (parentId: number | null, libelle: string, code: string, note: string) => void
  onUpdate: (id: number, body: Record<string, unknown>) => void
  onDelete: (id: number) => void
}) {
  return (
    <div className={depth > 0 ? 'ml-6 border-l border-gray-100 pl-3' : ''}>
      {nodes.map(node => (
        <TermeNode key={node.id} node={node} thesaurusId={thesaurusId} depth={depth}
          onCreate={onCreate} onUpdate={onUpdate} onDelete={onDelete} />
      ))}
    </div>
  )
}


function TermeNode({
  node, thesaurusId, depth, onCreate, onUpdate, onDelete,
}: {
  node: Terme; thesaurusId: number; depth: number
  onCreate: (parentId: number | null, libelle: string, code: string, note: string) => void
  onUpdate: (id: number, body: Record<string, unknown>) => void
  onDelete: (id: number) => void
}) {
  const [expanded, setExpanded] = useState(true)
  const [editing, setEditing] = useState(false)
  const [editForm, setEditForm] = useState({ libelle: node.libelle, code: node.code, note: node.note })
  const hasChildren = node.children && node.children.length > 0
  const canAddChild = node.niveau < 3

  return (
    <div className="mb-0.5">
      <div className="flex items-center gap-2 py-1.5 px-2 rounded-lg hover:bg-gray-50 group">
        {/* Expand/collapse */}
        <button onClick={() => setExpanded(o => !o)} className="w-5 h-5 flex items-center justify-center shrink-0">
          {hasChildren ? (
            expanded ? <ChevronDown size={14} className="text-gray-400" /> : <ChevronRight size={14} className="text-gray-400" />
          ) : (
            <span className="w-1.5 h-1.5 rounded-full bg-gray-200" />
          )}
        </button>

        {editing ? (
          <div className="flex-1 flex items-center gap-2">
            <input value={editForm.libelle} onChange={e => setEditForm(f => ({ ...f, libelle: e.target.value }))}
              className="border border-gray-200 rounded px-2 py-1 text-sm flex-1 focus:outline-none focus:border-primary" autoFocus
              onKeyDown={e => { if (e.key === 'Enter') { onUpdate(node.id, editForm); setEditing(false) } }} />
            <input value={editForm.code} onChange={e => setEditForm(f => ({ ...f, code: e.target.value }))}
              placeholder="Code" className="border border-gray-200 rounded px-2 py-1 text-sm w-20 focus:outline-none focus:border-primary" />
            <input value={editForm.note} onChange={e => setEditForm(f => ({ ...f, note: e.target.value }))}
              placeholder="Note" className="border border-gray-200 rounded px-2 py-1 text-sm w-40 focus:outline-none focus:border-primary" />
            <button onClick={() => { onUpdate(node.id, editForm); setEditing(false) }} className="text-primary"><Save size={14} /></button>
            <button onClick={() => setEditing(false)} className="text-gray-400"><X size={14} /></button>
          </div>
        ) : (
          <>
            <span className={clsx('text-sm font-medium text-gray-800', depth === 0 && 'font-semibold')}>{node.libelle}</span>
            {node.code && <span className="text-[10px] text-gray-400 bg-gray-50 px-1.5 py-0.5 rounded">{node.code}</span>}
            {node.note && <span className="text-[10px] text-gray-400 italic hidden group-hover:inline">{node.note}</span>}
            <div className="ml-auto flex items-center gap-0.5 opacity-0 group-hover:opacity-100 transition-opacity">
              {canAddChild && (
                <AddChildButton onAdd={(libelle, code, note) => onCreate(node.id, libelle, code, note)} />
              )}
              <button onClick={() => { setEditing(true); setEditForm({ libelle: node.libelle, code: node.code, note: node.note }) }}
                className="p-1 rounded hover:bg-gray-100 text-gray-400 hover:text-primary"><Edit size={13} /></button>
              <button onClick={() => onDelete(node.id)}
                className="p-1 rounded hover:bg-red-50 text-gray-400 hover:text-red-500"><Trash2 size={13} /></button>
            </div>
          </>
        )}
      </div>

      {expanded && hasChildren && (
        <TermeTree nodes={node.children} thesaurusId={thesaurusId} depth={depth + 1}
          onCreate={onCreate} onUpdate={onUpdate} onDelete={onDelete} />
      )}

      {expanded && canAddChild && hasChildren && (
        <div className="ml-6 border-l border-gray-100 pl-3">
          <AddTermeInline depth={depth + 1}
            onAdd={(libelle, code, note) => onCreate(node.id, libelle, code, note)} />
        </div>
      )}
    </div>
  )
}


function AddTermeInline({ depth, onAdd }: {
  depth: number
  onAdd: (libelle: string, code: string, note: string) => void
}) {
  const [open, setOpen] = useState(false)
  const [form, setForm] = useState({ libelle: '', code: '', note: '' })

  if (!open) {
    return (
      <button onClick={() => setOpen(true)}
        className="flex items-center gap-1.5 text-xs text-gray-400 hover:text-primary py-1.5 px-2 rounded-lg hover:bg-gray-50 mt-0.5">
        <Plus size={12} /> Ajouter {depth === 0 ? 'un terme' : 'un sous-terme'}
      </button>
    )
  }

  return (
    <div className="flex items-center gap-2 py-1.5 px-2 mt-0.5">
      <input value={form.libelle} onChange={e => setForm(f => ({ ...f, libelle: e.target.value }))}
        placeholder="Libelle" autoFocus
        className="border border-gray-200 rounded px-2 py-1 text-sm flex-1 focus:outline-none focus:border-primary"
        onKeyDown={e => {
          if (e.key === 'Enter' && form.libelle.trim()) {
            onAdd(form.libelle.trim(), form.code.trim(), form.note.trim())
            setForm({ libelle: '', code: '', note: '' })
          }
          if (e.key === 'Escape') setOpen(false)
        }} />
      <input value={form.code} onChange={e => setForm(f => ({ ...f, code: e.target.value }))}
        placeholder="Code" className="border border-gray-200 rounded px-2 py-1 text-sm w-20 focus:outline-none focus:border-primary" />
      <button onClick={() => {
        if (form.libelle.trim()) {
          onAdd(form.libelle.trim(), form.code.trim(), form.note.trim())
          setForm({ libelle: '', code: '', note: '' })
        }
      }} disabled={!form.libelle.trim()} className="text-primary disabled:opacity-40"><Save size={14} /></button>
      <button onClick={() => { setOpen(false); setForm({ libelle: '', code: '', note: '' }) }} className="text-gray-400"><X size={14} /></button>
    </div>
  )
}


function AddChildButton({ onAdd }: { onAdd: (libelle: string, code: string, note: string) => void }) {
  const [open, setOpen] = useState(false)
  const [form, setForm] = useState({ libelle: '', code: '', note: '' })

  if (!open) {
    return (
      <button onClick={() => setOpen(true)}
        className="p-1 rounded hover:bg-gray-100 text-gray-400 hover:text-green-600" title="Ajouter un sous-terme">
        <Plus size={13} />
      </button>
    )
  }

  return (
    <div className="flex items-center gap-1" onClick={e => e.stopPropagation()}>
      <input value={form.libelle} onChange={e => setForm(f => ({ ...f, libelle: e.target.value }))}
        placeholder="Sous-terme" autoFocus
        className="border border-gray-200 rounded px-2 py-1 text-xs w-32 focus:outline-none focus:border-primary"
        onKeyDown={e => {
          if (e.key === 'Enter' && form.libelle.trim()) {
            onAdd(form.libelle.trim(), form.code.trim(), form.note.trim())
            setForm({ libelle: '', code: '', note: '' }); setOpen(false)
          }
          if (e.key === 'Escape') setOpen(false)
        }} />
      <button onClick={() => {
        if (form.libelle.trim()) { onAdd(form.libelle.trim(), form.code.trim(), form.note.trim()); setOpen(false) }
      }} className="text-primary"><Save size={12} /></button>
      <button onClick={() => setOpen(false)} className="text-gray-400"><X size={12} /></button>
    </div>
  )
}
