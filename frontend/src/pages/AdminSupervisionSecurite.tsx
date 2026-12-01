import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { clsx } from 'clsx'
import {
  ShieldAlert, Play, RefreshCw, Info, AlertTriangle, AlertOctagon,
  CheckCircle2, EyeOff, Undo2, Filter,
} from 'lucide-react'
import {
  BarChart as ReBarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  LineChart, Line, PieChart, Pie, Cell, Legend,
} from 'recharts'
import { siemApi, type SiemAlerte, type SiemRegle } from '../lib/api'
import { usePageMeta } from '../lib/usePageMeta'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'

const COLORS = ['#0F2942', '#D2961F', '#2563eb', '#059669', '#d946ef', '#f97316', '#0891b2', '#dc2626', '#6366f1', '#84cc16']

const GRAVITE_META: Record<string, { label: string; classe: string; icone: any }> = {
  info:     { label: 'Information', classe: 'bg-sky-50 text-sky-700 border-sky-200',       icone: Info },
  alerte:   { label: 'Alerte',      classe: 'bg-amber-50 text-amber-700 border-amber-200', icone: AlertTriangle },
  critique: { label: 'Critique',    classe: 'bg-red-50 text-red-700 border-red-200',       icone: AlertOctagon },
}

const STATUT_LABEL: Record<string, string> = {
  ouverte: 'Ouverte',
  prise_en_compte: 'Prise en compte',
  ignoree: 'Ignorée',
  resolue: 'Résolue',
}

