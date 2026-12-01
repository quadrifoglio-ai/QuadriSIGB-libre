import { FormEvent, useCallback, useEffect, useRef, useState } from 'react'
import { AlertTriangle, BookOpen, Calendar, FileSpreadsheet, FileText, Globe, KeyRound, LogOut, Monitor, Presentation, Settings } from 'lucide-react'
import EpnLecteur from '../components/EpnLecteur'

// Écran du poste public, ouvert par Chromium au démarrage de l'image, ou par Edge sur un poste Windows.
// Le service local du poste (127.0.0.1:9876) garde le secret du poste et lance les applications ;
// sous Windows, il relaie aussi les appels au SIGB et le secret ne lui sort jamais.
// Sur un poste sans cette image, le navigateur garde le secret : l'écran sert alors à la
// navigation et à l'impression, sans bureautique. Dans les deux cas, le secret arrive à
// l'enrôlement, contre le code affiché à l'administrateur.

const SERVICE_LOCAL = 'http://127.0.0.1:9876'
const REGLAGE = 'kiosk_poste_reglage'
const SESSION = 'kiosk_poste_session'
const JETON_PORTAIL = 'sigb_patron_token'

// relais : le service local du poste Windows garde le secret et relaie les appels au SIGB ; l'écran
// ne voit jamais le secret. Sinon (image Linux, navigateur seul), l'écran porte le secret lui-même.
interface Reglage { cle: string; relais?: boolean }
interface EtatPoste {
  poste_id: number; nom: string; site_nom: string | null; emplacement: string | null; statut: string
  mode_acces: string; profil_libelle: string | null; sans_identification: boolean; occupe: boolean
  attente_code: boolean; prochaine_reservation: { debut: string; fin: string } | null
  reservation_active: boolean
}
interface SessionOuverte {
  id: number; jeton: string; secondes_restantes: number; jeton_lecteur: string
  usager?: { prenom: string; nom: string; numero: string }
}

function lireStockage<T>(zone: Storage, cle: string): T | null {
  try {
    const brut = zone.getItem(cle)
    return brut ? JSON.parse(brut) as T : null
  } catch {
    return null
  }
}

function formatTemps(secondes: number) {
  const s = Math.max(0, secondes)
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const reste = String(s % 60).padStart(2, '0')
  return h ? `${h} h ${String(m).padStart(2, '0')}` : `${m}:${reste}`
}

async function appeler(adresse: string, options: RequestInit = {}) {
  const reponse = await fetch(adresse, options)
  const corps = await reponse.json().catch(() => ({}))
  if (!reponse.ok) throw new Error(typeof corps.detail === 'string' ? corps.detail : 'Le serveur a refusé la demande.')
  return corps
}

// Appel d'une route du poste au SIGB : par le relais du service local, qui ajoute le secret, ou
// directement avec le secret quand l'écran le porte.
function appelerPoste(reglage: Reglage, chemin: string, options: RequestInit = {}) {
  if (reglage.relais) return appeler(`${SERVICE_LOCAL}/sigb${chemin}`, options)
  return appeler(chemin, { ...options, headers: { ...(options.headers as Record<string, string> | undefined), 'X-Kiosk-Cle': reglage.cle } })
}

function Anneau({ reste, total }: { reste: number; total: number }) {
  const rayon = 54
  const tour = 2 * Math.PI * rayon
  const part = total > 0 ? Math.max(0, Math.min(1, reste / total)) : 0
  const couleur = reste > 300 ? '#16a34a' : reste > 60 ? '#d97706' : '#dc2626'
  return (
    <div className="relative w-36 h-36" role="timer" aria-label={`Temps restant : ${formatTemps(reste)}`}>
      <svg viewBox="0 0 120 120" className="w-36 h-36 -rotate-90" aria-hidden>
        <circle cx="60" cy="60" r={rayon} fill="none" stroke="#e5e7eb" strokeWidth="9" />
        <circle cx="60" cy="60" r={rayon} fill="none" stroke={couleur} strokeWidth="9" strokeLinecap="round"
          strokeDasharray={tour} strokeDashoffset={tour * (1 - part)} />
      </svg>
      <span className="absolute inset-0 flex items-center justify-center text-2xl font-bold tabular-nums text-gray-900">
        {formatTemps(reste)}
      </span>
    </div>
  )
}

