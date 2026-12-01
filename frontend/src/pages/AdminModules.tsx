import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { AlertTriangle, Check, ChevronRight, Eye, Lock } from 'lucide-react'
import { clsx } from 'clsx'

// Écran d'activation des modules optionnels.
//
// Le contenu affiché ici n'est PAS écrit dans ce fichier : il vient du registre
// api/services/modules.py, via /api/modules. Ajouter un module ou changer ce
// qu'il apporte se fait donc en un seul endroit, côté serveur.
//
// Voir docs/MODULES.md pour la marche à suivre complète.

interface ModuleRow {
  cle: string
  cle_parametre: string
  nom: string
  resume: string
  apporte: string[]
  prerequis: string[]
  public: boolean
  actif: boolean
  prerequis_manquants: string[]
}

function Interrupteur({ on, onClick, disabled }: { on: boolean; onClick: () => void; disabled?: boolean }) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      role="switch"
      aria-checked={on}
      aria-label={on ? 'Éteindre le module' : 'Activer le module'}
      className={clsx(
        'relative w-10 h-5 rounded-full transition-colors shrink-0',
        on ? 'bg-primary' : 'bg-gray-200',
        disabled && 'opacity-40 cursor-not-allowed',
      )}
    >
      <span
        className={clsx(
          'absolute top-0.5 w-4 h-4 rounded-full bg-white shadow transition-transform',
          on ? 'left-5' : 'left-0.5',
        )}
      />
    </button>
  )
}

export default function AdminModules() {
  const qc = useQueryClient()
  const [erreur, setErreur] = useState<string | null>(null)
  const [confirmation, setConfirmation] = useState<ModuleRow | null>(null)

  const { data: modules = [], isLoading } = useQuery<ModuleRow[]>({
    queryKey: ['admin-modules'],
    queryFn: () => axios.get('/api/modules').then(r => r.data),
  })

  const bascule = useMutation({
    mutationFn: ({ cle, actif }: { cle: string; actif: boolean }) =>
      axios.put(`/api/modules/${cle}`, { actif }),
    onSuccess: () => {
      setErreur(null)
      qc.invalidateQueries({ queryKey: ['admin-modules'] })
      // Le menu latéral lit /api/modules/actifs : sans cette invalidation,
      // l'entrée n'apparaîtrait qu'au rechargement de la page.
      qc.invalidateQueries({ queryKey: ['modules-actifs'] })
    },
    onError: (e: any) => setErreur(e?.response?.data?.detail ?? 'Bascule impossible.'),
  })

  const demander = (m: ModuleRow) => {
    // L'extinction est immédiate ; l'activation d'un module visible des lecteurs
    // passe par une confirmation, parce qu'elle modifie le catalogue public.
    if (!m.actif && m.public) { setConfirmation(m); return }
    bascule.mutate({ cle: m.cle, actif: !m.actif })
  }

  const nomDe = (cle: string) => modules.find(m => m.cle === cle)?.nom ?? cle

  return (
    <div className="p-8 max-w-3xl">
      <h1 className="text-2xl font-bold text-gray-900 mb-1">Modules optionnels</h1>
      <p className="text-sm text-gray-500 mb-6">
        Ces ensembles de fonctions ne concernent pas toutes les bibliothèques. Ils sont éteints
        à l'installation. Un module éteint ne s'affiche nulle part et ses adresses ne répondent
        pas : rien ne change tant que vous n'activez rien.
      </p>

      {erreur && (
        <div className="mb-5 flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3">
          <AlertTriangle size={15} className="text-amber-600 mt-0.5 shrink-0" />
          <span className="text-sm text-amber-800">{erreur}</span>
        </div>
      )}

      {isLoading && <p className="text-sm text-gray-400">Chargement…</p>}

      <div className="space-y-4">
        {modules.map(m => {
          const bloque = m.prerequis_manquants.length > 0 && !m.actif
          return (
            <div key={m.cle} className="bg-white rounded-xl border border-gray-100 shadow-sm">
              <div className="flex items-start gap-3 px-4 py-3.5 border-b border-gray-100">
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-sm font-semibold text-gray-900">{m.nom}</span>
                    {m.actif && (
                      <span className="inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full bg-green-50 text-green-700">
                        <Check size={11} /> actif
                      </span>
                    )}
                    {m.public && (
                      <span className="inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full bg-blue-50 text-blue-700">
                        <Eye size={11} /> visible des lecteurs
                      </span>
                    )}
                  </div>
                  <p className="text-sm text-gray-600 leading-relaxed mt-1">{m.resume}</p>
                  {m.prerequis.length > 0 && (
                    <p className="text-xs text-gray-400 mt-1.5">
                      S'appuie sur&nbsp;: {m.prerequis.map(nomDe).join(', ')}
                    </p>
                  )}
                </div>
                <Interrupteur
                  on={m.actif}
                  disabled={bloque || bascule.isPending}
                  onClick={() => demander(m)}
                />
              </div>

              {bloque && (
                <div className="flex items-start gap-2 px-4 py-2.5 bg-gray-50 border-b border-gray-100">
                  <Lock size={13} className="text-gray-400 mt-0.5 shrink-0" />
                  <span className="text-xs text-gray-500">
                    Activez d'abord&nbsp;: {m.prerequis_manquants.map(nomDe).join(', ')}.
                  </span>
                </div>
              )}

              <div className="px-4 py-3">
                <span className="text-xs font-semibold text-gray-400 uppercase tracking-wide">
                  Ce que le module ouvre
                </span>
                <ul className="mt-2 space-y-1.5">
                  {m.apporte.map(f => (
                    <li key={f} className="text-sm text-gray-600 leading-relaxed flex gap-2">
                      <ChevronRight size={13} className="text-primary mt-0.5 shrink-0" />
                      <span>{f}</span>
                    </li>
                  ))}
                </ul>
                <p className="text-xs text-gray-400 mt-3">
                  Paramètre&nbsp;: <code className="bg-gray-100 px-1.5 py-0.5 rounded font-mono">{m.cle_parametre}</code>
                </p>
              </div>
            </div>
          )
        })}
      </div>

      {confirmation && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4"
             role="dialog" aria-modal="true" aria-labelledby="titre-confirmation">
          <div className="bg-white rounded-2xl shadow-xl max-w-md w-full p-6">
            <h2 id="titre-confirmation" className="text-base font-semibold text-gray-900 mb-2">
              Activer «&nbsp;{confirmation.nom}&nbsp;»&nbsp;?
            </h2>
            <p className="text-sm text-gray-600 leading-relaxed mb-5">
              Ce module modifie aussi le catalogue public&nbsp;: les lecteurs verront les nouvelles
              fonctions dès l'activation. Vous pourrez l'éteindre à tout moment, et rien ne sera
              perdu.
            </p>
            <div className="flex justify-end gap-2">
              <button
                onClick={() => setConfirmation(null)}
                className="px-4 py-2 text-sm font-medium text-gray-600 hover:bg-gray-50 rounded-lg"
              >
                Annuler
              </button>
              <button
                onClick={() => {
                  bascule.mutate({ cle: confirmation.cle, actif: true })
                  setConfirmation(null)
                }}
                className="px-4 py-2 text-sm font-medium text-white bg-primary hover:opacity-90 rounded-lg"
              >
                Activer
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
