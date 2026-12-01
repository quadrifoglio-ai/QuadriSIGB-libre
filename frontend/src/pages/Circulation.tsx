import React, { useState, useEffect, useRef, useCallback, useId } from 'react'
import { useSearchParams, useLocation, Link, useNavigate } from 'react-router-dom'
import axios from 'axios'
import { useSite } from '../contexts/SiteContext'
import { useOffline } from '../contexts/OfflineContext'
import { clsx } from 'clsx'
import { ArrowDownLeft, ArrowUpRight, AlertTriangle, RefreshCw, User, BookOpen, Clock, CheckCircle2, Search, Cpu, ArrowRightLeft, PackageCheck, Printer, Download, FileUp, MessageSquare, WifiOff, Wifi, ShoppingBasket, ClipboardPaste, ChevronDown, ChevronRight, Ticket, Camera } from 'lucide-react'
import ScanButton from '../components/ScanButton'
import { enregistrerPretSecours, enregistrerRetourSecours, type PretSecours } from '../lib/offlineDb'
import AlertesLecteur, { type Alertes } from '../components/AlertesLecteur'
import ReservationRapide from '../components/ReservationRapide'
import { emettreSignal } from '../lib/signal'
import { api } from '../lib/api'
import { BarreGuichet, usageGuichet } from '../components/BarreGuichet'
import { printTicket as printTicketAuto } from '../lib/print'
import SortHeader from '../components/SortHeader'
import SituationFinanciere from '../components/SituationFinanciere'
import { useSort } from '../hooks/useSort'
import { dateFr, montantFr } from '../lib/format'
import { libelleSuspension, type SituationUsager } from '../lib/situation'

// ── RFID helpers ─────────────────────────────────────────────────────────────

interface RfidTag  { Id: string; IsSecured: boolean }
interface RfidItem { Id: string; Tags: RfidTag[] }

const rfidUrl = () => localStorage.getItem('rfid_url') || 'http://localhost:21645/TagService/Web/'

async function rfidGetItems(): Promise<RfidItem[]> {
  try {
    const r = await fetch(rfidUrl() + 'GetItems')
    if (!r.ok) return []
    const data = await r.json()
    return data.GetItemsResult ?? []
  } catch { return [] }
}

async function rfidSetSecurity(items: RfidItem[], barcode: string, secured: boolean) {
  const item = items.find(i => i.Id === barcode)
  if (!item) return
  for (const tag of item.Tags) {
    await fetch(rfidUrl() + 'SetTagSecurity', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json; charset=utf-8' },
      body: JSON.stringify({ tagId: tag.Id, isSecured: secured }),
    }).catch(() => {})
  }
}

// ── Print helpers ─────────────────────────────────────────────────────────────

function printSlip(html: string) {
  const w = window.open('', '_blank', 'width=620,height=900')
  if (!w) return
  w.document.write(html)
  w.document.close()
  w.focus()
  setTimeout(() => w.print(), 300)
}

const SLIP_STYLE = `<style>
  body{font-family:'Courier New',monospace;font-size:12px;margin:12mm;color:#000}
  h1{font-size:14px;font-weight:bold;text-align:center;margin:0 0 3px}
  .c{text-align:center}.s{font-size:10px;color:#333}.b{font-weight:bold}
  hr{border:none;border-top:1px dashed #000;margin:6px 0}
  table{width:100%;border-collapse:collapse}
  th{text-align:left;font-size:11px;font-weight:bold;padding:2px 3px;border-bottom:1px solid #000}
  td{font-size:11px;padding:2px 3px;vertical-align:top}.r{text-align:right}
  @media print{body{margin:5mm}}
</style>`

