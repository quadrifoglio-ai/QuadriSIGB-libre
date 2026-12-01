import { useState, useRef } from 'react'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { Link } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'
import { DatabaseZap, Upload, Loader2, CheckCircle2, AlertTriangle, ArrowRightLeft, FileText, HardDriveUpload } from 'lucide-react'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'

interface Regle { zone: string; libelle: string; regle_brute: string; commentaire: string; action_par_lot: Record<string, string> }
interface Ligne { source_id: string; titre: string; ean?: string; lot: number | null; statut: string; raison?: string; zones_ecrasees?: string[] }
interface Rapport {
  lignes: Ligne[]; fichier: string; notices_fichier: number; tronque: boolean; plafond: number
  stats: { total: number; convertis: number; passe_plat: number; anomalies: number; par_lot: Record<string, number> }
}
interface RapportRun {
  fichier: string
  anomalies: { source_id: string; lot: number | null; raison: string }[]
  orphelins: string[]
  stats: {
    notices_total: number; notices_chargees: number; notices_existantes: number; anomalies: number
    exemplaires_total: number; exemplaires_charges: number; exemplaires_existants: number; exemplaires_orphelins: number
    par_lot: Record<string, number>
  }
}

interface RapportGestion {
  fichier: string
  stats: Record<string, number>
  anomalies: { source_id: string; raison: string }[]
}

type Format = 'iso2709' | 'csv'
const ACCEPT: Record<Format, string> = {
  iso2709: '.mrc,.iso,.dat,application/octet-stream',
  csv: '.csv,.txt,text/csv',
}

// Les catégories reprises après le catalogue, dans l'ordre où elles se chargent :
// chacune se rattache à ce que la précédente a écrit.
const ETAPES = [
  {
    cle: 'fournisseurs', titre: 'Fournisseurs', route: 'run-fournisseurs',
    aide: "Comptes fournisseurs des acquisitions. À charger avant les commandes, qui s'y rattachent.",
    colonnes: 'source_id ; nom ; contact ; email ; telephone ; adresse ; remise_defaut ; notes',
  },
  {
    cle: 'commandes', titre: 'Commandes et lignes', route: 'run-commandes',
    aide: "Une ligne du fichier par ligne de commande ; les lignes d'un même bon sont regroupées sur commande_source_id.",
    colonnes: 'commande_source_id ; numero ; fournisseur_source_id ; date_commande ; statut_commande ; titre ; auteur ; isbn ; quantite ; prix_unitaire ; remise_pct ; statut_ligne ; notice_source_id ; exercice',
  },
  {
    cle: 'reservations', titre: 'Réservations en cours', route: 'run-reservations',
    aide: 'Demandes en attente, avec leur rang de file. Les usagers et les documents doivent être repris avant.',
    colonnes: 'source_id ; usager_source_id ; notice_source_id ; exemplaire_source_id ; statut ; priorite ; date_resa ; date_expiration ; site_code',
  },
  {
    cle: 'circulation', titre: 'Historique de circulation', route: 'run-circulation',
    aide: "Mouvements passés : prêt, retour, prolongation, transit, perte, désherbage. Les exemplaires doivent être repris avant.",
    colonnes: 'exemplaire_source_id ; type_evenement ; date_evenement ; usager_source_id ; site_code ; details',
  },
] as const

