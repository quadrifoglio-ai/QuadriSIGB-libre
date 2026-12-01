import { useState, useRef, useEffect, useId } from 'react'
import { Newspaper } from 'lucide-react'
import { demander, notifier } from '../lib/dialogue'
import { messageErreur } from '../lib/acquisitions'
import { DepouillementNumero, ReglagesAbonnement } from '../components/PeriodiqueOutils'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { ArrowLeft, CheckCircle2, AlertTriangle, Clock, XCircle, BookOpen, RefreshCw, Barcode, Wifi, Plus, Trash2, Edit3, CalendarPlus, Settings, RotateCcw, Archive, ChevronDown, ChevronUp, Save } from 'lucide-react'
import { clsx } from 'clsx'
import { useSort } from '../hooks/useSort'
import SortHeader from '../components/SortHeader'

interface Numero {
  id: number; sequence_no: number; label: string
  val_x: number; val_y?: number
  statut: 'attendu'|'arrive'|'retard'|'manquant'|'lacune'|'supprime'
  date_prevue?: string; date_reception?: string; note?: string
}
interface Abo {
  id: number; notice_id: number; site_id?: number; titre: string; frequence_nom?: string; pattern_nom?: string; formule?: string
  fournisseur?: string; date_debut?: string; date_fin?: string; cote?: string
  localisation?: string; site_nom?: string; grace_jours: number; actif: boolean
  note_publique?: string; note_interne?: string; nb_exemplaires: number
  numeros: Numero[]
}
interface EtatCollection {
  id: number; notice_id: number; site_id: number
  annee_debut?: number; annee_fin?: number
  volume_debut?: string; volume_fin?: string
  numero_debut?: string; numero_fin?: string
  lacunes?: { label: string; val_x?: number; val_y?: number; annee?: number; statut: string }[]
  nb_recus: number; nb_lacunes: number
  completude: 'complete'|'lacunaire'|'en_cours'
  support: string; localisation?: string
  note_publique?: string; note_interne?: string
  texte_brut_import?: string; auto_genere: boolean
  resume: string; titre: string; site_nom?: string
}

const STATUT_CFG: Record<string, { label: string; icon: any; dot: string; row: string }> = {
  attendu:  { label: 'Attendu',  icon: Clock,        dot: 'bg-blue-400',   row: '' },
  arrive:   { label: 'Reçu',     icon: CheckCircle2, dot: 'bg-green-500',  row: 'bg-green-50/50' },
  retard:   { label: 'Retard',   icon: AlertTriangle, dot: 'bg-red-500',   row: 'bg-red-50/50' },
  manquant: { label: 'Manquant', icon: XCircle,      dot: 'bg-orange-400', row: 'bg-orange-50/50' },
  lacune:   { label: 'Lacune',   icon: XCircle,      dot: 'bg-gray-300',   row: 'bg-gray-50/50 text-gray-400' },
  supprime: { label: 'Supprimé', icon: XCircle,      dot: 'bg-gray-200',   row: 'opacity-40' },
}

function fmtDate(s?: string) {
  if (!s) return ''
  return new Date(s).toLocaleDateString('fr-FR', { day: '2-digit', month: 'short', year: 'numeric' })
}

