/**
 * Situation financière d'un lecteur, telle que l'agent la lit.
 *
 * Deux formes, un seul texte : le dossier du lecteur déplie les trois
 * indications sur trois lignes, la banque de prêt les réunit en une ligne posée
 * à côté des marqueurs et des messages de circulation. Les couleurs reprennent
 * celles des marqueurs : rouge pour ce qui bloque le prêt, ambre pour ce qui
 * avertit, gris pour ce qui informe.
 */

import { AlertTriangle, Wallet } from 'lucide-react'
import { clsx } from 'clsx'
import {
  graviteSituation, libelleAmendes, libellePorteMonnaie, libelleSuspension,
  resumeCourt, soldeADecouvert,
  type GraviteSituation, type SituationUsager,
} from '../lib/situation'

const COULEURS: Record<GraviteSituation, string> = {
  bloquant: 'bg-red-50 border border-red-200 text-red-700',
  alerte:   'bg-amber-50 border border-amber-200 text-amber-700',
  neutre:   'bg-gray-50 border border-gray-100 text-gray-500',
}

export default function SituationFinanciere({ situation, variante }: {
  /** `null` tant que la réponse n'est pas là, « indisponible » si elle a échoué. */
  situation: SituationUsager | 'indisponible' | null
  variante: 'dossier' | 'guichet'
}) {
  if (situation === null) return null

  // Une réponse manquante ne passe pas pour un lecteur en règle : l'agent doit
  // savoir qu'il lui manque une information, pas croire qu'il n'y a rien à dire.
  if (situation === 'indisponible') {
    return (
      <p className="flex items-center gap-1.5 text-xs text-gray-400">
        <AlertTriangle size={11} className="shrink-0" />
        Situation financière indisponible
      </p>
    )
  }

  const gravite = graviteSituation(situation)
  const suspension = libelleSuspension(situation)
  const motif = situation.suspension_active?.motif

  // Un lecteur en règle occupe une ligne discrète, sans cadre ni couleur.
  if (gravite === 'neutre') {
    return (
      <p className="flex items-center gap-1.5 text-xs text-gray-400">
        <Wallet size={11} className="shrink-0" />
        {resumeCourt(situation)}
      </p>
    )
  }

  if (variante === 'guichet') {
    return (
      <div className={clsx('flex items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium',
        COULEURS[gravite])}>
        <AlertTriangle size={12} className="shrink-0" />
        {resumeCourt(situation)}
      </div>
    )
  }

  return (
    <div className={clsx('flex items-start gap-3 rounded-lg px-4 py-3', COULEURS[gravite])}>
      <AlertTriangle size={14} className="mt-0.5 shrink-0" />
      <div className="flex-1 space-y-0.5">
        <p className="text-sm font-medium">{libelleAmendes(situation)}</p>
        <p className={clsx('text-xs', soldeADecouvert(situation) ? 'font-medium' : 'opacity-80')}>
          {libellePorteMonnaie(situation)}
        </p>
        {suspension && (
          <p className="text-xs font-medium">
            {suspension}{motif ? ` : ${motif}` : ''}
          </p>
        )}
      </div>
    </div>
  )
}