function EtapeGestion({ etape }: { etape: typeof ETAPES[number] }) {
  const [mapping, setMapping] = useState('')
  const [siteId, setSiteId] = useState('1')
  const [rapport, setRapport] = useState<RapportGestion | null>(null)
  const [chargement, setChargement] = useState(false)
  const [erreur, setErreur] = useState('')
  const fichierRef = useRef<HTMLInputElement>(null)

  const lancer = async () => {
    const f = fichierRef.current?.files?.[0]
    if (!f) { setErreur('Sélectionnez un fichier CSV.'); return }
    setChargement(true); setErreur(''); setRapport(null)
    try {
      const fd = new FormData()
      fd.append('file', f)
      fd.append('confirmer', 'true')
      if (etape.cle !== 'fournisseurs') fd.append('site_id', siteId || '1')
      if (mapping.trim()) fd.append('mapping', mapping.trim())
      const r = await axios.post(`/api/migration/${etape.route}`, fd)
      setRapport(r.data)
    } catch (err: any) {
      setErreur(err.response?.data?.detail ?? 'Échec du chargement')
    } finally {
      setChargement(false)
    }
  }

  return (
    <div className="bg-white rounded-2xl border border-gray-200 p-5 space-y-3">
      <div>
        <h3 className="text-sm font-semibold text-gray-800">{etape.titre}</h3>
        <p className="text-xs text-gray-400 mt-0.5">{etape.aide}</p>
      </div>
      <p className="text-xs text-gray-400">
        Colonnes reconnues sans correspondance à déclarer : <span className="font-mono text-gray-500">{etape.colonnes}</span>
      </p>
      <div className="flex flex-wrap items-center gap-4 text-sm">
        <input ref={fichierRef} type="file" accept=".csv,.txt,text/csv" className="text-xs" />
        {etape.cle !== 'fournisseurs' && (
          <label className="flex items-center gap-1 text-gray-500">
            Site
            <input value={siteId} onChange={e => setSiteId(e.target.value)}
              className="w-16 border border-gray-200 rounded px-2 py-1 text-xs" />
          </label>
        )}
        <button onClick={lancer} disabled={chargement}
          className="inline-flex items-center gap-2 bg-primary text-white px-3 py-2 rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">
          {chargement ? <Loader2 size={14} className="animate-spin" /> : <HardDriveUpload size={14} />}
          Charger
        </button>
      </div>
      <textarea value={mapping} onChange={e => setMapping(e.target.value)}
        placeholder={'Correspondance des colonnes, facultative, au format JSON {"Colonne source": "cible"}. Laissez vide si les en-têtes du CSV portent déjà les noms des cibles.'}
        className="w-full text-xs font-mono border border-gray-200 rounded-lg p-2 h-14" />
      {erreur && <p className="text-sm text-red-500">{erreur}</p>}
      {rapport && (
        <div className="text-sm space-y-2 border-t border-gray-100 pt-3">
          <div className="font-medium text-gray-700">{rapport.fichier}</div>
          <div className="flex flex-wrap gap-4 text-xs">
            {Object.entries(rapport.stats).map(([cle, valeur]) => (
              <span key={cle} className={cle === 'anomalies' && valeur > 0 ? 'text-amber-600' : 'text-gray-500'}>
                {cle.replace(/_/g, ' ')} : <strong>{valeur}</strong>
              </span>
            ))}
          </div>
          {rapport.anomalies.length > 0 && (
            <details className="text-xs text-gray-500">
              <summary className="cursor-pointer">Lignes écartées ({rapport.anomalies.length})</summary>
              <ul className="mt-2 space-y-1">
                {rapport.anomalies.slice(0, 100).map((a, i) => (
                  <li key={i}><span className="text-gray-700">{a.source_id || ''}</span> : {a.raison}</li>
                ))}
              </ul>
            </details>
          )}
        </div>
      )}
    </div>
  )
}

