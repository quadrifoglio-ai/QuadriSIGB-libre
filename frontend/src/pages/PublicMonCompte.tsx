import { AnnulerReservation, AvisLecteur, PreferencesLecteur } from '../components/AvisLecteur'
import EpnLecteur from '../components/EpnLecteur'
import { useEffect, useState, useId } from 'react'
import { Link, Navigate } from 'react-router-dom'
import { BookOpen, Clock, Check, AlertTriangle, RefreshCw, Calendar, KeyRound, Eye, EyeOff, List, Trash2, ChevronDown, ChevronRight, Bell, Plus, X, User, Download, Wallet, ArrowUpRight, ArrowDownRight, Rss, ArrowLeftRight } from 'lucide-react'
import axios from 'axios'
import { nombreFr as euroFr } from '../lib/format'
import { usePatronAuth } from '../contexts/PublicAuthContext'
import { demander, notifier } from '../lib/dialogue'
import { NotificationsLecteur, ModulesLecteur } from '../components/public/PreferencesApplication'

// Dates et montants au format français : le lecteur lit « 31/10/2026 » et « 2,35 € ».
const dateFr = (v?: string | null) => {
  if (!v) return ''
  // Le navigateur ramène une date seule à minuit UTC : la mention « T00:00:00 »
  // la garde dans le fuseau local et évite d'afficher la veille.
  const d = new Date(/^\d{4}-\d{2}-\d{2}$/.test(v) ? `${v}T00:00:00` : v)
  return isNaN(d.getTime()) ? v : d.toLocaleDateString('fr-FR')
}


interface Pret {
  id: number
  titre: string
  cote?: string
  site_nom?: string
  notice_id: number
  date_pret: string
  date_retour_prevue: string | null
  retard_jours: number
}

interface DelaiEstime {
  median_j: number
  p20_j: number
  p80_j: number
  n_samples: number
  confiance: 'haute' | 'moyenne' | 'basse'
}

interface Reservation {
  id: number
  titre: string
  notice_id: number
  date_reservation: string
  statut: string
  date_expiration: string | null
  position_queue?: number
  delai?: DelaiEstime | null
  creneau_retrait?: { date: string; debut: string | null; fin: string | null } | null
}

