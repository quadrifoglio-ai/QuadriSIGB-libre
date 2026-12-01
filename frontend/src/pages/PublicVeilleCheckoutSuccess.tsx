import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { CheckCircle2, ChevronLeft, Loader2 } from 'lucide-react'
import axios from 'axios'

export default function PublicVeilleCheckoutSuccess() {
  const [params] = useSearchParams()
  const sessionId = params.get('session_id') || ''
  const [statut, setStatut] = useState<string | null>(null)

  useEffect(() => {
    // Le webhook Stripe met à jour la souscription côté serveur. Côté client,
    // on interroge quelques secondes le statut lié à la session de paiement pour confirmer
    // visuellement la prise en compte.
    if (!sessionId) return
    let cancelled = false
    let tries = 0
    const poll = () => {
      if (cancelled) return
      axios.get(`/api/public/veille/paiement/${encodeURIComponent(sessionId)}`)
        .then(r => {
          if (cancelled) return
          if (r.data?.tier === 'abonne') {
            setStatut('abonne')
          } else if (tries++ < 10) {
            setTimeout(poll, 1500)
          } else {
            setStatut('en_attente')
          }
        })
        .catch(() => {
          if (tries++ < 10) setTimeout(poll, 1500)
          else setStatut('en_attente')
        })
    }
    poll()
    return () => { cancelled = true }
  }, [sessionId])

  return (
    <div className="min-h-screen bg-gray-50 p-4 md:p-8">
      <div className="max-w-xl mx-auto">
        <Link to="/veille" className="inline-flex items-center gap-1 text-sm text-gray-500 hover:text-primary mb-4">
          <ChevronLeft size={14} /> Retour à la veille
        </Link>
        <div className="bg-white rounded-xl border border-gray-200 p-8 text-center">
          <CheckCircle2 size={56} className="mx-auto text-emerald-500 mb-4" />
          <h1 className="text-2xl font-semibold text-gray-900 mb-2">Merci pour votre abonnement</h1>
          <p className="text-sm text-gray-600 leading-relaxed mb-4">
            Votre paiement a bien été reçu par Stripe. Vous recevrez sous peu un email de confirmation
            avec votre facture.
          </p>

          {statut === 'abonne' && (
            <div className="bg-emerald-50 border border-emerald-200 rounded-lg p-3 text-sm text-emerald-700 mb-4">
              Votre accès aux contenus premium est activé.
            </div>
          )}
          {statut === 'en_attente' && (
            <div className="bg-amber-50 border border-amber-200 rounded-lg p-3 text-sm text-amber-700 mb-4">
              Votre abonnement est en cours d'activation. Cela peut prendre quelques instants.
              Vous pouvez consulter votre espace abonné dans un instant.
            </div>
          )}
          {!statut && (
            <div className="text-sm text-gray-500"><Loader2 className="inline animate-spin mr-2" size={14} />Confirmation en cours…</div>
          )}

          <div className="mt-6 flex gap-3 justify-center">
            <Link to="/veille" className="px-4 py-2 bg-primary text-white text-sm font-medium rounded-lg hover:bg-primary/90">
              Découvrir le fil de veille
            </Link>
            <Link to="/veille/mon-abonnement" className="px-4 py-2 border border-gray-300 text-gray-700 text-sm font-medium rounded-lg hover:bg-gray-50">
              Mon abonnement
            </Link>
          </div>
        </div>
      </div>
    </div>
  )
}
