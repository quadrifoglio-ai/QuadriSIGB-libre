/**
 * Stockage local IndexedDB pour QuadriSIGB.
 * - Store `prets_secours` : file d'attente des prets de secours (v1)
 * - Stores bibliobus : usagers, exemplaires, prets_cache, sync_meta, bibliobus_queue (v2)
 */
import { openDB, DBSchema, IDBPDatabase } from 'idb'

// ── Prets de secours (existant) ──────────────────────────────────────────────

export interface PretSecours {
  id?: number
  numero_usager: string     // code-barres carte usager
  code_barres_item: string  // code-barres exemplaire
  timestamp: string         // ISO datetime
  status: 'pending' | 'syncing' | 'done' | 'conflict'
  error?: string
  site_pret_id?: number
  type?: 'pret' | 'retour'   // absent sur les saisies anciennes : un prêt
}

// ── Bibliobus types ──────────────────────────────────────────────────────────

export interface CachedUsager {
  id: number
  numero: string
  nom: string
  prenom?: string
  type_usager?: string
  actif: number | boolean
  date_expiration?: string
  type_abonnement_id?: number
  solde_portefeuille?: number
  site_id?: number
}

export interface CachedExemplaire {
  id: number
  code_barres: string
  notice_id?: number
  statut: string
  pret_possible: number | boolean
  cote?: string
  localisation?: string
  type_doc?: string
  site_id?: number
  titre?: string
}

export interface CachedPret {
  id: number
  exemplaire_id: number
  usager_id: number
  date_pret: string
  date_retour_prevue?: string
  statut: string
  nb_prolongations?: number
  site_pret_id?: number
  code_barres?: string
  cote?: string
  type_doc?: string
}

export interface SyncMeta {
  key: string
  value: string
}

export interface BibliobusPendingOp {
  id?: number
  type: 'pret' | 'retour'
  usager_id?: number
  usager_numero?: string
  usager_nom?: string
  code_barres: string
  titre?: string
  site_id: number
  timestamp: string
  status: 'pending' | 'syncing' | 'done' | 'conflict'
  error?: string
  // Pour pret: date_retour_prevue calculee localement
  date_retour_prevue?: string
  // ID synthetique negatif pour le pret local
  pret_local_id?: number
}

// ── DB Schema ────────────────────────────────────────────────────────────────

interface QuadriSIGBDB extends DBSchema {
  prets_secours: {
    key: number
    value: PretSecours
    indexes: { 'by-status': string }
  }
  usagers: {
    key: number
    value: CachedUsager
    indexes: { 'by-numero': string }
  }
  exemplaires: {
    key: number
    value: CachedExemplaire
    indexes: { 'by-code-barres': string }
  }
  prets_cache: {
    key: number
    value: CachedPret
    indexes: { 'by-usager': number; 'by-exemplaire': number }
  }
  sync_meta: {
    key: string
    value: SyncMeta
  }
  bibliobus_queue: {
    key: number
    value: BibliobusPendingOp
    indexes: { 'by-status': string }
  }
}

let dbPromise: Promise<IDBPDatabase<QuadriSIGBDB>> | null = null

function getDb(): Promise<IDBPDatabase<QuadriSIGBDB>> {
  if (!dbPromise) {
    dbPromise = openDB<QuadriSIGBDB>('quadrisigb_secours', 2, {
      upgrade(db, oldVersion) {
        // v1 : prets_secours
        if (oldVersion < 1) {
          const store = db.createObjectStore('prets_secours', { keyPath: 'id', autoIncrement: true })
          store.createIndex('by-status', 'status')
        }
        // v2 : bibliobus stores
        if (oldVersion < 2) {
          if (!db.objectStoreNames.contains('usagers')) {
            const usagersStore = db.createObjectStore('usagers', { keyPath: 'id' })
            usagersStore.createIndex('by-numero', 'numero')
          }
          if (!db.objectStoreNames.contains('exemplaires')) {
            const exemplairesStore = db.createObjectStore('exemplaires', { keyPath: 'id' })
            exemplairesStore.createIndex('by-code-barres', 'code_barres')
          }
          if (!db.objectStoreNames.contains('prets_cache')) {
            const pretsStore = db.createObjectStore('prets_cache', { keyPath: 'id' })
            pretsStore.createIndex('by-usager', 'usager_id')
            pretsStore.createIndex('by-exemplaire', 'exemplaire_id')
          }
          if (!db.objectStoreNames.contains('sync_meta')) {
            db.createObjectStore('sync_meta', { keyPath: 'key' })
          }
          if (!db.objectStoreNames.contains('bibliobus_queue')) {
            const queueStore = db.createObjectStore('bibliobus_queue', { keyPath: 'id', autoIncrement: true })
            queueStore.createIndex('by-status', 'status')
          }
        }
      },
      blocked() {
        // Un autre onglet bloque la migration : on ferme et on réessaie
        console.warn('[offlineDb] Migration bloquée par un autre onglet')
      },
    }).catch(err => {
      console.warn('[offlineDb] Erreur ouverture IndexedDB, suppression et réessai:', err)
      // Si la migration échoue, on supprime la DB et on recommence
      indexedDB.deleteDatabase('quadrisigb_secours')
      dbPromise = null
      return getDb()
    })
  }
  return dbPromise!
}

