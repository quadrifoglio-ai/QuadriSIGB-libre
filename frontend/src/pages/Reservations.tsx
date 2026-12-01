import { demander, messageErreur, notifier } from '../lib/dialogue'
import { AlertesAnnulation } from '../components/ReservationsAlertes'
import { useState, useEffect, useCallback, useId } from 'react'
import { BookMarked, Search, Plus, X, ChevronDown, ChevronUp, RefreshCw, Pause, Play, ArrowRight, Clock, Download, Printer, PackageCheck, Ticket, Zap, AlertCircle } from 'lucide-react'
import { api } from '../lib/api'
import { printTicket, isQZAvailable } from '../lib/print'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'
import { dateFr } from '../lib/format'

const STATUTS: Record<string, { label: string; color: string; bg: string }> = {
  en_attente:  { label: 'En attente',  color: 'text-amber-700',  bg: 'bg-amber-50 border-amber-200' },
  disponible:  { label: 'Disponible',  color: 'text-green-700',  bg: 'bg-green-50 border-green-200' },
  en_transit:  { label: 'En transit',  color: 'text-blue-700',   bg: 'bg-blue-50 border-blue-200' },
  suspendue:   { label: 'Suspendue',   color: 'text-gray-500',   bg: 'bg-gray-50 border-gray-200' },
  honoree:     { label: 'Honorée',     color: 'text-green-700',  bg: 'bg-green-50 border-green-200' },
  expiree:     { label: 'Expirée',     color: 'text-red-500',    bg: 'bg-red-50 border-red-200' },
  annulee:     { label: 'Annulée',     color: 'text-gray-400',   bg: 'bg-gray-50 border-gray-200' },
}

function StatutBadge({ statut }: { statut: string }) {
  const s = STATUTS[statut] || { label: statut, color: 'text-gray-500', bg: 'bg-gray-50' }
  return (
    <span className={`text-xs font-semibold px-2 py-0.5 rounded-full border ${s.bg} ${s.color}`}>
      {s.label}
    </span>
  )
}

// ── Ticket helpers ───────────────────────────────────────────────────────────

const TICKET_STYLE = `<style>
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
  // Étiquette de retrait selon le mode paramétré : nom, initiales ou code anonyme.
  const anonyme = resa.etiquette_mode && resa.etiquette_mode !== 'nom'
  const reservataire = resa.identifiant_retrait || `${resa.usager_prenom || ''} ${resa.usager_nom || ''}`.trim()
  return `<!DOCTYPE html><html><head><meta charset="utf-8">${TICKET_STYLE}</head><body>
    <div class="dest">${resa.site_nom || 'Bibliothèque'}</div>
    <div class="c" style="font-size:14px;font-weight:bold;margin-bottom:3mm">Expiration : ${expiration}</div>
    <hr/>
    <div class="info"><span class="b">Réservataire :</span> ${reservataire}</div>
    ${anonyme ? '' : `<div class="info"><span class="b">N° carte :</span> ${resa.usager_numero || ''}</div>`}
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

const LIST_PRINT_STYLE = `<style>
  body{font-family:Inter,Arial,sans-serif;font-size:11px;margin:10mm;color:#000}
  h1{font-size:16px;margin:0 0 2mm}
  .sub{font-size:10px;color:#555;margin-bottom:4mm}
  table{width:100%;border-collapse:collapse}
  th{text-align:left;font-size:10px;font-weight:bold;padding:2px 4px;border-bottom:2px solid #000;text-transform:uppercase;color:#333}
  td{font-size:11px;padding:3px 4px;border-bottom:1px solid #ddd;vertical-align:top}
  @media print{body{margin:5mm}}
</style>`

function printListeHTML(items: any[], titre: string) {
  const now = new Date().toLocaleString('fr-FR')
  const rows = items.map(r => `<tr>
    <td>${r.titre || ''}</td>
    <td>${r.exemplaire_suggere?.cote || ''}</td>
    <td>${r.exemplaire_suggere?.localisation || ''}</td>
    <td>${r.exemplaire_suggere?.section || ''}</td>
    <td>${(r.usager_prenom || '') + ' ' + (r.usager_nom || '')}</td>
    <td>${r.site_nom || ''}</td>
  </tr>`).join('')
  return `<!DOCTYPE html><html><head><meta charset="utf-8">${LIST_PRINT_STYLE}</head><body>
    <h1>${titre}</h1>
    <div class="sub">${now} : ${items.length} document${items.length > 1 ? 's' : ''}</div>
    <table>
      <thead><tr><th>Titre</th><th>Cote</th><th>Localisation</th><th>Section</th><th>Réservataire</th><th>Site retrait</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>
  </body></html>`
}

