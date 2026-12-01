/**
 * Tests de la désignation de l'entrée de menu active.
 * Exécution : node src/lib/menu_actif.test.ts (Node lit les types nativement).
 */
import { calculerMenuActif, scoreChemin } from './menu_actif.ts'

let echecs = 0
function verifier(intitule: string, obtenu: unknown, attendu: unknown) {
  const ok = JSON.stringify(obtenu) === JSON.stringify(attendu)
  if (!ok) {
    echecs++
    console.error(`ÉCHEC ${intitule}\n  attendu : ${JSON.stringify(attendu)}\n  obtenu  : ${JSON.stringify(obtenu)}`)
  } else {
    console.log(`ok   ${intitule}`)
  }
}

// Reproduction du menu réel sur les deux points litigieux.
const usagers = {
  label: 'Usagers',
  basePaths: ['/usagers', '/amendes'],
  items: [
    { to: '/usagers' },
    { to: '/usagers/nouveau' },
    { to: '/amendes' },
  ],
}
const sitePublic = {
  label: 'Site public',
  basePaths: ['/pages', '/admin/site-public', '/admin/personnalisation', '/admin/horaires'],
  items: [
    { to: '/pages' },
    { to: '/admin/horaires' },
    { to: '/admin/personnalisation' },
  ],
}
const administration = {
  label: 'Administration',
  basePaths: ['/admin'],
  items: [
    { to: '/admin/utilisateurs' },
    { to: '/admin/parametres' },
  ],
}
const groupes = [usagers, sitePublic, administration]
const standalone = [{ to: '/dashboard' }, { to: '/admin/grilles' }]

const actif = (chemin: string) => {
  const r = calculerMenuActif(chemin, groupes, standalone)
  return { to: r.to, group: r.group?.label ?? null }
}

// La frontière de segment.
verifier('« /admin » couvre « /admin/horaires »', scoreChemin('/admin', '/admin/horaires'), 6)
verifier('« /admin » ne couvre pas « /administration »', scoreChemin('/admin', '/administration'), -1)
verifier('« /usagers » couvre « /usagers » exactement', scoreChemin('/usagers', '/usagers'), 8)

// Le défaut relevé sur la page d'inscription : deux entrées allumées ensemble.
verifier("la page d'inscription n'allume que « Inscription »",
  actif('/usagers/nouveau'), { to: '/usagers/nouveau', group: 'Usagers' })
verifier('la fiche d\'un usager allume « Recherche »',
  actif('/usagers/42'), { to: '/usagers', group: 'Usagers' })

// Le défaut relevé sur la page des horaires et fermetures : le groupe
// Administration s'allumait en plus de « Site public › Horaires ».
verifier('les horaires et fermetures allument « Site public › Horaires »',
  actif('/admin/horaires'), { to: '/admin/horaires', group: 'Site public' })
verifier('une page d\'administration allume bien Administration',
  actif('/admin/utilisateurs'), { to: '/admin/utilisateurs', group: 'Administration' })
verifier('une page rangée sous /admin sans entrée propre reste au groupe le plus précis',
  actif('/admin/parametres/avance'), { to: '/admin/parametres', group: 'Administration' })

// Les entrées hors groupe.
verifier('le tableau de bord allume son entrée, sans groupe',
  actif('/dashboard'), { to: '/dashboard', group: null })
verifier('une URL inconnue n\'allume rien',
  actif('/inconnu'), { to: null, group: null })

if (echecs > 0) {
  // Une exception suffit à faire sortir Node en code non nul, sans dépendre des
  // types de Node que le projet frontend ne charge pas.
  throw new Error(`${echecs} test(s) en échec`)
}
console.log('\nTous les tests passent.')
