import { useId } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import { Sparkles, MessagesSquare, SlidersHorizontal, Check } from 'lucide-react'
import { usePreferencesIa, CLE_PREFERENCES_IA, PreferencesIa } from '../hooks/usePreferencesIa'

/**
 * Préférences du compte : réglage individuel des fonctions d'intelligence
 * artificielle.
 *
 * Le réglage général de l'établissement décide de ce qui est ouvert ; cette
 * page décide de ce que l'agent veut voir sur son poste. Elle ne peut donc que
 * restreindre : rallumer ici une fonction que l'établissement a fermée ne la
 * ferait pas réapparaître, et le serveur applique la même règle.
 */

interface Reglage {
  cle: keyof PreferencesIa
  titre: string
  Icone: typeof Sparkles
  description: string
  effet: string
}

const REGLAGES: Reglage[] = [
  {
    cle: 'suggestions',
    titre: 'Suggestions sémantiques',
    Icone: Sparkles,
    description:
      "Sous les résultats du catalogue, une liste de documents proches du sens de la recherche, "
      + "calculée par similarité vectorielle plutôt que par correspondance de mots.",
    effet:
      "Éteintes, elles disparaissent des écrans Catalogue et Recherche, et le calcul n'est plus "
      + "demandé au serveur pour vos requêtes.",
  },
  {
    cle: 'assistant',
    titre: 'Agent conversationnel',
    Icone: MessagesSquare,
    description:
      "Une question posée en langage courant, à laquelle la réponse est composée à partir des "
      + "seules notices et des seuls articles retrouvés, avec leurs sources.",
    effet:
      "Éteint, le champ de question disparaît de l'écran Recherche et l'accès vous est refusé "
      + "si vous appelez l'adresse directement.",
  },
]

export default function Preferences() {
  const uid = useId()
  const qc = useQueryClient()
  const { data, isLoading } = usePreferencesIa()

  const enregistrer = useMutation({
    mutationFn: (valeurs: Partial<PreferencesIa>) =>
      axios.put('/api/auth/preferences', valeurs).then(r => r.data),
    // La réponse du serveur fait autorité : elle est réinjectée dans le cache
    // partagé, ce qui met à jour les écrans déjà ouverts sans les recharger.
    onSuccess: (reponse: PreferencesIa) => qc.setQueryData(CLE_PREFERENCES_IA, reponse),
  })

  return (
    <div className="p-8 max-w-3xl">
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
          <SlidersHorizontal size={22} className="text-primary" />
          Préférences du compte
        </h1>
        <p className="text-sm text-gray-500 mt-1">
          Ces réglages ne valent que pour vous et n'affectent aucun autre agent.
        </p>
      </div>

      <section className="bg-white rounded-2xl shadow-card p-6" aria-labelledby={`${uid}-titre-ia`}>
        <h2 id={`${uid}-titre-ia`} className="font-semibold text-gray-800 mb-1">
          Fonctions d'intelligence artificielle
        </h2>
        <p className="text-sm text-gray-500 mb-5">
          L'établissement décide de ce qui est installé et ouvert. Vous décidez de ce que
          vous voulez voir. Une fonction fermée pour l'établissement le reste pour tout le
          monde : ce réglage ne peut que la retirer de votre interface.
        </p>

        {isLoading ? (
          <p className="text-sm text-gray-400">Chargement…</p>
        ) : (
          <div className="divide-y divide-gray-100">
            {REGLAGES.map(({ cle, titre, Icone, description, effet }) => {
              const identifiant = `${uid}-${cle}`
              const actif = data?.[cle] ?? true
              return (
                <div key={cle} className="flex items-start gap-4 py-4 first:pt-0 last:pb-0">
                  <span className="p-2 rounded-lg bg-primary/10 text-primary shrink-0">
                    <Icone size={16} />
                  </span>
                  <div className="flex-1 min-w-0">
                    <label htmlFor={identifiant} className="text-sm font-medium text-gray-800 cursor-pointer">
                      {titre}
                    </label>
                    <p className="text-sm text-gray-500 mt-1">{description}</p>
                    <p className="text-xs text-gray-400 mt-1">{effet}</p>
                  </div>
                  <input
                    id={identifiant}
                    type="checkbox"
                    checked={actif}
                    disabled={enregistrer.isPending}
                    onChange={e => enregistrer.mutate({ [cle]: e.target.checked } as Partial<PreferencesIa>)}
                    className="mt-1 h-4 w-4 shrink-0 accent-primary cursor-pointer disabled:cursor-wait"
                  />
                </div>
              )
            })}
          </div>
        )}

        <div className={clsx('mt-5 flex items-center gap-2 text-sm',
          enregistrer.isError ? 'text-red-600' : 'text-green-600',
          !enregistrer.isSuccess && !enregistrer.isError && 'invisible')}>
          <Check size={14} />
          {enregistrer.isError ? "Le réglage n'a pas pu être enregistré." : 'Réglage enregistré.'}
        </div>
      </section>
    </div>
  )
}
