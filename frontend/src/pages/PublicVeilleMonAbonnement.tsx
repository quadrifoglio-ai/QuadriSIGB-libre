import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ChevronLeft, CreditCard, AlertTriangle, CheckCircle2, ExternalLink, Loader2, Mail, User } from 'lucide-react'
import axios from 'axios'

interface Status {
  tier: 'anonyme' | 'freemium' | 'abonne'
  offre?: { id: number; code: string; nom: string } | null
  current_period_end?: string | null
  cancel_at_period_end?: boolean
}

export default function PublicVeilleMonAbonnement() {
  // L'adresse seule n'ouvre rien : le serveur envoie un lien signé, et seul ce lien
  // donne le statut de l'abonnement et ouvre le portail Stripe.
  const [params] = useSearchParams()
  // Le jeton est lu une fois, puis effacé de l'adresse : il ne reste pas dans l'historique.
  const [jeton] = useState(() => params.get('jeton') || '')
  useEffect(() => {
    if (jeton) window.history.replaceState(null, '', window.location.pathname)
  }, [jeton])
  const [email, setEmail] = useState(localStorage.getItem('sigb_veille_email') || '')
  const [envoi, setEnvoi] = useState<string | null>(null)
  const [status, setStatus] = useState<Status | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [openingPortal, setOpeningPortal] = useState(false)

  useEffect(() => {
    if (!jeton) return
    setLoading(true)
    axios.post<Status>('/api/public/veille/mon-statut', { jeton })
      .then(r => { setStatus(r.data); setError(null) })
      .catch(e => setError(e?.response?.data?.detail || 'Erreur de chargement'))
      .finally(() => setLoading(false))
  }, [jeton])

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!email) return
    const em = email.toLowerCase().trim()
    localStorage.setItem('sigb_veille_email', em)
    setError(null)
    try {
      const r = await axios.post<{ message: string }>('/api/public/veille/portal', { email: em })
      setEnvoi(r.data.message)
    } catch (e: any) {
      setError(e?.response?.data?.detail || 'Envoi du lien impossible')
    }
  }

  const openPortal = async () => {
    if (!jeton) return
    setOpeningPortal(true)
    try {
      const r = await axios.post<{ url: string }>('/api/public/veille/portal/ouvrir', { jeton })
      window.location.href = r.data.url
    } catch (e: any) {
      setError(e?.response?.data?.detail || 'Impossible d\'ouvrir le portail Stripe')
    } finally {
      setOpeningPortal(false)
    }
  }

  return (
    <div className="min-h-screen bg-gray-50 p-4 md:p-8">
      <div className="max-w-xl mx-auto">
        <Link to="/veille" className="inline-flex items-center gap-1 text-sm text-gray-500 hover:text-primary mb-4">
          <ChevronLeft size={14} /> Retour à la veille
        </Link>

        <div className="bg-white rounded-xl border border-gray-200 p-6 md:p-8">
          <h1 className="text-xl font-semibold text-gray-900 mb-2 flex items-center gap-2">
            <User size={20} /> Mon abonnement
          </h1>

          {!jeton && (
            <form onSubmit={onSubmit} className="mb-5 mt-4">
              <label className="block">
                <span className="block text-xs font-medium text-gray-600 mb-1">Adresse email associée à votre abonnement</span>
                <div className="flex">
                  <input
                    type="email"
                    value={email}
                    onChange={e => setEmail(e.target.value)}
                    className="flex-1 px-3 py-2 text-sm border border-gray-200 rounded-l-lg focus:outline-none focus:border-primary"
                    placeholder="vous@exemple.fr"
                  />
                  <button type="submit" className="px-4 py-2 bg-primary text-white text-sm font-medium rounded-r-lg hover:bg-primary/90">
                    Recevoir le lien
                  </button>
                </div>
              </label>
              {envoi && (
                <div className="mt-3 bg-emerald-50 border border-emerald-200 rounded-lg p-3 text-sm text-emerald-700 flex items-center gap-2">
                  <Mail size={14} /> {envoi}
                </div>
              )}
            </form>
          )}

          {error && (
            <div className="bg-red-50 border border-red-200 rounded-lg p-3 mb-4 text-sm text-red-700 flex items-center gap-2">
              <AlertTriangle size={14} /> {error}
            </div>
          )}

          {loading && <div className="text-sm text-gray-500"><Loader2 className="inline animate-spin mr-2" size={14} />Chargement…</div>}

          {status && !loading && (
            <div>
              {status.tier === 'abonne' ? (
                <div className="bg-emerald-50 border border-emerald-200 rounded-xl p-5">
                  <div className="flex items-center gap-2 text-emerald-700 font-semibold mb-2">
                    <CheckCircle2 size={18} /> Abonnement actif
                  </div>
                  {status.offre && <div className="text-sm text-gray-700"><strong>Offre :</strong> {status.offre.nom}</div>}
                  {status.current_period_end && (
                    <div className="text-sm text-gray-700 mt-1">
                      <strong>Période en cours jusqu'au :</strong> {new Date(status.current_period_end).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' })}
                    </div>
                  )}
                  {status.cancel_at_period_end && (
                    <div className="text-sm text-amber-700 mt-2 flex items-center gap-1">
                      <AlertTriangle size={14} /> La résiliation est programmée à la fin de la période en cours.
                    </div>
                  )}
                  <button
                    onClick={openPortal}
                    disabled={openingPortal}
                    className="mt-4 inline-flex items-center gap-2 px-4 py-2 bg-primary text-white text-sm font-medium rounded-lg hover:bg-primary/90 disabled:bg-gray-300"
                  >
                    {openingPortal
                      ? <><Loader2 className="animate-spin" size={14} /> Ouverture…</>
                      : <><ExternalLink size={14} /> Gérer mon abonnement (Stripe)</>}
                  </button>
                </div>
              ) : (
                <div className="bg-gray-50 border border-gray-200 rounded-xl p-5 text-center">
                  <div className="text-sm text-gray-600 mb-3">
                    {status.tier === 'freemium'
                      ? 'Cet email a déjà eu un abonnement par le passé, mais aucun n\'est actif actuellement.'
                      : 'Aucun abonnement n\'est associé à cet email.'}
                  </div>
                  <Link to="/veille/tarifs" className="inline-flex items-center gap-2 px-4 py-2 bg-primary text-white text-sm font-medium rounded-lg hover:bg-primary/90">
                    <CreditCard size={14} /> Voir les offres
                  </Link>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
