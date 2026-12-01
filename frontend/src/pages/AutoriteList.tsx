import { useState } from 'react'
import { demander, notifier, saisir } from '../lib/dialogue'
import { messageErreur } from '../lib/acquisitions'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import axios from 'axios'
import { clsx } from 'clsx'
import { useSort } from '../hooks/useSort'
import SortHeader from '../components/SortHeader'
import { Plus, Search, BookOpen, Trash2, ChevronRight, RefreshCw, Code2, X, Download } from 'lucide-react'
import { useSelection } from "../contexts/SelectionContext"
import PanierBar from "../components/PanierBar"
import { RowMenu } from "../components/ContextMenu"
import { TYPES_AUTORITE, TypeAutorite } from '../lib/unimarc_autorites'

interface Autorite {
  id: number
  type_autorite: TypeAutorite
  statut: string
  forme_retenue: string
  idref?: string
  isni?: string
  created_at: string
}

const TYPE_COLORS: Record<string, string> = {
  NP:  'bg-blue-100 text-blue-700',
  NCA: 'bg-purple-100 text-purple-700',
  NG:  'bg-green-100 text-green-700',
  NF:  'bg-cyan-100 text-cyan-700',
  TU:  'bg-orange-100 text-orange-700',
  NT:  'bg-pink-100 text-pink-700',
  VM:  'bg-yellow-100 text-yellow-700',
  SF:  'bg-gray-100 text-gray-600',
  SC:  'bg-red-100 text-red-700',
}

