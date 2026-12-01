import { useSite } from '../contexts/SiteContext'

interface Props {
  valeur: number[]
  onChange: (sites: number[]) => void
  aide?: string
}

// Bibliothèques auxquelles un compte ou un profil donne accès. Rien de coché : tout le réseau.
export default function ChoixSites({ valeur, onChange, aide }: Props) {
  const { sites } = useSite()
  const basculer = (id: number, coche: boolean) =>
    onChange(coche ? [...valeur, id] : valeur.filter(v => v !== id))

  return (
    <fieldset>
      <legend className="text-xs font-medium text-gray-600 block mb-1">Bibliothèques accessibles</legend>
      <div className="grid grid-cols-2 gap-1 max-h-40 overflow-auto border border-gray-200 rounded-lg p-2">
        {sites.map(s => (
          <label key={s.id} className="flex items-center gap-2 text-sm text-gray-700 cursor-pointer">
            <input type="checkbox" checked={valeur.includes(s.id)}
              onChange={e => basculer(s.id, e.target.checked)} className="rounded" />
            {s.nom}
          </label>
        ))}
      </div>
      <p className="text-[11px] text-gray-400 mt-1">
        {aide ?? "Sans case cochée, le compte couvre tout le réseau. Un administrateur général couvre toujours tout le réseau."}
      </p>
    </fieldset>
  )
}
