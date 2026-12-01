import { useSite } from '../contexts/SiteContext'

interface Props {
  id?: string
  valeur: number | string | null | undefined
  onChange: (site: number | null) => void
  // Libellé de l'option vide. Omis, l'agent doit choisir une bibliothèque.
  commun?: string
  className?: string
}

// Choix de la bibliothèque propriétaire d'un objet. Un agent limité ne voit que les siennes,
// et l'option « commun » disparaît pour lui : il ne crée rien pour tout le réseau.
export default function ChoixBibliotheque({ id, valeur, onChange, commun, className }: Props) {
  const { sitesAgent, perimetre } = useSite()
  const avecCommun = commun && !perimetre?.restreint
  return (
    <select id={id} value={valeur ?? ''} className={className}
      onChange={e => onChange(e.target.value ? Number(e.target.value) : null)}>
      {avecCommun && <option value="">{commun}</option>}
      {!avecCommun && !valeur && <option value="">Choisir une bibliothèque</option>}
      {sitesAgent.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
    </select>
  )
}
