/**
 * Signal sonore du guichet. Le réseau l'autorise par un réglage, et chaque poste peut le couper :
 * un poste placé en salle de lecture n'a pas à sonner.
 */
const CLE_POSTE = 'guichet_signal_coupe'

export function signalCoupe(): boolean {
  try { return localStorage.getItem(CLE_POSTE) === '1' } catch { return false }
}
export function couperSignal(coupe: boolean) {
  try { localStorage.setItem(CLE_POSTE, coupe ? '1' : '0') } catch { /* poste sans stockage */ }
}

let contexte: AudioContext | null = null
let dernierJeu: { genre: string; duree: number } | null = null
export function dernierSignal() { return dernierJeu }

const MOTIFS: Record<string, number[]> = { alerte: [880, 660], erreur: [330, 330, 330], info: [740] }

export function emettreSignal(genre: 'alerte' | 'erreur' | 'info' = 'alerte') {
  if (signalCoupe()) return
  const notes = MOTIFS[genre]
  dernierJeu = { genre, duree: notes.length * 0.16 }
  ;(window as any).__dernierSignal = dernierJeu
  try {
    contexte = contexte ?? new AudioContext()
    notes.forEach((frequence, i) => {
      const o = contexte!.createOscillator(); const g = contexte!.createGain()
      o.frequency.value = frequence; g.gain.value = 0.08
      o.connect(g); g.connect(contexte!.destination)
      const debut = contexte!.currentTime + i * 0.16
      o.start(debut); o.stop(debut + 0.13)
    })
  } catch { /* poste sans sortie audio : l'alerte reste visible */ }
}
