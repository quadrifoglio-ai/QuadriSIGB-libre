import { useEffect, useState } from 'react'
import axios from 'axios'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { BookOpen, Link2, Unlink } from 'lucide-react'
import { demander, messageErreur, notifier } from '../lib/dialogue'

// Onglet « Livre numérique » de la notice : rattache à cette notice l'exemplaire numérique
// d'un titre acquis chez Dilicom, ou l'en détache. La notice reste celle du catalogue,
// modifiable comme les autres ; la synchronisation ONIX met ensuite l'exemplaire à jour.

type ExemplairePnb = {
  id: number; ean13: string; site_id: number | null; site_nom: string | null
  nb_licences: number | null; licences_utilisees: number | null; pnb_order_line_id: string | null
  pnb_prets_restants: number | null; pnb_fin_droits: string | null; drm_type: string | null
  prets_en_cours: number
}
type Etat = {
  notice_id: number; exemplaires: ExemplairePnb[]; ean_propose: string | null
  site_preteur: number | null; site_preteur_nom: string | null; mode: string
}

export default function LivreNumeriquePnbPanel({ noticeId }: { noticeId: number }) {
  const qc = useQueryClient()
  const cle = ['notice-livre-numerique', noticeId]
  const { data, error, isLoading } = useQuery<Etat>({
    queryKey: cle,
    queryFn: () => axios.get(`/api/pnb/notices/${noticeId}/livre-numerique`).then(r => r.data),
    retry: false,
    enabled: Boolean(noticeId),
  })
  const [ean, setEan] = useState('')
  useEffect(() => { if (data?.ean_propose) setEan(data.ean_propose) }, [data?.ean_propose])

  const rattacher = useMutation({
    mutationFn: () => axios.post(`/api/pnb/notices/${noticeId}/livre-numerique`, { ean13: ean }),
    onSuccess: () => {
      notifier('Livre numérique rattaché à la notice.', 'succes')
      setEan('')
      qc.invalidateQueries({ queryKey: cle })
    },
    onError: (e: any) => notifier(messageErreur(e, 'Rattachement refusé'), 'erreur'),
  })
  const detacher = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/pnb/exemplaires/${id}/livre-numerique`),
    onSuccess: () => {
      notifier('Livre numérique détaché de la notice.', 'succes')
      qc.invalidateQueries({ queryKey: cle })
    },
    onError: (e: any) => notifier(messageErreur(e, 'Détachement refusé'), 'erreur'),
  })

  if (isLoading) return <div className="p-4 text-sm text-gray-400">Chargement…</div>
  if (error) {
    const code = (error as any)?.response?.status
    return (
      <div className="p-4 text-sm text-gray-500">
        {code === 403
          ? 'Le rattachement d’un livre numérique demande le droit du module Paramètres.'
          : messageErreur(error, 'Lecture impossible')}
      </div>
    )
  }
  if (!data) return null
  const sansSite = data.site_preteur == null

  return (
    <div className="space-y-4">
      <div className="bg-white rounded-xl border border-gray-100 shadow-sm">
        <div className="px-4 py-2.5 border-b border-gray-100 text-xs font-semibold text-gray-500 uppercase tracking-wide flex items-center gap-2">
          <BookOpen size={14} /> Livre numérique PNB
        </div>
        <div className="p-4 text-sm text-gray-600 space-y-1">
          <p>
            Bibliothèque qui prête : <strong>{data.site_preteur_nom ?? 'non désignée'}</strong>
            {data.mode === 'demonstration' && <span className="ml-2 text-xs px-2 py-0.5 rounded-full bg-amber-50 text-amber-700">mode de démonstration</span>}
          </p>
          <p className="text-gray-500">
            L’exemplaire numérique porte l’EAN du titre acquis chez Dilicom. La synchronisation du catalogue
            le met à jour sans créer d’autre notice.
          </p>
        </div>
        {data.exemplaires.length > 0 && (
          <ul className="divide-y divide-gray-50 border-t border-gray-100">
            {data.exemplaires.map(ex => (
              <li key={ex.id} className="px-4 py-3 text-sm flex flex-wrap items-center gap-x-4 gap-y-1">
                <span className="font-mono text-gray-900">{ex.ean13}</span>
                <span className="text-gray-500">{ex.site_nom ?? '—'}</span>
                <span className="text-gray-500">
                  {ex.nb_licences != null ? `${ex.licences_utilisees ?? 0} / ${ex.nb_licences} licence(s) en prêt` : 'licences non actualisées'}
                </span>
                {ex.pnb_prets_restants != null && <span className="text-gray-500">{ex.pnb_prets_restants} prêt(s) restant(s)</span>}
                {ex.pnb_fin_droits && <span className="text-gray-500">droits jusqu’au {ex.pnb_fin_droits.split('-').reverse().join('/')}</span>}
                {ex.pnb_order_line_id && <span className="text-xs text-gray-400">ligne {ex.pnb_order_line_id}</span>}
                <button
                  type="button"
                  disabled={detacher.isPending || ex.prets_en_cours > 0}
                  title={ex.prets_en_cours > 0 ? 'Un prêt est en cours sur ce titre' : undefined}
                  onClick={async () => {
                    if (await demander(`Détacher le livre numérique ${ex.ean13} de cette notice ?`, 'Détacher')) detacher.mutate(ex.id)
                  }}
                  className="ml-auto inline-flex items-center gap-1 text-xs px-3 py-1.5 rounded-lg border border-gray-200 text-gray-700 hover:bg-gray-50 disabled:opacity-50">
                  <Unlink size={13} /> Détacher
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      <form
        className="bg-white rounded-xl border border-gray-100 shadow-sm p-4 space-y-3"
        onSubmit={e => { e.preventDefault(); if (ean.trim()) rattacher.mutate() }}>
        <label htmlFor={`ean-pnb-${noticeId}`} className="block text-sm font-medium text-gray-700">
          EAN du livre numérique
        </label>
        <div className="flex flex-wrap gap-2">
          <input
            id={`ean-pnb-${noticeId}`}
            value={ean}
            onChange={e => setEan(e.target.value)}
            inputMode="numeric"
            placeholder="13 chiffres"
            className="font-mono w-48 border border-gray-200 rounded-lg px-3 py-1.5 text-sm"
          />
          <button
            type="submit"
            disabled={!ean.trim() || rattacher.isPending || sansSite}
            className="inline-flex items-center gap-1 text-sm px-3 py-1.5 rounded-lg bg-primary text-white hover:opacity-90 disabled:opacity-50">
            <Link2 size={14} /> Rattacher
          </button>
        </div>
        {data.ean_propose && (
          <p className="text-xs text-gray-500">EAN proposé d’après les zones 073 ou 010 de la notice : {data.ean_propose}.</p>
        )}
        {sansSite && (
          <p className="text-xs text-amber-700">Désignez d’abord la bibliothèque qui prête, à l’écran Prêt numérique (PNB).</p>
        )}
      </form>
    </div>
  )
}