export default function PostePublic() {
  const [reglage, setReglage] = useState<Reglage | null>(null)
  const [serviceLocal, setServiceLocal] = useState(false)
  const [relaisLocal, setRelaisLocal] = useState(false)
  const [preparation, setPreparation] = useState(true)
  const [etat, setEtat] = useState<EtatPoste | null>(null)
  const [erreurPoste, setErreurPoste] = useState<string | null>(null)
  const [session, setSession] = useState<SessionOuverte | null>(() => lireStockage<SessionOuverte>(sessionStorage, SESSION))
  const [lecteurSansSession, setLecteurSansSession] = useState<string | null>(null)
  const [enrolement, setEnrolement] = useState(false)
  const [secretEphemere, setSecretEphemere] = useState(false)

  useEffect(() => {
    let annule = false
    fetch(`${SERVICE_LOCAL}/etat`).then(r => (r.ok ? r.json() : null)).catch(() => null).then(etatService => {
      if (etatService?.relais) return etatService
      // Image Linux : le service local rend le secret à l'écran.
      return fetch(`${SERVICE_LOCAL}/config`).then(r => (r.ok ? r.json() : Promise.reject(new Error())))
    }).then(conf => {
      if (annule) return
      setServiceLocal(true)
      setRelaisLocal(Boolean(conf.relais))
      if (conf.relais) setReglage(conf.inscrit ? { cle: '', relais: true } : null)
      else setReglage(conf.cle ? { cle: conf.cle } : null)
    }).catch(() => {
      if (!annule) setReglage(lireStockage<Reglage>(localStorage, REGLAGE))
    }).finally(() => { if (!annule) setPreparation(false) })
    return () => { annule = true }
  }, [])

  const rafraichir = useCallback(async () => {
    if (!reglage) return
    try {
      const reponse = await appelerPoste(reglage, '/api/kiosk/poste/etat')
      setEtat(reponse)
      setErreurPoste(null)
    } catch (erreur: any) {
      setEtat(null)
      setErreurPoste(erreur.message)
    }
  }, [reglage])

  useEffect(() => {
    if (!reglage || session) return
    rafraichir()
    const minuteur = setInterval(rafraichir, 15000)
    return () => clearInterval(minuteur)
  }, [reglage, session, rafraichir])

  const ouvrir = (ouverte: SessionOuverte) => {
    sessionStorage.setItem(SESSION, JSON.stringify(ouverte))
    localStorage.setItem(JETON_PORTAIL, ouverte.jeton_lecteur)
    setLecteurSansSession(null)
    setSession(ouverte)
  }

  const cloturer = useCallback(() => {
    sessionStorage.removeItem(SESSION)
    localStorage.removeItem(JETON_PORTAIL)
    setSession(null)
    fetch(`${SERVICE_LOCAL}/fin-session`, { method: 'POST' }).catch(() => {})
  }, [])

  if (preparation) return <div className="min-h-screen flex items-center justify-center text-gray-400">Préparation du poste…</div>

  if (session) return <EcranSession session={session} serviceLocal={serviceLocal} onFin={cloturer} />

  if (!reglage || enrolement) {
    return (
      <EnrolementPoste serviceLocal={serviceLocal} relais={relaisLocal} onAnnuler={reglage ? () => setEnrolement(false) : undefined}
        onEnrole={(r, conserve) => { setSecretEphemere(!conserve); setReglage(r); setEnrolement(false); setErreurPoste(null) }} />
    )
  }

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col items-center px-4 py-10">
      <header className="text-center mb-8">
        <Monitor size={36} className="text-primary mx-auto mb-2" aria-hidden />
        <h1 className="text-2xl font-bold text-gray-900">{etat?.nom || 'Poste Internet'}</h1>
        {etat && <p className="text-sm text-gray-500">{[etat.site_nom, etat.emplacement].filter(Boolean).join(', ')}</p>}
      </header>

      {erreurPoste && (
        <div className="max-w-md w-full bg-amber-50 border border-amber-200 text-amber-800 text-sm rounded-xl p-4 mb-6" role="alert">
          <p className="font-medium mb-1">Ce poste ne peut pas s’ouvrir pour l’instant.</p>
          <p>{erreurPoste}</p>
          <button className="underline mt-2" onClick={() => setEnrolement(true)}>Enrôler de nouveau ce poste</button>
        </div>
      )}

      {etat?.sans_identification ? (
        <a href="/catalogue" className="btn-primary inline-flex items-center gap-2 text-lg px-8 py-4">
          <BookOpen size={20} aria-hidden /> Consulter le catalogue
        </a>
      ) : etat && !lecteurSansSession ? (
        <div className="w-full max-w-md space-y-4">
          {etat.attente_code && <FormulaireCode reglage={reglage} onOuverte={ouvrir} />}
          <FormulaireIdentification reglage={reglage} etat={etat} onOuverte={ouvrir} onIdentifie={setLecteurSansSession} />
        </div>
      ) : null}

      {lecteurSansSession && (
        <div className="max-w-2xl w-full">
          <EpnLecteur token={lecteurSansSession} />
          <button className="btn-secondary" onClick={() => setLecteurSansSession(null)}>Revenir à l’accueil du poste</button>
        </div>
      )}

      {secretEphemere && (
        <p className="text-xs text-gray-500 mt-6 max-w-md text-center">
          Ce poste garde son secret en mémoire seulement : il faudra l’enrôler de nouveau à son prochain démarrage.
        </p>
      )}
    </div>
  )
}