function fmtDate(s: string | null) {
  if (!s) return ''
  const d = new Date(s.replace(' ', 'T'))
  if (isNaN(d.getTime())) return s
  return d.toLocaleString('fr-FR', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' })
}

export default function AdminSupervisionSecurite() {
  usePageMeta({ title: 'Supervision de sécurité' })
  const qc = useQueryClient()
  const [filtreGravite, setFiltreGravite] = useState('')
  const [filtreStatut, setFiltreStatut] = useState('ouverte')
  const [filtreRegle, setFiltreRegle] = useState('')

  const { data: tdb, isLoading: tdbLoading } = useQuery({
    queryKey: ['siem', 'tableau-de-bord'],
    queryFn: () => siemApi.tableauDeBord(30, 10),
    refetchInterval: 60000,
  })
  const { data: regles = [] } = useQuery({
    queryKey: ['siem', 'regles'],
    queryFn: () => siemApi.regles(),
  })
  const { sorted: reglesSorted, sort: reglesSort, toggle: reglesSortBy } = useSort<SiemRegle>(regles)
  const { data: alertesData, isLoading: alertesLoading } = useQuery({
    queryKey: ['siem', 'alertes', filtreGravite, filtreStatut, filtreRegle],
    queryFn: () => siemApi.alertes({
      gravite: filtreGravite || undefined,
      statut: filtreStatut || undefined,
      regle: filtreRegle || undefined,
      page: 1, page_size: 200,
    }),
    refetchInterval: 60000,
  })

  const evaluerMut = useMutation({
    mutationFn: () => siemApi.evaluer(),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['siem'] })
    },
  })
  const statutMut = useMutation({
    mutationFn: ({ id, statut }: { id: number; statut: string }) => siemApi.changerStatut(id, statut),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['siem'] })
    },
  })

  const ouvertes = tdb?.alertes_ouvertes ?? { total: 0, info: 0, alerte: 0, critique: 0 }
  const alertes = alertesData?.alertes ?? []

  return (
    <div className="max-w-6xl mx-auto px-4 py-6">
      <div className="flex items-start justify-between gap-4 flex-wrap mb-1">
        <h1 className="text-xl font-bold text-gray-900 flex items-center gap-2">
          <ShieldAlert size={20} className="text-primary" /> Supervision de sécurité
        </h1>
        <button
          onClick={() => evaluerMut.mutate()}
          disabled={evaluerMut.isPending}
          className="inline-flex items-center gap-2 px-4 py-2 bg-primary text-white text-sm font-medium rounded-lg hover:bg-primary/90 disabled:opacity-50">
          {evaluerMut.isPending ? <RefreshCw size={14} className="animate-spin" /> : <Play size={14} />}
          Évaluer maintenant
        </button>
      </div>
      <p className="text-sm text-gray-500 mb-2 max-w-3xl">
        Détection et corrélation en continu des événements de sécurité <strong>de la solution</strong>
        {' '}(authentification, comptes, habilitations, exports) à partir du journal d'audit.
      </p>
      <p className="text-xs text-gray-400 mb-5 max-w-3xl">
        Périmètre : cette supervision couvre les événements propres à QuadriSIGB. Elle ne se substitue pas
        au SIEM central du système d'information ; l'export du journal d'audit (format JSON Lines) reste
        disponible pour l'alimenter.
      </p>

      {evaluerMut.isSuccess && (
        <p className="text-xs text-gray-600 bg-gray-50 border border-gray-200 rounded-lg px-3 py-2 mb-4" role="status">
          Évaluation terminée : {evaluerMut.data.nouvelles} nouvelle(s) alerte(s) sur {evaluerMut.data.evaluees} règle(s).
        </p>
      )}

      {/* Indicateurs : alertes ouvertes par gravité */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-6">
        <Indicateur label="Alertes ouvertes" value={ouvertes.total} tone="neutre" />
        <Indicateur label="Critiques" value={ouvertes.critique} tone="critique" />
        <Indicateur label="Alertes" value={ouvertes.alerte} tone="alerte" />
        <Indicateur label="Informations" value={ouvertes.info} tone="info" />
      </div>

      {/* Graphiques de supervision */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-6">
        <Carte titre="Événements de sécurité par jour (30 j)">
          {tdbLoading ? <Skeleton /> : (
            <ResponsiveContainer width="100%" height={220}>
              <LineChart data={(tdb?.evenements_par_jour ?? []).map(e => ({
                ...e,
                jour: e.date.slice(5),
                echecs: tdb?.echecs_par_jour?.[e.date] ?? 0,
              }))}>
                <CartesianGrid strokeDasharray="3 3" stroke="#eee" />
                <XAxis dataKey="jour" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Line type="monotone" dataKey="n" name="Tous événements" stroke="#0F2942" strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="echecs" name="Échecs de connexion" stroke="#dc2626" strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          )}
        </Carte>

        <Carte titre="Répartition par type d'événement">
          {tdbLoading ? <Skeleton /> : (
            <ResponsiveContainer width="100%" height={220}>
              <PieChart>
                <Pie
                  data={tdb?.repartition_par_type ?? []}
                  dataKey="n" nameKey="action" cx="50%" cy="50%" outerRadius={80}
                  label={(e: any) => e.action}>
                  {(tdb?.repartition_par_type ?? []).map((_, i) => (
                    <Cell key={i} fill={COLORS[i % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          )}
        </Carte>

        <Carte titre="Top acteurs">
          {tdbLoading ? <Skeleton /> : (
            <ResponsiveContainer width="100%" height={220}>
              <ReBarChart data={tdb?.top_acteurs ?? []} layout="vertical" margin={{ left: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#eee" />
                <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} />
                <YAxis type="category" dataKey="acteur_login" width={90} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="n" name="Événements" fill="#0F2942" radius={[0, 4, 4, 0]} />
              </ReBarChart>
            </ResponsiveContainer>
          )}
        </Carte>

        <Carte titre="Top adresses IP">
          {tdbLoading ? <Skeleton /> : (
            <ResponsiveContainer width="100%" height={220}>
              <ReBarChart data={tdb?.top_ip ?? []} layout="vertical" margin={{ left: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#eee" />
                <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} />
                <YAxis type="category" dataKey="adresse_ip" width={110} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="n" name="Événements" fill="#D2961F" radius={[0, 4, 4, 0]} />
              </ReBarChart>
            </ResponsiveContainer>
          )}
        </Carte>
      </div>

      {/* Liste des alertes */}
      <div className="flex items-center gap-2 mb-3 flex-wrap">
        <h2 className="text-sm font-semibold text-gray-700 flex items-center gap-1.5">
          <Filter size={14} /> Alertes
        </h2>
        <select aria-label="Filtrer par statut" value={filtreStatut} onChange={e => setFiltreStatut(e.target.value)}
          className="rounded-lg border border-gray-200 px-2.5 py-1.5 text-xs">
          <option value="">Tous statuts</option>
          {Object.entries(STATUT_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <select aria-label="Filtrer par gravité" value={filtreGravite} onChange={e => setFiltreGravite(e.target.value)}
          className="rounded-lg border border-gray-200 px-2.5 py-1.5 text-xs">
          <option value="">Toutes gravités</option>
          <option value="critique">Critique</option>
          <option value="alerte">Alerte</option>
          <option value="info">Information</option>
        </select>
        <select aria-label="Filtrer par règle" value={filtreRegle} onChange={e => setFiltreRegle(e.target.value)}
          className="rounded-lg border border-gray-200 px-2.5 py-1.5 text-xs">
          <option value="">Toutes règles</option>
          {regles.map(r => <option key={r.code} value={r.code}>{r.libelle}</option>)}
        </select>
        <span className="text-xs text-gray-400 ml-auto">{alertesData?.total ?? 0} alerte(s)</span>
      </div>

      {alertesLoading ? (
        <Skeleton />
      ) : alertes.length === 0 ? (
        <p className="text-sm text-green-700 bg-green-50 border border-green-200 rounded-lg px-3 py-2">
          Aucune alerte pour ce filtre.
        </p>
      ) : (
        <div className="space-y-2">
          {alertes.map(a => <LigneAlerte key={a.id} alerte={a}
            onStatut={(statut) => statutMut.mutate({ id: a.id, statut })}
            enCours={statutMut.isPending} />)}
        </div>
      )}

      {/* Règles actives */}
      <h2 className="text-sm font-semibold text-gray-700 mt-8 mb-3">Règles de détection actives</h2>
      <div className="overflow-x-auto">
        <table className="min-w-full text-sm border border-gray-100 rounded-xl overflow-hidden">
          <thead className="bg-gray-50 text-gray-500 text-xs">
            <tr>
              <SortHeader label="Règle" sortKey="libelle" sort={reglesSort} onSort={reglesSortBy} className="text-left px-3 py-2 font-medium" />
              <SortHeader label="Gravité" sortKey="gravite" sort={reglesSort} onSort={reglesSortBy} className="text-left px-3 py-2 font-medium" />
              <SortHeader label="Seuil" sortKey="seuil" sort={reglesSort} onSort={reglesSortBy} className="text-right px-3 py-2 font-medium" />
              <SortHeader label="Fenêtre" sortKey="fenetre_minutes" sort={reglesSort} onSort={reglesSortBy} className="text-right px-3 py-2 font-medium" />
              <SortHeader label="Description" sortKey="description" sort={reglesSort} onSort={reglesSortBy} className="text-left px-3 py-2 font-medium" />
            </tr>
          </thead>
          <tbody>
            {reglesSorted.map(r => (
              <tr key={r.code} className="border-t border-gray-100 align-top">
                <td className="px-3 py-2 font-medium text-gray-800 whitespace-nowrap">{r.libelle}</td>
                <td className="px-3 py-2"><BadgeGravite gravite={r.gravite} /></td>
                <td className="px-3 py-2 text-right tabular-nums">{r.seuil}</td>
                <td className="px-3 py-2 text-right whitespace-nowrap">{r.fenetre_minutes} min</td>
                <td className="px-3 py-2 text-gray-500 text-xs max-w-md">{r.description}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

function LigneAlerte({ alerte, onStatut, enCours }: {
  alerte: SiemAlerte
  onStatut: (statut: string) => void
  enCours: boolean
}) {
  const meta = GRAVITE_META[alerte.gravite] ?? GRAVITE_META.info
  const Icone = meta.icone
  const ouverte = alerte.statut === 'ouverte'
  return (
    <div className={clsx('border rounded-xl p-3 bg-white', ouverte ? 'border-gray-200' : 'border-gray-100 opacity-75')}>
      <div className="flex items-start gap-3">
        <span className={clsx('inline-flex items-center gap-1 px-2 py-0.5 rounded-full border text-xs font-medium shrink-0', meta.classe)}>
          <Icone size={12} /> {meta.label}
        </span>
        <div className="flex-1 min-w-0">
          <div className="font-medium text-sm text-gray-900">{alerte.titre}</div>
          {alerte.resume && <div className="text-xs text-gray-600 mt-0.5">{alerte.resume}</div>}
          <div className="text-[11px] text-gray-400 mt-1 flex flex-wrap gap-x-3 gap-y-0.5">
            <span>{fmtDate(alerte.horodatage)}</span>
            {alerte.entite && <span>Entité : {alerte.entite}</span>}
            <span>Statut : {STATUT_LABEL[alerte.statut] ?? alerte.statut}</span>
            {alerte.pris_en_compte_par && <span>Par {alerte.pris_en_compte_par}</span>}
            {alerte.notifiee && <span>Notifiée</span>}
          </div>
        </div>
        <div className="flex flex-col gap-1 shrink-0">
          {ouverte && (
            <button onClick={() => onStatut('prise_en_compte')} disabled={enCours}
              className="inline-flex items-center gap-1 text-xs px-2 py-1 rounded-lg border border-gray-200 text-gray-600 hover:bg-gray-50 disabled:opacity-50">
              <CheckCircle2 size={12} /> Prendre en compte
            </button>
          )}
          {alerte.statut !== 'resolue' && (
            <button onClick={() => onStatut('resolue')} disabled={enCours}
              className="inline-flex items-center gap-1 text-xs px-2 py-1 rounded-lg border border-green-200 text-green-700 hover:bg-green-50 disabled:opacity-50">
              <CheckCircle2 size={12} /> Résoudre
            </button>
          )}
          {alerte.statut !== 'ignoree' && ouverte && (
            <button onClick={() => onStatut('ignoree')} disabled={enCours}
              className="inline-flex items-center gap-1 text-xs px-2 py-1 rounded-lg border border-gray-200 text-gray-500 hover:bg-gray-50 disabled:opacity-50">
              <EyeOff size={12} /> Ignorer
            </button>
          )}
          {!ouverte && (
            <button onClick={() => onStatut('ouverte')} disabled={enCours}
              className="inline-flex items-center gap-1 text-xs px-2 py-1 rounded-lg border border-gray-200 text-gray-500 hover:bg-gray-50 disabled:opacity-50">
              <Undo2 size={12} /> Rouvrir
            </button>
          )}
        </div>
      </div>
    </div>
  )
}

function BadgeGravite({ gravite }: { gravite: string }) {
  const meta = GRAVITE_META[gravite] ?? GRAVITE_META.info
  const Icone = meta.icone
  return (
    <span className={clsx('inline-flex items-center gap-1 px-2 py-0.5 rounded-full border text-xs font-medium', meta.classe)}>
      <Icone size={11} /> {meta.label}
    </span>
  )
}

function Indicateur({ label, value, tone }: { label: string; value: number; tone: 'neutre' | 'critique' | 'alerte' | 'info' }) {
  const color = value === 0 ? 'text-gray-400'
    : tone === 'critique' ? 'text-red-600'
    : tone === 'alerte' ? 'text-amber-600'
    : tone === 'info' ? 'text-sky-600'
    : 'text-gray-900'
  return (
    <div className="bg-white border border-gray-100 rounded-xl p-3">
      <div className={clsx('text-2xl font-bold', color)}>{value}</div>
      <div className="text-xs text-gray-500">{label}</div>
    </div>
  )
}

function Carte({ titre, children }: { titre: string; children: React.ReactNode }) {
  return (
    <div className="bg-white border border-gray-100 rounded-xl p-4">
      <h3 className="text-sm font-semibold text-gray-700 mb-3">{titre}</h3>
      {children}
    </div>
  )
}

function Skeleton() {
  return <div className="h-[220px] rounded-lg bg-gray-50 animate-pulse" />
}
