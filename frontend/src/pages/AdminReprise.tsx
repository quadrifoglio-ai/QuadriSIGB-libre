import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useConfirmation } from '../components/BoiteConfirmation'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import { AlertTriangle, CheckCircle2, Database, Download, FileUp, Loader2, Play, Plus, RefreshCw, Save, Trash2, X } from 'lucide-react'

const API = '/api/migration/reprise'

type Onglet = 'bases' | 'reglages' | 'correspondances' | 'collisions' | 'comptes' | 'sources'

const ONGLETS: { cle: Onglet; titre: string }[] = [
  { cle: 'bases', titre: 'Bases et paquets' },
  { cle: 'reglages', titre: 'Réglages de la campagne' },
  { cle: 'correspondances', titre: 'Correspondances' },
  { cle: 'collisions', titre: 'Collisions' },
  { cle: 'comptes', titre: 'Comptes rendus' },
  { cle: 'sources', titre: 'Autorités et sources' },
]

const LIBELLES_ETAPES: Record<string, string> = {
  autorites_locales: 'Autorités locales', notices: 'Notices', periodiques: 'Périodiques', exemplaires: 'Exemplaires',
  usagers: 'Lecteurs', prets: 'Prêts en cours', reservations: 'Réservations', historique: 'Historique',
  amendes: 'Amendes', autorites: 'Autorités dérivées', controle: 'Contrôle',
}
const LIBELLES_ENTITES: Record<string, string> = {
  ...LIBELLES_ETAPES, liens_notices: 'Liens entre notices', abonnements: 'Abonnements', etats_collection: 'États de collection',
  fascicules: 'Fascicules', sites: 'Sites',
}
const LIBELLES_VOLUMES: Record<string, string> = {
  source: 'Dans le paquet', charges: 'Chargées', existants: 'Déjà présentes', rapprochees: 'Rapprochées', rejets: 'Rejetées',
  hors_periode: 'Hors période', hors_retention: 'Hors rétention', recouvertes: 'Recouvertes', non_recouvertes: 'Non recouvertes',
  lecteur_absent: 'Lecteur absent', zones_traitees: 'Zones traitées', creees: 'Créées', liens: 'Liens',
  blanc_montmayeur_retire: 'Blanc-Montmayeur retiré', blanc_montmayeur_conserve_exclue: 'Blanc-Montmayeur gardé (collection exclue)',
  blanc_montmayeur_conserve_sans_rameau: 'Blanc-Montmayeur gardé (sans RAMEAU)', blanc_montmayeur_retire_sans_rameau: 'Blanc-Montmayeur retiré sans RAMEAU',
}
const LIBELLES_NATURES: Record<string, string> = {
  rejet: 'Rejets', non_recouverte: 'Notices non recouvertes', doublon: 'Doublons rapprochés',
  doublon_douteux: 'Doublons douteux', avertissement: 'Avertissements',
}
const LIBELLES_STATUTS: Record<string, string> = {
  en_cours: 'En cours', termine: 'Terminé', termine_avec_rejets: 'Terminé, avec des rejets', ecart: 'Écart au contrôle',
  echec: 'Échec', interrompue: 'Interrompue',
}
const LIBELLES_NATURES_TACHES: Record<string, string> = {
  reprise: 'Reprise', vidage: 'Vidage', autorites_bnf: 'Autorités BnF', reindexation: 'Réindexation',
}
const LIBELLES_DECISIONS: Record<string, string> = {
  prefixer: 'Préfixer la valeur', nouvelle_valeur: 'Nouvelle valeur', ecarter: 'Écarter la ligne', meme_compte: 'Même compte',
}
const LIBELLES_FAMILLES: Record<string, string> = {
  site: 'Site', statut_exemplaire: "Statut d'exemplaire", section: 'Section', type_exemplaire: "Type d'exemplaire", type_cote: 'Type de cote',
  categorie: 'Catégorie de lecteur', type_abonnement: "Type d'abonnement", type_usager: 'Type de lecteur', actif_lecteur: 'Lecteur actif (0 ou 1)',
  sexe: 'Sexe', csp: 'Catégorie socioprofessionnelle', terme: 'Terme de thésaurus', statut_lecteur: 'Statut de lecteur',
}
const LIBELLES_CRITERES: Record<string, string> = {
  isbn: 'ISBN', ean: 'EAN', issn: 'ISSN', titre_auteur_annee: 'Titre, auteur et année',
}
const LIBELLES_SOURCES: Record<string, string> = {
  bnf: 'BnF', fournisseur: 'Fichier du fournisseur', fournisseur_puis_bnf: 'Fournisseur, puis BnF',
  bnf_puis_fournisseur: 'BnF, puis fournisseur', aucune: 'Aucune : notice gardée telle quelle',
}
const LIBELLES_CHAMPS: Record<string, string> = {
  section: 'Section', type_exemplaire: "Type d'exemplaire", code_statistique: 'Code statistique', localisation: 'Localisation',
  type_doc: 'Type de document', terme: 'Terme de thésaurus',
}

const champ = 'w-full border border-gray-200 rounded-lg px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30'
const etiquette = 'block text-xs font-medium text-gray-500 mb-1'
const bouton = 'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border border-gray-200 text-gray-700 hover:bg-gray-50 disabled:opacity-50'
const boutonPrincipal = 'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-primary text-white hover:opacity-90 disabled:opacity-50'
const boutonDanger = 'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border border-red-200 text-red-700 hover:bg-red-50 disabled:opacity-50'

function messageErreur(e: any): string {
  const detail = e?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (e?.response?.status === 403) return 'Cette console est réservée aux administrateurs.'
  return "L'opération n'a pas abouti."
}

function dateHeure(v: string | null | undefined): string {
  if (!v) return '—'
  const d = new Date(v.replace(' ', 'T'))
  return isNaN(d.getTime()) ? v : d.toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })
}

function listeVersTexte(v: unknown): string { return Array.isArray(v) ? v.join(', ') : '' }
function texteVersListe(t: string): string[] { return t.split(',').map(x => x.trim()).filter(Boolean) }

async function telecharger(chemin: string, nom: string) {
  const r = await axios.get(chemin, { responseType: 'blob' })
  const url = URL.createObjectURL(r.data)
  const a = document.createElement('a')
  a.href = url; a.download = nom; a.click()
  URL.revokeObjectURL(url)
}

function Bandeau({ message, onFermer }: { message: { genre: 'ok' | 'erreur'; texte: string } | null; onFermer: () => void }) {
  if (!message) return null
  return (
    <div role="status" className={clsx('flex items-start gap-2 rounded-lg border px-3 py-2 text-sm mb-4',
      message.genre === 'ok' ? 'border-green-200 bg-green-50 text-green-800' : 'border-red-200 bg-red-50 text-red-800')}>
      {message.genre === 'ok' ? <CheckCircle2 size={15} className="mt-0.5 shrink-0" /> : <AlertTriangle size={15} className="mt-0.5 shrink-0" />}
      <span className="flex-1">{message.texte}</span>
      <button type="button" aria-label="Fermer" onClick={onFermer}><X size={14} /></button>
    </div>
  )
}

function Cadre({ titre, aide, children }: { titre: string; aide?: string; children: ReactNode }) {
  return (
    <section className="bg-white rounded-xl shadow-card p-5 mb-4">
      <h2 className="text-sm font-semibold text-gray-800">{titre}</h2>
      {aide && <p className="text-xs text-gray-500 mt-1 mb-3 max-w-3xl">{aide}</p>}
      <div className={aide ? '' : 'mt-3'}>{children}</div>
    </section>
  )
}

function Case({ libelle, valeur, onChange }: { libelle: string; valeur: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="flex items-center gap-2 text-sm text-gray-700">
      <input type="checkbox" checked={!!valeur} onChange={e => onChange(e.target.checked)} /> {libelle}
    </label>
  )
}

/** Confirmation dans la page : l'administrateur saisit le code de la base. */
function ConfirmationCode({ titre, consigne, code, libelleAction, onConfirmer, onAnnuler }: {
  titre: string; consigne: string; code: string; libelleAction: string
  onConfirmer: () => void; onAnnuler: () => void
}) {
  const [saisie, setSaisie] = useState('')
  const champRef = useRef<HTMLInputElement>(null)
  useEffect(() => { champRef.current?.focus() }, [])
  return (
    <div role="dialog" aria-modal="true" aria-label={titre}
      className="fixed inset-0 z-50 bg-black/30 flex items-center justify-center p-4"
      onKeyDown={e => { if (e.key === 'Escape') onAnnuler() }}>
      <div className="bg-white rounded-xl shadow-xl p-5 w-full max-w-md">
        <h3 className="text-sm font-semibold text-gray-800">{titre}</h3>
        <p className="text-sm text-gray-600 mt-2">{consigne}</p>
        <label className={clsx(etiquette, 'mt-3')}>Saisissez le code de la base ({code})
          <input ref={champRef} value={saisie} onChange={e => setSaisie(e.target.value)} className={clsx(champ, 'mt-1')} />
        </label>
        <div className="flex justify-end gap-2 mt-4">
          <button type="button" className={bouton} onClick={onAnnuler}>Annuler</button>
          <button type="button" className={boutonDanger} disabled={saisie !== code} onClick={onConfirmer}>{libelleAction}</button>
        </div>
      </div>
    </div>
  )
}

// ── Tâches ───────────────────────────────────────────────────────────────────

function useTaches() {
  return useQuery<any[]>({
    queryKey: ['reprise-taches'],
    queryFn: () => axios.get(`${API}/taches`).then(r => r.data),
    refetchInterval: q => ((q.state.data ?? []).some((t: any) => t.statut === 'en_cours') ? 2000 : 15000),
  })
}