function EnrolementPoste({ serviceLocal, relais, onAnnuler, onEnrole }: {
  serviceLocal: boolean; relais: boolean; onAnnuler?: () => void; onEnrole: (r: Reglage, conserve: boolean) => void
}) {
  const [code, setCode] = useState('')
  const [erreur, setErreur] = useState<string | null>(null)
  const [occupation, setOccupation] = useState(false)

  const enroler = async (e: FormEvent) => {
    e.preventDefault()
    setErreur(null)
    setOccupation(true)
    try {
      if (relais) {
        // Le service local échange lui-même le code contre le secret, qui ne lui sort plus jamais.
        await appeler(`${SERVICE_LOCAL}/inscrire`, {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ code }),
        })
        onEnrole({ cle: '', relais: true }, true)
        return
      }
      const { secret } = await appeler('/api/kiosk/poste/enroler', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ code }),
      })
      let conserve = true
      if (serviceLocal) {
        const garde = await appeler(`${SERVICE_LOCAL}/secret`, {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ cle: secret }),
        })
        conserve = Boolean(garde.conserve)
      } else {
        localStorage.setItem(REGLAGE, JSON.stringify({ cle: secret }))
      }
      onEnrole({ cle: secret }, conserve)
    } catch (probleme: any) {
      setErreur(probleme.message)
    } finally {
      setOccupation(false)
    }
  }

  return (
    <div className="min-h-screen bg-gray-50 flex items-center justify-center px-4">
      <form className="bg-white rounded-2xl border border-gray-100 p-6 w-full max-w-md space-y-4" onSubmit={enroler}>
        <h1 className="text-lg font-bold text-gray-900 flex items-center gap-2"><Settings size={18} aria-hidden /> Enrôlement de ce poste</h1>
        <p className="text-sm text-gray-500">
          Ce poste n’a pas encore de secret valable. Dans la gestion des postes, l’administrateur clique sur « Enrôler » en face de ce poste, puis saisit ici le code affiché.
        </p>
        <label className="block text-sm">Code d’enrôlement
          <input value={code} onChange={e => setCode(e.target.value)} required autoFocus autoComplete="off" className="input mt-1 w-full font-mono uppercase" />
        </label>
        {erreur && <p className="text-sm text-red-700 bg-red-50 rounded-lg p-3" role="alert">{erreur}</p>}
        <button type="submit" disabled={occupation} className="btn-primary w-full disabled:opacity-60">Enrôler ce poste</button>
        {onAnnuler && <button type="button" className="btn-secondary w-full" onClick={onAnnuler}>Annuler</button>}
      </form>
    </div>
  )
}

