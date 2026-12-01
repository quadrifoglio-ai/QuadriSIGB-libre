import { useState, useEffect, useId } from 'react'
import { useParams, useNavigate, Link as RouterLink } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import {
  ChevronLeft, Save, Plus, Trash2, ChevronDown, ChevronRight,
  RefreshCw, Link, AlertCircle, CheckCircle2, Copy
} from 'lucide-react'
import {
  ZONES_AUTO, ZONES_AUTO_MAP, FAMILLES_AUTO, TYPES_AUTORITE,
  getZonesForType, getZonesByBloc, TypeAutorite, ZoneDefA
} from '../lib/unimarc_autorites'
import HistoriquePanel from '../components/HistoriquePanel'

interface SousZone { code: string; valeur: string; position: number }
interface Zone { id?: number; code: string; ind1: string; ind2: string; position: number; sous_zones: SousZone[] }
interface Autorite {
  id: number
  type_autorite: TypeAutorite
  statut: string
  forme_retenue: string
  idref?: string
  isni?: string
  source_agence: string
  zones: Zone[]
  renvois?: string[]
  relations?: { type: string; cible_id: number | null; cible_ark: string | null; cible_label: string | null }[]
  created_at: string
  updated_at: string
}

const LIEN_LABEL: Record<string, string> = { TG: 'Terme(s) générique(s)', TS: 'Terme(s) spécifique(s)', TA: 'Terme(s) associé(s)' }

// ── SousZoneInput ──────────────────────────────────────────────────────────────

function SousZoneInput({ sz, def, onChange, onDelete }: {
  sz: SousZone
  def?: { label: string }
  onChange: (s: SousZone) => void
  onDelete: () => void
}) {
  return (
    <div className="flex items-center gap-2">
      <span className="text-xs font-mono text-gray-400 w-4 shrink-0">{sz.code}</span>
      <div className="flex-1 relative group">
        <input
          value={sz.valeur}
          onChange={e => onChange({ ...sz, valeur: e.target.value })}
          placeholder={def?.label ?? `Sous-zone $${sz.code}`}
          className="w-full px-2 py-1.5 border border-gray-200 rounded text-sm focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary"
        />
        {def && <span className="absolute right-2 top-1/2 -translate-y-1/2 text-xs text-gray-300 pointer-events-none group-focus-within:hidden truncate max-w-[40%]">{def.label}</span>}
      </div>
      <button onClick={onDelete} className="text-gray-300 hover:text-red-400 transition-colors shrink-0">
        <Trash2 size={12} />
      </button>
    </div>
  )
}

// ── ZoneRow ────────────────────────────────────────────────────────────────────

