/**
 * Bibliobus : moteur de synchronisation.
 * Gere le telechargement des donnees depuis le serveur vers IndexedDB
 * et le replay des operations en attente.
 */
import axios from 'axios'
import {
  bulkPutUsagers, bulkPutExemplaires, bulkPutPrets,
  getBibliobusSyncMeta, setBibliobusSyncMeta,
  getBibliobusPending, updateBibliobusOp, cleanupBibliobusDone,
  type CachedUsager, type CachedExemplaire, type CachedPret,
} from './offlineDb'

export interface SyncResult {
  success: boolean
  counts: { usagers: number; exemplaires: number; prets: number }
  incremental: boolean
  error?: string
}

/**
 * Synchronise les donnees depuis /api/offline/sync-data vers IndexedDB.
 * Premier appel : sync complete (pas de since).
 * Appels suivants : incremental (since = dernier timestamp).
 */
export async function syncBibliobusData(): Promise<SyncResult> {
  try {
    const lastSync = await getBibliobusSyncMeta('last_sync')
    const incremental = !!lastSync
    const params: Record<string, string> = {}
    if (lastSync) params.since = lastSync

    const { data } = await axios.get('/api/offline/sync-data', { params })

    // Stocker les donnees dans IndexedDB
    const usagers: CachedUsager[] = data.usagers ?? []
    const exemplaires: CachedExemplaire[] = data.exemplaires ?? []
    const prets: CachedPret[] = data.prets_en_cours ?? []

    await bulkPutUsagers(usagers)
    await bulkPutExemplaires(exemplaires)
    // Les prets en cours sont toujours un snapshot complet
    await bulkPutPrets(prets)

    // Stocker les regles et types d'abonnement comme JSON dans sync_meta
    if (data.regles_circulation) {
      await setBibliobusSyncMeta('regles_circulation', JSON.stringify(data.regles_circulation))
    }
    if (data.types_abonnement) {
      await setBibliobusSyncMeta('types_abonnement', JSON.stringify(data.types_abonnement))
    }

    // Enregistrer le timestamp de sync
    await setBibliobusSyncMeta('last_sync', data.timestamp)

    return {
      success: true,
      counts: { usagers: usagers.length, exemplaires: exemplaires.length, prets: prets.length },
      incremental,
    }
  } catch (e: any) {
    return {
      success: false,
      counts: { usagers: 0, exemplaires: 0, prets: 0 },
      incremental: false,
      error: e.response?.data?.detail || e.message || 'Erreur de synchronisation',
    }
  }
}

export interface ReplayResult {
  done: number
  conflicts: number
  remaining: number
}

/**
 * Rejoue les operations bibliobus en attente.
 * Prets → POST /api/circulation/pret
 * Retours → POST /api/circulation/retour
 */
export async function replayBibliobusQueue(): Promise<ReplayResult> {
  const pending = await getBibliobusPending()
  pending.sort((a, b) => a.timestamp.localeCompare(b.timestamp))

  let done = 0, conflicts = 0

  for (const op of pending) {
    if (!op.id) continue
    await updateBibliobusOp(op.id, { status: 'syncing' })

    try {
      if (op.type === 'pret') {
        await axios.post('/api/circulation/pret', {
          code_barres: op.code_barres,
          usager_id: op.usager_id,
          site_pret_id: op.site_id,
        })
      } else if (op.type === 'retour') {
        await axios.post('/api/circulation/retour', {
          code_barres: op.code_barres,
          site_retour_id: op.site_id,
        })
      }
      await updateBibliobusOp(op.id, { status: 'done' })
      done++
    } catch (e: any) {
      if (!e.response) {
        // Reseau encore coupe : on arrete le replay
        await updateBibliobusOp(op.id, { status: 'pending' })
        break
      }
      // Erreur serveur (4xx) → conflit
      await updateBibliobusOp(op.id, {
        status: 'conflict',
        error: e.response?.data?.detail || e.message,
      })
      conflicts++
    }
  }

  await cleanupBibliobusDone()
  const remaining = (await getBibliobusPending()).length
  return { done, conflicts, remaining }
}
