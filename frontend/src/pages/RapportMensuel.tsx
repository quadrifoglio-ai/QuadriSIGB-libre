import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import {
  BarChart3, Printer, TrendingUp, TrendingDown, Minus, BookOpen,
  Users, ShoppingCart, AlertTriangle, CalendarDays, Award,
} from 'lucide-react'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  LineChart, Line, PieChart, Pie, Cell, Legend, AreaChart, Area,
} from 'recharts'
import { useSite } from '../contexts/SiteContext'

const COLORS = ['#D2961F', '#2563eb', '#059669', '#d946ef', '#f97316', '#0891b2', '#dc2626', '#6366f1']
const MOIS = ['', 'Janvier', 'Février', 'Mars', 'Avril', 'Mai', 'Juin', 'Juillet', 'Août', 'Septembre', 'Octobre', 'Novembre', 'Décembre']

function Kpi({ label, value, icon: Icon, color, prev, unit = '' }: {
  label: string; value: number; icon: any; color: string; prev?: number; unit?: string
}) {
  const diff = prev != null && prev > 0 ? Math.round(((value - prev) / prev) * 100) : null
  return (
    <div className="bg-white rounded-xl border border-gray-100 p-4 shadow-card print:shadow-none print:border">
      <div className="flex items-center gap-3">
        <div className={clsx('p-2 rounded-lg', color.includes('primary') ? 'bg-primary/10' : color.includes('green') ? 'bg-green-50' : color.includes('blue') ? 'bg-blue-50' : color.includes('red') ? 'bg-red-50' : 'bg-gray-50')}>
          <Icon size={18} className={color} />
        </div>
        <div className="flex-1">
          <p className="text-2xl font-bold text-gray-900">{value.toLocaleString('fr-FR')}{unit}</p>
          <p className="text-xs text-gray-400">{label}</p>
        </div>
        {diff !== null && (
          <div className={clsx('flex items-center gap-0.5 text-xs font-medium px-2 py-1 rounded-lg',
            diff > 0 ? 'bg-green-50 text-green-600' : diff < 0 ? 'bg-red-50 text-red-500' : 'bg-gray-50 text-gray-400')}>
            {diff > 0 ? <TrendingUp size={12} /> : diff < 0 ? <TrendingDown size={12} /> : <Minus size={12} />}
            {diff > 0 ? '+' : ''}{diff}%
          </div>
        )}
      </div>
    </div>
  )
}

