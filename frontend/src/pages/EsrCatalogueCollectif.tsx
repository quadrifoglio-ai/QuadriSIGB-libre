import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import axios from 'axios'
import { clsx } from 'clsx'
import {
  AlertTriangle, Check, ExternalLink, Library, Plus, RefreshCw, Shield, Trash2, Upload, X,
} from 'lucide-react'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'

// Circuit avec le catalogue collectif national.
//
// Trois volets : le rapport des notices qui ne sont pas passées, le contrôle des
// identifiants du réseau présents dans la base locale, et les réglages : zones
// locales protégées et noms des bibliothèques.
//
// Le rapport est groupé par cause de rejet et non par notice : dix notices
// rejetées pour la même raison se corrigent d'un geste, tandis qu'une liste à
// plat oblige à rouvrir chaque ligne pour comprendre qu'il s'agissait dix fois de
// la même chose. Chaque ligne porte l'adresse de la notice au catalogue
// collectif, pour éviter au catalogueur de retaper l'identifiant.

type Onglet = 'rapport' | 'identifiants' | 'reglages'

const ONGLETS: { cle: Onglet; label: string }[] = [
  { cle: 'rapport', label: 'Rapport d’import' },
  { cle: 'identifiants', label: 'Contrôle des identifiants' },
  { cle: 'reglages', label: 'Zones protégées et bibliothèques' },
]

const messageErreur = (e: any) => e?.response?.data?.detail ?? 'Opération impossible.'

function Erreur({ erreur, onFermer }: { erreur: string | null; onFermer: () => void }) {
  if (!erreur) return null
  return (
    <div className="mb-4 flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3">
      <AlertTriangle size={15} className="mt-0.5 shrink-0 text-amber-600" />
      <span className="flex-1 text-sm text-amber-800">{erreur}</span>
      <button onClick={onFermer} aria-label="Fermer" className="text-amber-600 hover:text-amber-800">
        <X size={15} />
      </button>
    </div>
  )
}

export default function EsrCatalogueCollectif() {
  const [onglet, setOnglet] = useState<Onglet>('rapport')
  const [erreur, setErreur] = useState<string | null>(null)

  return (
    <div className="p-8">
      <div className="mb-1 flex items-center gap-3">
        <Library size={20} className="text-primary" />
        <h1 className="text-2xl font-bold text-gray-900">Catalogue collectif</h1>
      </div>
      <p className="mb-6 max-w-3xl text-sm text-gray-500">
        Suivre les échanges avec le catalogue collectif national : ce qui n'est pas passé
        et pourquoi, la reprise d'une notice après correction, et la qualité des identifiants
        du réseau dans la base locale.
      </p>

      <div className="mb-6 flex gap-1 overflow-x-auto border-b border-gray-100">
        {ONGLETS.map(o => (
          <button key={o.cle} onClick={() => { setOnglet(o.cle); setErreur(null) }}
            className={clsx('-mb-px whitespace-nowrap border-b-2 px-4 py-2 text-sm font-medium transition-colors',
              onglet === o.cle ? 'border-primary text-primary' : 'border-transparent text-gray-500 hover:text-gray-700')}>
            {o.label}
          </button>
        ))}
      </div>

      <Erreur erreur={erreur} onFermer={() => setErreur(null)} />

      {onglet === 'rapport' && <VoletRapport onErreur={setErreur} />}
      {onglet === 'identifiants' && <VoletIdentifiants />}
      {onglet === 'reglages' && <VoletReglages onErreur={setErreur} />}
    </div>
  )
}

// ── Rapport d'import ──────────────────────────────────────────────────────────

