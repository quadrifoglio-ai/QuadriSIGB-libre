import { useState, useEffect, useId } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { ArrowLeft, Check } from 'lucide-react'

interface Frequence { id: number; nom: string; unite: string; nb_unites: number }
interface Pattern { id: number; nom: string; formule: string; var_x_label: string; var_y_label?: string }
interface Abo {
  id: number; notice_id: number; titre: string
  frequence_id?: number; pattern_id?: number; formule?: string
  fournisseur?: string; date_debut?: string; date_fin?: string
  grace_jours: number; cote?: string; localisation?: string
  site_id: number; nb_exemplaires: number
  note_publique?: string; note_interne?: string
  val_x?: number; val_y?: number
  var_x_label?: string; var_y_label?: string
  conservation_unite?: string; conservation_duree?: number | null
  actif: boolean
}

export default function PeriodiquesEdit() {
  const uid = useId()
  const { id } = useParams<{ id: string }>()
  const nav = useNavigate()
  const qc = useQueryClient()

  const { data: abo, isLoading } = useQuery<Abo>({
    queryKey: ['periodique', id],
    queryFn: () => axios.get('/api/periodiques/' + id).then(r => r.data),
  })
  const { data: frequences = [] } = useQuery<Frequence[]>({
    queryKey: ['frequences'], queryFn: () => axios.get('/api/periodiques/frequences').then(r => r.data)
  })
  const { data: patterns = [] } = useQuery<Pattern[]>({
    queryKey: ['patterns'], queryFn: () => axios.get('/api/periodiques/patterns').then(r => r.data)
  })

  const [form, setForm] = useState({
    notice_id: 0, site_id: 1,
    frequence_id: '', pattern_id: '',
    fournisseur: '', date_debut: '', date_fin: '',
    grace_jours: 7, cote: '', localisation: '',
    nb_exemplaires: 1, note_publique: '', note_interne: '',
    val_x: 1, val_y: 1, actif: true,
    conservation_unite: 'indefini', conservation_duree: '',
  })
  const [loaded, setLoaded] = useState(false)

  useEffect(() => {
    if (abo && !loaded) {
      setForm({
        notice_id: abo.notice_id,
        site_id: abo.site_id ?? 1,
        frequence_id: abo.frequence_id ? String(abo.frequence_id) : '',
        pattern_id: abo.pattern_id ? String(abo.pattern_id) : '',
        fournisseur: abo.fournisseur ?? '',
        date_debut: abo.date_debut ?? '',
        date_fin: abo.date_fin ?? '',
        grace_jours: abo.grace_jours ?? 7,
        cote: abo.cote ?? '',
        localisation: abo.localisation ?? '',
        nb_exemplaires: abo.nb_exemplaires ?? 1,
        note_publique: abo.note_publique ?? '',
        note_interne: abo.note_interne ?? '',
        val_x: abo.val_x ?? 1,
        val_y: abo.val_y ?? 1,
        actif: abo.actif ?? true,
        conservation_unite: abo.conservation_unite ?? 'indefini',
        conservation_duree: String(abo.conservation_duree ?? ''),
      })
      setLoaded(true)
    }
  }, [abo, loaded])

  const selectedPattern = patterns.find(p => p.id === Number(form.pattern_id))

  const updateMut = useMutation({
    mutationFn: (body: object) => axios.put('/api/periodiques/' + id, body),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['periodique', id] })
      qc.invalidateQueries({ queryKey: ['periodiques'] })
      nav('/periodiques/' + id)
    },
  })

  const f = (k: string) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
    setForm(x => ({ ...x, [k]: e.target.value }))

  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    updateMut.mutate({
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
      actif: form.actif,
      conservation_unite: form.conservation_unite,
      conservation_duree: form.conservation_unite === 'indefini' ? null : (Number(form.conservation_duree) || null),
    })
  }

  if (isLoading) return <div className="p-8 text-gray-300 text-sm">Chargement…</div>
  if (!abo) return <div className="p-8 text-gray-400">Abonnement introuvable.</div>

  return (
    <div className="flex flex-col h-full bg-surface overflow-auto">
      <div className="px-8 pt-6 pb-4 bg-white border-b border-gray-100">
        <button onClick={() => nav('/periodiques/' + id)} className="flex items-center gap-1.5 text-xs text-gray-400 hover:text-gray-600 mb-3">
          <ArrowLeft size={13}/> Retour au bulletinage
        </button>
        <h1 className="text-xl font-bold text-gray-900">Modifier l'abonnement</h1>
        <p className="text-sm text-gray-400 mt-1">{abo.titre}</p>
      </div>

      <form onSubmit={submit} className="p-8 max-w-2xl space-y-6">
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
                  Numéro de départ : {selectedPattern.var_x_label}
                </label>
                <input id={`${uid}-3`} type="number" min={1} value={form.val_x} onChange={f('val_x')} className="input"/>
              </div>
              {selectedPattern.var_y_label && (
                <div>
                  <label htmlFor={`${uid}-4`} className="text-xs font-medium text-gray-600 block mb-1">
                    Numéro de départ : {selectedPattern.var_y_label}
                  </label>
                  <input id={`${uid}-4`} type="number" min={1} value={form.val_y} onChange={f('val_y')} className="input"/>
                </div>
              )}
              <div className="col-span-2">
                <p className="text-xs text-gray-400">Prochain numéro généré :
                  <code className="ml-1 text-primary bg-primary/5 px-1.5 py-0.5 rounded">
                    {selectedPattern.formule
                      .replace('{X}', String(form.val_x))
                      .replace('{Y}', String(form.val_y))}
                  </code>
                </p>
              </div>
            </div>
          )}

          {/* Numéro de départ (même sans pattern sélectionné) */}
          {!selectedPattern && (
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label htmlFor={`${uid}-5`} className="text-xs font-medium text-gray-600 block mb-1">
                  Numéro de départ {abo.var_x_label ? ` : ${abo.var_x_label}` : ''}
                </label>
                <input id={`${uid}-5`} type="number" min={1} value={form.val_x} onChange={f('val_x')} className="input"/>
              </div>
              {abo.var_y_label && (
                <div>
                  <label htmlFor={`${uid}-6`} className="text-xs font-medium text-gray-600 block mb-1">
                    Numéro de départ : {abo.var_y_label}
                  </label>
                  <input id={`${uid}-6`} type="number" min={1} value={form.val_y} onChange={f('val_y')} className="input"/>
                </div>
              )}
            </div>
          )}

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label htmlFor={`${uid}-7`} className="text-xs font-medium text-gray-600 block mb-1">Date de début</label>
              <input id={`${uid}-7`} type="date" value={form.date_debut} onChange={f('date_debut')} className="input"/>
            </div>
            <div>
              <label htmlFor={`${uid}-8`} className="text-xs font-medium text-gray-600 block mb-1">Date de fin</label>
              <input id={`${uid}-8`} type="date" value={form.date_fin} onChange={f('date_fin')} className="input"/>
            </div>
          </div>

          <div className="grid grid-cols-3 gap-4">
            <div>
              <label htmlFor={`${uid}-9`} className="text-xs font-medium text-gray-600 block mb-1">Cote</label>
              <input id={`${uid}-9`} value={form.cote} onChange={f('cote')} className="input"/>
            </div>
            <div>
              <label htmlFor={`${uid}-10`} className="text-xs font-medium text-gray-600 block mb-1">Localisation</label>
              <input id={`${uid}-10`} value={form.localisation} onChange={f('localisation')} className="input"/>
            </div>
            <div>
              <label htmlFor={`${uid}-11`} className="text-xs font-medium text-gray-600 block mb-1">Nb ex.</label>
              <input id={`${uid}-11`} type="number" min={1} value={form.nb_exemplaires} onChange={f('nb_exemplaires')} className="input"/>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label htmlFor={`${uid}-12`} className="text-xs font-medium text-gray-600 block mb-1">Fournisseur</label>
              <input id={`${uid}-12`} value={form.fournisseur} onChange={f('fournisseur')} className="input"/>
            </div>
            <div>
              <label htmlFor={`${uid}-13`} className="text-xs font-medium text-gray-600 block mb-1">Période de grâce (jours)</label>
              <input id={`${uid}-13`} type="number" min={0} value={form.grace_jours} onChange={f('grace_jours')} className="input"/>
            </div>
          </div>

          <div>
            <label htmlFor={`${uid}-14`} className="text-xs font-medium text-gray-600 block mb-1">Note publique</label>
            <textarea id={`${uid}-14`} value={form.note_publique} onChange={f('note_publique')} rows={2} className="input"/>
          </div>
          <div>
            <label htmlFor={`${uid}-15`} className="text-xs font-medium text-gray-600 block mb-1">Note interne</label>
            <textarea id={`${uid}-15`} value={form.note_interne} onChange={f('note_interne')} rows={2} className="input"/>
          </div>

          <div className="flex items-center gap-2">
            <input type="checkbox" id="actif" checked={form.actif}
              onChange={e => setForm(x => ({ ...x, actif: e.target.checked }))}
              className="rounded border-gray-300 text-primary focus:ring-primary"/>
            <label htmlFor="actif" className="text-sm text-gray-700">Abonnement actif</label>
          </div>
        </div>

        {/* Conservation */}
        <div className="bg-white rounded-xl border border-gray-200 p-5 space-y-3">
          <h3 className="text-sm font-semibold text-gray-700">Politique de conservation</h3>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor={`${uid}-16`} className="text-xs font-medium text-gray-600 block mb-1">Durée de conservation</label>
              <select id={`${uid}-16`} value={form.conservation_unite} onChange={f('conservation_unite')} className="input">
                <option value="indefini">Indéfinie</option>
                <option value="mois">Mois</option>
                <option value="annees">Années</option>
              </select>
            </div>
            {form.conservation_unite !== 'indefini' && (
              <div>
                <label htmlFor={`${uid}-17`} className="text-xs font-medium text-gray-600 block mb-1">
                  Nombre de {form.conservation_unite === 'mois' ? 'mois' : 'années'}
                </label>
                <input id={`${uid}-17`} type="number" min={1} value={form.conservation_duree} onChange={f('conservation_duree')} className="input"/>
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
          <button type="button" onClick={() => nav('/periodiques/' + id)}
            className="px-4 py-2 text-sm text-gray-500 hover:text-gray-700">Annuler</button>
          <button type="submit" disabled={updateMut.isPending}
            className="flex items-center gap-2 bg-primary text-white px-5 py-2 rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-50">
            <Check size={14}/> {updateMut.isPending ? 'Enregistrement…' : 'Enregistrer'}
          </button>
        </div>
      </form>
    </div>
  )
}
