/**
 * Désignation de l'entrée de menu que l'URL courante allume.
 *
 * Le menu allumait auparavant toute entrée dont le chemin préfixait l'URL. Deux
 * défauts en découlaient : sur /usagers/nouveau, « Usagers › Recherche »
 * (/usagers) et « Usagers › Inscription » (/usagers/nouveau) s'allumaient
 * ensemble ; et le chemin de base « /admin » du groupe Administration
 * s'allumait sur toutes les pages rangées sous /admin qui appartiennent à un
 * autre groupe, « Site public › Horaires » la première.
 *
 * Le départage retenu : une seule entrée gagne, celle dont le chemin couvre
 * l'URL sur la plus grande longueur.
 */

export interface CheminItem { to: string; _external?: boolean }
export interface CheminGroupe<I extends CheminItem = CheminItem> { items: I[]; basePaths?: string[] }

/**
 * Longueur sur laquelle `base` couvre `pathname`, ou -1 si elle ne le couvre pas.
 * La comparaison respecte la frontière de segment : « /admin » couvre
 * « /admin/horaires » mais pas « /administration ». Plus le score est élevé,
 * plus l'entrée désigne l'URL précisément.
 */
export function scoreChemin(base: string, pathname: string): number {
  const b = base.split('?')[0]
  if (b === '/') return pathname === '/' ? 1 : -1
  if (pathname === b) return b.length
  if (pathname.startsWith(b + '/')) return b.length
  return -1
}

export interface MenuActif<G> { to: string | null; group: G | null }

/**
 * Renvoie le chemin de l'unique entrée allumée et le groupe qui la porte.
 * Les entrées passent avant les chemins de base : à score égal, le menu allume
 * l'entrée précise et non le seul en-tête du groupe.
 */
export function calculerMenuActif<G extends CheminGroupe>(
  pathname: string,
  groups: G[],
  standalone: CheminItem[],
): MenuActif<G> {
  const candidats: { base: string; to: string | null; group: G | null }[] = []
  for (const item of standalone) {
    if (item._external) continue
    candidats.push({ base: item.to, to: item.to.split('?')[0], group: null })
  }
  for (const group of groups) {
    for (const item of group.items) {
      if (item._external) continue
      candidats.push({ base: item.to, to: item.to.split('?')[0], group })
    }
    for (const base of group.basePaths ?? []) {
      candidats.push({ base, to: null, group })
    }
  }

  let meilleur = -1
  let retenu: MenuActif<G> = { to: null, group: null }
  for (const c of candidats) {
    const score = scoreChemin(c.base, pathname)
    if (score > meilleur) {
      meilleur = score
      retenu = { to: c.to, group: c.group }
    }
  }
  return retenu
}