function exportCSV(items: any[]) {
  const header = 'Titre;Cote;Localisation;Section;Code-barres;Réservataire;N° carte;Site retrait;Date réservation\n'
  const rows = items.map(r =>
    [r.titre, r.exemplaire_suggere?.cote, r.exemplaire_suggere?.localisation, r.exemplaire_suggere?.section,
     r.exemplaire_suggere?.code_barres, `${r.usager_prenom || ''} ${r.usager_nom || ''}`.trim(),
     r.usager_numero, r.site_nom, r.date_resa?.slice(0,10)]
      .map(v => `"${(v || '').toString().replace(/"/g, '""')}"`)
      .join(';')
  ).join('\n')
  const blob = new Blob(['\uFEFF' + header + rows], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url; a.download = `reservations-a-chercher-${new Date().toISOString().slice(0,10)}.csv`
  a.click(); URL.revokeObjectURL(url)
}


// ── Main component ───────────────────────────────────────────────────────────

export default function Reservations() {
  const uid = useId()
  const [resas, setResas]       = useState<any[]>([])
  const [aChercher, setAChercher] = useState<any[]>([])
  const [stats, setStats]       = useState<any>({})
  const [loading, setLoading]   = useState(false)
  const [filtreStatut, setFiltreStatut] = useState('actif')
  const [search, setSearch]     = useState('')
  const [expanded, setExpanded] = useState<number|null>(null)
  const [showForm, setShowForm] = useState(false)
  const [form, setForm]         = useState({ notice_id: '', usager_id: '', site_id: '1', notes: '' })
  const [formError, setFormError] = useState('')
  const [saving, setSaving]     = useState(false)
  const [noticeSearch, setNoticeSearch] = useState('')
  const [noticeResults, setNoticeResults] = useState<any[]>([])
  const [usagerSearch, setUsagerSearch] = useState('')
  const [usagerResults, setUsagerResults] = useState<any[]>([])
  const [selectedNotice, setSelectedNotice] = useState<any>(null)
  const [selectedUsager, setSelectedUsager] = useState<any>(null)
  const [vue, setVue] = useState<'reservations' | 'a_chercher' | 'expirees'>('reservations')
  const [expirees, setExpirees] = useState<any[]>([])
  const [traiteResult, setTraiteResult] = useState<any>(null)
  const [sites, setSites]       = useState<any[]>([])
  const [siteFiltre, setSiteFiltre] = useState<string>('')
  const [etiquetteMode, setEtiquetteMode] = useState<string>('nom')

  useEffect(() => {
    api.get('/parametres').then(r => {
      const v = r.data?.reservation_etiquette_mode?.valeur
      if (v) setEtiquetteMode(v)
    }).catch(() => {})
  }, [])

  const changerEtiquette = (v: string) => {
    setEtiquetteMode(v)
    api.put('/parametres/reservation_etiquette_mode', { valeur: v }).catch(() => {})
  }

  useEffect(() => {
    api.get('/sites').then(r => setSites(r.data || []))
  }, [])

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const params: any = {}
      if (filtreStatut === 'actif') params.statut = 'en_attente,disponible,en_transit,suspendue'
      else if (filtreStatut !== 'tous') params.statut = filtreStatut

      const [r, s] = await Promise.all([
        api.get('/reservations', { params }).then(x => x.data),
        api.get('/reservations/stats').then(x => x.data),
      ])
      setResas(r.items ?? r)
      setStats(s)
    } finally {
      setLoading(false)
    }
  }, [filtreStatut])

  const loadAChercher = useCallback(async () => {
    setLoading(true)
    try {
      const params: any = {}
      if (siteFiltre) params.site_id = siteFiltre
      const r = await api.get('/reservations/a-chercher', { params })
      setAChercher(r.data.items ?? [])
    } finally {
      setLoading(false)
    }
  }, [siteFiltre])

  const loadExpirees = useCallback(async () => {
    setLoading(true)
    try {
      const params: any = {}
      if (siteFiltre) params.site_id = siteFiltre
      const r = await api.get('/reservations/expirees', { params })
      setExpirees(r.data ?? [])
    } finally { setLoading(false) }
  }, [siteFiltre])

  useEffect(() => {
    if (vue === 'reservations') load()
    else if (vue === 'a_chercher') loadAChercher()
    else loadExpirees()
  }, [vue, load, loadAChercher, loadExpirees])

  const filtered = resas.filter(r => {
    if (!search) return true
    const q = search.toLowerCase()
    return (r.titre||'').toLowerCase().includes(q)
        || (r.usager_nom||'').toLowerCase().includes(q)
        || (r.usager_prenom||'').toLowerCase().includes(q)
        || (r.usager_numero||'').toLowerCase().includes(q)
  })

  const filteredAChercher = aChercher.filter(r => {
    if (!search) return true
    const q = search.toLowerCase()
    return (r.titre||'').toLowerCase().includes(q)
        || (r.usager_nom||'').toLowerCase().includes(q)
        || (r.exemplaire_suggere?.cote||'').toLowerCase().includes(q)
  })

  const { sorted: expireesSorted, sort: expireesSort, toggle: expireesSortBy } = useSort<any>(expirees)
  const { sorted: aChercherSorted, sort: aChercherSort, toggle: aChercherSortBy } = useSort<any>(filteredAChercher)

  async function action(resa: any, act: string) {
    try {
      if (act === 'annuler') await api.delete(`/reservations/${resa.id}`)
      else if (act === 'confirmer') await api.post(`/reservations/${resa.id}/confirmer`)
      else if (act === 'suspendre') await api.post(`/reservations/${resa.id}/suspendre`, {})
      else if (act === 'reactiver') await api.post(`/reservations/${resa.id}/reactiver`)
      else if (act === 'transit') {
        await api.post(`/reservations/${resa.id}/transit`)
        // Proposer le ticket
        try {
          const t = await api.get(`/reservations/${resa.id}/ticket`)
          printTicket(ticketResaHTML(t.data))
        } catch { /* ticket optionnel */ }
      }
      if (vue === 'reservations') await load()
      else await loadAChercher()
    } catch (e: any) {
      notifier(messageErreur(e), 'erreur')
    }
  }

  async function transitEtTicket(resa: any) {
    // Pour la vue "à chercher" : on attribue l'exemplaire suggéré, puis on met en transit
    try {
      // D'abord, si l'exemplaire n'est pas encore attribué, on peut le faire via le transit
      await api.post(`/reservations/${resa.id}/transit`)
      try {
        const t = await api.get(`/reservations/${resa.id}/ticket`)
        printTicket(ticketResaHTML(t.data))
      } catch { /* ticket optionnel */ }
      await loadAChercher()
    } catch (e: any) {
      notifier(messageErreur(e), 'erreur')
    }
  }

  async function searchNotices(q: string) {
    setNoticeSearch(q)
    if (q.length < 2) { setNoticeResults([]); return }
    const r = await api.get('/search', { params: { q, limit: 6 } })
    setNoticeResults(r.data?.hits || [])
  }

  async function searchUsagers(q: string) {
    setUsagerSearch(q)
    if (q.length < 2) { setUsagerResults([]); return }
    const r = await api.get('/usagers', { params: { q, limit: 6 } })
    setUsagerResults(r.data || [])
  }

  async function submitForm() {
    if (!selectedNotice || !selectedUsager) { setFormError('Sélectionnez un document et un usager'); return }
    setSaving(true); setFormError('')
    try {
      await api.post('/reservations', {
        notice_id: selectedNotice.id,
        usager_id: selectedUsager.id,
        site_id: parseInt(form.site_id) || 1,
        notes: form.notes || null,
      })
      setShowForm(false)
      setSelectedNotice(null); setSelectedUsager(null)
      setNoticeSearch(''); setUsagerSearch('')
      setForm({ notice_id: '', usager_id: '', site_id: '1', notes: '' })
      await load()
    } catch (e: any) {
      setFormError(e.response?.data?.detail || e.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="p-6 max-w-5xl mx-auto">
      <AlertesAnnulation />
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-3">
          <BookMarked className="text-primary" size={22}/>
          <h1 className="text-xl font-bold text-gray-800">Réservations</h1>
        </div>
        <div className="flex items-center gap-3">
          {isQZAvailable() === true && (
            <span className="flex items-center gap-1 text-xs text-green-600 bg-green-50 border border-green-200 px-2 py-1 rounded-lg">
              <Zap size={11}/> Impression directe
            </span>
          )}
          {vue === 'reservations' && (
            <button onClick={() => setShowForm(v => !v)}
              className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-xl text-sm font-semibold">
              <Plus size={15}/> Nouvelle réservation
            </button>
          )}
        </div>
      </div>

      {/* Bascule vue */}
      <div className="flex gap-1 bg-gray-100 rounded-xl p-1 mb-5 w-fit">
        <button onClick={() => setVue('reservations')}
          className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${vue === 'reservations' ? 'bg-white shadow text-gray-800' : 'text-gray-500 hover:text-gray-700'}`}>
          Réservations
        </button>
        <button onClick={() => setVue('a_chercher')}
          className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors flex items-center gap-2 ${vue === 'a_chercher' ? 'bg-white shadow text-gray-800' : 'text-gray-500 hover:text-gray-700'}`}>
          <PackageCheck size={14}/> À chercher en rayon
        </button>
        <button onClick={() => setVue('expirees')}
          className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors flex items-center gap-2 ${vue === 'expirees' ? 'bg-white shadow text-gray-800' : 'text-gray-500 hover:text-gray-700'}`}>
          <AlertCircle size={14}/> Expirées à traiter
        </button>
        <div className="ml-auto flex items-center gap-2 text-xs text-gray-500" title="Identifiant affiché sur le ticket de réservation en étagère">
          <span>Étiquette de retrait :</span>
          <select value={etiquetteMode} onChange={e => changerEtiquette(e.target.value)}
            aria-label="Identifiant affiché sur l'étiquette de retrait"
            className="border border-gray-200 rounded-lg px-2 py-1.5 text-xs bg-white">
            <option value="nom">Nom complet</option>
            <option value="initiales">Initiales + n° carte</option>
            <option value="code">Code anonyme (RGPD)</option>
          </select>
        </div>
      </div>

      {/* ═══════════════════ VUE RÉSERVATIONS ═══════════════════ */}
      {vue === 'reservations' && (
        <>
          {/* Stats */}
          <div className="grid grid-cols-4 gap-3 mb-5">
            {[
              ['en_attente',  'En attente'],
              ['disponible',  'Disponibles'],
              ['en_transit',  'En transit'],
              ['suspendue',   'Suspendues'],
            ].map(([k, l]) => (
              <div key={k} className={`rounded-xl border p-3 cursor-pointer ${filtreStatut === k ? 'ring-2 ring-primary' : ''} ${STATUTS[k]?.bg}`}
                onClick={() => setFiltreStatut(k)}>
                <div className={`text-2xl font-bold ${STATUTS[k]?.color}`}>{stats[k] || 0}</div>
                <div className="text-xs text-gray-500">{l}</div>
              </div>
            ))}
          </div>

          {/* Formulaire nouvelle résa */}
          {showForm && (
            <div className="bg-white border rounded-xl p-5 mb-5 shadow-sm">
              <h3 className="font-semibold text-gray-700 mb-4">Nouvelle réservation</h3>

              {/* Recherche notice */}
              <div className="mb-3 relative">
                <label htmlFor={`${uid}-notice`} className="text-xs font-semibold text-gray-500 uppercase mb-1 block">Document</label>
                {selectedNotice ? (
                  <div className="flex items-center gap-2 bg-primary/5 border border-primary/30 rounded-lg px-3 py-2">
                    <span className="text-sm font-medium text-gray-800 flex-1">{selectedNotice.titre}</span>
                    <button onClick={() => { setSelectedNotice(null); setNoticeSearch('') }}
                      className="text-gray-400 hover:text-red-500"><X size={14}/></button>
                  </div>
                ) : (
                  <>
                    <div className="relative">
                      <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400"/>
                      <input id={`${uid}-notice`} value={noticeSearch} onChange={e => searchNotices(e.target.value)}
                        className="w-full border rounded-lg pl-8 pr-3 py-2 text-sm"
                        placeholder="Rechercher titre, auteur…"/>
                    </div>
                    {noticeResults.length > 0 && (
                      <div className="absolute z-10 bg-white border rounded-xl shadow-lg mt-1 w-full max-w-lg">
                        {noticeResults.map((n: any) => (
                          <div key={n.id} className="px-4 py-2.5 hover:bg-gray-50 cursor-pointer text-sm"
                            onClick={() => { setSelectedNotice(n); setNoticeResults([]) }}>
                            <span className="font-medium">{n.titre}</span>
                            {n.auteur && <span className="text-gray-400 ml-2">· {n.auteur}</span>}
                          </div>
                        ))}
                      </div>
                    )}
                  </>
                )}
              </div>

              {/* Recherche usager */}
              <div className="mb-3 relative">
                <label htmlFor={`${uid}-usager`} className="text-xs font-semibold text-gray-500 uppercase mb-1 block">Usager</label>
                {selectedUsager ? (
                  <div className="flex items-center gap-2 bg-primary/5 border border-primary/30 rounded-lg px-3 py-2">
                    <span className="text-sm font-medium text-gray-800 flex-1">
                      {selectedUsager.prenom} {selectedUsager.nom}
                      <span className="text-gray-400 text-xs ml-2">· {selectedUsager.numero}</span>
                    </span>
                    <button onClick={() => { setSelectedUsager(null); setUsagerSearch('') }}
                      className="text-gray-400 hover:text-red-500"><X size={14}/></button>
                  </div>
                ) : (
                  <>
                    <div className="relative">
                      <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400"/>
                      <input id={`${uid}-usager`} value={usagerSearch} onChange={e => searchUsagers(e.target.value)}
                        className="w-full border rounded-lg pl-8 pr-3 py-2 text-sm"
                        placeholder="Nom, prénom, numéro…"/>
                    </div>
                    {usagerResults.length > 0 && (
                      <div className="absolute z-10 bg-white border rounded-xl shadow-lg mt-1 w-full max-w-lg">
                        {usagerResults.map((u: any) => (
                          <div key={u.id} className="px-4 py-2.5 hover:bg-gray-50 cursor-pointer text-sm"
                            onClick={() => { setSelectedUsager(u); setUsagerResults([]) }}>
                            <span className="font-medium">{u.prenom} {u.nom}</span>
                            <span className="text-gray-400 ml-2">· {u.numero}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </>
                )}
              </div>

              {/* Site de retrait */}
              {sites.length > 1 && (
                <div className="mb-3">
                  <label htmlFor={`${uid}-1`} className="text-xs font-semibold text-gray-500 uppercase mb-1 block">Site de retrait</label>
                  <select id={`${uid}-1`} value={form.site_id} onChange={e => setForm({...form, site_id: e.target.value})}
                    className="w-full border rounded-lg px-3 py-2 text-sm">
                    {sites.map((s: any) => <option key={s.id} value={s.id}>{s.nom}</option>)}
                  </select>
                </div>
              )}

              <div className="mb-3">
                <label htmlFor={`${uid}-2`} className="text-xs font-semibold text-gray-500 uppercase mb-1 block">Notes (optionnel)</label>
                <input id={`${uid}-2`} value={form.notes} onChange={e => setForm({...form, notes: e.target.value})}
                  className="w-full border rounded-lg px-3 py-2 text-sm" placeholder="Préférence exemplaire, site…"/>
              </div>

              {formError && <p className="text-sm text-red-600 mb-3">{formError}</p>}
              <div className="flex gap-2 justify-end">
                <button onClick={() => setShowForm(false)} className="text-sm text-gray-500 px-4 py-2 border rounded-lg">Annuler</button>
                <button onClick={submitForm} disabled={saving}
                  className="flex items-center gap-2 bg-primary text-white text-sm px-5 py-2 rounded-lg font-semibold disabled:opacity-50">
                  {saving ? <RefreshCw size={12} className="animate-spin"/> : <Plus size={12}/>} Créer
                </button>
              </div>
            </div>
          )}

          {/* Filtres */}
          <div className="flex items-center gap-3 mb-4">
            <div className="flex gap-1 bg-gray-100 rounded-xl p-1">
              {[['actif','Actives'],['tous','Toutes'],['expiree','Expirées'],['annulee','Annulées']].map(([k,l]) => (
                <button key={k} onClick={() => setFiltreStatut(k)}
                  className={`px-3 py-1.5 rounded-lg text-sm font-medium transition-colors ${filtreStatut===k ? 'bg-white shadow text-gray-800' : 'text-gray-500 hover:text-gray-700'}`}>
                  {l}
                </button>
              ))}
            </div>
            <div className="relative flex-1 max-w-xs">
              <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400"/>
              <input value={search} onChange={e => setSearch(e.target.value)}
                className="w-full border rounded-xl pl-8 pr-3 py-2 text-sm bg-white"
                placeholder="Filtrer…"/>
            </div>
            <button onClick={load} disabled={loading} aria-label="Actualiser la liste" className="p-2 text-gray-400 hover:text-primary">
              <RefreshCw size={16} className={loading ? 'animate-spin' : ''}/>
            </button>
          </div>

          {/* Liste */}
          <div className="space-y-2">
            {filtered.length === 0 && !loading && (
              <div className="text-center py-12 text-gray-400 text-sm">Aucune réservation</div>
            )}
            {filtered.map(r => {
              const isOpen = expanded === r.id
              return (
                <div key={r.id} className="bg-white border rounded-xl overflow-hidden">
                  <div className="px-4 py-3 flex items-center gap-3 cursor-pointer hover:bg-gray-50"
                    onClick={() => setExpanded(isOpen ? null : r.id)}>

                    {/* Position / priorité */}
                    <div className="w-8 h-8 rounded-full bg-gray-100 flex items-center justify-center text-xs font-bold text-gray-500">
                      {r.priorite}
                    </div>

                    {/* Titre + usager */}
                    <div className="flex-1 min-w-0">
                      <div className="text-sm font-semibold text-gray-800 truncate">{r.titre}</div>
                      {r.exemplaire_demande_code && <div className="text-xs text-gray-500">Exemplaire demandé : <span className="font-mono">{r.exemplaire_demande_code}</span></div>}
                      <div className="text-xs text-gray-400">
                        {r.usager_prenom} {r.usager_nom}
                        <span className="ml-2">· {r.usager_numero}</span>
                        {r.site_nom && <span className="ml-2">· {r.site_nom}</span>}
                      </div>
                    </div>

                    <StatutBadge statut={r.statut}/>

                    {/* Date */}
                    <div className="text-xs text-gray-400 hidden sm:block">
                      <Clock size={11} className="inline mr-1"/>
                      {r.date_resa ? dateFr(r.date_resa) : ''}
                    </div>

                    {isOpen ? <ChevronUp size={16} className="text-gray-400"/> : <ChevronDown size={16} className="text-gray-400"/>}
                  </div>

                  {isOpen && (
                    <div className="border-t bg-gray-50 px-4 py-3">
                      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs text-gray-500 mb-3">
                        <div><span className="font-semibold block">Réservé le</span>{dateFr(r.date_resa)}</div>
                        {r.date_disponible && <div><span className="font-semibold block">Disponible le</span>{dateFr(r.date_disponible)}</div>}
                        {r.date_expiration && <div><span className="font-semibold block">Expire le</span>{dateFr(r.date_expiration)}</div>}
                        {r.date_annulation && <div><span className="font-semibold block">Annulée le</span>{dateFr(r.date_annulation)}</div>}
                      </div>
                      {r.notes && <p className="text-xs text-gray-500 italic mb-3">{r.notes}</p>}

                      <div className="flex flex-wrap gap-2">
                        {r.statut === 'en_attente' && (
                          <>
                            <button onClick={() => action(r, 'confirmer')}
                              className="flex items-center gap-1 text-xs bg-green-600 text-white px-3 py-1.5 rounded-lg font-semibold">
                              <ArrowRight size={12}/> Disponible
                            </button>
                            <button onClick={() => action(r, 'transit')}
                              className="flex items-center gap-1 text-xs bg-blue-600 text-white px-3 py-1.5 rounded-lg font-semibold">
                              <ArrowRight size={12}/> En transit
                            </button>
                            <button onClick={() => action(r, 'suspendre')}
                              className="flex items-center gap-1 text-xs border text-gray-600 px-3 py-1.5 rounded-lg">
                              <Pause size={12}/> Suspendre
                            </button>
                          </>
                        )}
                        {r.statut === 'suspendue' && (
                          <button onClick={() => action(r, 'reactiver')}
                            className="flex items-center gap-1 text-xs bg-amber-500 text-white px-3 py-1.5 rounded-lg font-semibold">
                            <Play size={12}/> Réactiver
                          </button>
                        )}
                        {/* Ticket sur en_transit ou disponible */}
                        {(r.statut === 'en_transit' || r.statut === 'disponible') && (
                          <button onClick={async () => {
                            try {
                              const t = await api.get(`/reservations/${r.id}/ticket`)
                              printTicket(ticketResaHTML(t.data))
                            } catch { notifier('Impossible de charger le ticket', 'erreur') }
                          }}
                            className="flex items-center gap-1 text-xs bg-gray-700 text-white px-3 py-1.5 rounded-lg font-semibold">
                            <Ticket size={12}/> Ticket
                          </button>
                        )}
                        {['en_attente','disponible','en_transit','suspendue'].includes(r.statut) && (
                          <button onClick={async () => { if(await demander('Annuler cette réservation ?')) action(r, 'annuler') }}
                            className="flex items-center gap-1 text-xs border border-red-200 text-red-600 px-3 py-1.5 rounded-lg">
                            <X size={12}/> Annuler
                          </button>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        </>
      )}

      {/* ═══════════════════ VUE EXPIRÉES ═══════════════════ */}
      {vue === 'expirees' && (
        <>
          <div className="flex items-center gap-3 mb-4">
            {sites.length > 1 && (
              <select value={siteFiltre} onChange={e => setSiteFiltre(e.target.value)}
                aria-label="Filtrer par site"
                className="border rounded-xl px-3 py-2 text-sm bg-white">
                <option value="">Tous les sites</option>
                {sites.map((s: any) => <option key={s.id} value={s.id}>{s.nom}</option>)}
              </select>
            )}
            <button onClick={async () => {
              try {
                const r = await api.post('/reservations/expirees/traiter')
                setTraiteResult(r.data)
                await loadExpirees()
              } catch (e: any) { notifier(messageErreur(e), 'erreur') }
            }} className="flex items-center gap-1.5 px-4 py-2 bg-primary text-white rounded-xl text-sm font-semibold">
              <RefreshCw size={14}/> Traiter les expirées
            </button>
          </div>

          {traiteResult && (
            <div className="bg-white border rounded-xl p-4 mb-4 space-y-3">
              <div className="text-sm font-semibold text-gray-700">{traiteResult.expirees} réservation(s) traitée(s)</div>
              {traiteResult.a_ranger?.length > 0 && (
                <div>
                  <div className="text-xs font-semibold text-orange-600 mb-1">À ranger (plus de réservataire) :</div>
                  {traiteResult.a_ranger.map((r: any, i: number) => (
                    <div key={i} className="text-xs text-gray-600">· {r.titre} : {r.site_nom}</div>
                  ))}
                </div>
              )}
              {traiteResult.ticket_a_changer?.length > 0 && (
                <div>
                  <div className="text-xs font-semibold text-blue-600 mb-1">Ticket à remplacer (nouveau réservataire) :</div>
                  {traiteResult.ticket_a_changer.map((r: any, i: number) => (
                    <div key={i} className="flex items-center gap-2 text-xs text-gray-600">
                      <span>· {r.titre} : {r.site_nom} → <strong>{r.nouveau_reservataire}</strong> ({r.numero_carte})</span>
                      <button onClick={async () => {
                        try {
                          const t = await api.get('/reservations/' + r.resa_id + '/ticket')
                          printTicket(ticketResaHTML(t.data))
                        } catch {}
                      }} className="text-blue-600 hover:underline text-[10px]">Ticket</button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          <div className="mb-3 text-sm text-gray-500">{expirees.length} réservation(s) expirée(s) en attente</div>
          {expirees.length > 0 && (
            <div className="bg-white border rounded-xl overflow-hidden">
              <table className="w-full text-sm">
                <thead>
                  <tr className="bg-gray-50 border-b text-left">
                    <SortHeader label="Titre" sortKey="titre" sort={expireesSort} onSort={expireesSortBy} className="px-4 py-2.5 text-xs font-semibold text-gray-500 uppercase" />
                    <th className="px-3 py-2.5 text-xs font-semibold text-gray-500 uppercase">Réservataire</th>
                    <SortHeader label="Site" sortKey="site_nom" sort={expireesSort} onSort={expireesSortBy} className="px-3 py-2.5 text-xs font-semibold text-gray-500 uppercase" />
                    <SortHeader label="Cote" sortKey="cote" sort={expireesSort} onSort={expireesSortBy} className="px-3 py-2.5 text-xs font-semibold text-gray-500 uppercase" />
                    <SortHeader label="Expirée le" sortKey="date_expiration" sort={expireesSort} onSort={expireesSortBy} className="px-3 py-2.5 text-xs font-semibold text-gray-500 uppercase" />
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {expireesSorted.map((r: any) => (
                    <tr key={r.id} className="hover:bg-gray-50">
                      <td className="px-4 py-2.5 font-medium text-gray-800">{r.titre}</td>
                      <td className="px-3 py-2.5 text-gray-600">{r.usager_prenom} {r.usager_nom} <span className="text-gray-400">· {r.usager_numero}</span></td>
                      <td className="px-3 py-2.5 text-gray-500 text-xs">{r.site_nom}</td>
                      <td className="px-3 py-2.5 font-mono text-xs text-gray-500">{r.cote || ''}</td>
                      <td className="px-3 py-2.5 text-xs text-red-500">{dateFr(r.date_expiration)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {expirees.length === 0 && !loading && (
            <div className="text-center py-12 text-gray-400 text-sm">Aucune réservation expirée à traiter</div>
          )}
        </>
      )}

      {/* ═══════════════════ VUE À CHERCHER EN RAYON ═══════════════════ */}
      {vue === 'a_chercher' && (
        <>
          {/* Barre d'outils */}
          <div className="flex items-center gap-3 mb-4 flex-wrap">
            {sites.length > 1 && (
              <select value={siteFiltre} onChange={e => setSiteFiltre(e.target.value)}
                aria-label="Filtrer par site"
                className="border rounded-xl px-3 py-2 text-sm bg-white">
                <option value="">Tous les sites</option>
                {sites.map((s: any) => <option key={s.id} value={s.id}>{s.nom}</option>)}
              </select>
            )}
            <div className="relative flex-1 max-w-xs">
              <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400"/>
              <input value={search} onChange={e => setSearch(e.target.value)}
                className="w-full border rounded-xl pl-8 pr-3 py-2 text-sm bg-white"
                placeholder="Filtrer titre, usager, cote…"/>
            </div>
            <button onClick={loadAChercher} disabled={loading} aria-label="Actualiser la liste" className="p-2 text-gray-400 hover:text-primary">
              <RefreshCw size={16} className={loading ? 'animate-spin' : ''}/>
            </button>
            <div className="flex gap-1 ml-auto">
              <button onClick={() => exportCSV(filteredAChercher)}
                className="flex items-center gap-1.5 text-xs border px-3 py-2 rounded-lg text-gray-600 hover:bg-gray-50">
                <Download size={13}/> CSV
              </button>
              <button onClick={() => printTicket(printListeHTML(filteredAChercher, 'Réservations à chercher en rayon'))}
                className="flex items-center gap-1.5 text-xs border px-3 py-2 rounded-lg text-gray-600 hover:bg-gray-50">
                <Printer size={13}/> Imprimer
              </button>
            </div>
          </div>

          {/* Compteur */}
          <div className="mb-3 text-sm text-gray-500">
            {filteredAChercher.length} réservation{filteredAChercher.length > 1 ? 's' : ''} à traiter
          </div>

          {/* Table */}
          {filteredAChercher.length === 0 && !loading && (
            <div className="text-center py-12 text-gray-400 text-sm">Aucune réservation à chercher en rayon</div>
          )}
          {filteredAChercher.length > 0 && (
            <div className="bg-white border rounded-xl overflow-hidden">
              <table className="w-full text-sm">
                <thead>
                  <tr className="bg-gray-50 border-b text-left">
                    <SortHeader label="Titre" sortKey="titre" sort={aChercherSort} onSort={aChercherSortBy} className="px-4 py-2.5 text-xs font-semibold text-gray-500 uppercase" />
                    <th className="px-3 py-2.5 text-xs font-semibold text-gray-500 uppercase">Cote</th>
                    <th className="px-3 py-2.5 text-xs font-semibold text-gray-500 uppercase">Localisation</th>
                    <th className="px-3 py-2.5 text-xs font-semibold text-gray-500 uppercase">Réservataire</th>
                    <SortHeader label="Site retrait" sortKey="site_nom" sort={aChercherSort} onSort={aChercherSortBy} className="px-3 py-2.5 text-xs font-semibold text-gray-500 uppercase" />
                    <th className="px-3 py-2.5 text-xs font-semibold text-gray-500 uppercase w-24"></th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {aChercherSorted.map(r => (
                    <tr key={r.id} className="hover:bg-gray-50">
                      <td className="px-4 py-2.5">
                        <div className="font-medium text-gray-800 truncate max-w-xs">{r.titre}</div>
                        {r.auteur && <div className="text-xs text-gray-400">{r.auteur}</div>}
                      </td>
                      <td className="px-3 py-2.5 text-gray-600 font-mono text-xs">{r.exemplaire_suggere?.cote || ''}</td>
                      <td className="px-3 py-2.5 text-gray-500 text-xs">
                        {r.exemplaire_suggere?.localisation || ''}
                        {r.exemplaire_suggere?.section && <span className="text-gray-400"> · {r.exemplaire_suggere.section}</span>}
                      </td>
                      <td className="px-3 py-2.5">
                        <div className="text-gray-700">{r.usager_prenom} {r.usager_nom}</div>
                        <div className="text-xs text-gray-400">{r.usager_numero}</div>
                      </td>
                      <td className="px-3 py-2.5 text-gray-600 text-xs font-medium">{r.site_nom || ''}</td>
                      <td className="px-3 py-2.5">
                        <button onClick={() => transitEtTicket(r)}
                          className="flex items-center gap-1 text-xs bg-blue-600 text-white px-3 py-1.5 rounded-lg font-semibold whitespace-nowrap">
                          <ArrowRight size={12}/> Expédier
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </div>
  )
}