function VoletRapport({ onErreur }: { onErreur: (m: string | null) => void }) {
  const qc = useQueryClient()
  const [jour, setJour] = useState('')
  const [inclureCorriges, setInclureCorriges] = useState(false)
  const [resultat, setResultat] = useState<Record<number, any>>({})

  const { data: jours } = useQuery<any>({
    queryKey: ['esr-sudoc-jours'],
    queryFn: () => axios.get('/api/esr/sudoc/rapport/jours').then(r => r.data),
  })

  const params = { jour: jour || undefined, inclure_corriges: inclureCorriges }
  const { data, isLoading } = useQuery<any>({
    queryKey: ['esr-sudoc-rapport', params],
    queryFn: () => axios.get('/api/esr/sudoc/rapport', { params }).then(r => r.data),
  })

  const relancer = useMutation({
    mutationFn: (id: number) => axios.post(`/api/esr/sudoc/echecs/${id}/relancer`).then(r => r.data),
    onSuccess: (d, id) => {
      setResultat(v => ({ ...v, [id]: d }))
      if (d.succes) qc.invalidateQueries({ queryKey: ['esr-sudoc-rapport'] })
    },
    onError: (e: any) => onErreur(messageErreur(e)),
  })

  const classer = useMutation({
    mutationFn: (id: number) => axios.post(`/api/esr/sudoc/echecs/${id}/classer`).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['esr-sudoc-rapport'] }),
    onError: (e: any) => onErreur(messageErreur(e)),
  })

  const groupes: any[] = data?.groupes ?? []

  return (
    <div className="max-w-5xl">
      <div className="mb-5 flex flex-wrap items-end gap-4">
        <label className="block">
          <span className="mb-1 block text-xs font-medium text-gray-600">Journée</span>
          <select value={jour} onChange={e => setJour(e.target.value)}
                  className="rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-primary focus:outline-none">
            <option value="">Aujourd'hui</option>
            {(jours?.jours ?? []).map((j: string) => <option key={j} value={j}>{j}</option>)}
          </select>
        </label>
        <label className="inline-flex items-center gap-2 pb-2 text-sm text-gray-600">
          <input type="checkbox" checked={inclureCorriges}
                 onChange={e => setInclureCorriges(e.target.checked)}
                 className="rounded border-gray-300 text-primary focus:ring-primary" />
          Montrer aussi les lignes déjà traitées
        </label>
      </div>

      <ImportLot onErreur={onErreur} />

      <div className="mb-6 grid gap-4 sm:grid-cols-3">
        {[['Notices reçues', data?.recues], ['Intégrées', data?.integrees],
          ['Rejetées', data?.rejetees]].map(([libelle, valeur]) => (
          <div key={String(libelle)} className="rounded-xl border border-gray-100 bg-white p-4">
            <p className="text-xs uppercase tracking-wide text-gray-500">{libelle}</p>
            <p className="mt-1 text-2xl font-bold text-gray-900">
              {Number(valeur ?? 0).toLocaleString('fr-FR')}
            </p>
          </div>
        ))}
      </div>

      {isLoading && <p className="text-sm text-gray-500">Chargement…</p>}

      {!isLoading && !groupes.length && (
        <p className="text-sm text-gray-500">
          Aucune notice en échec pour cette journée. Si aucun passage n'a eu lieu, les
          compteurs sont à zéro et la liste des journées ne propose rien.
        </p>
      )}

      <div className="space-y-6">
        {groupes.map(g => (
          <GroupeEchecs key={g.motif} g={g} relancer={relancer} classer={classer}
                        resultat={resultat} onErreur={onErreur} />
        ))}
      </div>
    </div>
  )
}

// Un groupe de rejets partageant le même motif. Le tableau vit ici et non dans le
// volet, pour que le tri de colonnes soit propre à chaque groupe.

