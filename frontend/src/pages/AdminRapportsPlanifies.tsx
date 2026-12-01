import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '../lib/api'
import { CalendarClock, Play, Trash2, Plus, AlertCircle } from 'lucide-react'
import { clsx } from 'clsx'
import { demander, notifier } from '../lib/dialogue'

interface Rapport { id: number; titre: string }
interface Planif {
  id: number; rapport_id: number; rapport_titre: string; frequence: string
  jour: number | null; heure: number; destinataires: string; format: string
  actif: boolean; last_run_at: string | null; derniere_erreur: string | null
}

const FREQ = [
  { v: 'quotidien', label: 'Quotidien' },
  { v: 'hebdomadaire', label: 'Hebdomadaire' },
  { v: 'mensuel', label: 'Mensuel' },
]
const JOURS_SEM = ['Lundi', 'Mardi', 'Mercredi', 'Jeudi', 'Vendredi', 'Samedi', 'Dimanche']

export default function AdminRapportsPlanifies() {
  const qc = useQueryClient()
  const [form, setForm] = useState({ rapport_id: 0, frequence: 'mensuel', jour: 1, heure: 7, destinataires: '' })

  const { data: rapports = [] } = useQuery<Rapport[]>({
    queryKey: ['analyse-rapports'],
    queryFn: () => api.get('/analyse/rapports').then(r => r.data),
  })
  const { data: planifs = [] } = useQuery<Planif[]>({
    queryKey: ['rapport-planifs'],
    queryFn: () => api.get('/analyse/planifications').then(r => r.data),
  })

  const inval = () => qc.invalidateQueries({ queryKey: ['rapport-planifs'] })

  const create = useMutation({
    mutationFn: () => api.post(`/analyse/rapports/${form.rapport_id}/planifications`, {
      frequence: form.frequence,
      jour: form.frequence === 'quotidien' ? null : Number(form.jour),
      heure: Number(form.heure), destinataires: form.destinataires, format: 'csv', actif: true,
    }),
    onSuccess: () => { inval(); setForm(f => ({ ...f, destinataires: '' })) },
    onError: (e: any) => notifier(e?.response?.data?.detail || 'Erreur', 'erreur'),
  })
  const run = useMutation({
    mutationFn: (id: number) => api.post(`/analyse/planifications/${id}/executer`),
    onSuccess: (r) => { inval(); notifier(`Rapport envoyé (${r.data.lignes} lignes).`, 'succes') },
    onError: (e: any) => { inval(); notifier(e?.response?.data?.detail || 'Échec de l\'envoi', 'erreur') },
  })
  const del = useMutation({
    mutationFn: (id: number) => api.delete(`/analyse/planifications/${id}`),
    onSuccess: inval,
  })

  const decrire = (p: Planif) => {
    const h = `${String(p.heure).padStart(2, '0')}h`
    if (p.frequence === 'quotidien') return `Chaque jour à ${h}`
    if (p.frequence === 'hebdomadaire') return `Chaque ${JOURS_SEM[(p.jour || 1) - 1]?.toLowerCase()} à ${h}`
    return `Le ${p.jour || 1} de chaque mois à ${h}`
  }

  return (
    <div className="max-w-4xl mx-auto px-4 py-6">
      <h1 className="text-xl font-bold text-gray-900 flex items-center gap-2 mb-1">
        <CalendarClock size={20} className="text-primary" /> Rapports programmés
      </h1>
      <p className="text-sm text-gray-500 mb-5">
        Programmez l'envoi automatique par e-mail d'un rapport d'analyse sauvegardé (quotidien, hebdomadaire ou mensuel).
      </p>

      {/* Création */}
      <div className="p-4 bg-gray-50 rounded-xl mb-6 space-y-3">
        <h2 className="text-sm font-semibold text-gray-700 flex items-center gap-2"><Plus size={14} /> Nouvelle planification</h2>
        {rapports.length === 0 ? (
          <p className="text-sm text-gray-400">Aucun rapport sauvegardé. Créez d'abord un rapport depuis <strong>Analyse croisée</strong>.</p>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <label className="text-sm">
              <span className="block text-gray-600 mb-1">Rapport</span>
              <select value={form.rapport_id} onChange={e => setForm(f => ({ ...f, rapport_id: Number(e.target.value) }))}
                className="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm">
                <option value={0}>Choisir</option>
                {rapports.map(r => <option key={r.id} value={r.id}>{r.titre}</option>)}
              </select>
            </label>
            <label className="text-sm">
              <span className="block text-gray-600 mb-1">Fréquence</span>
              <select value={form.frequence} onChange={e => setForm(f => ({ ...f, frequence: e.target.value }))}
                className="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm">
                {FREQ.map(f => <option key={f.v} value={f.v}>{f.label}</option>)}
              </select>
            </label>
            {form.frequence !== 'quotidien' && (
              <label className="text-sm">
                <span className="block text-gray-600 mb-1">{form.frequence === 'hebdomadaire' ? 'Jour de la semaine' : 'Jour du mois'}</span>
                {form.frequence === 'hebdomadaire' ? (
                  <select value={form.jour} onChange={e => setForm(f => ({ ...f, jour: Number(e.target.value) }))}
                    className="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm">
                    {JOURS_SEM.map((j, i) => <option key={j} value={i + 1}>{j}</option>)}
                  </select>
                ) : (
                  <input type="number" min={1} max={28} value={form.jour}
                    onChange={e => setForm(f => ({ ...f, jour: Number(e.target.value) }))}
                    className="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm" />
                )}
              </label>
            )}
            <label className="text-sm">
              <span className="block text-gray-600 mb-1">Heure (0-23)</span>
              <input type="number" min={0} max={23} value={form.heure}
                onChange={e => setForm(f => ({ ...f, heure: Number(e.target.value) }))}
                className="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm" />
            </label>
            <label className="text-sm sm:col-span-2">
              <span className="block text-gray-600 mb-1">Destinataires (e-mails séparés par des virgules)</span>
              <input type="text" value={form.destinataires} placeholder="direction@ville.fr, stats@ville.fr"
                onChange={e => setForm(f => ({ ...f, destinataires: e.target.value }))}
                className="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm" />
            </label>
            <div className="sm:col-span-2">
              <button onClick={() => create.mutate()} disabled={!form.rapport_id || !form.destinataires.trim() || create.isPending}
                className="inline-flex items-center gap-2 px-4 py-2 bg-primary text-white text-sm font-medium rounded-lg hover:bg-primary/90 disabled:opacity-50">
                <Plus size={14} /> Programmer
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Liste */}
      {planifs.length === 0 ? (
        <p className="text-sm text-gray-400">Aucune planification.</p>
      ) : (
        <div className="space-y-2">
          {planifs.map(p => (
            <div key={p.id} className="border border-gray-200 rounded-xl p-3 bg-white flex items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="font-medium text-sm text-gray-900">{p.rapport_titre}
                  {!p.actif && <span className="ml-2 text-xs text-gray-400">(inactif)</span>}</p>
                <p className="text-xs text-gray-500 mt-0.5">{decrire(p)} → {p.destinataires}</p>
                <p className="text-xs text-gray-400 mt-0.5">
                  {p.last_run_at ? `Dernier envoi : ${new Date(p.last_run_at).toLocaleString('fr-FR')}` : 'Jamais exécuté'}
                </p>
                {p.derniere_erreur && (
                  <p className="text-xs text-red-600 mt-0.5 flex items-center gap-1"><AlertCircle size={11} /> {p.derniere_erreur}</p>
                )}
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <button onClick={() => run.mutate(p.id)} disabled={run.isPending}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 bg-gray-100 text-gray-700 text-xs font-medium rounded-lg hover:bg-gray-200"
                  title="Exécuter et envoyer maintenant">
                  <Play size={13} /> Tester
                </button>
                <button onClick={async () => { if (await demander('Supprimer cette planification ?')) del.mutate(p.id) }}
                  className="text-gray-300 hover:text-red-500" title="Supprimer"><Trash2 size={15} /></button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
