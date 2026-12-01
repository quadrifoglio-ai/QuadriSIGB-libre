/**
 * Situation financière d'un lecteur : amendes en cours, porte-monnaie et
 * suspension.
 *
 * La route `GET /api/amendes/usager/{id}/situation` renvoie ces indications
 * d'un seul bloc. Deux pages les montrent à l'agent : le dossier du lecteur et
 * la banque de prêt. Les phrases restent ici, hors des composants, pour que les
 * deux pages emploient les mêmes mots et pour que les essais vérifient le texte
 * sans monter de navigateur.
 */

// Extension explicite : les essais de ce module tournent sous Node, qui exige
// le chemin complet, alors que Vite accepte les deux formes.
import { dateFr, montantFr } from './format.ts'

export interface SuspensionActive {
  id: number
  date_fin: string
  motif: string | null
}

export interface SituationUsager {
  total_amendes: number
  nb_amendes: number
  solde_portefeuille: number
  suspension_active: SuspensionActive | null
  bloque: boolean
}

/**
 * Degré d'alerte, qui commande la couleur du bandeau.
 *
 * La suspension bloque le prêt côté serveur : elle passe donc au rouge, comme
 * un marqueur bloquant. Une dette sans suspension avertit seulement, en ambre,
 * comme un marqueur ordinaire. Le reste garde le gris des indications neutres.
 */
export type GraviteSituation = 'bloquant' | 'alerte' | 'neutre'

export function graviteSituation(situation: SituationUsager): GraviteSituation {
  if (situation.bloque || situation.suspension_active) return 'bloquant'
  if (situation.nb_amendes > 0 || situation.total_amendes > 0) return 'alerte'
  return 'neutre'
}

/** « 3 amendes en cours : 4,50 € », ou le constat qu'il n'y en a aucune. */
export function libelleAmendes(situation: SituationUsager): string {
  const nb = situation.nb_amendes
  if (nb <= 0 && situation.total_amendes <= 0) return 'Aucune amende en cours'
  const pluriel = nb > 1 ? 's' : ''
  return `${nb} amende${pluriel} en cours : ${montantFr(situation.total_amendes)}`
}

/** « Porte-monnaie : 12,00 € ». Le solde figure même à zéro : l'agent le lit. */
export function libellePorteMonnaie(situation: SituationUsager): string {
  return `Porte-monnaie : ${montantFr(situation.solde_portefeuille)}`
}

/** Un porte-monnaie à découvert appelle le rouge, comme au dossier. */
export function soldeADecouvert(situation: SituationUsager): boolean {
  return Number(situation.solde_portefeuille) < 0
}

/** « Compte suspendu jusqu'au 31/10/2026 », ou rien si le compte reste ouvert. */
export function libelleSuspension(situation: SituationUsager): string | null {
  const suspension = situation.suspension_active
  if (!suspension) return null
  return `Compte suspendu jusqu'au ${dateFr(suspension.date_fin)}`
}

/**
 * La ligne unique de la banque de prêt. L'agent lit la carte du lecteur et voit
 * du même coup ce qu'il doit, ce qui reste sur son porte-monnaie et la date à
 * laquelle sa suspension prend fin.
 */
export function resumeCourt(situation: SituationUsager): string {
  const parties = [libelleAmendes(situation), libellePorteMonnaie(situation)]
  const suspension = libelleSuspension(situation)
  if (suspension) parties.push(suspension)
  return parties.join(' · ')
}
