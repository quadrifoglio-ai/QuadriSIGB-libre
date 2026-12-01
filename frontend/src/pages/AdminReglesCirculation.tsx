import { useState, useId } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Plus, Pencil, Trash2, X, Check, HelpCircle } from 'lucide-react'
import { clsx } from 'clsx'
import { useSort } from '../hooks/useSort'
import SortHeader from '../components/SortHeader'
import ReglagesNavette from '../components/ReglagesNavette'

interface Site { id: number; nom: string }
interface Regle {
  id: number
  site_id: number | null; site_nom: string | null
  type_doc: string | null; type_usager: string | null
  type_abonnement_id: number | null; abonnement_nom: string | null
  section: string | null; fonds_id: number | null; fonds_nom: string | null
  quota_reseau: number | null
  duree_pret_jours: number; duree_prolongation_jours: number
  nb_prolongations_max: number | null; quota_pret: number | null
  pret_possible: boolean; reservable: boolean; specificite: number
}

interface Referentiels {
  types_doc: { code: string; label: string }[]
  sections: string[]
  fonds: { id: number; nom: string }[]
  abonnements: { id: number; nom: string }[]
}
const TYPES_USAGER = ['individuel', 'collectivite', 'tous']
const LABEL_USAGER: Record<string, string> = {
  individuel: 'Individuel', collectivite: 'Collectivité', tous: 'Tous',
}

const EMPTY = {
  site_id: null as number | null,
  type_doc: null as string | null,
  type_usager: null as string | null,
  type_abonnement_id: null as number | null,
  section: null as string | null,
  fonds_id: null as number | null,
  duree_pret_jours: 21,
  duree_prolongation_jours: 14,
  nb_prolongations_max: null as number | null,
  quota_pret: null as number | null,
  quota_reseau: null as number | null,
  pret_possible: true,
  reservable: true,
}

// La couleur dit si la règle vaut pour le réseau ou pour une bibliothèque, puis ce qu'elle précise.
const classeRegle = (r: Regle) =>
  r.site_id ? 'bg-green-50 text-green-700' : r.specificite > 0 ? 'bg-violet-50 text-violet-600' : 'bg-gray-100 text-gray-500'

