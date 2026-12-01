import { createContext, useContext, useState, ReactNode } from 'react'

interface Patron {
  sub: string
  numero: string
  nom: string
  prenom: string
}

export type PatronLoginResult =
  | { otp_required: false }
  | { otp_required: true; session_id: string; otp_target: string; expires_in_minutes: number }

interface PatronAuthCtx {
  patron: Patron | null
  token: string | null
  login: (numero: string, pin: string) => Promise<PatronLoginResult>
  verifyOtp: (session_id: string, code: string) => Promise<void>
  loginWithToken: (token: string, nom: string, prenom: string) => void
  logout: () => void
}

const Ctx = createContext<PatronAuthCtx | null>(null)

export function PatronAuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => localStorage.getItem('sigb_patron_token'))
  const [patron, setPatron] = useState<Patron | null>(() => {
    const t = localStorage.getItem('sigb_patron_token')
    if (!t) return null
    try {
      const p = JSON.parse(atob(t.split('.')[1]))
      if (p.exp * 1000 < Date.now()) return null
      return p as Patron
    } catch { return null }
  })

  const login = async (numero: string, pin: string): Promise<PatronLoginResult> => {
    const r = await fetch('/api/public/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ numero, pin }),
    })
    if (!r.ok) {
      const err = await r.json().catch(() => ({}))
      throw new Error(err.detail ?? 'Erreur de connexion')
    }
    const data = await r.json()
    if (data.otp_required) {
      return {
        otp_required: true,
        session_id: data.session_id,
        otp_target: data.otp_target,
        expires_in_minutes: data.expires_in_minutes,
      }
    }
    const t: string = data.access_token
    localStorage.setItem('sigb_patron_token', t)
    setToken(t)
    const payload = JSON.parse(atob(t.split('.')[1]))
    setPatron({ ...payload, nom: data.nom, prenom: data.prenom })
    return { otp_required: false }
  }

  const verifyOtp = async (session_id: string, code: string) => {
    const r = await fetch('/api/public/auth/verify-otp', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ session_id, code }),
    })
    if (!r.ok) {
      const err = await r.json().catch(() => ({}))
      throw new Error(err.detail ?? 'Code incorrect')
    }
    const data = await r.json()
    const t: string = data.access_token
    localStorage.setItem('sigb_patron_token', t)
    setToken(t)
    const payload = JSON.parse(atob(t.split('.')[1]))
    setPatron({ ...payload, nom: data.nom, prenom: data.prenom })
  }

  const loginWithToken = (t: string, nom: string, prenom: string) => {
    localStorage.setItem('sigb_patron_token', t)
    setToken(t)
    const payload = JSON.parse(atob(t.split('.')[1]))
    setPatron({ ...payload, nom, prenom })
  }

  const logout = () => {
    localStorage.removeItem('sigb_patron_token')
    setToken(null)
    setPatron(null)
  }

  return (
    <Ctx.Provider value={{ patron, token, login, verifyOtp, loginWithToken, logout }}>
      {children}
    </Ctx.Provider>
  )
}

export function usePatronAuth() {
  const ctx = useContext(Ctx)
  if (!ctx) throw new Error('usePatronAuth must be used within PatronAuthProvider')
  return ctx
}