// ── Prets de secours (API inchangee) ─────────────────────────────────────────

/** Enregistrer un pret de secours */
export async function enregistrerPretSecours(numero_usager: string, code_barres_item: string, site_pret_id?: number): Promise<PretSecours> {
  const db = await getDb()
  const pret: PretSecours = {
    numero_usager,
    code_barres_item,
    timestamp: new Date().toISOString(),
    status: 'pending',
    site_pret_id,
  }
  const id = await db.add('prets_secours', pret)
  return { ...pret, id: id as number }
}

/** Enregistrer un retour de secours */
export async function enregistrerRetourSecours(code_barres_item: string, site_pret_id?: number): Promise<PretSecours> {
  const db = await getDb()
  const op: PretSecours = { numero_usager: '', code_barres_item, timestamp: new Date().toISOString(), status: 'pending', site_pret_id, type: 'retour' }
  const id = await db.add('prets_secours', op)
  return { ...op, id: id as number }
}

/** Lister les prets en attente */
export async function getPretsPending(): Promise<PretSecours[]> {
  const db = await getDb()
  return db.getAllFromIndex('prets_secours', 'by-status', 'pending')
}

/** Lister les conflits */
export async function getPretsConflicts(): Promise<PretSecours[]> {
  const db = await getDb()
  return db.getAllFromIndex('prets_secours', 'by-status', 'conflict')
}

/** Tous les prets de secours (pour affichage) */
export async function getAllPretsSecours(): Promise<PretSecours[]> {
  const db = await getDb()
  return db.getAll('prets_secours')
}

/** Mettre a jour le statut d'un pret */
export async function updatePretSecours(id: number, update: Partial<PretSecours>) {
  const db = await getDb()
  const pret = await db.get('prets_secours', id)
  if (pret) {
    Object.assign(pret, update)
    await db.put('prets_secours', pret)
  }
}

/** Supprimer les prets termines */
export async function cleanupDone() {
  const db = await getDb()
  const all = await db.getAllFromIndex('prets_secours', 'by-status', 'done')
  const tx = db.transaction('prets_secours', 'readwrite')
  for (const p of all) {
    if (p.id) await tx.store.delete(p.id)
  }
  await tx.done
}

/** Nombre de prets en attente */
export async function countPending(): Promise<number> {
  return (await getPretsPending()).length
}

// ── Bibliobus : usagers ──────────────────────────────────────────────────────

/** Recherche usagers dans IndexedDB (nom/prenom/numero, substring, limit 10) */
export async function searchUsagersBibliobus(query: string): Promise<CachedUsager[]> {
  const db = await getDb()
  const all = await db.getAll('usagers')
  const q = query.toLowerCase().trim()
  if (!q) return []
  const results: CachedUsager[] = []
  for (const u of all) {
    if (results.length >= 10) break
    const nom = (u.nom || '').toLowerCase()
    const prenom = (u.prenom || '').toLowerCase()
    const numero = (u.numero || '').toLowerCase()
    if (nom.includes(q) || prenom.includes(q) || numero.includes(q) || `${prenom} ${nom}`.includes(q) || `${nom} ${prenom}`.includes(q)) {
      results.push(u)
    }
  }
  return results
}

/** Obtenir un usager par ID */
export async function getUsagerByIdBibliobus(id: number): Promise<CachedUsager | undefined> {
  const db = await getDb()
  return db.get('usagers', id)
}

// ── Bibliobus : exemplaires ──────────────────────────────────────────────────

/** Obtenir un exemplaire par code-barres */
export async function getExemplaireByCodeBarresBibliobus(cb: string): Promise<CachedExemplaire | undefined> {
  const db = await getDb()
  return db.getFromIndex('exemplaires', 'by-code-barres', cb)
}

// ── Bibliobus : prets cache ─────────────────────────────────────────────────

/** Obtenir les prets en cours d'un usager depuis le cache */
export async function getPretsUsagerBibliobus(usagerId: number): Promise<CachedPret[]> {
  const db = await getDb()
  const all = await db.getAllFromIndex('prets_cache', 'by-usager', usagerId)
  return all.filter(p => p.statut === 'en_cours')
}

