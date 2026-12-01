import { createContext, useContext, useState, useEffect, ReactNode } from 'react'
import axios from 'axios'

interface User {
  sub: string
  login: string
  role: 'admin_general' | 'user' | 'demo'
  permissions: Record<string, boolean>
  nom: string
  prenom: string
}

export type LoginResult =
  | { otp_required: false }
  | { otp_required: true; session_id: string; methode: 'email' | 'totp'; otp_target?: string; expires_in_minutes?: number }
  | { otp_required: false; enrolement_requis: true; session_id: string }

interface AuthCtx {
  user: User | null
  token: string | null
  login: (username: string, password: string) => Promise<LoginResult>
  verifyOtp: (session_id: string, code: string, methode?: 'email' | 'totp') => Promise<void>
  loginWithToken: (token: string) => void
  logout: () => void
  isAdminGeneral: boolean
  isDemo: boolean
  hasModuleAdmin: (module: string) => boolean
}

const Ctx = createContext<AuthCtx | null>(null)

// Le jeton est posé sur les en-têtes par défaut DÈS LE CHARGEMENT DU MODULE, avant
// que le moindre composant ne soit monté.
//
// Sans cela, les requêtes lancées au premier rendu partaient avant l'installation
// de l'intercepteur, donc sans autorisation : le serveur répondait 401, et
// l'intercepteur de réponse déconnectait l'utilisateur. Autrement dit, un simple
// rafraîchissement de page suffisait à perdre la session. Mesuré le 30/07/2026 sur
// l'instance de démonstration : un chargement complet de /notices produisait deux
// 401 avant toute action de l'utilisateur.
const jetonAuDemarrage = localStorage.getItem('sigb_token')
if (jetonAuDemarrage) {
  axios.defaults.headers.common['Authorization'] = `Bearer ${jetonAuDemarrage}`
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => localStorage.getItem('sigb_token'))
  const [user, setUser] = useState<User | null>(() => {
    const t = localStorage.getItem('sigb_token')
    if (!t) return null
    try {
      const payload = JSON.parse(atob(t.split('.')[1]))
      if (payload.exp * 1000 < Date.now()) return null
      return payload as User
    } catch { return null }
  })

  // Injecter le token dans tous les appels axios, et le tenir à jour sur les
  // en-têtes par défaut pour que les requêtes lancées hors du cycle de rendu
  // soient couvertes elles aussi.
  useEffect(() => {
    if (token) axios.defaults.headers.common['Authorization'] = `Bearer ${token}`
    else delete axios.defaults.headers.common['Authorization']
    const interceptor = axios.interceptors.request.use((config) => {
      if (token) config.headers['Authorization'] = `Bearer ${token}`
      return config
    })
    return () => axios.interceptors.request.eject(interceptor)
  }, [token])

  // Réponse 401 → déconnexion, SAUF si la requête était partie sans autorisation.
  //
  // Une requête sans en-tête d'autorisation ne prouve rien sur la validité de la
  // session : elle n'a pas été refusée, elle n'a pas été présentée. Déconnecter
  // sur ce 401-là revient à se déconnecter soi-même sur une course de démarrage.
  useEffect(() => {
    const interceptor = axios.interceptors.response.use(
      r => r,
      err => {
        const presentait = Boolean(err.config?.headers?.['Authorization'])
        if (err.response?.status === 401 && presentait) logout()
        return Promise.reject(err)
      }
    )
    return () => axios.interceptors.response.eject(interceptor)
  })

  // Charger le user depuis le token au démarrage
  useEffect(() => {
    if (!token) { setUser(null); return }
    try {
      const payload = JSON.parse(atob(token.split('.')[1]))
      if (payload.exp * 1000 < Date.now()) { logout(); return }
      setUser(payload as User)
    } catch {
      logout()
    }
  }, [token])

  const login = async (username: string, password: string) => {
    const fd = new URLSearchParams()
    fd.append('username', username)
    fd.append('password', password)
    const r = await axios.post('/api/auth/login', fd, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    })
    // MFA actif : pas de token, mais session_id + indication du destinataire OTP
    if (r.data?.otp_required) {
      return {
        otp_required: true as const,
        session_id: r.data.session_id as string,
        methode: (r.data.methode ?? 'email') as 'email' | 'totp',
        otp_target: r.data.otp_target as string | undefined,
        expires_in_minutes: r.data.expires_in_minutes as number | undefined,
      }
    }
    // La politique impose une application d'authentification et le compte n'en a pas encore.
    if (r.data?.enrolement_requis) {
      return { otp_required: false as const, enrolement_requis: true as const, session_id: r.data.session_id as string }
    }
    const t: string = r.data.access_token
    localStorage.setItem('sigb_token', t)
    setToken(t)
    return { otp_required: false as const }
  }

  const verifyOtp = async (session_id: string, code: string, methode: 'email' | 'totp' = 'email') => {
    const r = await axios.post(methode === 'totp' ? '/api/auth/verify-totp' : '/api/auth/verify-otp', { session_id, code })
    const t: string = r.data.access_token
    localStorage.setItem('sigb_token', t)
    setToken(t)
  }

  const loginWithToken = (t: string) => {
    localStorage.setItem('sigb_token', t)
    setToken(t)
  }

  const logout = () => {
    const wasOidc = localStorage.getItem('sigb_oidc_login') === '1'
    const previousToken = localStorage.getItem('sigb_token')
    localStorage.removeItem('sigb_token')
    localStorage.removeItem('sigb_site_actif')
    localStorage.removeItem('sigb_oidc_login')
    setToken(null)
    setUser(null)
    // Single Logout : si l'utilisateur s'était authentifié via OIDC,
    // on révoque le refresh_token côté serveur puis on déclenche aussi la
    // déconnexion côté IdP.
    if (wasOidc) {
      if (previousToken) {
        fetch('/api/auth/oidc/refresh', {
          method: 'DELETE',
          headers: { Authorization: `Bearer ${previousToken}` },
          keepalive: true,
        }).catch(() => { /* best-effort */ })
      }
      window.location.href = '/api/auth/oidc/logout'
    }
  }

  const isDemo = user?.role === 'demo'
  const isAdminGeneral = user?.role === 'admin_general' || isDemo
  const hasModuleAdmin = (module: string) =>
    isAdminGeneral || !!user?.permissions?.[module]

  return (
    <Ctx.Provider value={{ user, token, login, verifyOtp, loginWithToken, logout, isAdminGeneral, isDemo, hasModuleAdmin }}>
      {children}
    </Ctx.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(Ctx)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