function DelaiBadge({ delai }: { delai: DelaiEstime }) {
  const { median_j, p20_j, p80_j, confiance } = delai
  // Formatage : on évite d'afficher « 0 à 0 jours » si la fenêtre est minuscule
  const label = p20_j === p80_j
    ? `~${median_j}\u00a0j`
    : `entre ${p20_j} et ${p80_j}\u00a0j (médiane ${median_j})`
  const intent = confiance === 'haute'   ? { bg: 'bg-blue-50', text: 'text-blue-700', dot: 'bg-blue-400' }
               : confiance === 'moyenne' ? { bg: 'bg-amber-50', text: 'text-amber-700', dot: 'bg-amber-400' }
               :                            { bg: 'bg-gray-50', text: 'text-gray-600', dot: 'bg-gray-400' }
  const title = confiance === 'haute'
    ? 'Estimation basée sur un historique solide des prêts pour ce type de document'
    : confiance === 'moyenne'
      ? 'Estimation indicative : historique partiel'
      : 'Estimation à titre indicatif, peu d\'historique disponible'
  return (
    <span className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[11px] font-medium w-fit ${intent.bg} ${intent.text}`}
      title={title}>
      <span className={`w-1.5 h-1.5 rounded-full ${intent.dot}`} aria-hidden />
      Disponible {label}
    </span>
  )
}

function ChangePinForm({ token }: { token: string }) {
  const uid = useId()
  const [ancien, setAncien] = useState('')
  const [nouveau, setNouveau] = useState('')
  const [confirm, setConfirm] = useState('')
  const [visible, setVisible] = useState(false)
  const [loading, setLoading] = useState(false)
  const [msg, setMsg] = useState<{type: 'ok'|'err'; text: string} | null>(null)

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (nouveau !== confirm) { setMsg({type: 'err', text: 'Les deux nouveaux mots de passe ne correspondent pas.'}); return }
    if (nouveau.length < 8) { setMsg({type: 'err', text: 'Le mot de passe doit comporter au moins 8 caractères.'}); return }
    setLoading(true); setMsg(null)
    try {
      await axios.post('/api/public/mon-compte/changer-pin',
        { ancien_pin: ancien, nouveau_pin: nouveau },
        { headers: { Authorization: `Bearer ${token}` } }
      )
      setMsg({type: 'ok', text: 'Mot de passe mis à jour.'})
      setAncien(''); setNouveau(''); setConfirm('')
    } catch (err: any) {
      setMsg({type: 'err', text: err.response?.data?.detail ?? 'Erreur.'})
    } finally {
      setLoading(false)
    }
  }

  const iCls = "w-full border border-gray-200 rounded-xl px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30 pr-10"
  return (
    <form onSubmit={handleSubmit} className="space-y-3 max-w-sm">
      {(['Ancien mot de passe', 'Nouveau mot de passe', 'Confirmer le nouveau mot de passe'] as const).map((label, idx) => {
        const val = [ancien, nouveau, confirm][idx]
        const setter = [setAncien, setNouveau, setConfirm][idx]
        return (
          <div key={label}>
            <label htmlFor={`${uid}-pin-${idx}`} className="text-xs font-medium text-gray-600 block mb-1">{label}</label>
            <div className="relative">
              <input id={`${uid}-pin-${idx}`} type={visible ? 'text' : 'password'} value={val}
                onChange={e => setter(e.target.value)} className={iCls} required />
              {idx === 0 && (
                <button type="button" onClick={() => setVisible(v => !v)}
                  aria-label={visible ? 'Masquer le code' : 'Afficher le code'}
                  className="absolute right-1 top-1/2 -translate-y-1/2 w-8 h-8 inline-flex items-center justify-center rounded-lg text-gray-600 hover:text-gray-900 hover:bg-gray-100">
                  {visible ? <EyeOff size={14} /> : <Eye size={14} />}
                </button>
              )}
            </div>
            {idx === 1 && (
              <p className="text-xs text-gray-400 mt-1">Choisissez au moins 8 caractères.</p>
            )}
          </div>
        )
      })}
      {msg && (
        <p className={`text-sm px-3 py-2 rounded-lg border ${msg.type === 'ok' ? 'text-green-700 bg-green-50 border-green-200' : 'text-red-600 bg-red-50 border-red-200'}`}>
          {msg.text}
        </p>
      )}
      <button type="submit" disabled={loading || !ancien || !nouveau || !confirm}
        className="flex items-center gap-2 px-4 py-2 bg-primary text-white rounded-xl text-sm font-medium hover:bg-primary/90 disabled:opacity-40">
        {loading ? <RefreshCw size={13} className="animate-spin" /> : <KeyRound size={13} />}
        Changer le mot de passe
      </button>
    </form>
  )
}

// ── Mes listes ──────────────────────────────────────────────────────────────

interface ListeInfo { id: number; nom: string; nb_items: number; created_at: string }
interface ListeItem { id: number; notice_id: number; titre: string; auteur: string | null }

function MesListes({ token }: { token: string }) {
  const [listes, setListes] = useState<ListeInfo[]>([])
  const [expanded, setExpanded] = useState<number | null>(null)
  const [items, setItems] = useState<Record<number, ListeItem[]>>({})
  const [newName, setNewName] = useState('')
  const [loading, setLoading] = useState(true)
  const headers = { Authorization: `Bearer ${token}` }

  const fetchListes = () => {
    axios.get('/api/public/listes', { headers }).then(r => setListes(r.data)).finally(() => setLoading(false))
  }

  useEffect(() => { fetchListes() }, [token])

  const toggleExpand = async (listeId: number) => {
    if (expanded === listeId) { setExpanded(null); return }
    setExpanded(listeId)
    if (!items[listeId]) {
      const r = await axios.get(`/api/public/listes/${listeId}`, { headers })
      setItems(prev => ({ ...prev, [listeId]: r.data.items }))
    }
  }

  const createListe = async () => {
    if (!newName.trim()) return
    await axios.post('/api/public/listes', { nom: newName.trim() }, { headers })
    setNewName('')
    fetchListes()
  }

  const deleteListe = async (id: number) => {
    await axios.delete(`/api/public/listes/${id}`, { headers })
    setExpanded(null)
    fetchListes()
  }

  const removeItem = async (listeId: number, noticeId: number) => {
    await axios.delete(`/api/public/listes/${listeId}/items/${noticeId}`, { headers })
    setItems(prev => ({ ...prev, [listeId]: prev[listeId]?.filter(i => i.notice_id !== noticeId) }))
    fetchListes()
  }

  return (
    <section className="mb-8" aria-labelledby="section-listes">
      <h2 id="section-listes" className="text-sm font-semibold text-gray-700 mb-3 flex items-center gap-2">
        <List size={15} className="text-primary" aria-hidden />
        Mes listes
        {listes.length > 0 && (
          <span className="ml-auto text-xs bg-primary/10 text-primary px-2 py-0.5 rounded-full font-medium">
            {listes.length}
          </span>
        )}
      </h2>

      {loading ? (
        <p className="text-sm text-gray-400 py-4 text-center">Chargement...</p>
      ) : (
        <>
          {listes.length === 0 && (
            <p className="text-sm text-gray-400 py-4 text-center">Aucune liste</p>
          )}
          <ul className="space-y-2">
            {listes.map(l => (
              <li key={l.id} className="bg-white rounded-xl border border-gray-100">
                <div className="flex items-center gap-3 p-4">
                  <button onClick={() => toggleExpand(l.id)} className="flex items-center gap-2 flex-1 min-w-0 text-left">
                    {expanded === l.id ? <ChevronDown size={14} className="text-gray-400 shrink-0" /> : <ChevronRight size={14} className="text-gray-400 shrink-0" />}
                    <span className="font-medium text-sm text-gray-900 truncate">{l.nom}</span>
                    <span className="text-xs text-gray-400">{l.nb_items} document{l.nb_items !== 1 ? 's' : ''}</span>
                  </button>
                  <button onClick={async () => {
                      const r = await axios.get(`/api/public/listes/${l.id}/export`, { headers, responseType: 'blob' })
                      const url = URL.createObjectURL(r.data)
                      const a = document.createElement('a'); a.href = url; a.download = `liste_${l.nom.replace(/\s/g,'_')}.csv`; a.click(); URL.revokeObjectURL(url)
                    }}
                    className="text-gray-300 hover:text-primary transition-colors p-1"
                    title="Exporter en CSV">
                    <Download size={14} />
                  </button>
                  <button onClick={() => deleteListe(l.id)}
                    className="text-gray-300 hover:text-red-500 transition-colors p-1"
                    aria-label={`Supprimer la liste ${l.nom}`}>
                    <Trash2 size={14} />
                  </button>
                </div>
                {expanded === l.id && items[l.id] && (
                  <div className="border-t border-gray-50 px-4 pb-3">
                    {items[l.id].length === 0 ? (
                      <p className="text-xs text-gray-400 py-2">Liste vide</p>
                    ) : (
                      <ul className="divide-y divide-gray-50">
                        {items[l.id].map(it => (
                          <li key={it.notice_id} className="flex items-center gap-2 py-2">
                            <div className="flex-1 min-w-0">
                              <Link to={`/catalogue/${it.notice_id}`}
                                className="text-sm text-gray-900 hover:text-primary transition-colors line-clamp-1">
                                {it.titre || '[Sans titre]'}
                              </Link>
                              {it.auteur && <p className="text-xs text-gray-400 truncate">{it.auteur}</p>}
                            </div>
                            <button onClick={() => removeItem(l.id, it.notice_id)}
                              className="text-gray-300 hover:text-red-500 transition-colors p-1 shrink-0"
                              aria-label="Retirer de la liste">
                              <X size={12} />
                            </button>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}
              </li>
            ))}
          </ul>

          <div className="flex items-center gap-2 mt-3">
            <input type="text" value={newName} onChange={e => setNewName(e.target.value)}
              placeholder="Nouvelle liste..."
              className="flex-1 min-w-0 border border-gray-200 rounded-xl px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"
              onKeyDown={e => { if (e.key === 'Enter') createListe() }} />
            <button onClick={createListe} disabled={!newName.trim()}
              className="flex items-center gap-1.5 px-3 py-2 bg-primary text-white rounded-xl text-sm font-medium hover:bg-primary/90 disabled:opacity-40">
              <Plus size={13} /> Créer
            </button>
          </div>
        </>
      )}
    </section>
  )
}

// ── Mes alertes ─────────────────────────────────────────────────────────────

interface AlerteInfo { id: number; type: string; valeur: string; actif: number; dernier_envoi: string | null }

const TYPE_ALERTE_LABELS: Record<string, string> = {
  sujet: 'Sujet', auteur: 'Auteur', type_doc: 'Type de document',
}

function OptSuggestions({ token }: { token: string }) {
  const [actif, setActif] = useState(false)
  const [loaded, setLoaded] = useState(false)
  const [showConsent, setShowConsent] = useState(false)
  const headers = { Authorization: `Bearer ${token}` }

  useEffect(() => {
    axios.get('/api/public/mon-compte/opt-suggestions', { headers })
      .then(r => { setActif(r.data.actif); setLoaded(true) })
      .catch(() => setLoaded(true))
  }, [])

  const toggle = async () => {
    if (!actif) {
      setShowConsent(true)
      return
    }
    if (!await demander('En désactivant, votre historique de prêts de plus de 2 mois sera anonymisé. Continuer ?')) return
    await axios.put('/api/public/mon-compte/opt-suggestions', { actif: false }, { headers })
    setActif(false)
  }

  const acceptConsent = async () => {
    await axios.put('/api/public/mon-compte/opt-suggestions', { actif: true }, { headers })
    setActif(true)
    setShowConsent(false)
  }

  if (!loaded) return null

  return (
    <section className="bg-white rounded-2xl border border-gray-100 p-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-base font-semibold text-gray-900 flex items-center gap-2">
            <Bell size={16} className="text-primary" />
            Suggestions de lecture
          </h2>
          <p className="text-xs text-gray-400 mt-1">
            Recevez une notification quand un nouveau tome d'une série que vous avez empruntée arrive à la bibliothèque.
          </p>
          {actif && (
            <p className="text-xs text-green-600 mt-0.5">
              Activé : votre historique de prêts est conservé pour générer des suggestions personnalisées.
            </p>
          )}
        </div>
        <button onClick={toggle}
          role="switch" aria-checked={actif} aria-label="Recevoir les suggestions de lecture"
          className={`w-10 h-6 rounded-full transition-colors relative shrink-0 ${actif ? 'bg-primary' : 'bg-gray-200'}`}>
          <span className={`absolute top-1 w-4 h-4 bg-white rounded-full shadow transition-transform ${actif ? 'left-5' : 'left-1'}`} />
        </button>
      </div>

      {showConsent && (
        <div className="mt-4 p-4 bg-amber-50 border border-amber-200 rounded-xl">
          <p className="text-sm text-gray-700 font-medium mb-2">Consentement</p>
          <p className="text-sm text-gray-600 mb-3">
            En activant ce service, je consens à ce que l'historique de mes prêts soit conservé
            afin de recevoir des suggestions personnalisées. Je peux retirer ce consentement à tout moment,
            ce qui entraînera l'anonymisation de mon historique.
          </p>
          <div className="flex gap-3">
            <button onClick={() => setShowConsent(false)}
              className="px-4 py-2 text-sm text-gray-500 hover:text-gray-700">
              Annuler
            </button>
            <button onClick={acceptConsent}
              className="px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90">
              J'accepte
            </button>
          </div>
        </div>
      )}
    </section>
  )
}

function MesSuggestions({ token }: { token: string }) {
  const [suggestions, setSuggestions] = useState<any[]>([])
  const [loaded, setLoaded] = useState(false)
  const headers = { Authorization: `Bearer ${token}` }

  useEffect(() => {
    axios.get('/api/public/mon-compte/suggestions', { headers })
      .then(r => { setSuggestions(r.data); setLoaded(true) })
      .catch(() => setLoaded(true))
  }, [])

  const markRead = async (id: number) => {
    await axios.put(`/api/public/mon-compte/suggestions/${id}/lu`, {}, { headers })
    setSuggestions(prev => prev.map(s => s.id === id ? { ...s, lu: true } : s))
  }

  if (!loaded || suggestions.length === 0) return null

  return (
    <section className="bg-white rounded-2xl border border-gray-100 p-6">
      <h2 className="text-base font-semibold text-gray-900 flex items-center gap-2 mb-4">
        <BookOpen size={16} className="text-primary" />
        Nouveaux tomes disponibles
      </h2>
      <div className="space-y-2">
        {suggestions.map(s => (
          <div key={s.id} className={`flex items-center gap-3 p-3 rounded-xl border ${s.lu ? 'border-gray-100 opacity-60' : 'border-primary/20 bg-primary/5'}`}>
            <div className="flex-1 min-w-0">
              <Link to={`/catalogue/${s.notice_id}`} className="text-sm font-medium text-gray-900 hover:text-primary truncate block">
                {s.titre}
              </Link>
              <p className="text-xs text-gray-400">Série : {s.serie_titre}</p>
            </div>
            {!s.lu && (
              <button onClick={() => markRead(s.id)}
                className="text-xs text-gray-400 hover:text-primary shrink-0">
                <Check size={14} />
              </button>
            )}
          </div>
        ))}
      </div>
    </section>
  )
}

function MesAlertes({ token }: { token: string }) {
  const [alertes, setAlertes] = useState<AlerteInfo[]>([])
  const [loading, setLoading] = useState(true)
  const [newType, setNewType] = useState('sujet')
  const [newValeur, setNewValeur] = useState('')
  const headers = { Authorization: `Bearer ${token}` }

  const fetchAlertes = () => {
    axios.get('/api/public/alertes', { headers }).then(r => setAlertes(r.data)).finally(() => setLoading(false))
  }

  useEffect(() => { fetchAlertes() }, [token])

  const createAlerte = async () => {
    if (!newValeur.trim()) return
    await axios.post('/api/public/alertes', { type: newType, valeur: newValeur.trim() }, { headers })
    setNewValeur('')
    fetchAlertes()
  }

  const deleteAlerte = async (id: number) => {
    await axios.delete(`/api/public/alertes/${id}`, { headers })
    fetchAlertes()
  }

  return (
    <section className="mb-8" aria-labelledby="section-alertes">
      <h2 id="section-alertes" className="text-sm font-semibold text-gray-700 mb-3 flex items-center gap-2">
        <Bell size={15} className="text-primary" aria-hidden />
        Mes alertes
        {alertes.length > 0 && (
          <span className="ml-auto text-xs bg-primary/10 text-primary px-2 py-0.5 rounded-full font-medium">
            {alertes.length}
          </span>
        )}
      </h2>

      {loading ? (
        <p className="text-sm text-gray-400 py-4 text-center">Chargement...</p>
      ) : (
        <>
          {alertes.length === 0 && (
            <p className="text-sm text-gray-400 py-4 text-center">Aucune alerte : recevez un email lorsque de nouveaux documents correspondent à vos centres d'intérêt.</p>
          )}
          <ul className="space-y-2">
            {alertes.map(a => (
              <li key={a.id} className="bg-white rounded-xl border border-gray-100 p-4 flex items-center gap-3">
                <div className="flex-1 min-w-0">
                  <span className="text-xs bg-gray-100 text-gray-600 px-2 py-0.5 rounded-full font-medium">
                    {TYPE_ALERTE_LABELS[a.type] || a.type}
                  </span>
                  <span className="text-sm font-medium text-gray-900 ml-2">{a.valeur}</span>
                  {a.dernier_envoi && (
                    <span className="text-xs text-gray-400 ml-2">
                      Dernier envoi : {new Date(a.dernier_envoi).toLocaleDateString('fr-FR')}
                    </span>
                  )}
                </div>
                <a href={`/api/public/rss?${a.type}=${encodeURIComponent(a.valeur)}`}
                  target="_blank" rel="noreferrer"
                  className="text-gray-300 hover:text-primary transition-colors p-1 shrink-0"
                  title="Suivre cette recherche en flux RSS"
                  aria-label={`Flux RSS de l'alerte ${a.valeur}`}>
                  <Rss size={14} />
                </a>
                <button onClick={() => deleteAlerte(a.id)}
                  className="text-gray-300 hover:text-red-500 transition-colors p-1 shrink-0"
                  aria-label={`Supprimer l'alerte ${a.valeur}`}>
                  <Trash2 size={14} />
                </button>
              </li>
            ))}
          </ul>

          <div className="flex flex-wrap items-center gap-2 mt-3">
            <select value={newType} onChange={e => setNewType(e.target.value)}
              aria-label="Type d'alerte à créer"
              className="border border-gray-200 rounded-xl px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30 bg-white">
              <option value="sujet">Sujet</option>
              <option value="auteur">Auteur</option>
              <option value="type_doc">Type de document</option>
            </select>
            <input type="text" value={newValeur} onChange={e => setNewValeur(e.target.value)}
              placeholder="Valeur de l'alerte..."
              className="flex-1 min-w-0 border border-gray-200 rounded-xl px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"
              onKeyDown={e => { if (e.key === 'Enter') createAlerte() }} />
            <button onClick={createAlerte} disabled={!newValeur.trim()}
              className="flex items-center gap-1.5 px-3 py-2 bg-primary text-white rounded-xl text-sm font-medium hover:bg-primary/90 disabled:opacity-40">
              <Plus size={13} /> Créer
            </button>
          </div>
        </>
      )}
    </section>
  )
}