function ZoneRow({ zone, def, onDelete, onChange }: {
  zone: Zone
  def?: ZoneDefA
  onDelete: () => void
  onChange: (z: Zone) => void
}) {
  const uid = useId()
  const [open, setOpen] = useState(true)

  const addSz = () => {
    const usedCodes = zone.sous_zones.map(s => s.code)
    const next = def?.sousZones.find(d => !usedCodes.includes(d.code))
    const newCode = next?.code ?? 'a'
    onChange({ ...zone, sous_zones: [...zone.sous_zones, { code: newCode, valeur: '', position: zone.sous_zones.length }] })
  }

  const updateSz = (i: number, sz: SousZone) => {
    const list = [...zone.sous_zones]; list[i] = sz
    onChange({ ...zone, sous_zones: list })
  }

  const removeSz = (i: number) => {
    onChange({ ...zone, sous_zones: zone.sous_zones.filter((_, idx) => idx !== i) })
  }

  const isVedette = def?.isVedette

  return (
    <div className={clsx('border rounded-lg overflow-hidden mb-2', isVedette ? 'border-primary/40' : 'border-gray-200')}>
      <div
        className={clsx('flex items-center gap-2 px-3 py-2 cursor-pointer select-none', isVedette ? 'bg-primary/5 hover:bg-primary/10' : 'bg-gray-50 hover:bg-gray-100')}
        onClick={() => setOpen(o => !o)}
      >
        {open ? <ChevronDown size={13} className="text-gray-400 shrink-0" /> : <ChevronRight size={13} className="text-gray-400 shrink-0" />}
        <span className={clsx('font-mono text-xs font-bold px-1.5 py-0.5 rounded', isVedette ? 'bg-primary/20 text-primary' : 'bg-white border border-gray-200 text-gray-600')}>
          {zone.code}
        </span>
        <span className="text-xs text-gray-600 flex-1 truncate">{def?.label ?? 'Zone personnalisée'}</span>
        {isVedette && <span className="text-xs text-primary/70 font-medium">vedette</span>}
        <button onClick={e => { e.stopPropagation(); onDelete() }} className="text-gray-300 hover:text-red-400 transition-colors ml-1">
          <Trash2 size={12} />
        </button>
      </div>

      {open && (
        <div className="px-3 py-2.5 space-y-2 bg-white">
          {/* Indicateurs */}
          {(def?.ind1 || def?.ind2) && (
            <div className="flex gap-3">
              {def.ind1 && (
                <div className="flex-1">
                  <label htmlFor={`${uid}-1`} className="text-xs text-gray-400 block mb-1">{def.ind1.label}</label>
                  <select id={`${uid}-1`} value={zone.ind1} onChange={e => onChange({ ...zone, ind1: e.target.value })}
                    className="w-full px-2 py-1 border border-gray-200 rounded text-xs focus:outline-none focus:ring-1 focus:ring-primary/30">
                    <option value=" "># : non défini</option>
                    {Object.entries(def.ind1.values).map(([v, l]) => <option key={v} value={v}>{v} : {l}</option>)}
                  </select>
                </div>
              )}
              {def.ind2 && (
                <div className="flex-1">
                  <label htmlFor={`${uid}-2`} className="text-xs text-gray-400 block mb-1">{def.ind2.label}</label>
                  <select id={`${uid}-2`} value={zone.ind2} onChange={e => onChange({ ...zone, ind2: e.target.value })}
                    className="w-full px-2 py-1 border border-gray-200 rounded text-xs focus:outline-none focus:ring-1 focus:ring-primary/30">
                    <option value=" "># : non défini</option>
                    {Object.entries(def.ind2.values).map(([v, l]) => <option key={v} value={v}>{v} : {l}</option>)}
                  </select>
                </div>
              )}
            </div>
          )}

          {/* Sous-zones */}
          <div className="space-y-1.5">
            {zone.sous_zones.map((sz, i) => {
              const szDef = def?.sousZones.find(d => d.code === sz.code)
              return (
                <SousZoneInput key={i} sz={sz} def={szDef}
                  onChange={s => updateSz(i, s)}
                  onDelete={() => removeSz(i)}
                />
              )
            })}
          </div>

          <button onClick={addSz} className="flex items-center gap-1 text-xs text-primary hover:text-primary/70 transition-colors mt-1">
            <Plus size={11} /> Ajouter une sous-zone
          </button>
        </div>
      )}
    </div>
  )
}

// ── AutoriteEditor ─────────────────────────────────────────────────────────────

