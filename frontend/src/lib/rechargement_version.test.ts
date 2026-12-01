/**
 * Tests du rechargement après une mise en ligne.
 * Exécution : node src/lib/rechargement_version.test.ts (Node lit les types nativement).
 */
import { CLE_RECHARGEMENT, installerRechargementApresMiseEnLigne } from './rechargement_version.ts'

let echecs = 0
let reussites = 0

function verifier(intitule: string, obtenu: unknown, attendu: unknown): void {
  if (JSON.stringify(obtenu) === JSON.stringify(attendu)) {
    reussites += 1
  } else {
    echecs += 1
    console.error(`ÉCHEC : ${intitule}\n   attendu : ${JSON.stringify(attendu)}\n   obtenu  : ${JSON.stringify(obtenu)}`)
  }
}

function fenetreDeBanc(stockageRefuse = false) {
  const ecouteurs: Record<string, (e: Event) => void> = {}
  const valeurs: Record<string, string> = {}
  const fenetre = {
    rechargements: 0,
    valeurs,
    addEventListener: (type: string, ecouteur: (e: Event) => void) => { ecouteurs[type] = ecouteur },
    location: { reload: () => { fenetre.rechargements += 1 } },
    sessionStorage: {
      getItem: (cle: string) => { if (stockageRefuse) throw new Error('refusé'); return valeurs[cle] ?? null },
      setItem: (cle: string, v: string) => { if (stockageRefuse) throw new Error('refusé'); valeurs[cle] = v },
    },
    emettre: () => {
      let empeche = false
      ecouteurs['vite:preloadError']?.({ preventDefault: () => { empeche = true } } as unknown as Event)
      return empeche
    },
  }
  return fenetre
}

let maintenant = 1_000_000
const f = fenetreDeBanc()
installerRechargementApresMiseEnLigne(f, () => maintenant)
verifier('un morceau introuvable recharge l\'onglet', [f.emettre(), f.rechargements], [true, 1])
verifier('le moment du rechargement est noté', f.valeurs[CLE_RECHARGEMENT], String(maintenant))
maintenant += 5_000
verifier('un second échec rapproché ne recharge pas : pas de boucle', [f.emettre(), f.rechargements], [false, 1])
maintenant += 40_000
verifier('passé le délai, une nouvelle mise en ligne recharge de nouveau', [f.emettre(), f.rechargements], [true, 2])

const sansStockage = fenetreDeBanc(true)
installerRechargementApresMiseEnLigne(sansStockage, () => maintenant)
verifier('stockage refusé : on recharge quand même', [sansStockage.emettre(), sansStockage.rechargements], [true, 1])

console.log(`${reussites} réussite(s), ${echecs} échec(s)`)
if (echecs > 0) (globalThis as any).process.exit(1)
