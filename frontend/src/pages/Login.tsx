import { useState, useEffect, FormEvent, useId } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { useAuth } from '../contexts/AuthContext'
import { useSite } from '../contexts/SiteContext'
import { AlertCircle, LogIn, ExternalLink, MapPin, ShieldCheck } from 'lucide-react'
import axios from 'axios'
import { clsx } from 'clsx'
import { CodesSecours, DonneesEnrolement, EnrolementTotp } from '../components/EnrolementTotp'

export default function Login() {
  const uid = useId()
  const { login, verifyOtp, loginWithToken, token } = useAuth()
  const { sitesAgent: sites, siteActif, setSiteActif, reloadSites } = useSite()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [showSitePicker, setShowSitePicker] = useState(false)
  const [otpStep, setOtpStep] = useState<null | { session_id: string; methode: 'email' | 'totp'; otp_target?: string; expires_in_minutes?: number }>(null)
  const [enrolement, setEnrolement] = useState<string | null>(null)
  const [codesSecours, setCodesSecours] = useState<null | { codes: string[]; jeton: string }>(null)
  const [otpCode, setOtpCode] = useState('')

  // Config OIDC publique
  const { data: oidcConfig } = useQuery({
    queryKey: ['oidc-config'],
    queryFn: () => axios.get('/api/auth/oidc/config').then(r => r.data),
    staleTime: 60_000,
  })

  // Config SAML publique
  const { data: samlConfig } = useQuery({
    queryKey: ['saml-config'],
    queryFn: () => axios.get('/api/auth/saml/config').then(r => r.data),
    staleTime: 60_000,
  })

  // Callback OIDC : le backend redirige ici avec ?oidc_token=...
  useEffect(() => {
    const oidcToken = searchParams.get('oidc_token')
    if (oidcToken) {
      // Marqueur permettant au logout de déclencher un Single Logout
      // côté IdP plutôt qu'une simple suppression du token local.
      localStorage.setItem('sigb_oidc_login', '1')
      loginWithToken(oidcToken)
      reloadSites().then(loaded => {
        if (loaded.length > 1) setShowSitePicker(true)
        else navigate('/dashboard', { replace: true })
      })
    }
  }, [searchParams])



  const continueAfterLogin = async () => {
    try {
      const loadedSites = await reloadSites()
      const savedSiteId = localStorage.getItem('sigb_site_actif')
      const hasSavedSite = savedSiteId && loadedSites.some((s: any) => s.id === Number(savedSiteId))
      let userDefaultId: number | null = null
      try {
        const t = localStorage.getItem('sigb_token')
        if (t) userDefaultId = (JSON.parse(atob(t.split('.')[1])).site_defaut_id) ?? null
      } catch {}
      const hasUserDefault = userDefaultId && loadedSites.some((s: any) => s.id === Number(userDefaultId))
      if (loadedSites.length > 1 && !hasSavedSite && !hasUserDefault) {
        setShowSitePicker(true)
      } else {
        navigate('/dashboard')
      }
    } catch {
      navigate('/dashboard')
    }
  }

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const r = await login(username, password)
      if (r.otp_required) {
        setOtpStep({
          session_id: r.session_id,
          methode: r.methode,
          otp_target: r.otp_target,
          expires_in_minutes: r.expires_in_minutes,
        })
        setLoading(false)
        return
      }
      if ('enrolement_requis' in r) {
        setEnrolement(r.session_id)
        setLoading(false)
        return
      }
    } catch {
      setError('Identifiants incorrects')
      setLoading(false)
      return
    }
    await continueAfterLogin()
    setLoading(false)
  }

  const submitOtp = async (e: FormEvent) => {
    e.preventDefault()
    if (!otpStep) return
    setError('')
    setLoading(true)
    try {
      await verifyOtp(otpStep.session_id, otpCode.trim(), otpStep.methode)
    } catch (err: any) {
      setError(err?.response?.data?.detail ?? 'Code incorrect')
      setLoading(false)
      return
    }
    setOtpStep(null)
    setOtpCode('')
    await continueAfterLogin()
    setLoading(false)
  }

  const pickSite = (site: any) => {
    setSiteActif(site)
    navigate('/dashboard')
  }

  // ── Écran choix du site ────────────────────────────────────────────────────
  if (showSitePicker && sites.length > 1) {
    return (
      <div className="min-h-screen bg-gray-900 flex flex-col items-center justify-center p-8">
        <div className="text-center mb-8">
          <h1 className="text-3xl font-bold text-white">QuadriSIGB</h1>
          <p className="text-white/40 text-sm mt-2">Dans quel site travaillez-vous ?</p>
        </div>
        <div className="grid grid-cols-3 gap-4 max-w-3xl w-full">
          {sites.map(s => (
            <button key={s.id} onClick={() => pickSite(s)}
              className={clsx(
                'rounded-2xl p-6 text-left transition-all duration-200 hover:scale-[1.02] hover:shadow-xl',
                siteActif?.id === s.id
                  ? 'bg-primary text-white shadow-lg ring-2 ring-primary/50'
                  : 'bg-white/10 text-white hover:bg-white/15'
              )}>
              <MapPin size={24} className="mb-3 opacity-70" />
              <div className="text-lg font-bold">{s.nom}</div>
              {s.ville && <div className="text-sm opacity-60 mt-0.5">{s.ville}</div>}
            </button>
          ))}
        </div>
        <p className="text-white/20 text-xs mt-8">Ce choix est mémorisé sur ce poste</p>
      </div>
    )
  }

  // ── Premier appareil : la politique l'impose avant toute ouverture de session ───
  if (codesSecours || enrolement) {
    const session = enrolement as string
    return (
      <div className="min-h-screen bg-surface flex items-center justify-center p-4">
        <div className="w-full max-w-md">
          <div className="text-center mb-6">
            <ShieldCheck size={32} className="text-primary mx-auto mb-2" />
            <h1 className="text-2xl font-bold text-gray-900">{codesSecours ? 'Vos codes de secours' : 'Second facteur obligatoire'}</h1>
            {!codesSecours && <p className="text-sm text-gray-500 mt-2">Votre rôle impose une application d'authentification. Installez-la maintenant : vous la présenterez à chaque connexion.</p>}
          </div>
          <div className="bg-white rounded-2xl shadow-card p-6">
            {codesSecours ? (
              <CodesSecours codes={codesSecours.codes} onFini={async () => {
                loginWithToken(codesSecours.jeton)
                setCodesSecours(null)
                setEnrolement(null)
                await continueAfterLogin()
              }} />
            ) : (
              <EnrolementTotp
                demarrer={() => axios.post<DonneesEnrolement>('/api/auth/mfa-enrolement/demarrer', { session_id: session }).then(r => r.data)}
                confirmer={async code => {
                  const r = await axios.post('/api/auth/mfa-enrolement/confirmer', { session_id: session, code })
                  setCodesSecours({ codes: r.data.codes_secours, jeton: r.data.access_token })
                  return r.data.codes_secours
                }}
                onCodes={() => undefined} />
            )}
          </div>
        </div>
      </div>
    )
  }

  // ── Écran OTP (MFA actif) ─────────────────────────────────────────────────
  if (otpStep) {
    const parApplication = otpStep.methode === 'totp'
    return (
      <div className="min-h-screen bg-surface flex items-center justify-center">
        <div className="w-full max-w-sm">
          <div className="text-center mb-8">
            <ShieldCheck size={32} className="text-primary mx-auto mb-2" />
            <h1 className="text-2xl font-bold text-gray-900">Vérification en deux étapes</h1>
            {parApplication ? (
              <p className="text-sm text-gray-500 mt-2">Saisissez le code affiché par votre application d'authentification, ou un de vos codes de secours.</p>
            ) : (
              <p className="text-sm text-gray-400 mt-2">
                Un code a été envoyé à <span className="font-medium text-gray-600">{otpStep.otp_target}</span>.<br />
                Il expire dans {otpStep.expires_in_minutes} minutes.
              </p>
            )}
          </div>
          <form onSubmit={submitOtp} className="bg-white rounded-2xl shadow-card p-8 space-y-5">
            <div>
              <label htmlFor={`${uid}-1`} className="block text-sm font-medium text-gray-700 mb-1.5">{parApplication ? 'Code' : 'Code reçu par mail'}</label>
              <input
                id={`${uid}-1`}
                type="text"
                inputMode={parApplication ? 'text' : 'numeric'}
                autoComplete="one-time-code"
                pattern={parApplication ? undefined : '[0-9]{6}'}
                maxLength={parApplication ? 11 : 6}
                value={otpCode}
                onChange={e => setOtpCode(parApplication ? e.target.value.toUpperCase() : e.target.value.replace(/\D/g, '').slice(0, 6))}
                autoFocus
                required
                className="w-full border border-gray-200 rounded-lg px-3 py-2.5 text-2xl tracking-widest text-center font-mono focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary"
                placeholder="000000"
              />
            </div>
            {error && (
              <div className="flex items-center gap-2 text-sm text-red-600 bg-red-50 border border-red-200 rounded-lg px-3 py-2.5">
                <AlertCircle size={14} />
                {error}
              </div>
            )}
            <button
              type="submit"
              disabled={loading || otpCode.length < 6}
              className="w-full flex items-center justify-center gap-2 bg-primary text-white px-4 py-2.5 rounded-lg text-sm font-medium shadow-btn hover:bg-primary-700 disabled:opacity-60"
            >
              {loading ? 'Vérification…' : 'Vérifier'}
            </button>
            <button
              type="button"
              onClick={() => { setOtpStep(null); setOtpCode(''); setError('') }}
              className="w-full text-xs text-gray-400 hover:text-gray-700"
            >
              Annuler et revenir à la connexion
            </button>
          </form>
        </div>
      </div>
    )
  }

  // ── Écran de login ─────────────────────────────────────────────────────────
  return (
    <div className="min-h-screen bg-surface flex items-center justify-center">
      <div className="w-full max-w-sm">
        <div className="text-center mb-8">
          <h1 className="text-3xl font-bold text-gray-900">QuadriSIGB</h1>
          <p className="text-sm text-gray-400 mt-1">Système Intégré de Gestion de Bibliothèque</p>
        </div>

        <form onSubmit={submit} className="bg-white rounded-2xl shadow-card p-8 space-y-5">
          <div>
            <label htmlFor={`${uid}-2`} className="block text-sm font-medium text-gray-700 mb-1.5">Identifiant</label>
            <input
              id={`${uid}-2`}
              type="text"
              value={username}
              onChange={e => setUsername(e.target.value)}
              autoFocus
              required
              className="w-full border border-gray-200 rounded-lg px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary"
              placeholder="login"
            />
          </div>

          <div>
            <label htmlFor={`${uid}-3`} className="block text-sm font-medium text-gray-700 mb-1.5">Mot de passe</label>
            <input
              id={`${uid}-3`}
              type="password"
              value={password}
              onChange={e => setPassword(e.target.value)}
              required
              className="w-full border border-gray-200 rounded-lg px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary"
              placeholder="••••••••"
            />
          </div>

          {error && (
            <div className="flex items-center gap-2 text-sm text-red-600 bg-red-50 border border-red-200 rounded-lg px-3 py-2.5">
              <AlertCircle size={14} />
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full flex items-center justify-center gap-2 bg-primary text-white px-4 py-2.5 rounded-lg text-sm font-medium shadow-btn hover:bg-primary-700 disabled:opacity-60"
          >
            <LogIn size={15} />
            {loading ? 'Connexion…' : 'Se connecter'}
          </button>

          {(oidcConfig?.actif || samlConfig?.actif) && (
            <>
              <div className="relative">
                <div className="absolute inset-0 flex items-center"><div className="w-full border-t border-gray-200" /></div>
                <div className="relative flex justify-center text-xs"><span className="bg-white px-3 text-gray-400">ou</span></div>
              </div>
              {oidcConfig?.actif && (
                <a
                  href="/api/auth/oidc/login"
                  className="w-full flex items-center justify-center gap-2 border border-gray-200 text-gray-700 px-4 py-2.5 rounded-lg text-sm font-medium hover:bg-gray-50 transition-colors"
                >
                  <ExternalLink size={15} className="text-primary" />
                  {oidcConfig.bouton_label || 'Se connecter avec le SSO'}
                </a>
              )}
              {samlConfig?.actif && (
                <a
                  href="/api/auth/saml/login"
                  className="w-full flex items-center justify-center gap-2 border border-gray-200 text-gray-700 px-4 py-2.5 rounded-lg text-sm font-medium hover:bg-gray-50 transition-colors"
                >
                  <ExternalLink size={15} className="text-primary" />
                  {samlConfig.libelle || 'Connexion agent (Ville)'}
                </a>
              )}
            </>
          )}
        </form>
      </div>
    </div>
  )
}