export default function AutoriteEditor() {
  const uid = useId()
  const { id } = useParams()
  const nav = useNavigate()
  const qc = useQueryClient()

  const { data: original, isLoading } = useQuery<Autorite>({
    queryKey: ['autorite', id],
    queryFn: () => axios.get(`/api/autorites/${id}`).then(r => r.data),
  })

  const [zones, setZones] = useState<Zone[]>([])
  const [statut, setStatut] = useState('validee')
  const [idref, setIdref] = useState('')
  const [isni, setIsni] = useState('')
  const [activeBloc, setActiveBloc] = useState('2')
  const [showHistorique, setShowHistorique] = useState(false)
  const [dirty, setDirty] = useState(false)
  const [saved, setSaved] = useState(false)
  const [reindexation, setReindexation] = useState<number | null>(null)

  useEffect(() => {
    if (original) {
      setZones(original.zones)
      setStatut(original.statut)
      setIdref(original.idref ?? '')
      setIsni(original.isni ?? '')
      setDirty(false)
    }
  }, [original])

  const saveMutation = useMutation({
    mutationFn: () => axios.put(`/api/autorites/${id}`, {
      type_autorite: original!.type_autorite,
      statut,
      idref: idref || null,
      isni: isni || null,
      source_agence: original!.source_agence,
      zones: zones.map((z, i) => ({ ...z, position: i })),
    }).then(r => r.data),
    onSuccess: (updated) => {
      qc.setQueryData(['autorite', id], updated)
      qc.invalidateQueries({ queryKey: ['autorites'] })
      setDirty(false)
      setSaved(true)
      // La forme retenue est recopiée dans l'index des notices reliées : l'API a
      // déposé une réindexation en file, on le dit plutôt que de laisser croire
      // que le catalogue public est déjà à jour.
      setReindexation(updated?.reindexation ?? null)
      setTimeout(() => setSaved(false), 2000)
    },
  })

  // Rejeu à la demande, après un incident ou un rattachement d'autorités tardif.
  const reindexMutation = useMutation({
    mutationFn: () => axios.post(`/api/regroupement/reindexer-autorite/${id}`).then(r => r.data),
    onSuccess: (r) => setReindexation(r?.tache_id ?? null),
  })

  function updateZone(i: number, z: Zone) {
    const list = [...zones]; list[i] = z; setZones(list); setDirty(true)
  }
  function removeZone(i: number) {
    setZones(zones.filter((_, idx) => idx !== i)); setDirty(true)
  }
  function addZone(code: string) {
    const def = ZONES_AUTO_MAP[code]
    const defaultSz = def?.sousZones.slice(0, 1).map(s => ({ code: s.code, valeur: '', position: 0 })) ?? []
    setZones([...zones, { code, ind1: ' ', ind2: ' ', position: zones.length, sous_zones: defaultSz }])
    setActiveBloc(code[0])
    setDirty(true)
  }

  if (isLoading || !original) return (
    <div className="flex items-center justify-center h-full text-gray-300">
      <RefreshCw size={20} className="animate-spin mr-2" /> Chargement…
    </div>
  )

  const type = original.type_autorite
  const availableZones = getZonesForType(type)
  const blocZones = zones.filter(z => z.code[0] === activeBloc)
  const blocAvailable = availableZones.filter(z => z.bloc === activeBloc && !zones.find(oz => oz.code === z.code && !ZONES_AUTO_MAP[z.code]?.repeatable))

  return (
    <div className="flex flex-col h-full bg-surface">
      {/* Toolbar */}
      <div className="px-6 py-3 bg-white border-b border-gray-200 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <button onClick={() => nav('/autorites')} className="flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-700">
            <ChevronLeft size={16} /> Autorités
          </button>
          <div className="h-4 w-px bg-gray-200" />
          <span className="text-xs font-mono font-bold px-2 py-1 rounded bg-primary/10 text-primary">
            {type}
          </span>
          <span className="text-sm font-semibold text-gray-700 max-w-md truncate">
            {original.forme_retenue || <span className="text-gray-300 italic">sans forme retenue</span>}
          </span>
          {original.idref && (
            <a href={`https://www.idref.fr/${original.idref}`} target="_blank" rel="noreferrer"
              className="flex items-center gap-1 text-xs text-blue-500 hover:underline">
              <Link size={11} /> IdRef
            </a>
          )}
        </div>
        <div className="flex items-center gap-2">
          {saved && <span className="flex items-center gap-1 text-xs text-green-600"><CheckCircle2 size={13} /> Enregistré</span>}
          {reindexation && (
            <span className="text-xs text-gray-500">
              Réindexation des notices liées en file (demande n° {reindexation})
            </span>
          )}
          <button
            onClick={() => reindexMutation.mutate()}
            disabled={reindexMutation.isPending}
            title="Redemande la réindexation des notices reliées à cette autorité"
            className="flex items-center gap-1.5 rounded-lg border border-gray-200 px-3 py-1.5 text-xs
                       text-gray-600 transition-colors hover:border-primary hover:text-primary disabled:opacity-50">
            <RefreshCw size={12} className={reindexMutation.isPending ? 'animate-spin' : ''} />
            Réindexer les notices liées
          </button>
          <select value={statut} onChange={e => { setStatut(e.target.value); setDirty(true) }}
            className="text-xs border border-gray-200 rounded-lg px-2 py-1.5 focus:outline-none">
            <option value="validee">Validée</option>
            <option value="provisoire">Provisoire</option>
          </select>
          <button
            onClick={() => saveMutation.mutate()}
            disabled={!dirty || saveMutation.isPending}
            className={clsx('flex items-center gap-1.5 px-4 py-1.5 rounded-lg text-sm font-medium transition-colors',
              dirty ? 'bg-primary text-white hover:bg-primary/90' : 'bg-gray-100 text-gray-400 cursor-not-allowed'
            )}>
            {saveMutation.isPending ? <RefreshCw size={13} className="animate-spin" /> : <Save size={13} />}
            Enregistrer
          </button>
        </div>
      </div>

      <div className="flex flex-1 overflow-hidden">
        {/* Sidebar : blocs + métadonnées */}
        <aside className="w-64 bg-white border-r border-gray-100 flex flex-col overflow-y-auto shrink-0">
          {/* Identifiants externes */}
          <div className="p-4 border-b border-gray-100">
            <p className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-3">Identifiants</p>
            <div className="space-y-2">
              <div>
                <label htmlFor={`${uid}-1`} className="text-xs text-gray-400">IdRef</label>
                <input id={`${uid}-1`} value={idref} onChange={e => { setIdref(e.target.value); setDirty(true) }}
                  placeholder="ex: 026694638"
                  className="w-full mt-1 px-2 py-1.5 border border-gray-200 rounded text-xs font-mono focus:outline-none focus:ring-1 focus:ring-primary/30" />
              </div>
              <div>
                <label htmlFor={`${uid}-2`} className="text-xs text-gray-400">ISNI</label>
                <input id={`${uid}-2`} value={isni} onChange={e => { setIsni(e.target.value); setDirty(true) }}
                  placeholder="ex: 0000000122794486"
                  className="w-full mt-1 px-2 py-1.5 border border-gray-200 rounded text-xs font-mono focus:outline-none focus:ring-1 focus:ring-primary/30" />
              </div>
            </div>
          </div>

          {/* Navigation par blocs */}
          <div className="p-3">
            <p className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-2 px-1">Blocs UNIMARC</p>
            {FAMILLES_AUTO.map(f => {
              const count = zones.filter(z => z.code[0] === f.code).length
              const available = availableZones.filter(z => z.bloc === f.code)
              if (available.length === 0) return null
              return (
                <button key={f.code}
                  onClick={() => setActiveBloc(f.code)}
                  className={clsx('w-full text-left px-3 py-2 rounded-lg text-xs transition-colors flex items-center justify-between',
                    activeBloc === f.code ? 'bg-primary/10 text-primary font-semibold' : 'text-gray-600 hover:bg-gray-50'
                  )}>
                  <span className="truncate">{f.label}</span>
                  {count > 0 && <span className="shrink-0 ml-1 text-xs bg-primary/20 text-primary px-1.5 py-0.5 rounded-full font-bold">{count}</span>}
                </button>
              )
            })}
          </div>

          {/* Ajouter une zone */}
          {blocAvailable.length > 0 && (
            <div className="p-3 border-t border-gray-100">
              <p className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-2">Ajouter zone {activeBloc}xx</p>
              <div className="space-y-1 max-h-48 overflow-y-auto">
                {blocAvailable.map(z => (
                  <button key={z.code} onClick={() => addZone(z.code)}
                    className="w-full text-left flex items-center gap-2 px-2 py-1.5 rounded hover:bg-primary/5 transition-colors">
                    <span className="font-mono text-xs text-primary font-bold">{z.code}</span>
                    <span className="text-xs text-gray-600 truncate">{z.label}</span>
                  </button>
                ))}
              </div>
            </div>
          )}
        </aside>

        {/* Zone principale : édition */}
        <main className="flex-1 overflow-auto p-6">
          {/* Forme retenue (calculée automatiquement) */}
          <div className="bg-white border border-primary/20 rounded-xl p-4 mb-5">
            <p className="text-xs text-gray-400 uppercase font-semibold tracking-wider mb-1">Forme retenue (calculée)</p>
            <p className="text-lg font-semibold text-gray-900">
              {original.forme_retenue || <span className="text-gray-300 italic text-base">Saisissez la zone vedette pour voir la forme retenue</span>}
            </p>
            <p className="text-xs text-gray-400 mt-1">{TYPES_AUTORITE[type]}</p>
          </div>

          {/* Renvois + liens sémantiques (reco BnF RAMEAU) */}
          {(original.renvois?.length || original.relations?.length) ? (
            <div className="bg-white border border-gray-100 rounded-xl p-4 mb-5 space-y-3">
              {original.renvois?.length ? (
                <div>
                  <p className="text-xs text-gray-400 uppercase font-semibold tracking-wider mb-1.5">Renvois (formes rejetées)</p>
                  <div className="flex flex-wrap gap-1.5">
                    {original.renvois.map((f, i) => (
                      <span key={i} className="text-xs bg-gray-100 text-gray-600 px-2 py-0.5 rounded-full">{f}</span>
                    ))}
                  </div>
                </div>
              ) : null}
              {original.relations?.length ? (
                <div>
                  <p className="text-xs text-gray-400 uppercase font-semibold tracking-wider mb-1.5">Liens sémantiques</p>
                  {(['TG', 'TS', 'TA'] as const).map(t => {
                    const rs = (original.relations || []).filter(r => r.type === t)
                    if (!rs.length) return null
                    return (
                      <div key={t} className="text-sm mb-1">
                        <span className="text-gray-400 mr-1">{LIEN_LABEL[t]} :</span>
                        {rs.map((r, i) => (
                          <span key={i}>{i > 0 && ', '}
                            {r.cible_id
                              ? <RouterLink to={`/autorites/${r.cible_id}`} className="text-primary hover:underline">{r.cible_label || r.cible_ark}</RouterLink>
                              : <span className="text-gray-600">{r.cible_label || r.cible_ark}</span>}
                          </span>
                        ))}
                      </div>
                    )
                  })}
                </div>
              ) : null}
            </div>
          ) : null}

          {/* Zones du bloc actif */}
          {blocZones.length === 0 ? (
            <div className="text-center py-10 text-gray-300">
              <AlertCircle size={24} className="mx-auto mb-2" />
              <p className="text-sm">Aucune zone {activeBloc}xx : utilisez le panneau de gauche pour en ajouter</p>
            </div>
          ) : (
            <div>
              {blocZones.map((zone) => {
                const globalIdx = zones.indexOf(zone)
                return (
                  <ZoneRow
                    key={`${zone.code}-${globalIdx}`}
                    zone={zone}
                    def={ZONES_AUTO_MAP[zone.code]}
                    onChange={z => updateZone(globalIdx, z)}
                    onDelete={() => removeZone(globalIdx)}
                  />
                )
              })}
            </div>
          )}

          {/* Historique : qui est intervenu sur cette autorité, et sur quel champ.
              Replié par défaut pour ne pas allonger la page de saisie ; la
              requête n'est lancée qu'à l'ouverture. */}
          <div className="mt-6 bg-white border border-gray-100 rounded-xl">
            <button
              onClick={() => setShowHistorique(v => !v)}
              aria-expanded={showHistorique}
              className="w-full flex items-center gap-2 px-4 py-3 text-left text-sm font-semibold text-gray-700 hover:bg-gray-50 rounded-xl">
              {showHistorique ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
              Historique des modifications
            </button>
            {showHistorique && <HistoriquePanel entite="autorite" entiteId={original.id} />}
          </div>

          {/* Info */}
          <div className="mt-4 text-xs text-gray-300 text-right">
            Créée le {new Date(original.created_at).toLocaleDateString('fr-FR')}
            {' · '}Source : {original.source_agence}
            {' · '}ID #{original.id}
          </div>
        </main>
      </div>
    </div>
  )
}