function GroupeEchecs({ g, relancer, classer, resultat, onErreur }: {
  g: any
  relancer: any
  classer: any
  resultat: Record<number, any>
  onErreur: (m: string | null) => void
}) {
  const { sorted, sort, toggle } = useSort<any>(g.lignes as any[], '', 'asc', {
    bibliotheque_affichee: (l: any) => l.bibliotheque || l.rcr || '',
  })

  return (
    <section>
      <h2 className="mb-1 text-sm font-semibold text-gray-800">
        {g.libelle} : {g.nombre} notice{g.nombre > 1 ? 's' : ''}
      </h2>
      <p className="mb-2 text-xs text-gray-500">
        {g.imprimes} imprimé{g.imprimes > 1 ? 's' : ''} · {g.electroniques} électronique
        {g.electroniques > 1 ? 's' : ''}
      </p>
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-gray-100 text-left text-xs uppercase tracking-wide text-gray-500">
            <SortHeader label="Notice" sortKey="titre" sort={sort} onSort={toggle} className="py-2 font-medium" />
            <SortHeader label="Bibliothèque" sortKey="bibliotheque_affichee" sort={sort} onSort={toggle} className="py-2 font-medium" />
            <SortHeader label="Détail" sortKey="detail" sort={sort} onSort={toggle} className="py-2 font-medium" />
            <th className="py-2" />
          </tr>
        </thead>
        <tbody>
          {sorted.map((l: any) => (
            <tr key={l.id} className={clsx('border-b border-gray-50', l.corrige && 'opacity-50')}>
              <td className="py-2">
                <span className="font-medium text-gray-900">{l.titre || 'Sans titre'}</span>
                <span className="mt-0.5 block text-xs text-gray-500">
                  {l.ppn || 'sans identifiant'}
                  {l.notice_id && (
                    <Link to={`/notices/${l.notice_id}`} className="ml-2 text-primary hover:underline">
                      ouvrir la notice locale
                    </Link>
                  )}
                  {l.url_sudoc && (
                    <a href={l.url_sudoc} target="_blank" rel="noreferrer"
                       className="ml-2 inline-flex items-center gap-1 text-primary hover:underline">
                      <ExternalLink size={11} /> au catalogue collectif
                    </a>
                  )}
                </span>
              </td>
              <td className="py-2 text-gray-600">
                {l.bibliotheque || l.rcr || ''}
                {l.bibliotheque && l.rcr && (
                  <span className="block text-xs text-gray-400">{l.rcr}</span>
                )}
              </td>
              <td className="py-2 text-xs text-gray-500">{l.detail}</td>
              <td className="py-2 text-right">
                {!l.corrige && (
                  <>
                    <button onClick={() => { onErreur(null); relancer.mutate(l.id) }}
                            disabled={relancer.isPending}
                            className="mr-3 inline-flex items-center gap-1.5 text-xs text-gray-500 hover:text-primary">
                      <RefreshCw size={12} /> Reprendre au réseau
                    </button>
                    <button onClick={() => { onErreur(null); classer.mutate(l.id) }}
                            className="inline-flex items-center gap-1.5 text-xs text-gray-500 hover:text-gray-800">
                      <Check size={12} /> Classer
                    </button>
                  </>
                )}
                {resultat[l.id] && (
                  <p className={clsx('mt-1 text-xs',
                    resultat[l.id].succes ? 'text-green-700' : 'text-amber-700')}>
                    {resultat[l.id].message}
                  </p>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  )
}

// Le lot arrive du catalogue collectif sous forme de fichier : c'est ce que
// dépose le transfert nocturne, et c'est aussi ce qu'un catalogueur peut charger
// à la main pour rattraper une journée manquée.

function ImportLot({ onErreur }: { onErreur: (m: string | null) => void }) {
  const qc = useQueryClient()
  const [resultat, setResultat] = useState<any>(null)

  const importer = useMutation({
    mutationFn: (fichier: File) => {
      const corps = new FormData()
      corps.append('fichier', fichier)
      return axios.post('/api/esr/sudoc/importer', corps).then(r => r.data)
    },
    onSuccess: d => {
      setResultat(d)
      qc.invalidateQueries({ queryKey: ['esr-sudoc-rapport'] })
      qc.invalidateQueries({ queryKey: ['esr-sudoc-jours'] })
    },
    onError: (e: any) => onErreur(messageErreur(e)),
  })

  return (
    <div className="mb-6 rounded-xl border border-gray-200 bg-gray-50 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-gray-600">
          Charger un lot reçu du catalogue collectif. Les zones locales protégées sont
          préservées, et ce qui ne passe pas alimente le rapport ci-dessous.
        </p>
        <label className="inline-flex shrink-0 cursor-pointer items-center gap-2 rounded-xl
                          bg-primary px-4 py-2 text-sm font-medium text-white hover:bg-primary/90">
          <Upload size={14} />
          {importer.isPending ? 'Intégration en cours…' : 'Charger un lot'}
          <input type="file" accept=".xml,.mrc,.iso,.uni" className="hidden"
                 disabled={importer.isPending}
                 onChange={e => {
                   const f = e.target.files?.[0]
                   if (f) { onErreur(null); setResultat(null); importer.mutate(f) }
                   e.target.value = ''
                 }} />
        </label>
      </div>
      {resultat && (
        <p className="mt-3 text-sm text-gray-700">
          {resultat.recues.toLocaleString('fr-FR')} notice(s) reçue(s) ·{' '}
          {resultat.integrees.toLocaleString('fr-FR')} intégrée(s)
          {resultat.creees ? `, dont ${resultat.creees} création(s)` : ''} ·{' '}
          {resultat.rejetees.toLocaleString('fr-FR')} rejetée(s)
          {resultat.message ? ` : ${resultat.message}` : ''}
        </p>
      )}
    </div>
  )
}

// ── Contrôle des identifiants ─────────────────────────────────────────────────

function VoletIdentifiants() {
  const { data, isLoading, refetch, isFetching } = useQuery<any>({
    queryKey: ['esr-sudoc-controle'],
    queryFn: () => axios.get('/api/esr/sudoc/controle-identifiants').then(r => r.data),
    enabled: false,
  })

  const doublons: any[] = data?.doublons ?? []
  const malFormes: any[] = data?.mal_formes ?? []
  const { sorted: doublonsTries, sort, toggle } = useSort<any>(doublons)

  return (
    <div className="max-w-4xl">
      <p className="mb-4 max-w-3xl text-sm text-gray-500">
        Deux anomalies sont cherchées dans la base locale : le même identifiant du réseau
        porté par plusieurs notices, qui signale un doublon ou une erreur de saisie, et les
        identifiants qui ne respectent pas la forme imposée : le sigle entre parenthèses,
        huit chiffres, puis un chiffre ou la lettre X.
      </p>

      <button onClick={() => refetch()} disabled={isFetching}
              className="mb-6 inline-flex items-center gap-2 rounded-xl bg-primary px-5 py-2 text-sm
                         font-medium text-white hover:bg-primary/90 disabled:opacity-50">
        <Shield size={14} /> {isFetching ? 'Contrôle en cours…' : 'Lancer le contrôle'}
      </button>

      {isLoading && <p className="text-sm text-gray-500">Chargement…</p>}

      {data && (
        <>
          <p className="mb-5 text-sm text-gray-600">
            {data.nb_examines.toLocaleString('fr-FR')} identifiant(s) examiné(s).
            {!data.examen_complet && (
              <span className="text-amber-700">
                {' '}Le contrôle s'arrête à 5 000 identifiants : la base en compte davantage,
                et ce résultat ne couvre donc pas tout.
              </span>
            )}
          </p>

          <section className="mb-8">
            <h2 className="mb-2 text-sm font-semibold text-gray-800">
              Identifiants portés par plusieurs notices : {doublons.length}
            </h2>
            {!doublons.length && <p className="text-sm text-gray-500">Aucun.</p>}
            {!!doublons.length && (
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-gray-100 text-left text-xs uppercase tracking-wide text-gray-500">
                    <SortHeader label="Identifiant" sortKey="identifiant" sort={sort} onSort={toggle} className="py-2 font-medium" />
                    <th className="py-2 font-medium">Notices concernées</th>
                    <th className="py-2" />
                  </tr>
                </thead>
                <tbody>
                  {doublonsTries.map(d => (
                    <tr key={d.identifiant} className="border-b border-gray-50">
                      <td className="py-2 font-medium text-gray-900">{d.identifiant}</td>
                      <td className="py-2">
                        {d.notices.map((n: number) => (
                          <Link key={n} to={`/notices/${n}`}
                                className="mr-2 text-primary hover:underline">n° {n}</Link>
                        ))}
                      </td>
                      <td className="py-2 text-right">
                        <a href={d.url_sudoc} target="_blank" rel="noreferrer"
                           className="inline-flex items-center gap-1 text-xs text-gray-500 hover:text-primary">
                          <ExternalLink size={11} /> au réseau
                        </a>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>

          <section>
            <h2 className="mb-2 text-sm font-semibold text-gray-800">
              Identifiants mal formés : {malFormes.length}
            </h2>
            {!malFormes.length && <p className="text-sm text-gray-500">Aucun.</p>}
            {!!malFormes.length && (
              <ul className="space-y-1 text-sm">
                {malFormes.map((m, i) => (
                  <li key={`${m.notice_id}-${i}`} className="flex items-center gap-3">
                    <code className="rounded bg-gray-100 px-1.5 py-0.5 text-xs">{m.identifiant}</code>
                    <Link to={`/notices/${m.notice_id}`} className="text-primary hover:underline">
                      notice n° {m.notice_id}
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}
    </div>
  )
}

// ── Réglages ──────────────────────────────────────────────────────────────────

function VoletReglages({ onErreur }: { onErreur: (m: string | null) => void }) {
  const qc = useQueryClient()
  const [zones, setZones] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [rcr, setRcr] = useState('')
  const [nom, setNom] = useState('')

  const { data } = useQuery<any>({
    queryKey: ['esr-sudoc-zones'],
    queryFn: () => axios.get('/api/esr/sudoc/zones-protegees').then(r => r.data),
  })
  const { data: bibs } = useQuery<any>({
    queryKey: ['esr-sudoc-bibliotheques'],
    queryFn: () => axios.get('/api/esr/sudoc/bibliotheques').then(r => r.data),
  })

  const enregistrer = useMutation({
    mutationFn: () => axios.put('/api/esr/sudoc/zones-protegees',
      { zones: (zones ?? '').split(',').map(z => z.trim()).filter(Boolean) }).then(r => r.data),
    onSuccess: () => {
      setMessage('Zones protégées enregistrées.')
      qc.invalidateQueries({ queryKey: ['esr-sudoc-zones'] })
    },
    onError: (e: any) => onErreur(messageErreur(e)),
  })

  const ajouter = useMutation({
    mutationFn: () => axios.post('/api/esr/sudoc/bibliotheques', { rcr, nom }).then(r => r.data),
    onSuccess: () => {
      setRcr(''); setNom('')
      qc.invalidateQueries({ queryKey: ['esr-sudoc-bibliotheques'] })
    },
    onError: (e: any) => onErreur(messageErreur(e)),
  })

  const retirer = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/esr/sudoc/bibliotheques/${id}`).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['esr-sudoc-bibliotheques'] }),
    onError: (e: any) => onErreur(messageErreur(e)),
  })

  const valeur = zones ?? (data?.zones ?? []).join(', ')

  return (
    <div className="max-w-3xl">
      <section className="mb-10">
        <h2 className="mb-1 text-sm font-semibold text-gray-800">Zones locales protégées</h2>
        <p className="mb-3 text-sm text-gray-500">
          Ces zones ne sont jamais écrasées par une mise à jour venue du réseau. C'est la
          règle qui permet à une synchronisation nocturne de ne pas emporter les cotes,
          les provenances et les marquages de fonds. Une tranche entière s'écrit avec un X
          final : <code className="rounded bg-gray-100 px-1 text-xs">92X</code> couvre 920 à 929.
        </p>
        <div className="flex gap-2">
          <input value={valeur} onChange={e => { setZones(e.target.value); setMessage(null) }}
                 aria-label="Zones locales protégées"
                 className="flex-1 rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-primary focus:outline-none" />
          <button onClick={() => { onErreur(null); enregistrer.mutate() }}
                  className="rounded-xl bg-primary px-5 py-2 text-sm font-medium text-white hover:bg-primary/90">
            Enregistrer
          </button>
        </div>
        {message && <p className="mt-2 text-sm text-green-700">{message}</p>}
        {!!data?.developpees?.length && (
          <p className="mt-2 text-xs text-gray-500">
            Soit {data.developpees.length} zone(s) : {data.developpees.join(', ')}.
          </p>
        )}
      </section>

      <section>
        <h2 className="mb-1 text-sm font-semibold text-gray-800">Bibliothèques du réseau</h2>
        <p className="mb-3 text-sm text-gray-500">
          Le rapport d'import nomme la bibliothèque concernée par un rejet, et pas seulement
          son numéro : un catalogueur ne connaît pas par cœur les numéros des autres sites.
        </p>

        <form onSubmit={e => { e.preventDefault(); onErreur(null); ajouter.mutate() }}
              className="mb-4 flex flex-wrap items-end gap-3">
          <label className="block">
            <span className="mb-1 block text-xs font-medium text-gray-600">Numéro</span>
            <input required value={rcr} onChange={e => setRcr(e.target.value)}
                   className="rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-primary focus:outline-none" />
          </label>
          <label className="block flex-1">
            <span className="mb-1 block text-xs font-medium text-gray-600">Nom</span>
            <input required value={nom} onChange={e => setNom(e.target.value)}
                   className="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-primary focus:outline-none" />
          </label>
          <button type="submit"
                  className="inline-flex items-center gap-2 rounded-xl border border-gray-200 px-4 py-2
                             text-sm font-medium text-gray-700 hover:bg-gray-50">
            <Plus size={14} /> Ajouter
          </button>
        </form>

        <ul className="divide-y divide-gray-100">
          {(bibs?.bibliotheques ?? []).map((b: any) => (
            <li key={b.id} className="flex items-center justify-between py-2 text-sm">
              <span>
                <span className="font-medium text-gray-900">{b.nom}</span>
                <span className="ml-2 text-xs text-gray-500">{b.rcr}</span>
              </span>
              <button onClick={() => { onErreur(null); retirer.mutate(b.id) }}
                      className="inline-flex items-center gap-1.5 text-xs text-gray-500 hover:text-red-700">
                <Trash2 size={12} /> Retirer
              </button>
            </li>
          ))}
          {!(bibs?.bibliotheques ?? []).length && (
            <li className="py-2 text-sm text-gray-500">Aucune bibliothèque déclarée.</li>
          )}
        </ul>
      </section>
    </div>
  )
}
