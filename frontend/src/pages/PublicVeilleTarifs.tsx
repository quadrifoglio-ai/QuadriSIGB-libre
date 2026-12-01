import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ChevronLeft, CreditCard, AlertTriangle, Check, Loader2 } from 'lucide-react'
import axios from 'axios'

interface Offre {
  id: number
  code: string
  nom: string
  description?: string
  prix_centimes: number
  devise: string
  periodicite: 'mensuel' | 'annuel'
  stripe_price_id?: string
  ordre: number
}

interface OffresResponse {
  paywall_actif: boolean
  offres: Offre[]
}

function formatPrix(o: Offre): string {
  const eur = (o.prix_centimes / 100).toFixed(2).replace('.', ',')
  const periode = o.periodicite === 'mensuel' ? 'mois' : 'an'
  return `${eur} ${o.devise === 'EUR' ? '€' : o.devise} / ${periode}`
}

export default function PublicVeilleTarifs() {
  const [data, setData] = useState<OffresResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [email, setEmail] = useState('')
  const [selectedOffre, setSelectedOffre] = useState<number | null>(null)

  useEffect(() => {
    axios.get<OffresResponse>('/api/public/veille/offres')
      .then(r => setData(r.data))
      .catch(e => setError(e?.response?.data?.detail || 'Erreur de chargement'))
  }, [])

  const subscribe = async (offre: Offre) => {
    if (!email) {
      setError('Saisir une adresse email valide avant de souscrire')
      return
    }
    setSubmitting(true)
    setError(null)
    setSelectedOffre(offre.id)
    try {
      const r = await axios.post<{ url: string }>('/api/public/veille/checkout', {
        email,
        offre_id: offre.id,
      })
      // Stocker l'email pour la page de retour
      localStorage.setItem('sigb_veille_email', email.toLowerCase().trim())
      window.location.href = r.data.url
    } catch (e: any) {
      setError(e?.response?.data?.detail || 'Erreur lors du démarrage du paiement')
    } finally {
      setSubmitting(false)
      setSelectedOffre(null)
    }
  }

  return (
    <div className="min-h-screen bg-gray-50 p-4 md:p-8">
      <div className="max-w-4xl mx-auto">
        <Link to="/veille" className="inline-flex items-center gap-1 text-sm text-gray-500 hover:text-primary mb-4">
          <ChevronLeft size={14} /> Retour à la veille
        </Link>

        <div className="bg-white rounded-xl border border-gray-200 p-6 md:p-8 mb-6">
          <h1 className="text-2xl font-bold text-gray-900 mb-2">Abonnez-vous à la veille</h1>
          <p className="text-sm text-gray-500">
            Accédez à l'intégralité du fonds documentaire et aux contenus réservés aux abonnés.
            Paiement sécurisé via Stripe, résiliation à tout moment depuis votre espace.
          </p>
        </div>

        {error && (
          <div className="bg-red-50 border border-red-200 rounded-lg p-3 mb-4 text-sm text-red-700 flex items-center gap-2">
            <AlertTriangle size={14} /> {error}
          </div>
        )}

        {!data ? (
          <div className="text-sm text-gray-500"><Loader2 className="inline animate-spin mr-2" size={14} />Chargement…</div>
        ) : !data.paywall_actif ? (
          <div className="bg-white rounded-xl border border-gray-200 p-8 text-center">
            <h2 className="text-lg font-semibold text-gray-900 mb-2">Paywall non activé</h2>
            <p className="text-sm text-gray-500">
              L'administrateur n'a pas encore configuré le paywall payant pour cette plateforme.
            </p>
          </div>
        ) : data.offres.length === 0 ? (
          <div className="bg-white rounded-xl border border-gray-200 p-8 text-center">
            <h2 className="text-lg font-semibold text-gray-900 mb-2">Aucune offre disponible</h2>
            <p className="text-sm text-gray-500">
              Aucune offre n'est actuellement publiée. Contactez l'administrateur de la plateforme.
            </p>
          </div>
        ) : (
          <>
            <div className="bg-white rounded-xl border border-gray-200 p-5 mb-6">
              <label className="block">
                <span className="block text-sm font-medium text-gray-700 mb-1">Votre adresse email</span>
                <input
                  type="email"
                  value={email}
                  onChange={e => setEmail(e.target.value)}
                  placeholder="vous@exemple.fr"
                  className="w-full px-3 py-2 text-sm border border-gray-200 rounded-lg focus:outline-none focus:border-primary"
                />
                <span className="block text-xs text-gray-400 mt-1">
                  Cet email servira à vous identifier auprès de Stripe pour le paiement et le suivi de l'abonnement.
                </span>
              </label>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {data.offres.map(o => (
                <div key={o.id} className="bg-white rounded-xl border border-gray-200 p-6 flex flex-col">
                  <h3 className="text-lg font-semibold text-gray-900 mb-1">{o.nom}</h3>
                  <div className="text-2xl font-bold text-primary mb-3">{formatPrix(o)}</div>
                  {o.description && <p className="text-sm text-gray-600 leading-relaxed mb-4">{o.description}</p>}
                  <ul className="text-sm text-gray-700 space-y-1.5 mb-5 flex-1">
                    <li className="flex items-start gap-2"><Check size={14} className="text-emerald-500 mt-0.5 shrink-0" /> Accès intégral aux actualités premium</li>
                    <li className="flex items-start gap-2"><Check size={14} className="text-emerald-500 mt-0.5 shrink-0" /> Newsletter personnalisée incluse</li>
                    <li className="flex items-start gap-2"><Check size={14} className="text-emerald-500 mt-0.5 shrink-0" /> Résiliation à tout moment</li>
                  </ul>
                  <button
                    onClick={() => subscribe(o)}
                    disabled={submitting || !email || !o.stripe_price_id}
                    className="inline-flex items-center justify-center gap-2 px-4 py-2.5 bg-primary text-white text-sm font-medium rounded-lg hover:bg-primary/90 disabled:bg-gray-300 disabled:cursor-not-allowed"
                  >
                    {submitting && selectedOffre === o.id
                      ? <><Loader2 className="animate-spin" size={14} /> Redirection…</>
                      : <><CreditCard size={14} /> S'abonner</>}
                  </button>
                  {!o.stripe_price_id && (
                    <p className="text-xs text-amber-600 mt-2">Cette offre n'a pas encore son identifiant Stripe configuré.</p>
                  )}
                </div>
              ))}
            </div>

            <p className="text-xs text-gray-400 text-center mt-6">
              Le paiement est traité par <strong>Stripe</strong>. Aucun moyen de paiement n'est stocké côté QuadriSIGB.
              Vous pourrez gérer votre abonnement (résilier, changer de moyen de paiement, télécharger vos factures)
              depuis l'espace <Link to="/veille/mon-abonnement" className="text-primary hover:underline">Mon abonnement</Link>.
            </p>
          </>
        )}
      </div>
    </div>
  )
}