export default function AdminReglesCirculation() {
  const uid = useId()
  const qc = useQueryClient()
  const [modal, setModal] = useState<null | 'create' | Regle>(null)
  const [form, setForm] = useState(EMPTY)
  const [error, setError] = useState('')

  const { data: regles = [] } = useQuery<Regle[]>({
    queryKey: ['regles-circulation'],
    queryFn: () => axios.get('/api/regles-circulation').then(r => r.data),
  })
  const { data: sites = [] } = useQuery<Site[]>({
    queryKey: ['sites'],
    queryFn: () => axios.get('/api/sites').then(r => r.data),
  })

  const { data: refs } = useQuery<Referentiels>({
    queryKey: ['regles-referentiels'],
    queryFn: () => axios.get('/api/regles-circulation/referentiels').then(r => r.data),
  })
  const LABEL_DOC: Record<string, string> = Object.fromEntries((refs?.types_doc ?? []).map(t => [t.code, t.label]))
  const uidSections = `${uid}-sections`

  const createMut = useMutation({
    mutationFn: (b: typeof EMPTY) => axios.post('/api/regles-circulation', b),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['regles-circulation'] }); setModal(null); setError('') },
    onError: (e: any) => setError(e.response?.data?.detail ?? 'Erreur'),
  })
  const updateMut = useMutation({
    mutationFn: ({ id, ...b }: typeof EMPTY & { id: number }) => axios.put(`/api/regles-circulation/${id}`, b),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['regles-circulation'] }); setModal(null); setError('') },
    onError: (e: any) => setError(e.response?.data?.detail ?? 'Erreur'),
  })
  const deleteMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/regles-circulation/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['regles-circulation'] }),
  })

  function openCreate() {
    setForm(EMPTY); setError(''); setModal('create')
  }
  function openEdit(r: Regle) {
    setForm({
      site_id: r.site_id, type_doc: r.type_doc, type_usager: r.type_usager,
      type_abonnement_id: r.type_abonnement_id, section: r.section, fonds_id: r.fonds_id, quota_reseau: r.quota_reseau,
      duree_pret_jours: r.duree_pret_jours, duree_prolongation_jours: r.duree_prolongation_jours,
      nb_prolongations_max: r.nb_prolongations_max, quota_pret: r.quota_pret,
      pret_possible: r.pret_possible, reservable: r.reservable,
    })
    setError(''); setModal(r)
  }

  function save() {
    if (modal === 'create') createMut.mutate(form)
    else if (modal && typeof modal === 'object') updateMut.mutate({ ...form, id: modal.id })
  }

  const F = (k: keyof typeof EMPTY, v: any) => setForm(f => ({ ...f, [k]: v }))

  const { sorted, sort, toggle } = useSort(regles, 'site_nom', 'asc')


  return (
    <div className="p-8 max-w-6xl">
      <div className="flex items-center justify-between mb-2">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Règles de circulation</h1>
          <p className="text-sm text-gray-400 mt-0.5">Droits de prêt par bibliothèque, catégorie d'emprunteur, type de document, section et fonds</p>
        </div>
        <button onClick={openCreate}
          className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-primary/90">
          <Plus size={15}/> Nouvelle règle
        </button>
      </div>

      <ReglagesNavette sites={sites} types={refs?.types_doc ?? []} />

      {/* Légende priorité */}
      <div className="flex items-center gap-2 mb-5 flex-wrap">
        <span className="text-xs text-gray-400">Priorité :</span>
        {[
          { label: 'Générale', cls: 'bg-gray-100 text-gray-500' },
          { label: 'Tout le réseau, avec critères', cls: 'bg-violet-50 text-violet-600' },
          { label: 'Propre à une bibliothèque', cls: 'bg-green-50 text-green-700' },
        ].map(({ label, cls }) => (
          <span key={label} className={clsx('px-2 py-0.5 rounded text-xs font-medium', cls)}>{label}</span>
        ))}
        <span className="ml-1 text-xs text-gray-400 flex items-center gap-1">
          <HelpCircle size={11}/>La règle la plus précise s'applique : site, puis fonds, section, type de document, abonnement, type d'usager
        </span>
      </div>

      <div className="bg-white rounded-xl shadow-sm border border-gray-100 overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 border-b border-gray-100 text-xs font-semibold text-gray-500 uppercase tracking-wide">
            <tr>
              <SortHeader label="Site" sortKey="site_nom" sort={sort} onSort={toggle} className="text-left px-4 py-3" />
              <SortHeader label="Type document" sortKey="type_doc" sort={sort} onSort={toggle} className="text-left px-4 py-3" />
              <SortHeader label="Section" sortKey="section" sort={sort} onSort={toggle} className="text-left px-4 py-3" />
              <SortHeader label="Fonds" sortKey="fonds_nom" sort={sort} onSort={toggle} className="text-left px-4 py-3" />
              <SortHeader label="Catégorie" sortKey="abonnement_nom" sort={sort} onSort={toggle} className="text-left px-4 py-3" />
              <SortHeader label="Type usager" sortKey="type_usager" sort={sort} onSort={toggle} className="text-left px-4 py-3" />
              <SortHeader label="Durée prêt" sortKey="duree_pret_jours" sort={sort} onSort={toggle} className="text-right px-4 py-3" />
              <SortHeader label="Prolongation" sortKey="duree_prolongation_jours" sort={sort} onSort={toggle} className="text-right px-4 py-3" />
              <SortHeader label="Max prolong." sortKey="nb_prolongations_max" sort={sort} onSort={toggle} className="text-right px-4 py-3" />
              <SortHeader label="Quota" sortKey="quota_pret" sort={sort} onSort={toggle} className="text-right px-4 py-3" />
              <SortHeader label="Quota réseau" sortKey="quota_reseau" sort={sort} onSort={toggle} className="text-right px-4 py-3" />
              <SortHeader label="Prêtable" sortKey="pret_possible" sort={sort} onSort={toggle} className="text-center px-4 py-3" />
              <SortHeader label="Réservable" sortKey="reservable" sort={sort} onSort={toggle} className="text-center px-4 py-3" />
              <th className="px-4 py-3"/>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-50">
            {sorted.map(r => {
              const specCls = classeRegle(r)
              return (
                <tr key={r.id} className="hover:bg-gray-50">
                  <td className="px-4 py-3">
                    <span className={clsx('px-2 py-0.5 rounded text-xs font-medium', specCls)}>
                      {r.site_nom ?? 'Tous les sites'}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-gray-700">
                    {r.type_doc ? LABEL_DOC[r.type_doc] ?? r.type_doc : <span className="text-gray-400 italic">Tous</span>}
                  </td>
                  <td className="px-4 py-3 text-gray-700">
                    {r.section ?? <span className="text-gray-400 italic">Toutes</span>}
                  </td>
                  <td className="px-4 py-3 text-gray-700">
                    {r.fonds_nom ?? <span className="text-gray-400 italic">Tous</span>}
                  </td>
                  <td className="px-4 py-3 text-gray-700">
                    {r.abonnement_nom ?? <span className="text-gray-400 italic">Toutes</span>}
                  </td>
                  <td className="px-4 py-3 text-gray-700">
                    {r.type_usager ? LABEL_USAGER[r.type_usager] ?? r.type_usager : <span className="text-gray-400 italic">Tous</span>}
                  </td>
                  <td className="px-4 py-3 text-right font-mono text-gray-700">{r.duree_pret_jours}j</td>
                  <td className="px-4 py-3 text-right font-mono text-gray-700">{r.duree_prolongation_jours}j</td>
                  <td className="px-4 py-3 text-right text-gray-500">{r.nb_prolongations_max ?? <span className="text-gray-300">∞</span>}</td>
                  <td className="px-4 py-3 text-right text-gray-500">{r.quota_pret ?? <span className="text-gray-300 italic text-xs">abo.</span>}</td>
                  <td className="px-4 py-3 text-right text-gray-500">{r.quota_reseau ?? <span className="text-gray-300">-</span>}</td>
                  <td className="px-4 py-3 text-center">
                    {r.pret_possible
                      ? <Check size={14} className="text-green-500 mx-auto"/>
                      : <X size={14} className="text-red-400 mx-auto"/>}
                  </td>
                  <td className="px-4 py-3 text-center">
                    {r.reservable
                      ? <Check size={14} className="text-green-500 mx-auto"/>
                      : <X size={14} className="text-red-400 mx-auto"/>}
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-1 justify-end">
                      <button onClick={() => openEdit(r)}
                        aria-label={`Modifier la règle ${r.site_nom ?? 'de tous les sites'}`}
                        className="p-1.5 rounded-lg text-gray-400 hover:text-primary hover:bg-primary/5 transition-colors">
                        <Pencil size={13}/>
                      </button>
                      <button onClick={() => deleteMut.mutate(r.id)}
                        aria-label={`Supprimer la règle ${r.site_nom ?? 'de tous les sites'}`}
                        className="p-1.5 rounded-lg text-gray-400 hover:text-red-500 hover:bg-red-50 transition-colors">
                        <Trash2 size={13}/>
                      </button>
                    </div>
                  </td>
                </tr>
              )
            })}
            {regles.length === 0 && (
              <tr><td colSpan={13} className="px-4 py-10 text-center text-sm text-gray-400">Aucune règle : ajoutez une règle globale par défaut</td></tr>
            )}
          </tbody>
        </table>
      </div>

      {/* Modal */}
      {modal && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-2xl shadow-2xl w-full max-w-lg p-6 space-y-4 max-h-[90vh] overflow-auto">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-gray-800">
                {modal === 'create' ? 'Nouvelle règle' : 'Modifier la règle'}
              </h2>
              <button onClick={() => setModal(null)} className="p-1 text-gray-400 hover:text-gray-600"><X size={16}/></button>
            </div>

            {error && <p className="text-sm text-red-600 bg-red-50 rounded-lg px-3 py-2">{error}</p>}

            <p className="text-xs text-gray-400">Laissez un champ à "Tous" pour créer une règle générale sur cet axe.</p>

            <div className="grid grid-cols-2 gap-3">
              {/* Site */}
              <div className="col-span-2">
                <label htmlFor={`${uid}-1`} className="block text-xs font-medium text-gray-600 mb-1">Site</label>
                <select id={`${uid}-1`} value={form.site_id ?? ''} onChange={e => F('site_id', e.target.value ? Number(e.target.value) : null)}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30">
                  <option value="">Tous les sites</option>
                  {sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
                </select>
              </div>

              {/* Type doc */}
              <div>
                <label htmlFor={`${uid}-2`} className="block text-xs font-medium text-gray-600 mb-1">Type de document</label>
                <select id={`${uid}-2`} value={form.type_doc ?? ''} onChange={e => F('type_doc', e.target.value || null)}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30">
                  <option value="">Tous</option>
                  {(refs?.types_doc ?? []).map(t => <option key={t.code} value={t.code}>{t.label}</option>)}
                </select>
              </div>

              {/* Type usager */}
              <div>
                <label htmlFor={`${uid}-3`} className="block text-xs font-medium text-gray-600 mb-1">Type d'usager</label>
                <select id={`${uid}-3`} value={form.type_usager ?? ''} onChange={e => F('type_usager', e.target.value || null)}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30">
                  <option value="">Tous</option>
                  {TYPES_USAGER.map(t => <option key={t} value={t}>{LABEL_USAGER[t]}</option>)}
                </select>
              </div>

              {/* Partie de collection */}
              <div>
                <label htmlFor={`${uid}-8`} className="block text-xs font-medium text-gray-600 mb-1">Section</label>
                <input id={`${uid}-8`} list={uidSections} value={form.section ?? ''} placeholder="Toutes"
                  onChange={e => F('section', e.target.value || null)}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"/>
                <datalist id={uidSections}>
                  {(refs?.sections ?? []).map(s => <option key={s} value={s} />)}
                </datalist>
              </div>
              <div>
                <label htmlFor={`${uid}-9`} className="block text-xs font-medium text-gray-600 mb-1">Fonds</label>
                <select id={`${uid}-9`} value={form.fonds_id ?? ''} onChange={e => F('fonds_id', e.target.value ? Number(e.target.value) : null)}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30">
                  <option value="">Tous</option>
                  {(refs?.fonds ?? []).map(f => <option key={f.id} value={f.id}>{f.nom}</option>)}
                </select>
              </div>
              <div className="col-span-2">
                <label htmlFor={`${uid}-10`} className="block text-xs font-medium text-gray-600 mb-1">Catégorie d'emprunteur (type d'abonnement)</label>
                <select id={`${uid}-10`} value={form.type_abonnement_id ?? ''} onChange={e => F('type_abonnement_id', e.target.value ? Number(e.target.value) : null)}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30">
                  <option value="">Toutes</option>
                  {(refs?.abonnements ?? []).map(a => <option key={a.id} value={a.id}>{a.nom}</option>)}
                </select>
              </div>

              {/* Durée prêt */}
              <div>
                <label htmlFor={`${uid}-4`} className="block text-xs font-medium text-gray-600 mb-1">Durée de prêt (jours)</label>
                <input id={`${uid}-4`} type="number" min={1} value={form.duree_pret_jours}
                  onChange={e => F('duree_pret_jours', Number(e.target.value))}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"/>
              </div>

              {/* Durée prolongation */}
              <div>
                <label htmlFor={`${uid}-5`} className="block text-xs font-medium text-gray-600 mb-1">Durée prolongation (jours)</label>
                <input id={`${uid}-5`} type="number" min={1} value={form.duree_prolongation_jours}
                  onChange={e => F('duree_prolongation_jours', Number(e.target.value))}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"/>
              </div>

              {/* Max prolongations */}
              <div>
                <label htmlFor={`${uid}-6`} className="block text-xs font-medium text-gray-600 mb-1">Prolongations max <span className="text-gray-400">(vide = ∞)</span></label>
                <input id={`${uid}-6`} type="number" min={0} value={form.nb_prolongations_max ?? ''}
                  onChange={e => F('nb_prolongations_max', e.target.value ? Number(e.target.value) : null)}
                  placeholder="Illimité"
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"/>
              </div>

              {/* Quota */}
              <div>
                <label htmlFor={`${uid}-7`} className="block text-xs font-medium text-gray-600 mb-1">Quota <span className="text-gray-400">(vide = selon abo.)</span></label>
                <input id={`${uid}-7`} type="number" min={1} value={form.quota_pret ?? ''}
                  onChange={e => F('quota_pret', e.target.value ? Number(e.target.value) : null)}
                  placeholder="Selon abonnement"
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"/>
              </div>

              <div>
                <label htmlFor={`${uid}-11`} className="block text-xs font-medium text-gray-600 mb-1">Quota du réseau <span className="text-gray-400">(vide = réglage général)</span></label>
                <input id={`${uid}-11`} type="number" min={1} value={form.quota_reseau ?? ''}
                  onChange={e => F('quota_reseau', e.target.value ? Number(e.target.value) : null)}
                  placeholder="Réglage général"
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"/>
              </div>
              <p className="col-span-2 text-xs text-gray-400">
                Le quota de la règle se compte sur les prêts qui répondent à ses propres critères : bibliothèque, type de document, section, fonds.
                Le quota du réseau se compte sur tous les prêts du lecteur.
              </p>

              {/* Prêtable / Réservable */}
              <div className="col-span-2 flex items-center gap-6">
                <label className="flex items-center gap-2 text-sm cursor-pointer">
                  <input type="checkbox" checked={form.pret_possible}
                    onChange={e => F('pret_possible', e.target.checked)} className="rounded"/>
                  <span className="text-gray-700">Prêtable</span>
                </label>
                <label className="flex items-center gap-2 text-sm cursor-pointer">
                  <input type="checkbox" checked={form.reservable}
                    onChange={e => F('reservable', e.target.checked)} className="rounded"/>
                  <span className="text-gray-700">Réservable</span>
                </label>
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button onClick={() => setModal(null)}
                className="px-4 py-2 text-sm text-gray-500 border border-gray-200 rounded-lg hover:bg-gray-50">
                Annuler
              </button>
              <button onClick={save}
                className="px-4 py-2 text-sm bg-primary text-white rounded-lg hover:bg-primary/90 font-medium">
                Enregistrer
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