// ── Mon solde (porte-monnaie public, lecture seule) ────────────────────────

function MonSolde({ token }: { token: string }) {
  const [actif, setActif] = useState(false)
  const [solde, setSolde] = useState(0)
  const [mouvements, setMouvements] = useState<{ id: number; type: string; montant: number; motif: string; created_at: string }[]>([])
  const [loaded, setLoaded] = useState(false)
  const headers = { Authorization: `Bearer ${token}` }

  useEffect(() => {
    axios.get('/api/portefeuille/config').then(r => {
      if (r.data.actif) {
        setActif(true)
        axios.get('/api/public/mon-compte/portefeuille', { headers }).then(r2 => {
          setSolde(r2.data.solde)
          setMouvements(r2.data.mouvements)
        }).catch(() => {})
      }
    }).catch(() => {}).finally(() => setLoaded(true))
  }, [token])

  if (!loaded || !actif) return null

  return (
    <section className="mb-8" aria-labelledby="section-solde">
      <h2 id="section-solde" className="text-sm font-semibold text-gray-700 mb-3 flex items-center gap-2">
        <Wallet size={15} className="text-primary" aria-hidden />
        Mon solde
      </h2>
      <div className="bg-white rounded-xl border border-gray-100 p-4">
        <p className={`text-2xl font-bold ${solde >= 0 ? 'text-green-600' : 'text-red-500'}`}>
          {euroFr(solde)} €
        </p>
        {mouvements.length > 0 && (
          <div className="mt-3 space-y-1.5">
            <p className="text-xs text-gray-400 font-medium uppercase tracking-wide">Derniers mouvements</p>
            {mouvements.map(mv => (
              <div key={mv.id} className="flex items-center gap-2 text-xs py-1.5">
                {mv.type === 'credit' ? (
                  <ArrowUpRight size={12} className="text-green-500 shrink-0" />
                ) : (
                  <ArrowDownRight size={12} className="text-red-400 shrink-0" />
                )}
                <span className={`font-semibold tabular-nums ${mv.type === 'credit' ? 'text-green-600' : 'text-red-500'}`}>
                  {mv.type === 'credit' ? '+' : '-'}{euroFr(mv.montant)} €
                </span>
                <span className="text-gray-600 truncate flex-1">{mv.motif}</span>
                <span className="text-gray-400 shrink-0">{dateFr(mv.created_at)}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  )
}

const PEB_STATUT_LABELS: Record<string, string> = {
  nouvelle: 'Demande enregistrée', transmise: 'Transmise au partenaire', acceptee: 'Acceptée',
  refusee: 'Refusée', expediee: 'Expédiée', recue: 'Disponible (en prêt)',
  retour_envoye: 'Retour envoyé', cloturee: 'Clôturée', annulee: 'Annulée',
}

function MesLivresNumeriques({ token }: { token: string }) {
  const [droits, setDroits] = useState<any>(null)
  const [prets, setPrets] = useState<any[]>([])
  const headers = { Authorization: `Bearer ${token}` }
  function charger() {
    axios.get('/api/public/pnb/droits', { headers }).then(r => setDroits(r.data)).catch(() => setDroits(null))
    axios.get('/api/public/pnb/prets', { headers }).then(r => setPrets(r.data)).catch(() => setPrets([]))
  }
  useEffect(charger, [token])
  async function rendre(p: any) {
    if (!(await demander(`Rendre « ${p.titre ?? 'ce livre'} » avant l'échéance ? Le fichier ne pourra plus être ouvert.`, 'Rendre'))) return
    try {
      await axios.post(`/api/public/pnb/prets/${p.id}/rendre`, {}, { headers })
      notifier('Livre numérique rendu : la licence est de nouveau disponible pour un autre lecteur.', 'succes')
      charger()
    } catch (e: any) { notifier(e?.response?.data?.detail ?? 'Retour impossible pour le moment.', 'erreur') }
  }
  if (!droits?.ouvert) return null
  return (
    <section className="mb-8" aria-labelledby="section-numerique">
      <h2 id="section-numerique" className="text-sm font-semibold text-gray-700 mb-3 flex items-center gap-2">
        <Download size={15} className="text-primary" aria-hidden />
        Mes livres numériques
        <span className="ml-auto text-xs text-gray-600">{droits.en_cours} sur {droits.quota_simultanes} en prêt</span>
      </h2>
      {!droits.autorise && droits.motif && <p className="text-sm text-amber-800 bg-amber-50 rounded-lg px-3 py-2 mb-2">{droits.motif}</p>}
      {prets.length === 0 ? (
        <p className="text-sm text-gray-600 py-4 text-center">Aucun livre numérique en prêt. Empruntez-en un depuis sa fiche au catalogue ; le prêt dure {droits.duree_jours} jours.</p>
      ) : (
        <ul className="space-y-2">
          {prets.map(p => (
            <li key={p.id} className="bg-white rounded-xl border border-gray-100 p-4 flex flex-wrap items-center gap-3">
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-gray-900">{p.titre ?? 'Livre numérique'}</p>
                <p className="text-xs text-gray-600">Jusqu'au {new Date(String(p.date_fin).replace(' ', 'T')).toLocaleDateString('fr-FR')}</p>
              </div>
              {p.lien && (
                <a href={p.lien} target="_blank" rel="noopener noreferrer" className="text-sm px-3 py-1.5 rounded-lg bg-primary text-white hover:bg-primary/90">Télécharger</a>
              )}
              <button type="button" onClick={() => rendre(p)} className="text-sm px-3 py-1.5 rounded-lg border border-gray-300 hover:bg-gray-50">Rendre</button>
            </li>
          ))}
        </ul>
      )}
      {droits.mode === 'demonstration' && <p className="text-xs text-gray-600 mt-2">Service de démonstration : les fichiers proposés sont fictifs.</p>}
    </section>
  )
}

function MesDemandesPeb({ token }: { token: string }) {
  const [actif, setActif] = useState(false)
  const [demandes, setDemandes] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  const headers = { Authorization: `Bearer ${token}` }

  useEffect(() => {
    axios.get('/api/public/params').then(r => setActif(r.data?.peb_portail_actif === '1')).catch(() => {})
    axios.get('/api/peb/portail/mes-demandes', { headers }).then(r => setDemandes(r.data)).catch(() => {}).finally(() => setLoading(false))
  }, [token])

  if (!actif) return null
  return (
    <section className="mb-8" aria-labelledby="section-peb">
      <h2 id="section-peb" className="text-sm font-semibold text-gray-700 mb-3 flex items-center gap-2">
        <ArrowLeftRight size={15} className="text-primary" aria-hidden />
        Mes demandes de prêt entre bibliothèques
        {demandes.length > 0 && (
          <span className="ml-auto text-xs bg-primary/10 text-primary px-2 py-0.5 rounded-full font-medium">{demandes.length}</span>
        )}
      </h2>
      {loading ? (
        <p className="text-sm text-gray-400 py-4 text-center">Chargement...</p>
      ) : demandes.length === 0 ? (
        <p className="text-sm text-gray-400 py-4 text-center">Aucune demande. Depuis la fiche d'un document indisponible, vous pouvez en demander le prêt auprès d'une autre bibliothèque.</p>
      ) : (
        <ul className="space-y-2">
          {demandes.map(d => (
            <li key={d.id} className="bg-white rounded-xl border border-gray-100 p-4 flex items-center gap-3">
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-gray-900 truncate">{d.titre_affiche}</p>
                {d.auteur_affiche && <p className="text-xs text-gray-500">{d.auteur_affiche}</p>}
                <p className="text-xs text-gray-400 mt-0.5">Demande du {new Date(d.date_demande).toLocaleDateString('fr-FR')}</p>
              </div>
              <span className="text-xs font-semibold px-2 py-0.5 rounded-full border bg-primary/5 text-primary border-primary/20 shrink-0">
                {PEB_STATUT_LABELS[d.statut] || d.statut}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

// ── Clique & Collecte : choix d'un créneau de retrait ────────────────────────
interface JourCreneaux { date: string; creneaux: { debut: string; fin: string }[] }

function CreneauRetrait({ token, resa, onChange }: {
  token: string
  resa: Reservation
  onChange: () => void
}) {
  const [open, setOpen] = useState(false)
  const [jours, setJours] = useState<JourCreneaux[]>([])
  const [jourActif, setJourActif] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const headers = { Authorization: `Bearer ${token}` }

  const dateLabel = (iso: string) =>
    new Date(iso + 'T00:00:00').toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' })

  async function charger() {
    setOpen(true); setLoading(true); setErr(null)
    try {
      const r = await fetch(`/api/public/mon-compte/reservations/${resa.id}/creneaux`, { headers })
      if (!r.ok) throw new Error()
      const data = await r.json()
      setJours(data.slots || [])
      setJourActif((data.slots && data.slots[0]?.date) || null)
    } catch {
      setErr("Créneaux indisponibles pour le moment.")
    } finally { setLoading(false) }
  }

  async function choisir(date: string, debut: string, fin: string) {
    setSaving(true); setErr(null)
    try {
      const r = await fetch(`/api/public/mon-compte/reservations/${resa.id}/creneau`, {
        method: 'POST', headers: { ...headers, 'Content-Type': 'application/json' },
        body: JSON.stringify({ date, debut, fin }),
      })
      if (!r.ok) throw new Error()
      setOpen(false); onChange()
    } catch {
      setErr("Impossible d'enregistrer ce créneau.")
    } finally { setSaving(false) }
  }

  const c = resa.creneau_retrait
  return (
    <div className="w-full mt-1">
      {c && c.debut ? (
        <div className="flex items-center flex-wrap gap-2 text-xs">
          <span className="inline-flex items-center gap-1 text-primary font-medium">
            <Calendar size={12} /> Retrait prévu le {dateLabel(c.date)} à {c.debut}
          </span>
          <button onClick={charger} className="text-gray-400 hover:text-primary underline">modifier</button>
        </div>
      ) : (
        <button onClick={charger}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-primary hover:underline">
          <Calendar size={12} /> Choisir un créneau de retrait
        </button>
      )}

      {open && (
        <div className="mt-2 border border-gray-200 rounded-xl p-3 bg-gray-50">
          {loading ? (
            <p className="text-xs text-gray-400">Chargement des créneaux…</p>
          ) : jours.length === 0 ? (
            <p className="text-xs text-gray-400">Aucun créneau disponible avant l'expiration de la mise à disposition.</p>
          ) : (
            <>
              <div className="flex flex-wrap gap-1.5 mb-2">
                {jours.map(j => (
                  <button key={j.date} onClick={() => setJourActif(j.date)}
                    className={`px-2 py-1 rounded-lg text-xs ${jourActif === j.date ? 'bg-primary text-white' : 'bg-white border border-gray-200 text-gray-600'}`}>
                    {dateLabel(j.date)}
                  </button>
                ))}
              </div>
              <div className="flex flex-wrap gap-1.5">
                {jours.find(j => j.date === jourActif)?.creneaux.map(cr => (
                  <button key={cr.debut} disabled={saving}
                    onClick={() => choisir(jourActif!, cr.debut, cr.fin)}
                    className="px-2.5 py-1 rounded-lg text-xs bg-white border border-gray-200 text-gray-700 hover:border-primary hover:text-primary disabled:opacity-50">
                    {cr.debut}
                  </button>
                ))}
              </div>
            </>
          )}
          {err && <p className="text-xs text-red-600 mt-2">{err}</p>}
          <button onClick={() => setOpen(false)} className="text-xs text-gray-400 hover:text-gray-600 mt-2">Fermer</button>
        </div>
      )}
    </div>
  )
}

function SuggestionAchatForm({ token }: { token: string }) {
  const headers = { Authorization: `Bearer ${token}` }
  const [titre, setTitre] = useState('')
  const [auteur, setAuteur] = useState('')
  const [isbn, setIsbn] = useState('')
  const [reserver, setReserver] = useState(false)
  const [reservationOuverte, setReservationOuverte] = useState(false)
  useEffect(() => { fetch('/api/public/mon-compte/canaux', { headers: { Authorization: `Bearer ${token}` } }).then(r => r.ok ? r.json() : {}).then((d: any) => setReservationOuverte(!!d.reservation_sur_suggestion)).catch(() => {}) }, [token])
  const [lien, setLien] = useState('')
  const [ouvert, setOuvert] = useState(true)
  const [items, setItems] = useState<any[]>([])
  const [loading, setLoading] = useState(false)
  const [msg, setMsg] = useState<{ type: 'ok' | 'err'; text: string } | null>(null)
  useEffect(() => { axios.get('/api/public/params').then(r => setOuvert(r.data?.suggestions_achat_actives !== '0')).catch(() => {}) }, [])
  const STATUTS: Record<string, { label: string; cls: string }> = {
    proposee: { label: "En cours d'examen", cls: 'bg-gray-100 text-gray-600' },
    acceptee: { label: 'Acceptée', cls: 'bg-green-50 text-green-700' },
    commandee: { label: 'Commandée', cls: 'bg-blue-50 text-blue-700' },
    recue: { label: 'Reçue', cls: 'bg-blue-50 text-blue-700' },
    rejetee: { label: 'Non retenue', cls: 'bg-orange-50 text-orange-600' },
  }
  function load() {
    axios.get('/api/public/mon-compte/suggestions-achat', { headers }).then(r => setItems(r.data)).catch(() => {})
  }
  useEffect(() => { load() }, [token])
  async function submit(e: React.FormEvent) {
    e.preventDefault()
    if (!titre.trim()) return
    setLoading(true); setMsg(null)
    try {
      await axios.post('/api/public/mon-compte/suggestion-achat', { titre, auteur, isbn, lien_externe: lien, reserver }, { headers })
      setMsg({ type: 'ok', text: 'Votre suggestion a été transmise. Un accusé de réception vous a été envoyé par courriel.' })
      setTitre(''); setAuteur(''); setIsbn(''); setLien(''); load()
    } catch (e: any) {
      setMsg({ type: 'err', text: e?.response?.data?.detail || "Échec de l'envoi." })
    } finally { setLoading(false) }
  }
  if (!ouvert) return null
  return (
    <section className="mb-8 bg-white rounded-2xl border border-gray-100 p-5" aria-labelledby="section-suggestion-achat">
      <h2 id="section-suggestion-achat" className="text-base font-semibold text-gray-900 flex items-center gap-2 mb-1">
        <Plus size={16} className="text-primary" /> Suggérer un achat
      </h2>
      <p className="text-xs text-gray-400 mb-3">Proposez à la bibliothèque l'acquisition d'un document. Vous serez informé(e) de la suite donnée.</p>
      <form onSubmit={submit} className="space-y-2">
        <input value={titre} onChange={e => setTitre(e.target.value)} required placeholder="Titre *"
          className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:ring-primary/30" />
        <div className="flex gap-2">
          <input value={auteur} onChange={e => setAuteur(e.target.value)} placeholder="Auteur"
            className="flex-1 min-w-0 text-sm border border-gray-200 rounded-lg px-3 py-2" />
          <input value={isbn} onChange={e => setIsbn(e.target.value)} placeholder="ISBN"
            className="w-28 sm:w-36 min-w-0 text-sm border border-gray-200 rounded-lg px-3 py-2" />
        </div>
        <input type="url" value={lien} onChange={e => setLien(e.target.value)} placeholder="Lien vers le document (https://…)"
          aria-label="Lien vers le document" className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2" />
        {reservationOuverte && <label className="flex items-center gap-2 text-sm text-gray-700" data-testid="reserver-suggestion"><input type="checkbox" checked={reserver} onChange={e => setReserver(e.target.checked)} />Réserver ce document s'il est acheté</label>}
        <button disabled={loading || !titre.trim()}
          className="px-4 py-2 rounded-lg bg-primary text-white text-sm font-medium disabled:opacity-40">
          {loading ? 'Envoi…' : 'Envoyer la suggestion'}
        </button>
      </form>
      {msg && <p className={`text-sm mt-2 ${msg.type === 'ok' ? 'text-green-600' : 'text-orange-600'}`}>{msg.text}</p>}
      {items.length > 0 && (
        <ul className="mt-4 divide-y divide-gray-50">
          {items.map(s => {
            const st = STATUTS[s.statut] || STATUTS.proposee
            return (
              <li key={s.id} className="py-2 flex items-center justify-between gap-3">
                <span className="text-sm text-gray-700 truncate">{s.titre}{s.auteur ? ` : ${s.auteur}` : ''}</span>
                <span className={`text-xs px-2 py-0.5 rounded-full shrink-0 ${st.cls}`}>{st.label}</span>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}

function CoordonneesForm({ token }: { token: string }) {
  const headers = { Authorization: `Bearer ${token}` }
  const [data, setData] = useState<any>(null)
  const [edit, setEdit] = useState(false)
  const [form, setForm] = useState({ email: '', telephone: '', adresse: '', code_postal: '', ville: '' })
  const [msg, setMsg] = useState<{ type: 'ok' | 'err'; text: string } | null>(null)
  const [loading, setLoading] = useState(false)
  const [banSug, setBanSug] = useState<any[]>([])
  // La normalisation de l'adresse passe par le serveur de la bibliothèque.
  // Auparavant, chaque frappe partait du navigateur du lecteur vers le service
  // extérieur, qui apprenait ainsi son adresse et son adresse réseau.
  function onAdresse(v: string) {
    setForm(f => ({ ...f, adresse: v }))
    if (v.length < 4) { setBanSug([]); return }
    axios.get('/api/public/adresses/completer', { params: { q: v, limit: 5 }, headers })
      .then(r => setBanSug(r.data || [])).catch(() => setBanSug([]))
  }
  function pickBan(prop: { label: string; adresse: string; code_postal: string; ville: string }) {
    setForm(f => ({
      ...f,
      adresse: prop.adresse || prop.label,
      code_postal: prop.code_postal || f.code_postal,
      ville: prop.ville || f.ville,
    }))
    setBanSug([])
  }
  function load() {
    axios.get('/api/public/mon-compte/coordonnees', { headers }).then(r => {
      setData(r.data)
      setForm({ email: r.data.email || '', telephone: r.data.telephone || '', adresse: r.data.adresse || '', code_postal: r.data.code_postal || '', ville: r.data.ville || '' })
    }).catch(() => {})
  }
  useEffect(() => { load() }, [token])
  async function save(e: React.FormEvent) {
    e.preventDefault(); setLoading(true); setMsg(null)
    try {
      await axios.put('/api/public/mon-compte/coordonnees', form, { headers })
      setMsg({ type: 'ok', text: 'Vos coordonnées ont été mises à jour.' }); setEdit(false); load()
    } catch (e: any) {
      setMsg({ type: 'err', text: e?.response?.data?.detail || 'Échec de la mise à jour.' })
    } finally { setLoading(false) }
  }
  if (!data) return null
  return (
    <section className="mb-8 bg-white rounded-2xl border border-gray-100 p-5" aria-labelledby="sec-coord">
      <div className="flex items-center justify-between mb-2">
        <h2 id="sec-coord" className="text-base font-semibold text-gray-900 flex items-center gap-2"><User size={16} className="text-primary" /> Mes coordonnées</h2>
        {data.modifiable && !edit && <button onClick={() => setEdit(true)} className="text-sm text-primary hover:underline">Modifier</button>}
      </div>
      {!edit ? (
        <div className="text-sm text-gray-700 space-y-0.5">
          <p>{data.email || <span className="text-gray-400">Aucun e-mail</span>}</p>
          <p>{data.telephone || <span className="text-gray-400">Aucun téléphone</span>}</p>
          <p>{[data.adresse, [data.code_postal, data.ville].filter(Boolean).join(' ')].filter(Boolean).join(', ') || <span className="text-gray-400">Aucune adresse</span>}</p>
          {!data.modifiable && <p className="text-xs text-gray-400 mt-2">La modification en ligne n'est pas activée. Contactez votre bibliothèque pour toute mise à jour.</p>}
        </div>
      ) : (
        <form onSubmit={save} className="space-y-2">
          <input value={form.email} onChange={e => setForm(f => ({ ...f, email: e.target.value }))} type="email" placeholder="E-mail" className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2" />
          <input value={form.telephone} onChange={e => setForm(f => ({ ...f, telephone: e.target.value }))} placeholder="Téléphone" className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2" />
          <div className="relative">
            <input value={form.adresse} onChange={e => onAdresse(e.target.value)} placeholder="Adresse" autoComplete="off" className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2" />
            {banSug.length > 0 && (
              <ul className="absolute z-10 left-0 right-0 mt-1 bg-white border border-gray-200 rounded-lg shadow-lg max-h-48 overflow-auto">
                {banSug.map((a: any, i: number) => (
                  <li key={i}><button type="button" onClick={() => pickBan(a)} className="w-full text-left px-3 py-1.5 text-sm hover:bg-gray-50">{a.label}</button></li>
                ))}
              </ul>
            )}
          </div>
          <div className="flex gap-2">
            <input value={form.code_postal} onChange={e => setForm(f => ({ ...f, code_postal: e.target.value }))} placeholder="Code postal" className="w-32 text-sm border border-gray-200 rounded-lg px-3 py-2" />
            <input value={form.ville} onChange={e => setForm(f => ({ ...f, ville: e.target.value }))} placeholder="Ville" className="flex-1 text-sm border border-gray-200 rounded-lg px-3 py-2" />
          </div>
          <div className="flex gap-2">
            <button disabled={loading} className="px-4 py-2 rounded-lg bg-primary text-white text-sm font-medium disabled:opacity-40">{loading ? '…' : 'Enregistrer'}</button>
            <button type="button" onClick={() => { setEdit(false); load() }} className="px-4 py-2 rounded-lg border border-gray-200 text-sm">Annuler</button>
          </div>
        </form>
      )}
      {msg && <p className={`text-sm mt-2 ${msg.type === 'ok' ? 'text-green-600' : 'text-orange-600'}`}>{msg.text}</p>}
    </section>
  )
}

function Reinscription({ token }: { token: string }) {
  const headers = { Authorization: `Bearer ${token}` }
  const [data, setData] = useState<any>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  function load() { axios.get('/api/public/mon-compte/reinscription', { headers }).then(r => setData(r.data)).catch(() => {}) }
  useEffect(() => { load() }, [token])
  async function demander() {
    setLoading(true); setMsg(null)
    try {
      await axios.post('/api/public/mon-compte/reinscription', {}, { headers })
      setMsg('Votre demande de réinscription a été transmise à la bibliothèque.'); load()
    } catch (e: any) { setMsg(e?.response?.data?.detail || 'Échec de la demande.') } finally { setLoading(false) }
  }
  if (!data || !data.active) return null
  return (
    <section className="mb-8 bg-white rounded-2xl border border-gray-100 p-5" aria-labelledby="sec-reinsc">
      <h2 id="sec-reinsc" className="text-base font-semibold text-gray-900 flex items-center gap-2 mb-1"><RefreshCw size={16} className="text-primary" /> Réinscription</h2>
      <p className="text-sm text-gray-600">Votre abonnement expire le <strong>{dateFr(data.date_expiration)}</strong>.</p>
      {data.demande_en_cours ? (
        <p className="text-sm text-amber-600 mt-2">Une demande de réinscription est en cours d'examen.</p>
      ) : (
        <button onClick={demander} disabled={loading} className="mt-3 px-4 py-2 rounded-lg bg-primary text-white text-sm font-medium disabled:opacity-40">
          {loading ? '\u2026' : 'Demander ma réinscription'}
        </button>
      )}
      {msg && <p className="text-sm text-green-600 mt-2">{msg}</p>}
    </section>
  )
}

function ActionsPrets({ token, onChange }: { token: string; onChange: () => void }) {
  const headers = { Authorization: `Bearer ${token}` }
  const [resultats, setResultats] = useState<any[] | null>(null)
  const [occupe, setOccupe] = useState(false)
  async function groupe() {
    setOccupe(true)
    try {
      const r = await axios.post('/api/public/mon-compte/prets/prolonger-groupe', { famille: true }, { headers })
      setResultats(r.data.resultats)
      onChange()
    } catch (e: any) { notifier(e?.response?.data?.detail || 'La prolongation a échoué.', 'erreur') } finally { setOccupe(false) }
  }
  async function pdf() {
    try {
      const r = await axios.get('/api/public/mon-compte/prets.pdf', { headers, responseType: 'blob' })
      const u = URL.createObjectURL(r.data)
      const a = document.createElement('a'); a.href = u; a.download = 'mes_prets.pdf'; a.click()
      URL.revokeObjectURL(u)
    } catch { notifier("L'export a échoué.", 'erreur') }
  }
  async function courriel() {
    try {
      await axios.post('/api/public/mon-compte/prets/envoyer', {}, { headers })
      notifier("La liste a été envoyée à l'adresse de votre compte.", 'succes')
    } catch (e: any) { notifier(e?.response?.data?.detail || "L'envoi a échoué.", 'erreur') }
  }
  const bouton = 'inline-flex items-center gap-1.5 text-xs font-medium text-primary border border-primary/30 px-3 py-1.5 rounded-lg hover:bg-primary/5 disabled:opacity-50'
  return (
    <div className="mb-3">
      <div className="flex flex-wrap gap-2">
        <button onClick={groupe} disabled={occupe} className={bouton}><RefreshCw size={11} className={occupe ? 'animate-spin' : ''} aria-hidden /> Tout prolonger, famille comprise</button>
        <button onClick={pdf} className={bouton}><Download size={11} aria-hidden /> Exporter en PDF</button>
        <button onClick={courriel} className={bouton}><Rss size={11} aria-hidden /> Recevoir par courriel</button>
      </div>
      {resultats && (
        <ul className="mt-2 space-y-1 text-xs" aria-live="polite">
          {resultats.length === 0 && <li className="text-gray-500">Aucun prêt à prolonger.</li>}
          {resultats.map(r => (
            <li key={r.pret_id} className={r.ok ? 'text-green-700' : 'text-orange-700'}>
              {r.titre}{r.emprunteur ? ` (${r.emprunteur})` : ''} : {r.ok ? `prolongé jusqu'au ${dateFr(r.nouvelle_date)}` : r.motif}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function HistoriquePrets({ token }: { token: string }) {
  const headers = { Authorization: `Bearer ${token}` }
  const [ouvert, setOuvert] = useState(false)
  const [page, setPage] = useState(1)
  const [data, setData] = useState<any>(null)
  useEffect(() => {
    if (ouvert) axios.get('/api/public/mon-compte/historique', { headers, params: { page, limit: 20 } }).then(r => setData(r.data)).catch(() => setData({ prets: [], total: 0, ferme: true }))
  }, [ouvert, page, token])
  return (
    <section className="mb-8 bg-white rounded-2xl border border-gray-100 p-5" aria-labelledby="sec-historique">
      <button onClick={() => setOuvert(o => !o)} aria-expanded={ouvert} className="w-full flex items-center justify-between text-left">
        <h2 id="sec-historique" className="text-base font-semibold text-gray-900 flex items-center gap-2"><Clock size={16} className="text-primary" aria-hidden /> Historique de mes prêts</h2>
        {ouvert ? <ChevronDown size={16} className="text-gray-500" aria-hidden /> : <ChevronRight size={16} className="text-gray-500" aria-hidden />}
      </button>
      {ouvert && data && (
        data.ferme ? <p className="text-sm text-gray-500 mt-3">La bibliothèque ne propose pas cet historique.</p> : (
          <>
            <p className="text-xs text-gray-500 mt-2 mb-3">
              {data.conservation_longue
                ? 'Vous avez choisi de conserver votre historique.'
                : `Sans votre accord, la bibliothèque ne garde le lien entre un prêt rendu et votre compte que ${data.retention_mois} mois.`}
            </p>
            {data.prets.length === 0 ? <p className="text-sm text-gray-500">Aucun prêt rendu à afficher.</p> : (
              <ul className="divide-y divide-gray-50">
                {data.prets.map((p: any) => (
                  <li key={p.id} className="py-2 flex justify-between gap-3 text-sm">
                    <Link to={`/catalogue/${p.notice_id}`} className="text-gray-800 hover:text-primary truncate">{p.titre}</Link>
                    <span className="text-xs text-gray-500 shrink-0">rendu le {dateFr(p.date_retour_effective)}</span>
                  </li>
                ))}
              </ul>
            )}
            {data.total > 20 && (
              <nav className="flex items-center justify-center gap-3 mt-3 text-sm" aria-label="Pages de l'historique">
                <button disabled={page <= 1} onClick={() => setPage(n => n - 1)} className="px-2 py-1 disabled:opacity-40" aria-label="Page précédente">←</button>
                <span>{page} / {Math.ceil(data.total / 20)}</span>
                <button disabled={page * 20 >= data.total} onClick={() => setPage(n => n + 1)} className="px-2 py-1 disabled:opacity-40" aria-label="Page suivante">→</button>
              </nav>
            )}
          </>
        )
      )}
    </section>
  )
}

function CentresInteret({ token }: { token: string }) {
  const headers = { Authorization: `Bearer ${token}` }
  const [centres, setCentres] = useState<{ id: number; libelle: string }[]>([])
  const [choisis, setChoisis] = useState<number[]>([])
  const [lettre, setLettre] = useState(false)
  const [lettreOuverte, setLettreOuverte] = useState(true)
  const [pourMoi, setPourMoi] = useState<any[]>([])
  const charger = () => axios.get('/api/public/mon-compte/pour-moi', { headers }).then(r => setPourMoi(r.data)).catch(() => {})
  useEffect(() => {
    axios.get('/api/public/centres-interet').then(r => setCentres(r.data)).catch(() => {})
    axios.get('/api/public/mon-compte/preferences', { headers }).then(r => { setChoisis(r.data.centres); setLettre(r.data.lettre_information) }).catch(() => {})
    axios.get('/api/public/params').then(r => setLettreOuverte(r.data?.lettre_information_active !== '0')).catch(() => {})
    charger()
  }, [token])
  async function basculer(id: number) {
    const suite = choisis.includes(id) ? choisis.filter(c => c !== id) : [...choisis, id]
    setChoisis(suite)
    await axios.put('/api/public/mon-compte/preferences', { centres: suite }, { headers })
    charger()
  }
  async function basculerLettre(v: boolean) {
    setLettre(v)
    await axios.put('/api/public/mon-compte/preferences', { lettre_information: v }, { headers })
  }
  if (centres.length === 0 && !lettreOuverte) return null
  return (
    <section className="mb-8 bg-white rounded-2xl border border-gray-100 p-5" aria-labelledby="sec-centres">
      <h2 id="sec-centres" className="text-base font-semibold text-gray-900 flex items-center gap-2 mb-1"><List size={16} className="text-primary" aria-hidden /> Mes centres d'intérêt</h2>
      <p className="text-xs text-gray-500 mb-3">Ces choix orientent les contenus proposés sur l'accueil et les lettres d'information que vous recevez.</p>
      <div className="flex flex-wrap gap-3">
        {centres.map(c => (
          <label key={c.id} className="flex items-center gap-1.5 text-sm text-gray-700">
            <input type="checkbox" checked={choisis.includes(c.id)} onChange={() => basculer(c.id)} /> {c.libelle}
          </label>
        ))}
      </div>
      {lettreOuverte && (
        <label className="flex items-center gap-1.5 text-sm text-gray-700 mt-3">
          <input type="checkbox" checked={lettre} onChange={e => basculerLettre(e.target.checked)} /> Recevoir la lettre d'information
        </label>
      )}
      {pourMoi.map(s => (s.articles.length + s.documents.length > 0) && (
        <div key={s.centre} className="mt-4">
          <h3 className="text-sm font-semibold text-gray-700">{s.centre}</h3>
          <ul className="mt-1 space-y-1 text-sm">
            {s.articles.map((a: any) => <li key={a.slug}><Link to={`/actualites/${a.slug}`} className="text-primary hover:underline">{a.titre}</Link></li>)}
            {s.documents.map((d: any) => <li key={d.id}><Link to={`/catalogue/${d.id}`} className="text-gray-800 hover:text-primary">{d.titre}</Link></li>)}
          </ul>
        </div>
      ))}
    </section>
  )
}

function MaFamille({ token }: { token: string }) {
  const headers = { Authorization: `Bearer ${token}` }
  const [membres, setMembres] = useState<any[]>([])
  const [open, setOpen] = useState<number | null>(null)
  const [prets, setPrets] = useState<Record<number, any[]>>({})
  useEffect(() => {
    axios.get('/api/public/mon-compte/famille', { headers }).then(r => setMembres(r.data)).catch(() => {})
  }, [token])
  function toggle(id: number) {
    if (open === id) { setOpen(null); return }
    setOpen(id)
    if (!prets[id]) axios.get(`/api/public/mon-compte/famille/${id}/prets`, { headers })
      .then(r => setPrets(p => ({ ...p, [id]: r.data }))).catch(() => {})
  }
  if (membres.length === 0) return null
  return (
    <section className="mb-8 bg-white rounded-2xl border border-gray-100 p-5" aria-labelledby="sec-famille">
      <h2 id="sec-famille" className="text-base font-semibold text-gray-900 flex items-center gap-2 mb-1"><User size={16} className="text-primary" /> Ma famille</h2>
      <p className="text-xs text-gray-400 mb-3">Comptes rattachés au vôtre. Cliquez sur un compte pour voir ses prêts en cours.</p>
      <ul className="divide-y divide-gray-50">
        {membres.map(m => (
          <li key={m.id}>
            <button onClick={() => toggle(m.id)} className="w-full flex items-center justify-between py-2 text-left gap-3">
              <span className="text-sm font-medium text-gray-800">{m.prenom} {m.nom}</span>
              <span className="flex items-center gap-2 text-xs shrink-0">
                <span className="text-gray-500">{m.nb_prets} prêt(s), {m.nb_reservations} résa</span>
                {m.prochain_retour && <span className={m.en_retard ? 'text-red-600 font-medium' : 'text-gray-400'}>retour {dateFr(m.prochain_retour)}</span>}
                {open === m.id ? <ChevronDown size={14} className="text-gray-400" /> : <ChevronRight size={14} className="text-gray-400" />}
              </span>
            </button>
            {open === m.id && (
              <div className="pb-3 pl-1">
                {(prets[m.id] || []).length === 0 ? (
                  <p className="text-xs text-gray-400">Aucun prêt en cours.</p>
                ) : (
                  <ul className="space-y-1">
                    {(prets[m.id] || []).map(pr => (
                      <li key={pr.id} className="text-sm text-gray-600 flex justify-between gap-3">
                        <span className="truncate">{pr.titre}</span>
                        <span className={pr.retard_jours > 0 ? 'text-red-600 shrink-0' : 'text-gray-400 shrink-0'}>{dateFr(pr.date_retour_prevue)}{pr.retard_jours > 0 ? ` (+${pr.retard_jours} j)` : ''}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}

function Recommandations({ token }: { token: string }) {
  const headers = { Authorization: `Bearer ${token}` }
  const [items, setItems] = useState<any[]>([])
  useEffect(() => {
    axios.get('/api/public/mon-compte/recommandations', { headers }).then(r => setItems(r.data)).catch(() => {})
  }, [token])
  if (items.length === 0) return null
  return (
    <section className="mb-8 bg-white rounded-2xl border border-gray-100 p-5" aria-labelledby="sec-reco">
      <h2 id="sec-reco" className="text-base font-semibold text-gray-900 flex items-center gap-2 mb-1"><BookOpen size={16} className="text-primary" /> Pour vous</h2>
      <p className="text-xs text-gray-400 mb-3">À partir des ouvrages que vous avez empruntés et de ce que d'autres lecteurs ont apprécié.</p>
      <ul className="divide-y divide-gray-50">
        {items.map((r: any) => (
          <li key={r.notice_id}>
            <Link to={`/catalogue/${r.notice_id}`} className="flex items-center justify-between py-2 group gap-3">
              <span className="text-sm text-gray-800 group-hover:text-primary truncate">{r.titre}{r.auteur ? <span className="text-gray-400"> : {r.auteur}</span> : null}</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}

export default function PublicMonCompte() {
  const { patron, token, logout } = usePatronAuth()
  const [prets, setPrets] = useState<Pret[]>([])
  const [reservations, setReservations] = useState<Reservation[]>([])
  const [loading, setLoading] = useState(true)
  const [renewing, setRenewing] = useState<number | null>(null)
  const [renewMsg, setRenewMsg] = useState<Record<number, string>>({})

  if (!patron || !token) return <Navigate to="/mon-compte/login" replace />

  const headers = { Authorization: `Bearer ${token}` }
  const [ccActif, setCcActif] = useState(false)

  const refetchReservations = () =>
    fetch('/api/public/mon-compte/reservations', { headers }).then(r => r.json()).then(setReservations)

  useEffect(() => {
    Promise.all([
      fetch('/api/public/mon-compte/prets', { headers }).then(r => r.json()),
      fetch('/api/public/mon-compte/reservations', { headers }).then(r => r.json()),
      fetch('/api/public/params').then(r => r.json()).catch(() => ({})),
    ]).then(([p, r, params]) => {
      setPrets(p)
      setReservations(r)
      setCcActif(params?.cc_creneau_actif === '1')
    }).finally(() => setLoading(false))
  }, [token])

  const renouveler = async (pretId: number) => {
    setRenewing(pretId)
    try {
      const r = await fetch(`/api/public/mon-compte/prets/${pretId}/renouveler`, {
        method: 'POST', headers,
      })
      const data = await r.json()
      if (r.ok) {
        setRenewMsg(m => ({ ...m, [pretId]: `Prolongé jusqu'au ${new Date(data.nouvelle_date_retour).toLocaleDateString('fr-FR')}` }))
        setPrets(prev => prev.map(p =>
          p.id === pretId ? { ...p, date_retour_prevue: data.nouvelle_date_retour, retard_jours: 0 } : p
        ))
      } else {
        setRenewMsg(m => ({ ...m, [pretId]: data.detail ?? 'Erreur' }))
      }
    } finally {
      setRenewing(null)
    }
  }

  const fmt = dateFr

  return (
    <div className="max-w-2xl mx-auto px-4 py-8">
      <AvisLecteur token={token} />
      <div className="flex items-center justify-between mb-8">
        <div>
          <h1 className="text-xl font-bold text-gray-900">
            Bonjour, {patron.prenom}
          </h1>
          <p className="text-sm text-gray-500 mt-0.5">Carte n° {patron.numero}</p>
        </div>
        <button onClick={logout}
          className="text-sm text-gray-400 hover:text-gray-700 transition-colors">
          Déconnexion
        </button>
      </div>

      {loading && (
        <div className="text-center py-12 text-gray-400 text-sm" role="status">Chargement…</div>
      )}

      {!loading && (
        <>
          {/* Prêts en cours */}
          <section className="mb-8" aria-labelledby="section-prets">
            <h2 id="section-prets" className="text-sm font-semibold text-gray-700 mb-3 flex items-center gap-2">
              <BookOpen size={15} className="text-primary" aria-hidden />
              Prêts en cours
              {prets.length > 0 && (
                <span className="ml-auto text-xs bg-primary/10 text-primary px-2 py-0.5 rounded-full font-medium">
                  {prets.length}
                </span>
              )}
            </h2>

            <ActionsPrets token={token} onChange={() => fetch('/api/public/mon-compte/prets', { headers }).then(r => r.json()).then(setPrets)} />
            {prets.length === 0 ? (
              <p className="text-sm text-gray-400 py-4 text-center">Aucun prêt en cours</p>
            ) : (
              <ul className="space-y-2">
                {prets.map(p => (
                  <li key={p.id} className="bg-white rounded-xl border border-gray-100 p-4">
                    <div className="flex items-start gap-3">
                      <div className="flex-1 min-w-0">
                        <Link to={`/catalogue/${p.notice_id}`}
                          className="font-medium text-sm text-gray-900 hover:text-primary transition-colors line-clamp-1">
                          {p.titre}
                        </Link>
                        {p.site_nom && (
                          <p className="text-xs text-gray-400 mt-0.5">{p.site_nom}{p.cote && ` : ${p.cote}`}</p>
                        )}
                        <div className="flex items-center gap-2 mt-2">
                          {p.retard_jours > 0 ? (
                            <span className="inline-flex items-center gap-1 text-xs font-medium text-red-700 bg-red-50 px-2 py-0.5 rounded-full">
                              <AlertTriangle size={10} aria-hidden />
                              Retard de {p.retard_jours} jour{p.retard_jours > 1 ? 's' : ''}
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1 text-xs text-gray-500">
                              <Clock size={11} aria-hidden />
                              Retour le {fmt(p.date_retour_prevue)}
                            </span>
                          )}
                        </div>
                        {renewMsg[p.id] && (
                          <p className="text-xs text-green-700 mt-1">{renewMsg[p.id]}</p>
                        )}
                      </div>
                      <button
                        onClick={() => renouveler(p.id)}
                        disabled={renewing === p.id}
                        className="shrink-0 flex items-center gap-1.5 text-xs font-medium text-primary border border-primary/30 px-3 py-1.5 rounded-lg hover:bg-primary/5 disabled:opacity-50 transition-colors focus:outline-none focus:ring-2 focus:ring-primary/30"
                        aria-label={`Prolonger : ${p.titre}`}
                      >
                        <RefreshCw size={11} className={renewing === p.id ? 'animate-spin' : ''} aria-hidden />
                        Prolonger
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>

          {/* Réservations */}
          <section aria-labelledby="section-reservations">
            <h2 id="section-reservations" className="text-sm font-semibold text-gray-700 mb-3 flex items-center gap-2">
              <Calendar size={15} className="text-primary" aria-hidden />
              Réservations
              {reservations.length > 0 && (
                <span className="ml-auto text-xs bg-primary/10 text-primary px-2 py-0.5 rounded-full font-medium">
                  {reservations.length}
                </span>
              )}
            </h2>

            {reservations.length === 0 ? (
              <p className="text-sm text-gray-400 py-4 text-center">Aucune réservation en cours</p>
            ) : (
              <ul className="space-y-2">
                {reservations.map(r => (
                  <li key={r.id} className="bg-white rounded-xl border border-gray-100 p-4">
                    <Link to={`/catalogue/${r.notice_id}`}
                      className="font-medium text-sm text-gray-900 hover:text-primary transition-colors block">
                      {r.titre}
                    </Link>
                    <div className="flex flex-wrap items-center gap-2 mt-1.5">
                      {r.statut === 'disponible' ? (
                        <span className="inline-flex items-center gap-1 text-xs font-medium text-green-700 bg-green-50 px-2 py-0.5 rounded-full">
                          <Check size={10} aria-hidden /> Disponible à retirer
                          {r.date_expiration && ` jusqu'au ${fmt(r.date_expiration)}`}
                        </span>
                      ) : false}
                      {r.statut === 'disponible' && ccActif && (
                        <CreneauRetrait token={token} resa={r} onChange={refetchReservations} />
                      )}
                      {r.statut !== 'disponible' && (
                        <div className="flex flex-col gap-1 text-xs text-gray-500">
                          <span>
                            En attente : réservé le {fmt(r.date_reservation)}
                            {r.position_queue && r.position_queue > 1 && (
                              <span className="ml-1 text-gray-400">
                                · position {r.position_queue} dans la file
                              </span>
                            )}
                          </span>
                          {r.delai && r.delai.n_samples > 0 && (
                            <DelaiBadge delai={r.delai} />
                          )}
                        </div>
                      )}
                      <AnnulerReservation token={token} id={r.id} surFin={refetchReservations} />
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>


          <HistoriquePrets token={token} />

          {/* Mon solde */}
          <MonSolde token={token} />

          {/* Postes Internet : réservation, impression, ressources */}
          <EpnLecteur token={token} />

          {/* Mes listes */}
          <MesListes token={token} />

          {/* Suggérer un achat */}
          <SuggestionAchatForm token={token} />

          {/* Mes coordonnées */}
          <CoordonneesForm token={token} />

          {/* Réinscription */}
          <Reinscription token={token} />

          {/* Ma famille */}
          <MaFamille token={token} />

          {/* Recommandations */}
          <Recommandations token={token} />

          {/* Suggestions de lecture */}
          <PreferencesLecteur token={token} />
          <OptSuggestions token={token} />
          <MesSuggestions token={token} />

          <CentresInteret token={token} />

          {/* Mes alertes */}
          <MesAlertes token={token} />

          <NotificationsLecteur token={token} />
          <ModulesLecteur token={token} />

          <MesLivresNumeriques token={token} />
          <MesDemandesPeb token={token} />

          {/* Changer le mot de passe */}
          <section aria-label="Changer mon mot de passe" className="bg-white rounded-2xl border border-gray-100 p-6">
            <h2 className="text-base font-semibold text-gray-900 mb-4 flex items-center gap-2">
              <KeyRound size={16} className="text-primary" />
              Changer mon mot de passe
            </h2>
            <ChangePinForm token={token} />
          </section>
        </>
      )}
    </div>
  )
}
