import { FormEvent, useCallback, useEffect, useState } from 'react'
import { Calendar, ExternalLink, Monitor, Printer, Trash2, Upload } from 'lucide-react'
import { dateFr } from '../lib/format'

// Ce que le lecteur fait de l'espace public numérique : réserver un poste, déposer un
// document à imprimer, ouvrir une ressource. Le même composant sert dans « Mon compte »,
// sur un téléphone, et sur l'écran du poste une fois le lecteur identifié.

interface Reservation {
  id: number; date_resa: string; heure_debut: string; heure_fin: string
  site_nom: string; poste_nom: string | null
}
interface Travail {
  id: number; nom_fichier: string; pages: number; copies: number; couleur: number
  recto_verso: number; credits: number; statut: string; erreur: string | null
}
interface Etat {
  acces: boolean; motif_refus: string | null; profil: string | null; categorie: string | null
  duree_max: number; quota: { reste_jour: number; limite_jour: number; reste_semaine: number; limite_semaine: number }
  reservation_active: boolean; sites: { id: number; nom: string }[]; reservations: Reservation[]
  duree_session: number; duree_min: number
  impression_active: boolean; solde_credits: number; cout_noir: number; cout_couleur: number; taille_max_mo: number
  travaux: Travail[]; ressources: { id: number; nom: string; url: string }[]
}
interface Creneau { debut: string; fin: string; postes_libres: number }

const STATUTS_TRAVAIL: Record<string, string> = {
  en_attente: 'En attente de votre accord',
  envoi: 'Envoi en cours',
  envoye: 'Envoyé à l’imprimante',
  imprime: 'Imprimé',
  erreur: 'Échec : crédits rendus',
}

function aujourdhui() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

function dureeLisible(minutes: number) {
  if (minutes < 60) return `${minutes} min`
  const reste = minutes % 60
  return `${Math.floor(minutes / 60)} h${reste ? ` ${String(reste).padStart(2, '0')}` : ''}`
}

