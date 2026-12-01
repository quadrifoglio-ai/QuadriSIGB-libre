import { useEffect, useState } from 'react'
import { ExternalLink, RefreshCw, Loader2, AlertTriangle, CheckCircle2, Clock } from 'lucide-react'
import { api } from '../lib/api'
import { useConfirmation } from '../components/BoiteConfirmation'

interface PreprodStatus {
  preprod_url: string | null
  last_clone_at: string | null
  clone_in_progress: boolean
  trigger_pending: boolean
  last_result: {
    status?: string
    message?: string
    duration_s?: number
    triggered_by?: string
    log?: string
  } | null
}

function formatDate(iso: string | null): string {
  if (!iso) return 'jamais'
  try {
    const d = new Date(iso)
    return d.toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })
  } catch { return iso }
}

export default function AdminPreprod() {
  const [status, setStatus] = useState<PreprodStatus | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [requesting, setRequesting] = useState(false)
  const [demander, boite] = useConfirmation()

  const refresh = async () => {
    try {
      const r = await api.get<PreprodStatus>('/admin/preprod/status')
      setStatus(r.data)
      setError(null)
    } catch (e: any) {
      setError(e?.response?.data?.detail || e?.message || 'Erreur de chargement')
    }
  }

  useEffect(() => {
    refresh()
    const id = setInterval(refresh, 10000)
    return () => clearInterval(id)
  }, [])

  const requestRefresh = async () => {
    if (!await demander("Lancer un rafraîchissement de la préprod ?\n\nLa base et les fichiers seront remplacés par une copie de la production. Toute saisie en préprod sera perdue.", 'Rafraîchir')) return
    setRequesting(true)
    try {
      await api.post('/admin/preprod/refresh')
      await refresh()
    } catch (e: any) {
      setError(e?.response?.data?.detail || 'Erreur lors de la demande')
    } finally {
      setRequesting(false)
    }
  }

  if (error) {
    return (
      <div className="p-6">
        <div className="bg-red-50 border border-red-200 rounded-xl p-4 text-red-700 text-sm flex items-center gap-2">
          <AlertTriangle size={16} /> {error}
        </div>
      </div>
    )
  }

  if (!status) {
    return <div className="p-6 text-gray-500 text-sm">Chargement…</div>
  }

  const buttonDisabled = requesting || status.clone_in_progress || status.trigger_pending

  return (
    <div className="p-6 max-w-3xl space-y-4">
      {boite}
      <div>
        <h1 className="text-xl font-semibold text-gray-900">Préproduction</h1>
        <p className="text-sm text-gray-500 mt-1">
          Environnement de test et de formation, alimenté par une copie de la production.
          Aucun envoi externe (mail, SMS, webhook) ne sort depuis la préprod.
        </p>
      </div>

      <div className="bg-white rounded-2xl border border-gray-200 p-5">
        <h2 className="text-sm font-semibold text-gray-700 mb-3">Adresse</h2>
        {status.preprod_url ? (
          <a href={status.preprod_url} target="_blank" rel="noopener noreferrer"
             className="inline-flex items-center gap-2 text-primary hover:underline text-sm">
            {status.preprod_url} <ExternalLink size={14} />
          </a>
        ) : (
          <p className="text-sm text-gray-400">URL non configurée : contactez Quadrifoglio.</p>
        )}
      </div>

      <div className="bg-white rounded-2xl border border-gray-200 p-5">
        <h2 className="text-sm font-semibold text-gray-700 mb-3">Dernier clonage</h2>
        <div className="space-y-2 text-sm">
          <div className="flex items-center gap-2 text-gray-700">
            <Clock size={14} className="text-gray-400" />
            <span>{formatDate(status.last_clone_at)}</span>
          </div>
          {status.last_result && (
            <div className="text-xs text-gray-500">
              {status.last_result.status === 'ok' ? (
                <span className="inline-flex items-center gap-1 text-emerald-700">
                  <CheckCircle2 size={12} /> Réussi
                </span>
              ) : status.last_result.status === 'error' ? (
                <span className="inline-flex items-center gap-1 text-red-700">
                  <AlertTriangle size={12} /> Échec
                </span>
              ) : null}
              {status.last_result.duration_s != null && ` : ${status.last_result.duration_s}s`}
              {status.last_result.triggered_by && ` : déclenché par ${status.last_result.triggered_by}`}
            </div>
          )}
        </div>
      </div>

      <div className="bg-white rounded-2xl border border-gray-200 p-5">
        <h2 className="text-sm font-semibold text-gray-700 mb-1">Rafraîchir maintenant</h2>
        <p className="text-xs text-gray-500 mb-4">
          Recopie la base et les fichiers de la production vers la préprod. Le rafraîchissement
          n'a lieu que sur demande explicite, pour ne pas écraser une recette ou une préparation
          de formation en cours.
        </p>

        {status.clone_in_progress && (
          <div className="bg-blue-50 border border-blue-200 rounded-lg p-3 mb-3 text-sm text-blue-800 flex items-center gap-2">
            <Loader2 size={14} className="animate-spin" />
            Clonage en cours…
          </div>
        )}
        {status.trigger_pending && !status.clone_in_progress && (
          <div className="bg-amber-50 border border-amber-200 rounded-lg p-3 mb-3 text-sm text-amber-800 flex items-center gap-2">
            <Clock size={14} />
            Demande enregistrée, démarrage dans la minute…
          </div>
        )}

        <button
          onClick={requestRefresh}
          disabled={buttonDisabled}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-primary text-white text-sm font-medium hover:bg-primary/90 disabled:bg-gray-300 disabled:cursor-not-allowed"
        >
          <RefreshCw size={14} className={requesting ? 'animate-spin' : ''} />
          Lancer le rafraîchissement
        </button>
      </div>
    </div>
  )
}