export default function AdminMigration() {
  const { isAdminGeneral } = useAuth()
  const [tab, setTab] = useState<'dryrun' | 'run' | 'gestion' | 'rules'>('dryrun')

  // --- Simulation ---
  const [format, setFormat] = useState<Format>('iso2709')
  const [mapping, setMapping] = useState('')
  const [rapport, setRapport] = useState<Rapport | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const fileRef = useRef<HTMLInputElement>(null)

  // --- Chargement réel ---
  const [rFormat, setRFormat] = useState<Format>('iso2709')
  const [rMapping, setRMapping] = useState('')
  const [rMappingEx, setRMappingEx] = useState('')
  const [lotDefaut, setLotDefaut] = useState('')
  const [confirmer, setConfirmer] = useState(false)
  const [rapportRun, setRapportRun] = useState<RapportRun | null>(null)
  const [rLoading, setRLoading] = useState(false)
  const [rError, setRError] = useState('')
  const notFileRef = useRef<HTMLInputElement>(null)
  const exFileRef = useRef<HTMLInputElement>(null)

  const { data: rules } = useQuery<{ lots: number[]; regles: Regle[] }>({
    queryKey: ['migration-rules'],
    queryFn: () => axios.get('/api/migration/rules').then(r => r.data),
  })

  const sLig = useSort<Ligne>(rapport?.lignes ?? [])
  const sReg = useSort<Regle>(rules?.regles ?? [])

  const runDryRun = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0]
    if (!f) return
    setLoading(true); setError(''); setRapport(null)
    try {
      const fd = new FormData()
      fd.append('file', f)
      fd.append('format', format)
      if (format === 'csv' && mapping.trim()) fd.append('mapping', mapping.trim())
      const r = await axios.post('/api/migration/dry-run', fd)
      setRapport(r.data)
    } catch (err: any) {
      setError(err.response?.data?.detail ?? 'Échec de la simulation')
    } finally {
      setLoading(false)
      if (fileRef.current) fileRef.current.value = ''
    }
  }

  const lancerRun = async () => {
    const f = notFileRef.current?.files?.[0]
    if (!f) { setRError('Sélectionnez un fichier de notices.'); return }
    if (!confirmer) { setRError('Cochez la confirmation : ce chargement écrit en base.'); return }
    setRLoading(true); setRError(''); setRapportRun(null)
    try {
      const fd = new FormData()
      fd.append('file', f)
      fd.append('format', rFormat)
      fd.append('confirmer', 'true')
      if (lotDefaut.trim()) fd.append('lot_defaut', lotDefaut.trim())
      if (rFormat === 'csv' && rMapping.trim()) fd.append('mapping', rMapping.trim())
      const ex = exFileRef.current?.files?.[0]
      if (ex) {
        fd.append('fichier_exemplaires', ex)
        if (rMappingEx.trim()) fd.append('mapping_exemplaires', rMappingEx.trim())
      }
      const r = await axios.post('/api/migration/run', fd)
      setRapportRun(r.data)
    } catch (err: any) {
      setRError(err.response?.data?.detail ?? 'Échec du chargement')
    } finally {
      setRLoading(false)
    }
  }

  const statutBadge = (s: string) => {
    if (s === 'converti') return <span className="inline-flex items-center gap-1 text-green-600 text-xs"><CheckCircle2 size={12} /> converti</span>
    if (s === 'passe_plat') return <span className="inline-flex items-center gap-1 text-blue-600 text-xs"><FileText size={12} /> passe-plat</span>
    return <span className="inline-flex items-center gap-1 text-amber-600 text-xs"><AlertTriangle size={12} /> anomalie</span>
  }

  const FormatSelect = ({ value, onChange }: { value: Format; onChange: (f: Format) => void }) => (
    <div className="flex items-center gap-4 text-sm">
      <span className="text-gray-500">Format source :</span>
      {(['iso2709', 'csv'] as const).map(f => (
        <label key={f} className="inline-flex items-center gap-1 cursor-pointer">
          <input type="radio" checked={value === f} onChange={() => onChange(f)} />
          {f === 'iso2709' ? 'ISO 2709 UNIMARC (.mrc)' : 'CSV tabulaire (.csv)'}
        </label>
      ))}
    </div>
  )

  return (
    <div className="p-8 max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
          <DatabaseZap size={22} className="text-primary" /> Reprise de données (migration)
        </h1>
        <p className="text-sm text-gray-400 mt-1">
          Console générique de reprise : notices en ISO 2709 UNIMARC ou CSV, routage par lot,
          alignement BnF et règles d'écrasement. Simulation en lecture seule, puis chargement réel, rejouable sans créer de doublon.
        </p>
        {isAdminGeneral && (
          <p className="text-sm text-gray-500 mt-2">
            Plusieurs catalogues à réunir en un seul ? Passez par la console <Link to="/admin/reprise" className="text-primary underline">Reprise et fusion de bases</Link>.
          </p>
        )}
      </div>

      <div className="flex gap-2 border-b border-gray-100">
        {(['dryrun', 'run', 'gestion', 'rules'] as const).map(t => (
          <button key={t} onClick={() => setTab(t)}
            className={`px-4 py-2 text-sm font-medium border-b-2 -mb-px ${tab === t ? 'border-primary text-primary' : 'border-transparent text-gray-400 hover:text-gray-600'}`}>
            {t === 'dryrun' ? 'Simulation' : t === 'run' ? 'Chargement réel'
              : t === 'gestion' ? 'Données de gestion' : 'Table de conversion'}
          </button>
        ))}
      </div>

      {tab === 'dryrun' && (
        <div className="space-y-4">
          <div className="bg-white rounded-2xl border border-gray-200 p-5 space-y-3">
            <FormatSelect value={format} onChange={setFormat} />
            {format === 'csv' && (
              <textarea value={mapping} onChange={e => setMapping(e.target.value)}
                placeholder={'Correspondance des colonnes, facultative, au format JSON {"Colonne source": "200$a", "N° notice": "source_id"}. Laissez vide si les en-têtes du CSV portent déjà les noms des cibles du format pivot.'}
                className="w-full text-xs font-mono border border-gray-200 rounded-lg p-2 h-20" />
            )}
            <label className="flex items-center gap-2 cursor-pointer bg-primary text-white px-4 py-2.5 rounded-lg text-sm font-medium hover:bg-primary/90 w-max">
              {loading ? <Loader2 size={14} className="animate-spin" /> : <Upload size={14} />}
              Charger un fichier {format === 'iso2709' ? 'ISO 2709 (.mrc)' : 'CSV (.csv)'}
              <input ref={fileRef} type="file" accept={ACCEPT[format]} onChange={runDryRun} className="hidden" disabled={loading} />
            </label>
            <p className="text-xs text-gray-400">Simulation en lecture seule. Alignement BnF en direct (plafonné à 40 notices par fichier).</p>
            {error && <p className="text-sm text-red-500">{error}</p>}
          </div>

          {rapport && (
            <div className="bg-white rounded-2xl border border-gray-200 p-5 space-y-3">
              <div className="flex flex-wrap items-center gap-4 text-sm">
                <span className="font-medium text-gray-700">{rapport.fichier}</span>
                <span className="text-gray-400">{rapport.notices_fichier} notice(s) dans le fichier</span>
                <span className="text-green-600">{rapport.stats.convertis} converties</span>
                <span className="text-blue-600">{rapport.stats.passe_plat} passe-plat</span>
                <span className="text-amber-600">{rapport.stats.anomalies} anomalies</span>
              </div>
              {rapport.tronque && (
                <p className="text-xs text-amber-600">⚠ Fichier tronqué à {rapport.plafond} notices pour la simulation (appels BnF).</p>
              )}
              <table className="w-full text-sm">
                <thead><tr className="text-xs text-gray-400 text-left border-b border-gray-100">
                  <SortHeader label="Notice" sortKey="titre" sort={sLig.sort} onSort={sLig.toggle} className="py-2 pr-3" /><SortHeader label="Lot" sortKey="lot" sort={sLig.sort} onSort={sLig.toggle} className="py-2 pr-3" /><SortHeader label="Statut" sortKey="statut" sort={sLig.sort} onSort={sLig.toggle} className="py-2 pr-3" /><th className="py-2">Détail</th>
                </tr></thead>
                <tbody className="divide-y divide-gray-50">
                  {sLig.sorted.map((l, i) => (
                    <tr key={i}>
                      <td className="py-2 pr-3"><span className="text-gray-800">{l.titre}</span> <span className="text-gray-300 text-xs">{l.source_id}</span></td>
                      <td className="py-2 pr-3 text-gray-500">{l.lot ?? ''}</td>
                      <td className="py-2 pr-3">{statutBadge(l.statut)}</td>
                      <td className="py-2 text-xs text-gray-500">
                        {l.statut === 'converti' && l.zones_ecrasees?.length
                          ? <span className="inline-flex items-center gap-1"><ArrowRightLeft size={11} /> zones BnF : {l.zones_ecrasees.join(', ')}</span>
                          : l.raison ?? ''}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {tab === 'run' && (
        <div className="space-y-4">
          <div className="bg-white rounded-2xl border border-gray-200 p-5 space-y-4">
            <div className="flex items-start gap-2 text-sm bg-amber-50 border border-amber-200 rounded-lg p-3 text-amber-800">
              <AlertTriangle size={16} className="mt-0.5 shrink-0" />
              <span>Ce chargement <strong>écrit en base</strong>. Chaque appel reprend jusqu'à <strong>500 notices</strong>, l'alignement BnF interrogeant l'agence notice par notice. Relancer le même fichier ne crée aucun doublon : la table de correspondance reconnaît les notices déjà reprises. La reprise d'un catalogue complet relève de la phase projet, que Quadrifoglio.ai conduit avec l'établissement.</span>
            </div>

            <FormatSelect value={rFormat} onChange={setRFormat} />
            {rFormat === 'csv' && (
              <textarea value={rMapping} onChange={e => setRMapping(e.target.value)}
                placeholder={'Correspondance des colonnes de notices, facultative, au format JSON {"Colonne": "200$a"}. Laissez vide si les en-têtes portent déjà les noms des cibles du format pivot.'}
                className="w-full text-xs font-mono border border-gray-200 rounded-lg p-2 h-16" />
            )}

            <div className="grid grid-cols-2 gap-4 text-sm">
              <label className="flex flex-col gap-1">
                <span className="text-gray-500">Fichier de notices ({rFormat === 'iso2709' ? '.mrc' : '.csv'})</span>
                <input ref={notFileRef} type="file" accept={ACCEPT[rFormat]} className="text-xs" />
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-gray-500">Exemplaires CSV (optionnel)</span>
                <input ref={exFileRef} type="file" accept=".csv,.txt,text/csv" className="text-xs" />
              </label>
            </div>
            <textarea value={rMappingEx} onChange={e => setRMappingEx(e.target.value)}
              placeholder={'Correspondance des colonnes d\'exemplaires, facultative, au format JSON {"Code barre Document": "code_barres", "Numéro de notice (b)": "notice_source_id", "Localisation": "localisation_code"}.'}
              className="w-full text-xs font-mono border border-gray-200 rounded-lg p-2 h-16" />

            <div className="flex items-center gap-3 text-sm">
              <label className="flex items-center gap-1">
                <span className="text-gray-500">Lot par défaut</span>
                <input value={lotDefaut} onChange={e => setLotDefaut(e.target.value)} placeholder="(zone 990)"
                  className="w-24 border border-gray-200 rounded px-2 py-1 text-xs" />
              </label>
            </div>

            <label className="flex items-center gap-2 text-sm cursor-pointer">
              <input type="checkbox" checked={confirmer} onChange={e => setConfirmer(e.target.checked)} />
              Je confirme l'écriture en base de cette reprise.
            </label>

            <button onClick={lancerRun} disabled={rLoading || !confirmer}
              className="inline-flex items-center gap-2 bg-primary text-white px-4 py-2.5 rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40 w-max">
              {rLoading ? <Loader2 size={14} className="animate-spin" /> : <HardDriveUpload size={14} />}
              Lancer le chargement
            </button>
            {rError && <p className="text-sm text-red-500">{rError}</p>}
          </div>

          {rapportRun && (
            <div className="bg-white rounded-2xl border border-gray-200 p-5 space-y-3 text-sm">
              <div className="font-medium text-gray-700">{rapportRun.fichier}</div>
              <div className="flex flex-wrap gap-4">
                <span className="text-green-600">{rapportRun.stats.notices_chargees} notices chargées</span>
                <span className="text-gray-400">{rapportRun.stats.notices_existantes} déjà présentes</span>
                <span className="text-amber-600">{rapportRun.stats.anomalies} anomalies</span>
              </div>
              {rapportRun.stats.exemplaires_total > 0 && (
                <div className="flex flex-wrap gap-4">
                  <span className="text-green-600">{rapportRun.stats.exemplaires_charges} exemplaires chargés</span>
                  <span className="text-gray-400">{rapportRun.stats.exemplaires_existants} déjà présents</span>
                  <span className="text-red-500">{rapportRun.stats.exemplaires_orphelins} orphelins (notice introuvable)</span>
                </div>
              )}
              {rapportRun.anomalies.length > 0 && (
                <details className="text-xs text-gray-500">
                  <summary className="cursor-pointer">Anomalies de conversion ({rapportRun.anomalies.length})</summary>
                  <ul className="mt-2 space-y-1">
                    {rapportRun.anomalies.slice(0, 100).map((a, i) => (
                      <li key={i}><span className="text-gray-700">{a.source_id || ''}</span> (lot {a.lot ?? ''}) : {a.raison}</li>
                    ))}
                  </ul>
                </details>
              )}
            </div>
          )}
        </div>
      )}

      {tab === 'gestion' && (
        <div className="space-y-4">
          <div className="flex items-start gap-2 text-sm bg-amber-50 border border-amber-200 rounded-lg p-3 text-amber-800">
            <AlertTriangle size={16} className="mt-0.5 shrink-0" />
            <span>
              Ces chargements <strong>écrivent en base</strong> et se rejouent sans doublon. Ils viennent
              <strong> après</strong> le catalogue, les exemplaires et les usagers : chaque ligne se rattache à ce qui
              a déjà été repris. Une ligne que la base refuserait part au rapport avec son motif, jamais en silence.
            </span>
          </div>
          {ETAPES.map(e => <EtapeGestion key={e.cle} etape={e} />)}
        </div>
      )}

      {tab === 'rules' && (
        <div className="bg-white rounded-2xl border border-gray-200 p-5">
          <p className="text-sm text-gray-500 mb-3">{rules?.regles.length ?? 0} zones UNIMARC. La règle « Écrasement BnF » indique si la zone BnF remplace la zone locale, selon le lot (lot 1 = patrimoine, toujours conservé).</p>
          <table className="w-full text-sm">
            <thead><tr className="text-xs text-gray-400 text-left border-b border-gray-100">
              <SortHeader label="Zone" sortKey="zone" sort={sReg.sort} onSort={sReg.toggle} className="py-2 pr-3" />
              <SortHeader label="Libellé" sortKey="libelle" sort={sReg.sort} onSort={sReg.toggle} className="py-2 pr-3" />
              <SortHeader label="Règle" sortKey="regle_brute" sort={sReg.sort} onSort={sReg.toggle} className="py-2" />
            </tr></thead>
            <tbody className="divide-y divide-gray-50">
              {sReg.sorted.map((r, i) => (
                <tr key={i}>
                  <td className="py-1.5 pr-3 font-mono text-gray-700">{r.zone}</td>
                  <td className="py-1.5 pr-3 text-gray-600">{r.libelle}</td>
                  <td className="py-1.5 text-gray-500">{r.regle_brute}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
