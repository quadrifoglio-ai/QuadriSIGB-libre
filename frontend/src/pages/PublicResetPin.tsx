import { useState, useId } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import axios from 'axios'
import { KeyRound, Eye, EyeOff, CheckCircle2 } from 'lucide-react'

export default function PublicResetPin() {
  const uid = useId()
  const [searchParams] = useSearchParams()
  const token = searchParams.get('token') ?? ''

  const [pin, setPin] = useState('')
  const [pinConfirm, setPinConfirm] = useState('')
  const [visible, setVisible] = useState(false)
  const [loading, setLoading] = useState(false)
  const [done, setDone] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (pin !== pinConfirm) { setError('Les deux mots de passe ne correspondent pas.'); return }
    if (pin.length < 8) { setError('Le mot de passe doit comporter au moins 8 caractères.'); return }
    setLoading(true)
    setError(null)
    try {
      await axios.post('/api/public/auth/reset-confirm', { token, nouveau_pin: pin })
      setDone(true)
    } catch (err: any) {
      setError(err.response?.data?.detail ?? 'Lien invalide ou expiré.')
    } finally {
      setLoading(false)
    }
  }

  if (!token) {
    return (
      <div className="min-h-[60vh] flex items-center justify-center px-4">
        <div className="text-center text-gray-500">
          <p className="text-sm">Lien invalide. <Link to="/mon-compte/pin-oublie" className="text-primary hover:underline">Refaire une demande</Link></p>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-[60vh] flex items-center justify-center px-4 py-12">
      <div className="w-full max-w-sm">
        <div className="text-center mb-8">
          <div className="inline-flex items-center justify-center w-14 h-14 bg-primary/10 rounded-2xl mb-4">
            <KeyRound size={24} className="text-primary" />
          </div>
          <h1 className="text-2xl font-bold text-gray-900">Nouveau mot de passe</h1>
          <p className="text-sm text-gray-500 mt-1">Choisissez un nouveau mot de passe pour votre espace lecteur</p>
        </div>

        {done ? (
          <div className="bg-green-50 border border-green-200 rounded-2xl p-6 text-center">
            <CheckCircle2 size={28} className="text-green-500 mx-auto mb-3" />
            <p className="text-sm font-medium text-green-800">Votre PIN a été mis à jour.</p>
            <Link to="/mon-compte/login" className="mt-4 inline-block text-sm text-primary font-semibold hover:underline">
              Se connecter
            </Link>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="bg-white rounded-2xl shadow-sm border border-gray-100 p-6 space-y-4">
            <div>
              <label htmlFor={`${uid}-2`} className="text-sm font-medium text-gray-700 block mb-1.5">Nouveau mot de passe</label>
              <div className="relative">
                <input
                  id={`${uid}-2`}
                  type={visible ? 'text' : 'password'}
                  value={pin}
                  onChange={e => setPin(e.target.value)}
                  placeholder="Minimum 8 caractères"
                  required
                  autoFocus
                  className="w-full border border-gray-200 rounded-xl px-4 py-3 text-sm pr-10 focus:outline-none focus:ring-2 focus:ring-primary/30"
                />
                <button type="button" onClick={() => setVisible(v => !v)}
                  className="absolute right-1 top-1/2 -translate-y-1/2 w-8 h-8 inline-flex items-center justify-center rounded-lg text-gray-600 hover:text-gray-900 hover:bg-gray-100">
                  {visible ? <EyeOff size={15} /> : <Eye size={15} />}
                </button>
              </div>
            </div>

            <div>
              <label htmlFor={`${uid}-1`} className="text-sm font-medium text-gray-700 block mb-1.5">Confirmer le mot de passe</label>
              <input
                id={`${uid}-1`}
                type={visible ? 'text' : 'password'}
                value={pinConfirm}
                onChange={e => setPinConfirm(e.target.value)}
                placeholder="Répéter le mot de passe"
                required
                className={`w-full border rounded-xl px-4 py-3 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30 ${
                  pin && pinConfirm && pin !== pinConfirm ? 'border-red-400' : 'border-gray-200'
                }`}
              />
              {pin && pinConfirm && pin !== pinConfirm && (
                <p className="text-xs text-red-500 mt-1">Les mots de passe ne correspondent pas.</p>
              )}
            </div>

            {error && (
              <p className="text-sm text-red-600 bg-red-50 border border-red-200 rounded-lg px-3 py-2">{error}</p>
            )}

            <button type="submit" disabled={loading || !pin || pin !== pinConfirm}
              className="w-full py-3 bg-primary text-white rounded-xl text-sm font-semibold hover:bg-primary/90 disabled:opacity-40">
              {loading ? 'Mise à jour…' : 'Enregistrer le nouveau mot de passe'}
            </button>
          </form>
        )}
      </div>
    </div>
  )
}
