import axios from 'axios'

export const api = axios.create({ baseURL: '/api' })

// Le serveur refuse tout jeton expiré, y compris au rafraîchissement OIDC : une session SSO en
// activité se prolonge donc pendant le dernier quart d'heure de validité de son jeton.
const MARGE_RAFRAICHISSEMENT_MS = 15 * 60 * 1000
const PAUSE_APRES_REFUS_MS = 60 * 1000
let _refusJusqua = 0

function expireBientot(token: string): boolean {
  try {
    const charge = JSON.parse(atob(token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')))
    const reste = charge.exp * 1000 - Date.now()
    return reste > 0 && reste < MARGE_RAFRAICHISSEMENT_MS
  } catch {
    return false
  }
}

// Injecter le token JWT dans chaque requête
api.interceptors.request.use(async (config) => {
  let token = localStorage.getItem('sigb_token')
  if (token && localStorage.getItem('sigb_oidc_login') === '1' && Date.now() > _refusJusqua && expireBientot(token)) {
    const neuf = await tryOidcRefresh()
    if (neuf) token = neuf
    else _refusJusqua = Date.now() + PAUSE_APRES_REFUS_MS
  }
  if (token) config.headers['Authorization'] = `Bearer ${token}`
  return config
})

// Refresh OIDC silencieux : si une requête authentifiée renvoie 401 alors que le jeton reste
// valable, et que l'utilisateur s'était connecté via OIDC, on tente un refresh côté serveur
// et on rejoue la requête une seule fois. Si le refresh échoue, on laisse
// le 401 remonter : l'AuthContext déclenchera alors un vrai logout.
let _refreshing: Promise<string | null> | null = null

async function tryOidcRefresh(): Promise<string | null> {
  if (_refreshing) return _refreshing
  _refreshing = (async () => {
    const token = localStorage.getItem('sigb_token')
    if (!token || localStorage.getItem('sigb_oidc_login') !== '1') return null
    try {
      const r = await axios.post('/api/auth/oidc/refresh', { token })
      const newToken: string | undefined = r.data?.token
      if (newToken) {
        localStorage.setItem('sigb_token', newToken)
        return newToken
      }
    } catch { /* refresh refusé */ }
    return null
  })()
  try {
    return await _refreshing
  } finally {
    _refreshing = null
  }
}

api.interceptors.response.use(
  (resp) => resp,
  async (error) => {
    const original = error.config
    if (error.response?.status === 401 && original && !original._oidcRetried) {
      // Ne pas tenter de refresh sur les endpoints d'auth eux-mêmes
      const url: string = original.url || ''
      if (url.startsWith('/auth/oidc/refresh') || url.startsWith('/auth/login')) {
        return Promise.reject(error)
      }
      const newToken = await tryOidcRefresh()
      if (newToken) {
        original._oidcRetried = true
        original.headers = original.headers || {}
        original.headers['Authorization'] = `Bearer ${newToken}`
        return api.request(original)
      }
    }
    return Promise.reject(error)
  }
)

export interface SousZone {
  id?: number
  code: string
  valeur: string
  position: number
}

export interface Zone {
  id?: number
  code: string
  ind1: string
  ind2: string
  position: number
  sous_zones: SousZone[]
}

export interface Notice {
  id: number
  type_doc: string
  statut: string
  created_at: string
  updated_at: string
  titre?: string
  auteur_nom?: string
  auteur_prenom?: string
  isbn?: string
  zones: Zone[]
}

export interface GrilleSousZone {
  id?: number
  code: string
  position: number
  obligatoire: boolean
  visible: boolean
  valeur_defaut?: string | null
  liste_valeurs?: string | null
  liste_fermee?: boolean | number
}

export interface GrilleZone {
  id?: number
  code: string
  position: number
  obligatoire: boolean
  sous_zones: GrilleSousZone[]
}

export interface Grille {
  id: number
  nom: string
  type_doc: string
  description: string
  is_default: boolean
  zones: GrilleZone[]
  exemplaire_template_id?: number | null
}

export const noticesApi = {
  list: () => api.get<Notice[]>('/notices').then(r => r.data),
  get: (id: number) => api.get<Notice>(`/notices/${id}`).then(r => r.data),
  create: (data: Partial<Notice>) => api.post<Notice>('/notices', data).then(r => r.data),
  update: (id: number, data: Partial<Notice>) => api.put<Notice>(`/notices/${id}`, data).then(r => r.data),
  delete: (id: number) => api.delete(`/notices/${id}`).then(r => r.data),
  duplicate: (id: number) => api.post<Notice>(`/notices/${id}/dupliquer`).then(r => r.data),
  isbd: (id: number) => api.get<{ isbd: string; zones_used: string[] }>(`/notices/${id}/isbd`).then(r => r.data),
  isbdBatch: (ids: number[]) => api.post<{ results: Record<string, string> }>('/notices/isbd', { notice_ids: ids }).then(r => r.data),
  envoyerMail: (id: number, email: string, message = '') =>
    api.post<{ ok: boolean }>(`/notices/${id}/envoyer-mail`, { email, message }).then(r => r.data),
  envoyerListeMail: (ids: number[], email: string, message = '') =>
    api.post<{ ok: boolean; nb: number }>('/notices/envoyer-mail', { notice_ids: ids, email, message }).then(r => r.data),
}

export const grillesApi = {
  list: () => api.get<Grille[]>('/grilles').then(r => r.data),
  get: (id: number) => api.get<Grille>(`/grilles/${id}`).then(r => r.data),
  byType: (type_doc: string) => api.get<Grille | null>(`/grilles/by_type/${type_doc}`).then(r => r.data),
  create: (data: Partial<Grille>) => api.post<Grille>('/grilles', data).then(r => r.data),
  update: (id: number, data: Partial<Grille>) => api.put<Grille>(`/grilles/${id}`, data).then(r => r.data),
  delete: (id: number) => api.delete(`/grilles/${id}`).then(r => r.data),
}

export interface Exemplaire {
  id: number
  notice_id: number
  code_barres?: string
  cote?: string
  // Système de cotation : dewey, cdu, nlm ou maison (GET /exemplaires/refs/types-cote)
  cote_type?: string
  localisation?: string
  // Séjour provisoire : la localisation permanente ci-dessus reste intacte, et
  // l'exemplaire y revient seul quand la date de fin tombe.
  localisation_temporaire?: string
  localisation_temporaire_fin?: string
  // Localisation où le lecteur trouve le document aujourd'hui : calculée par
  // l'API en recherche professionnelle, absente de la fiche d'un exemplaire seul.
  localisation_effective?: string
  // Trois champs nommés par l'établissement (GET /zones-locales-exemplaire)
  zone_locale_1?: string
  zone_locale_2?: string
  zone_locale_3?: string
  section?: string
  type_doc?: string
  // Valeur du référentiel administrable : l'établissement peut ajouter les siennes.
  statut: string
  pret_possible: boolean
  // TINYINT(1) en base : renvoyé 0/1 en lecture, écrit en booléen (ExemplaireIn.reservable: bool)
  reservable?: boolean | number
  // TINYINT (1=impropre … 5=neuf), défaut 4 côté API (ExemplaireIn.etat_physique: int)
  etat_physique?: number
  // fonds_id INT DEFAULT NULL : rattachement à un fonds (ead_fonds), nullable
  fonds_id?: number | null
  flottant?: boolean
  date_acquisition?: string
  prix?: number
  mode_acquisition?: 'achat' | 'don' | 'echange' | 'depot_legal' | 'autre'
  origine_acquisition?: string
  numero_inventaire?: string
  date_inventaire?: string
  tomaison?: string
  code_gestion?: string
  note_public_type?: string
  code_statistique?: string
  nouveaute?: boolean
  motif_pilon?: string
  stats_pret?: { nb_total: number; nb_annee: number; date_dernier_pret?: string | null }
  note?: string
  note_interne?: string
  site_id?: number
  created_at: string
  updated_at: string
}

export const exemplairesApi = {
  byNotice: (notice_id: number) =>
    api.get<Exemplaire[]>(`/exemplaires/notice/${notice_id}`).then(r => r.data),
  get: (id: number) =>
    api.get<Exemplaire>(`/exemplaires/${id}`).then(r => r.data),
  create: (notice_id: number, data: Partial<Exemplaire>) =>
    api.post<Exemplaire>(`/exemplaires/notice/${notice_id}`, data).then(r => r.data),
  update: (id: number, data: Partial<Exemplaire>) =>
    api.put<Exemplaire>(`/exemplaires/${id}`, data).then(r => r.data),
  delete: (id: number, supprimerNoticeOrpheline = false) =>
    api.delete<{ ok: boolean; notice_orpheline: boolean; notice_supprimee: boolean; notice_id: number | null }>(
      `/exemplaires/${id}?supprimer_notice_orpheline=${supprimerNoticeOrpheline}`).then(r => r.data),
  changeStatut: (id: number, statut: string) =>
    api.patch<Exemplaire>(`/exemplaires/${id}/statut?statut=${statut}`).then(r => r.data),
  codesPilon: () => api.get<string[]>('/exemplaires/refs/codes-pilon').then(r => r.data),
}

export interface SearchFacet {
  id: number
  zone_code: string
  sous_zone_code: string
  label: string
  facet_key: string
  position: number
  actif: boolean
}

export interface SearchResult {
  hits: Record<string, unknown>[]
  total: number
  facet_distribution: Record<string, Record<string, number>>
  facets_cfg: SearchFacet[]
  page: number
  limit: number
  seuil_reformulation?: number
  invite_reformulation?: boolean
}

export interface HistoriqueRecherche {
  id: number
  module: string
  requete: string
  nb_resultats?: number | null
  created_at: string
}

export const historiqueApi = {
  list: (module?: string, limit = 30) =>
    api.get<HistoriqueRecherche[]>('/historique-recherches', { params: { module, limit } }).then(r => r.data),
  add: (requete: string, module = 'catalogue', nb_resultats?: number, filtres?: Record<string, unknown>) =>
    api.post('/historique-recherches', { requete, module, nb_resultats, filtres }).then(r => r.data),
  clear: () => api.delete('/historique-recherches').then(r => r.data),
  remove: (id: number) => api.delete(`/historique-recherches/${id}`).then(r => r.data),
}

// ── Supervision de sécurité (SIEM applicatif) ───────────────────────────────
export interface SiemAlerte {
  id: number
  horodatage: string
  regle: string
  gravite: 'info' | 'alerte' | 'critique'
  titre: string
  resume: string | null
  entite: string | null
  details: Record<string, unknown> | string | null
  statut: 'ouverte' | 'prise_en_compte' | 'ignoree' | 'resolue'
  pris_en_compte_par: string | null
  pris_en_compte_le: string | null
  notifiee: boolean
}

export interface SiemRegle {
  code: string
  libelle: string
  gravite: 'info' | 'alerte' | 'critique'
  description: string
  actif: boolean
  seuil: number
  fenetre_minutes: number
  params: Record<string, unknown>
}

export interface SiemTableauBord {
  jours: number
  evenements_par_jour: { date: string; n: number }[]
  echecs_par_jour: Record<string, number>
  repartition_par_type: { action: string; n: number }[]
  top_acteurs: { acteur_login: string; n: number }[]
  top_ip: { adresse_ip: string; n: number }[]
  alertes_periode: { gravite: string; statut: string; n: number }[]
  alertes_ouvertes: { total: number; info: number; alerte: number; critique: number }
}

export const siemApi = {
  tableauDeBord: (jours = 30, top = 10) =>
    api.get<SiemTableauBord>('/siem/tableau-de-bord', { params: { jours, top } }).then(r => r.data),
  regles: () => api.get<SiemRegle[]>('/siem/regles').then(r => r.data),
  alertes: (params: { gravite?: string; statut?: string; regle?: string; date_debut?: string; date_fin?: string; page?: number; page_size?: number }) =>
    api.get<{ total: number; page: number; page_size: number; alertes: SiemAlerte[] }>('/siem/alertes', { params }).then(r => r.data),
  alertesOuvertes: () =>
    api.get<{ total: number; info: number; alerte: number; critique: number }>('/siem/alertes-ouvertes').then(r => r.data),
  changerStatut: (id: number, statut: string) =>
    api.post<{ ok: boolean; id: number; statut: string }>(`/siem/alertes/${id}/statut`, { statut }).then(r => r.data),
  evaluer: () =>
    api.post<{ nouvelles: number; par_regle: Record<string, number>; evaluees: number; erreurs: Record<string, string> }>('/siem/evaluer').then(r => r.data),
}

export const searchApi = {
  search: (params: { q?: string; type_doc?: string; facets?: string; page?: number; limit?: number }) =>
    api.get<SearchResult>('/search', { params }).then(r => r.data),
  listFacets: () => api.get<SearchFacet[]>('/search/facets').then(r => r.data),
  createFacet: (data: Partial<SearchFacet>) => api.post('/search/facets', data).then(r => r.data),
  updateFacet: (id: number, data: Partial<SearchFacet>) => api.put(`/search/facets/${id}`, data).then(r => r.data),
  deleteFacet: (id: number) => api.delete(`/search/facets/${id}`).then(r => r.data),
  reindex: () => api.post('/search/reindex').then(r => r.data),
  semantic: (q: string, limit = 10) =>
    api.get<{ hits: { id: number; titre: string; auteur: string; type_doc: string; score: number }[]; total: number }>('/search/semantic', { params: { q, limit } }).then(r => r.data),
}
