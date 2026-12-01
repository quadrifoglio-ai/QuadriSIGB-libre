import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'

/*
 * Colonnes réglables dans tous les tableaux de l'interface professionnelle.
 *
 * La coquille appelle ce crochet une fois. Il surveille la page, repère chaque
 * tableau muni d'un en-tête et pose au bord droit de chaque cellule d'en-tête une
 * poignée : on la tire à la souris, on la règle au clavier par les flèches, un
 * double clic rend au tableau sa disposition d'origine. Tant que l'agent ne touche
 * à rien, le tableau garde sa mise en page automatique ; au premier réglage, les
 * largeurs affichées sont figées et le tableau passe en disposition fixe. Le
 * navigateur de l'agent mémorise les largeurs par page et par tableau.
 *
 * Un tableau qui règle lui-même ses colonnes porte l'attribut
 * data-colonnes-reglables et reste à l'écart.
 */

const LARGEUR_MIN = 40
const PAS_CLAVIER = 16
const MARQUE = 'data-poignee-colonne'

type Etat = { cle: string; cellules: HTMLTableCellElement[] }
const etats = new WeakMap<HTMLTableElement, Etat>()

function lire(cle: string): number[] | null {
  try {
    const brut = localStorage.getItem(cle)
    return brut ? JSON.parse(brut) : null
  } catch {
    return null
  }
}

function ecrire(cle: string, largeurs: number[] | null) {
  try {
    if (largeurs) localStorage.setItem(cle, JSON.stringify(largeurs))
    else localStorage.removeItem(cle)
  } catch {
    // Navigation privée ou stockage bloqué : le réglage vaut pour la séance.
  }
}

function cellulesEnTete(table: HTMLTableElement): HTMLTableCellElement[] | null {
  const ligne = table.tHead?.rows[table.tHead.rows.length - 1]
  if (!ligne || ligne.cells.length < 2) return null
  const cellules = Array.from(ligne.cells)
  // Une cellule qui couvre plusieurs colonnes rendrait les largeurs ambiguës.
  if (cellules.some(c => c.colSpan > 1)) return null
  return cellules
}

function cleDuTableau(chemin: string, table: HTMLTableElement, cellules: HTMLTableCellElement[]) {
  // Les identifiants dans l'adresse ne distinguent pas les tableaux : une fiche
  // d'usager en vaut une autre. Les intitulés des colonnes, eux, les distinguent.
  const page = chemin.replace(/\/\d+(?=\/|$)/g, '/:id')
  const rang = Array.from(document.querySelectorAll('main table')).indexOf(table)
  const intitules = cellules.map(c => (c.textContent || '').trim().slice(0, 20)).join('|')
  return `colonnes:${page}:${rang}:${intitules}`
}

function appliquer(table: HTMLTableElement, cellules: HTMLTableCellElement[], largeurs: number[]) {
  table.style.tableLayout = 'fixed'
  table.style.minWidth = `${largeurs.reduce((a, b) => a + b, 0)}px`
  cellules.forEach((c, i) => { c.style.width = `${largeurs[i]}px` })
  const parent = table.parentElement
  if (parent && getComputedStyle(parent).overflowX === 'hidden') parent.style.overflowX = 'auto'
}

function retablir(table: HTMLTableElement, cellules: HTMLTableCellElement[]) {
  table.style.tableLayout = ''
  table.style.minWidth = ''
  cellules.forEach(c => { c.style.width = '' })
}

function largeursAffichees(cellules: HTMLTableCellElement[]) {
  return cellules.map(c => Math.max(LARGEUR_MIN, Math.round(c.getBoundingClientRect().width)))
}

function regler(table: HTMLTableElement, rang: number, largeur: number) {
  const etat = etats.get(table)
  if (!etat) return
  const largeurs = lire(etat.cle) ?? largeursAffichees(etat.cellules)
  largeurs[rang] = Math.max(LARGEUR_MIN, Math.round(largeur))
  appliquer(table, etat.cellules, largeurs)
  ecrire(etat.cle, largeurs)
}