function ticketPretHTML(usager: Usager, prets: Pret[], siteNom: string) {
  const now = new Date().toLocaleString('fr-FR')
  const lignes = prets.map(p => `
    <tr><td class="b">${p.titre}</td><td class="r">${dateFr(p.date_retour_prevue)}</td></tr>
    ${p.cote ? `<tr><td class="s" colspan="2">Cote : ${p.cote}</td></tr>` : ''}
  `).join('')
  return `<!DOCTYPE html><html><head><meta charset="utf-8">${SLIP_STYLE}</head><body>
    <h1>${siteNom}</h1><div class="c s">${now}</div><hr/>
    <div><b>${((usager.prenom ?? '') + ' ' + usager.nom).trim()}</b> &nbsp; N° ${usager.numero}</div>
    ${usager.date_expiration ? `<div class="s">Abonnement valide jusqu'au ${dateFr(usager.date_expiration)}</div>` : ''}
    <hr/>
    <table><thead><tr><th>Document</th><th class="r">Retour prévu</th></tr></thead>
    <tbody>${lignes}</tbody></table>
    <hr/>
    <div class="c s">${prets.length} document${prets.length > 1 ? 's' : ''} en cours · Merci de votre visite</div>
  </body></html>`
}

function recuRetourHTML(pret: Pret, siteNom: string) {
  const now = new Date().toLocaleString('fr-FR')
  return `<!DOCTYPE html><html><head><meta charset="utf-8">${SLIP_STYLE}</head><body>
    <h1>${siteNom}</h1><div class="c s">Reçu de retour · ${now}</div><hr/>
    <div class="b">${pret.titre}</div>
    ${pret.cote ? `<div class="s">Cote : ${pret.cote}</div>` : ''}
    <hr/>
    ${pret.usager_nom ? `<div class="s">Rendu par : ${pret.usager_nom}</div>` : ''}
    ${pret.retard_jours > 0
      ? `<div class="b" style="margin-top:4px">Retard : ${pret.retard_jours} jour${pret.retard_jours > 1 ? 's' : ''}</div>`
      : '<div style="margin-top:4px">Retour dans les délais ✓</div>'}
    ${pret.sanctions?.amende ? `<div class="b" style="margin-top:4px">Amende : ${montantFr(pret.sanctions.amende.montant)}</div>` : ''}
    ${pret.sanctions?.suspension ? `<div class="b" style="margin-top:4px">Suspendu jusqu'au ${dateFr(pret.sanctions.suspension.date_fin)}</div>` : ''}
    <hr/><div class="c s">Merci de votre visite</div>
  </body></html>`
}

const TICKET_RESA_STYLE = `<style>
  body{font-family:'Courier New',monospace;font-size:12px;margin:8mm;color:#000;width:72mm}
  .dest{font-size:28px;font-weight:bold;text-align:center;margin:4mm 0;letter-spacing:1px;text-transform:uppercase;border:2px solid #000;padding:4mm 2mm}
  .c{text-align:center}.s{font-size:10px;color:#333}.b{font-weight:bold}
  hr{border:none;border-top:1px dashed #000;margin:4mm 0}
  .info{font-size:12px;margin:2mm 0}
  @media print{body{margin:3mm}}
</style>`

function ticketResaHTML(resa: any) {
  const now = new Date().toLocaleDateString('fr-FR')
  const expiration = resa.date_expiration ? new Date(resa.date_expiration).toLocaleDateString('fr-FR') : ''
  return `<!DOCTYPE html><html><head><meta charset="utf-8">${TICKET_RESA_STYLE}</head><body>
    <div class="dest">${resa.site_nom || 'Bibliothèque'}</div>
    <div class="c" style="font-size:14px;font-weight:bold;margin-bottom:3mm">Expiration : ${expiration}</div>
    <hr/>
    <div class="info"><span class="b">Réservataire :</span> ${resa.usager_prenom || ''} ${resa.usager_nom || ''}</div>
    <div class="info"><span class="b">N° carte :</span> ${resa.usager_numero || ''}</div>
    <hr/>
    <div class="info"><span class="b">Document :</span> ${resa.titre || ''}</div>
    ${resa.cote ? `<div class="info"><span class="b">Cote :</span> ${resa.cote}</div>` : ''}
    ${resa.code_barres ? `<div class="info"><span class="b">CB :</span> ${resa.code_barres}</div>` : ''}
    <hr/>
    <div class="info"><span class="b">Date :</span> ${now}</div>
    <hr/>
    <div class="c s">Ticket de réservation</div>
  </body></html>`
}

// ── Types ─────────────────────────────────────────────────────────────────────

interface Usager {
  id: number; nom: string; prenom?: string; numero: string
  date_expiration?: string; actif: boolean
  type_abonnement?: { nom: string; quota_pret: number }
}

interface Pret {
  id: number; exemplaire_id: number; usager_id: number
  date_pret: string; date_retour_prevue?: string; date_retour_effective?: string
  statut: string; code_barres?: string; cote?: string; titre: string
  usager_nom: string; usager_numero: string; retard_jours: number
  nb_prolongations: number; nb_prolongations_max?: number | null
  retour_reclame?: boolean; sur_place?: boolean; note?: string | null
  notice_id?: number; retrouve?: boolean
  alertes?: { document?: string | null; hors_site?: string | null; retour_impose?: string | null; deja_emprunte?: { date_pret: string; date_retour?: string | null } | null; lecteur?: Alertes | null }
  sanctions?: { amende?: { montant: number } | null; suspension?: { date_fin: string; jours: number } | null }
  transit?: { en_transit: boolean; site_origine: string; site_destination: string; arrive?: boolean } | null
  retrait_deplace?: string | null
  flottant?: { flottant: boolean; nouveau_site: string } | null
  transit_recu?: boolean
  action?: string; action_libelle?: string
  resa_activee?: { resa_id: number; usager_id: number; usager_nom?: string; usager_prenom?: string; titre?: string; site_nom?: string; site_id?: number; date_expiration?: string } | null
}

interface Transit {
  id: number; exemplaire_id: number; code_barres: string; titre: string
  site_origine_id: number; site_destination_id: number
  site_origine_nom: string; site_destination_nom: string
  statut: string; created_at: string
}

interface Stats {
  en_cours: number; prets_aujourd_hui: number
  retours_aujourd_hui: number; retards: number
}

// ── Prêt de secours (mode offline) ──────────────────────────────────────────

function PretSecoursPanel({ siteId, surQuitter }: { siteId: number; surQuitter?: () => void }) {
  const uid = useId()
  const { pendingCount, refresh } = useOffline()
  const [mode, setMode] = useState<'pret' | 'retour'>('pret')
  const [numeroUsager, setNumeroUsager] = useState('')
  const [codeBarres, setCodeBarres] = useState('')
  const [pretsLocaux, setPretsLocaux] = useState<PretSecours[]>([])
  const [lastPret, setLastPret] = useState<PretSecours | null>(null)
  const usagerRef = useRef<HTMLInputElement>(null)
  const itemRef = useRef<HTMLInputElement>(null)

  useEffect(() => { (mode === 'pret' ? usagerRef : itemRef).current?.focus() }, [mode])
  useEffect(() => {
    import('../lib/offlineDb').then(m => m.getPretsPending()).then(setPretsLocaux)
  }, [pendingCount])

  async function enregistrer() {
    const num = numeroUsager.trim()
    const cb = codeBarres.trim()
    if (!cb || (mode === 'pret' && !num)) return
    const pret = mode === 'pret' ? await enregistrerPretSecours(num, cb, siteId) : await enregistrerRetourSecours(cb, siteId)
    setLastPret(pret)
    setPretsLocaux(prev => [...prev, pret])
    setCodeBarres('')
    setNumeroUsager('')
    await refresh()
    ;(mode === 'pret' ? usagerRef : itemRef).current?.focus()
  }

  function handleUsagerKey(e: React.KeyboardEvent) {
    if (e.key === 'Enter' && numeroUsager.trim()) {
      e.preventDefault()
      itemRef.current?.focus()
    }
  }

  function handleItemKey(e: React.KeyboardEvent) {
    if (e.key === 'Enter') {
      e.preventDefault()
      enregistrer()
    }
  }

  return (
    <div className="flex flex-col h-full bg-surface" data-testid="mode-secours">
      <div className="px-8 pt-6 pb-0">
        <div className="flex items-center gap-3">
          <WifiOff size={22} className="text-amber-600" />
          <h1 className="text-2xl font-bold text-amber-700">Mode de secours</h1>
          {surQuitter && <button onClick={surQuitter} className="ml-auto px-3 py-1.5 rounded-lg border border-amber-300 text-xs text-amber-800 hover:bg-amber-50">Quitter et restituer les opérations</button>}
        </div>
        <p className="text-sm text-gray-500 mt-2">
          Le logiciel est indisponible. Enregistrez les prêts et les retours : ils seront restitués à leur date d'origine dès le retour du service, avec un rapport.
        </p>
      </div>

      <div className="flex-1 p-8">
        <div className="max-w-lg mx-auto space-y-6">
          <div className="flex gap-1 bg-amber-100/60 rounded-xl p-1 w-fit">
            {(['pret', 'retour'] as const).map(m => (
              <button key={m} onClick={() => setMode(m)} className={clsx('px-4 py-2 rounded-lg text-sm font-medium', mode === m ? 'bg-white shadow text-amber-800' : 'text-amber-700')}>{m === 'pret' ? 'Prêt' : 'Retour'}</button>
            ))}
          </div>
          {/* Formulaire */}
          <div className="bg-white rounded-2xl border-2 border-amber-200 p-6 space-y-4">
            {mode === 'pret' && <div>
              <label htmlFor={`${uid}-1`} className="block text-sm font-medium text-gray-700 mb-1">N° carte usager</label>
              <input id={`${uid}-1`} ref={usagerRef} type="text" value={numeroUsager} onChange={e => setNumeroUsager(e.target.value)}
                onKeyDown={handleUsagerKey} placeholder="Scanner ou saisir le numéro de carte"
                className="w-full px-4 py-3 border border-gray-300 rounded-xl text-lg font-mono focus:border-amber-500 focus:ring-1 focus:ring-amber-500 outline-none" />
            </div>}
            <div>
              <label htmlFor={`${uid}-2`} className="block text-sm font-medium text-gray-700 mb-1">Code-barres exemplaire</label>
              <input id={`${uid}-2`} ref={itemRef} type="text" value={codeBarres} onChange={e => setCodeBarres(e.target.value)}
                onKeyDown={handleItemKey} placeholder="Scanner ou saisir le code-barres"
                className="w-full px-4 py-3 border border-gray-300 rounded-xl text-lg font-mono focus:border-amber-500 focus:ring-1 focus:ring-amber-500 outline-none" />
            </div>
            <button onClick={enregistrer} disabled={!codeBarres.trim() || (mode === 'pret' && !numeroUsager.trim())}
              className="w-full py-3 rounded-xl text-white font-semibold bg-amber-600 hover:bg-amber-700 disabled:bg-gray-300 disabled:cursor-not-allowed transition-colors text-base">
              {mode === 'pret' ? 'Enregistrer le prêt' : 'Enregistrer le retour'}
            </button>
          </div>

          {/* Dernière opération */}
          {lastPret && (
            <div className="bg-green-50 border border-green-200 rounded-xl p-4 text-sm text-green-700 flex items-center gap-2">
              <CheckCircle2 size={16} />
              <span>{lastPret.type === 'retour' ? 'Retour enregistré' : <>Prêt enregistré : lecteur <strong className="font-mono">{lastPret.numero_usager}</strong></>} : exemplaire <strong className="font-mono">{lastPret.code_barres_item}</strong></span>
            </div>
          )}

          {/* File d'attente */}
          {pretsLocaux.length > 0 && (
            <div className="bg-white rounded-2xl border border-gray-200 p-4">
              <h3 className="text-sm font-semibold text-gray-700 mb-3">
                {pretsLocaux.length} opération{pretsLocaux.length > 1 ? 's' : ''} en attente de restitution
              </h3>
              <div className="space-y-1.5 max-h-60 overflow-y-auto">
                {pretsLocaux.map((p, i) => (
                  <div key={p.id || i} className="flex items-center justify-between text-xs bg-gray-50 rounded-lg px-3 py-2">
                    <span className="font-mono text-gray-600">{p.type === 'retour' ? 'Retour' : `Prêt ${p.numero_usager}`} : {p.code_barres_item}</span>
                    <span className="text-gray-400">{new Date(p.timestamp).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

// ── Composant principal ───────────────────────────────────────────────────────

export default function Circulation() {
  const [searchParams] = useSearchParams()
  const location = useLocation()
  const initialModeFromPath = (() => {
    if (location.pathname === '/retour') return 'retour' as const
    if (location.pathname === '/transits') return 'transits' as const
    if (location.pathname === '/pret') return 'pret' as const
    return (searchParams.get('tab') as any) ?? 'pret'
  })()
  const hideTabs = ['/pret', '/retour', '/transits'].includes(location.pathname)
  const [mode, setMode] = useState<'pret' | 'retour' | 'transits'>(initialModeFromPath)
  useEffect(() => { setMode(initialModeFromPath) }, [location.pathname])
  const [stats, setStats] = useState<Stats | null>(null)
  const [retards, setRetards] = useState<Pret[]>([])
  const [nbTransits, setNbTransits] = useState(0)
  const [message, setMessage] = useState<{ type: 'ok' | 'err'; text: string } | null>(null)
  const { siteActif } = useSite()
  const { isOnline, pendingCount, conflicts, replayStatus, replayResult, dismissReplayResult, replayNow } = useOffline()
  const { sorted: retardsSorted, sort: retardsSort, toggle: retardsSortBy } = useSort<Pret>(retards)

  useEffect(() => { if (isOnline) loadStats() }, [isOnline])

  async function loadStats() {
    try {
      const [s, r, ts] = await Promise.all([
        axios.get('/api/circulation/stats').then(r => r.data),
        axios.get('/api/circulation/prets?statut=en_cours&limit=200').then(r => r.data.items ?? r.data),
        axios.get('/api/transits/stats').then(r => r.data).catch(() => ({ en_cours: 0 })),
      ])
      setStats(s)
      const today = new Date().toISOString().slice(0, 10)
      setRetards((r as Pret[]).filter(p => p.date_retour_prevue && p.date_retour_prevue < today))
      setNbTransits(ts.en_cours ?? 0)
    } catch {}
  }

  function flash(type: 'ok' | 'err', text: string) {
    if (type === 'err') emettreSignal('erreur')
    setMessage({ type, text })
    setTimeout(() => setMessage(null), 5000)
  }

  // Une panne du serveur laisse le réseau du poste intact : l'agent passe alors en secours à la main.
  const [secoursManuel, setSecoursManuel] = useState(() => { try { return sessionStorage.getItem('guichet_secours') === '1' } catch { return false } })
  const poserSecours = (v: boolean) => { try { sessionStorage.setItem('guichet_secours', v ? '1' : '0') } catch { /* sans stockage */ } setSecoursManuel(v); if (!v) replayNow() }
  if (!isOnline || secoursManuel) {
    return <PretSecoursPanel siteId={siteActif?.id ?? 1} surQuitter={isOnline ? () => poserSecours(false) : undefined} />
  }

  return (
    <div className="flex flex-col h-full bg-surface">
      {/* Bandeau résultat replay */}
      {replayResult && (
        <div className="mx-8 mt-4 px-4 py-3 rounded-xl text-sm font-medium flex items-center gap-2 bg-blue-50 border border-blue-200 text-blue-700">
          <Wifi size={15} />
          Service rétabli : {replayResult.done} opération{replayResult.done > 1 ? 's' : ''} de secours restituée{replayResult.done > 1 ? 's' : ''}
          {replayResult.conflicts > 0 && <span className="text-red-600 ml-1">({replayResult.conflicts} conflit{replayResult.conflicts > 1 ? 's' : ''})</span>}
          {replayResult.rapportId && <Link to="/circulation-outils" className="underline ml-2">Rapport n° {replayResult.rapportId}</Link>}
          <button onClick={dismissReplayResult} className="ml-auto text-blue-400 hover:text-blue-600 text-xs">Fermer</button>
        </div>
      )}

      {/* Prêts de secours en attente alors que le réseau est revenu (ex. après un redémarrage du poste) */}
      {pendingCount > 0 && (
        <div className="mx-8 mt-4 px-4 py-3 rounded-xl text-sm font-medium flex items-center gap-2 bg-amber-50 border border-amber-200 text-amber-800">
          <WifiOff size={15} />
          {pendingCount} opération{pendingCount > 1 ? 's' : ''} de secours en attente de restitution.
          <button onClick={replayNow} disabled={replayStatus === 'replaying'}
            className="ml-auto px-3 py-1.5 rounded-lg bg-amber-600 text-white text-xs font-semibold hover:bg-amber-700 disabled:opacity-50">
            {replayStatus === 'replaying' ? 'Restitution…' : 'Restituer maintenant'}
          </button>
        </div>
      )}

      {/* Conflits en attente */}
      {conflicts.length > 0 && (
        <div className="mx-8 mt-4 px-4 py-3 rounded-xl text-sm bg-red-50 border border-red-200 text-red-700">
          <div className="flex items-center gap-2 font-medium mb-2">
            <AlertTriangle size={15} /> {conflicts.length} opération{conflicts.length > 1 ? 's' : ''} de secours en conflit
          </div>
          {conflicts.map(c => (
            <div key={c.id} className="flex items-center justify-between text-xs bg-red-100/50 rounded-lg px-3 py-2 mb-1">
              <span className="font-mono">{c.type === 'retour' ? 'Retour' : c.numero_usager} : {c.code_barres_item}</span>
              <span className="text-red-500 mr-2">{c.error}</span>
            </div>
          ))}
        </div>
      )}

      {/* Header */}
      <div className="px-8 pt-6 pb-0">
        <div className="flex items-center justify-between gap-3">
          <h1 className="text-2xl font-bold text-gray-900">{mode === "retour" ? "Retour" : mode === "transits" ? "Transits" : "Prêt"}</h1>
          <button onClick={() => poserSecours(true)} className="text-xs text-amber-700 border border-amber-200 rounded-lg px-2.5 py-1 hover:bg-amber-50 flex items-center gap-1"><WifiOff size={12} />Passer en mode de secours</button>
        </div>
        <BarreGuichet />

        {/* Stats bar */}
        {stats && (
          <div className="flex gap-4 mt-4">
            <StatCard label="En cours" value={stats.en_cours} color="blue" />
            <StatCard label="Prêtés aujourd'hui" value={stats.prets_aujourd_hui} color="green" />
            <StatCard label="Retournés aujourd'hui" value={stats.retours_aujourd_hui} color="gray" />
            <StatCard label="En retard" value={stats.retards} color={stats.retards > 0 ? 'red' : 'gray'} />
          </div>
        )}

        {/* Tabs */}
        {!hideTabs && <div className="flex gap-1 mt-5 border-b border-gray-200">
          <button onClick={() => setMode('pret')}
            className={clsx('px-5 py-2.5 text-sm font-medium rounded-t-lg transition-colors',
              mode === 'pret' ? 'bg-white border border-b-white border-gray-200 text-primary -mb-px' : 'text-gray-500 hover:text-gray-700')}>
            <ArrowUpRight size={14} className="inline mr-1.5"/>Prêter
          </button>
          <button onClick={() => setMode('retour')}
            className={clsx('px-5 py-2.5 text-sm font-medium rounded-t-lg transition-colors',
              mode === 'retour' ? 'bg-white border border-b-white border-gray-200 text-primary -mb-px' : 'text-gray-500 hover:text-gray-700')}>
            <ArrowDownLeft size={14} className="inline mr-1.5"/>Retourner
          </button>
          <button onClick={() => setMode('transits')}
            className={clsx('px-5 py-2.5 text-sm font-medium rounded-t-lg transition-colors relative',
              mode === 'transits' ? 'bg-white border border-b-white border-gray-200 text-primary -mb-px' : 'text-gray-500 hover:text-gray-700')}>
            <ArrowRightLeft size={14} className="inline mr-1.5"/>Transits
            {nbTransits > 0 && (
              <span className="ml-1.5 inline-flex items-center justify-center w-4 h-4 rounded-full bg-amber-500 text-white text-[10px] font-bold">{nbTransits}</span>
            )}
          </button>
        </div>}
      </div>

      {/* Flash message */}
      {message && (
        <div className={clsx('mx-8 mt-4 px-4 py-3 rounded-xl text-sm font-medium flex items-center gap-2',
          message.type === 'ok' ? 'bg-green-50 text-green-700 border border-green-200'
                                 : 'bg-red-50 text-red-700 border border-red-200'
        )}>
          {message.type === 'ok' ? <CheckCircle2 size={15}/> : <AlertTriangle size={15}/>}
          {message.text}
        </div>
      )}

      {/* Panels */}
      <div className="flex-1 overflow-auto px-8 py-5 space-y-6">
        {mode === 'pret' && <PretPanel onDone={(msg) => { flash('ok', msg); loadStats() }} onError={(msg) => flash('err', msg)} />}
        {mode === 'retour' && <RetourPanel siteRetourId={siteActif?.id ?? 1} onDone={(msg, isTransit) => { flash(isTransit ? 'ok' : 'ok', msg); loadStats() }} onError={(msg) => flash('err', msg)} />}
        {mode === 'transits' && <TransitsPanel siteId={siteActif?.id ?? 1} onDone={(msg) => { flash('ok', msg); loadStats() }} onError={(msg) => flash('err', msg)} />}


        {/* Retards */}
        {retards.length > 0 && (
          <div>
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-sm font-semibold text-red-600 flex items-center gap-2">
                <AlertTriangle size={15}/> {retards.length} exemplaire{retards.length > 1 ? 's' : ''} en retard
              </h2>
              <button
                onClick={() => {
                  const header = 'Usager;Numéro;Titre;Cote;Date retour prévue;Jours de retard'
                  const rows = retards.map(p =>
                    [p.usager_nom, p.usager_numero, p.titre, p.cote ?? '', p.date_retour_prevue ?? '', p.retard_jours].join(';')
                  )
                  const csv = [header, ...rows].join('\n')
                  const a = document.createElement('a')
                  a.href = URL.createObjectURL(new Blob(['\uFEFF' + csv], { type: 'text/csv;charset=utf-8' }))
                  a.download = `retards_${new Date().toISOString().slice(0,10)}.csv`
                  a.click()
                }}
                className="flex items-center gap-1.5 px-3 py-1.5 text-xs text-gray-500 border border-gray-200 rounded-lg hover:bg-gray-50 transition-colors">
                <Download size={12}/>Exporter CSV
              </button>
            </div>
            <div className="bg-white rounded-xl border border-red-100 overflow-hidden">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-gray-100 text-xs text-gray-400 uppercase">
                    <SortHeader label="Usager" sortKey="usager_nom" sort={retardsSort} onSort={retardsSortBy} className="text-left px-4 py-2.5" />
                    <SortHeader label="Titre" sortKey="titre" sort={retardsSort} onSort={retardsSortBy} className="text-left px-4 py-2.5" />
                    <SortHeader label="Cote" sortKey="cote" sort={retardsSort} onSort={retardsSortBy} className="text-left px-4 py-2.5" />
                    <SortHeader label="Retard" sortKey="retard_jours" sort={retardsSort} onSort={retardsSortBy} className="text-right px-4 py-2.5" />
                  </tr>
                </thead>
                <tbody>
                  {retardsSorted.map(p => (
                    <tr key={p.id} className="border-b border-gray-50 hover:bg-red-50/30">
                      <td className="px-4 py-2.5 font-medium text-gray-800">{p.usager_nom}<span className="text-gray-400 ml-1 text-xs">#{p.usager_numero}</span></td>
                      <td className="px-4 py-2.5 text-gray-600 max-w-xs truncate">{p.titre}</td>
                      <td className="px-4 py-2.5 text-gray-400">{p.cote || ''}</td>
                      <td className="px-4 py-2.5 text-right">
                        <span className="text-red-600 font-semibold">{p.retard_jours}j</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

// ── Panel Prêter ──────────────────────────────────────────────────────────────

function PretPanel({ onDone, onError }: { onDone: (m: string) => void; onError: (m: string) => void }) {
  const uid = useId()
  const { siteActif } = useSite()
  const { usagerActif, poserUsager } = usageGuichet()
  const [reserver, setReserver] = useState<{ noticeId?: number; titre?: string } | null>(null)
  const [alertesDossier, setAlertesDossier] = useState<Alertes | null>(null)
  const [usagerQ, setUsagerQ] = useState('')
  const [usagers, setUsagers] = useState<Usager[]>([])
  const [usager, setUsager] = useState<Usager | null>(null)
  const [prets, setPrets] = useState<Pret[]>([])
  const [cb, setCb] = useState('')
  const [loading, setLoading] = useState(false)
  const [dernierPret, setDernierPret] = useState<Pret | null>(null)
  const [perduForm, setPerduForm] = useState<{ pretId: number; montant: string } | null>(null)
  const [surPlace, setSurPlace] = useState(false)
  const [lotResults, setLotResults] = useState<{ code_barres: string; ok: boolean; titre?: string; date_retour_prevue?: string; erreur?: string }[] | null>(null)
  const [noteEditing, setNoteEditing] = useState<number | null>(null)
  const [noteValue, setNoteValue] = useState('')
  const cbRef = useRef<HTMLInputElement>(null)
  const usagerInputRef = useRef<HTMLInputElement>(null)
  useEffect(() => { const t = setTimeout(() => usagerInputRef.current?.focus(), 150); return () => clearTimeout(t) }, [])
  const lotInputRef = useRef<HTMLInputElement>(null)
  const [alertes, setAlertes] = useState<{ marqueurs: any[]; messages: any[] }>({ marqueurs: [], messages: [] })
  // « null » tant que la carte n'est pas lue, « indisponible » si la route a
  // échoué : un silence ne doit pas passer pour un lecteur sans dette.
  const [situation, setSituation] = useState<SituationUsager | 'indisponible' | null>(null)
  const [showCatRapide, setShowCatRapide] = useState<string | null>(null)
  const [catTitre, setCatTitre] = useState('')
  const [catCote, setCatCote] = useState('')

  useEffect(() => {
    if (usagerQ.length < 2) { setUsagers([]); return }
    const t = setTimeout(async () => {
      try {
        const r = await axios.get(`/api/usagers?q=${encodeURIComponent(usagerQ)}&limit=8`).then(r => r.data)
        const items: Usager[] = r.items ?? r
        const trimmed = usagerQ.trim()
        const exact = items.find(u => u.numero === trimmed || (u as any).carte_exacte)
        if (exact) { selectUsager(exact); return }
        setUsagers(items)
      } catch {}
    }, 300)
    return () => clearTimeout(t)
  }, [usagerQ])

  useEffect(() => {
    if (usagerActif && !usager) axios.get(`/api/usagers/${usagerActif}`).then(r => selectUsager(r.data)).catch(() => poserUsager(null))
  }, [usagerActif])

  async function selectUsager(u: Usager) {
    poserUsager(u.id); setAlertesDossier(null)
    setUsager(u); setUsagers([]); setUsagerQ(`${u.prenom ?? ''} ${u.nom} (${u.numero})`.trim())
    // La situation du lecteur précédent disparaît avant l'appel, sinon l'agent
    // lirait une dette qui n'est pas celle du lecteur qu'il a devant lui.
    setSituation(null)
    const [p, marq, msgs, sit] = await Promise.all([
      axios.get(`/api/circulation/prets/usager/${u.id}`).then(r => r.data),
      axios.get(`/api/usagers/${u.id}/marqueurs`).then(r => r.data).catch(() => []),
      axios.get(`/api/usagers/${u.id}/messages-circulation`).then(r => r.data).catch(() => []),
      axios.get(`/api/amendes/usager/${u.id}/situation`)
        .then(r => r.data as SituationUsager)
        .catch(() => 'indisponible' as const),
    ])
    setPrets((p as Pret[]).filter(x => x.statut === 'en_cours'))
    setAlertes({ marqueurs: marq, messages: msgs })
    setSituation(sit)
    setTimeout(() => cbRef.current?.focus(), 100)
  }

  async function autoPret(code: string) {
    if (!usager || !code.trim()) return
    setCb(code)
    setLoading(true)
    try {
      const r = await axios.post('/api/circulation/pret', { code_barres: code.trim(), usager_id: usager.id, sur_place: surPlace, site_pret_id: siteActif?.id }).then(r => r.data) as Pret
      onDone(`Prêt enregistré : "${r.titre}" jusqu'au ${dateFr(r.date_retour_prevue)}`)
      if (r.alertes?.document || r.alertes?.deja_emprunte || r.alertes?.hors_site) emettreSignal('alerte')
      setDernierPret(r)
      setCb('')
      const p = await axios.get(`/api/circulation/prets/usager/${usager.id}`).then(r => r.data)
      setPrets((p as Pret[]).filter(x => x.statut === 'en_cours'))
    } catch (err: any) {
      const detail = err.response?.data?.detail ?? err.detail ?? err.message ?? 'Erreur'
      onError(detail)
      setCb('')
    } finally { setLoading(false) }
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    if (!usager || !cb.trim()) return
    setLoading(true)
    try {
      const r = await axios.post('/api/circulation/pret', { code_barres: cb.trim(), usager_id: usager.id, sur_place: surPlace, site_pret_id: siteActif?.id }).then(r => r.data) as Pret
      onDone(`Prêt enregistré : "${r.titre}" jusqu'au ${dateFr(r.date_retour_prevue)}`)
      if (r.alertes?.document || r.alertes?.deja_emprunte || r.alertes?.hors_site) emettreSignal('alerte')
      setDernierPret(r)
      setCb('')
      const p = await axios.get(`/api/circulation/prets/usager/${usager.id}`).then(r => r.data)
      setPrets((p as Pret[]).filter(x => x.statut === 'en_cours'))
      cbRef.current?.focus()
    } catch (err: any) {
      const detail = err.response?.data?.detail ?? err.detail ?? err.message ?? 'Erreur'
      if (detail.includes('inconnu') || detail.includes('Code-barres')) {
        setShowCatRapide(cb.trim())
        setCatTitre('')
        setCatCote('')
      }
      onError(detail)
    } finally { setLoading(false) }
  }

  async function cataloguerRapide() {
    if (!showCatRapide || !catTitre.trim()) return
    try {
      await axios.post('/api/circulation/catalogage-rapide', {
        code_barres: showCatRapide,
        titre: catTitre.trim(),
        cote: catCote.trim() || null,
      })
      setShowCatRapide(null)
      setCb(showCatRapide)
      onDone(`Notice créée : scannez à nouveau pour prêter`)
    } catch (err: any) {
      onError(err.response?.data?.detail ?? 'Erreur')
    }
  }

  async function prolonger(pretId: number) {
    try {
      const r = await axios.post(`/api/circulation/prolonger/${pretId}`, {}).then(r => r.data) as Pret
      const p = await axios.get(`/api/circulation/prets/usager/${usager!.id}`).then(r => r.data)
      setPrets((p as Pret[]).filter(x => x.statut === 'en_cours'))
      const maxInfo = r.nb_prolongations_max != null
        ? ` (${r.nb_prolongations}/${r.nb_prolongations_max})`
        : ''
      onDone(`Prolongé jusqu'au ${dateFr(r.date_retour_prevue)}${maxInfo}`)
    } catch (err: any) { onError(err.response?.data?.detail ?? 'Erreur') }
  }

  async function importLot(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    if (!file || !usager) return
    const text = await file.text()
    const codes = text.split(/[\r\n,;]+/).map(s => s.trim()).filter(Boolean)
    if (!codes.length) return
    setLoading(true)
    try {
      const r = await axios.post('/api/circulation/pret/lot', {
        codes_barres: codes, usager_id: usager.id, sur_place: surPlace
      }).then(r => r.data)
      setLotResults(r)
      const p = await axios.get(`/api/circulation/prets/usager/${usager.id}`).then(r => r.data)
      setPrets((p as Pret[]).filter(x => x.statut === 'en_cours'))
      const ok = r.filter((x: any) => x.ok).length
      onDone(`Lot : ${ok}/${codes.length} prêt(s) enregistré(s)`)
    } catch (err: any) { onError(err.response?.data?.detail ?? 'Erreur lot') }
    finally { setLoading(false); e.target.value = '' }
  }

  async function saveNote(pretId: number) {
    try {
      await axios.patch(`/api/circulation/prets/${pretId}/note`, { note: noteValue || null })
      const p = await axios.get(`/api/circulation/prets/usager/${usager!.id}`).then(r => r.data)
      setPrets((p as Pret[]).filter(x => x.statut === 'en_cours'))
      setNoteEditing(null)
    } catch { /* silencieux */ }
  }

  async function reclamerRetour(pretId: number) {
    try {
      await axios.post(`/api/circulation/prets/${pretId}/reclamer_retour`)
      const p = await axios.get(`/api/circulation/prets/usager/${usager!.id}`).then(r => r.data)
      setPrets((p as Pret[]).filter(x => x.statut === 'en_cours'))
      onDone('Retour réclamé enregistré : en attente de résolution')
    } catch (err: any) { onError(err.response?.data?.detail ?? 'Erreur') }
  }

  async function marquerPerdu(pretId: number, montant: string) {
    try {
      const m = parseFloat(montant.replace(',', '.')) || 0
      await axios.post(`/api/circulation/prets/${pretId}/marquer_perdu`, { montant_remplacement: m || null })
      const p = await axios.get(`/api/circulation/prets/usager/${usager!.id}`).then(r => r.data)
      setPrets((p as Pret[]).filter(x => x.statut === 'en_cours'))
      setPerduForm(null)
      // L'exemplaire perdu porte une amende : la ligne de situation la montre.
      const sit = await axios.get(`/api/amendes/usager/${usager!.id}/situation`)
        .then(r => r.data as SituationUsager)
        .catch(() => 'indisponible' as const)
      setSituation(sit)
      onDone(m > 0 ? `Exemplaire marqué perdu : amende de ${montantFr(m)} créée` : 'Exemplaire marqué perdu')
    } catch (err: any) { onError(err.response?.data?.detail ?? 'Erreur') }
  }

  async function resoudreReclamation(pretId: number, action: 'retrouve' | 'perdu') {
    try {
      await axios.post(`/api/circulation/prets/${pretId}/resoudre_reclamation`, { action })
      const p = await axios.get(`/api/circulation/prets/usager/${usager!.id}`).then(r => r.data)
      setPrets((p as Pret[]).filter(x => x.statut === 'en_cours'))
      onDone(action === 'retrouve' ? 'Document retrouvé : retour enregistré' : 'Document marqué comme perdu')
    } catch (err: any) { onError(err.response?.data?.detail ?? 'Erreur') }
  }

  const today = new Date().toISOString().slice(0, 10)
  // L'échéance se lit dans la bibliothèque du guichet : chaque site garde la sienne.
  const echeance = alertesDossier?.renouvellement?.echeance ?? usager?.date_expiration
  const expireOk = alertesDossier ? !alertesDossier.renouvellement?.expire : (!usager?.date_expiration || usager.date_expiration >= today)
  // Le serveur refuse le prêt à un compte suspendu. Le bouton le dit avant le
  // scan, au lieu de laisser l'agent découvrir le refus après coup. Cet état
  // était déclaré sans jamais recevoir de valeur : la situation le renseigne.
  const suspBloquee = situation && situation !== 'indisponible'
    ? libelleSuspension(situation)
    : null

  return (
    <div className="grid grid-cols-2 gap-6">
      {/* Colonne gauche : usager */}
      <div className="bg-white rounded-xl border border-gray-200 p-5 space-y-4">
        <h2 className="text-sm font-semibold text-gray-700 flex items-center gap-2"><User size={15}/>Usager</h2>

        <div className="relative">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400"/>
          <input ref={usagerInputRef} value={usagerQ} onChange={e => { setUsagerQ(e.target.value); setUsager(null) }}
            onKeyDown={e => {
              if (e.key === "Enter") {
                e.preventDefault()
                const trimmed = usagerQ.trim()
                const exact = usagers.find(u => u.numero === trimmed)
                if (exact) selectUsager(exact)
                else if (usagers.length === 1) selectUsager(usagers[0])
              }
            }}
            placeholder="Nom, prénom, numéro…"
            className="w-full pl-8 pr-10 py-2 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"/>
          <div className="absolute right-1 top-1/2 -translate-y-1/2">
            <ScanButton onScan={code => { setUsagerQ(code); setUsager(null) }} />
          </div>
          {usagers.length > 0 && (
            <ul className="absolute z-10 w-full bg-white border border-gray-200 rounded-xl shadow-lg mt-1 overflow-hidden">
              {usagers.map(u => (
                <li key={u.id} onClick={() => selectUsager(u)}
                  className="px-4 py-2.5 text-sm hover:bg-gray-50 cursor-pointer">
                  <span className="font-medium">{u.prenom} {u.nom}</span>
                  <span className="text-gray-400 ml-2">#{u.numero}</span>
                </li>
              ))}
            </ul>
          )}
        </div>

        {usager && (
          <>
            <div className={clsx('rounded-lg px-4 py-3 text-sm', expireOk ? 'bg-green-50 border border-green-200' : 'bg-red-50 border border-red-200')}>
              <p className="font-semibold text-gray-800 flex items-center justify-between gap-2">{usager.prenom} {usager.nom}
                <Link to={`/usagers/${usager.id}`} className="text-xs font-normal text-primary hover:underline" data-testid="lien-fiche">Fiche complète</Link></p>
              <p className="text-gray-500">N° {usager.numero}</p>
              {echeance && (
                <p className={clsx('mt-1 text-xs', expireOk ? 'text-green-600' : 'text-red-600 font-medium')}>
                  {expireOk ? `Valide jusqu'au ${dateFr(echeance)}` : `Abonnement expiré le ${dateFr(echeance)}`}
                </p>
              )}
            </div>

            {/* Situation financière : dette, porte-monnaie, suspension */}
            <SituationFinanciere variante="guichet" situation={situation} />

            {/* Alertes : carte bloquée, messages, retards, inscription à renouveler, avec signal sonore */}
            <AlertesLecteur usagerId={usager.id} siteId={siteActif?.id} surCharge={setAlertesDossier} />
            <div className="flex flex-wrap gap-2 text-xs">
              <button type="button" onClick={() => setReserver({})} className="px-2.5 py-1 rounded-lg border border-gray-200 text-gray-600 hover:bg-gray-50" data-testid="reserver-guichet">Réserver un document</button>
              <button type="button" onClick={async () => { const r = await api.get(`/usagers/${usager.id}/emprunts/liste`, { params: { format: 'pdf' }, responseType: 'blob' }); window.open(URL.createObjectURL(r.data), '_blank') }} className="px-2.5 py-1 rounded-lg border border-gray-200 text-gray-600 hover:bg-gray-50">Liste des emprunts</button>
            </div>
          </>
        )}

        {/* Prêts en cours de l'usager */}
        {prets.length > 0 && (
          <div>
            <p className="text-xs text-gray-400 uppercase font-medium mb-2">{prets.length} prêt{prets.length>1?'s':''} en cours</p>
            <div className="space-y-1.5 max-h-48 overflow-y-auto">
              {prets.map(p => {
                const retard = p.date_retour_prevue && p.date_retour_prevue < today
                const reclame = !!p.retour_reclame
                return (
                  <div key={p.id} className={clsx('rounded-lg px-3 py-2 text-xs space-y-1.5',
                    reclame ? 'bg-purple-50 border border-purple-200'
                    : retard ? 'bg-red-50 border border-red-100'
                    : 'bg-gray-50 border border-gray-100')}>
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="font-medium text-gray-700 truncate">{p.notice_id ? <Link to={`/notices/${p.notice_id}`} className="hover:underline">{p.titre}</Link> : p.titre}</p>
                        <p className={clsx('mt-0.5', retard ? 'text-red-500' : 'text-gray-400')}>
                          <Clock size={10} className="inline mr-1"/>
                          {retard ? `${p.retard_jours}j de retard` : `Retour le ${dateFr(p.date_retour_prevue)}`}
                        </p>
                        {p.nb_prolongations > 0 && (
                          <p className="text-gray-400 mt-0.5">
                            {p.nb_prolongations_max != null
                              ? `${p.nb_prolongations}/${p.nb_prolongations_max} prolongation${p.nb_prolongations > 1 ? 's' : ''}`
                              : `${p.nb_prolongations} prolongation${p.nb_prolongations > 1 ? 's' : ''}`}
                          </p>
                        )}
                      </div>
                      <div className="shrink-0 flex flex-col items-end gap-1">
                        {reclame
                          ? <span className="text-purple-600 font-semibold text-[10px] uppercase tracking-wide">Réclamé</span>
                          : (() => {
                              const maxAtteint = p.nb_prolongations_max != null && p.nb_prolongations >= p.nb_prolongations_max
                              return (
                                <button onClick={() => !maxAtteint && prolonger(p.id)}
                                  disabled={maxAtteint}
                                  title={maxAtteint ? `Maximum atteint (${p.nb_prolongations_max})` : 'Prolonger'}
                                  className={clsx('text-xs whitespace-nowrap',
                                    maxAtteint ? 'text-gray-300 cursor-not-allowed line-through' : 'text-primary hover:underline')}>
                                  Prolonger
                                </button>
                              )
                            })()
                        }
                        {!reclame && (
                          <button onClick={() => reclamerRetour(p.id)}
                            className="text-[10px] text-gray-400 hover:text-purple-600 whitespace-nowrap transition-colors">
                            Retour réclamé
                          </button>
                        )}
                        {!reclame && perduForm?.pretId !== p.id && (
                          <button onClick={() => setPerduForm({ pretId: p.id, montant: '' })}
                            className="text-[10px] text-gray-400 hover:text-red-600 whitespace-nowrap transition-colors">
                            Signaler perdu
                          </button>
                        )}
                      </div>
                    </div>
                    {reclame && (
                      <div className="flex gap-2 pt-0.5">
                        <button onClick={() => resoudreReclamation(p.id, 'retrouve')}
                          className="flex-1 py-1 rounded bg-green-100 text-green-700 text-[10px] font-medium hover:bg-green-200 transition-colors">
                          Retrouvé
                        </button>
                        <button onClick={() => resoudreReclamation(p.id, 'perdu')}
                          className="flex-1 py-1 rounded bg-red-100 text-red-700 text-[10px] font-medium hover:bg-red-200 transition-colors">
                          Perdu
                        </button>
                      </div>
                    )}
                    {perduForm?.pretId === p.id && (
                      <div className="pt-1.5 space-y-1.5 border-t border-red-200">
                        <p className="text-[10px] text-red-600 font-medium">Signaler comme perdu</p>
                        <input
                          type="text" inputMode="decimal"
                          placeholder="Montant remplacement (€) : optionnel"
                          value={perduForm.montant}
                          onChange={e => setPerduForm({ ...perduForm, montant: e.target.value })}
                          className="w-full px-2 py-1 border border-red-200 rounded text-[10px] focus:outline-none focus:ring-1 focus:ring-red-300"/>
                        <div className="flex gap-1.5">
                          <button onClick={() => marquerPerdu(p.id, perduForm.montant)}
                            className="flex-1 py-1 rounded bg-red-600 text-white text-[10px] font-medium hover:bg-red-700 transition-colors">
                            Confirmer
                          </button>
                          <button onClick={() => setPerduForm(null)}
                            className="flex-1 py-1 rounded bg-gray-100 text-gray-600 text-[10px] hover:bg-gray-200 transition-colors">
                            Annuler
                          </button>
                        </div>
                      </div>
                    )}
                    {noteEditing === p.id ? (
                      <div className="pt-1.5 space-y-1.5 border-t border-blue-100">
                        <textarea
                          autoFocus
                          value={noteValue}
                          onChange={e => setNoteValue(e.target.value)}
                          placeholder="Note de prêt…"
                          rows={2}
                          className="w-full px-2 py-1 border border-blue-200 rounded text-[10px] resize-none focus:outline-none focus:ring-1 focus:ring-blue-300"/>
                        <div className="flex gap-1.5">
                          <button onClick={() => saveNote(p.id)}
                            className="flex-1 py-1 rounded bg-blue-600 text-white text-[10px] font-medium hover:bg-blue-700 transition-colors">
                            Enregistrer
                          </button>
                          <button onClick={() => setNoteEditing(null)}
                            className="flex-1 py-1 rounded bg-gray-100 text-gray-600 text-[10px] hover:bg-gray-200 transition-colors">
                            Annuler
                          </button>
                        </div>
                      </div>
                    ) : (
                      <div className="pt-1">
                        {p.note && (
                          <p className="text-[10px] text-blue-600 italic mb-1 line-clamp-2">{p.note}</p>
                        )}
                        <button
                          onClick={() => { setNoteEditing(p.id); setNoteValue(p.note ?? '') }}
                          className="flex items-center gap-1 text-[10px] text-gray-400 hover:text-blue-600 transition-colors">
                          <MessageSquare size={10}/>{p.note ? 'Modifier la note' : 'Ajouter une note'}
                        </button>
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
          </div>
        )}
      </div>

      {/* Colonne droite : scan/prêt */}
      <div className="bg-white rounded-xl border border-gray-200 p-5 space-y-4">
        <h2 className="text-sm font-semibold text-gray-700 flex items-center gap-2"><BookOpen size={15}/>Exemplaire</h2>
        <form onSubmit={submit} className="space-y-3">
          <div>
            <label htmlFor={`${uid}-3`} className="text-xs text-gray-500 mb-1 block">Code-barres</label>
            <div className="relative">
              <input id={`${uid}-3`} ref={cbRef} value={cb} onChange={e => setCb(e.target.value)}
                placeholder="Scanner ou saisir le code-barres…"
                disabled={!usager || !expireOk}
                className="w-full px-3 pr-10 py-2.5 border border-gray-200 rounded-lg text-sm font-mono focus:outline-none focus:ring-2 focus:ring-primary/30 disabled:bg-gray-50 disabled:text-gray-400"/>
              <div className="absolute right-1 top-1/2 -translate-y-1/2">
                <ScanButton onScan={code => autoPret(code)} />
              </div>
            </div>
          </div>
          <label className="flex items-center gap-2 cursor-pointer select-none">
            <input type="checkbox" checked={surPlace} onChange={e => setSurPlace(e.target.checked)}
              className="rounded border-gray-300 text-primary focus:ring-primary/30"/>
            <span className="text-xs text-gray-500">Consultation sur place <span className="text-gray-400">(pas de quota, pas de sécurisation RFID)</span></span>
          </label>
          <button type="submit" disabled={!usager || !cb.trim() || loading || !expireOk || !!suspBloquee || alertes.marqueurs.some((m: any) => m.bloquant)}
            className={`w-full py-2.5 text-white rounded-lg text-sm font-medium disabled:opacity-40 disabled:cursor-not-allowed transition-colors flex items-center justify-center gap-2 ${surPlace ? 'bg-amber-500 hover:bg-amber-600' : 'bg-primary hover:bg-primary/90'}`}>
            {loading ? <RefreshCw size={14} className="animate-spin"/> : <ArrowUpRight size={14}/>}
            {surPlace ? 'Enregistrer la consultation' : 'Enregistrer le prêt'}
          </button>
          {!usager && <p className="text-xs text-gray-400 text-center">Sélectionnez d'abord un usager</p>}
          {usager && !expireOk && <p className="text-xs text-red-500 text-center">Abonnement expiré : prêt impossible</p>}
          {suspBloquee && <p className="text-xs text-red-500 text-center font-medium">{suspBloquee} : prêt bloqué</p>}

          {usager && expireOk && (
            <div className="pt-1">
              <input ref={lotInputRef} type="file" accept=".txt,.csv" className="hidden" onChange={importLot}/>
              <button type="button" onClick={() => lotInputRef.current?.click()} disabled={loading}
                className="w-full flex items-center justify-center gap-2 px-3 py-2 border border-dashed border-gray-300 rounded-lg text-xs text-gray-500 hover:bg-gray-50 transition-colors">
                <FileUp size={12}/>Importer un fichier de codes-barres (.txt)
              </button>
            </div>
          )}
        </form>

        {/* Prêt en masse */}
        {usager && expireOk && (
          <PretMasseSection usagerId={usager.id} surPlace={surPlace} siteId={siteActif?.id ?? 1}
            onDone={(msg) => {
              onDone(msg)
              axios.get(`/api/circulation/prets/usager/${usager.id}`).then(r => setPrets((r.data as Pret[]).filter(x => x.statut === 'en_cours')))
            }}
            onError={onError} />
        )}

        {lotResults && (
          <div className="space-y-1.5 pt-2 border-t border-gray-100">
            <p className="text-xs font-medium text-gray-500">Résultats du lot</p>
            <div className="max-h-40 overflow-y-auto space-y-1">
              {lotResults.map((r, i) => (
                <div key={i} className={`flex items-center gap-2 text-xs px-2 py-1.5 rounded ${r.ok ? 'bg-green-50 text-green-700' : 'bg-red-50 text-red-600'}`}>
                  <span className="font-mono shrink-0">{r.code_barres}</span>
                  <span className="truncate">{r.ok ? `✓ ${r.titre}` : `✗ ${r.erreur}`}</span>
                </div>
              ))}
            </div>
            <button onClick={() => setLotResults(null)} className="text-[10px] text-gray-400 hover:text-gray-600">Effacer</button>
          </div>
        )}

        {dernierPret && usager && prets.length > 0 && (
          <div className="pt-3 border-t border-gray-100 space-y-2">
            <p className="text-xs text-gray-400">Dernier prêt : {dernierPret.notice_id ? <Link to={`/notices/${dernierPret.notice_id}`} className="text-primary font-medium hover:underline" data-testid="lien-notice">{dernierPret.titre}</Link> : <span className="text-gray-600 font-medium truncate">{dernierPret.titre}</span>}</p>
            <AlertesDocument alertes={dernierPret.alertes} />
            <button
              onClick={() => printSlip(ticketPretHTML(usager, prets, siteActif?.nom ?? 'Bibliothèque'))}
              className="w-full flex items-center justify-center gap-2 px-3 py-2 border border-gray-200 rounded-lg text-xs text-gray-600 hover:bg-gray-50 transition-colors">
              <Printer size={13}/>Imprimer le ticket ({prets.length} doc.)
            </button>
          </div>
        )}
      </div>

      {reserver && <ReservationRapide noticeId={reserver.noticeId} titre={reserver.titre} usager={usager ? { id: usager.id, nom: usager.nom, prenom: usager.prenom } : null} onClose={() => setReserver(null)} />}

      {/* Dialog catalogage rapide */}
      {showCatRapide && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={() => setShowCatRapide(null)}>
          <div className="bg-white rounded-2xl shadow-2xl p-6 max-w-md w-full mx-4" onClick={e => e.stopPropagation()}>
            <h3 className="font-semibold text-gray-900 mb-1">Catalogage rapide</h3>
            <p className="text-xs text-gray-400 mb-4">Le code-barres <span className="font-mono bg-gray-100 px-1.5 py-0.5 rounded">{showCatRapide}</span> n'existe pas. Créer une notice minimale ?</p>
            <div className="space-y-3">
              <div>
                <label htmlFor={`${uid}-1`} className="text-xs text-gray-500 mb-1 block">Titre *</label>
                <input id={`${uid}-1`} value={catTitre} onChange={e => setCatTitre(e.target.value)} autoFocus
                  onKeyDown={e => { if (e.key === 'Enter' && catTitre.trim()) cataloguerRapide() }}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
              </div>
              <div>
                <label htmlFor={`${uid}-2`} className="text-xs text-gray-500 mb-1 block">Cote <span className="text-gray-400 font-normal">(optionnel)</span></label>
                <input id={`${uid}-2`} value={catCote} onChange={e => setCatCote(e.target.value)}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
              </div>
              <div className="flex gap-3 pt-1">
                <button onClick={() => setShowCatRapide(null)}
                  className="flex-1 px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50">Annuler</button>
                <button onClick={cataloguerRapide} disabled={!catTitre.trim()}
                  className="flex-1 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">Créer et prêter</button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

function AlertesDocument({ alertes }: { alertes?: Pret['alertes'] }) {
  if (!alertes) return null
  return (
    <div className="space-y-1" data-testid="alertes-document">
      {alertes.document && <p className="rounded-lg bg-amber-50 border border-amber-200 px-3 py-2 text-xs text-amber-800 font-medium"><AlertTriangle size={12} className="inline mr-1" />{alertes.document}</p>}
      {alertes.hors_site && <p className="rounded-lg bg-blue-50 border border-blue-200 px-3 py-2 text-xs text-blue-800">Document de {alertes.hors_site}, hors de sa bibliothèque d'appartenance.</p>}
      {alertes.retour_impose && <p className="rounded-lg bg-amber-50 border border-amber-200 px-3 py-2 text-xs text-amber-800" data-testid="retour-impose">Ce document se rend obligatoirement à {alertes.retour_impose}.</p>}
      {alertes.deja_emprunte && <p className="rounded-lg bg-amber-50 border border-amber-200 px-3 py-2 text-xs text-amber-800">Ce lecteur a déjà emprunté ce titre le {dateFr(alertes.deja_emprunte.date_pret)}.</p>}
    </div>
  )
}

function ResumeLecteurRetour({ pret }: { pret: Pret }) {
  const l = pret.alertes?.lecteur
  if (!l) return null
  const lignes: string[] = [
    ...l.marqueurs.map(m => `${m.bloquant ? 'Carte bloquée' : 'Marqueur'} : ${m.message || m.type_marqueur}`),
    ...l.messages.map(m => m.message),
    ...(l.renouvellement?.a_renouveler ? [`Inscription à renouveler avant le ${dateFr(l.renouvellement.echeance)}`] : []),
    ...(l.renouvellement?.expire ? [`Inscription expirée le ${dateFr(l.renouvellement.echeance)}`] : []),
  ]
  if (!lignes.length) return null
  return <div className="rounded-lg bg-red-50 border border-red-200 px-3 py-2 text-xs text-red-800 space-y-0.5" data-testid="alertes-retour">{lignes.map((t, i) => <p key={i}>{t}</p>)}</div>
}

// ── Panel Retour ──────────────────────────────────────────────────────────────

function RetourPanel({ siteRetourId, onDone, onError }: {
  siteRetourId: number
  onDone: (m: string, isTransit?: boolean) => void
  onError: (m: string) => void
}) {
  const uid = useId()
  const { siteActif } = useSite()
  const [cb, setCb] = useState('')
  const [loading, setLoading] = useState(false)
  const [dernierRetour, setDernierRetour] = useState<Pret | null>(null)
  const [dateForcee, setDateForcee] = useState('')
  const [boiteRetour, setBoiteRetour] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => { inputRef.current?.focus() }, [])

  async function autoRetour(code: string) {
    if (!code.trim()) return
    setLoading(true)
    try {
      const body: any = { code_barres: code.trim(), site_retour_id: siteRetourId }
      const r = await axios.post('/api/circulation/retour', body).then(r => r.data) as Pret
      setDernierRetour(r)
      if (r.alertes?.document || r.alertes?.hors_site || r.alertes?.lecteur?.bloque || r.alertes?.lecteur?.messages?.length || r.resa_activee || r.transit?.en_transit) emettreSignal('alerte')
      if (r.transit_recu) {
        onDone(`Transit réceptionné : "${r.titre}"`, false)
      } else if (r.flottant?.flottant) {
        onDone(`Fonds flottant : "${r.titre}" rattaché à ${r.flottant.nouveau_site}`)
      } else if (r.retrouve) {
        onDone(`Document perdu retrouvé : "${r.titre}"`)
      } else if (r.transit?.en_transit) {
        onDone(r.transit.arrive ? `Document arrivé à ${r.transit.site_destination}, disponible.` : `Document mis en transit vers ${r.transit.site_destination}`, true)
      } else {
        let msg = r.retard_jours > 0
          ? `Retour OK, "${r.titre}", ${r.retard_jours} jour${r.retard_jours > 1 ? 's' : ''} de retard`
          : `Retour OK : "${r.titre}"`
        if (r.retrait_deplace) msg += ` · Retrait de la réservation à ${r.retrait_deplace}`
        if (r.sanctions?.amende) msg += ` · Amende : ${montantFr(r.sanctions.amende.montant)}`
        if (r.sanctions?.suspension) msg += ` · Suspendu jusqu'au ${dateFr(r.sanctions.suspension.date_fin)}`
        if (r.resa_activee) msg += ` · Réservation à mettre de côté pour ${r.resa_activee.site_nom ?? 'ce site'}`
        onDone(msg)
      }
      setCb('')
      inputRef.current?.focus()
    } catch (err: any) {
      onError(err.response?.data?.detail ?? err.message ?? 'Erreur')
      setCb('')
    } finally { setLoading(false) }
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    if (!cb.trim()) return
    setLoading(true)
    try {
      const body: any = { code_barres: cb.trim(), site_retour_id: siteRetourId }
      if (dateForcee) body.date_retour = dateForcee
      if (boiteRetour && !dateForcee) body.mode_boite_retour = true
      const r = await axios.post('/api/circulation/retour', body).then(r => r.data) as Pret
      setDernierRetour(r)

      if (r.transit_recu) {
        onDone(`Transit réceptionné : "${r.titre}"`, false)
      } else if (r.flottant?.flottant) {
        onDone(`Fonds flottant : "${r.titre}" rattaché à ${r.flottant.nouveau_site}`)
      } else if (r.retrouve) {
        onDone(`Document perdu retrouvé : "${r.titre}"`)
      } else if (r.transit?.en_transit) {
        onDone(`Document mis en transit vers ${r.transit.site_destination}`, true)
      } else {
        let msg = r.retard_jours > 0
          ? `Retour OK, "${r.titre}", ${r.retard_jours} jour${r.retard_jours > 1 ? 's' : ''} de retard`
          : `Retour OK : "${r.titre}"`
        if (r.sanctions?.amende) msg += ` · Amende : ${montantFr(r.sanctions.amende.montant)}`
        if (r.sanctions?.suspension) msg += ` · Suspendu jusqu'au ${dateFr(r.sanctions.suspension.date_fin)}`
        if (r.resa_activee) msg += ` · Réservation à mettre de côté pour ${r.resa_activee.site_nom ?? 'ce site'}`
        onDone(msg)
      }
      setCb('')
      inputRef.current?.focus()
    } catch (err: any) {
      onError(err.response?.data?.detail ?? err.message ?? 'Erreur')
    } finally { setLoading(false) }
  }

  return (
    <div className="max-w-lg space-y-4">
      <div className="bg-white rounded-xl border border-gray-200 p-5 space-y-4">
        <h2 className="text-sm font-semibold text-gray-700 flex items-center gap-2"><ArrowDownLeft size={15}/>Retour d'exemplaire</h2>
        <form onSubmit={submit} className="space-y-3">
          <div>
            <label htmlFor={`${uid}-2`} className="text-xs text-gray-500 mb-1 block">Code-barres</label>
            <div className="relative">
              <input id={`${uid}-2`} ref={inputRef} value={cb} onChange={e => setCb(e.target.value)}
                placeholder="Scanner ou saisir le code-barres…"
                className="w-full px-3 pr-10 py-2.5 border border-gray-200 rounded-lg text-sm font-mono focus:outline-none focus:ring-2 focus:ring-primary/30"/>
              <div className="absolute right-1 top-1/2 -translate-y-1/2">
                <ScanButton onScan={code => { setCb(code); autoRetour(code) }} />
              </div>
            </div>
          </div>
          <div>
            <label htmlFor={`${uid}-1`} className="text-xs text-gray-500 mb-1 block">Date de retour <span className="text-gray-400 font-normal">(optionnel : laisser vide = aujourd'hui)</span></label>
            <input id={`${uid}-1`} type="date" value={dateForcee} onChange={e => setDateForcee(e.target.value)}
              max={new Date().toISOString().slice(0,10)}
              className="w-full px-3 py-2 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary/30 text-gray-600"/>
          </div>
          <label className="flex items-center gap-2 cursor-pointer select-none">
            <input type="checkbox" checked={boiteRetour} onChange={e => setBoiteRetour(e.target.checked)}
              disabled={!!dateForcee}
              className="rounded border-gray-300 text-green-600 focus:ring-green-500/30"/>
            <span className={clsx('text-xs', dateForcee ? 'text-gray-300' : 'text-gray-500')}>Mode boîte de retour <span className="text-gray-400">(ajuste au dernier jour d'ouverture)</span></span>
          </label>
          <button type="submit" disabled={!cb.trim() || loading}
            className="w-full py-2.5 bg-green-600 text-white rounded-lg text-sm font-medium hover:bg-green-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors flex items-center justify-center gap-2">
            {loading ? <RefreshCw size={14} className="animate-spin"/> : <ArrowDownLeft size={14}/>}
            Enregistrer le retour{dateForcee ? ` au ${dateForcee}` : boiteRetour ? ' (boîte)' : ''}
          </button>
        </form>

        {dernierRetour && (
          <>
            {dernierRetour.notice_id && <p className="text-xs text-gray-500">Document : <Link to={`/notices/${dernierRetour.notice_id}`} className="text-primary hover:underline" data-testid="lien-notice-retour">{dernierRetour.titre}</Link>
              {dernierRetour.usager_id ? <> · Lecteur : <Link to={`/usagers/${dernierRetour.usager_id}`} className="text-primary hover:underline">{dernierRetour.usager_nom}</Link></> : null}</p>}
            {dernierRetour.action_libelle && (
              <p className="text-sm font-semibold text-gray-900 bg-primary/5 border border-primary/20 rounded-lg px-3 py-2" role="status" data-testid="action-retour">
                Action attribuée : {dernierRetour.action_libelle}
              </p>
            )}
            <AlertesDocument alertes={dernierRetour.alertes} />
            <ResumeLecteurRetour pret={dernierRetour} />
          </>
        )}

        {dernierRetour && dernierRetour.flottant?.flottant && (
          <div className="rounded-lg px-4 py-3 text-sm bg-cyan-50 border border-cyan-200">
            <p className="font-semibold text-cyan-800 flex items-center gap-2">
              <ArrowRightLeft size={14} className="text-cyan-500"/>
              Fonds flottant
            </p>
            <p className="text-gray-700 mt-1">"{dernierRetour.titre}"</p>
            <p className="text-cyan-700 text-xs mt-1 font-medium">
              Exemplaire rattaché à : <strong>{dernierRetour.flottant.nouveau_site}</strong>
            </p>
          </div>
        )}

        {dernierRetour && dernierRetour.transit?.en_transit && (
          <div className="rounded-lg px-4 py-3 text-sm bg-amber-50 border border-amber-200">
            <p className="font-semibold text-amber-800 flex items-center gap-2">
              <ArrowRightLeft size={14} className="text-amber-500"/>
              Document en transit
            </p>
            <p className="text-gray-700 mt-1">"{dernierRetour.titre}"</p>
            <p className="text-amber-700 text-xs mt-1 font-medium">
              À envoyer vers : <strong>{dernierRetour.transit.site_destination}</strong>
            </p>
          </div>
        )}

        {dernierRetour && !dernierRetour.transit?.en_transit && !dernierRetour.transit_recu && (
          <div className={clsx('rounded-lg px-4 py-3 text-sm',
            dernierRetour.retard_jours > 0 ? 'bg-orange-50 border border-orange-200' : 'bg-green-50 border border-green-200')}>
            <p className="font-semibold text-gray-800 flex items-center gap-2">
              <CheckCircle2 size={14} className={dernierRetour.retard_jours > 0 ? 'text-orange-500' : 'text-green-500'}/>
              Retour enregistré
            </p>
            <p className="text-gray-600 mt-1">"{dernierRetour.titre}"</p>
            {dernierRetour.usager_nom && <p className="text-gray-500 text-xs mt-0.5">Emprunté par {dernierRetour.usager_nom}</p>}
            {dernierRetour.retard_jours > 0 && (
              <p className="text-orange-600 text-xs mt-1 font-medium">
                <AlertTriangle size={11} className="inline mr-1"/>{dernierRetour.retard_jours} jour{dernierRetour.retard_jours > 1 ? 's' : ''} de retard
              </p>
            )}
            {(dernierRetour as any).absence_levee && (
              <p className="mt-1 text-xs text-green-700">Ce document était déclaré absent du récolement : il regagne son statut.</p>
            )}
            {dernierRetour.resa_activee && (
              <div className="mt-1">
                <p className="text-blue-600 text-xs font-medium">Réservation activée : à retirer à <strong>{dernierRetour.resa_activee.site_nom ?? 'ce site'}</strong></p>
                <button
                  onClick={async () => {
                    try {
                      const t = await axios.get(`/api/reservations/${dernierRetour.resa_activee!.resa_id}/ticket`)
                      printTicketAuto(ticketResaHTML(t.data))
                    } catch { /* silencieux */ }
                  }}
                  className="mt-1.5 flex items-center gap-1.5 text-xs bg-blue-600 text-white px-3 py-1.5 rounded-lg font-semibold">
                  <Ticket size={12}/> Imprimer ticket réservation
                </button>
              </div>
            )}
          </div>
        )}

        {dernierRetour && !dernierRetour.transit?.en_transit && !dernierRetour.transit_recu && (
          <button
            onClick={() => printSlip(recuRetourHTML(dernierRetour, siteActif?.nom ?? 'Bibliothèque'))}
            className="w-full flex items-center justify-center gap-2 px-3 py-2 border border-gray-200 rounded-lg text-xs text-gray-600 hover:bg-gray-50 transition-colors">
            <Printer size={13}/>Imprimer le reçu de retour
          </button>
        )}

        {dernierRetour?.transit_recu && (
          <div className="rounded-lg px-4 py-3 text-sm bg-green-50 border border-green-200">
            <p className="font-semibold text-green-800 flex items-center gap-2">
              <PackageCheck size={14}/>Transit réceptionné
            </p>
            <p className="text-gray-600 mt-1">"{dernierRetour.titre}"</p>
            {dernierRetour.resa_activee && (
              <div className="mt-2">
                <p className="text-blue-600 text-xs font-medium">Réservation activée</p>
                <button
                  onClick={async () => {
                    try {
                      const t = await axios.get(`/api/reservations/${dernierRetour.resa_activee!.resa_id}/ticket`)
                      printTicketAuto(ticketResaHTML(t.data))
                    } catch { /* silencieux */ }
                  }}
                  className="mt-1.5 flex items-center gap-1.5 text-xs bg-blue-600 text-white px-3 py-1.5 rounded-lg font-semibold">
                  <Ticket size={12}/> Imprimer ticket réservation
                </button>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Retour en masse */}
      <RetourMasseSection siteRetourId={siteRetourId}
        onDone={(msg) => onDone(msg)} onError={onError} />
    </div>
  )
}

// ── Panel Transits ────────────────────────────────────────────────────────────

function TransitsPanel({ siteId, onDone, onError }: {
  siteId: number
  onDone: (m: string) => void
  onError: (m: string) => void
}) {
  const [tab, setTab] = useState<'a-recevoir' | 'a-envoyer'>('a-recevoir')
  const [transits, setTransits] = useState<Transit[]>([])
  const [loading, setLoading] = useState(false)
  const [receiving, setReceiving] = useState<number | null>(null)
  const { sorted: transitsSorted, sort: transitsSort, toggle: transitsSortBy } = useSort<Transit>(transits)
  const [sites, setSites] = useState<{ id: number; nom: string }[]>([])
  const [paniers, setPaniers] = useState<{ id: number; nom: string; type_entite: string }[]>([])
  const [mise, setMise] = useState({ code_barres: '', panier_id: '', site_destination_id: '' })
  const [lignesPanier, setLignesPanier] = useState<{ code_barres: string; ok: boolean; motif?: string }[]>([])

  useEffect(() => { load() }, [tab, siteId])
  useEffect(() => {
    axios.get('/api/sites').then(r => setSites(r.data)).catch(() => {})
    axios.get('/api/paniers', { params: { type_entite: 'exemplaire' } }).then(r => setPaniers((r.data.items ?? r.data).filter((p: any) => p.type_entite === 'exemplaire'))).catch(() => {})
  }, [])

  async function mettreALaNavette(e: React.FormEvent) {
    e.preventDefault()
    setLignesPanier([])
    const destination = Number(mise.site_destination_id)
    try {
      if (mise.panier_id) {
        const r = await axios.post('/api/transits/panier', { panier_id: Number(mise.panier_id), site_destination_id: destination })
        setLignesPanier(r.data.lignes)
        onDone(`${r.data.partis} document(s) à la navette` + (r.data.refuses ? `, ${r.data.refuses} refusé(s)` : ''))
      } else {
        const r = await axios.post('/api/transits', { code_barres: mise.code_barres, site_destination_id: destination })
        onDone(r.data.arrive ? `Document arrivé à ${r.data.site_destination}, disponible.` : `Document à la navette vers ${r.data.site_destination}`)
      }
      setMise({ ...mise, code_barres: '', panier_id: '' })
      load()
    } catch (err: any) {
      onError(err.response?.data?.detail ?? 'Mise à la navette refusée')
    }
  }

  async function load() {
    setLoading(true)
    try {
      const params = tab === 'a-recevoir'
        ? { site_destination_id: siteId, statut: 'en_cours' }
        : { site_origine_id: siteId, statut: 'en_cours' }
      const r = await axios.get('/api/transits', { params })
      setTransits(r.data)
    } catch {} finally { setLoading(false) }
  }

  async function recevoir(t: Transit) {
    setReceiving(t.id)
    try {
      await axios.post(`/api/transits/${t.id}/recevoir`)
      onDone(`Réceptionné : "${t.titre}"`)
      load()
    } catch (err: any) {
      onError(err.response?.data?.detail ?? 'Erreur')
    } finally { setReceiving(null) }
  }

  return (
    <div className="max-w-3xl space-y-4">
      <form onSubmit={mettreALaNavette} data-testid="mise-a-la-navette" className="bg-white rounded-xl border border-gray-200 p-4 space-y-3">
        <h2 className="text-sm font-semibold text-gray-800">Mettre à la navette, sans réservation</h2>
        <div className="grid sm:grid-cols-3 gap-3">
          <div>
            <label htmlFor="navette-code" className="block text-xs text-gray-500 mb-1">Code-barres</label>
            <input id="navette-code" value={mise.code_barres} disabled={!!mise.panier_id} onChange={e => setMise({ ...mise, code_barres: e.target.value })} className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm disabled:bg-gray-50" />
          </div>
          <div>
            <label htmlFor="navette-panier" className="block text-xs text-gray-500 mb-1">Ou tout un panier</label>
            <select id="navette-panier" value={mise.panier_id} onChange={e => setMise({ ...mise, panier_id: e.target.value })} className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm">
              <option value="">Aucun panier</option>
              {paniers.map(p => <option key={p.id} value={p.id}>{p.nom}</option>)}
            </select>
          </div>
          <div>
            <label htmlFor="navette-destination" className="block text-xs text-gray-500 mb-1">Bibliothèque de destination</label>
            <select id="navette-destination" required value={mise.site_destination_id} onChange={e => setMise({ ...mise, site_destination_id: e.target.value })} className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm">
              <option value="">Choisir…</option>
              {sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
            </select>
          </div>
        </div>
        <button disabled={!mise.site_destination_id || (!mise.code_barres.trim() && !mise.panier_id)} className="flex items-center gap-1.5 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium disabled:opacity-40">
          <ArrowRightLeft size={14} /> Mettre à la navette
        </button>
        {lignesPanier.some(l => !l.ok) && (
          <ul className="text-xs space-y-1" data-testid="navette-refus">
            {lignesPanier.filter(l => !l.ok).map(l => <li key={l.code_barres} className="text-red-600"><span className="font-mono">{l.code_barres}</span> : {l.motif}</li>)}
          </ul>
        )}
      </form>
      <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
        <div className="flex border-b border-gray-100">
          <button onClick={() => setTab('a-recevoir')}
            className={clsx('flex-1 px-5 py-3 text-sm font-medium border-b-2 transition-colors',
              tab === 'a-recevoir' ? 'border-primary text-primary' : 'border-transparent text-gray-500 hover:text-gray-700')}>
            <PackageCheck size={14} className="inline mr-1.5"/>À réceptionner
          </button>
          <button onClick={() => setTab('a-envoyer')}
            className={clsx('flex-1 px-5 py-3 text-sm font-medium border-b-2 transition-colors',
              tab === 'a-envoyer' ? 'border-primary text-primary' : 'border-transparent text-gray-500 hover:text-gray-700')}>
            <ArrowRightLeft size={14} className="inline mr-1.5"/>À expédier
          </button>
        </div>

        {loading ? (
          <div className="flex items-center justify-center py-12 text-gray-400">
            <RefreshCw size={16} className="animate-spin mr-2"/>Chargement…
          </div>
        ) : transits.length === 0 ? (
          <p className="text-center py-12 text-sm text-gray-400">
            {tab === 'a-recevoir' ? 'Aucun document en transit vers ce site' : 'Aucun document en attente d\'expédition'}
          </p>
        ) : (
          <table className="w-full text-sm">
            <thead className="bg-gray-50 text-xs text-gray-400 uppercase tracking-wide">
              <tr>
                <SortHeader label="Code-barres" sortKey="code_barres" sort={transitsSort} onSort={transitsSortBy} className="text-left px-4 py-3" />
                <SortHeader label="Titre" sortKey="titre" sort={transitsSort} onSort={transitsSortBy} className="text-left px-4 py-3" />
                <th className="text-left px-4 py-3">{tab === 'a-recevoir' ? 'Expédié depuis' : 'Destination'}</th>
                <SortHeader label="Date" sortKey="created_at" sort={transitsSort} onSort={transitsSortBy} className="text-left px-4 py-3" />
                {tab === 'a-recevoir' && <th className="px-4 py-3"/>}
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-50">
              {transitsSorted.map(t => (
                <tr key={t.id} className="hover:bg-gray-50">
                  <td className="px-4 py-3 font-mono text-xs text-gray-600">{t.code_barres || ''}</td>
                  <td className="px-4 py-3 text-gray-800 max-w-xs truncate">{t.titre || ''}</td>
                  <td className="px-4 py-3 text-gray-500">
                    {tab === 'a-recevoir' ? t.site_origine_nom : t.site_destination_nom}
                  </td>
                  <td className="px-4 py-3 text-gray-400 text-xs">
                    {t.created_at ? new Date(t.created_at).toLocaleDateString('fr-FR') : ''}
                  </td>
                  {tab === 'a-recevoir' && (
                    <td className="px-4 py-3 text-right">
                      <button onClick={() => recevoir(t)} disabled={receiving === t.id}
                        className="flex items-center gap-1.5 px-3 py-1.5 bg-primary text-white rounded-lg text-xs font-medium hover:bg-primary/90 disabled:opacity-50 transition-colors">
                        {receiving === t.id ? <RefreshCw size={11} className="animate-spin"/> : <PackageCheck size={11}/>}
                        Réceptionner
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {tab === 'a-envoyer' && transits.length > 0 && (
        <p className="text-xs text-gray-400 px-1">
          Ces documents partent de votre bibliothèque vers leur destination. Déposez-les dans la navette : la bibliothèque d'arrivée les réceptionne, ou le système clôt leur arrivée si le réseau a réglé l'arrivée automatique.
        </p>
      )}
    </div>
  )
}

// ── Résultats masse (composant partagé) ─────────────────────────────────────

interface MasseResult { code_barres: string; ok: boolean; titre?: string; date_retour_prevue?: string; erreur?: string; retard_jours?: number; sanctions?: any; transit?: any }

function MasseResultats({ results, type }: { results: MasseResult[]; type: 'pret' | 'retour' }) {
  const ok = results.filter(r => r.ok)
  const errors = results.filter(r => !r.ok)
  const enRetard = type === 'retour' ? ok.filter(r => (r.retard_jours ?? 0) > 0) : []

  return (
    <div className="space-y-2 mt-3">
      <p className="text-sm font-medium text-gray-700">
        {type === 'pret'
          ? `${ok.length} prete${ok.length > 1 ? 's' : ''}`
          : `${ok.length} retourne${ok.length > 1 ? 's' : ''}`}
        {errors.length > 0 && <span className="text-red-500 ml-1">· {errors.length} erreur{errors.length > 1 ? 's' : ''}</span>}
        {enRetard.length > 0 && <span className="text-orange-500 ml-1">· {enRetard.length} en retard</span>}
      </p>
      <div className="max-h-52 overflow-y-auto space-y-1">
        {ok.map((r, i) => (
          <div key={i} className="flex items-center gap-2 text-xs px-2 py-1.5 rounded bg-green-50 text-green-700">
            <span className="font-mono shrink-0">{r.code_barres}</span>
            <span className="truncate">
              {r.titre}
              {type === 'pret' && r.date_retour_prevue && <span className="text-green-500 ml-1">→ {dateFr(r.date_retour_prevue)}</span>}
              {type === 'retour' && (r.retard_jours ?? 0) > 0 && <span className="text-orange-500 ml-1">({r.retard_jours}j de retard)</span>}
            </span>
          </div>
        ))}
        {errors.map((r, i) => (
          <div key={`e${i}`} className="flex items-center gap-2 text-xs px-2 py-1.5 rounded bg-red-50 text-red-600">
            <span className="font-mono shrink-0">{r.code_barres}</span>
            <span className="truncate">{r.erreur}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

// ── Section Prêt en masse ───────────────────────────────────────────────────

function PretMasseSection({ usagerId, surPlace, siteId, onDone, onError }: {
  usagerId: number; surPlace: boolean; siteId: number
  onDone: (m: string) => void; onError: (m: string) => void
}) {
  const [open, setOpen] = useState(false)
  const [mode, setMode] = useState<'' | 'panier' | 'coller'>('')
  const [paniers, setPaniers] = useState<any[]>([])
  const [panierId, setPanierId] = useState<number | null>(null)
  const [pasteText, setPasteText] = useState('')
  const [loading, setLoading] = useState(false)
  const [results, setResults] = useState<MasseResult[] | null>(null)

  useEffect(() => {
    if (open && paniers.length === 0) {
      axios.get('/api/paniers').then(r => {
        setPaniers((r.data as any[]).filter(p => p.type_entite === 'exemplaire'))
      }).catch(() => {})
    }
  }, [open])

  async function pretPanier() {
    if (!panierId) return
    setLoading(true)
    try {
      const r = await axios.post('/api/circulation/pret/panier', {
        panier_id: panierId, usager_id: usagerId, site_pret_id: siteId, sur_place: surPlace
      }).then(r => r.data) as MasseResult[]
      setResults(r)
      const ok = r.filter(x => x.ok).length
      onDone(`Pret panier : ${ok}/${r.length} enregistre(s)`)
    } catch (err: any) { onError(err.response?.data?.detail ?? 'Erreur') }
    finally { setLoading(false) }
  }

  async function pretColler() {
    const codes = pasteText.split(/[\r\n,;]+/).map(s => s.trim()).filter(Boolean)
    if (!codes.length) return
    setLoading(true)
    try {
      const r = await axios.post('/api/circulation/pret/lot', {
        codes_barres: codes, usager_id: usagerId, site_pret_id: siteId, sur_place: surPlace
      }).then(r => r.data) as MasseResult[]
      setResults(r)
      const ok = r.filter(x => x.ok).length
      onDone(`Pret lot : ${ok}/${r.length} enregistre(s)`)
      setPasteText('')
    } catch (err: any) { onError(err.response?.data?.detail ?? 'Erreur') }
    finally { setLoading(false) }
  }

  return (
    <div className="border-t border-gray-100 pt-3 mt-3">
      <button onClick={() => { setOpen(!open); setResults(null) }}
        className="flex items-center gap-2 text-xs font-semibold text-gray-500 uppercase tracking-wide hover:text-gray-700 w-full">
        {open ? <ChevronDown size={12}/> : <ChevronRight size={12}/>}
        Pret en masse
      </button>

      {open && (
        <div className="mt-3 space-y-3">
          <div className="flex gap-2">
            <button onClick={() => { setMode(mode === 'panier' ? '' : 'panier'); setResults(null) }}
              className={clsx('flex-1 flex items-center gap-1.5 border text-xs py-2 px-2 rounded-lg hover:bg-gray-50',
                mode === 'panier' ? 'border-primary text-primary' : 'border-gray-200 text-gray-600')}>
              <ShoppingBasket size={13}/> Depuis un panier
            </button>
            <button onClick={() => { setMode(mode === 'coller' ? '' : 'coller'); setResults(null) }}
              className={clsx('flex-1 flex items-center gap-1.5 border text-xs py-2 px-2 rounded-lg hover:bg-gray-50',
                mode === 'coller' ? 'border-primary text-primary' : 'border-gray-200 text-gray-600')}>
              <ClipboardPaste size={13}/> Coller des CB
            </button>
          </div>

          {mode === 'panier' && (
            <div className="space-y-2">
              <select value={panierId ?? ''} onChange={e => setPanierId(e.target.value ? Number(e.target.value) : null)}
                className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:border-primary">
                <option value="">-- Choisir un panier d'exemplaires --</option>
                {paniers.map(p => <option key={p.id} value={p.id}>{p.nom} ({p.nb_items} ex.)</option>)}
              </select>
              <button onClick={pretPanier} disabled={!panierId || loading}
                className="w-full py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40 flex items-center justify-center gap-2">
                {loading ? <RefreshCw size={14} className="animate-spin"/> : <ArrowUpRight size={14}/>}
                Preter tout le panier
              </button>
            </div>
          )}

          {mode === 'coller' && (
            <div className="space-y-2">
              <textarea value={pasteText} onChange={e => setPasteText(e.target.value)}
                placeholder="Coller les codes-barres (un par ligne)..."
                rows={4}
                className="w-full text-xs border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:border-primary resize-none font-mono"/>
              <button onClick={pretColler} disabled={!pasteText.trim() || loading}
                className="w-full py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40 flex items-center justify-center gap-2">
                {loading ? <RefreshCw size={14} className="animate-spin"/> : <ArrowUpRight size={14}/>}
                Preter le lot
              </button>
            </div>
          )}

          {results && <MasseResultats results={results} type="pret"/>}
        </div>
      )}
    </div>
  )
}

// ── Section Retour en masse ─────────────────────────────────────────────────

function RetourMasseSection({ siteRetourId, onDone, onError }: {
  siteRetourId: number; onDone: (m: string) => void; onError: (m: string) => void
}) {
  const [open, setOpen] = useState(false)
  const [mode, setMode] = useState<'' | 'panier' | 'fichier' | 'coller'>('')
  const [paniers, setPaniers] = useState<any[]>([])
  const [panierId, setPanierId] = useState<number | null>(null)
  const [pasteText, setPasteText] = useState('')
  const [loading, setLoading] = useState(false)
  const [results, setResults] = useState<MasseResult[] | null>(null)
  const fileRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (open && paniers.length === 0) {
      axios.get('/api/paniers').then(r => {
        setPaniers((r.data as any[]).filter(p => p.type_entite === 'exemplaire'))
      }).catch(() => {})
    }
  }, [open])

  async function retourPanier() {
    if (!panierId) return
    setLoading(true)
    try {
      const r = await axios.post('/api/circulation/retour/panier', {
        panier_id: panierId, site_retour_id: siteRetourId
      }).then(r => r.data) as MasseResult[]
      setResults(r)
      const ok = r.filter(x => x.ok).length
      const retards = r.filter(x => x.ok && (x.retard_jours ?? 0) > 0).length
      onDone(`Retour panier : ${ok}/${r.length} retourne(s)${retards > 0 ? ` · ${retards} en retard` : ''}`)
    } catch (err: any) { onError(err.response?.data?.detail ?? 'Erreur') }
    finally { setLoading(false) }
  }

  async function retourLot(codes: string[]) {
    if (!codes.length) return
    setLoading(true)
    try {
      const r = await axios.post('/api/circulation/retour/lot', {
        codes_barres: codes, site_retour_id: siteRetourId
      }).then(r => r.data) as MasseResult[]
      setResults(r)
      const ok = r.filter(x => x.ok).length
      const retards = r.filter(x => x.ok && (x.retard_jours ?? 0) > 0).length
      onDone(`Retour lot : ${ok}/${r.length} retourne(s)${retards > 0 ? ` · ${retards} en retard` : ''}`)
    } catch (err: any) { onError(err.response?.data?.detail ?? 'Erreur') }
    finally { setLoading(false) }
  }

  async function handleFile(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    if (!file) return
    const text = await file.text()
    const codes = text.split(/[\r\n,;]+/).map(s => s.trim()).filter(Boolean)
    await retourLot(codes)
    e.target.value = ''
  }

  return (
    <div className="bg-white rounded-xl border border-gray-200 p-5">
      <button onClick={() => { setOpen(!open); setResults(null) }}
        className="flex items-center gap-2 text-sm font-semibold text-gray-700 w-full">
        {open ? <ChevronDown size={14}/> : <ChevronRight size={14}/>}
        Retour en masse
      </button>

      {open && (
        <div className="mt-4 space-y-3">
          <div className="flex gap-2">
            <button onClick={() => { setMode(mode === 'panier' ? '' : 'panier'); setResults(null) }}
              className={clsx('flex-1 flex items-center gap-1.5 border text-xs py-2 px-2 rounded-lg hover:bg-gray-50',
                mode === 'panier' ? 'border-green-600 text-green-700' : 'border-gray-200 text-gray-600')}>
              <ShoppingBasket size={13}/> Panier
            </button>
            <button onClick={() => { setMode(mode === 'fichier' ? '' : 'fichier'); setResults(null) }}
              className={clsx('flex-1 flex items-center gap-1.5 border text-xs py-2 px-2 rounded-lg hover:bg-gray-50',
                mode === 'fichier' ? 'border-green-600 text-green-700' : 'border-gray-200 text-gray-600')}>
              <FileUp size={13}/> Fichier .txt
            </button>
            <button onClick={() => { setMode(mode === 'coller' ? '' : 'coller'); setResults(null) }}
              className={clsx('flex-1 flex items-center gap-1.5 border text-xs py-2 px-2 rounded-lg hover:bg-gray-50',
                mode === 'coller' ? 'border-green-600 text-green-700' : 'border-gray-200 text-gray-600')}>
              <ClipboardPaste size={13}/> Coller
            </button>
          </div>

          {mode === 'panier' && (
            <div className="space-y-2">
              <select value={panierId ?? ''} onChange={e => setPanierId(e.target.value ? Number(e.target.value) : null)}
                className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:border-green-500">
                <option value="">-- Choisir un panier d'exemplaires --</option>
                {paniers.map(p => <option key={p.id} value={p.id}>{p.nom} ({p.nb_items} ex.)</option>)}
              </select>
              <button onClick={retourPanier} disabled={!panierId || loading}
                className="w-full py-2 bg-green-600 text-white rounded-lg text-sm font-medium hover:bg-green-700 disabled:opacity-40 flex items-center justify-center gap-2">
                {loading ? <RefreshCw size={14} className="animate-spin"/> : <ArrowDownLeft size={14}/>}
                Retourner tout le panier
              </button>
            </div>
          )}

          {mode === 'fichier' && (
            <div>
              <input ref={fileRef} type="file" accept=".txt,.csv" onChange={handleFile}
                className="w-full text-xs text-gray-500 file:mr-2 file:py-1.5 file:px-3 file:rounded-lg file:border-0 file:text-xs file:bg-green-50 file:text-green-700"/>
              <p className="text-[10px] text-gray-400 mt-1">Un code-barres par ligne</p>
            </div>
          )}

          {mode === 'coller' && (
            <div className="space-y-2">
              <textarea value={pasteText} onChange={e => setPasteText(e.target.value)}
                placeholder="Coller les codes-barres (un par ligne)..."
                rows={4}
                className="w-full text-xs border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:border-green-500 resize-none font-mono"/>
              <button onClick={() => {
                const codes = pasteText.split(/[\r\n,;]+/).map(s => s.trim()).filter(Boolean)
                retourLot(codes).then(() => setPasteText(''))
              }} disabled={!pasteText.trim() || loading}
                className="w-full py-2 bg-green-600 text-white rounded-lg text-sm font-medium hover:bg-green-700 disabled:opacity-40 flex items-center justify-center gap-2">
                {loading ? <RefreshCw size={14} className="animate-spin"/> : <ArrowDownLeft size={14}/>}
                Retourner le lot
              </button>
            </div>
          )}

          {results && <MasseResultats results={results} type="retour"/>}
        </div>
      )}
    </div>
  )
}

// ── StatCard ──────────────────────────────────────────────────────────────────

function StatCard({ label, value, color }: { label: string; value: number; color: string }) {
  const colors: Record<string, string> = {
    blue: 'bg-blue-50 border-blue-100 text-blue-700',
    green: 'bg-green-50 border-green-100 text-green-700',
    red: 'bg-red-50 border-red-100 text-red-700',
    gray: 'bg-gray-50 border-gray-100 text-gray-600',
  }
  return (
    <div className={clsx('border rounded-xl px-4 py-3 min-w-[130px]', colors[color] ?? colors.gray)}>
      <p className="text-2xl font-bold">{value}</p>
      {/* Sans atténuation : l'opacité ramenait ces libellés sous le rapport de contraste exigé. */}
      <p className="text-xs mt-0.5">{label}</p>
    </div>
  )
}