function FormulaireCode({ reglage, onOuverte }: { reglage: Reglage; onOuverte: (s: SessionOuverte) => void }) {
  const [code, setCode] = useState('')
  const [erreur, setErreur] = useState<string | null>(null)
  const [occupation, setOccupation] = useState(false)

  const envoyer = async (e: FormEvent) => {
    e.preventDefault()
    setErreur(null)
    setOccupation(true)
    try {
      onOuverte(await appelerPoste(reglage, '/api/kiosk/poste/code', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ code }),
      }))
    } catch (probleme: any) {
      setErreur(probleme.message)
    } finally {
      setCode('')
      setOccupation(false)
    }
  }

  return (
    <form onSubmit={envoyer} className="bg-blue-50 border border-blue-100 rounded-2xl p-6 space-y-3">
      <p className="text-sm font-medium text-blue-900 flex items-center gap-2"><KeyRound size={15} aria-hidden /> L’accueil a ouvert ce poste pour vous</p>
      <label className="block text-sm text-blue-900">Code remis par l’accueil
        <input value={code} onChange={e => setCode(e.target.value)} required inputMode="numeric" autoComplete="off" maxLength={6}
          className="input mt-1 w-full text-center text-2xl tracking-widest font-mono" />
      </label>
      {erreur && <p className="text-sm text-red-700 bg-red-50 rounded-lg p-3" role="alert">{erreur}</p>}
      <button type="submit" disabled={occupation} className="btn-primary w-full disabled:opacity-60">Accéder au poste</button>
    </form>
  )
}

