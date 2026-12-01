import { useEffect, useState } from 'react'
import axios from 'axios'
import { Link } from 'react-router-dom'
import { UserPlus, Check, ArrowLeft } from 'lucide-react'

interface Site { id: number; nom: string }

export default function PublicPreinscription() {
  const [active, setActive] = useState<boolean | null>(null)
  const [sites, setSites] = useState<Site[]>([])
  const [done, setDone] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [form, setForm] = useState<Record<string, string>>({
    nom: '', prenom: '', date_naissance: '', email: '', telephone: '',
    adresse: '', code_postal: '', ville: '', site_souhaite_id: '', message: '', website: '',
  })

  useEffect(() => {
    axios.get('/api/public/preinscription/params').then(r => {
      setActive(r.data.active)
      setSites(r.data.sites || [])
    }).catch(() => setActive(false))
  }, [])

  const set = (k: string) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
    setForm(f => ({ ...f, [k]: e.target.value }))

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    if (!form.nom.trim()) { setError('Le nom est obligatoire.'); return }
    setSubmitting(true)
    try {
      const payload: Record<string, unknown> = { ...form }
      if (!payload.site_souhaite_id) delete payload.site_souhaite_id
      else payload.site_souhaite_id = Number(payload.site_souhaite_id)
      Object.keys(payload).forEach(k => { if (payload[k] === '') delete payload[k] })
      await axios.post('/api/public/preinscription', payload)
      setDone(true)
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Une erreur est survenue. Réessayez plus tard.")
    } finally {
      setSubmitting(false)
    }
  }

  if (active === null) return <div className="max-w-2xl mx-auto px-4 py-12 text-center text-gray-400 text-sm">Chargement…</div>

  if (active === false) return (
    <div className="max-w-2xl mx-auto px-4 py-12 text-center">
      <UserPlus size={40} className="mx-auto text-gray-200 mb-4" />
      <p className="text-gray-500">L'inscription en ligne n'est pas disponible actuellement.</p>
      <p className="text-sm text-gray-400 mt-2">Rapprochez-vous de votre bibliothèque pour vous inscrire.</p>
      <Link to="/" className="mt-4 inline-block text-sm text-primary hover:underline">Retour à l'accueil</Link>
    </div>
  )

  if (done) return (
    <div className="max-w-2xl mx-auto px-4 py-12 text-center">
      <div className="w-14 h-14 rounded-full bg-green-100 flex items-center justify-center mx-auto mb-4">
        <Check size={28} className="text-green-600" />
      </div>
      <h1 className="text-xl font-bold text-gray-900">Demande envoyée</h1>
      <p className="text-sm text-gray-600 mt-2 leading-relaxed">
        Votre demande d'inscription a bien été enregistrée. Un membre de l'équipe la validera
        et vous communiquera votre numéro de carte. Vous pourrez alors accéder à votre compte en ligne.
      </p>
      <Link to="/" className="mt-5 inline-block text-sm text-primary hover:underline">Retour à l'accueil</Link>
    </div>
  )

  return (
    <div className="max-w-2xl mx-auto px-4 py-8">
      <Link to="/mon-compte/login" className="inline-flex items-center gap-2 px-4 py-2 text-sm font-medium text-gray-600 bg-gray-100 hover:bg-gray-200 rounded-xl mb-6">
        <ArrowLeft size={16} /> Retour à la connexion
      </Link>
      <h1 className="text-xl font-bold text-gray-900 flex items-center gap-2 mb-1">
        <UserPlus size={20} className="text-primary" /> Demande d'inscription
      </h1>
      <p className="text-sm text-gray-500 mb-6">
        Remplissez ce formulaire pour demander votre inscription. Un agent validera votre demande
        et vous communiquera votre numéro de carte.
      </p>

      <form onSubmit={submit} className="space-y-4">
        {/* Honeypot anti-spam : champ caché, doit rester vide */}
        <input type="text" name="website" value={form.website} onChange={set('website')}
          className="hidden" tabIndex={-1} autoComplete="off" aria-hidden="true" />

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <Field label="Nom" required value={form.nom} onChange={set('nom')} />
          <Field label="Prénom" value={form.prenom} onChange={set('prenom')} />
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <Field label="Date de naissance" type="date" value={form.date_naissance} onChange={set('date_naissance')} />
          <Field label="Téléphone" value={form.telephone} onChange={set('telephone')} />
        </div>
        <Field label="Courriel" type="email" value={form.email} onChange={set('email')} />
        <Field label="Adresse" value={form.adresse} onChange={set('adresse')} />
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <Field label="Code postal" value={form.code_postal} onChange={set('code_postal')} />
          <Field label="Ville" value={form.ville} onChange={set('ville')} />
        </div>
        {sites.length > 0 && (
          <label className="block">
            <span className="text-sm font-medium text-gray-700">Bibliothèque de rattachement souhaitée</span>
            <select value={form.site_souhaite_id} onChange={set('site_souhaite_id')}
              className="mt-1 w-full rounded-xl border border-gray-200 px-3 py-2 text-sm focus:ring-2 focus:ring-primary/30 focus:border-primary outline-none">
              <option value="">Indifférent</option>
              {sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
            </select>
          </label>
        )}
        <label className="block">
          <span className="text-sm font-medium text-gray-700">Message (facultatif)</span>
          <textarea value={form.message} onChange={set('message')} rows={3}
            className="mt-1 w-full rounded-xl border border-gray-200 px-3 py-2 text-sm focus:ring-2 focus:ring-primary/30 focus:border-primary outline-none" />
        </label>

        {error && <p className="text-sm text-red-600">{error}</p>}

        <button type="submit" disabled={submitting}
          className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-6 py-2.5 bg-primary text-white text-sm font-semibold rounded-xl hover:bg-primary/90 disabled:opacity-50">
          {submitting ? 'Envoi…' : 'Envoyer ma demande'}
        </button>
      </form>
    </div>
  )
}

function Field({ label, value, onChange, type = 'text', required = false }: {
  label: string; value: string; onChange: (e: React.ChangeEvent<HTMLInputElement>) => void; type?: string; required?: boolean
}) {
  return (
    <label className="block">
      <span className="text-sm font-medium text-gray-700">{label}{required && <span className="text-red-500"> *</span>}</span>
      <input type={type} value={value} onChange={onChange} required={required}
        className="mt-1 w-full rounded-xl border border-gray-200 px-3 py-2 text-sm focus:ring-2 focus:ring-primary/30 focus:border-primary outline-none" />
    </label>
  )
}
