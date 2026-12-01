/**
 * Localisation d'un exemplaire : celle du rayon et celle du jour.
 *
 * Un exemplaire parti en exposition, en salle de lecture surveillée ou en
 * réserve garde sa localisation permanente et porte en plus une localisation
 * temporaire assortie d'une échéance. Trois pages ont besoin de trancher entre
 * les deux : la fiche d'exemplaire, la recherche professionnelle et le
 * catalogue public : et elles doivent trancher pareil, sans quoi un agent
 * lirait « Magasin » là où le lecteur lit « Vitrine ».
 *
 * Les règles tiennent ici, hors des composants, pour que les essais les
 * vérifient sans monter de navigateur.
 */

// Extension explicite : les essais de ce module tournent sous Node, qui exige
// le chemin complet, alors que Vite accepte les deux formes.
import { dateFr } from './format.ts'

export interface LocalisationExemplaire {
  localisation?: string | null
  localisation_temporaire?: string | null
  localisation_temporaire_fin?: string | null
}

/** Systèmes de cotation servis par `GET /api/exemplaires/refs/types-cote`. */
export interface TypeCote {
  code: string
  libelle: string
  abrege: string
}

/**
 * Le déplacement provisoire vaut-il encore ?
 *
 * Une localisation temporaire sans échéance dure jusqu'à ce qu'un agent la
 * lève : c'est le cas d'un chantier dont personne ne connaît le terme. Le
 * dernier jour compte encore, comme une date de retour de prêt.
 */
export function deplacementEnCours(
  exemplaire: LocalisationExemplaire,
  aujourdhui: string = new Date().toISOString().slice(0, 10),
): boolean {
  const temporaire = (exemplaire.localisation_temporaire ?? '').trim()
  if (!temporaire) return false
  const fin = (exemplaire.localisation_temporaire_fin ?? '').slice(0, 10)
  if (!fin) return true
  return fin >= aujourdhui
}

/** Localisation où le document se trouve aujourd'hui. */
export function localisationDuJour(
  exemplaire: LocalisationExemplaire,
  aujourdhui?: string,
): string {
  if (deplacementEnCours(exemplaire, aujourdhui)) {
    return (exemplaire.localisation_temporaire ?? '').trim()
  }
  return (exemplaire.localisation ?? '').trim()
}

/**
 * Phrase du bandeau posé sur la fiche d'un exemplaire déplacé.
 *
 * Rend une chaîne vide quand l'exemplaire est à sa place : le composant appelant
 * n'affiche alors aucun bandeau.
 */
export function mentionDeplacement(
  exemplaire: LocalisationExemplaire,
  aujourdhui?: string,
): string {
  if (!deplacementEnCours(exemplaire, aujourdhui)) return ''
  const ou = (exemplaire.localisation_temporaire ?? '').trim()
  const rayon = (exemplaire.localisation ?? '').trim()
  const fin = (exemplaire.localisation_temporaire_fin ?? '').slice(0, 10)
  const retour = rayon ? ` puis retour en ${rayon}` : ''
  if (!fin) return `Déplacé en ${ou}, sans date de retour prévue`
  return `Déplacé en ${ou} jusqu'au ${dateFr(fin)}${retour}`
}

/** Libellé d'un système de cotation, ou tiret cadratin si le champ est vide. */
export function libelleTypeCote(code: string | null | undefined, types: TypeCote[]): string {
  if (!code) return ''
  const trouve = types.find(t => t.code === code)
  return trouve ? trouve.libelle : code
}

/**
 * Forme abrégée, pour une colonne de tableau ou une facette.
 *
 * « Classification de la National Library of Medicine » occupe trois lignes dans
 * une colonne et chasse le reste de la ligne hors de l'écran ; « NLM » tient.
 */
export function abregeTypeCote(code: string | null | undefined, types: TypeCote[]): string {
  if (!code) return ''
  const trouve = types.find(t => t.code === code)
  return trouve ? trouve.abrege : code
}
