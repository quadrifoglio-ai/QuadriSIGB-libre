/**
 * Formatage des dates, des nombres et des montants selon les usages français.
 *
 * Le serveur renvoie les dates au format ISO : « 2026-10-31 » pour une date
 * seule, « 2026-10-31T09:12:00 » pour un horodatage. L'écran attend
 * « 31/10/2026 ». Une date seule garde un traitement purement textuel : la
 * construire par `new Date('2026-10-31')` la place à minuit UTC et décale
 * l'affichage d'un jour dans les fuseaux situés à l'ouest de Greenwich.
 */

const ISO_DATE = /^(\d{4})-(\d{2})-(\d{2})$/

/** Date seule : « 31/10/2026 ». */
export function dateFr(valeur: string | null | undefined, repli = ''): string {
  if (!valeur) return repli
  const texte = String(valeur).trim()
  const iso = ISO_DATE.exec(texte)
  if (iso) return `${iso[3]}/${iso[2]}/${iso[1]}`
  const d = new Date(texte.replace(' ', 'T'))
  if (Number.isNaN(d.getTime())) return texte
  return d.toLocaleDateString('fr-FR')
}

/** Date et heure : « 31/10/2026 09:12 ». */
export function dateHeureFr(valeur: string | null | undefined, repli = ''): string {
  if (!valeur) return repli
  const texte = String(valeur).trim()
  if (ISO_DATE.test(texte)) return dateFr(texte, repli)
  const d = new Date(texte.replace(' ', 'T'))
  if (Number.isNaN(d.getTime())) return texte
  return d.toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })
}

/** Nombre décimal : « 2,35 ». Le nombre de décimales reste imposé. */
export function nombreFr(valeur: number | string | null | undefined, decimales = 2): string {
  const n = Number(valeur ?? 0)
  if (!Number.isFinite(n)) return ''
  return n.toLocaleString('fr-FR', {
    minimumFractionDigits: decimales,
    maximumFractionDigits: decimales,
  })
}

/**
 * Montant en euros : « 2,35 € ». Une devise inconnue de l'environnement fait
 * lever Intl, d'où le repli sur le nombre suivi du code.
 */
export function montantFr(valeur: number | string | null | undefined, devise = 'EUR'): string {
  const n = Number(valeur ?? 0)
  const sur = Number.isFinite(n) ? n : 0
  try {
    return new Intl.NumberFormat('fr-FR', { style: 'currency', currency: devise }).format(sur)
  } catch {
    return `${nombreFr(sur)} ${devise}`
  }
}