export default function RapportMensuel() {
  const { sites } = useSite()
  const now = new Date()
  const [annee, setAnnee] = useState(now.getMonth() === 0 ? now.getFullYear() - 1 : now.getFullYear())
  const [mois, setMois] = useState(now.getMonth() === 0 ? 12 : now.getMonth())
  const [siteId, setSiteId] = useState('')

  const { data: rapport, isFetching } = useQuery({
    queryKey: ['rapport-mensuel', annee, mois, siteId],
    queryFn: () => axios.get(`/api/rapport-mensuel/${annee}/${mois}`, {
      params: { site_id: siteId || undefined }
    }).then(r => r.data),
  })

  return (
    <div className="p-8 max-w-6xl mx-auto">
      {/* Header */}
      <div className="flex items-center justify-between mb-6 print:mb-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3 print:text-xl">
            <CalendarDays size={24} className="text-primary print:hidden" />
            Tableau de bord mensuel {rapport ? ` : ${rapport.mois_nom} ${rapport.annee}` : ''}
          </h1>
          {rapport?.site_nom && <p className="text-sm text-gray-400 mt-1">{rapport.site_nom}</p>}
        </div>
        <div className="flex items-center gap-3 print:hidden">
          <select value={mois} onChange={e => setMois(Number(e.target.value))}
            className="border border-gray-200 rounded-lg px-3 py-2 text-sm">
            {MOIS.slice(1).map((m, i) => <option key={i + 1} value={i + 1}>{m}</option>)}
          </select>
          <select value={annee} onChange={e => setAnnee(Number(e.target.value))}
            className="border border-gray-200 rounded-lg px-3 py-2 text-sm">
            {Array.from({ length: 6 }, (_, i) => now.getFullYear() - i).map(y => (
              <option key={y} value={y}>{y}</option>
            ))}
          </select>
          <select value={siteId} onChange={e => setSiteId(e.target.value)}
            className="border border-gray-200 rounded-lg px-3 py-2 text-sm">
            <option value="">Tous les sites</option>
            {sites.map((s: any) => <option key={s.id} value={s.id}>{s.nom}</option>)}
          </select>
          <button onClick={() => window.print()}
            className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium shadow-btn hover:bg-primary/90">
            <Printer size={15} /> Imprimer / PDF
          </button>
        </div>
      </div>

      {isFetching && <div className="text-center py-12 text-gray-400 text-sm">Calcul…</div>}

      {rapport && !isFetching && (
        <>
          {/* KPIs */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-8 print:grid-cols-4 print:gap-2 print:mb-4">
            <Kpi label="Prêts" value={rapport.prets} icon={BookOpen} color="text-primary" prev={rapport.prets_n1} />
            <Kpi label="Retours" value={rapport.retours} icon={ShoppingCart} color="text-green-600" />
            <Kpi label="Inscriptions" value={rapport.inscriptions} icon={Users} color="text-blue-600" prev={rapport.inscriptions_n1} />
            <Kpi label="Emprunteurs actifs" value={rapport.emprunteurs_actifs} icon={Users} color="text-primary" />
            <Kpi label="Acquisitions" value={rapport.acquisitions} icon={BookOpen} color="text-green-600" />
            <Kpi label="Budget acquisitions" value={rapport.acquisitions_montant} icon={ShoppingCart} color="text-blue-600" unit=" €" />
            <Kpi label="Réservations" value={rapport.reservations} icon={CalendarDays} color="text-primary" />
            <Kpi label="Amendes" value={rapport.amendes_montant} icon={AlertTriangle} color={rapport.amendes_montant > 0 ? "text-red-500" : "text-gray-400"} unit=" €" />
          </div>

          {/* Graphiques */}
          <div className="grid grid-cols-2 gap-6 mb-8 print:gap-3 print:mb-4">
            {/* Courbe prêts par jour */}
            <div className="bg-white rounded-xl border border-gray-100 p-5 shadow-card print:shadow-none print:p-3">
              <h3 className="text-sm font-semibold text-gray-700 mb-4">Prêts par jour</h3>
              <div style={{ height: 220 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={rapport.prets_par_jour}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="jour" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Area type="monotone" dataKey="valeur" stroke="#D2961F" fill="#D2961F" fillOpacity={0.15} strokeWidth={2} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* Camembert par type de doc */}
            <div className="bg-white rounded-xl border border-gray-100 p-5 shadow-card print:shadow-none print:p-3">
              <h3 className="text-sm font-semibold text-gray-700 mb-4">Prêts par type de document</h3>
              <div style={{ height: 220 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie data={rapport.prets_par_type} dataKey="valeur" nameKey="type_doc" cx="50%" cy="50%" outerRadius={80}
                      label={({ name, percent }: any) => `${name} ${(percent * 100).toFixed(0)}%`}>
                      {rapport.prets_par_type.map((_: any, i: number) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}
                    </Pie>
                    <Tooltip />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* Inscriptions par tranche d'âge */}
            {rapport.inscriptions_par_age.length > 0 && (
              <div className="bg-white rounded-xl border border-gray-100 p-5 shadow-card print:shadow-none print:p-3">
                <h3 className="text-sm font-semibold text-gray-700 mb-4">Inscriptions par tranche d'âge</h3>
                <div style={{ height: 220 }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={rapport.inscriptions_par_age}>
                      <CartesianGrid strokeDasharray="3 3" />
                      <XAxis dataKey="tranche" tick={{ fontSize: 10 }} />
                      <YAxis tick={{ fontSize: 10 }} />
                      <Tooltip />
                      <Bar dataKey="valeur" fill="#2563eb" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            )}
          </div>

          {/* Top documents & emprunteurs */}
          <div className="grid grid-cols-2 gap-6 print:gap-3">
            <div className="bg-white rounded-xl border border-gray-100 p-5 shadow-card print:shadow-none print:p-3">
              <h3 className="text-sm font-semibold text-gray-700 mb-3 flex items-center gap-2">
                <Award size={14} className="text-primary" /> Top 10 documents
              </h3>
              <table className="w-full text-xs">
                <tbody>
                  {rapport.top_documents.map((d: any, i: number) => (
                    <tr key={i} className="border-b border-gray-50">
                      <td className="py-1.5 pr-2 text-gray-400 w-6">{i + 1}.</td>
                      <td className="py-1.5 text-gray-700 truncate max-w-[200px]">{d.titre}</td>
                      <td className="py-1.5 text-right font-semibold text-primary">{d.nb_prets}</td>
                    </tr>
                  ))}
                  {rapport.top_documents.length === 0 && <tr><td className="py-4 text-gray-300 text-center" colSpan={3}>Aucune donnée</td></tr>}
                </tbody>
              </table>
            </div>

            <div className="bg-white rounded-xl border border-gray-100 p-5 shadow-card print:shadow-none print:p-3">
              <h3 className="text-sm font-semibold text-gray-700 mb-3 flex items-center gap-2">
                <Award size={14} className="text-blue-500" /> Top 10 emprunteurs
              </h3>
              <table className="w-full text-xs">
                <tbody>
                  {rapport.top_emprunteurs.map((u: any, i: number) => (
                    <tr key={i} className="border-b border-gray-50">
                      <td className="py-1.5 pr-2 text-gray-400 w-6">{i + 1}.</td>
                      <td className="py-1.5 text-gray-700">{u.nom} <span className="text-gray-400">#{u.numero}</span></td>
                      <td className="py-1.5 text-right font-semibold text-blue-600">{u.nb_prets}</td>
                    </tr>
                  ))}
                  {rapport.top_emprunteurs.length === 0 && <tr><td className="py-4 text-gray-300 text-center" colSpan={3}>Aucune donnée</td></tr>}
                </tbody>
              </table>
            </div>
          </div>

          {/* Footer impression */}
          <div className="hidden print:block mt-8 pt-4 border-t border-gray-200 text-center text-xs text-gray-400">
            QuadriSIGB : Rapport {rapport.mois_nom} {rapport.annee} {rapport.site_nom ? ` : ${rapport.site_nom}` : ''} : Généré le {new Date().toLocaleDateString('fr-FR')}
          </div>
        </>
      )}

      {/* Print styles */}
      <style>{`
        @media print {
          body { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
          nav, .print\\:hidden { display: none !important; }
          .print\\:block { display: block !important; }
          @page { size: A4 landscape; margin: 10mm; }
        }
      `}</style>
    </div>
  )
}