/** Compter les prets en cours d'un usager */
export async function countPretsEnCoursBibliobus(usagerId: number): Promise<number> {
  return (await getPretsUsagerBibliobus(usagerId)).length
}

// ── Bibliobus : sync metadata ────────────────────────────────────────────────

export async function getBibliobusSyncMeta(key: string): Promise<string | undefined> {
  const db = await getDb()
  const row = await db.get('sync_meta', key)
  return row?.value
}

export async function setBibliobusSyncMeta(key: string, value: string): Promise<void> {
  const db = await getDb()
  await db.put('sync_meta', { key, value })
}

// ── Bibliobus : queue ────────────────────────────────────────────────────────

export async function addBibliobusOp(op: Omit<BibliobusPendingOp, 'id'>): Promise<BibliobusPendingOp> {
  const db = await getDb()
  const id = await db.add('bibliobus_queue', op as BibliobusPendingOp)
  return { ...op, id: id as number }
}

export async function getBibliobusPending(): Promise<BibliobusPendingOp[]> {
  const db = await getDb()
  return db.getAllFromIndex('bibliobus_queue', 'by-status', 'pending')
}

export async function getBibliobusConflicts(): Promise<BibliobusPendingOp[]> {
  const db = await getDb()
  return db.getAllFromIndex('bibliobus_queue', 'by-status', 'conflict')
}

export async function countBibliobusPending(): Promise<number> {
  return (await getBibliobusPending()).length
}

export async function getAllBibliobusOps(): Promise<BibliobusPendingOp[]> {
  const db = await getDb()
  return db.getAll('bibliobus_queue')
}

export async function updateBibliobusOp(id: number, update: Partial<BibliobusPendingOp>): Promise<void> {
  const db = await getDb()
  const op = await db.get('bibliobus_queue', id)
  if (op) {
    Object.assign(op, update)
    await db.put('bibliobus_queue', op)
  }
}

export async function cleanupBibliobusDone(): Promise<void> {
  const db = await getDb()
  const all = await db.getAllFromIndex('bibliobus_queue', 'by-status', 'done')
  const tx = db.transaction('bibliobus_queue', 'readwrite')
  for (const op of all) {
    if (op.id) await tx.store.delete(op.id)
  }
  await tx.done
}

// ── Bibliobus : bulk write helpers (for sync) ────────────────────────────────

export async function bulkPutUsagers(usagers: CachedUsager[]): Promise<void> {
  const db = await getDb()
  const tx = db.transaction('usagers', 'readwrite')
  for (const u of usagers) await tx.store.put(u)
  await tx.done
}

export async function bulkPutExemplaires(exemplaires: CachedExemplaire[]): Promise<void> {
  const db = await getDb()
  const tx = db.transaction('exemplaires', 'readwrite')
  for (const e of exemplaires) await tx.store.put(e)
  await tx.done
}

export async function bulkPutPrets(prets: CachedPret[]): Promise<void> {
  const db = await getDb()
  // Prets en cours : on remplace tout (full snapshot from server)
  const tx = db.transaction('prets_cache', 'readwrite')
  await tx.store.clear()
  for (const p of prets) await tx.store.put(p)
  await tx.done
}

/** Mettre a jour un exemplaire localement (ex: changement statut apres pret offline) */
export async function updateExemplaireBibliobus(id: number, update: Partial<CachedExemplaire>): Promise<void> {
  const db = await getDb()
  const ex = await db.get('exemplaires', id)
  if (ex) {
    Object.assign(ex, update)
    await db.put('exemplaires', ex)
  }
}

/** Ajouter un pret au cache local */
export async function addPretCacheBibliobus(pret: CachedPret): Promise<void> {
  const db = await getDb()
  await db.put('prets_cache', pret)
}

/** Supprimer un pret du cache local (retour) */
export async function deletePretCacheBibliobus(pretId: number): Promise<void> {
  const db = await getDb()
  await db.delete('prets_cache', pretId)
}

/** Trouver un pret en cours par exemplaire_id */
export async function getPretByExemplaireBibliobus(exemplaireId: number): Promise<CachedPret | undefined> {
  const db = await getDb()
  const prets = await db.getAllFromIndex('prets_cache', 'by-exemplaire', exemplaireId)
  return prets.find(p => p.statut === 'en_cours')
}

/** Nombre total d'usagers caches */
export async function countCachedUsagers(): Promise<number> {
  const db = await getDb()
  return db.count('usagers')
}

/** Nombre total d'exemplaires caches */
export async function countCachedExemplaires(): Promise<number> {
  const db = await getDb()
  return db.count('exemplaires')
}

/** Nombre total de prets caches */
export async function countCachedPrets(): Promise<number> {
  const db = await getDb()
  return db.count('prets_cache')
}