function FormulaireIdentification({ reglage, etat, onOuverte, onIdentifie }: {
  reglage: Reglage; etat: EtatPoste; onOuverte: (s: SessionOuverte) => void; onIdentifie: (jeton: string) => void
}) {
  const [numero, setNumero] = useState('')
  const [motDePasse, setMotDePasse] = useState('')
  const [erreur, setErreur] = useState<string | null>(null)
  const [occupation, setOccupation] = useState(false)
  const champ = useRef<HTMLInputElement>(null)

  useEffect(() => { champ.current?.focus() }, [])

  const envoyer = async (route: 'ouvrir' | 'identifier') => {
    setErreur(null)
    setOccupation(true)
    try {
      const reponse = await appelerPoste(reglage, `/api/kiosk/poste/${route}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ numero_carte: numero.trim(), mot_de_passe: motDePasse }),
      })
      if (route === 'ouvrir') onOuverte(reponse)
      else onIdentifie(reponse.jeton_lecteur)
    } catch (e: any) {
      setErreur(e.message)
    } finally {
      setMotDePasse('')
      setOccupation(false)
    }
  }

  const soumettre = (e: FormEvent) => { e.preventDefault(); envoyer('ouvrir') }

  return (
    <form onSubmit={soumettre} className="bg-white rounded-2xl border border-gray-100 p-6 w-full space-y-4">
      {etat.occupe && <p className="text-sm text-blue-700 bg-blue-50 rounded-lg p-3">Une session est en cours sur ce poste. Son titulaire peut la reprendre en s’identifiant.</p>}
      {etat.mode_acces === 'reservation' && <p className="text-sm text-amber-800 bg-amber-50 rounded-lg p-3">Ce poste s’utilise sur réservation.</p>}
      {etat.prochaine_reservation && (
        <p className="text-sm text-amber-800 bg-amber-50 rounded-lg p-3">
          Prochain créneau réservé sur ce poste : de {etat.prochaine_reservation.debut} à {etat.prochaine_reservation.fin}.
        </p>
      )}
      <label className="block text-sm font-medium text-gray-700">Numéro de carte
        <input ref={champ} value={numero} onChange={e => setNumero(e.target.value)} required autoComplete="off" className="input mt-1 w-full text-lg" />
      </label>
      <label className="block text-sm font-medium text-gray-700">Mot de passe
        <input value={motDePasse} onChange={e => setMotDePasse(e.target.value)} required type="password" autoComplete="off" className="input mt-1 w-full text-lg" />
      </label>
      {erreur && <p className="text-sm text-red-700 bg-red-50 rounded-lg p-3" role="alert">{erreur}</p>}
      <button type="submit" disabled={occupation} className="btn-primary w-full text-lg py-3 disabled:opacity-60">Ouvrir ma session</button>
      {etat.reservation_active && (
        <button type="button" disabled={occupation || !numero || !motDePasse} onClick={() => envoyer('identifier')}
          className="btn-secondary w-full inline-flex items-center justify-center gap-2 disabled:opacity-50">
          <Calendar size={14} aria-hidden /> Réserver un créneau pour plus tard
        </button>
      )}
    </form>
  )
}

function EcranSession({ session, serviceLocal, onFin }: {
  session: SessionOuverte; serviceLocal: boolean; onFin: () => void
}) {
  const [reste, setReste] = useState(session.secondes_restantes)
  const [total, setTotal] = useState(session.secondes_restantes)
  const [jetonLecteur, setJetonLecteur] = useState(session.jeton_lecteur)
  const [confirmer, setConfirmer] = useState(false)
  const [injoignable, setInjoignable] = useState(false)

  useEffect(() => {
    const signal = async () => {
      try {
        const vie = await appeler('/api/kiosk/heartbeat', { method: 'POST', headers: { 'X-Kiosk-Session': session.jeton } })
        setInjoignable(false)
        if (!vie.active) { onFin(); return }
        setReste(vie.secondes_restantes)
        setTotal(t => Math.max(t, vie.secondes_restantes))
        setJetonLecteur(vie.jeton_lecteur)
        localStorage.setItem(JETON_PORTAIL, vie.jeton_lecteur)
      } catch {
        setInjoignable(true)
      }
    }
    signal()
    const battement = setInterval(signal, 30000)
    const horloge = setInterval(() => setReste(r => Math.max(0, r - 1)), 1000)
    return () => { clearInterval(battement); clearInterval(horloge) }
  }, [session.jeton, onFin])

  useEffect(() => { if (reste === 0 && !injoignable) onFin() }, [reste, injoignable, onFin])

  const terminer = async () => {
    await fetch(`/api/kiosk/sessions/${session.id}/terminer`, { method: 'POST', headers: { 'X-Kiosk-Session': session.jeton } }).catch(() => {})
    onFin()
  }

  const lancer = (application: string) => {
    if (serviceLocal) fetch(`${SERVICE_LOCAL}/lancer/${application}`, { method: 'POST' }).catch(() => {})
    else if (application === 'internet') window.open('/', '_blank', 'noopener')
  }

  const applications = [
    { code: 'internet', libelle: 'Naviguer sur Internet', icone: Globe, local: false },
    { code: 'writer', libelle: 'Traitement de texte', icone: FileText, local: true },
    { code: 'calc', libelle: 'Tableur', icone: FileSpreadsheet, local: true },
    { code: 'impress', libelle: 'Présentation', icone: Presentation, local: true },
  ].filter(a => serviceLocal || !a.local)

  return (
    <div className="min-h-screen bg-gray-50 px-4 py-8">
      <div className="max-w-3xl mx-auto">
        <div className="bg-white rounded-2xl border border-gray-100 p-6 mb-6 flex flex-wrap items-center gap-6">
          <Anneau reste={reste} total={total} />
          <div className="flex-1 min-w-52">
            <h1 className="text-xl font-bold text-gray-900">
              {session.usager ? `Bonjour, ${session.usager.prenom}` : 'Votre session est ouverte'}
            </h1>
            {reste <= 300 && <p className="text-sm text-amber-700 mt-1 flex items-center gap-1"><AlertTriangle size={14} aria-hidden /> Enregistrez vos documents sur votre clé USB : rien ne reste sur ce poste.</p>}
            {injoignable && <p className="text-sm text-red-700 mt-1" role="alert">Le serveur ne répond plus. Votre session continue, mais l’accueil peut vous aider.</p>}
            {!confirmer ? (
              <button className="btn-secondary mt-3 inline-flex items-center gap-2" onClick={() => setConfirmer(true)}>
                <LogOut size={14} aria-hidden /> Terminer ma session
              </button>
            ) : (
              <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
                <span>Tout ce qui n’est pas enregistré sur une clé sera effacé.</span>
                <button className="btn-primary" onClick={terminer}>Terminer</button>
                <button className="btn-secondary" onClick={() => setConfirmer(false)}>Rester</button>
              </div>
            )}
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-6">
          {applications.map(a => (
            <button key={a.code} onClick={() => lancer(a.code)}
              className="bg-white rounded-xl border border-gray-100 p-4 flex flex-col items-center gap-2 text-sm font-medium text-gray-800 hover:border-primary/40 hover:shadow-sm">
              <a.icone size={24} className="text-primary" aria-hidden /> {a.libelle}
            </button>
          ))}
        </div>

        <EpnLecteur token={jetonLecteur} />
      </div>
    </div>
  )
}
