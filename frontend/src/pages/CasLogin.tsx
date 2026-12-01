import { useState, useEffect, FormEvent, useCallback } from 'react'
import { useSearchParams } from 'react-router-dom'
import { KeyRound, Eye, EyeOff, ShieldCheck } from 'lucide-react'
import axios from 'axios'

/**
 * Page d'authentification du SSO CAS sortant.
 *
 * Une ressource numérique tierce (CAS client) redirige l'usager vers
 * /api/cas/login?service=<url>, qui renvoie ici. On authentifie l'usager
 * avec sa carte, puis on demande un ticket de service (POST /api/cas/grant)
 * et on renvoie le navigateur vers <service>?ticket=ST-xxxx.
 */
interface OtpStep {
  session_id: string
  otp_target: string
  expires_in_minutes: number
}

export default function CasLogin() {
  const [params] = useSearchParams()
  const service = params.get('service') || ''
  const [numero, setNumero] = useState('')
  const [pin, setPin] = useState('')
  const [showPin, setShowPin] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [redirecting, setRedirecting] = useState(false)
  const [otpStep, setOtpStep] = useState<OtpStep | null>(null)
  const [otpCode, setOtpCode] = useState('')

  // Délivre le ticket de service et redirige vers l'e-ressource.
  const grant = useCallback(async (token: string) => {
    setRedirecting(true)
    try {
      const res = await axios.post('/api/cas/grant', { service },
        { headers: { Authorization: `Bearer ${token}` } })
      window.location.replace(res.data.redirect)
    } catch (err: any) {
      setRedirecting(false)
      setError(err.response?.data?.detail ?? 'Impossible de délivrer le ticket SSO')
    }
  }, [service])

  // Si l'usager est déjà connecté au portail, on enchaîne directement.
  useEffect(() => {
    const t = localStorage.getItem('sigb_patron_token')
    if (t) grant(t)
  }, [grant])

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError(null); setLoading(true)
    try {
      const res = await axios.post('/api/public/auth/unified-login', { numero: numero.trim(), pin })
      if (res.data.otp_required) {
        if (res.data.account_type !== 'patron') {
          setError('Le SSO ressources numériques est réservé aux comptes lecteurs.')
          return
        }
        setOtpStep({ session_id: res.data.session_id, otp_target: res.data.otp_target,
                     expires_in_minutes: res.data.expires_in_minutes })
        return
      }
      if (res.data.account_type !== 'patron') {
        setError('Le SSO ressources numériques est réservé aux comptes lecteurs.')
        return
      }
      localStorage.setItem('sigb_patron_token', res.data.access_token)
      await grant(res.data.access_token)
    } catch (err: any) {
      setError(err.response?.data?.detail ?? 'Identifiant ou mot de passe incorrect')
    } finally {
      setLoading(false)
    }
  }

  const handleVerifyOtp = async (e: FormEvent) => {
    e.preventDefault()
    if (!otpStep) return
    setError(null); setLoading(true)
    try {
      const res = await axios.post('/api/public/auth/verify-otp',
        { session_id: otpStep.session_id, code: otpCode.trim() })
      localStorage.setItem('sigb_patron_token', res.data.access_token)
      await grant(res.data.access_token)
    } catch (err: any) {
      setError(err.response?.data?.detail ?? 'Code incorrect')
    } finally {
      setLoading(false)
    }
  }

  if (!service) {
    return (
      <div className="min-h-[60vh] flex items-center justify-center px-4">
        <p className="text-sm text-red-700 bg-red-50 border border-red-100 rounded-xl p-4">
          Paramètre <code>service</code> manquant : cette page doit être appelée par une
          ressource numérique via le SSO CAS.
        </p>
      </div>
    )
  }

  if (redirecting && !error) {
    return (
      <div className="min-h-[60vh] flex flex-col items-center justify-center px-4 text-center">
        <ShieldCheck size={28} className="text-primary mb-3" aria-hidden />
        <p className="text-sm text-gray-600">Connexion à la ressource numérique…</p>
      </div>
    )
  }

  if (otpStep) {
    return (
      <div className="min-h-[60vh] flex items-center justify-center px-4 py-12">
        <div className="w-full max-w-sm">
          <div className="text-center mb-8">
            <div className="inline-flex items-center justify-center w-12 h-12 rounded-2xl bg-primary/10 mb-4">
              <ShieldCheck size={22} className="text-primary" aria-hidden />
            </div>
            <h1 className="text-xl font-bold text-gray-900">Vérification en deux étapes</h1>
            <p className="text-sm text-gray-500 mt-2">
              Un code a été envoyé à <span className="font-medium text-gray-700">{otpStep.otp_target}</span>.<br />
              Il expire dans {otpStep.expires_in_minutes} minutes.
            </p>
          </div>
          <form onSubmit={handleVerifyOtp} noValidate className="space-y-4">
            <input type="text" inputMode="numeric" pattern="[0-9]{6}" maxLength={6}
              value={otpCode} autoFocus required
              onChange={e => setOtpCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
              className="w-full px-3 py-2.5 rounded-xl border border-gray-200 text-2xl tracking-widest text-center font-mono focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary"
              placeholder="000000" />
            {error && <div role="alert" className="p-3 bg-red-50 border border-red-100 rounded-xl text-sm text-red-700">{error}</div>}
            <button type="submit" disabled={loading || otpCode.length !== 6}
              className="w-full py-2.5 bg-primary text-white rounded-xl text-sm font-medium hover:bg-primary-700 transition-colors disabled:opacity-50">
              {loading ? 'Vérification…' : 'Vérifier'}
            </button>
          </form>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-[60vh] flex items-center justify-center px-4 py-12">
      <div className="w-full max-w-sm">
        <div className="text-center mb-8">
          <div className="inline-flex items-center justify-center w-12 h-12 rounded-2xl bg-primary/10 mb-4">
            <KeyRound size={22} className="text-primary" aria-hidden />
          </div>
          <h1 className="text-xl font-bold text-gray-900">Accès à une ressource numérique</h1>
          <p className="text-sm text-gray-500 mt-1">
            Identifiez-vous avec votre carte de bibliothèque pour accéder au service en ligne.
          </p>
        </div>
        <form onSubmit={handleSubmit} noValidate className="space-y-4">
          <div>
            <label htmlFor="numero" className="block text-sm font-medium text-gray-700 mb-1.5">Numéro de carte</label>
            <input id="numero" type="text" value={numero} onChange={e => setNumero(e.target.value)}
              autoComplete="username" required
              className="w-full px-3 py-2.5 rounded-xl border border-gray-200 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary"
              placeholder="Ex. : 00012345" />
          </div>
          <div>
            <label htmlFor="pin" className="block text-sm font-medium text-gray-700 mb-1.5">Mot de passe</label>
            <div className="relative">
              <input id="pin" type={showPin ? 'text' : 'password'} value={pin}
                onChange={e => setPin(e.target.value)} autoComplete="current-password" required
                className="w-full px-3 py-2.5 pr-10 rounded-xl border border-gray-200 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary" />
              <button type="button" onClick={() => setShowPin(o => !o)}
                className="absolute right-1 top-1/2 -translate-y-1/2 w-8 h-8 inline-flex items-center justify-center rounded-lg text-gray-600 hover:text-gray-900 hover:bg-gray-100"
                aria-label={showPin ? 'Masquer le mot de passe' : 'Afficher le mot de passe'}>
                {showPin ? <EyeOff size={15} /> : <Eye size={15} />}
              </button>
            </div>
          </div>
          {error && <div role="alert" className="p-3 bg-red-50 border border-red-100 rounded-xl text-sm text-red-700">{error}</div>}
          <button type="submit" disabled={loading || !numero || !pin}
            className="w-full py-2.5 bg-primary text-white rounded-xl text-sm font-medium hover:bg-primary-700 transition-colors disabled:opacity-50">
            {loading ? 'Connexion…' : 'Continuer vers la ressource'}
          </button>
        </form>
      </div>
    </div>
  )
}
