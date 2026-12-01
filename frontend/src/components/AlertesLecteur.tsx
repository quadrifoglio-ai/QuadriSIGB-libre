import { useEffect, useRef, useState } from 'react'
import { AlertTriangle, Ban, Clock, BookMarked, MessageSquare, Volume2, VolumeX } from 'lucide-react'
import { api } from '../lib/api'
import { dateFr } from '../lib/format'
import { emettreSignal, signalCoupe, couperSignal } from '../lib/signal'

export interface Alertes {
  marqueurs: { id: number; type_marqueur: string; message?: string; bloquant: number | boolean }[]
  messages: { id: number; message: string }[]
  retards: number; reservations_disponibles: number; bloque: boolean; signal_sonore: boolean
  renouvellement: { echeance: string | null; source: string; site: string | null; jours_restants: number | null; expire: boolean; a_renouveler: boolean }
}

const LIBELLES: Record<string, string> = { carte_perdue: 'Carte perdue', adresse_douteuse: 'Adresse douteuse', dette_impayee: 'Dette impayée' }

/**
 * Alertes du lecteur, rassemblées en un bandeau visible tant que le dossier reste ouvert.
 * Le signal sonore retentit une fois à l'ouverture du dossier.
 */
export default function AlertesLecteur({ usagerId, siteId, surCharge }: { usagerId: number; siteId?: number | null; surCharge?: (a: Alertes) => void }) {
  const [alertes, setAlertes] = useState<Alertes | null>(null)
  const [coupe, setCoupe] = useState(signalCoupe())
  const sonne = useRef<number | null>(null)

  useEffect(() => {
    let annule = false
    api.get(`/usagers/${usagerId}/alertes`, { params: siteId ? { site_id: siteId } : {} }).then(r => {
      if (annule) return
      const a = r.data as Alertes
      setAlertes(a); surCharge?.(a)
      const grave = a.bloque || a.marqueurs.length > 0 || a.messages.length > 0 || a.retards > 0 || a.renouvellement.expire || a.renouvellement.a_renouveler
      if (grave && a.signal_sonore && sonne.current !== usagerId) {
        sonne.current = usagerId
        emettreSignal(a.bloque || a.renouvellement.expire ? 'erreur' : 'alerte')
      }
    }).catch(() => setAlertes(null))
    return () => { annule = true }
  }, [usagerId, siteId])

  if (!alertes) return null
  const r = alertes.renouvellement
  const lieu = r.source === 'inscription' && r.site ? ` à ${r.site}` : ''
  const lignes: { cle: string; classe: string; icone: any; texte: string }[] = []
  alertes.marqueurs.forEach(m => lignes.push({ cle: `m${m.id}`, classe: m.bloquant ? 'bg-red-100 border-red-300 text-red-800 font-medium' : 'bg-amber-50 border-amber-200 text-amber-800',
    icone: m.bloquant ? Ban : AlertTriangle, texte: `${LIBELLES[m.type_marqueur] ?? m.type_marqueur}${m.message ? ` : ${m.message}` : ''}${m.bloquant ? ' (carte bloquée : prêt et réservation refusés, retour permis)' : ''}` }))
  alertes.messages.forEach(m => lignes.push({ cle: `t${m.id}`, classe: 'bg-red-50 border-red-200 text-red-800', icone: MessageSquare, texte: m.message }))
  if (alertes.retards > 0) lignes.push({ cle: 'retard', classe: 'bg-red-50 border-red-200 text-red-800', icone: Clock, texte: `${alertes.retards} document${alertes.retards > 1 ? 's' : ''} en retard` })
  if (r.expire) lignes.push({ cle: 'exp', classe: 'bg-red-100 border-red-300 text-red-800 font-medium', icone: AlertTriangle, texte: `Inscription${lieu} expirée le ${dateFr(r.echeance)}` })
  else if (r.a_renouveler) lignes.push({ cle: 'ren', classe: 'bg-amber-50 border-amber-200 text-amber-800', icone: AlertTriangle, texte: `Inscription${lieu} à renouveler avant le ${dateFr(r.echeance)} (${r.jours_restants} j)` })
  if (alertes.reservations_disponibles > 0) lignes.push({ cle: 'resa', classe: 'bg-blue-50 border-blue-200 text-blue-800', icone: BookMarked, texte: `${alertes.reservations_disponibles} réservation${alertes.reservations_disponibles > 1 ? 's' : ''} à retirer` })
  if (!lignes.length) return null
  return (
    <div className="space-y-1" role="alert" data-testid="alertes-lecteur">
      {lignes.map(l => {
        const Icone = l.icone
        return <div key={l.cle} className={`rounded-lg border px-3 py-2 text-xs flex items-center gap-2 ${l.classe}`}><Icone size={13} className="shrink-0" /><span>{l.texte}</span></div>
      })}
      {alertes.signal_sonore && (
        <button type="button" onClick={() => { couperSignal(!coupe); setCoupe(!coupe) }} className="flex items-center gap-1 text-[11px] text-gray-400 hover:text-gray-600">
          {coupe ? <VolumeX size={11} /> : <Volume2 size={11} />}{coupe ? 'Rétablir le signal sonore sur ce poste' : 'Couper le signal sonore sur ce poste'}
        </button>
      )}
    </div>
  )
}
