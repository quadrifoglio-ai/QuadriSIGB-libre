import { useEffect, useState } from 'react'
import { X } from 'lucide-react'
import { api } from '../lib/api'
import { useSite } from '../contexts/SiteContext'
import { messageErreur, notifier } from '../lib/dialogue'

/** Réserver sans quitter l'écran : depuis la recherche, le prêt ou le catalogage. */
export default function ReservationRapide({ noticeId, titre, usager, onClose }: {
  noticeId?: number | null; titre?: string; usager?: { id: number; nom: string; prenom?: string | null } | null; onClose: () => void
}) {
  const { siteActif, sites } = useSite()
  const [notice, setNotice] = useState<{ id: number; titre: string } | null>(noticeId ? { id: noticeId, titre: titre ?? `Notice ${noticeId}` } : null)
  const [lecteur, setLecteur] = useState(usager ?? null)
  const [qNotice, setQNotice] = useState(''); const [hits, setHits] = useState<any[]>([])
  const [qLecteur, setQLecteur] = useState(''); const [lecteurs, setLecteurs] = useState<any[]>([])
  const [exemplaires, setExemplaires] = useState<any[]>([])
  const [exemplaireId, setExemplaireId] = useState('')
  const [siteId, setSiteId] = useState(String(siteActif?.id ?? ''))
  const [erreur, setErreur] = useState(''); const [envoi, setEnvoi] = useState(false)

  useEffect(() => {
    if (qNotice.length < 2) { setHits([]); return }
    const t = setTimeout(() => api.get('/search', { params: { q: qNotice, limit: 6 } }).then(r => setHits(r.data.hits ?? r.data.items ?? [])).catch(() => setHits([])), 300)
    return () => clearTimeout(t)
  }, [qNotice])
  useEffect(() => {
    if (qLecteur.length < 2) { setLecteurs([]); return }
    const t = setTimeout(() => api.get('/usagers', { params: { q: qLecteur, limit: 6 } }).then(r => setLecteurs(r.data.items ?? [])).catch(() => setLecteurs([])), 300)
    return () => clearTimeout(t)
  }, [qLecteur])
  useEffect(() => {
    if (!notice) { setExemplaires([]); return }
    api.get(`/exemplaires/notice/${notice.id}`).then(r => setExemplaires((r.data.items ?? r.data).filter((e: any) => e.reservable))).catch(() => setExemplaires([]))
  }, [notice?.id])
  useEffect(() => {
    const f = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', f); return () => window.removeEventListener('keydown', f)
  }, [])

  async function reserver() {
    if (!notice || !lecteur) return
    setEnvoi(true); setErreur('')
    try {
      await api.post('/reservations', { notice_id: notice.id, usager_id: lecteur.id, site_id: Number(siteId) || 1, exemplaire_id: exemplaireId ? Number(exemplaireId) : null })
      notifier(`Réservation enregistrée pour ${lecteur.prenom ?? ''} ${lecteur.nom}`.trim(), 'succes')
      onClose()
    } catch (e) { setErreur(messageErreur(e)) } finally { setEnvoi(false) }
  }

  const champ = 'w-full border border-gray-200 rounded-lg px-3 py-2 text-sm'
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" role="dialog" aria-modal="true" aria-label="Réserver un document">
      <div className="bg-white rounded-2xl shadow-2xl w-full max-w-lg p-6 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold text-gray-900">Réserver un document</h2>
          <button onClick={onClose} aria-label="Fermer" className="text-gray-400 hover:text-gray-600"><X size={18} /></button>
        </div>
        <div>
          <label className="text-xs font-medium text-gray-600 block mb-1" htmlFor="resa-doc">Document</label>
          {notice ? (
            <p className="text-sm text-gray-800 flex justify-between gap-2"><span>{notice.titre}</span>{!noticeId && <button className="text-xs text-primary" onClick={() => setNotice(null)}>Changer</button>}</p>
          ) : (
            <div className="relative">
              <input id="resa-doc" className={champ} value={qNotice} onChange={e => setQNotice(e.target.value)} placeholder="Titre, auteur, ISBN…" autoFocus />
              {hits.length > 0 && <ul className="absolute z-10 w-full bg-white border border-gray-200 rounded-xl shadow-lg mt-1 overflow-hidden">
                {hits.map(h => <li key={h.id}><button type="button" className="w-full text-left px-3 py-2 text-sm hover:bg-gray-50" onClick={() => { setNotice({ id: Number(h.id), titre: h.titre }); setHits([]); setQNotice('') }}>{h.titre}</button></li>)}
              </ul>}
            </div>
          )}
        </div>
        <div>
          <label className="text-xs font-medium text-gray-600 block mb-1" htmlFor="resa-lecteur">Lecteur</label>
          {lecteur ? (
            <p className="text-sm text-gray-800 flex justify-between gap-2"><span>{lecteur.prenom} {lecteur.nom}</span>{!usager && <button className="text-xs text-primary" onClick={() => setLecteur(null)}>Changer</button>}</p>
          ) : (
            <div className="relative">
              <input id="resa-lecteur" className={champ} value={qLecteur} onChange={e => setQLecteur(e.target.value)} placeholder="Nom, prénom, numéro…" autoFocus={!!notice} />
              {lecteurs.length > 0 && <ul className="absolute z-10 w-full bg-white border border-gray-200 rounded-xl shadow-lg mt-1 overflow-hidden">
                {lecteurs.map(u => <li key={u.id}><button type="button" className="w-full text-left px-3 py-2 text-sm hover:bg-gray-50" onClick={() => { setLecteur(u); setLecteurs([]); setQLecteur('') }}>{u.prenom} {u.nom} <span className="text-gray-400">n° {u.numero}</span></button></li>)}
              </ul>}
            </div>
          )}
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="text-xs font-medium text-gray-600 block mb-1" htmlFor="resa-ex">Portée</label>
            <select id="resa-ex" className={champ} value={exemplaireId} onChange={e => setExemplaireId(e.target.value)}>
              <option value="">Le titre (premier exemplaire rendu)</option>
              {exemplaires.map(e => <option key={e.id} value={e.id}>{e.code_barres || `Exemplaire ${e.id}`}{e.cote ? `, ${e.cote}` : ''}</option>)}
            </select>
          </div>
          <div>
            <label className="text-xs font-medium text-gray-600 block mb-1" htmlFor="resa-site">Lieu de retrait</label>
            <select id="resa-site" className={champ} value={siteId} onChange={e => setSiteId(e.target.value)}>
              {sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
            </select>
          </div>
        </div>
        {erreur && <p className="text-sm text-red-600" role="alert">{erreur}</p>}
        <div className="flex justify-end gap-2">
          <button onClick={onClose} className="px-4 py-2 rounded-lg bg-gray-100 text-sm text-gray-700">Annuler</button>
          <button onClick={reserver} disabled={!notice || !lecteur || envoi} className="px-4 py-2 rounded-lg bg-primary text-white text-sm font-medium disabled:opacity-40">Réserver</button>
        </div>
      </div>
    </div>
  )
}
