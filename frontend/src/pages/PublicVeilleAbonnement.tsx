import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ChevronLeft, Mail, CheckCircle2, AlertTriangle } from 'lucide-react'
import axios from 'axios'
import { REGIONS_FR } from '../components/RegionMapFr'

interface Dossier {
  id: number
  code: string
  nom: string
  couleur?: string
}

export default function PublicVeilleAbonnement() {
  const nav = useNavigate()
  const [dossiers, setDossiers] = useState<Dossier[]>([])
  const [email, setEmail] = useState('')
  const [nom, setNom] = useState('')
  const [organisme, setOrganisme] = useState('')
  const [frequence, setFrequence] = useState<'quotidien' | 'hebdomadaire' | 'mensuel'>('hebdomadaire')
  const [selectedDossiers, setSelectedDossiers] = useState<Set<number>>(new Set())
  const [selectedRegions, setSelectedRegions] = useState<Set<string>>(new Set())
  const [submitting, setSubmitting] = useState(false)
  const [done, setDone] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    axios.get<Dossier[]>('/api/public/veille/dossiers').then(r => setDossiers(r.data))
  }, [])

  const toggleDossier = (id: number) => {
    const next = new Set(selectedDossiers)
    if (next.has(id)) next.delete(id); else next.add(id)
    setSelectedDossiers(next)
  }
  const toggleRegion = (code: string) => {
    const next = new Set(selectedRegions)
    if (next.has(code)) next.delete(code); else next.add(code)
    setSelectedRegions(next)
  }

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setSubmitting(true)
    try {
      await axios.post('/api/public/veille/abonnement', {
        email,
        nom: nom || null,
        organisme: organisme || null,
        frequence,
        dossiers: Array.from(selectedDossiers),
        regions: Array.from(selectedRegions),
      })
      setDone(true)
    } catch (e: any) {
      setError(e?.response?.data?.detail || 'Erreur lors de l\'inscription')
    } finally {
      setSubmitting(false)
    }
  }

  if (done) {
    return (
      <div className="min-h-screen bg-gray-50 p-4 md:p-8">
        <div className="max-w-xl mx-auto">
          <Link to="/veille" className="inline-flex items-center gap-1 text-sm text-gray-500 hover:text-primary mb-4">
            <ChevronLeft size={14} /> Retour à la veille
          </Link>
          <div className="bg-white rounded-xl border border-gray-200 p-8 text-center">
            <CheckCircle2 size={48} className="mx-auto text-emerald-500 mb-4" />
            <h1 className="text-xl font-semibold text-gray-900 mb-2">Vérifiez votre boîte mail</h1>
            <p className="text-sm text-gray-600 leading-relaxed">
              Nous venons d'envoyer un email à <strong>{email}</strong> avec un lien à cliquer pour confirmer votre abonnement.
              Tant que vous n'avez pas confirmé, aucune alerte ne vous sera envoyée.
            </p>
            <p className="text-xs text-gray-400 mt-4">
              Vous ne recevez rien ? Vérifiez votre dossier spam, puis revenez sur cette page si nécessaire.
            </p>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-gray-50 p-4 md:p-8">
      <div className="max-w-2xl mx-auto">
        <Link to="/veille" className="inline-flex items-center gap-1 text-sm text-gray-500 hover:text-primary mb-4">
          <ChevronLeft size={14} /> Retour à la veille
        </Link>

        <div className="bg-white rounded-xl border border-gray-200 p-6 md:p-8">
          <div className="flex items-center gap-3 mb-2">
            <Mail className="text-primary" size={22} />
            <h1 className="text-xl font-semibold text-gray-900">Recevoir les alertes de veille</h1>
          </div>
          <p className="text-sm text-gray-500 mb-6">
            Choisissez la fréquence d'envoi et, optionnellement, les dossiers et régions qui vous intéressent. Si vous ne sélectionnez aucun filtre, vous recevrez l'ensemble des actualités.
          </p>

          <form onSubmit={submit} className="space-y-5">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <Field label="Adresse email *">
                <input type="email" required value={email} onChange={e => setEmail(e.target.value)} className="input" placeholder="vous@exemple.fr" />
              </Field>
              <Field label="Fréquence">
                <select value={frequence} onChange={e => setFrequence(e.target.value as any)} className="input">
                  <option value="quotidien">Quotidienne</option>
                  <option value="hebdomadaire">Hebdomadaire (le lundi)</option>
                  <option value="mensuel">Mensuelle (le 1er du mois)</option>
                </select>
              </Field>
              <Field label="Nom (facultatif)">
                <input value={nom} onChange={e => setNom(e.target.value)} className="input" />
              </Field>
              <Field label="Organisme (facultatif)">
                <input value={organisme} onChange={e => setOrganisme(e.target.value)} className="input" />
              </Field>
            </div>

            <div>
              <h2 className="text-sm font-semibold text-gray-700 mb-2">Dossiers thématiques (facultatif)</h2>
              <div className="grid grid-cols-2 gap-2">
                {dossiers.map(d => (
                  <label key={d.id} className="flex items-center gap-2 text-sm cursor-pointer">
                    <input type="checkbox" checked={selectedDossiers.has(d.id)} onChange={() => toggleDossier(d.id)} />
                    {d.couleur && <span className="w-2.5 h-2.5 rounded-full" style={{ background: d.couleur }} />}
                    <span>{d.nom}</span>
                  </label>
                ))}
                {dossiers.length === 0 && <span className="text-xs text-gray-400 italic col-span-2">Aucun dossier disponible</span>}
              </div>
            </div>

            <div>
              <h2 className="text-sm font-semibold text-gray-700 mb-2">Régions (facultatif)</h2>
              <div className="grid grid-cols-2 md:grid-cols-3 gap-1.5">
                {Object.entries(REGIONS_FR).map(([code, r]: [string, any]) => (
                  <label key={code} className="flex items-center gap-2 text-sm cursor-pointer">
                    <input type="checkbox" checked={selectedRegions.has(code)} onChange={() => toggleRegion(code)} />
                    <span>{r.nom}</span>
                  </label>
                ))}
              </div>
            </div>

            {error && (
              <div className="bg-red-50 border border-red-200 rounded-lg p-3 text-sm text-red-700 flex items-center gap-2">
                <AlertTriangle size={14} /> {error}
              </div>
            )}

            <div className="pt-2 flex justify-end">
              <button
                type="submit"
                disabled={submitting || !email}
                className="px-5 py-2.5 bg-primary text-white text-sm font-medium rounded-lg hover:bg-primary/90 disabled:bg-gray-300 disabled:cursor-not-allowed"
              >
                {submitting ? 'Envoi en cours…' : "S'inscrire : recevoir un email de confirmation"}
              </button>
            </div>
          </form>

          <p className="text-xs text-gray-400 mt-6 text-center">
            En vous inscrivant, vous recevrez un email contenant un lien à cliquer pour activer votre abonnement (double opt-in conforme RGPD). Vous pourrez vous désinscrire à tout moment via le lien présent dans chaque email.
          </p>
        </div>
      </div>
    </div>
  )
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="block text-xs font-medium text-gray-600 mb-1">{label}</span>
      {children}
    </label>
  )
}
