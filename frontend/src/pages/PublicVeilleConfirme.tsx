import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { CheckCircle2, AlertTriangle, Loader2, ChevronLeft } from 'lucide-react'
import axios from 'axios'

export default function PublicVeilleConfirme() {
  const { token } = useParams<{ token: string }>()
  const [state, setState] = useState<'loading' | 'ok' | 'error'>('loading')
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    axios.get(`/api/public/veille/abonnement/confirmer/${token}`)
      .then(() => setState('ok'))
      .catch((e: any) => {
        setError(e?.response?.data?.detail || 'Lien de confirmation invalide ou déjà utilisé.')
        setState('error')
      })
  }, [token])

  return (
    <div className="min-h-screen bg-gray-50 p-4 md:p-8">
      <div className="max-w-xl mx-auto">
        <Link to="/veille" className="inline-flex items-center gap-1 text-sm text-gray-500 hover:text-primary mb-4">
          <ChevronLeft size={14} /> Retour à la veille
        </Link>
        <div className="bg-white rounded-xl border border-gray-200 p-8 text-center">
          {state === 'loading' && (
            <>
              <Loader2 size={48} className="mx-auto animate-spin text-gray-400 mb-4" />
              <p className="text-sm text-gray-500">Confirmation en cours…</p>
            </>
          )}
          {state === 'ok' && (
            <>
              <CheckCircle2 size={48} className="mx-auto text-emerald-500 mb-4" />
              <h1 className="text-xl font-semibold text-gray-900 mb-2">Abonnement confirmé</h1>
              <p className="text-sm text-gray-600 leading-relaxed">
                Votre abonnement aux alertes de veille est activé. Vous recevrez les prochaines actualités correspondant à vos centres d'intérêt selon la fréquence choisie.
              </p>
              <Link to="/veille" className="mt-6 inline-block px-4 py-2 bg-primary text-white text-sm font-medium rounded-lg hover:bg-primary/90">
                Découvrir le fil de veille
              </Link>
            </>
          )}
          {state === 'error' && (
            <>
              <AlertTriangle size={48} className="mx-auto text-amber-500 mb-4" />
              <h1 className="text-xl font-semibold text-gray-900 mb-2">Confirmation impossible</h1>
              <p className="text-sm text-gray-600">{error}</p>
              <Link to="/veille/abonnement" className="mt-6 inline-block px-4 py-2 bg-primary text-white text-sm font-medium rounded-lg hover:bg-primary/90">
                Renvoyer une demande d'inscription
              </Link>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