function poignee(table: HTMLTableElement, cellule: HTMLTableCellElement, rang: number) {
  const libelle = (cellule.textContent || '').trim() || `n° ${rang + 1}`
  const p = document.createElement('span')
  p.setAttribute(MARQUE, '')
  p.setAttribute('role', 'separator')
  p.setAttribute('aria-orientation', 'vertical')
  p.setAttribute('aria-label', `Largeur de la colonne ${libelle}`)
  // Une poignée atteignable au clavier annonce sa valeur courante : la largeur en pixels.
  const annoncer = () => p.setAttribute('aria-valuenow', String(Math.round(cellule.getBoundingClientRect().width)))
  p.setAttribute('aria-valuemin', '0')
  p.setAttribute('aria-valuemax', '4000')
  annoncer()
  p.addEventListener('focus', annoncer)
  p.tabIndex = 0
  p.title = "Tirer pour élargir ; double clic pour revenir à la disposition d'origine"
  p.className = 'poignee-colonne'
  p.addEventListener('pointerdown', e => {
    e.preventDefault()
    e.stopPropagation()
    const depart = e.clientX
    const initiale = cellule.getBoundingClientRect().width
    const bouger = (ev: PointerEvent) => { regler(table, rang, initiale + ev.clientX - depart); annoncer() }
    const lacher = () => {
      window.removeEventListener('pointermove', bouger)
      window.removeEventListener('pointerup', lacher)
      document.body.style.cursor = ''
    }
    document.body.style.cursor = 'col-resize'
    window.addEventListener('pointermove', bouger)
    window.addEventListener('pointerup', lacher)
  })
  p.addEventListener('click', e => e.stopPropagation())
  p.addEventListener('keydown', e => {
    if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return
    e.preventDefault()
    e.stopPropagation()
    const actuelle = cellule.getBoundingClientRect().width
    regler(table, rang, actuelle + (e.key === 'ArrowRight' ? PAS_CLAVIER : -PAS_CLAVIER))
    annoncer()
  })
  p.addEventListener('dblclick', e => {
    e.stopPropagation()
    const etat = etats.get(table)
    if (!etat) return
    ecrire(etat.cle, null)
    retablir(table, etat.cellules)
  })
  return p
}

function equiper(table: HTMLTableElement, chemin: string) {
  if (table.hasAttribute('data-colonnes-reglables')) return
  const cellules = cellulesEnTete(table)
  if (!cellules) return
  const deja = etats.get(table)
  const intactes = deja && deja.cellules.length === cellules.length
    && deja.cellules.every((c, i) => c === cellules[i] && c.querySelector(`[${MARQUE}]`))
  if (intactes) return
  const cle = cleDuTableau(chemin, table, cellules)
  etats.set(table, { cle, cellules })
  cellules.forEach((c, i) => {
    if (c.querySelector(`[${MARQUE}]`)) return
    if (getComputedStyle(c).position === 'static') c.style.position = 'relative'
    c.appendChild(poignee(table, c, i))
  })
  const memorisees = lire(cle)
  if (memorisees && memorisees.length === cellules.length) appliquer(table, cellules, memorisees)
}

export function useColonnesReglablesPartout() {
  const { pathname } = useLocation()
  useEffect(() => {
    let prevu = 0
    const parcourir = () => {
      prevu = 0
      document.querySelectorAll<HTMLTableElement>('main table').forEach(t => equiper(t, pathname))
    }
    const planifier = () => { if (!prevu) prevu = requestAnimationFrame(parcourir) }
    parcourir()
    const observateur = new MutationObserver(planifier)
    const main = document.querySelector('main')
    if (main) observateur.observe(main, { childList: true, subtree: true })
    return () => { observateur.disconnect(); if (prevu) cancelAnimationFrame(prevu) }
  }, [pathname])
}
