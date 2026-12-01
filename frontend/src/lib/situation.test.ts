/**
 * Essais de la situation financière du lecteur.
 * Exécution : node src/lib/situation.test.ts (Node lit les types nativement).
 */
import {
  graviteSituation, libelleAmendes, libellePorteMonnaie,
  libelleSuspension, resumeCourt, soldeADecouvert,
  type SituationUsager,
} from './situation.ts'

let echecs = 0
let reussites = 0

// Intl place une espace fine insécable devant l'euro. La comparaison ramène
// toutes les espaces à l'espace ordinaire, sinon l'essai dépend de la version
// des données de locale embarquées.
function normaliser(valeur: unknown): unknown {
  return typeof valeur === 'string' ? valeur.replace(/[   ]/g, ' ') : valeur
}

function verifier(intitule: string, obtenu: unknown, attendu: unknown): void {
  if (normaliser(obtenu) === normaliser(attendu)) {
    reussites += 1
  } else {
    echecs += 1
    console.error(`ÉCHEC : ${intitule}\n   attendu : ${JSON.stringify(attendu)}\n   obtenu  : ${JSON.stringify(obtenu)}`)
  }
}

function situation(modifications: Partial<SituationUsager> = {}): SituationUsager {
  return {
    total_amendes: 0,
    nb_amendes: 0,
    solde_portefeuille: 0,
    suspension_active: null,
    bloque: false,
    ...modifications,
  }
}

/* ---- montants et pluriel ---- */

verifier(
  'un compte sans dette le dit en une phrase',
  libelleAmendes(situation()),
  'Aucune amende en cours',
)

verifier(
  'une amende unique reste au singulier',
  libelleAmendes(situation({ nb_amendes: 1, total_amendes: 1.5 })),
  '1 amende en cours : 1,50 €',
)

verifier(
  'plusieurs amendes portent le pluriel et le total',
  libelleAmendes(situation({ nb_amendes: 3, total_amendes: 4.5 })),
  '3 amendes en cours : 4,50 €',
)

verifier(
  'le montant garde la virgule décimale et les deux décimales',
  libelleAmendes(situation({ nb_amendes: 2, total_amendes: 12 })),
  '2 amendes en cours : 12,00 €',
)

verifier(
  'le solde du porte-monnaie figure même à zéro',
  libellePorteMonnaie(situation()),
  'Porte-monnaie : 0,00 €',
)

verifier(
  'un porte-monnaie créditeur affiche son montant',
  libellePorteMonnaie(situation({ solde_portefeuille: 12.4 })),
  'Porte-monnaie : 12,40 €',
)

verifier(
  'un découvert reste signalé comme tel',
  soldeADecouvert(situation({ solde_portefeuille: -3.2 })),
  true,
)

verifier(
  'un solde nul ne passe pas pour un découvert',
  soldeADecouvert(situation()),
  false,
)

/* ---- suspension ---- */

verifier(
  'un compte ouvert ne produit aucune mention de suspension',
  libelleSuspension(situation()),
  null,
)

verifier(
  'la suspension se lit avec sa date de fin en français',
  libelleSuspension(situation({
    suspension_active: { id: 8, date_fin: '2026-10-31', motif: 'Retard de 4 jours' },
    bloque: true,
  })),
  "Compte suspendu jusqu'au 31/10/2026",
)

/* ---- degré d'alerte ---- */

verifier(
  'un compte sans dette ni suspension reste neutre',
  graviteSituation(situation()),
  'neutre',
)

verifier(
  'une dette sans suspension avertit',
  graviteSituation(situation({ nb_amendes: 2, total_amendes: 4.5 })),
  'alerte',
)

verifier(
  'une suspension bloque, dette ou pas',
  graviteSituation(situation({
    suspension_active: { id: 8, date_fin: '2026-10-31', motif: null },
    bloque: true,
  })),
  'bloquant',
)

verifier(
  'le blocage annoncé par le serveur suffit à passer au rouge',
  graviteSituation(situation({ bloque: true })),
  'bloquant',
)

/* ---- ligne de la banque de prêt ---- */

verifier(
  'la ligne de guichet réunit dette et porte-monnaie',
  resumeCourt(situation({ nb_amendes: 3, total_amendes: 4.5, solde_portefeuille: 12 })),
  '3 amendes en cours : 4,50 € · Porte-monnaie : 12,00 €',
)

verifier(
  'la suspension complète la ligne quand elle existe',
  resumeCourt(situation({
    nb_amendes: 1, total_amendes: 2, solde_portefeuille: -2,
    suspension_active: { id: 8, date_fin: '2026-10-31', motif: 'Retard de 4 jours' },
    bloque: true,
  })),
  "1 amende en cours : 2,00 € · Porte-monnaie : -2,00 € · Compte suspendu jusqu'au 31/10/2026",
)

verifier(
  'un lecteur en règle occupe une ligne sobre',
  resumeCourt(situation()),
  'Aucune amende en cours · Porte-monnaie : 0,00 €',
)

console.log(`${reussites} essai(s) réussi(s), ${echecs} échec(s)`)
// Une exception suffit à rendre un code de sortie non nul, sans réclamer les
// types de Node que le projet n'installe pas.
if (echecs > 0) throw new Error(`${echecs} essai(s) en échec`)