export default function EpnLecteur({ token }: { token: string }) {
  const [etat, setEtat] = useState<Etat | null>(null)
  const [message, setMessage] = useState<{ ok: boolean; texte: string } | null>(null)
  const entetes = { Authorization: `Bearer ${token}` }

  const appel = useCallback(async (adresse: string, options: RequestInit = {}) => {
    const reponse = await fetch(adresse, { ...options, headers: { Authorization: `Bearer ${token}`, ...(options.headers || {}) } })
    const corps = await reponse.json().catch(() => ({}))
    if (!reponse.ok) throw new Error(typeof corps.detail === 'string' ? corps.detail : 'Opération refusée')
    return corps
  }, [token])

  const charger = useCallback(() => {
    fetch('/api/public/kiosk/etat', { headers: { Authorization: `Bearer ${token}` } })
      .then(r => (r.ok ? r.json() : null)).then(setEtat).catch(() => setEtat(null))
  }, [token])

  useEffect(() => { charger() }, [charger])

  if (!etat) return null

  const agir = async (operation: () => Promise<any>, reussite: string) => {
    setMessage(null)
    try {
      await operation()
      setMessage({ ok: true, texte: reussite })
    } catch (erreur: any) {
      setMessage({ ok: false, texte: erreur.message })
    }
    charger()
  }

  return (
    <section className="mb-8 space-y-4" aria-labelledby="section-epn">
      <h2 id="section-epn" className="text-sm font-semibold text-gray-700 flex items-center gap-2">
        <Monitor size={15} className="text-primary" aria-hidden />
        Postes Internet
      </h2>

      {message && (
        <p role="status" className={`text-sm rounded-lg px-3 py-2 ${message.ok ? 'bg-green-50 text-green-800' : 'bg-red-50 text-red-700'}`}>
          {message.texte}
        </p>
      )}

      <div className="bg-white rounded-xl border border-gray-100 p-4 text-sm text-gray-600">
        {etat.acces ? (
          <p>
            Profil {etat.profil?.toLowerCase()}{etat.categorie ? `, abonnement ${etat.categorie}` : ''}. Il vous reste{' '}
            {dureeLisible(etat.quota.reste_jour)} aujourd’hui et {dureeLisible(etat.quota.reste_semaine)} cette semaine.
          </p>
        ) : (
          <p className="text-red-700">{etat.motif_refus}</p>
        )}
      </div>

      {etat.acces && etat.reservation_active && etat.sites.length > 0 && (
        <Reserver etat={etat} appel={appel} agir={agir} />
      )}

      {etat.reservations.length > 0 && (
        <div className="bg-white rounded-xl border border-gray-100 p-4">
          <h3 className="text-sm font-medium text-gray-800 mb-2">Mes créneaux réservés</h3>
          <ul className="divide-y divide-gray-50">
            {etat.reservations.map(r => (
              <li key={r.id} className="flex items-center gap-3 py-2 text-sm">
                <span className="flex-1 text-gray-700">
                  {dateFr(r.date_resa)}, de {r.heure_debut.slice(0, 5)} à {r.heure_fin.slice(0, 5)}, {r.poste_nom || 'poste à l’arrivée'} ({r.site_nom})
                </span>
                <button className="text-xs text-red-600 hover:underline"
                  onClick={() => agir(() => appel(`/api/public/kiosk/reservations/${r.id}`, { method: 'DELETE' }), 'Réservation annulée.')}>
                  Annuler
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {etat.acces && etat.impression_active && <Imprimer etat={etat} appel={appel} agir={agir} />}

      {etat.ressources.length > 0 && (
        <div className="bg-white rounded-xl border border-gray-100 p-4">
          <h3 className="text-sm font-medium text-gray-800 mb-2">Ressources numériques</h3>
          <p className="text-xs text-gray-500 mb-2">Vous êtes connecté : ces ressources ne vous redemandent pas votre mot de passe.</p>
          <ul className="space-y-1">
            {etat.ressources.map(r => (
              <li key={r.id}>
                <a href={`/api/cas/login?service=${encodeURIComponent(r.url)}`} target="_blank" rel="noreferrer"
                  className="inline-flex items-center gap-1.5 text-sm text-primary hover:underline">
                  <ExternalLink size={12} aria-hidden /> {r.nom}
                </a>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}

type Appel = (adresse: string, options?: RequestInit) => Promise<any>
type Agir = (operation: () => Promise<any>, reussite: string) => Promise<void>

function Reserver({ etat, appel, agir }: { etat: Etat; appel: Appel; agir: Agir }) {
  const [site, setSite] = useState(etat.sites[0].id)
  const [jour, setJour] = useState(aujourdhui())
  const [duree, setDuree] = useState(Math.min(etat.duree_session, etat.duree_max))
  const [creneaux, setCreneaux] = useState<Creneau[] | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)

  const durees: number[] = []
  for (let m = etat.duree_min; m <= etat.duree_max; m += 15) durees.push(m)
  if (!durees.includes(duree)) durees.push(duree)
  durees.sort((a, b) => a - b)

  const chercher = useCallback(() => {
    setErreur(null)
    appel(`/api/public/kiosk/disponibilites?site_id=${site}&date=${jour}&duree=${duree}`)
      .then(r => setCreneaux(r.creneaux))
      .catch(e => { setCreneaux(null); setErreur(e.message) })
  }, [appel, site, jour, duree])

  useEffect(() => { chercher() }, [chercher, etat.reservations.length])

  const ouverts = (creneaux || []).filter(c => c.postes_libres > 0)

  return (
    <div className="bg-white rounded-xl border border-gray-100 p-4">
      <h3 className="text-sm font-medium text-gray-800 mb-3 flex items-center gap-2">
        <Calendar size={14} className="text-primary" aria-hidden /> Réserver un poste
      </h3>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mb-3 text-sm">
        <label className="block">
          <span className="text-xs text-gray-500">Bibliothèque</span>
          <select value={site} onChange={e => setSite(Number(e.target.value))} className="input mt-1 w-full">
            {etat.sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
          </select>
        </label>
        <label className="block">
          <span className="text-xs text-gray-500">Jour</span>
          <input type="date" value={jour} min={aujourdhui()} onChange={e => setJour(e.target.value)} className="input mt-1 w-full" />
        </label>
        <label className="block">
          <span className="text-xs text-gray-500">Durée</span>
          <select value={duree} onChange={e => setDuree(Number(e.target.value))} className="input mt-1 w-full">
            {durees.map(m => <option key={m} value={m}>{dureeLisible(m)}</option>)}
          </select>
        </label>
      </div>
      {erreur && <p className="text-sm text-red-700">{erreur}</p>}
      {creneaux && ouverts.length === 0 && <p className="text-sm text-gray-500">Aucun créneau libre ce jour-là.</p>}
      <div className="flex flex-wrap gap-2">
        {ouverts.map(c => (
          <button key={c.debut} title={`${c.postes_libres} poste(s) libre(s)`}
            className="text-xs px-3 py-1.5 rounded-lg border border-primary/30 text-primary hover:bg-primary/5"
            onClick={() => agir(() => appel('/api/public/kiosk/reservations', {
              method: 'POST', headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ site_id: site, date_resa: jour, heure_debut: c.debut, heure_fin: c.fin }),
            }), `Créneau réservé de ${c.debut} à ${c.fin}.`)}>
            {c.debut}
          </button>
        ))}
      </div>
    </div>
  )
}

function Imprimer({ etat, appel, agir }: { etat: Etat; appel: Appel; agir: Agir }) {
  const [fichier, setFichier] = useState<File | null>(null)
  const [copies, setCopies] = useState(1)
  const [couleur, setCouleur] = useState(false)
  const [rectoVerso, setRectoVerso] = useState(false)

  const deposer = (e: FormEvent) => {
    e.preventDefault()
    if (!fichier) return
    const corps = new FormData()
    corps.append('fichier', fichier)
    corps.append('copies', String(copies))
    corps.append('couleur', String(couleur))
    corps.append('recto_verso', String(rectoVerso))
    agir(() => appel('/api/public/kiosk/impression', { method: 'POST', body: corps }),
      'Document déposé. Vérifiez son coût, puis lancez l’impression.')
      .then(() => setFichier(null))
  }

  return (
    <div className="bg-white rounded-xl border border-gray-100 p-4">
      <h3 className="text-sm font-medium text-gray-800 mb-1 flex items-center gap-2">
        <Printer size={14} className="text-primary" aria-hidden /> Imprimer
      </h3>
      <p className="text-2xl font-bold text-gray-900">{etat.solde_credits} <span className="text-sm font-normal text-gray-500">crédit{etat.solde_credits > 1 ? 's' : ''}</span></p>
      <p className="text-xs text-gray-500 mb-3">
        Une page en noir coûte {etat.cout_noir} crédit{etat.cout_noir > 1 ? 's' : ''}, une page en couleur {etat.cout_couleur}.
        Déposez un PDF, un JPEG ou un PNG de {etat.taille_max_mo} Mo au plus.
      </p>
      <form onSubmit={deposer} className="space-y-3 text-sm">
        <input type="file" accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png" aria-label="Document à imprimer"
          onChange={e => setFichier(e.target.files?.[0] || null)} className="block w-full text-sm" />
        <div className="flex flex-wrap items-center gap-4">
          <label className="flex items-center gap-2">
            Copies
            <input type="number" min={1} max={20} value={copies} onChange={e => setCopies(Number(e.target.value))} className="input w-20" />
          </label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={couleur} onChange={e => setCouleur(e.target.checked)} /> Couleur</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={rectoVerso} onChange={e => setRectoVerso(e.target.checked)} /> Recto verso</label>
          <button type="submit" disabled={!fichier} className="btn-primary inline-flex items-center gap-2 disabled:opacity-50">
            <Upload size={13} aria-hidden /> Déposer
          </button>
        </div>
      </form>
      {etat.travaux.length > 0 && (
        <ul className="mt-4 divide-y divide-gray-50">
          {etat.travaux.map(t => (
            <li key={t.id} className="py-2 flex flex-wrap items-center gap-2 text-sm">
              <span className="flex-1 min-w-40">
                <span className="text-gray-800 break-all">{t.nom_fichier}</span>
                <span className="block text-xs text-gray-500">
                  {t.pages} page{t.pages > 1 ? 's' : ''}, {t.copies} copie{t.copies > 1 ? 's' : ''}{t.couleur ? ', couleur' : ''}{t.recto_verso ? ', recto verso' : ''} : {t.credits} crédit{t.credits > 1 ? 's' : ''}.{' '}
                  {STATUTS_TRAVAIL[t.statut] || t.statut}{t.erreur ? ` (${t.erreur})` : ''}
                </span>
              </span>
              {(t.statut === 'en_attente' || t.statut === 'erreur') && (
                <>
                  <button className="btn-primary text-xs"
                    onClick={() => agir(() => appel(`/api/public/kiosk/impression/${t.id}/lancer`, { method: 'POST' }), 'Document envoyé à l’imprimante.')}>
                    Imprimer
                  </button>
                  <button aria-label={`Retirer ${t.nom_fichier}`} className="p-1.5 text-gray-400 hover:text-red-600"
                    onClick={() => agir(() => appel(`/api/public/kiosk/impression/${t.id}`, { method: 'DELETE' }), 'Document retiré.')}>
                    <Trash2 size={14} aria-hidden />
                  </button>
                </>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
