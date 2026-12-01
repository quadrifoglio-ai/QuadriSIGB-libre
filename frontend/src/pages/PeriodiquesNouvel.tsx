import { useState, useEffect, useId } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { ArrowLeft, Search, Check, Download } from 'lucide-react'
import { clsx } from 'clsx'
import DeriverDialog from '../components/DeriverDialog'
import { useSite } from '../contexts/SiteContext'

interface Notice { id: number; titre: string; type_doc: string }
interface Frequence { id: number; nom: string; unite: string; nb_unites: number }
interface Pattern { id: number; nom: string; formule: string; var_x_label: string; var_y_label?: string }

export default function PeriodiquesNouvel() {
  const uid = useId()
  const nav = useNavigate()
  const qc = useQueryClient()
  const { siteActif } = useSite()

  const [noticeQ, setNoticeQ] = useState('')
  const [noticeResults, setNoticeResults] = useState<Notice[]>([])
  const [highlightIdx, setHighlightIdx] = useState(-1)
  const [showDeriver, setShowDeriver] = useState(false)
  const [form, setForm] = useState({
    notice_id: 0, notice_titre: '',
    site_id: siteActif?.id ?? 1,
    frequence_id: '', pattern_id: '',
    fournisseur: '', date_debut: '', date_fin: '',
    grace_jours: 7, cote: '', localisation: '',
    nb_exemplaires: 1, note_publique: '', note_interne: '',
    val_x: 1, val_y: 1,
    conservation_unite: 'indefini', conservation_duree: '',
  })

  const { data: frequences = [] } = useQuery<Frequence[]>({
    queryKey: ['frequences'], queryFn: () => axios.get('/api/periodiques/frequences').then(r => r.data)
  })
  const { data: patterns = [] } = useQuery<Pattern[]>({
    queryKey: ['patterns'], queryFn: () => axios.get('/api/periodiques/patterns').then(r => r.data)
  })

  useEffect(() => {
    if (noticeQ.length < 2) { setNoticeResults([]); setHighlightIdx(-1); return }
    const t = setTimeout(() => {
      axios.get('/api/notices?q=' + encodeURIComponent(noticeQ) + '&limit=8&type_doc=periodique')
        .then(r => { setNoticeResults(r.data.items ?? r.data); setHighlightIdx(-1) })
        .catch(() => {})
    }, 300)
    return () => clearTimeout(t)
  }, [noticeQ])

  const selectNotice = (n: Notice) => {
    setForm(x => ({ ...x, notice_id: n.id, notice_titre: n.titre }))
    setNoticeResults([])
    setHighlightIdx(-1)
  }

  const handleNoticeKeyDown = (e: React.KeyboardEvent) => {
    if (!noticeResults.length || form.notice_id) return
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setHighlightIdx(i => Math.min(i + 1, noticeResults.length - 1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setHighlightIdx(i => Math.max(i - 1, 0))
    } else if (e.key === 'Enter' && highlightIdx >= 0) {
      e.preventDefault()
      selectNotice(noticeResults[highlightIdx])
    } else if (e.key === 'Escape') {
      setNoticeResults([])
      setHighlightIdx(-1)
    }
  }

  const selectedPattern = patterns.find(p => p.id === Number(form.pattern_id))

  const createMut = useMutation({
    mutationFn: (body: object) => axios.post('/api/periodiques', body),
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ['periodiques'] })
      nav('/periodiques/' + r.data.id)
    },
  })

  const f = (k: string) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
    setForm(x => ({ ...x, [k]: e.target.value }))

  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!form.notice_id) return
    createMut.mutate({
      notice_id: form.notice_id,
      site_id: form.site_id,
      frequence_id: form.frequence_id ? Number(form.frequence_id) : null,
      pattern_id: form.pattern_id ? Number(form.pattern_id) : null,
      fournisseur: form.fournisseur || null,
      date_debut: form.date_debut || null,
      date_fin: form.date_fin || null,
      grace_jours: Number(form.grace_jours),
      cote: form.cote || null,
      localisation: form.localisation || null,
      nb_exemplaires: Number(form.nb_exemplaires),
      note_publique: form.note_publique || null,
      note_interne: form.note_interne || null,
      val_x: Number(form.val_x),
      val_y: form.val_y ? Number(form.val_y) : 1,
      conservation_unite: form.conservation_unite,
      conservation_duree: form.conservation_unite === 'indefini' ? null : (Number(form.conservation_duree) || null),
    })
  }

  return (
    <div className="flex flex-col h-full bg-surface overflow-auto">
      <div className="px-8 pt-6 pb-4 bg-white border-b border-gray-100">
        <button onClick={() => nav('/periodiques')} className="flex items-center gap-1.5 text-xs text-gray-400 hover:text-gray-600 mb-3">
          <ArrowLeft size={13}/> Périodiques
        </button>
        <h1 className="text-xl font-bold text-gray-900">Nouvel abonnement</h1>
      </div>

      <form onSubmit={submit} className="p-8 max-w-2xl space-y-6">

        {/* Notice */}
        <div className="bg-white rounded-xl border border-gray-200 p-5 space-y-3">
          <h2 className="text-sm font-semibold text-gray-700">Notice bibliographique</h2>
          <div className="relative">
            <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400"/>
            <input value={form.notice_id ? form.notice_titre : noticeQ}
              onChange={e => { setNoticeQ(e.target.value); setForm(x => ({ ...x, notice_id: 0, notice_titre: '' })) }}
              onKeyDown={handleNoticeKeyDown}
              placeholder="Rechercher le titre du périodique…"
              className="w-full pl-8 pr-3 py-2 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"/>
            {noticeResults.length > 0 && !form.notice_id && (
              <ul className="absolute z-10 w-full bg-white border border-gray-200 rounded-xl shadow-lg mt-1 overflow-hidden max-h-64 overflow-y-auto">
                {noticeResults.map((n, i) => (
                  <li key={n.id} onClick={() => selectNotice(n)}
                    className={clsx('px-4 py-2.5 text-sm cursor-pointer', i === highlightIdx ? 'bg-primary/10 text-primary' : 'hover:bg-gray-50')}>
                    <span className="font-medium">{n.titre}</span>
                    <span className="text-gray-400 ml-2 text-xs">{n.type_doc}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
          <div className="flex items-center justify-between mt-1">
            {form.notice_id > 0 ? (
              <p className="text-xs text-green-600 flex items-center gap-1"><Check size={12}/> {form.notice_titre}</p>
            ) : <span/>}
            <button type="button" onClick={() => setShowDeriver(true)}
              className="flex items-center gap-1.5 text-xs text-primary hover:text-primary/80 border border-primary/30 hover:bg-primary/5 px-3 py-1.5 rounded-lg transition-colors">
              <Download size={12}/> Dériver depuis un catalogue
            </button>
          </div>
        </div>

        {/* Paramètres abonnement */}
        <div className="bg-white rounded-xl border border-gray-200 p-5 space-y-4">
          <h2 className="text-sm font-semibold text-gray-700">Paramètres</h2>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label htmlFor={`${uid}-1`} className="text-xs font-medium text-gray-600 block mb-1">Fréquence</label>
              <select id={`${uid}-1`} value={form.frequence_id} onChange={f('frequence_id')} className="input">
                <option value="">Choisir</option>
                {frequences.map(fq => <option key={fq.id} value={fq.id}>{fq.nom}</option>)}
              </select>
            </div>
            <div>
              <label htmlFor={`${uid}-2`} className="text-xs font-medium text-gray-600 block mb-1">Modèle de numérotation</label>
              <select id={`${uid}-2`} value={form.pattern_id} onChange={f('pattern_id')} className="input">
                <option value="">Choisir</option>
                {patterns.map(p => <option key={p.id} value={p.id}>{p.nom} : {p.formule}</option>)}
              </select>
            </div>
          </div>

          {selectedPattern && (
            <div className="bg-primary/5 rounded-lg px-4 py-3 grid grid-cols-2 gap-3">
              <div>
                <label htmlFor={`${uid}-3`} className="text-xs font-medium text-gray-600 block mb-1">
                  Valeur initiale : {selectedPattern.var_x_label}
                </label>
                <input id={`${uid}-3`} type="number" min={1} value={form.val_x} onChange={f('val_x')} className="input"/>
              </div>
              {selectedPattern.var_y_label && (
                <div>
                  <label htmlFor={`${uid}-4`} className="text-xs font-medium text-gray-600 block mb-1">
                    Valeur initiale : {selectedPattern.var_y_label}
                  </label>
                  <input id={`${uid}-4`} type="number" min={1} value={form.val_y} onChange={f('val_y')} className="input"/>
                </div>
              )}
              <div className="col-span-2">
                <p className="text-xs text-gray-400">Premier numéro généré :
                  <code className="ml-1 text-primary bg-primary/5 px-1.5 py-0.5 rounded">
                    {selectedPattern.formule
                      .replace('{X}', String(form.val_x))
                      .replace('{Y}', String(form.val_y))}
                  </code>
                </p>
              </div>
            </div>
          )}

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label htmlFor={`${uid}-5`} className="text-xs font-medium text-gray-600 block mb-1">Date de début</label>
              <input id={`${uid}-5`} type="date" value={form.date_debut} onChange={f('date_debut')} className="input"/>
            </div>
            <div>
              <label htmlFor={`${uid}-6`} className="text-xs font-medium text-gray-600 block mb-1">Date de fin</label>
              <input id={`${uid}-6`} type="date" value={form.date_fin} onChange={f('date_fin')} className="input"/>
            </div>
          </div>

          <div className="grid grid-cols-3 gap-4">
            <div>
              <label htmlFor={`${uid}-7`} className="text-xs font-medium text-gray-600 block mb-1">Cote</label>
              <input id={`${uid}-7`} value={form.cote} onChange={f('cote')} className="input"/>
            </div>
            <div>
              <label htmlFor={`${uid}-8`} className="text-xs font-medium text-gray-600 block mb-1">Localisation</label>
              <input id={`${uid}-8`} value={form.localisation} onChange={f('localisation')} className="input"/>
            </div>
            <div>
              <label htmlFor={`${uid}-9`} className="text-xs font-medium text-gray-600 block mb-1">Nb ex.</label>
              <input id={`${uid}-9`} type="number" min={1} value={form.nb_exemplaires} onChange={f('nb_exemplaires')} className="input"/>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label htmlFor={`${uid}-10`} className="text-xs font-medium text-gray-600 block mb-1">Fournisseur</label>
              <input id={`${uid}-10`} value={form.fournisseur} onChange={f('fournisseur')} className="input"/>
            </div>
            <div>
              <label htmlFor={`${uid}-11`} className="text-xs font-medium text-gray-600 block mb-1">Période de grâce (jours)</label>
              <input id={`${uid}-11`} type="number" min={0} value={form.grace_jours} onChange={f('grace_jours')} className="input"/>
            </div>
          </div>
        </div>

        {/* Conservation */}
        <div className="bg-white rounded-xl border border-gray-200 p-5 space-y-3">
          <h3 className="text-sm font-semibold text-gray-700">Politique de conservation</h3>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor={`${uid}-12`} className="text-xs font-medium text-gray-600 block mb-1">Durée de conservation</label>
              <select id={`${uid}-12`} value={form.conservation_unite} onChange={f('conservation_unite')} className="input">
                <option value="indefini">Indéfinie</option>
                <option value="mois">Mois</option>
                <option value="annees">Années</option>
              </select>
            </div>
            {form.conservation_unite !== 'indefini' && (
              <div>
                <label htmlFor={`${uid}-13`} className="text-xs font-medium text-gray-600 block mb-1">
                  Nombre de {form.conservation_unite === 'mois' ? 'mois' : 'années'}
                </label>
                <input id={`${uid}-13`} type="number" min={1} value={form.conservation_duree} onChange={f('conservation_duree')} className="input"/>
              </div>
            )}
          </div>
          <p className="text-xs text-gray-400">
            {form.conservation_unite === 'indefini'
              ? 'Tous les numéros sont conservés sans limite de durée.'
              : `Les numéros reçus depuis plus de ${form.conservation_duree || '…'} ${form.conservation_unite === 'mois' ? 'mois' : 'an(s)'} seront proposés au désherbage.`}
          </p>
        </div>

        <div className="flex justify-end gap-3">
          <button type="button" onClick={() => nav('/periodiques')}
            className="px-4 py-2 text-sm text-gray-500 hover:text-gray-700">Annuler</button>
          <button type="submit" disabled={!form.notice_id || createMut.isPending}
            className="flex items-center gap-2 bg-primary text-white px-5 py-2 rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-50">
            <Check size={14}/> Créer l'abonnement
          </button>
        </div>
      </form>

    {showDeriver && (
      <DeriverDialog
        mode="periodique"
        onImport={(noticeId, preview) => {
          setShowDeriver(false)
          setForm(x => ({ ...x, notice_id: noticeId, notice_titre: preview.titre || `Notice #${noticeId}` }))
          setNoticeQ('')
        }}
        onClose={() => setShowDeriver(false)}
      />
    )}
    </div>
  )
}
