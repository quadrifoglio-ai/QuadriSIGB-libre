import { useState, useEffect, useId } from 'react'
import axios from 'axios'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { grillesApi, GrilleZone, GrilleSousZone } from '../lib/api'
import { ZONES, ZONES_MAP } from '../lib/unimarc'
import { Plus, Trash2, ChevronLeft, Save, GripVertical, Star, AlertCircle } from 'lucide-react'
import { clsx } from 'clsx'


export default function GrilleEditor() {
  const uid = useId()
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const qc = useQueryClient()

  const { data: grille, isLoading } = useQuery({
    queryKey: ['grille', id],
    queryFn: () => grillesApi.get(Number(id)),
  })

  const [nom, setNom] = useState('')
  const [typeDoc, setTypeDoc] = useState('monographie')
  const [description, setDescription] = useState('')
  const [isDefault, setIsDefault] = useState(false)
  const [zones, setZones] = useState<GrilleZone[]>([])
  const [dirty, setDirty] = useState(false)
  const [addCode, setAddCode] = useState('')
  const [modele, setModele] = useState('')
  const { data: typesNotice = [] } = useQuery<{ code: string; libelle: string }[]>({ queryKey: ['types-notice'], queryFn: () => axios.get('/api/types-notice').then(r => r.data) })
  const { data: modeles = [] } = useQuery<any[]>({ queryKey: ['exemplaire-templates'], queryFn: () => axios.get('/api/exemplaire-templates').then(r => r.data) })

  useEffect(() => {
    if (grille) {
      setNom(grille.nom)
      setTypeDoc(grille.type_doc)
      setDescription(grille.description ?? '')
      setIsDefault(!!grille.is_default)
      setZones(grille.zones ?? [])
      setModele((grille as any).exemplaire_template_id ? String((grille as any).exemplaire_template_id) : '')
    }
  }, [grille])

  const saveMutation = useMutation({
    mutationFn: () => grillesApi.update(Number(id), {
      nom, type_doc: typeDoc, description, is_default: isDefault, exemplaire_template_id: modele ? Number(modele) : null,
      zones: zones.map((z, i) => ({
        ...z,
        position: i,
        sous_zones: z.sous_zones.map((sz, j) => ({ ...sz, position: j })),
      })),
    }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['grilles'] })
      qc.invalidateQueries({ queryKey: ['grille', id] })
      setDirty(false)
    },
  })

  const mark = () => setDirty(true)

  const addZone = (code: string) => {
    if (!code) return
    const def = ZONES_MAP[code]
    const sz: GrilleSousZone[] = (def?.sousZones ?? []).map((s, i) => ({
      code: s.code, position: i, obligatoire: false, visible: true,
    }))
    setZones(prev => [...prev, { code, position: prev.length, obligatoire: false, sous_zones: sz }])
    setAddCode('')
    mark()
  }

  const removeZone = (i: number) => {
    setZones(prev => prev.filter((_, idx) => idx !== i))
    mark()
  }

  const moveZone = (from: number, to: number) => {
    const next = [...zones]
    const [item] = next.splice(from, 1)
    next.splice(to, 0, item)
    setZones(next)
    mark()
  }

  const toggleOblZone = (i: number) => {
    const next = [...zones]
    next[i] = { ...next[i], obligatoire: !next[i].obligatoire }
    setZones(next)
    mark()
  }

  const toggleSz = (zi: number, szi: number, field: 'visible' | 'obligatoire') => {
    const next = zones.map((z, i) => {
      if (i !== zi) return z
      return {
        ...z,
        sous_zones: z.sous_zones.map((sz, j) =>
          j === szi ? { ...sz, [field]: !sz[field] } : sz
        ),
      }
    })
    setZones(next)
    mark()
  }

  const addSzToZone = (zi: number) => {
    const def = ZONES_MAP[zones[zi].code]
    const existing = zones[zi].sous_zones.map(s => s.code)
    const next = def?.sousZones.find(s => !existing.includes(s.code))
    const newSz: GrilleSousZone = { code: next?.code ?? 'a', position: zones[zi].sous_zones.length, obligatoire: false, visible: true }
    const nextZones = [...zones]
    nextZones[zi] = { ...nextZones[zi], sous_zones: [...nextZones[zi].sous_zones, newSz] }
    setZones(nextZones)
    mark()
  }

  const removeSz = (zi: number, szi: number) => {
    const next = [...zones]
    next[zi] = { ...next[zi], sous_zones: next[zi].sous_zones.filter((_, i) => i !== szi) }
    setZones(next)
    mark()
  }

  const alreadyAdded = new Set(zones.map(z => z.code))
  const available = ZONES.filter(d => !alreadyAdded.has(d.code) || d.repeatable)

  if (isLoading) return <div className="p-8 text-gray-400">Chargement…</div>

  return (
    <div className="p-8 max-w-3xl">
      {/* Header */}
      <div className="flex items-center gap-3 mb-6">
        <button onClick={() => navigate('/admin/grilles')} className="p-1.5 rounded hover:bg-gray-100 text-gray-400">
          <ChevronLeft size={18} />
        </button>
        <h1 className="text-xl font-bold text-gray-900 flex-1">{nom || 'Grille sans nom'}</h1>
        <button
          onClick={() => saveMutation.mutate()}
          disabled={!dirty}
          className={clsx(
            'flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors',
            dirty ? 'bg-primary text-white shadow-btn hover:bg-primary-700' : 'bg-gray-100 text-gray-400 cursor-not-allowed'
          )}
        >
          <Save size={14} />
          {saveMutation.isPending ? 'Enregistrement…' : 'Enregistrer'}
        </button>
      </div>

      {/* Métadonnées grille */}
      <div className="bg-white rounded-xl shadow-card p-5 mb-6 space-y-4">
        <div className="grid grid-cols-2 gap-4">
          <div>
            <label htmlFor={`${uid}-1`} className="text-xs font-medium text-gray-500 block mb-1">Nom de la grille</label>
            <input
              id={`${uid}-1`}
              value={nom}
              onChange={e => { setNom(e.target.value); mark() }}
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary"
            />
          </div>
          <div>
            <label htmlFor={`${uid}-2`} className="text-xs font-medium text-gray-500 block mb-1">Type de document</label>
            <select
              id={`${uid}-2`}
              value={typeDoc}
              onChange={e => { setTypeDoc(e.target.value); mark() }}
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary"
            >
              {typesNotice.map(t => <option key={t.code} value={t.code}>{t.libelle}</option>)}
              {!typesNotice.some(t => t.code === typeDoc) && <option value={typeDoc}>{typeDoc}</option>}
            </select>
          </div>
        </div>
        <div>
          <label htmlFor={`${uid}-3`} className="text-xs font-medium text-gray-500 block mb-1">Description</label>
          <input
            id={`${uid}-3`}
            value={description}
            onChange={e => { setDescription(e.target.value); mark() }}
            className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary"
            placeholder="Description optionnelle…"
          />
        </div>
        <label className="flex items-center gap-2 cursor-pointer">
          <input
            type="checkbox"
            checked={isDefault}
            onChange={e => { setIsDefault(e.target.checked); mark() }}
            className="rounded"
          />
          <Star size={14} className="text-amber-500" />
          <span className="text-sm text-gray-700">Grille par défaut pour ce type de document</span>
        </label>
        <div className="mt-3">
          <label htmlFor={`${uid}-modele`} className="text-xs font-medium text-gray-500 block mb-1">Modèle d'exemplaire de cette grille</label>
          <select id={`${uid}-modele`} value={modele} onChange={e => { setModele(e.target.value); mark() }} className="w-full max-w-sm border border-gray-200 rounded-lg px-3 py-2 text-sm">
            <option value="">Aucun : le catalogueur part d'une fiche vide</option>
            {modeles.map(m => <option key={m.id} value={m.id}>{m.nom}</option>)}
          </select>
        </div>
      </div>

      {/* Zones */}
      <div className="flex items-center justify-between mb-3">
        <h2 className="text-sm font-semibold text-gray-700">Zones UNIMARC ({zones.length})</h2>
        <div className="flex items-center gap-2">
          <select
            value={addCode}
            onChange={e => setAddCode(e.target.value)}
            className="text-xs border border-gray-200 rounded px-2 py-1.5"
          >
            <option value="">Ajouter une zone…</option>
            {available.map(d => (
              <option key={d.code} value={d.code}>{d.code} : {d.label}</option>
            ))}
          </select>
          <button
            onClick={() => addZone(addCode)}
            disabled={!addCode}
            className="flex items-center gap-1 bg-primary/10 text-primary text-xs px-3 py-1.5 rounded-lg hover:bg-primary/20 disabled:opacity-40"
          >
            <Plus size={12} /> Ajouter
          </button>
        </div>
      </div>

      <div className="space-y-2">
        {zones.length === 0 && (
          <div className="text-center py-10 text-gray-300 text-sm border-2 border-dashed border-gray-100 rounded-xl">
            Ajoutez des zones via le sélecteur ci-dessus
          </div>
        )}
        {zones.map((z, zi) => {
          const def = ZONES_MAP[z.code]
          return (
            <div key={zi} className="bg-white rounded-xl shadow-card overflow-hidden">
              {/* Zone header */}
              <div className="flex items-center gap-3 px-4 py-3 border-b border-gray-50">
                <div className="flex gap-1">
                  <button onClick={() => zi > 0 && moveZone(zi, zi - 1)} disabled={zi === 0}
                    className="p-0.5 text-gray-300 hover:text-gray-500 disabled:opacity-20">▲</button>
                  <button onClick={() => zi < zones.length - 1 && moveZone(zi, zi + 1)} disabled={zi === zones.length - 1}
                    className="p-0.5 text-gray-300 hover:text-gray-500 disabled:opacity-20">▼</button>
                </div>
                <span className="font-mono text-sm font-bold text-primary w-10">{z.code}</span>
                <span className="text-sm text-gray-700 flex-1">{def?.label ?? 'Zone personnalisée'}</span>
                <label className="flex items-center gap-1.5 text-xs text-gray-500 cursor-pointer">
                  <input type="checkbox" checked={z.obligatoire} onChange={() => toggleOblZone(zi)} className="rounded" />
                  <AlertCircle size={12} className="text-red-400" /> Obligatoire
                </label>
                <button onClick={() => removeZone(zi)} className="p-1.5 rounded hover:bg-red-50 text-gray-300 hover:text-red-400">
                  <Trash2 size={13} />
                </button>
              </div>

              {/* Sous-zones */}
              <div className="px-4 py-3 space-y-1.5">
                {z.sous_zones.map((sz, szi) => {
                  const szDef = def?.sousZones.find(d => d.code === sz.code)
                  const majSz = (champ: string, valeur: unknown) => {
                    setZones(zones.map((zz, i) => i !== zi ? zz : { ...zz, sous_zones: zz.sous_zones.map((x, j) => j === szi ? { ...x, [champ]: valeur } : x) }))
                    mark()
                  }
                  return (
                    <div key={szi} className="py-1">
                    <div className={clsx('flex items-center gap-3 py-1.5 px-2 rounded-lg text-sm', !sz.visible && 'opacity-40')}>
                      <span className="font-mono text-primary font-bold text-xs w-4">$</span>
                      <span className="font-mono text-xs font-semibold w-4 text-gray-600">{sz.code}</span>
                      <span className="flex-1 text-xs text-gray-500">{szDef?.label ?? 'Sous-zone'}</span>
                      <label className="flex items-center gap-1 text-xs text-gray-400 cursor-pointer">
                        <input type="checkbox" checked={sz.visible} onChange={() => toggleSz(zi, szi, 'visible')} className="rounded" />
                        Visible
                      </label>
                      <label className="flex items-center gap-1 text-xs text-gray-400 cursor-pointer">
                        <input type="checkbox" checked={sz.obligatoire} onChange={() => toggleSz(zi, szi, 'obligatoire')} className="rounded" />
                        Obligatoire
                      </label>
                      <button onClick={() => removeSz(zi, szi)} className="p-1 rounded hover:bg-red-50 text-gray-200 hover:text-red-400">
                        <Trash2 size={11} />
                      </button>
                    </div>
                    <div className="grid grid-cols-[1fr_2fr_auto] gap-2 pl-10 pr-2 items-start">
                      <input aria-label={`Valeur par défaut de $${sz.code}, zone ${z.code}`} placeholder="Valeur par défaut" value={sz.valeur_defaut ?? ''} onChange={e => majSz('valeur_defaut', e.target.value)} className="border border-gray-100 rounded px-2 py-1 text-xs" />
                      <textarea aria-label={`Liste de valeurs de $${sz.code}, zone ${z.code}`} rows={1} placeholder="Liste de valeurs, une par ligne" value={sz.liste_valeurs ?? ''} onChange={e => majSz('liste_valeurs', e.target.value)} className="border border-gray-100 rounded px-2 py-1 text-xs" />
                      <label className="text-xs text-gray-400 flex items-center gap-1 cursor-pointer pt-1"><input type="checkbox" checked={!!sz.liste_fermee} onChange={e => majSz('liste_fermee', e.target.checked)} className="rounded" /> Liste fermée</label>
                    </div>
                    </div>
                  )
                })}
                {def?.sousZones && def.sousZones.length > z.sous_zones.length && (
                  <button
                    onClick={() => addSzToZone(zi)}
                    className="flex items-center gap-1 text-xs text-primary/60 hover:text-primary mt-1"
                  >
                    <Plus size={11} /> Ajouter une sous-zone
                  </button>
                )}
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