export default function PeriodiqueFiche() {
  const uid = useId()
  const { id } = useParams<{ id: string }>()
  const nav = useNavigate()
  const qc = useQueryClient()
  const [actionNumero, setActionNumero] = useState<Numero | null>(null)
  const [codeBarres, setCodeBarres] = useState('')
  const [rfidStatus, setRfidStatus] = useState<'idle'|'writing'|'done'|'error'>('idle')
  const [lastExemplaireId, setLastExemplaireId] = useState<number|null>(null)
  const [showAddManuel, setShowAddManuel] = useState(false)
  const [newLabel, setNewLabel] = useState('')
  const [editNumero, setEditNumero] = useState<Numero|null>(null)
  const [depouille, setDepouille] = useState<Numero|null>(null)
  const [outils, setOutils] = useState(false)
  const [editLabel, setEditLabel] = useState('')
  const [cardexOpen, setCardexOpen] = useState(false)
  const [editingCardex, setEditingCardex] = useState(false)
  const [cardexNote, setCardexNote] = useState('')
  const [cardexNoteInterne, setCardexNoteInterne] = useState('')
  const cbRef = useRef<HTMLInputElement>(null)

  const { data: abo, isLoading } = useQuery<Abo>({
    queryKey: ['periodique', id],
    queryFn: () => axios.get('/api/periodiques/' + id).then(r => r.data),
  })

  const { data: cardexList } = useQuery<EtatCollection[]>({
    queryKey: ['etat-collection', abo?.notice_id],
    queryFn: () => axios.get(`/api/periodiques/etat-collection/notice/${abo!.notice_id}`).then(r => r.data),
    enabled: !!abo?.notice_id,
  })
  const cardex = cardexList?.find(ec => ec.site_id === abo?.site_id) ?? cardexList?.[0] ?? null

  const recalcMut = useMutation({
    mutationFn: () => axios.post(`/api/periodiques/etat-collection/recalculer/${abo!.notice_id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['etat-collection', abo?.notice_id] }),
  })
  const saveCardexMut = useMutation({
    mutationFn: (data: { note_publique?: string; note_interne?: string }) =>
      axios.put(`/api/periodiques/etat-collection/${cardex!.id}`, data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['etat-collection', abo?.notice_id] })
      setEditingCardex(false)
    },
  })

  useEffect(() => {
    if (actionNumero && actionNumero.statut !== 'arrive') {
      setTimeout(() => cbRef.current?.focus(), 100)
    }
  }, [actionNumero])

  const recevoirMut = useMutation({
    mutationFn: ({ numId, statut, code_barres }: { numId: number; statut: string; code_barres?: string }) =>
      axios.post(`/api/periodiques/${id}/recevoir/${numId}`, { statut, code_barres }),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ['periodique', id] })
      qc.invalidateQueries({ queryKey: ['periodiques'] })
      qc.invalidateQueries({ queryKey: ['etat-collection'] })
      const exId = res.data?.exemplaire_id
      if (exId) {
        setLastExemplaireId(exId)
        tryRfidEncode(codeBarres)
      } else {
        setActionNumero(null); setCodeBarres('')
      }
    },
  })

  async function tryRfidEncode(cb: string) {
    if (!cb) { setActionNumero(null); setCodeBarres(''); return }
    const rfidUrl = localStorage.getItem('rfid_base_url')
    if (!rfidUrl) { setActionNumero(null); setCodeBarres(''); return }
    setRfidStatus('writing')
    try {
      const conn = await fetch(rfidUrl + 'IsConnected', { signal: AbortSignal.timeout(2000) })
      const connected = await conn.json()
      if (!connected) { setRfidStatus('idle'); setActionNumero(null); setCodeBarres(''); return }
      await fetch(rfidUrl + 'WriteTag', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ItemID: cb, SetNumber: 1, SetSize: 1, TagFormat: 768 })
      })
      setRfidStatus('done')
      setTimeout(() => { setActionNumero(null); setCodeBarres(''); setRfidStatus('idle'); setLastExemplaireId(null) }, 1500)
    } catch {
      setRfidStatus('idle'); setActionNumero(null); setCodeBarres('')
    }
  }

  const genererMut = useMutation({
    mutationFn: (nb: number) => axios.post(`/api/periodiques/${id}/generer?nb=${nb}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['periodique', id] }),
  })
  const renumMut = useMutation({
    mutationFn: () => axios.post(`/api/periodiques/${id}/renumeroter`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['periodique', id] }),
  })
  const addNumeroMut = useMutation({
    mutationFn: (label: string) => axios.post(`/api/periodiques/${id}/numeros`, { label }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['periodique', id] }); setShowAddManuel(false); setNewLabel('') },
  })
  const deleteNumeroMut = useMutation({
    mutationFn: (numId: number) => axios.delete(`/api/periodiques/${id}/numeros/${numId}`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['periodique', id] }); setActionNumero(null) },
  })
  const editNumeroMut = useMutation({
    mutationFn: ({ numId, label }: { numId: number; label: string }) =>
      axios.put(`/api/periodiques/${id}/numeros/${numId}`, { label, statut: editNumero?.statut ?? 'attendu' }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['periodique', id] }); setEditNumero(null); setEditLabel('') },
  })
  const patchMut = useMutation({
    mutationFn: ({ numId, statut }: { numId: number; statut: string }) =>
      axios.patch(`/api/periodiques/${id}/numeros/${numId}`, { statut }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['periodique', id] }); qc.invalidateQueries({ queryKey: ['etat-collection'] }); setActionNumero(null) },
  })

  // Hook useSort MUST be called before any early return (React rules of hooks)
  const actifs = (abo?.numeros ?? []).filter(n => n.statut !== 'supprime')
  const STATUT_ORDER: Record<string, number> = { retard: 0, attendu: 1, manquant: 2, lacune: 3, arrive: 4 }
  const actifsTriés = actifs.map(n => ({ ...n, _statutOrd: STATUT_ORDER[n.statut] ?? 5 }))
  const { sorted, sort, toggle } = useSort(actifsTriés, '_statutOrd', 'asc')
  const retards = actifs.filter(n => n.statut === 'retard').length
  const attendus = actifs.filter(n => n.statut === 'attendu').length
  const recus = actifs.filter(n => n.statut === 'arrive').length

  if (isLoading) return <div className="p-8 text-gray-300 text-sm">Chargement…</div>
  if (!abo) return <div className="p-8 text-gray-400">Abonnement introuvable.</div>

  return (
    <div className="flex flex-col h-full bg-surface">
      {/* Header */}
      <div className="px-8 pt-6 pb-4 bg-white border-b border-gray-100">
        <button onClick={() => nav('/periodiques')} className="flex items-center gap-1.5 text-xs text-gray-400 hover:text-gray-600 mb-3">
          <ArrowLeft size={13}/> Périodiques
        </button>
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <h1 className="text-xl font-bold text-gray-900 truncate">{abo.titre}</h1>
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 mt-1 text-xs text-gray-400">
              {abo.frequence_nom && <span>{abo.frequence_nom}</span>}
              {abo.cote && <span>Cote : {abo.cote}</span>}
              {abo.localisation && <span>Loc. : {abo.localisation}</span>}
              {abo.site_nom && <span>Site : {abo.site_nom}</span>}
              {abo.fournisseur && <span>Fournisseur : {abo.fournisseur}</span>}
              {abo.date_debut && <span>Du {fmtDate(abo.date_debut)}</span>}
              {abo.date_fin && (
                <span className={new Date(abo.date_fin) < new Date() ? 'text-red-500 font-medium' : ''}>
                  au {fmtDate(abo.date_fin)}
                </span>
              )}
            </div>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            {retards > 0 && (
              <span className="flex items-center gap-1 text-xs text-red-600 bg-red-50 border border-red-100 px-2.5 py-1 rounded-full">
                <AlertTriangle size={11}/>{retards} retard{retards > 1 ? 's' : ''}
              </span>
            )}
            <span className="text-xs text-gray-400">{recus}/{actifs.length} reçus</span>
            <button onClick={() => nav(`/periodiques/${id}/edit`)}
              title="Modifier l'abonnement"
              className="p-2 border border-gray-200 rounded-lg text-gray-400 hover:text-primary hover:border-primary/30 transition-colors">
              <Settings size={14}/>
            </button>
          </div>
        </div>
      </div>

      {/* Cardex / État de collection */}
      {cardex && (
        <div className="px-8 py-0 bg-amber-50/60 border-b border-amber-100">
          <div className="flex items-center justify-between gap-3 py-2.5">
            <div className="flex items-center gap-2.5 min-w-0">
              <Archive size={14} className="text-amber-600 shrink-0"/>
              <span className="text-sm font-medium text-amber-900 truncate">{cardex.resume}</span>
              <span className={clsx('text-xs px-2 py-0.5 rounded-full font-medium shrink-0', {
                'bg-green-100 text-green-700': cardex.completude === 'complete',
                'bg-orange-100 text-orange-700': cardex.completude === 'lacunaire',
                'bg-blue-100 text-blue-700': cardex.completude === 'en_cours',
              })}>
                {cardex.completude === 'complete' ? 'Complet' : cardex.completude === 'lacunaire' ? 'Lacunaire' : 'En cours'}
              </span>
              <span className="text-xs text-amber-600/70">{cardex.nb_recus} reçu{cardex.nb_recus > 1 ? 's' : ''}{cardex.nb_lacunes > 0 && ` · ${cardex.nb_lacunes} lacune${cardex.nb_lacunes > 1 ? 's' : ''}`}</span>
            </div>
            <div className="flex items-center gap-1.5 shrink-0">
              <button onClick={() => recalcMut.mutate()} disabled={recalcMut.isPending}
                title="Recalculer depuis les numéros"
                className="p-1.5 text-amber-500 hover:text-amber-700 rounded-lg hover:bg-amber-100/60 transition-colors">
                <RefreshCw size={13} className={recalcMut.isPending ? 'animate-spin' : ''}/>
              </button>
              <button onClick={() => { setCardexOpen(!cardexOpen); if (!cardexOpen && cardex) { setCardexNote(cardex.note_publique || ''); setCardexNoteInterne(cardex.note_interne || '') } }}
                className="p-1.5 text-amber-500 hover:text-amber-700 rounded-lg hover:bg-amber-100/60 transition-colors">
                {cardexOpen ? <ChevronUp size={13}/> : <ChevronDown size={13}/>}
              </button>
            </div>
          </div>

          {cardexOpen && (
            <div className="pb-3 space-y-2.5">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                {cardex.volume_debut && (
                  <div><span className="text-amber-600/70">Volumes</span><br/><span className="text-amber-900 font-medium">{cardex.volume_debut}{cardex.volume_fin && cardex.volume_fin !== cardex.volume_debut ? ` – ${cardex.volume_fin}` : ''}</span></div>
                )}
                {cardex.numero_debut && (
                  <div><span className="text-amber-600/70">Numéros</span><br/><span className="text-amber-900 font-medium">{cardex.numero_debut}{cardex.numero_fin && cardex.numero_fin !== cardex.numero_debut ? ` – ${cardex.numero_fin}` : ''}</span></div>
                )}
                {cardex.annee_debut && (
                  <div><span className="text-amber-600/70">Années</span><br/><span className="text-amber-900 font-medium">{cardex.annee_debut}{cardex.annee_fin && cardex.annee_fin !== cardex.annee_debut ? ` – ${cardex.annee_fin}` : ''}</span></div>
                )}
                <div><span className="text-amber-600/70">Support</span><br/><span className="text-amber-900 font-medium capitalize">{cardex.support}</span></div>
              </div>

              {cardex.lacunes && cardex.lacunes.length > 0 && (
                <div>
                  <span className="text-xs text-amber-600/70">Lacunes :</span>
                  <div className="flex flex-wrap gap-1 mt-1">
                    {cardex.lacunes.map((l, i) => (
                      <span key={i} className={clsx('text-xs px-2 py-0.5 rounded-full', l.statut === 'manquant' ? 'bg-orange-100 text-orange-700' : 'bg-gray-100 text-gray-600')}>
                        {l.label}{l.annee ? ` (${l.annee})` : ''}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {cardex.texte_brut_import && (
                <div className="bg-amber-100/50 rounded-lg p-2.5 text-xs">
                  <span className="text-amber-600/70 font-medium">Import brut (ancien SIGB) :</span>
                  <p className="text-amber-900 mt-0.5 whitespace-pre-wrap">{cardex.texte_brut_import}</p>
                </div>
              )}

              {!editingCardex ? (
                <div className="flex items-start justify-between gap-4">
                  <div className="space-y-1 text-xs min-w-0">
                    {cardex.note_publique && <p className="text-amber-900"><span className="text-amber-600/70">Note publique :</span> {cardex.note_publique}</p>}
                    {cardex.note_interne && <p className="text-amber-900"><span className="text-amber-600/70">Note interne :</span> {cardex.note_interne}</p>}
                  </div>
                  <button onClick={() => { setEditingCardex(true); setCardexNote(cardex.note_publique || ''); setCardexNoteInterne(cardex.note_interne || '') }}
                    className="text-xs text-amber-600 hover:text-amber-800 shrink-0">
                    <Edit3 size={12}/>
                  </button>
                </div>
              ) : (
                <div className="space-y-2">
                  <div>
                    <label htmlFor={`${uid}-1`} className="text-xs text-amber-600/70 block mb-0.5">Note publique (visible au catalogue)</label>
                    <input id={`${uid}-1`} value={cardexNote} onChange={e => setCardexNote(e.target.value)}
                      className="w-full text-xs border border-amber-200 rounded-lg px-2.5 py-1.5 bg-white focus:outline-none focus:border-amber-400" />
                  </div>
                  <div>
                    <label htmlFor={`${uid}-2`} className="text-xs text-amber-600/70 block mb-0.5">Note interne</label>
                    <input id={`${uid}-2`} value={cardexNoteInterne} onChange={e => setCardexNoteInterne(e.target.value)}
                      className="w-full text-xs border border-amber-200 rounded-lg px-2.5 py-1.5 bg-white focus:outline-none focus:border-amber-400" />
                  </div>
                  <div className="flex gap-2">
                    <button onClick={() => saveCardexMut.mutate({ note_publique: cardexNote, note_interne: cardexNoteInterne })}
                      disabled={saveCardexMut.isPending}
                      className="flex items-center gap-1 text-xs bg-amber-600 text-white px-3 py-1.5 rounded-lg hover:bg-amber-700 disabled:opacity-50">
                      <Save size={11}/> Enregistrer
                    </button>
                    <button onClick={() => setEditingCardex(false)} className="text-xs text-amber-600 px-3 py-1.5">Annuler</button>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      <div className="px-8 pt-3">
        <button onClick={() => setOutils(o => !o)} aria-expanded={outils} className="text-xs text-primary hover:underline">
          {outils ? 'Masquer' : 'Afficher'} les périodes de non-parution et le budget
        </button>
        <button onClick={async () => {
          try {
            const r = await axios.post(`/api/periodiques/${id}/rattacher-articles`).then(x => x.data)
            notifier(`${r.rattaches} article(s) importé(s) rattaché(s) aux numéros.`, 'succes')
          } catch (e) { notifier(messageErreur(e), 'erreur') }
        }} className="text-xs text-primary hover:underline ml-4">Rattacher les articles importés</button>
        {outils && <div className="mt-3"><ReglagesAbonnement abo={abo} onChange={() => qc.invalidateQueries({ queryKey: ['periodique', id] })} /></div>}
      </div>
      {depouille && <DepouillementNumero aboId={Number(id)} numero={depouille} onClose={() => setDepouille(null)} />}

      {/* Toolbar */}
      <div className="px-8 py-3 bg-white border-b border-gray-50 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <h2 className="text-sm font-semibold text-gray-700 flex items-center gap-2">
            <BookOpen size={15} className="text-primary"/>Bulletinage
          </h2>
          {abo.pattern_nom && (
            <span className="text-xs text-gray-400">{abo.pattern_nom}</span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <button onClick={() => setShowAddManuel(true)}
            className="flex items-center gap-1 text-xs text-gray-500 border border-gray-200 rounded-lg px-2.5 py-1.5 hover:bg-gray-50">
            <Plus size={12}/> Ajouter
          </button>
          <button onClick={() => renumMut.mutate()} disabled={renumMut.isPending}
            title="Recalculer la numérotation selon le modèle actuel"
            className="flex items-center gap-1 text-xs text-gray-500 border border-gray-200 rounded-lg px-2.5 py-1.5 hover:bg-gray-50 disabled:opacity-50">
            {renumMut.isPending ? <RefreshCw size={12} className="animate-spin"/> : <RotateCcw size={12}/>}
            Renuméroter
          </button>
          <button onClick={() => genererMut.mutate(52)} disabled={genererMut.isPending}
            className="flex items-center gap-1 text-xs text-primary border border-primary/30 rounded-lg px-2.5 py-1.5 hover:bg-primary/5 disabled:opacity-50">
            {genererMut.isPending ? <RefreshCw size={12} className="animate-spin"/> : <CalendarPlus size={12}/>}
            Générer 1 an
          </button>
        </div>
      </div>

      {/* Content */}
      <div className="flex-1 overflow-auto">
        {showAddManuel && (
          <div className="mx-8 mt-3 flex items-center gap-2 bg-gray-50 rounded-lg p-3">
            <input value={newLabel} onChange={e => setNewLabel(e.target.value)}
              placeholder="Label du numéro (ex: N°81-82)"
              onKeyDown={e => { if (e.key === 'Enter' && newLabel.trim()) addNumeroMut.mutate(newLabel.trim()) }}
              className="flex-1 text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:border-primary" autoFocus />
            <button onClick={() => newLabel.trim() && addNumeroMut.mutate(newLabel.trim())}
              disabled={!newLabel.trim() || addNumeroMut.isPending}
              className="px-3 py-2 bg-primary text-white text-xs font-medium rounded-lg disabled:opacity-50">Ajouter</button>
            <button onClick={() => { setShowAddManuel(false); setNewLabel('') }}
              className="px-3 py-2 text-xs text-gray-400">Annuler</button>
          </div>
        )}

        {actifs.length === 0 ? (
          <div className="text-gray-300 text-sm text-center mt-12">Aucun numéro enregistré. Cliquez « Générer 1 an » pour créer le calendrier.</div>
        ) : (
          <table className="w-full text-sm">
            <thead className="sticky top-0 bg-gray-50 z-[1]">
              <tr className="text-xs text-gray-400 uppercase tracking-wider">
                <SortHeader label="Numéro" sortKey="label" sort={sort} onSort={toggle} className="pl-8 px-3 py-2.5" />
                <SortHeader label="Statut" sortKey="_statutOrd" sort={sort} onSort={toggle} className="px-3 py-2.5" />
                <SortHeader label="Date prévue" sortKey="date_prevue" sort={sort} onSort={toggle} className="px-3 py-2.5" />
                <SortHeader label="Réception" sortKey="date_reception" sort={sort} onSort={toggle} className="px-3 py-2.5" />
                <th className="text-right pr-8 py-2.5 font-medium w-20"></th>
              </tr>
            </thead>
            <tbody>
              {sorted.map(n => {
                const cfg = STATUT_CFG[n.statut] ?? STATUT_CFG.attendu
                return (
                  <tr key={n.id} className={clsx('border-b border-gray-50 hover:bg-gray-50/80 transition-colors cursor-pointer', cfg.row)}
                    onClick={() => setActionNumero(n)}>
                    <td className="pl-8 px-3 py-2 font-medium text-gray-900">{n.label}</td>
                    <td className="px-3 py-2">
                      <span className="inline-flex items-center gap-1.5 text-xs">
                        <span className={clsx('w-2 h-2 rounded-full', cfg.dot)}/>
                        {cfg.label}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-xs text-gray-400">{fmtDate(n.date_prevue)}</td>
                    <td className="px-3 py-2 text-xs text-gray-400">{n.date_reception ? fmtDate(n.date_reception) : ''}</td>
                    <td className="pr-8 py-2 text-right">
                      <div className="flex items-center justify-end gap-1" onClick={e => e.stopPropagation()}>
                        <button onClick={() => { setEditNumero(n); setEditLabel(n.label) }}
                          title="Renommer"
                          className="p-1 text-gray-300 hover:text-gray-500 rounded"><Edit3 size={13}/></button>
                        <button onClick={() => setDepouille(n)} title="Couverture et dépouillement" aria-label={`Couverture et dépouillement de ${n.label}`}
                          className="p-1 text-gray-300 hover:text-primary rounded"><Newspaper size={13}/></button>
                        <button onClick={async () => { if (await demander(`Supprimer ${n.label} ?`, 'Supprimer')) deleteNumeroMut.mutate(n.id) }}
                          title="Supprimer"
                          className="p-1 text-gray-300 hover:text-red-400 rounded"><Trash2 size={13}/></button>
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        )}
      </div>

      {/* Modale réception / actions */}
      {actionNumero && (
        <div className="fixed inset-0 bg-black/40 flex items-end sm:items-center justify-center z-50 p-4">
          <div className="bg-white rounded-2xl shadow-xl w-full max-w-sm">
            <div className="px-5 py-4 border-b border-gray-100">
              <p className="font-semibold text-gray-900">{actionNumero.label}</p>
              <p className="text-xs text-gray-400 mt-0.5">
                {STATUT_CFG[actionNumero.statut]?.label}
                {actionNumero.date_prevue && <> · Prévu {fmtDate(actionNumero.date_prevue)}</>}
              </p>
            </div>
            <div className="p-4 space-y-3">
              {actionNumero.statut !== 'arrive' && (
                <>
                  <div>
                    <label htmlFor={`${uid}-code-barres`} className="text-xs text-gray-500 mb-1 block">Code-barres de l'exemplaire</label>
                    <div className="relative">
                      <Barcode size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-300" />
                      <input id={`${uid}-code-barres`} ref={cbRef} value={codeBarres} onChange={e => setCodeBarres(e.target.value)}
                        placeholder="Scanner ou saisir…"
                        onKeyDown={e => { if (e.key === 'Enter' && codeBarres.trim()) recevoirMut.mutate({ numId: actionNumero.id, statut: 'arrive', code_barres: codeBarres.trim() }) }}
                        className="w-full pl-9 pr-3 py-2.5 border border-gray-200 rounded-xl text-sm focus:outline-none focus:border-primary focus:ring-1 focus:ring-primary/30 font-mono" />
                    </div>
                    {localStorage.getItem('rfid_base_url') && (
                      <p className="text-xs text-blue-400 mt-1 flex items-center gap-1"><Wifi size={10}/> RFID : encodage auto après réception</p>
                    )}
                  </div>
                  {rfidStatus === 'writing' && (
                    <div className="flex items-center gap-2 text-xs text-blue-500 bg-blue-50 rounded-lg px-3 py-2">
                      <RefreshCw size={12} className="animate-spin"/> Encodage RFID…
                    </div>
                  )}
                  {rfidStatus === 'done' && (
                    <div className="flex items-center gap-2 text-xs text-green-600 bg-green-50 rounded-lg px-3 py-2">
                      <CheckCircle2 size={12}/> Exemplaire créé + RFID encodée
                    </div>
                  )}
                  <ActionBtn icon={CheckCircle2} label={codeBarres.trim() ? "Réceptionner + créer exemplaire" : "Réceptionner (sans CB)"} color="green"
                    loading={recevoirMut.isPending}
                    onClick={() => recevoirMut.mutate({ numId: actionNumero.id, statut: 'arrive', code_barres: codeBarres.trim() || undefined })} />
                </>
              )}
              {(actionNumero.statut === 'attendu' || actionNumero.statut === 'retard') && (
                <ActionBtn icon={XCircle} label="Marquer manquant" color="orange"
                  loading={patchMut.isPending}
                  onClick={() => patchMut.mutate({ numId: actionNumero.id, statut: 'manquant' })} />
              )}
              {actionNumero.statut !== 'lacune' && actionNumero.statut !== 'arrive' && (
                <ActionBtn icon={XCircle} label="Déclarer lacune" color="gray"
                  loading={patchMut.isPending}
                  onClick={() => patchMut.mutate({ numId: actionNumero.id, statut: 'lacune' })} />
              )}
              {actionNumero.statut === 'arrive' && (
                <ActionBtn icon={RefreshCw} label="Annuler réception" color="gray"
                  loading={patchMut.isPending}
                  onClick={() => patchMut.mutate({ numId: actionNumero.id, statut: 'attendu' })} />
              )}
            </div>
            <div className="px-4 pb-4">
              <button onClick={() => { setActionNumero(null); setCodeBarres('') }}
                className="w-full py-2 text-sm text-gray-500 hover:text-gray-700 border border-gray-200 rounded-lg">Fermer</button>
            </div>
          </div>
        </div>
      )}

      {/* Modale renommage */}
      {editNumero && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-2xl shadow-xl w-full max-w-sm p-5">
            <p className="text-sm font-semibold text-gray-900 mb-3">Renommer le numéro</p>
            <input value={editLabel} onChange={e => setEditLabel(e.target.value)}
              onKeyDown={e => { if (e.key === 'Enter' && editLabel.trim()) editNumeroMut.mutate({ numId: editNumero.id, label: editLabel.trim() }) }}
              className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 mb-3 focus:outline-none focus:border-primary" autoFocus />
            <div className="flex gap-2">
              <button onClick={() => editLabel.trim() && editNumeroMut.mutate({ numId: editNumero.id, label: editLabel.trim() })}
                disabled={!editLabel.trim() || editNumeroMut.isPending}
                className="flex-1 py-2 bg-primary text-white text-sm font-medium rounded-lg disabled:opacity-50">
                {editNumeroMut.isPending ? 'Enregistrement…' : 'Enregistrer'}
              </button>
              <button onClick={() => { setEditNumero(null); setEditLabel('') }}
                className="px-4 py-2 text-sm text-gray-500 border border-gray-200 rounded-lg">Annuler</button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

function ActionBtn({ icon: Icon, label, color, loading, onClick }: {
  icon: any; label: string; color: string; loading: boolean; onClick: () => void
}) {
  const colors: Record<string, string> = {
    green:  'border-green-200 text-green-700 hover:bg-green-50',
    orange: 'border-orange-200 text-orange-700 hover:bg-orange-50',
    gray:   'border-gray-200 text-gray-600 hover:bg-gray-50',
  }
  return (
    <button onClick={onClick} disabled={loading}
      className={clsx('w-full flex items-center gap-3 px-4 py-2.5 rounded-xl border text-sm font-medium transition-colors disabled:opacity-50', colors[color])}>
      {loading ? <RefreshCw size={15} className="animate-spin"/> : <Icon size={15}/>}
      {label}
    </button>
  )
}
