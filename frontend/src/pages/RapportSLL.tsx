import { useState, useId } from 'react'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import { FileDown, BarChart3, CheckCircle2, AlertTriangle, Building2 } from 'lucide-react'
import { useSite } from '../contexts/SiteContext'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'
import { dateHeureFr } from '../lib/format'

interface Donnee {
  code_neoscrib: string
  libelle: string
  section: string
  valeur: number | string
  source: string
  confiance: string
}

interface Rapport {
  annee: number
  site_id: number | null
  site_nom: string | null
  sigb: string
  date_extraction: string
  nb_codes: number
  nb_renseignes: number
  donnees: Donnee[]
}

export default function RapportSLL() {
  const uid = useId()
  const { siteActif, sites } = useSite()
  const [annee, setAnnee] = useState(new Date().getFullYear() - 1)
  const [siteId, setSiteId] = useState<string>(siteActif?.id ? String(siteActif.id) : '')

  const { data: rapport, isFetching, error, isError } = useQuery<Rapport>({
    queryKey: ['rapport-sll', annee, siteId],
    queryFn: () => axios.get(`/api/rapport-sll/${annee}`, {
      params: { site_id: siteId || undefined }
    }).then(r => r.data),
    retry: false,
  })

  // Grouper par section
  const sections = rapport ? [...new Set(rapport.donnees.map(d => d.section))] : []

  const csvUrl = `/api/rapport-sll/${annee}/csv${siteId ? `?site_id=${siteId}` : ''}`

  return (
    <div className="p-8 max-w-5xl mx-auto">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
            <BarChart3 size={24} className="text-primary" /> Rapport SLL
          </h1>
          <p className="text-sm text-gray-400 mt-1">Données SIGB pour l'enquête annuelle Neoscrib</p>
        </div>
        <div className="flex items-center gap-3">
          <div>
            <label htmlFor={`${uid}-1`} className="text-xs text-gray-500 mb-1 block">Année</label>
            <select id={`${uid}-1`} value={annee} onChange={e => setAnnee(Number(e.target.value))}
              className="border border-gray-200 rounded-lg px-3 py-2 text-sm">
              {Array.from({ length: 6 }, (_, i) => new Date().getFullYear() - i).map(y => (
                <option key={y} value={y}>{y}</option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor={`${uid}-2`} className="text-xs text-gray-500 mb-1 block">Bibliothèque</label>
            <select id={`${uid}-2`} value={siteId} onChange={e => setSiteId(e.target.value)}
              className="border border-gray-200 rounded-lg px-3 py-2 text-sm">
              <option value="">Tous les sites</option>
              {sites.map((s: any) => <option key={s.id} value={s.id}>{s.nom}</option>)}
            </select>
          </div>
          <div className="pt-4">
            <button onClick={() => window.open(csvUrl, '_blank')}
              className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium shadow-btn hover:bg-primary/90">
              <FileDown size={15} /> Export CSV
            </button>
          </div>
        </div>
      </div>

      {/* Résumé */}
      {rapport && (
        <div className="bg-white rounded-2xl shadow-card p-5 mb-6 flex items-center gap-6">
          <div className="flex items-center gap-3">
            <Building2 size={18} className="text-primary" />
            <div>
              <p className="text-sm font-semibold text-gray-900">{rapport.site_nom || 'Tous les sites'}</p>
              <p className="text-xs text-gray-400">Exercice {rapport.annee} : extrait le {dateHeureFr(rapport.date_extraction)}</p>
            </div>
          </div>
          <div className="ml-auto flex items-center gap-6">
            <div className="text-center">
              <p className="text-2xl font-bold text-primary">{rapport.nb_renseignes}</p>
              <p className="text-xs text-gray-400">renseignés</p>
            </div>
            <div className="text-center">
              <p className="text-2xl font-bold text-gray-300">{rapport.nb_codes - rapport.nb_renseignes}</p>
              <p className="text-xs text-gray-400">à vérifier</p>
            </div>
            <div className="text-center">
              <p className="text-2xl font-bold text-gray-900">{rapport.nb_codes}</p>
              <p className="text-xs text-gray-400">codes total</p>
            </div>
          </div>
        </div>
      )}

      {isFetching && <div className="text-center py-12 text-gray-400 text-sm">Calcul en cours…</div>}
      {isError && (
        <div className="mb-4 bg-red-50 border border-red-200 rounded-xl px-4 py-3 text-sm text-red-600">
          Erreur : {(error as any)?.response?.data?.detail ?? (error as any)?.message ?? 'Erreur inconnue'}
        </div>
      )}

      {/* Données par section */}
      {rapport && !isFetching && (
        <div className="space-y-6">
          {sections.map(section => {
            const items = rapport.donnees.filter(d => d.section === section)
            return <SectionCard key={section} section={section} items={items} />
          })}
        </div>
      )}
    </div>
  )
}

function SectionCard({ section, items }: { section: string; items: Donnee[] }) {
  const renseignes = items.filter(d => d.valeur !== 0 && d.valeur !== '')
  const { sorted, sort, toggle: sortBy } = useSort<Donnee>(items)
  return (
    <div className="bg-white rounded-2xl shadow-card overflow-hidden">
      <div className="px-5 py-3 bg-gray-50 border-b border-gray-100 flex items-center justify-between">
        <h2 className="text-sm font-semibold text-gray-700">{section}</h2>
        <span className="text-xs text-gray-400">{renseignes.length}/{items.length} renseignés</span>
      </div>
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-gray-100 text-xs text-gray-500">
            <SortHeader label="Code" sortKey="code_neoscrib" sort={sort} onSort={sortBy} className="text-left px-5 py-2 font-medium w-20" />
            <SortHeader label="Libellé" sortKey="libelle" sort={sort} onSort={sortBy} className="text-left px-4 py-2 font-medium" />
            <SortHeader label="Valeur" sortKey="valeur" sort={sort} onSort={sortBy} className="text-right px-5 py-2 font-medium w-32" />
            <SortHeader label="Confiance" sortKey="confiance" sort={sort} onSort={sortBy} className="text-center px-3 py-2 font-medium w-24" />
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-50">
          {sorted.map(d => (
            <tr key={d.code_neoscrib} className="hover:bg-gray-50">
              <td className="px-5 py-2.5">
                <span className="font-mono text-xs bg-gray-100 text-gray-600 px-2 py-0.5 rounded">{d.code_neoscrib}</span>
              </td>
              <td className="px-4 py-2.5 text-gray-700">{d.libelle}</td>
              <td className="px-5 py-2.5 text-right">
                <span className={clsx('font-semibold',
                  d.valeur === 0 || d.valeur === '' ? 'text-gray-300' : 'text-gray-900')}>
                  {typeof d.valeur === 'number' ? d.valeur.toLocaleString('fr-FR') : d.valeur || ''}
                </span>
              </td>
              <td className="px-3 py-2.5 text-center">
                {d.confiance === 'calculé' ? (
                  <span className="inline-flex items-center gap-1 text-xs text-green-600">
                    <CheckCircle2 size={11} /> calculé
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 text-xs text-amber-500">
                    <AlertTriangle size={11} /> à vérifier
                  </span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
