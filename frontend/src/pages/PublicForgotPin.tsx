import { useState, useId } from 'react'
import { Link } from 'react-router-dom'
import axios from 'axios'
import { KeyRound, ArrowLeft, CheckCircle2 } from 'lucide-react'

export default function PublicForgotPin() {
  const uid = useId()
  const [numero, setNumero] = useState('')
  const [sent, setSent] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setLoading(true)
    setError(null)
    try {
      await axios.post('/api/public/auth/reset-request', { numero: numero.trim() })
      setSent(true)
    } catch (err: any) {
      setError(err.response?.data?.detail ?? 'Une erreur est survenue.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-[60vh] flex items-center justify-center px-4 py-12">
      <div className="w-full max-w-sm">
        <div className="text-center mb-8">
          <div className="inline-flex items-center justify-center w-14 h-14 bg-primary/10 rounded-2xl mb-4">
            <KeyRound size={24} className="text-primary" />
          </div>
          <h1 className="text-2xl font-bold text-gray-900">Mot de passe oublié</h1>
          <p className="text-sm text-gray-500 mt-1">Entrez votre numéro de carte pour recevoir un lien de réinitialisation</p>
        </div>

        {sent ? (
          <div className="bg-green-50 border border-green-200 rounded-2xl p-6 text-center">
            <CheckCircle2 size={28} className="text-green-500 mx-auto mb-3" />
            <p className="text-sm font-medium text-green-800">
              Si ce numéro est enregistré avec un email, vous allez recevoir un message avec un lien de réinitialisation.
            </p>
            <Link to="/mon-compte/login" className="mt-4 inline-block text-sm text-primary hover:underline">
              Retour à la connexion
            </Link>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="bg-white rounded-2xl shadow-sm border border-gray-100 p-6 space-y-4">
            <div>
              <label htmlFor={`${uid}-1`} className="text-sm font-medium text-gray-700 block mb-1.5">Numéro de carte</label>
              <input
                id={`${uid}-1`}
                value={numero}
                onChange={e => setNumero(e.target.value)}
                placeholder="ex : 000042"
                required
                autoFocus
                className="w-full border border-gray-200 rounded-xl px-4 py-3 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"
              />
            </div>

            {error && (
              <p className="text-sm text-red-600 bg-red-50 border border-red-200 rounded-lg px-3 py-2">{error}</p>
            )}

            <button type="submit" disabled={loading || !numero.trim()}
              className="w-full py-3 bg-primary text-white rounded-xl text-sm font-semibold hover:bg-primary/90 disabled:opacity-40">
              {loading ? 'Envoi en cours…' : 'Envoyer le lien'}
            </button>

            <Link to="/mon-compte/login"
              className="flex items-center justify-center gap-1.5 text-sm text-gray-400 hover:text-gray-600 mt-2">
              <ArrowLeft size={13} /> Retour à la connexion
            </Link>
          </form>
        )}
      </div>
    </div>
  )
}
