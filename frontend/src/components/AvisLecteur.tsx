import { useEffect, useState } from 'react'
import { AlertTriangle, Info } from 'lucide-react'
import { demander, notifier } from '../lib/dialogue'

/** Portail : ce que le lecteur doit savoir en ouvrant son compte, et ses choix de communication. */
export function AvisLecteur({ token }: { token: string }) {
  const [avis, setAvis] = useState<{ genre: string; gravite: string; texte: string }[]>([])
  useEffect(() => {
    fetch('/api/public/mon-compte/avis', { headers: { Authorization: `Bearer ${token}` } }).then(r => r.ok ? r.json() : []).then(setAvis).catch(() => setAvis([]))
  }, [token])
  if (!avis.length) return null
  return (
    <section className="mb-6 space-y-2" aria-label="Avis sur votre compte" data-testid="avis-lecteur">
      {avis.map((a, i) => (
        <p key={i} className={`flex items-start gap-2 rounded-xl border px-4 py-3 text-sm ${a.gravite === 'alerte' ? 'bg-red-50 border-red-200 text-red-800' : 'bg-blue-50 border-blue-200 text-blue-800'}`}>
          {a.gravite === 'alerte' ? <AlertTriangle size={15} className="shrink-0 mt-0.5" /> : <Info size={15} className="shrink-0 mt-0.5" />}{a.texte}
        </p>))}
    </section>
  )
}

const CHOIX = [
  ['accept_mail', 'Recevoir mes avis par courriel'], ['accept_sms', 'Recevoir mes avis par SMS'],
  ['accept_courrier', 'Recevoir mes avis par courrier'],
] as const

export function PreferencesLecteur({ token }: { token: string }) {
  const [p, setP] = useState<any>(null)
  const [fait, setFait] = useState(false)
  const entete = { Authorization: `Bearer ${token}` }
  useEffect(() => { fetch('/api/public/mon-compte/canaux', { headers: entete }).then(r => r.ok ? r.json() : null).then(setP) }, [token])
  if (!p) return null
  async function changer(cle: string, v: boolean) {
    const { reservation_sur_suggestion: _r, ...actuelles } = p
    const suite = { ...actuelles, [cle]: v }
    setP({ ...p, [cle]: v }); setFait(false)
    const r = await fetch('/api/public/mon-compte/canaux', { method: 'PUT', headers: { ...entete, 'Content-Type': 'application/json' }, body: JSON.stringify(suite) })
    setFait(r.ok)
  }
  return (
    <section className="bg-white rounded-2xl border border-gray-100 p-6" aria-labelledby="section-preferences" data-testid="preferences-lecteur">
      <h2 id="section-preferences" className="text-base font-semibold text-gray-900 mb-1">Mes préférences de communication</h2>
      <p className="text-sm text-gray-500 mb-3">La bibliothèque vous écrit par les moyens que vous acceptez.</p>
      <div className="space-y-2">
        {CHOIX.map(([cle, libelle]) => (
          <label key={cle} className="flex items-center gap-2 text-sm text-gray-700 cursor-pointer">
            <input type="checkbox" checked={!!p[cle]} onChange={e => changer(cle, e.target.checked)} />{libelle}
          </label>))}
      </div>
      {fait && <p className="text-xs text-green-700 mt-2" role="status">Vos préférences sont enregistrées.</p>}
    </section>
  )
}

/** Le lecteur renonce à sa réservation ; le personnel reçoit l'alerte si le document était mis de côté. */
export function AnnulerReservation({ token, id, surFin }: { token: string; id: number; surFin: () => void }) {
  async function annuler() {
    if (!await demander('Annuler cette réservation ?')) return
    const r = await fetch(`/api/public/mon-compte/reservations/${id}`, { method: 'DELETE', headers: { Authorization: `Bearer ${token}` } })
    if (r.ok) { notifier('Réservation annulée', 'succes'); surFin() } else notifier("L'annulation a échoué", 'erreur')
  }
  return <button type="button" onClick={annuler} className="text-xs text-gray-500 underline hover:text-red-600">Annuler</button>
}
