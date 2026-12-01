import { useState, FormEvent } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { BookOpen, Eye, EyeOff, ShieldCheck } from 'lucide-react'
import { usePatronAuth } from '../contexts/PublicAuthContext'
import { useAuth } from '../contexts/AuthContext'
import axios from 'axios'

interface OtpStep {
  account_type: 'staff' | 'patron'
  session_id: string
  otp_target: string
  expires_in_minutes: number
}

export default function PublicLogin() {
  const { loginWithToken: patronLoginWithToken } = usePatronAuth()
  const { loginWithToken: staffLoginWithToken } = useAuth()
  const navigate = useNavigate()
  const [numero, setNumero] = useState('')
  const [pin, setPin] = useState('')
  const [showPin, setShowPin] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [otpStep, setOtpStep] = useState<OtpStep | null>(null)
  const [otpCode, setOtpCode] = useState('')

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)
    setLoading(true)
    try {
      const res = await axios.post('/api/public/auth/unified-login', { numero: numero.trim(), pin })
      if (res.data.otp_required) {
        setOtpStep({
          account_type: res.data.account_type,
          session_id: res.data.session_id,
          otp_target: res.data.otp_target,
          expires_in_minutes: res.data.expires_in_minutes,
        })
        return
      }
      if (res.data.account_type === 'staff') {
        staffLoginWithToken(res.data.access_token)
        navigate('/dashboard', { replace: true })
      } else {
        patronLoginWithToken(res.data.access_token, res.data.nom, res.data.prenom)
        navigate('/mon-compte', { replace: true })
      }
    } catch (err: any) {
      const msg = err.response?.data?.detail ?? err.message ?? 'Erreur de connexion'
      setError(msg)
    } finally {
      setLoading(false)
    }
  }

  const handleVerifyOtp = async (e: FormEvent) => {
    e.preventDefault()
    if (!otpStep) return
    setError(null)
    setLoading(true)
    try {
      const path = otpStep.account_type === 'staff' ? '/api/auth/verify-otp' : '/api/public/auth/verify-otp'
      const res = await axios.post(path, { session_id: otpStep.session_id, code: otpCode.trim() })
      if (otpStep.account_type === 'staff') {
        staffLoginWithToken(res.data.access_token)
        navigate('/dashboard', { replace: true })
      } else {
        patronLoginWithToken(res.data.access_token, res.data.nom, res.data.prenom)
        navigate('/mon-compte', { replace: true })
      }
    } catch (err: any) {
      setError(err.response?.data?.detail ?? 'Code incorrect')
    } finally {
      setLoading(false)
    }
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
          <form onSubmit={handleVerifyOtp} noValidate>
            <div className="space-y-4">
              <input
                type="text"
                inputMode="numeric"
                pattern="[0-9]{6}"
                maxLength={6}
                value={otpCode}
                onChange={e => setOtpCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                autoFocus
                required
                className="w-full px-3 py-2.5 rounded-xl border border-gray-200 text-2xl tracking-widest text-center font-mono focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary"
                placeholder="000000"
              />
              {error && (
                <div role="alert" className="p-3 bg-red-50 border border-red-100 rounded-xl text-sm text-red-700">
                  {error}
                </div>
              )}
              <button type="submit" disabled={loading || otpCode.length !== 6}
                className="w-full py-2.5 bg-primary text-white rounded-xl text-sm font-medium hover:bg-primary-700 transition-colors disabled:opacity-50">
                {loading ? 'Vérification…' : 'Vérifier'}
              </button>
              <button type="button"
                onClick={() => { setOtpStep(null); setOtpCode(''); setError(null) }}
                className="w-full text-xs text-gray-400 hover:text-gray-700">
                Annuler et revenir à la connexion
              </button>
            </div>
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
            <BookOpen size={22} className="text-primary" aria-hidden />
          </div>
          <h1 className="text-xl font-bold text-gray-900">Mon espace lecteur</h1>
          <p className="text-sm text-gray-500 mt-1">Connectez-vous avec votre carte de bibliothèque</p>
        </div>

        <form onSubmit={handleSubmit} noValidate>
          <div className="space-y-4">
            <div>
              <label htmlFor="numero" className="block text-sm font-medium text-gray-700 mb-1.5">
                Numéro de carte
              </label>
              <input
                id="numero"
                type="text"
                value={numero}
                onChange={e => setNumero(e.target.value)}
                autoComplete="username"
                required
                className="w-full px-3 py-2.5 rounded-xl border border-gray-200 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary"
                placeholder="Ex. : 00012345"
                aria-required="true"
              />
            </div>
            <div>
              <label htmlFor="pin" className="block text-sm font-medium text-gray-700 mb-1.5">
                Mot de passe
              </label>
              <div className="relative">
                <input
                  id="pin"
                  type={showPin ? 'text' : 'password'}
                  value={pin}
                  onChange={e => setPin(e.target.value)}
                  autoComplete="current-password"
                  required
                  className="w-full px-3 py-2.5 pr-10 rounded-xl border border-gray-200 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary"
                  aria-required="true"
                />
                <button type="button"
                  onClick={() => setShowPin(o => !o)}
                  className="absolute right-1 top-1/2 -translate-y-1/2 w-8 h-8 inline-flex items-center justify-center rounded-lg text-gray-600 hover:text-gray-900 hover:bg-gray-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary"
                  aria-pressed={showPin}
                  aria-label={showPin ? 'Masquer le mot de passe' : 'Afficher le mot de passe'}>
                  {showPin ? <EyeOff size={16} aria-hidden="true" /> : <Eye size={16} aria-hidden="true" />}
                </button>
              </div>
              <div className="flex justify-end mt-1">
                <Link to="/mon-compte/pin-oublie" className="text-xs text-primary hover:underline">Mot de passe oublié ?</Link>
              </div>
            </div>

            {error && (
              <div role="alert" className="p-3 bg-red-50 border border-red-100 rounded-xl text-sm text-red-700">
                {error}
              </div>
            )}

            <button type="submit" disabled={loading || !numero || !pin}
              className="w-full py-2.5 bg-primary text-white rounded-xl text-sm font-medium hover:bg-primary-700 transition-colors disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-primary/50">
              {loading ? 'Connexion…' : 'Se connecter'}
            </button>
          </div>
        </form>

        <div className="mt-6 pt-5 border-t border-gray-100 text-center">
          <p className="text-sm text-gray-500">Pas encore inscrit ?</p>
          <Link to="/preinscription" className="text-sm font-medium text-primary hover:underline">Demander une carte en ligne</Link>
        </div>

        <p className="text-center text-xs text-gray-400 mt-6">
          <Link to="/catalogue" className="hover:text-gray-700">← Retour au catalogue</Link>
        </p>
      </div>
    </div>
  )
}
