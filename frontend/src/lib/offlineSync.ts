/**
 * Restitution des opérations du mode de secours quand le service revient.
 * Le serveur les rejoue dans l'ordre, à leur date d'origine, et conserve un rapport.
 */
import axios from 'axios'
import { getPretsPending, updatePretSecours, cleanupDone } from './offlineDb'

export async function replayPretsSecours(): Promise<{ done: number; conflicts: number; remaining: number; rapportId?: number }> {
  const pending = (await getPretsPending()).filter(p => p.id)
  if (!pending.length) return { done: 0, conflicts: 0, remaining: 0 }
  pending.sort((a, b) => a.timestamp.localeCompare(b.timestamp))
  let done = 0, conflicts = 0, rapportId: number | undefined

  // Une panne couvre un poste, donc une bibliothèque ; un poste qui a changé de site envoie plusieurs lots.
  const parSite = new Map<number, typeof pending>()
  for (const op of pending) {
    const site = op.site_pret_id || 1
    parSite.set(site, [...(parSite.get(site) ?? []), op])
  }
  for (const [site, lot] of parSite) {
    try {
      const r = await axios.post('/api/circulation/secours/rejeu', {
        site_id: site,
        operations: lot.map(op => ({ ref: String(op.id), type: op.type ?? 'pret', numero_usager: op.numero_usager || null, code_barres: op.code_barres_item, horodatage: op.timestamp })),
      })
      rapportId = r.data.rapport_id
      for (const res of r.data.operations as { ref: string; ok: boolean; detail: string }[]) {
        await updatePretSecours(Number(res.ref), res.ok ? { status: 'done' } : { status: 'conflict', error: res.detail })
        if (res.ok) done++; else conflicts++
      }
    } catch (e: any) {
      if (!e.response) break // service encore coupé : tout reste en attente
      for (const op of lot) await updatePretSecours(op.id!, { status: 'conflict', error: e.response?.data?.detail || e.message })
      conflicts += lot.length
    }
  }
  await cleanupDone()
  return { done, conflicts, remaining: (await getPretsPending()).length, rapportId }
}
