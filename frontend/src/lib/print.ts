/**
 * Module d'impression dual-mode :
 * - Si QZ Tray est installé sur le poste → impression directe (pas de dialogue)
 * - Sinon → fallback window.print() classique (dialogue navigateur)
 *
 * La détection est automatique et transparente pour l'utilisateur.
 */
import qz from 'qz-tray'

// ── État interne ─────────────────────────────────────────────────────────────

let _qzAvailable: boolean | null = null   // null = pas encore testé
let _qzConnected = false
let _defaultPrinter: string | null = null

// ── Détection QZ Tray ────────────────────────────────────────────────────────

/** Teste si QZ Tray est joignable sur le poste (WebSocket localhost). */
async function detectQZ(): Promise<boolean> {
  if (_qzAvailable !== null) return _qzAvailable

  // Désactiver la vérification de signature (pas besoin en interne)
  qz.security.setCertificatePromise(() =>
    Promise.resolve('') // pas de certificat
  )
  qz.security.setSignaturePromise(() =>
    Promise.resolve('') // pas de signature
  )

  try {
    if (!qz.websocket.isActive()) {
      await qz.websocket.connect({ retries: 0, delay: 0 })
    }
    _qzConnected = true
    _qzAvailable = true

    // Récupérer l'imprimante par défaut
    try {
      _defaultPrinter = await qz.printers.getDefault()
    } catch {
      _defaultPrinter = null
    }
  } catch {
    _qzAvailable = false
    _qzConnected = false
  }

  return _qzAvailable
}

// ── Impression via QZ Tray (raw HTML → PDF → imprimante) ─────────────────────

async function printViaQZ(html: string): Promise<boolean> {
  if (!_qzConnected || !_defaultPrinter) return false

  try {
    const config = qz.configs.create(_defaultPrinter, {
      margins: { top: 0, right: 0, bottom: 0, left: 0 },
      units: 'mm',
      size: { width: 80, height: null },  // 80mm thermique, hauteur auto
      scaleContent: true,
    })

    const data = [{ type: 'html', format: 'plain', data: html }]
    await qz.print(config, data)
    return true
  } catch (err) {
    console.warn('[print] QZ Tray print failed, falling back', err)
    return false
  }
}

// ── Fallback window.print ────────────────────────────────────────────────────

function printViaWindow(html: string) {
  const w = window.open('', '_blank', 'width=620,height=900')
  if (!w) return
  w.document.write(html)
  w.document.close()
  w.focus()
  setTimeout(() => w.print(), 300)
}

// ── API publique ─────────────────────────────────────────────────────────────

/**
 * Imprime du HTML. Utilise QZ Tray si disponible (impression directe),
 * sinon ouvre la fenêtre d'impression du navigateur.
 */
export async function printTicket(html: string): Promise<void> {
  const hasQZ = await detectQZ()

  if (hasQZ) {
    const ok = await printViaQZ(html)
    if (ok) return
  }

  // Fallback
  printViaWindow(html)
}

/**
 * Indique si QZ Tray est disponible (pour afficher un indicateur dans l'UI).
 * Retourne null si pas encore testé.
 */
export function isQZAvailable(): boolean | null {
  return _qzAvailable
}

/**
 * Force un re-test de la disponibilité QZ Tray.
 */
export async function recheckQZ(): Promise<boolean> {
  _qzAvailable = null
  _qzConnected = false
  _defaultPrinter = null
  return detectQZ()
}

/**
 * Retourne le nom de l'imprimante par défaut détectée, ou null.
 */
export function getDefaultPrinter(): string | null {
  return _defaultPrinter
}

// Lancer la détection au chargement du module (non bloquant)
// Seul un poste d'agent cherche l'imprimante : le navigateur d'un lecteur ne doit pas appeler ce domaine.
if (typeof localStorage !== 'undefined' && localStorage.getItem('sigb_token')) detectQZ().catch(() => {})
