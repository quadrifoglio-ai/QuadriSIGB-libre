import { useId, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Download, History } from 'lucide-react'
import { useSite } from '../contexts/SiteContext'
import { nombreFr } from '../lib/format'
import { notifier } from '../lib/dialogue'
import { messageErreur, telecharger } from '../lib/acquisitions'

const inputCls = 'border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary'

export default function StatsHistorique() {
  const uid = useId()
  const qc = useQueryClient()
  const { sitesAgent: sites } = useSite()
  const [site, setSite] = useState('')
  const [section, setSection] = useState('')
  const [typeDoc, setTypeDoc] = useState('')
  const { data: types = [] } = useQuery<any[]>({ queryKey: ['types-notice', 'tous'], queryFn: () => axios.get('/api/types-notice').then(r => r.data) })
  const [annee, setAnnee] = useState(String(new Date().getFullYear() - 1))
  const params = { site_id: site || undefined, section: section || undefined, type_doc: typeDoc || undefined }
  const { data } = useQuery<any>({ queryKey: ['stats-historique', params], queryFn: () => axios.get('/api/stats-historique', { params }).then(r => r.data) })
  const calcul = useMutation({
    mutationFn: () => axios.post('/api/stats-historique/photographier', null, { params: { annee } }),
    onSuccess: () => { notifier(`Année ${annee} calculée.`, 'succes'); qc.invalidateQueries({ queryKey: ['stats-historique'] }) },
    onError: e => notifier(messageErreur(e), 'erreur'),
  })
  return (
    <div className="p-8 max-w-5xl">
      <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3 mb-1"><History size={24} className="text-primary" /> Historique du réseau</h1>
      <p className="text-sm text-gray-500 mb-5">Chaque nuit, le produit fige les compteurs du mois : supprimer ensuite un exemplaire ou un prêt ne réécrit plus les années passées.</p>
      <div className="flex flex-wrap items-end gap-2 mb-4">
        {sites.length > 1 && (
          <select aria-label="Bibliothèque" value={site} onChange={e => setSite(e.target.value)} className={inputCls}>
            <option value="">Tout le réseau</option>{sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
          </select>
        )}
        <select aria-label="Type de document" value={typeDoc} onChange={e => setTypeDoc(e.target.value)} className={inputCls}>
          <option value="">Tous les types de document</option>{types.map((t: any) => <option key={t.code} value={t.code}>{t.libelle}</option>)}
        </select>
        <input aria-label="Section" placeholder="Section" value={section} onChange={e => setSection(e.target.value)} className={inputCls} />
        <button onClick={() => telecharger('/api/stats-historique', { ...params, format: 'xlsx' }, 'historique.xlsx').catch(e => notifier(messageErreur(e), 'erreur'))} className="flex items-center gap-1.5 px-3 py-2 border border-gray-200 rounded-lg text-sm text-gray-600"><Download size={14} /> Tableur</button>
        <span className="flex-1" />
        <div><label htmlFor={`${uid}-a`} className="text-xs text-gray-500 block mb-1">Calculer une année passée</label><input id={`${uid}-a`} inputMode="numeric" value={annee} onChange={e => setAnnee(e.target.value)} className={`${inputCls} w-24`} /></div>
        <button onClick={() => calcul.mutate()} className="px-3 py-2 border border-gray-200 rounded-lg text-sm text-gray-600">Calculer</button>
      </div>
      <div className="bg-white rounded-xl shadow-card overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-xs text-gray-500"><tr>
            {['Année', 'Fonds en fin de période', 'Acquisitions', 'Prêts', 'Inscriptions', 'Réservations'].map(t => <th key={t} className="text-right first:text-left px-4 py-2 font-medium">{t}</th>)}
          </tr></thead>
          <tbody className="divide-y divide-gray-50">
            {(data?.lignes ?? []).map((l: any) => (
              <tr key={l.annee}>
                <td className="px-4 py-2 font-semibold">{l.annee}</td>
                {[l.fonds, l.acquisitions, l.prets, l.inscriptions, l.reservations].map((v: number, i: number) => <td key={i} className="px-4 py-2 text-right">{nombreFr(v, 0)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
        {!data?.lignes?.length && <p className="py-10 text-center text-sm text-gray-400">Aucune photographie pour ces critères.</p>}
      </div>
    </div>
  )
}
