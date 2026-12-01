import { useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { api } from '../lib/api'
import { ShieldCheck, AlertTriangle, AlertCircle, Copy, Play } from 'lucide-react'

interface Probleme { code: string; zone: string; gravite: string; message: string }
interface Detail { notice_id: number; titre: string; type_doc: string; problemes: Probleme[] }
interface Doublon { isbn: string; notice_ids: number[]; nb: number }
interface Rapport {
  scanned: number; limite_atteinte: boolean; notices_avec_probleme: number
  par_code: Record<string, number>; doublons_isbn: Doublon[]; detail: Detail[]
}

const TYPES = ['', 'monographie', 'periodique', 'dvd', 'numerique', 'manuscrit', 'carte']
const LIBELLE_CODE: Record<string, string> = {
  zone_obligatoire_manquante: 'Zone obligatoire manquante',
  sous_zone_obligatoire_manquante: 'Sous-zone obligatoire manquante',
  sous_zone_vide: 'Sous-zone obligatoire vide',
  titre_manquant: 'Titre manquant',
  isbn_invalide: 'ISBN invalide',
  zone_non_repetable_dupliquee: 'Zone non répétable dupliquée',
}

export default function AdminControleIntegrite() {
  const [typeDoc, setTypeDoc] = useState('')
  const [limit, setLimit] = useState(1000)

  const run = useMutation({
    mutationFn: () => api.get(`/notices/integrity?statut=valide&limit=${limit}${typeDoc ? `&type_doc=${typeDoc}` : ''}`).then(r => r.data as Rapport),
  })
  const rapport = run.data

  return (
    <div className="max-w-4xl mx-auto px-4 py-6">
      <h1 className="text-xl font-bold text-gray-900 flex items-center gap-2 mb-1">
        <ShieldCheck size={20} className="text-primary" /> Contrôle d'intégrité UNIMARC
      </h1>
      <p className="text-sm text-gray-500 mb-5">
        Compare les notices à la grille de catalogage de leur type de document et aux règles UNIMARC.
        Lecture seule : aucune notice n'est modifiée.
      </p>

      <div className="flex flex-wrap items-end gap-3 mb-6 p-4 bg-gray-50 rounded-xl">
        <label className="text-sm">
          <span className="block text-gray-600 mb-1">Type de document</span>
          <select value={typeDoc} onChange={e => setTypeDoc(e.target.value)}
            className="rounded-lg border border-gray-200 px-3 py-2 text-sm">
            {TYPES.map(t => <option key={t} value={t}>{t || 'Tous'}</option>)}
          </select>
        </label>
        <label className="text-sm">
          <span className="block text-gray-600 mb-1">Limite</span>
          <input type="number" value={limit} min={1} max={5000} onChange={e => setLimit(Number(e.target.value))}
            className="w-28 rounded-lg border border-gray-200 px-3 py-2 text-sm" />
        </label>
        <button onClick={() => run.mutate()} disabled={run.isPending}
          className="inline-flex items-center gap-2 px-4 py-2 bg-primary text-white text-sm font-medium rounded-lg hover:bg-primary/90 disabled:opacity-50">
          <Play size={14} /> {run.isPending ? 'Analyse…' : 'Lancer le contrôle'}
        </button>
      </div>

      {rapport && (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-6">
            <Stat label="Notices analysées" value={rapport.scanned} />
            <Stat label="Avec problème" value={rapport.notices_avec_probleme}
              tone={rapport.notices_avec_probleme ? 'warn' : 'ok'} />
            <Stat label="Doublons ISBN" value={rapport.doublons_isbn.length}
              tone={rapport.doublons_isbn.length ? 'warn' : 'ok'} />
            <Stat label="Types de problème" value={Object.keys(rapport.par_code).length} />
          </div>

          {rapport.limite_atteinte && (
            <p className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2 mb-4">
              Limite de {limit} notices atteinte : affinez par type de document, ou utilisez un rapport programmé pour un contrôle exhaustif.
            </p>
          )}

          {Object.keys(rapport.par_code).length > 0 && (
            <div className="mb-6">
              <h2 className="text-sm font-semibold text-gray-700 mb-2">Répartition des problèmes</h2>
              <div className="flex flex-wrap gap-2">
                {Object.entries(rapport.par_code).map(([code, n]) => (
                  <span key={code} className="text-xs bg-gray-100 px-2.5 py-1 rounded-full text-gray-700">
                    {LIBELLE_CODE[code] || code} : <strong>{n}</strong>
                  </span>
                ))}
              </div>
            </div>
          )}

          {rapport.doublons_isbn.length > 0 && (
            <div className="mb-6">
              <h2 className="text-sm font-semibold text-gray-700 mb-2 flex items-center gap-2">
                <Copy size={14} className="text-amber-500" /> Doublons d'ISBN
              </h2>
              <div className="space-y-1">
                {rapport.doublons_isbn.map(d => (
                  <div key={d.isbn} className="text-sm text-gray-600">
                    <code className="text-xs bg-gray-100 px-1.5 py-0.5 rounded">{d.isbn}</code>
                    {' '}({d.nb} notices) :{' '}
                    {d.notice_ids.map((id, i) => (
                      <span key={id}>{i > 0 && ', '}<Link to={`/notices/${id}`} className="text-primary hover:underline">#{id}</Link></span>
                    ))}
                  </div>
                ))}
              </div>
            </div>
          )}

          {rapport.detail.length > 0 ? (
            <div>
              <h2 className="text-sm font-semibold text-gray-700 mb-2">Notices à corriger</h2>
              <div className="space-y-2">
                {rapport.detail.map(d => (
                  <div key={d.notice_id} className="border border-gray-200 rounded-xl p-3 bg-white">
                    <Link to={`/notices/${d.notice_id}`} className="font-medium text-sm text-gray-900 hover:text-primary">
                      {d.titre} <span className="text-gray-400 font-normal">#{d.notice_id} · {d.type_doc}</span>
                    </Link>
                    <ul className="mt-1.5 space-y-1">
                      {d.problemes.map((p, i) => (
                        <li key={i} className="flex items-center gap-1.5 text-xs">
                          {p.gravite === 'erreur'
                            ? <AlertCircle size={12} className="text-red-500 shrink-0" />
                            : <AlertTriangle size={12} className="text-amber-500 shrink-0" />}
                          <span className="text-gray-600">{p.message}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <p className="text-sm text-green-700 bg-green-50 border border-green-200 rounded-lg px-3 py-2">
              Aucun problème détecté sur les notices analysées.
            </p>
          )}
        </>
      )}
    </div>
  )
}

function Stat({ label, value, tone }: { label: string; value: number; tone?: 'ok' | 'warn' }) {
  const color = tone === 'warn' && value > 0 ? 'text-amber-600' : tone === 'ok' ? 'text-green-600' : 'text-gray-900'
  return (
    <div className="bg-white border border-gray-100 rounded-xl p-3">
      <div className={`text-2xl font-bold ${color}`}>{value}</div>
      <div className="text-xs text-gray-500">{label}</div>
    </div>
  )
}