export default function AutoriteList() {
  const nav = useNavigate()
  const qc = useQueryClient()
  const { toggle, isSelected, setType } = useSelection()
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useState(() => setType('autorite'))
  const [q, setQ] = useState('')
  const [typeFilter, setTypeFilter] = useState('')
  const [page, setPage] = useState(0)
  const [rawAutorite, setRawAutorite] = useState<{id: number; forme_retenue: string; raw: string} | null>(null)

  const showRaw = async (a: Autorite) => {
    const r = await axios.get(`/api/autorites/${a.id}/raw`)
    setRawAutorite({ id: a.id, forme_retenue: a.forme_retenue || `#${a.id}`, raw: r.data.raw })
  }
  const LIMIT = 50

  const { data, isLoading } = useQuery({
    queryKey: ['autorites', q, typeFilter, page],
    queryFn: () => axios.get('/api/autorites', {
      params: { q: q || '*', type_autorite: typeFilter, statut: 'actives', limit: LIMIT, offset: page * LIMIT }
    }).then(r => r.data),
    placeholderData: (prev) => prev,
  })

  const deleteMutation = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/autorites/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['autorites'] }),
  })

  const createMutation = useMutation({
    mutationFn: (type: TypeAutorite) => axios.post('/api/autorites', {
      type_autorite: type, statut: 'validee', zones: []
    }).then(r => r.data),
    onSuccess: (a) => nav(`/autorites/${a.id}`),
  })

  const [importOpen, setImportOpen] = useState(false)
  const [importMode, setImportMode] = useState<'bnf' | 'ppn'>('bnf')
  const [ppn, setPpn] = useState('')
  const [importType, setImportType] = useState<TypeAutorite>('SC' as TypeAutorite)
  const [lot, setLot] = useState<Set<number>>(new Set())
  async function traiterLot(action: string) {
    const ids = Array.from(lot)
    const corps: any = { ids, action }
    try {
      if (action === 'statut') {
        const v = await saisir('Nouveau statut : validee, provisoire ou supprimee', 'validee')
        if (!v) return
        corps.valeur = v.trim()
      } else if (action === 'agence') {
        const v = await saisir("Agence de catalogage d'origine")
        if (v === null) return
        corps.valeur = v.trim()
      } else if (action === 'fusionner') {
        const noms = items.filter(a => lot.has(a.id)).map(a => `${a.id} : ${a.forme_retenue}`).join('\n')
        const v = await saisir(`Numéro de l'autorité à conserver :\n${noms}`)
        if (!v) return
        corps.cible_id = Number(v)
      }
      const a = await axios.post('/api/catalogue/autorites/lot', { ...corps, apercu: true }).then(r => r.data)
      if (!await demander(`Cette action touche ${a.total} autorité(s), reliées à ${a.liens_touches} zone(s) de notice. Continuer ?`, 'Appliquer')) return
      const r = await axios.post('/api/catalogue/autorites/lot', corps).then(x => x.data)
      notifier(`${r.modifiees} autorité(s) traitée(s)${r.ignorees?.length ? `, ${r.ignorees.length} écartée(s) : ${r.ignorees[0].motif}` : ''}.`, r.ignorees?.length ? 'erreur' : 'succes')
      setLot(new Set())
      qc.invalidateQueries({ queryKey: ['autorites'] })
    } catch (e) { notifier(messageErreur(e), 'erreur') }
  }
  const [terme, setTerme] = useState('')
  const [resultats, setResultats] = useState<any[]>([])
  const importMutation = useMutation({
    mutationFn: () => axios.post('/api/autorites/import-idref', { ppn, type_autorite: importType }).then(r => r.data),
    onSuccess: (a) => { setImportOpen(false); setPpn(''); nav(`/autorites/${a.id}`) },
    onError: (e: any) => notifier(e?.response?.data?.detail || "Import impossible", 'erreur'),
  })
  const majAutorites = useMutation({
    mutationFn: () => axios.post('/api/autorites/aspirer-idref', null, { params: { limit: 500 } }).then(r => r.data),
    onSuccess: (r: any) => {
      qc.invalidateQueries({ queryKey: ['autorites'] })
      notifier(`Mise à jour depuis IdRef : ${r.enrichies_depuis_idref} autorité(s) enrichie(s), ${r.renvois_crees} renvoi(s). Relancez pour traiter le lot suivant.`)
    },
    onError: (e: any) => notifier(e?.response?.data?.detail || "Mise à jour impossible", 'erreur'),
  })
  const rechercheBnf = useMutation({
    mutationFn: () => axios.get(`/api/autorites/recherche-bnf?q=${encodeURIComponent(terme)}&n=20`).then(r => r.data),
    onSuccess: (rows) => setResultats(rows),
  })
  const importBnf = useMutation({
    mutationFn: (r: any) => axios.post('/api/autorites/import-bnf', { label: r.label, bnf_id: r.bnf_id, type_autorite: r.type_autorite }).then(x => x.data),
    onSuccess: (a) => { setImportOpen(false); setTerme(''); setResultats([]); nav(`/autorites/${a.id}`) },
    onError: (e: any) => notifier(e?.response?.data?.detail || "Import impossible", 'erreur'),
  })

  const total: number = data?.total ?? 0
  const itemsRaw: Autorite[] = data?.items ?? []
  const { sorted: items, sort, toggle: toggleSort } = useSort(itemsRaw, 'forme_retenue')

  return (
    <>
    <div className="flex flex-col h-full bg-surface">
      {/* Header */}
      <div className="px-8 pt-6 pb-5 border-b border-gray-100 bg-white">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold text-gray-900">Autorités</h1>
            <p className="text-sm text-gray-400 mt-0.5">UNIMARC Autorités : blocs 0-8</p>
          </div>
          <div className="relative">
            <button
              onClick={() => {}}
              className="flex items-center gap-2 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 group relative"
            >
              <Plus size={15} />
              Nouvelle autorité
              {/* Type picker dropdown */}
              <div className="absolute right-0 top-full mt-1 bg-white border border-gray-200 rounded-xl shadow-xl overflow-hidden z-50 hidden group-focus-within:block w-56">
                {(Object.entries(TYPES_AUTORITE) as [TypeAutorite, string][]).map(([code, label]) => (
                  <button
                    key={code}
                    onClick={() => createMutation.mutate(code)}
                    className="w-full text-left px-4 py-2.5 text-sm hover:bg-gray-50 flex items-center gap-2"
                  >
                    <span className={clsx('text-xs font-mono px-1.5 py-0.5 rounded font-bold', TYPE_COLORS[code] ?? 'bg-gray-100 text-gray-600')}>{code}</span>
                    <span className="text-gray-700">{label}</span>
                  </button>
                ))}
              </div>
            </button>
          </div>
          <button onClick={() => setImportOpen(true)}
            className="flex items-center gap-2 px-4 py-2 border border-gray-200 rounded-lg text-sm font-medium text-gray-600 hover:bg-gray-50 hover:border-primary/40">
            <Download size={15} className="text-primary" /> Importer depuis IdRef
          </button>
          <button onClick={() => majAutorites.mutate()} disabled={majAutorites.isPending}
            title="Aspire les notices d'autorité IdRef (forme retenue, variantes, ARK BnF, ISNI) pour les autorités identifiées"
            className="flex items-center gap-2 px-4 py-2 border border-gray-200 rounded-lg text-sm font-medium text-gray-600 hover:bg-gray-50 hover:border-primary/40 disabled:opacity-50">
            <RefreshCw size={15} className={clsx("text-primary", majAutorites.isPending && "animate-spin")} /> MAJ depuis IdRef/BnF
          </button>
        </div>

        {/* Filtres */}
        <div className="flex gap-3 mt-5">
          <div className="relative flex-1 max-w-md">
            <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
            <input
              value={q}
              onChange={e => { setQ(e.target.value); setPage(0) }}
              placeholder="Rechercher une autorité…"
              className="w-full pl-8 pr-3 py-2 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"
            />
          </div>
          <select
            aria-label="Filtrer par type d'autorité"
            value={typeFilter}
            onChange={e => { setTypeFilter(e.target.value); setPage(0) }}
            className="px-3 py-2 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary/30 bg-white"
          >
            <option value="">Tous les types</option>
            {(Object.entries(TYPES_AUTORITE) as [TypeAutorite, string][]).map(([code, label]) => (
              <option key={code} value={code}>{code} : {label}</option>
            ))}
          </select>
        </div>

        {/* Boutons rapides par type */}
        <div className="flex gap-2 mt-3 flex-wrap">
          {(Object.keys(TYPES_AUTORITE) as TypeAutorite[]).map(code => (
            <button
              key={code}
              onClick={() => createMutation.mutate(code)}
              disabled={createMutation.isPending}
              className={clsx(
                'flex items-center gap-1.5 text-xs font-medium px-2.5 py-1.5 rounded-lg border transition-colors hover:opacity-80',
                TYPE_COLORS[code] ?? 'bg-gray-100 text-gray-600', 'border-transparent'
              )}
            >
              <Plus size={11} />
              {code}
            </button>
          ))}
        </div>
      </div>

      {/* Liste */}
      <div className="flex-1 overflow-auto">
        {isLoading ? (
          <div className="flex items-center justify-center py-20 text-gray-300">
            <RefreshCw size={20} className="animate-spin mr-2" /> Chargement…
          </div>
        ) : items.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-20 text-gray-300">
            <BookOpen size={32} className="mb-3" />
            <p className="text-sm">Aucune autorité{typeFilter ? ` de type ${typeFilter}` : ''}</p>
          </div>
        ) : (
          <table className="w-full">
            {lot.size > 0 && (
              <caption className="text-left px-8 py-2 bg-primary/5 text-sm caption-top">
                <span className="font-medium text-gray-700 mr-3">{lot.size} sélectionnée(s)</span>
                {[['statut', 'Changer le statut'], ['agence', "Changer l'agence"], ['fusionner', 'Fusionner'], ['supprimer', 'Supprimer les non liées']].map(([k, l]) => (
                  <button key={k} onClick={() => traiterLot(k)} className="mr-2 px-2.5 py-1 border border-gray-200 bg-white rounded-lg text-xs text-gray-700 hover:border-primary">{l}</button>
                ))}
              </caption>
            )}
            <thead className="sticky top-0 bg-white border-b border-gray-100 z-10">
              <tr className="text-xs text-gray-400 uppercase tracking-wide">
                <th className="pl-8 py-3 w-8"><span className="sr-only">Sélection</span></th>
                <SortHeader label="Type" sortKey="type_autorite" sort={sort} onSort={toggleSort} className="px-4" />
                <SortHeader label="Forme retenue" sortKey="forme_retenue" sort={sort} onSort={toggleSort} />
                <th className="text-left px-4 py-3">IdRef / ISNI</th>
                <th className="text-right px-8 py-3">Actions</th>
              </tr>
            </thead>
            <tbody>
              {items.map(a => (
                <tr
                  key={a.id}
                  className="border-b border-gray-50 hover:bg-gray-50/60 cursor-pointer group"
                  onClick={() => nav(`/autorites/${a.id}`)}
                >
                  <td className="pl-8 py-3" onClick={e => e.stopPropagation()}>
                    <input type="checkbox" aria-label={`Sélectionner ${a.forme_retenue}`} checked={lot.has(a.id)}
                      onChange={() => setLot(s => { const n = new Set(s); if (n.has(a.id)) n.delete(a.id); else n.add(a.id); return n })} />
                  </td>
                  <td className="px-4 py-3">
                    <span className={clsx('text-xs font-mono font-bold px-2 py-1 rounded', TYPE_COLORS[a.type_autorite] ?? 'bg-gray-100 text-gray-600')}>
                      {a.type_autorite}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <span className="text-sm font-medium text-gray-800">{a.forme_retenue || <span className="text-gray-300 italic">sans forme retenue</span>}</span>
                    {a.statut === 'provisoire' && (
                      <span className="ml-2 text-xs text-orange-500 border border-orange-200 bg-orange-50 px-1.5 py-0.5 rounded">provisoire</span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-xs text-gray-400 font-mono">
                    {a.idref && <span className="mr-2">IdRef: {a.idref}</span>}
                    {a.isni && <span>ISNI: {a.isni}</span>}
                  </td>
                  <td className="px-8 py-3 text-right">
                    <div className="flex items-center justify-end gap-2 opacity-0 group-hover:opacity-100 transition-opacity">
                      <button
                        onClick={e => { e.stopPropagation(); showRaw(a) }}
                        className="p-1.5 text-gray-400 hover:text-primary hover:bg-primary/5 rounded-lg transition-colors"
                        title="Affichage brut"
                        aria-label={`Affichage brut de la vedette ${a.forme_retenue}`}
                      >
                        <Code2 size={13} />
                      </button>
                      <button
                        onClick={async e => { e.stopPropagation(); if (await demander('Supprimer cette autorité ?', 'Supprimer')) deleteMutation.mutate(a.id) }}
                        className="p-1.5 text-gray-400 hover:text-red-500 hover:bg-red-50 rounded-lg transition-colors"
                        title="Supprimer"
                        aria-label={`Supprimer la vedette ${a.forme_retenue}`}
                      >
                        <Trash2 size={13} />
                      </button>
                      <ChevronRight size={14} className="text-gray-400" />
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {/* Pagination */}
      {total > LIMIT && (
        <div className="px-8 py-3 border-t border-gray-100 bg-white flex items-center justify-between text-sm text-gray-500">
          <span>{total} autorité{total > 1 ? 's' : ''}</span>
          <div className="flex gap-2">
            <button disabled={page === 0} onClick={() => setPage(p => p - 1)}
              className="px-3 py-1 border rounded-lg disabled:opacity-40 hover:bg-gray-50">Précédent</button>
            <span className="px-3 py-1">{page + 1} / {Math.ceil(total / LIMIT)}</span>
            <button disabled={(page + 1) * LIMIT >= total} onClick={() => setPage(p => p + 1)}
              className="px-3 py-1 border rounded-lg disabled:opacity-40 hover:bg-gray-50">Suivant</button>
          </div>
        </div>
      )}
    </div>
      <PanierBar typeEntite='autorite' />
      {importOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="bg-white rounded-2xl shadow-2xl w-full max-w-lg p-6 max-h-[85vh] flex flex-col">
            <div className="flex items-center justify-between mb-4">
              <h2 className="font-semibold text-gray-900 flex items-center gap-2"><Download size={18} className="text-primary" /> Importer une autorité</h2>
              <button onClick={() => setImportOpen(false)} className="p-1.5 rounded hover:bg-gray-100 text-gray-400"><X size={18} /></button>
            </div>
            <div className="flex gap-1 mb-4 bg-gray-100 rounded-lg p-1 text-sm">
              <button onClick={() => setImportMode('bnf')} className={clsx('flex-1 py-1.5 rounded-md', importMode === 'bnf' ? 'bg-white shadow-sm font-medium' : 'text-gray-500')}>Recherche par mot (BnF)</button>
              <button onClick={() => setImportMode('ppn')} className={clsx('flex-1 py-1.5 rounded-md', importMode === 'ppn' ? 'bg-white shadow-sm font-medium' : 'text-gray-500')}>Par identifiant (IdRef)</button>
            </div>

            {importMode === 'bnf' ? (
              <div className="flex flex-col min-h-0">
                <p className="text-sm text-gray-500 mb-3">Rechercher un terme (sujet Rameau, personne, lieu…) dans le référentiel BnF, puis importer le résultat choisi.</p>
                <div className="flex gap-2 mb-3">
                  <input value={terme} onChange={e => setTerme(e.target.value)} placeholder="ex. écologie, Hugo Victor…"
                    onKeyDown={e => { if (e.key === 'Enter' && terme.trim()) rechercheBnf.mutate() }}
                    className="flex-1 rounded-lg border border-gray-200 px-3 py-2 text-sm" />
                  <button onClick={() => rechercheBnf.mutate()} disabled={!terme.trim() || rechercheBnf.isPending}
                    className="px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-50">
                    {rechercheBnf.isPending ? '…' : 'Rechercher'}
                  </button>
                </div>
                <div className="overflow-auto -mx-1 px-1 space-y-1">
                  {rechercheBnf.isPending ? <p className="text-xs text-gray-400">Recherche BnF…</p>
                    : resultats.length === 0 ? <p className="text-xs text-gray-400">{rechercheBnf.isSuccess ? 'Aucun résultat.' : 'Saisir un terme et lancer la recherche.'}</p>
                    : resultats.map((r, i) => (
                      <button key={i} onClick={() => importBnf.mutate(r)} disabled={importBnf.isPending}
                        className="w-full text-left flex items-center justify-between gap-2 px-3 py-2 border border-gray-100 rounded-lg hover:border-primary/40 hover:bg-gray-50 disabled:opacity-50">
                        <span className="text-sm text-gray-800 truncate">{r.label}</span>
                        <span className="text-xs text-gray-400 shrink-0">{r.type_label}</span>
                      </button>
                    ))}
                </div>
              </div>
            ) : (
              <div>
                <p className="text-sm text-gray-500 mb-3">Saisir l'identifiant <strong>PPN IdRef</strong> de l'autorité. Le libellé est récupéré automatiquement.</p>
                <label className="block text-sm mb-3">
                  <span className="text-gray-600">PPN IdRef</span>
                  <input value={ppn} onChange={e => setPpn(e.target.value)} placeholder="ex. 027215644"
                    className="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm" />
                </label>
                <label className="block text-sm mb-5">
                  <span className="text-gray-600">Type d'autorité</span>
                  <select value={importType} onChange={e => setImportType(e.target.value as TypeAutorite)}
                    className="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm">
                    {(Object.entries(TYPES_AUTORITE) as [TypeAutorite, string][]).map(([code, label]) => (
                      <option key={code} value={code}>{code} : {label}</option>
                    ))}
                  </select>
                </label>
                <button onClick={() => importMutation.mutate()} disabled={!ppn.trim() || importMutation.isPending}
                  className="w-full px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-50">
                  {importMutation.isPending ? 'Import…' : 'Importer par PPN'}
                </button>
              </div>
            )}
          </div>
        </div>
      )}
      {rawAutorite && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="bg-white rounded-2xl shadow-2xl w-full max-w-3xl max-h-[85vh] flex flex-col">
            <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100">
              <div>
                <h2 className="font-semibold text-gray-900">UNIMARC Autorités : brut</h2>
                <p className="text-xs text-gray-400 mt-0.5">{rawAutorite.forme_retenue}</p>
              </div>
              <button onClick={() => setRawAutorite(null)} className="p-1.5 rounded hover:bg-gray-100 text-gray-400">
                <X size={18} />
              </button>
            </div>
            <pre className="flex-1 overflow-auto p-6 text-xs font-mono text-gray-700 bg-gray-50 rounded-b-2xl leading-relaxed whitespace-pre">
              {rawAutorite.raw}
            </pre>
          </div>
        </div>
      )}
    </>
  )
}