function PanneauTaches() {
  const { data: taches = [] } = useTaches()
  if (!taches.length) return null
  return (
    <Cadre titre="Dernières tâches">
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead><tr className="text-left text-gray-400">
            <th className="py-1 pr-3 font-medium">Tâche</th><th className="py-1 pr-3 font-medium">Base</th><th className="py-1 pr-3 font-medium">État</th>
            <th className="py-1 pr-3 font-medium">Étape</th><th className="py-1 pr-3 font-medium">Lignes</th><th className="py-1 pr-3 font-medium">Début</th>
            <th className="py-1 font-medium">Message</th>
          </tr></thead>
          <tbody>{taches.slice(0, 6).map(t => (
            <tr key={t.id} className="border-t border-gray-50">
              <td className="py-1 pr-3">{LIBELLES_NATURES_TACHES[t.nature] ?? t.nature}</td>
              <td className="py-1 pr-3">{t.base_code ?? '—'}</td>
              <td className="py-1 pr-3">
                {t.statut === 'en_cours' && <Loader2 size={12} className="inline animate-spin mr-1" />}
                {LIBELLES_STATUTS[t.statut] ?? t.statut}
              </td>
              <td className="py-1 pr-3">{LIBELLES_ETAPES[t.etape] ?? t.etape ?? '—'}</td>
              <td className="py-1 pr-3">{t.fait || '—'}</td>
              <td className="py-1 pr-3">{dateHeure(t.debut)}</td>
              <td className="py-1 text-gray-500 max-w-md truncate" title={t.message ?? ''}>{t.statut === 'termine' ? '' : t.message}</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
    </Cadre>
  )
}

// ── Bases ────────────────────────────────────────────────────────────────────

const BASE_VIDE = { code: '', libelle: '', prefixe: '', logiciel: '', site_id: '' as number | '', ordre: 100 }

function FormulaireBase({ initiale, sites, onFini, signaler }: {
  initiale: any | null; sites: any[]; onFini: () => void; signaler: (genre: 'ok' | 'erreur', texte: string) => void
}) {
  const [f, setF] = useState<any>(initiale ? { ...BASE_VIDE, ...initiale, logiciel: initiale.logiciel ?? '', site_id: initiale.site_id ?? '' } : BASE_VIDE)
  const poser = (cle: string) => (e: any) => setF((p: any) => ({ ...p, [cle]: e.target.value }))
  const enregistrer = async () => {
    const corps = { code: f.code, libelle: f.libelle, prefixe: f.prefixe, logiciel: f.logiciel || null,
      site_id: f.site_id ? Number(f.site_id) : null, ordre: Number(f.ordre) || 100 }
    try {
      if (initiale) await axios.put(`${API}/bases/${initiale.id}`, corps)
      else await axios.post(`${API}/bases`, corps)
      signaler('ok', 'Base enregistrée.')
      onFini()
    } catch (e) { signaler('erreur', messageErreur(e)) }
  }
  return (
    <div className="grid grid-cols-2 md:grid-cols-3 gap-3 mb-4 border border-gray-100 rounded-lg p-3">
      <label className={etiquette}>Code<input className={champ} value={f.code} onChange={poser('code')} /></label>
      <label className={etiquette}>Nom de la bibliothèque<input className={champ} value={f.libelle} onChange={poser('libelle')} /></label>
      <label className={etiquette}>Préfixe des identifiants<input className={champ} value={f.prefixe} onChange={poser('prefixe')} /></label>
      <label className={etiquette}>Logiciel d'origine<input className={champ} value={f.logiciel} onChange={poser('logiciel')} /></label>
      <label className={etiquette}>Site de rattachement
        <select className={champ} value={f.site_id} onChange={poser('site_id')}>
          <option value="">Choisir…</option>
          {sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
        </select>
      </label>
      <label className={etiquette}>Ordre de chargement<input type="number" className={champ} value={f.ordre} onChange={poser('ordre')} /></label>
      <div className="col-span-full flex gap-2">
        <button type="button" className={boutonPrincipal} onClick={enregistrer}><Save size={13} /> Enregistrer</button>
        <button type="button" className={bouton} onClick={onFini}>Annuler</button>
      </div>
    </div>
  )
}

function LigneBase({ base, sites, signaler, ouvrirCompteRendu, enTache }: {
  base: any; sites: any[]; signaler: (g: 'ok' | 'erreur', t: string) => void; ouvrirCompteRendu: (id: number) => void; enTache: boolean
}) {
  const qc = useQueryClient()
  const fichier = useRef<HTMLInputElement>(null)
  const [edition, setEdition] = useState(false)
  const [depot, setDepot] = useState(false)
  const [mode, setMode] = useState<'a_blanc' | 'definitive'>('a_blanc')
  const [confirmation, setConfirmation] = useState<null | 'vider' | 'cloturer' | 'definitive' | 'detruire' | 'retirer'>(null)
  const [manifeste, setManifeste] = useState(false)
  const [etapes, setEtapes] = useState<string[]>([])
  const rafraichir = () => { qc.invalidateQueries({ queryKey: ['reprise-bases'] }); qc.invalidateQueries({ queryKey: ['reprise-taches'] }) }

  const appeler = async (action: () => Promise<any>, reussite: string) => {
    try { await action(); signaler('ok', reussite); rafraichir() } catch (e) { signaler('erreur', messageErreur(e)) }
  }
  const lancer = () => appeler(() => axios.post(`${API}/bases/${base.id}/lancer`, { mode, confirmer: true, etapes: etapes.length ? etapes : null }),
    'Reprise lancée : suivez-la dans « Dernières tâches ».')
  const deposer = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0]
    e.target.value = ''
    if (!f) return
    const donnees = new FormData()
    donnees.append('fichier', f)
    setDepot(true)
    await appeler(() => axios.post(`${API}/bases/${base.id}/paquet`, donnees), `Paquet « ${f.name} » reçu.`)
    setDepot(false)
  }
  const m = base.manifest
  const cr = base.dernier_compte_rendu
  return (
    <div className="border border-gray-100 rounded-lg p-3 mb-3">
      <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
        <span className="text-sm font-semibold text-gray-800">{base.libelle}</span>
        <span className="text-xs text-gray-500">code {base.code} · préfixe {base.prefixe} · {base.logiciel || 'logiciel à préciser'} · {base.site_nom || 'site à choisir'}</span>
        {!!base.cloturee && <span className="text-xs font-medium text-green-700">Reprise close</span>}
        {base.collisions_a_decider > 0 && <span className="text-xs font-medium text-amber-700">{base.collisions_a_decider} collision(s) à décider</span>}
      </div>
      <p className="text-xs text-gray-500 mt-1">
        Paquet : {base.paquet_detruit_le ? `détruit le ${dateHeure(base.paquet_detruit_le)}` : base.paquet_nom ? `${base.paquet_nom}, reçu le ${dateHeure(base.paquet_recu_le)}` : 'aucun'}
        {cr && <> · Dernier compte rendu : <button type="button" className="underline" onClick={() => ouvrirCompteRendu(cr.id)}>{LIBELLES_STATUTS[cr.statut] ?? cr.statut}, {dateHeure(cr.fin ?? cr.debut)}</button></>}
      </p>
      {!base.cloturee && (
        <div className="flex flex-wrap items-center gap-2 mt-3">
          <input ref={fichier} type="file" accept=".zip" className="hidden" aria-label={`Paquet de la base ${base.code}`} onChange={deposer} />
          <button type="button" className={bouton} disabled={depot} onClick={() => fichier.current?.click()}>
            {depot ? <Loader2 size={13} className="animate-spin" /> : <FileUp size={13} />} Déposer le paquet
          </button>
          <select aria-label="Mode de reprise" className="border border-gray-200 rounded-lg px-2 py-1.5 text-xs" value={mode} onChange={e => setMode(e.target.value as typeof mode)}>
            <option value="a_blanc">Reprise à blanc</option>
            <option value="definitive">Reprise définitive</option>
          </select>
          <button type="button" className={boutonPrincipal} disabled={enTache || !base.paquet_nom || !!base.paquet_detruit_le}
            onClick={() => (mode === 'definitive' ? setConfirmation('definitive') : lancer())}><Play size={13} /> Jouer</button>
          <button type="button" className={bouton} disabled={enTache} onClick={() => setConfirmation('vider')}><RefreshCw size={13} /> Vider pour rejouer</button>
          <button type="button" className={bouton} onClick={() => setEdition(v => !v)}>Modifier</button>
          {m && <button type="button" className={bouton} onClick={() => setManifeste(v => !v)}>Manifeste</button>}
          <button type="button" className={bouton} disabled={!base.paquet_nom || !!base.paquet_detruit_le} onClick={() => setConfirmation('detruire')}>Détruire le paquet</button>
          <button type="button" className={bouton} disabled={enTache} onClick={() => setConfirmation('cloturer')}>Clore la reprise</button>
          <button type="button" className={boutonDanger} onClick={() => setConfirmation('retirer')}><Trash2 size={13} /> Retirer</button>
        </div>
      )}
      {!base.cloturee && (
        <details className="mt-2 text-xs text-gray-600">
          <summary className="cursor-pointer">Jouer seulement certaines étapes{etapes.length ? ` (${etapes.length})` : ''}</summary>
          <p className="mt-2 mb-1 text-gray-500">À la bascule, le catalogue déjà recouvert reste en place : cochez les lecteurs et les transactions. Rien de coché : toutes les étapes. Le contrôle se joue toujours.</p>
          <div className="flex flex-wrap gap-3">
            {Object.entries(LIBELLES_ETAPES).filter(([cle]) => cle !== 'controle').map(([cle, libelle]) => (
              <Case key={cle} libelle={libelle} valeur={etapes.includes(cle)}
                onChange={v => setEtapes(p => (v ? [...p, cle] : p.filter(x => x !== cle)))} />
            ))}
          </div>
        </details>
      )}
      {edition && <div className="mt-3"><FormulaireBase initiale={base} sites={sites} signaler={signaler} onFini={() => { setEdition(false); rafraichir() }} /></div>}
      {manifeste && m && (
        <div className="mt-3 text-xs text-gray-600 space-y-2 border-t border-gray-50 pt-3">
          <p>Comptages du paquet : {Object.entries(m.comptages ?? {}).map(([k, v]) => `${k} ${v}`).join(' · ') || '—'}</p>
          {(m.colonnes_ecartees ?? []).length > 0 && (
            <div>
              <p className="font-medium text-gray-700">Colonnes écartées, valeurs non reprises</p>
              <p className="mb-1">Une colonne utile s'ajoute au fichier de correspondance du connecteur, puis le paquet se refait.</p>
              <ul className="list-disc ml-4">{m.colonnes_ecartees.map((c: any, i: number) => <li key={i}>{c.origine} : {c.colonne}{c.motif ? ` (${c.motif})` : ''}</li>)}</ul>
            </div>
          )}
          {(m.notices_hors_limite ?? []).length > 0 && <p className="text-amber-700">{m.notices_hors_limite.length} notice(s) hors limite ISO 2709 : elles figurent aux rejets du compte rendu.</p>}
          {(m.avertissements ?? []).length > 0 && (
            <ul className="list-disc ml-4">{m.avertissements.slice(0, 50).map((a: any, i: number) => <li key={i}>{typeof a === 'string' ? a : JSON.stringify(a)}</li>)}</ul>
          )}
        </div>
      )}
      {confirmation === 'definitive' && <ConfirmationCode titre="Reprise définitive" code={base.code} libelleAction="Lancer la reprise définitive"
        consigne="Cette reprise chargera les données en vue de la mise en service."
        onAnnuler={() => setConfirmation(null)} onConfirmer={() => { setConfirmation(null); lancer() }} />}
      {confirmation === 'vider' && <ConfirmationCode titre="Vider la base" code={base.code} libelleAction="Vider"
        consigne="Ce que cette base seule a écrit sera retiré du catalogue. Les notices partagées, les décisions de collision et les comptes rendus resteront."
        onAnnuler={() => setConfirmation(null)}
        onConfirmer={() => { setConfirmation(null); appeler(() => axios.post(`${API}/bases/${base.id}/vider`, { confirmer_code: base.code }), 'Vidage lancé.') }} />}
      {confirmation === 'cloturer' && <ConfirmationCode titre="Clore la reprise" code={base.code} libelleAction="Clore"
        consigne="La base ne pourra plus être rejouée ni vidée, et toute collision doit déjà avoir sa décision. La copie de travail du paquet sera détruite, et le lien entre numéros d'origine et lecteurs retiré."
        onAnnuler={() => setConfirmation(null)}
        onConfirmer={() => { setConfirmation(null); appeler(() => axios.post(`${API}/bases/${base.id}/cloturer`, { confirmer_code: base.code }), 'Reprise close, paquet détruit.') }} />}
      {confirmation === 'detruire' && <ConfirmationCode titre="Détruire le paquet" code={base.code} libelleAction="Détruire"
        consigne="La copie de travail, qui contient des données personnelles, sera effacée du serveur. Il faudra la déposer à nouveau pour rejouer la base."
        onAnnuler={() => setConfirmation(null)}
        onConfirmer={() => { setConfirmation(null); appeler(() => axios.delete(`${API}/bases/${base.id}/paquet`), 'Paquet détruit.') }} />}
      {confirmation === 'retirer' && <ConfirmationCode titre="Retirer la base" code={base.code} libelleAction="Retirer"
        consigne="La base sort de la campagne. Une base qui a des lignes chargées doit d'abord être vidée."
        onAnnuler={() => setConfirmation(null)}
        onConfirmer={() => { setConfirmation(null); appeler(() => axios.delete(`${API}/bases/${base.id}`), 'Base retirée.') }} />}
    </div>
  )
}

function OngletBases({ signaler, ouvrirCompteRendu }: { signaler: (g: 'ok' | 'erreur', t: string) => void; ouvrirCompteRendu: (id: number) => void }) {
  const qc = useQueryClient()
  const [creation, setCreation] = useState(false)
  const { data: taches = [] } = useTaches()
  const enTache = taches.some(t => t.statut === 'en_cours')
  const { data: bases = [], isError, error } = useQuery<any[]>({
    queryKey: ['reprise-bases'], queryFn: () => axios.get(`${API}/bases`).then(r => r.data),
    refetchInterval: enTache ? 5000 : false,
  })
  // La fin d'une tâche change le dernier compte rendu de la base : la liste se relit aussitôt.
  const tacheAvant = useRef(enTache)
  useEffect(() => {
    if (tacheAvant.current && !enTache) qc.invalidateQueries({ queryKey: ['reprise-bases'] })
    tacheAvant.current = enTache
  }, [enTache, qc])
  const { data: sites = [] } = useQuery<any[]>({ queryKey: ['sites'], queryFn: () => axios.get('/api/sites').then(r => r.data) })
  if (isError) return <Cadre titre="Bases"><p className="text-sm text-red-700">{messageErreur(error)}</p></Cadre>
  return (
    <>
      <Cadre titre="Bases de la campagne"
        aide="Déclarez une base par catalogue quitté, puis déposez le paquet produit par son connecteur. Le préfixe distingue les identifiants : la notice n° 1 d'une base n'est jamais prise pour celle d'une autre. L'ordre fixe la base dont la notice est retenue lorsqu'un doublon se présente : chargez la tête de réseau d'abord.">
        {bases.map(b => <LigneBase key={b.id} base={b} sites={sites} signaler={signaler} ouvrirCompteRendu={ouvrirCompteRendu} enTache={enTache} />)}
        {!bases.length && !creation && <p className="text-sm text-gray-500 mb-3">Aucune base déclarée.</p>}
        {creation
          ? <FormulaireBase initiale={null} sites={sites} signaler={signaler} onFini={() => { setCreation(false); qc.invalidateQueries({ queryKey: ['reprise-bases'] }) }} />
          : <button type="button" className={boutonPrincipal} onClick={() => setCreation(true)}><Plus size={13} /> Déclarer une base</button>}
      </Cadre>
      <ConnecteursExports bases={bases} signaler={signaler} />
      <PanneauTaches />
    </>
  )
}

// ── Connecteurs par exports tabulaires ─────────────────────────

const LIBELLES_EXPORTS: Record<string, string> = {
  notices: 'Notices', exemplaires: 'Exemplaires', lecteurs: 'Lecteurs', prets: 'Prêts en cours', reservations: 'Réservations',
  abonnements: 'Abonnements', etats: 'États de collection', fascicules: 'Fascicules', historique: 'Historique des prêts', amendes: 'Amendes', autorites: 'Autorités',
}

function ConnecteursExports({ bases, signaler }: { bases: any[]; signaler: (g: 'ok' | 'erreur', t: string) => void }) {
  const qc = useQueryClient()
  const { data: connecteurs = [] } = useQuery<any[]>({ queryKey: ['reprise-connecteurs'], queryFn: () => axios.get(`${API}/connecteurs`).then(r => r.data) })
  const [code, setCode] = useState('syrtis')
  const courant = connecteurs.find(c => c.code === code)
  const { data, refetch, error } = useQuery<any>({
    queryKey: ['reprise-correspondance', code], enabled: !!courant?.disponible, retry: false,
    queryFn: () => axios.get(`${API}/connecteurs/${code}/correspondance`).then(r => r.data),
  })
  const [contenu, setContenu] = useState<any>(null)
  const [exportCourant, setExportCourant] = useState('notices')
  const [colonnesRecues, setColonnesRecues] = useState<{ nom: string; cible?: string | null }[]>([])
  const [baseId, setBaseId] = useState('')
  const [depots, setDepots] = useState<Record<string, File | undefined>>({})
  const [enCours, setEnCours] = useState(false)
  const [demander, boite] = useConfirmation()
  useEffect(() => { if (data) setContenu(data.contenu) }, [data])
  const regle = contenu?.fichiers?.[exportCourant]
  const lignes: [string, string][] = Object.entries(regle?.colonnes ?? {}) as [string, string][]
  const poserLignes = (suite: [string, string][]) => setContenu((c: any) => ({ ...c, fichiers: { ...c.fichiers, [exportCourant]: { ...(c.fichiers?.[exportCourant] ?? {}), colonnes: Object.fromEntries(suite) } } }))
  const enregistrer = async () => {
    try { await axios.put(`${API}/connecteurs/${code}/correspondance`, contenu); signaler('ok', 'Correspondance enregistrée.'); refetch(); qc.invalidateQueries({ queryKey: ['reprise-connecteurs'] }) }
    catch (e) { signaler('erreur', messageErreur(e)) }
  }
  const retablir = async () => {
    if (!await demander('Revenir à la correspondance par défaut de ce connecteur ? Vos réglages seront perdus.', 'Revenir')) return
    try { await axios.delete(`${API}/connecteurs/${code}/correspondance`); signaler('ok', 'Correspondance par défaut rétablie.'); refetch(); qc.invalidateQueries({ queryKey: ['reprise-connecteurs'] }) }
    catch (e) { signaler('erreur', messageErreur(e)) }
  }
  const lireEntete = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0]; e.target.value = ''
    if (!f) return
    const donnees = new FormData(); donnees.append('fichier', f); donnees.append('export', exportCourant)
    try { const r = await axios.post(`${API}/connecteurs/${code}/colonnes`, donnees); setColonnesRecues(r.data.colonnes) }
    catch (err) { signaler('erreur', messageErreur(err)) }
  }
  const convertir = async () => {
    const donnees = new FormData(); donnees.append('connecteur', code)
    Object.entries(depots).forEach(([nom, f]) => { if (f) donnees.append(nom, f) })
    setEnCours(true)
    try {
      const r = await axios.post(`${API}/bases/${baseId}/convertir`, donnees)
      const c = r.data.manifest?.comptages ?? {}
      signaler('ok', `Paquet produit et déposé : ${Object.entries(c).map(([k, v]) => `${k} ${v}`).join(', ') || 'aucune ligne'}.`)
      setDepots({}); qc.invalidateQueries({ queryKey: ['reprise-bases'] })
    } catch (err) { signaler('erreur', messageErreur(err)) } finally { setEnCours(false) }
  }
  const ajouterRecues = () => {
    const connues = new Set(lignes.map(([k]) => k.toLowerCase()))
    poserLignes([...lignes, ...colonnesRecues.filter(c => !c.cible && !connues.has(c.nom.toLowerCase())).map(c => [c.nom, ''] as [string, string])])
    setColonnesRecues([])
  }
  return (
    <Cadre titre="Convertir des exports tabulaires et ISO 2709"
      aide="Pour un logiciel qui livre des exports à plat, réglez ici quelle colonne va où, puis déposez les exports : le connecteur produit le paquet de la base. Une colonne sans cible est écartée, et le manifeste du paquet la nomme. La correspondance par défaut reste une hypothèse tant qu'elle n'a pas rencontré un export réel.">
      {boite}
      <div data-testid="connecteurs-exports" className="space-y-3">
        <div className="flex flex-wrap items-end gap-3">
          <label className={etiquette}>Connecteur
            <select className={champ} value={code} onChange={e => { setCode(e.target.value); setContenu(null); setColonnesRecues([]) }}>
              {connecteurs.map(c => <option key={c.code} value={c.code}>{c.libelle}{c.reglee ? ', réglé' : ''}</option>)}
            </select></label>
          <label className={etiquette}>Export
            <select className={champ} value={exportCourant} onChange={e => { setExportCourant(e.target.value); setColonnesRecues([]) }}>
              {(data?.exports ?? []).filter((n: string) => contenu?.fichiers?.[n]).map((n: string) => <option key={n} value={n}>{LIBELLES_EXPORTS[n] ?? n}</option>)}
            </select></label>
          <label className={bouton}>Lire les colonnes d'un export<input type="file" className="sr-only" onChange={lireEntete} /></label>
        </div>
        {courant && !courant.disponible && <p role="alert" className="text-sm text-amber-700">Le dépôt des connecteurs n'est pas monté sur cette instance. La console reçoit alors seulement des paquets déjà produits.</p>}
        {!!error && <p role="alert" className="text-sm text-red-700">{messageErreur(error)}</p>}
        {colonnesRecues.length > 0 && (
          <div className="text-xs border border-gray-100 rounded-lg p-3">
            <p className="font-medium text-gray-700 mb-1">Colonnes lues dans l'export</p>
            <ul className="grid sm:grid-cols-2 gap-x-4">{colonnesRecues.map(c => <li key={c.nom} className={c.cible ? 'text-gray-600' : 'text-amber-700'}>{c.nom} : {c.cible || 'sans cible'}</li>)}</ul>
            {colonnesRecues.some(c => !c.cible) && <button type="button" className="mt-2 text-primary underline" onClick={ajouterRecues}>Ajouter les colonnes sans cible à la correspondance</button>}
          </div>
        )}
        {regle && (
          <div className="overflow-x-auto">
            <table className="w-full text-sm" data-testid="correspondance-colonnes">
              <thead className="text-xs text-gray-500 text-left"><tr><th className="py-1 pr-2">Colonne de l'export</th><th className="py-1 pr-2">Cible{exportCourant === 'notices' ? ' (001, 200$a…)' : ' du paquet'}</th><th /></tr></thead>
              <tbody>
                {lignes.map(([colonne, cible], i) => (
                  <tr key={i}>
                    <td className="py-1 pr-2"><input aria-label={`Colonne ${i + 1}`} className={champ} value={colonne} onChange={e => poserLignes(lignes.map((l, j) => (j === i ? [e.target.value, l[1]] : l)))} /></td>
                    <td className="py-1 pr-2"><input aria-label={`Cible de ${colonne}`} className={champ} value={cible} onChange={e => poserLignes(lignes.map((l, j) => (j === i ? [l[0], e.target.value] : l)))} /></td>
                    <td className="py-1"><button type="button" aria-label={`Retirer ${colonne}`} className="text-xs text-red-700 underline" onClick={() => poserLignes(lignes.filter((_, j) => j !== i))}>Retirer</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="flex flex-wrap gap-2 mt-2">
              <button type="button" className={bouton} onClick={() => poserLignes([...lignes, ['', '']])}>Ajouter une colonne</button>
              <button type="button" className={boutonPrincipal} onClick={enregistrer}>Enregistrer la correspondance</button>
              {data?.reglee && <button type="button" className={bouton} onClick={retablir}>Revenir au défaut</button>}
            </div>
          </div>
        )}
        <div className="border-t border-gray-50 pt-3 space-y-2">
          <label className={etiquette}>Base à alimenter
            <select className={champ} value={baseId} onChange={e => setBaseId(e.target.value)}>
              <option value="">Choisir…</option>{bases.map(b => <option key={b.id} value={b.id}>{b.libelle}</option>)}
            </select></label>
          <div className="grid sm:grid-cols-3 gap-2">
            {[['unimarc', 'Notices, ISO 2709'], ...(code === 'syrtis' ? [['notices', 'Notices, export tabulaire']] : []), ...['exemplaires', 'lecteurs', 'prets', 'reservations', 'abonnements', 'etats', 'fascicules', 'historique', 'amendes', 'autorites'].map(n => [n, LIBELLES_EXPORTS[n]])].map(([nom, libelle]) => (
              <label key={nom} className={etiquette}>{libelle}<input type="file" className="text-xs w-full" onChange={e => { const f = e.target.files?.[0]; setDepots(d => ({ ...d, [nom]: f })) }} /></label>
            ))}
          </div>
          <button type="button" className={boutonPrincipal} disabled={!baseId || enCours || !courant?.disponible || (!depots.unimarc && !depots.notices)} onClick={convertir}>{enCours ? 'Conversion en cours…' : 'Convertir et déposer le paquet'}</button>
        </div>
      </div>
    </Cadre>
  )
}

// ── Réglages ─────────────────────────────────────────────────────────────────

function OngletReglages({ signaler }: { signaler: (g: 'ok' | 'erreur', t: string) => void }) {
  const { data, refetch } = useQuery<any>({ queryKey: ['reprise-reglages'], queryFn: () => axios.get(`${API}/reglages`).then(r => r.data) })
  const [r, setR] = useState<any>(null)
  useEffect(() => { if (data && !r) setR(data.reglages) }, [data, r])
  if (!r || !data) return <Loader2 size={16} className="animate-spin text-gray-400" />
  const section = (nom: string, modif: any) => setR((p: any) => ({ ...p, [nom]: { ...p[nom], ...modif } }))
  const profils: any[] = r.recouvrement.profils
  const poserProfil = (i: number, modif: any) => section('recouvrement', { profils: profils.map((x, j) => (j === i ? { ...x, ...modif } : x)) })
  const criteres: any[] = r.dedoublonnage.criteres
  const deplacer = (i: number, sens: number) => {
    const copie = [...criteres]
    const [c] = copie.splice(i, 1)
    copie.splice(i + sens, 0, c)
    section('dedoublonnage', { criteres: copie })
  }
  const exclusions: any[] = r.blanc_montmayeur.exclusions
  const zones995 = Object.entries(r.exemplaires_995 as Record<string, string>)
  const enregistrer = async () => {
    try {
      const reponse = await axios.put(`${API}/reglages`, r)
      setR(reponse.data)
      refetch()
      signaler('ok', 'Réglages enregistrés : la prochaine exécution les applique.')
    } catch (e) { signaler('erreur', messageErreur(e)) }
  }
  return (
    <>
      <Cadre titre="Dédoublonnage des notices entre bases" aide="Les critères actifs s'essaient dans l'ordre affiché. La notice retenue reste celle chargée la première, et les exemplaires de la seconde s'y rattachent.">
        <div className="space-y-2 mb-3">
          <Case libelle="Rapprocher les notices" valeur={r.dedoublonnage.actif} onChange={v => section('dedoublonnage', { actif: v })} />
          {criteres.map((c, i) => (
            <div key={c.cle} className="flex items-center gap-2 ml-5">
              <Case libelle={LIBELLES_CRITERES[c.cle] ?? c.cle} valeur={c.actif}
                onChange={v => section('dedoublonnage', { criteres: criteres.map((x, j) => (j === i ? { ...x, actif: v } : x)) })} />
              <button type="button" className="text-xs text-gray-400 disabled:opacity-30" disabled={i === 0} aria-label="Monter" onClick={() => deplacer(i, -1)}>▲</button>
              <button type="button" className="text-xs text-gray-400 disabled:opacity-30" disabled={i === criteres.length - 1} aria-label="Descendre" onClick={() => deplacer(i, 1)}>▼</button>
            </div>
          ))}
          <Case libelle="Comparer aussi les titres : deux titres trop différents empêchent le rapprochement" valeur={r.dedoublonnage.verifier_titre} onChange={v => section('dedoublonnage', { verifier_titre: v })} />
          <Case libelle="Rapprocher aussi deux notices d'une même base" valeur={r.dedoublonnage.meme_base} onChange={v => section('dedoublonnage', { meme_base: v })} />
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 max-w-2xl">
          <label className={etiquette}>Ressemblance minimale des titres (0 à 1)
            <input type="number" step="0.05" min="0" max="1" className={champ} value={r.dedoublonnage.seuil_titre} onChange={e => section('dedoublonnage', { seuil_titre: e.target.value })} />
          </label>
          <label className={etiquette}>Zones cumulées sur la notice retenue, séparées par des virgules
            <input className={champ} value={listeVersTexte(r.dedoublonnage.zones_a_cumuler)} onChange={e => section('dedoublonnage', { zones_a_cumuler: texteVersListe(e.target.value) })} />
          </label>
        </div>
      </Cadre>

      <Cadre titre="Recouvrement" aide="Le premier profil dont les critères conviennent à la notice s'applique. Un critère laissé vide n'écarte rien. Une notice non recouverte reste chargée telle quelle, et le compte rendu en donne la raison. Une zone écrasée que la source ne porte pas reste locale. Le motif 6XX désigne toutes les zones de 600 à 699.">
        <div className="mb-3"><Case libelle="Recouvrir les notices" valeur={r.recouvrement.actif} onChange={v => section('recouvrement', { actif: v })} /></div>
        {profils.map((p, i) => (
          <div key={i} className="border border-gray-100 rounded-lg p-3 mb-3">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <label className={etiquette}>Nom<input className={champ} value={p.nom} onChange={e => poserProfil(i, { nom: e.target.value })} /></label>
              <label className={etiquette}>Source
                <select className={champ} value={p.source} onChange={e => poserProfil(i, { source: e.target.value })}>
                  {data.sources.map((s: string) => <option key={s} value={s}>{LIBELLES_SOURCES[s] ?? s}</option>)}
                </select>
              </label>
              <label className={etiquette}>Types de document<input className={champ} value={listeVersTexte(p.types_doc)} onChange={e => poserProfil(i, { types_doc: texteVersListe(e.target.value) })} /></label>
              <label className={etiquette}>Lots<input className={champ} value={listeVersTexte(p.lots)} onChange={e => poserProfil(i, { lots: texteVersListe(e.target.value).map(Number).filter(n => !isNaN(n)) })} /></label>
              <label className={etiquette}>Collections désignées<input className={champ} value={listeVersTexte(p.collections)} onChange={e => poserProfil(i, { collections: texteVersListe(e.target.value) })} /></label>
              <label className={etiquette}>Zones écrasées<input className={champ} value={listeVersTexte(p.zones_ecrasees)} onChange={e => poserProfil(i, { zones_ecrasees: texteVersListe(e.target.value) })} /></label>
            </div>
            <div className="flex flex-wrap items-center gap-4 mt-2">
              {data.cles.map((c: string) => (
                <Case key={c} libelle={`Clé ${LIBELLES_CRITERES[c] ?? c}`} valeur={(p.cles ?? []).includes(c)}
                  onChange={v => poserProfil(i, { cles: v ? [...(p.cles ?? []), c] : p.cles.filter((x: string) => x !== c) })} />
              ))}
              {['titre', 'auteur', 'date'].map(c => (
                <Case key={c} libelle={`Exiger : ${c}`} valeur={(p.exiger ?? []).includes(c)}
                  onChange={v => poserProfil(i, { exiger: v ? [...(p.exiger ?? []), c] : p.exiger.filter((x: string) => x !== c) })} />
              ))}
              <button type="button" className={boutonDanger} onClick={() => section('recouvrement', { profils: profils.filter((_, j) => j !== i) })}><Trash2 size={12} /> Retirer ce profil</button>
            </div>
          </div>
        ))}
        <button type="button" className={bouton} onClick={() => section('recouvrement', { profils: [...profils, { nom: 'Nouveau profil', types_doc: [], lots: [], collections: [], source: 'bnf', cles: ['isbn'], exiger: ['titre'], zones_ecrasees: [] }] })}><Plus size={13} /> Ajouter un profil</button>
      </Cadre>

      <Cadre titre="Blanc-Montmayeur" aide="Sur toute notice qui n'est pas exclue, la vedette repérée par son marqueur cède la place à RAMEAU. Une seule valeur d'exclusion portée par un exemplaire suffit à garder la vedette : fonds local, documentaires filmés, fiction.">
        <div className="space-y-2 mb-3">
          <Case libelle="Remplacer Blanc-Montmayeur par RAMEAU" valeur={r.blanc_montmayeur.actif} onChange={v => section('blanc_montmayeur', { actif: v })} />
          <Case libelle="Garder la vedette lorsqu'aucune vedette RAMEAU ne la remplace" valeur={r.blanc_montmayeur.conserver_sans_rameau} onChange={v => section('blanc_montmayeur', { conserver_sans_rameau: v })} />
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 max-w-3xl mb-3">
          <label className={etiquette}>Marqueurs<input className={champ} value={listeVersTexte(r.blanc_montmayeur.marqueurs)} onChange={e => section('blanc_montmayeur', { marqueurs: texteVersListe(e.target.value) })} /></label>
          <label className={etiquette}>Zones<input className={champ} value={listeVersTexte(r.blanc_montmayeur.zones)} onChange={e => section('blanc_montmayeur', { zones: texteVersListe(e.target.value) })} /></label>
          <label className={etiquette}>Sous-zone du marqueur<input className={champ} value={r.blanc_montmayeur.sous_zone} onChange={e => section('blanc_montmayeur', { sous_zone: e.target.value })} /></label>
        </div>
        {exclusions.map((x, i) => (
          <div key={i} className="flex flex-wrap items-end gap-2 mb-2">
            <label className={etiquette}>Exclure selon
              <select className={champ} value={x.champ} onChange={e => section('blanc_montmayeur', { exclusions: exclusions.map((y, j) => (j === i ? { ...y, champ: e.target.value } : y)) })}>
                {data.champs_collection.map((c: string) => <option key={c} value={c}>{LIBELLES_CHAMPS[c] ?? c}</option>)}
              </select>
            </label>
            <label className={clsx(etiquette, 'flex-1 min-w-[16rem]')}>Valeurs<input className={champ} value={listeVersTexte(x.valeurs)} onChange={e => section('blanc_montmayeur', { exclusions: exclusions.map((y, j) => (j === i ? { ...y, valeurs: texteVersListe(e.target.value) } : y)) })} /></label>
            <button type="button" className={boutonDanger} aria-label="Retirer cette exclusion" onClick={() => section('blanc_montmayeur', { exclusions: exclusions.filter((_, j) => j !== i) })}><Trash2 size={12} /></button>
          </div>
        ))}
        <button type="button" className={bouton} onClick={() => section('blanc_montmayeur', { exclusions: [...exclusions, { champ: 'section', valeurs: [] }] })}><Plus size={13} /> Ajouter une exclusion</button>
      </Cadre>

      <Cadre titre="Collisions et historique">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 max-w-3xl mb-3">
          <label className={etiquette}>Code-barres déjà pris
            <select className={champ} value={r.collisions.code_barres} onChange={e => section('collisions', { code_barres: e.target.value })}>
              <option value="suspendre">Suspendre la ligne et attendre une décision</option>
              <option value="prefixer">Préfixer aussitôt par le préfixe de la base</option>
            </select>
          </label>
          <label className={etiquette}>Numéro de carte déjà pris
            <select className={champ} value={r.collisions.numero_carte} onChange={e => section('collisions', { numero_carte: e.target.value })}>
              <option value="suspendre">Suspendre la ligne et attendre une décision</option>
              <option value="prefixer">Préfixer aussitôt par le préfixe de la base</option>
            </select>
          </label>
          <label className={etiquette}>Historique repris depuis le
            <input type="date" className={champ} value={r.historique.depuis} onChange={e => section('historique', { depuis: e.target.value })} />
          </label>
        </div>
        <Case libelle="Dans le délai de rétention, garder le lien entre le prêt rendu et son lecteur" valeur={r.historique.reprendre_lecteur} onChange={v => section('historique', { reprendre_lecteur: v })} />
        <p className="text-xs text-gray-500 mt-1">Au-delà de ce délai, réglé dans les paramètres généraux, le mouvement n'est repris qu'anonyme, sauf demande de conservation portée par la source.</p>
      </Cadre>

      <Cadre titre="Autorités">
        <div className="mb-3"><Case libelle="Dériver les autorités des zones 6XX et 7XX après le chargement" valeur={r.autorites.deriver} onChange={v => section('autorites', { deriver: v })} /></div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 max-w-3xl">
          <label className={etiquette}>Marqueurs de RAMEAU en sous-zone $2<input className={champ} value={listeVersTexte(r.autorites.rameau_marqueurs)} onChange={e => section('autorites', { rameau_marqueurs: texteVersListe(e.target.value) })} /></label>
          <label className={etiquette}>Revérifier à la BnF tous les (jours, 0 pour ne jamais le faire)
            <input type="number" min="0" className={champ} value={r.verification_autorites.frequence_jours} onChange={e => section('verification_autorites', { frequence_jours: e.target.value })} />
          </label>
          <label className={etiquette}>Taille du lot de la nuit
            <input type="number" min="1" className={champ} value={r.verification_autorites.lot} onChange={e => section('verification_autorites', { lot: e.target.value })} />
          </label>
        </div>
      </Cadre>

      <Cadre titre="Exemplaires portés par la zone 995" aide="Pour un paquet dont les exemplaires restent dans les notices : la sous-zone à gauche, le champ d'exemplaire à droite. Une sous-zone sans cible reste dans la note interne de l'exemplaire. Le manifeste du paquet peut imposer ses propres valeurs.">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-2 max-w-3xl">
          {zones995.map(([sz, cible]) => (
            <label key={sz} className={etiquette}>$ {sz}
              <input className={champ} value={cible} onChange={e => setR((p: any) => ({ ...p, exemplaires_995: { ...p.exemplaires_995, [sz]: e.target.value } }))} />
            </label>
          ))}
        </div>
      </Cadre>

      <div className="sticky bottom-0 py-3"><button type="button" className={boutonPrincipal} onClick={enregistrer}><Save size={13} /> Enregistrer les réglages</button></div>
    </>
  )
}

// ── Correspondances ──────────────────────────────────────────────────────────

function OngletCorrespondances({ signaler }: { signaler: (g: 'ok' | 'erreur', t: string) => void }) {
  const qc = useQueryClient()
  const [baseId, setBaseId] = useState<number>(0)
  const [famille, setFamille] = useState('')
  const [nouvelle, setNouvelle] = useState({ famille: 'statut_exemplaire', valeur_source: '', valeur_cible: '' })
  const [cibles, setCibles] = useState<Record<string, string>>({})
  const fichier = useRef<HTMLInputElement>(null)
  const { data: bases = [] } = useQuery<any[]>({ queryKey: ['reprise-bases'], queryFn: () => axios.get(`${API}/bases`).then(r => r.data) })
  const { data: reglages } = useQuery<any>({ queryKey: ['reprise-reglages'], queryFn: () => axios.get(`${API}/reglages`).then(r => r.data) })
  const familles: string[] = reglages?.familles ?? []
  const { data: lignes = [] } = useQuery<any[]>({
    queryKey: ['reprise-correspondances', baseId, famille],
    queryFn: () => axios.get(`${API}/correspondances`, { params: { base_id: baseId, ...(famille ? { famille } : {}) } }).then(r => r.data),
  })
  const base = bases.find(b => b.id === baseId)
  const { data: valeurs } = useQuery<any>({
    queryKey: ['reprise-valeurs', baseId],
    enabled: !!baseId && !!base?.paquet_nom && !base?.paquet_detruit_le,
    queryFn: () => axios.get(`${API}/bases/${baseId}/valeurs`).then(r => r.data),
  })
  const rafraichir = () => { qc.invalidateQueries({ queryKey: ['reprise-correspondances'] }); qc.invalidateQueries({ queryKey: ['reprise-valeurs'] }) }
  const poser = async (corps: any) => {
    try { await axios.post(`${API}/correspondances`, corps); signaler('ok', 'Correspondance enregistrée.'); rafraichir(); return true }
    catch (e) { signaler('erreur', messageErreur(e)); return false }
  }
  const charger = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0]
    e.target.value = ''
    if (!f) return
    const donnees = new FormData()
    donnees.append('fichier', f)
    donnees.append('base_id', String(baseId))
    try {
      const r = await axios.post(`${API}/correspondances/fichier`, donnees)
      signaler('ok', `${r.data.lignes} correspondance(s) chargée(s).`)
      rafraichir()
    } catch (err) { signaler('erreur', messageErreur(err)) }
  }
  return (
    <>
      <Cadre titre="Tables de correspondance" aide="Une ligne propre à une base l'emporte sur une ligne commune à toutes. Une valeur de statut sans correspondance rejette l'exemplaire, et le compte rendu le dit : complétez la table, puis rejouez la base.">
        <div className="flex flex-wrap items-end gap-2 mb-3">
          <label className={etiquette}>Portée
            <select className={champ} value={baseId} onChange={e => setBaseId(Number(e.target.value))}>
              <option value={0}>Toutes les bases</option>
              {bases.map(b => <option key={b.id} value={b.id}>{b.libelle}</option>)}
            </select>
          </label>
          <label className={etiquette}>Famille
            <select className={champ} value={famille} onChange={e => setFamille(e.target.value)}>
              <option value="">Toutes</option>
              {familles.map(f => <option key={f} value={f}>{LIBELLES_FAMILLES[f] ?? f}</option>)}
            </select>
          </label>
          <input ref={fichier} type="file" accept=".csv,.txt" className="hidden" aria-label="Fichier de correspondances" onChange={charger} />
          <button type="button" className={bouton} onClick={() => fichier.current?.click()}><FileUp size={13} /> Charger un fichier</button>
          <button type="button" className={bouton} onClick={() => telecharger(`${API}/correspondances/export.csv?base_id=${baseId}`, 'correspondances.csv').catch(e => signaler('erreur', messageErreur(e)))}><Download size={13} /> Exporter</button>
        </div>
        <p className="text-xs text-gray-500 mb-3">Le fichier porte trois colonnes séparées par un point-virgule : famille ; valeur_source ; valeur_cible.</p>
        <div className="flex flex-wrap items-end gap-2 mb-4">
          <label className={etiquette}>Famille
            <select className={champ} value={nouvelle.famille} onChange={e => setNouvelle(p => ({ ...p, famille: e.target.value }))}>
              {familles.map(f => <option key={f} value={f}>{LIBELLES_FAMILLES[f] ?? f}</option>)}
            </select>
          </label>
          <label className={etiquette}>Valeur source<input className={champ} value={nouvelle.valeur_source} onChange={e => setNouvelle(p => ({ ...p, valeur_source: e.target.value }))} /></label>
          <label className={etiquette}>Valeur cible<input className={champ} value={nouvelle.valeur_cible} onChange={e => setNouvelle(p => ({ ...p, valeur_cible: e.target.value }))} /></label>
          <button type="button" className={boutonPrincipal} onClick={async () => { if (await poser({ ...nouvelle, base_id: baseId })) setNouvelle(p => ({ ...p, valeur_source: '', valeur_cible: '' })) }}><Plus size={13} /> Ajouter</button>
        </div>
        <div className="overflow-x-auto max-h-96">
          <table className="w-full text-xs">
            <thead><tr className="text-left text-gray-400"><th className="py-1 pr-3 font-medium">Famille</th><th className="py-1 pr-3 font-medium">Valeur source</th><th className="py-1 pr-3 font-medium">Valeur cible</th><th /></tr></thead>
            <tbody>{lignes.map(l => (
              <tr key={l.id} className="border-t border-gray-50">
                <td className="py-1 pr-3">{LIBELLES_FAMILLES[l.famille] ?? l.famille}</td><td className="py-1 pr-3">{l.valeur_source}</td><td className="py-1 pr-3">{l.valeur_cible}</td>
                <td className="py-1 text-right"><button type="button" aria-label="Retirer" className="text-gray-400 hover:text-red-600"
                  onClick={() => axios.delete(`${API}/correspondances/${l.id}`).then(rafraichir).catch(e => signaler('erreur', messageErreur(e)))}><Trash2 size={13} /></button></td>
              </tr>
            ))}</tbody>
          </table>
          {!lignes.length && <p className="text-xs text-gray-400 py-2">Aucune correspondance pour cette sélection.</p>}
        </div>
      </Cadre>
      {valeurs && (
        <Cadre titre={`Valeurs codées du paquet de ${base?.libelle}`} aide="Ce que le paquet contient vraiment, avec le nombre d'occurrences. Une ligne sans cible garde sa valeur d'origine, sauf le statut d'exemplaire, qui exige une cible.">
          {Object.entries(valeurs as Record<string, any[]>).filter(([, v]) => v.length).map(([fam, vals]) => (
            <div key={fam} className="mb-3">
              <p className="text-xs font-semibold text-gray-600 mb-1">{LIBELLES_FAMILLES[fam] ?? fam}</p>
              {vals.map(v => {
                const cle = `${fam}|${v.valeur}`
                const inscriptible = familles.includes(fam)
                return (
                  <div key={cle} className="flex flex-wrap items-center gap-2 text-xs py-0.5">
                    <span className="w-56 truncate" title={v.valeur}>{v.valeur} <span className="text-gray-400">({v.occurrences})</span></span>
                    {inscriptible ? (
                      <>
                        <input aria-label={`Cible de ${v.valeur}`} className="border border-gray-200 rounded px-2 py-1 text-xs w-48"
                          value={cibles[cle] ?? v.cible ?? ''} onChange={e => setCibles(p => ({ ...p, [cle]: e.target.value }))} />
                        <button type="button" className={bouton} disabled={cibles[cle] === undefined}
                          onClick={() => poser({ base_id: baseId, famille: fam, valeur_source: v.valeur, valeur_cible: cibles[cle] })}>Enregistrer</button>
                      </>
                    ) : <span className="text-gray-500">{v.cible ?? 'valeur reprise telle quelle, en note du lecteur'}</span>}
                  </div>
                )
              })}
            </div>
          ))}
        </Cadre>
      )}
    </>
  )
}

// ── Collisions ───────────────────────────────────────────────────────────────

function LigneCollision({ c, signaler }: { c: any; signaler: (g: 'ok' | 'erreur', t: string) => void }) {
  const qc = useQueryClient()
  const [valeur, setValeur] = useState(c.nouvelle_valeur ?? '')
  const decider = async (decision: string) => {
    try {
      const r = await axios.post(`${API}/collisions/${c.id}/decision`, { decision, nouvelle_valeur: decision === 'nouvelle_valeur' ? valeur : null })
      signaler('ok', r.data.rappel)
      qc.invalidateQueries({ queryKey: ['reprise-collisions'] })
      qc.invalidateQueries({ queryKey: ['reprise-bases'] })
    } catch (e) { signaler('erreur', messageErreur(e)) }
  }
  return (
    <tr className="border-t border-gray-50 align-top">
      <td className="py-2 pr-3">{c.entite === 'code_barres' ? 'Code-barres' : 'Carte de lecteur'}</td>
      <td className="py-2 pr-3 font-medium">{c.valeur}</td>
      <td className="py-2 pr-3">{c.base_code}<div className="text-gray-400">identifiant {c.source_id}</div></td>
      <td className="py-2 pr-3">{c.base_cible ?? 'déjà au catalogue'}
        {c.meme_identite === 1 && <div className="text-amber-700">même nom et même prénom</div>}
        {c.meme_identite === 0 && <div className="text-gray-400">identité différente</div>}
      </td>
      <td className="py-2">
        {c.decision && <p className="mb-1 text-green-700">{LIBELLES_DECISIONS[c.decision] ?? c.decision}{c.nouvelle_valeur ? ` : ${c.nouvelle_valeur}` : ''}{c.decide_par ? ` (${c.decide_par})` : ''}</p>}
        <div className="flex flex-wrap items-center gap-1.5">
          <button type="button" className={bouton} onClick={() => decider('prefixer')}>Préfixer</button>
          <input aria-label="Nouvelle valeur" className="border border-gray-200 rounded px-2 py-1 text-xs w-32" placeholder="Nouvelle valeur" value={valeur} onChange={e => setValeur(e.target.value)} />
          <button type="button" className={bouton} disabled={!valeur.trim()} onClick={() => decider('nouvelle_valeur')}>Attribuer</button>
          {c.entite === 'numero_carte' && <button type="button" className={bouton} onClick={() => decider('meme_compte')}>Même compte</button>}
          <button type="button" className={boutonDanger} onClick={() => decider('ecarter')}>Écarter</button>
        </div>
      </td>
    </tr>
  )
}

function OngletCollisions({ signaler }: { signaler: (g: 'ok' | 'erreur', t: string) => void }) {
  const [aDecider, setADecider] = useState(true)
  const { data: lignes = [] } = useQuery<any[]>({
    queryKey: ['reprise-collisions', aDecider],
    queryFn: () => axios.get(`${API}/collisions`, { params: { a_decider: aDecider } }).then(r => r.data),
  })
  return (
    <Cadre titre="Relevé des collisions" aide="Un code-barres ou un numéro de carte déjà pris dans une autre base suspend la ligne. La décision s'applique au prochain passage de la base, et les prêts et réservations suspendus suivent. Une décision reste valable après un vidage.">
      <div className="mb-3"><Case libelle="Seulement les collisions à décider" valeur={aDecider} onChange={setADecider} /></div>
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead><tr className="text-left text-gray-400">
            <th className="py-1 pr-3 font-medium">Nature</th><th className="py-1 pr-3 font-medium">Valeur</th><th className="py-1 pr-3 font-medium">Base</th>
            <th className="py-1 pr-3 font-medium">Déjà prise par</th><th className="py-1 font-medium">Décision</th>
          </tr></thead>
          <tbody>{lignes.map(c => <LigneCollision key={c.id} c={c} signaler={signaler} />)}</tbody>
        </table>
        {!lignes.length && <p className="text-sm text-gray-500 py-2">Aucune collision {aDecider ? 'à décider' : 'relevée'}.</p>}
      </div>
    </Cadre>
  )
}

// ── Comptes rendus ───────────────────────────────────────────────────────────

function TableVolumes({ volumes }: { volumes: Record<string, Record<string, number>> }) {
  const colonnes = ['source', 'charges', 'existants', 'rapprochees', 'rejets', 'hors_periode', 'hors_retention']
  const autres = (ligne: Record<string, number>) => Object.entries(ligne).filter(([k]) => !colonnes.includes(k))
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-xs">
        <thead><tr className="text-left text-gray-400">
          <th className="py-1 pr-3 font-medium">Catégorie</th>
          {colonnes.map(c => <th key={c} className="py-1 pr-3 font-medium text-right">{LIBELLES_VOLUMES[c]}</th>)}
          <th className="py-1 font-medium">Détail</th>
        </tr></thead>
        <tbody>{Object.entries(volumes).map(([entite, ligne]) => (
          <tr key={entite} className="border-t border-gray-50">
            <td className="py-1 pr-3">{LIBELLES_ENTITES[entite] ?? entite}</td>
            {colonnes.map(c => <td key={c} className={clsx('py-1 pr-3 text-right', c === 'rejets' && ligne[c] ? 'text-red-700 font-medium' : '')}>{ligne[c] ?? '—'}</td>)}
            <td className="py-1 text-gray-500">{autres(ligne).map(([k, v]) => `${LIBELLES_VOLUMES[k] ?? k} : ${v}`).join(' · ')}</td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  )
}

function DetailCompteRendu({ id, signaler }: { id: number; signaler: (g: 'ok' | 'erreur', t: string) => void }) {
  const [nature, setNature] = useState('rejet')
  const [entite, setEntite] = useState('')
  const [page, setPage] = useState(1)
  const { data: cr } = useQuery<any>({ queryKey: ['reprise-cr', id], queryFn: () => axios.get(`${API}/comptes-rendus/${id}`).then(r => r.data) })
  const { data: anomalies } = useQuery<any>({
    queryKey: ['reprise-anomalies', id, nature, entite, page],
    queryFn: () => axios.get(`${API}/comptes-rendus/${id}/anomalies`, { params: { nature, ...(entite ? { entite } : {}), page, taille: 100 } }).then(r => r.data),
  })
  if (!cr) return <Loader2 size={16} className="animate-spin text-gray-400" />
  const entites = Array.from(new Set((cr.synthese_anomalies ?? []).filter((s: any) => s.nature === nature).map((s: any) => s.entite))) as string[]
  return (
    <>
      <Cadre titre={`Compte rendu n° ${cr.id} : ${cr.base_code}`}>
        <div className="flex flex-wrap items-center gap-3 mb-3 text-xs text-gray-600">
          <span>{cr.mode === 'definitive' ? 'Reprise définitive' : 'Reprise à blanc'}</span>
          <span className="font-medium">{LIBELLES_STATUTS[cr.statut] ?? cr.statut}</span>
          <span>Du {dateHeure(cr.debut)} au {dateHeure(cr.fin)}</span>
          <span>Lancée par {cr.lance_par || '—'}</span>
          <button type="button" className={bouton} onClick={() => telecharger(`${API}/comptes-rendus/${id}/export.csv`, `compte_rendu_${id}.csv`).catch(e => signaler('erreur', messageErreur(e)))}><Download size={13} /> Exporter toutes les lignes</button>
        </div>
        {cr.message && <p className="text-sm text-red-700 mb-3">{cr.message}</p>}
        {cr.volumes && <TableVolumes volumes={cr.volumes} />}
      </Cadre>
      {cr.controles && (
        <Cadre titre="Contrôle d'exhaustivité" aide="Ces nombres viennent d'une relecture de la base et du paquet : ils ne reprennent pas les compteurs de l'exécution.">
          <table className="w-full text-xs mb-4">
            <thead><tr className="text-left text-gray-400"><th className="py-1 pr-3 font-medium">Lien</th><th className="py-1 pr-3 font-medium text-right">Attendus</th><th className="py-1 pr-3 font-medium text-right">Établis</th><th className="py-1 font-medium text-right">Manquants</th></tr></thead>
            <tbody>{cr.controles.liens.map((c: any) => (
              <tr key={c.lien} className="border-t border-gray-50">
                <td className="py-1 pr-3">{c.ok ? <CheckCircle2 size={12} className="inline text-green-600 mr-1" /> : <AlertTriangle size={12} className="inline text-red-600 mr-1" />}{c.lien}</td>
                <td className="py-1 pr-3 text-right">{c.attendus}</td><td className="py-1 pr-3 text-right">{c.etablis}</td><td className={clsx('py-1 text-right', c.manquants ? 'text-red-700 font-medium' : '')}>{c.manquants}</td>
              </tr>
            ))}</tbody>
          </table>
          <table className="w-full text-xs">
            <thead><tr className="text-left text-gray-400"><th className="py-1 pr-3 font-medium">Rapprochement</th><th className="py-1 pr-3 font-medium text-right">Source</th><th className="py-1 pr-3 font-medium text-right">Traitées</th><th className="py-1 font-medium text-right">Écart</th></tr></thead>
            <tbody>{cr.controles.rapprochement.map((c: any) => (
              <tr key={c.entite} className="border-t border-gray-50">
                <td className="py-1 pr-3">{LIBELLES_ENTITES[c.entite] ?? c.entite}</td><td className="py-1 pr-3 text-right">{c.source}</td><td className="py-1 pr-3 text-right">{c.traites}</td>
                <td className={clsx('py-1 text-right', c.ecart ? 'text-red-700 font-medium' : '')}>{c.ecart}</td>
              </tr>
            ))}</tbody>
          </table>
        </Cadre>
      )}
      <Cadre titre="Lignes à examiner">
        <div className="flex flex-wrap items-end gap-2 mb-3">
          <label className={etiquette}>Nature
            <select className={champ} value={nature} onChange={e => { setNature(e.target.value); setEntite(''); setPage(1) }}>
              {Object.entries(LIBELLES_NATURES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          <label className={etiquette}>Catégorie
            <select className={champ} value={entite} onChange={e => { setEntite(e.target.value); setPage(1) }}>
              <option value="">Toutes</option>
              {entites.map(x => <option key={x} value={x}>{LIBELLES_ENTITES[x] ?? x}</option>)}
            </select>
          </label>
          <span className="text-xs text-gray-500 pb-2">{anomalies?.total ?? 0} ligne(s)</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead><tr className="text-left text-gray-400"><th className="py-1 pr-3 font-medium">Catégorie</th><th className="py-1 pr-3 font-medium">Identifiant d'origine</th><th className="py-1 font-medium">Motif</th></tr></thead>
            <tbody>{(anomalies?.lignes ?? []).map((a: any, i: number) => (
              <tr key={i} className="border-t border-gray-50"><td className="py-1 pr-3">{LIBELLES_ENTITES[a.entite] ?? a.entite}</td><td className="py-1 pr-3">{a.source_id}</td><td className="py-1">{a.motif}</td></tr>
            ))}</tbody>
          </table>
        </div>
        {(anomalies?.total ?? 0) > 100 && (
          <div className="flex items-center gap-2 mt-3">
            <button type="button" className={bouton} disabled={page <= 1} onClick={() => setPage(p => p - 1)}>Précédent</button>
            <span className="text-xs text-gray-500">Page {page}</span>
            <button type="button" className={bouton} disabled={page * 100 >= (anomalies?.total ?? 0)} onClick={() => setPage(p => p + 1)}>Suivant</button>
          </div>
        )}
      </Cadre>
    </>
  )
}

function OngletComptes({ choisi, choisir, signaler }: { choisi: number | null; choisir: (id: number | null) => void; signaler: (g: 'ok' | 'erreur', t: string) => void }) {
  const { data: liste = [] } = useQuery<any[]>({ queryKey: ['reprise-comptes'], queryFn: () => axios.get(`${API}/comptes-rendus`).then(r => r.data), refetchInterval: 15000 })
  const { data: consolide } = useQuery<any>({ queryKey: ['reprise-consolide'], queryFn: () => axios.get(`${API}/consolide`).then(r => r.data) })
  return (
    <>
      {consolide && Object.keys(consolide.total ?? {}).length > 0 && (
        <Cadre titre="Campagne consolidée" aide="Dernier compte rendu de chaque base, réunis. Une notice rapprochée compte dans la base qui l'a portée et dans celle qui l'a rejointe.">
          <TableVolumes volumes={consolide.total} />
        </Cadre>
      )}
      <Cadre titre="Comptes rendus conservés">
        <div className="overflow-x-auto max-h-72">
          <table className="w-full text-xs">
            <thead><tr className="text-left text-gray-400"><th className="py-1 pr-3 font-medium">N°</th><th className="py-1 pr-3 font-medium">Base</th><th className="py-1 pr-3 font-medium">Mode</th><th className="py-1 pr-3 font-medium">État</th><th className="py-1 pr-3 font-medium">Fin</th><th /></tr></thead>
            <tbody>{liste.map(c => (
              <tr key={c.id} className={clsx('border-t border-gray-50', c.id === choisi && 'bg-primary/5')}>
                <td className="py-1 pr-3">{c.id}</td><td className="py-1 pr-3">{c.base_code}</td><td className="py-1 pr-3">{c.mode === 'definitive' ? 'Définitive' : 'À blanc'}</td>
                <td className="py-1 pr-3">{LIBELLES_STATUTS[c.statut] ?? c.statut}</td><td className="py-1 pr-3">{dateHeure(c.fin)}</td>
                <td className="py-1 text-right"><button type="button" className={bouton} onClick={() => choisir(c.id)}>Ouvrir</button></td>
              </tr>
            ))}</tbody>
          </table>
          {!liste.length && <p className="text-sm text-gray-500 py-2">Aucune reprise jouée.</p>}
        </div>
      </Cadre>
      {choisi && <DetailCompteRendu key={choisi} id={choisi} signaler={signaler} />}
    </>
  )
}

// ── Autorités et sources ─────────────────────────────────────────────────────

function OngletSources({ signaler }: { signaler: (g: 'ok' | 'erreur', t: string) => void }) {
  const qc = useQueryClient()
  const [limite, setLimite] = useState(2000)
  const [jours, setJours] = useState(0)
  const [confirmation, setConfirmation] = useState<null | 'fournisseur' | 'cache'>(null)
  const fichier = useRef<HTMLInputElement>(null)
  const { data: fichiers = [] } = useQuery<any[]>({ queryKey: ['reprise-fournisseurs'], queryFn: () => axios.get(`${API}/fournisseurs/notices`).then(r => r.data) })
  const appeler = async (action: () => Promise<any>, reussite: (d: any) => string) => {
    try {
      const r = await action()
      signaler('ok', reussite(r.data))
      qc.invalidateQueries({ queryKey: ['reprise-taches'] })
      qc.invalidateQueries({ queryKey: ['reprise-fournisseurs'] })
    } catch (e) { signaler('erreur', messageErreur(e)) }
  }
  const charger = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0]
    e.target.value = ''
    if (!f) return
    const donnees = new FormData()
    donnees.append('fichier', f)
    appeler(() => axios.post(`${API}/fournisseurs/notices`, donnees), d => `Fichier lu : ${d.notices_lues} notice(s), dont ${d.notices_indexees} rangée(s) et ${d.notices_sans_cle} sans clé.`)
  }
  return (
    <>
      <Cadre titre="Autorités de la BnF" aide="Après le recouvrement, les zones 6XX et 7XX portent l'identifiant de l'autorité en $3. Ce traitement va chercher chaque notice d'autorité à la BnF, reprend sa vedette, ses zones et ses renvois, et consigne toute vedette modifiée à l'historique. Une panne de la BnF arrête le lot : le suivant repart du même point.">
        <div className="flex flex-wrap items-end gap-2">
          <label className={etiquette}>Taille du lot<input type="number" min="1" className={champ} value={limite} onChange={e => setLimite(Number(e.target.value))} /></label>
          <label className={etiquette}>Reprendre aussi celles vérifiées il y a plus de (jours, 0 pour aucune)<input type="number" min="0" className={champ} value={jours} onChange={e => setJours(Number(e.target.value))} /></label>
          <button type="button" className={boutonPrincipal} onClick={() => appeler(() => axios.post(`${API}/autorites/actualiser`, { limite, plus_vieilles_que_jours: jours }), () => 'Lot lancé : suivez-le ci-dessous.')}><RefreshCw size={13} /> Actualiser</button>
        </div>
      </Cadre>
      <Cadre titre="Notices de fournisseur" aide="Un fichier UNIMARC de fournisseur couvre les disques et les films que la BnF décrit mal. Le moteur le range par ISBN, ISSN et EAN, et les profils de recouvrement qui citent le fournisseur le lisent.">
        <input ref={fichier} type="file" accept=".mrc,.iso,.dat" className="hidden" aria-label="Fichier UNIMARC de fournisseur" onChange={charger} />
        <div className="flex flex-wrap gap-2 mb-3">
          <button type="button" className={bouton} onClick={() => fichier.current?.click()}><FileUp size={13} /> Charger un fichier</button>
          <button type="button" className={boutonDanger} disabled={!fichiers.length} onClick={() => setConfirmation('fournisseur')}><Trash2 size={13} /> Retirer ces notices</button>
        </div>
        <ul className="text-xs text-gray-600 list-disc ml-4">{fichiers.map(f => <li key={f.fichier}>{f.fichier} : {f.cles} clé(s), chargé le {dateHeure(f.charge_le)}</li>)}</ul>
        {!fichiers.length && <p className="text-xs text-gray-400">Aucun fichier chargé.</p>}
      </Cadre>
      <Cadre titre="Après la reprise">
        <div className="flex flex-wrap gap-2">
          <button type="button" className={bouton} onClick={() => appeler(() => axios.post(`${API}/reindexer`), () => 'Réindexation lancée.')}><Database size={13} /> Réindexer le catalogue</button>
          <button type="button" className={bouton} onClick={() => setConfirmation('cache')}><Trash2 size={13} /> Oublier les réponses de la BnF</button>
        </div>
        <p className="text-xs text-gray-500 mt-2">Le chargement n'indexe pas les notices une à une : réindexez à la fin de la campagne. La BnF ne répond qu'une fois à une même question, et le prochain passage relit ces réponses ; oubliez-les pour tenir compte de ses mises à jour.</p>
      </Cadre>
      <PanneauTaches />
      {confirmation && (
        <div role="dialog" aria-modal="true" aria-label="Confirmation" className="fixed inset-0 z-50 bg-black/30 flex items-center justify-center p-4"
          onKeyDown={e => { if (e.key === 'Escape') setConfirmation(null) }}>
          <div className="bg-white rounded-xl shadow-xl p-5 w-full max-w-md">
            <p className="text-sm text-gray-700">{confirmation === 'fournisseur' ? 'Retirer toutes les notices de fournisseur chargées ?' : 'Oublier toutes les réponses de la BnF ? Le prochain passage interrogera de nouveau la BnF, notice par notice.'}</p>
            <div className="flex justify-end gap-2 mt-4">
              <button type="button" autoFocus className={bouton} onClick={() => setConfirmation(null)}>Annuler</button>
              <button type="button" className={boutonDanger} onClick={() => {
                const c = confirmation
                setConfirmation(null)
                appeler(() => axios.delete(`${API}/${c === 'fournisseur' ? 'fournisseurs/notices' : 'cache-sources'}`), d => `${d.retirees} ligne(s) retirée(s).`)
              }}>Confirmer</button>
            </div>
          </div>
        </div>
      )}
    </>
  )
}

export default function AdminReprise() {
  const [onglet, setOnglet] = useState<Onglet>('bases')
  const [message, setMessage] = useState<{ genre: 'ok' | 'erreur'; texte: string } | null>(null)
  const [compteRendu, setCompteRendu] = useState<number | null>(null)
  const signaler = (genre: 'ok' | 'erreur', texte: string) => setMessage({ genre, texte })
  return (
    <div className="p-6 max-w-6xl">
      <h1 className="text-xl font-semibold text-gray-800 flex items-center gap-2"><Database size={18} /> Reprise et fusion de bases</h1>
      <p className="text-sm text-gray-500 mt-1 mb-4 max-w-3xl">Plusieurs catalogues se réunissent en un seul : chaque base arrive par son paquet, se rejoue autant que nécessaire et garde son compte rendu.</p>
      <div className="flex flex-wrap gap-1 mb-4 border-b border-gray-100" role="tablist">
        {ONGLETS.map(o => (
          <button key={o.cle} type="button" role="tab" aria-selected={onglet === o.cle} onClick={() => { setOnglet(o.cle); setMessage(null) }}
            className={clsx('px-4 py-2 text-sm font-medium rounded-t-lg', onglet === o.cle ? 'text-primary border-b-2 border-primary' : 'text-gray-400 hover:text-gray-700')}>{o.titre}</button>
        ))}
      </div>
      <Bandeau message={message} onFermer={() => setMessage(null)} />
      {onglet === 'bases' && <OngletBases signaler={signaler} ouvrirCompteRendu={id => { setCompteRendu(id); setMessage(null); setOnglet('comptes') }} />}
      {onglet === 'reglages' && <OngletReglages signaler={signaler} />}
      {onglet === 'correspondances' && <OngletCorrespondances signaler={signaler} />}
      {onglet === 'collisions' && <OngletCollisions signaler={signaler} />}
      {onglet === 'comptes' && <OngletComptes choisi={compteRendu} choisir={setCompteRendu} signaler={signaler} />}
      {onglet === 'sources' && <OngletSources signaler={signaler} />}
    </div>
  )
}
