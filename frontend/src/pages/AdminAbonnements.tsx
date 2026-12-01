import { useState, useId } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Plus, Pencil, Trash2, X, Check } from 'lucide-react'
import { clsx } from 'clsx'
import { useSort } from '../hooks/useSort'
import SortHeader from '../components/SortHeader'
import { montantFr } from '../lib/format'
import ChoixBibliotheque from '../components/ChoixBibliotheque'
import { useSite } from '../contexts/SiteContext'

interface Abo { id: number; nom: string; type_usager: string; duree_mois: number; quota_pret: number; quota_reservation: number; duree_pret_jours: number; duree_prolongation_jours: number; tarif: number; mode_retard: string; tarif_retard_jour: number; retard_amende_max: number; suspension_jours_par_jour: number; actif: boolean; site_id: number | null; quota_reseau: number | null }

interface Tarif { id: number; libelle: string; site_id: number | null; site_nom?: string | null; commune: string | null; type_usager: string | null; age_min: number | null; age_max: number | null; support: string | null; section: string | null; fonds_id: number | null; fonds_nom?: string | null; montant: number; actif: boolean }
const TARIF_VIDE = { libelle: '', site_id: null as number | null, commune: '', type_usager: '', age_min: '', age_max: '', support: '', section: '', fonds_id: '', montant: '0', actif: true }
const INPUT = 'w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30'

function TarifsAbonnement({ abo, fermer }: { abo: Abo; fermer: () => void }) {
  const uid = useId()
  const qc = useQueryClient()
  const [form, setForm] = useState(TARIF_VIDE)
  const [edition, setEdition] = useState<number | 'nouveau' | null>(null)
  const [erreur, setErreur] = useState('')
  const cle = ['abonnement-tarifs', abo.id]
  const { data: lignes = [] } = useQuery<Tarif[]>({ queryKey: cle, queryFn: () => axios.get(`/api/reseau/abonnements/${abo.id}/tarifs`).then(r => r.data) })
  const { data: refs } = useQuery<{ types_doc: { code: string; label: string }[]; sections: string[]; fonds: { id: number; nom: string }[] }>({
    queryKey: ['regles-referentiels'], queryFn: () => axios.get('/api/regles-circulation/referentiels').then(r => r.data),
  })
  const nombre = (v: string) => (v === '' ? null : Number(v))
  const corps = () => ({
    libelle: form.libelle, site_id: form.site_id, commune: form.commune || null, type_usager: form.type_usager || null,
    age_min: nombre(form.age_min), age_max: nombre(form.age_max), support: form.support || null, section: form.section || null,
    fonds_id: nombre(form.fonds_id), montant: Number(form.montant || 0), actif: form.actif,
  })
  const enregistrer = useMutation({
    mutationFn: () => edition === 'nouveau' ? axios.post(`/api/reseau/abonnements/${abo.id}/tarifs`, corps()) : axios.put(`/api/reseau/tarifs/${edition}`, corps()),
    onSuccess: () => { qc.invalidateQueries({ queryKey: cle }); setEdition(null); setErreur('') },
    onError: (e: any) => setErreur(e?.response?.data?.detail ?? "L'enregistrement a échoué"),
  })
  const supprimer = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/reseau/tarifs/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: cle }),
    onError: (e: any) => setErreur(e?.response?.data?.detail ?? 'La suppression a échoué'),
  })
  const ouvrir = (t: Tarif) => {
    setForm({ libelle: t.libelle, site_id: t.site_id, commune: t.commune ?? '', type_usager: t.type_usager ?? '', age_min: t.age_min?.toString() ?? '', age_max: t.age_max?.toString() ?? '', support: t.support ?? '', section: t.section ?? '', fonds_id: t.fonds_id?.toString() ?? '', montant: String(t.montant), actif: t.actif })
    setEdition(t.id); setErreur('')
  }
  const criteres = (t: Tarif) => [t.site_nom, t.commune, t.type_usager === 'collectivite' ? 'Collectivité' : t.type_usager === 'individuel' ? 'Individuel' : null,
    (t.age_min != null || t.age_max != null) ? `${t.age_min ?? 0} à ${t.age_max ?? '…'} ans` : null, t.support, t.section, t.fonds_nom].filter(Boolean).join(' · ') || 'Aucun critère'
  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
      <div className="bg-white rounded-2xl shadow-xl w-full max-w-3xl max-h-[90vh] overflow-auto">
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100">
          <h2 className="font-semibold text-gray-900">Tarifs et cotisations : {abo.nom}</h2>
          <button onClick={fermer} aria-label="Fermer" className="text-gray-400 hover:text-gray-600"><X size={18} /></button>
        </div>
        <div className="p-6 space-y-4">
          <p className="text-sm text-gray-500">
            Tarif de base : {abo.tarif > 0 ? montantFr(abo.tarif) : 'gratuit'}. Chaque ligne le remplace quand tous ses critères répondent à l'inscription ;
            la ligne qui précise le plus de critères l'emporte, et la bibliothèque compte le plus.
          </p>
          {erreur && <p role="alert" className="text-sm text-red-600 bg-red-50 rounded-lg px-3 py-2">{erreur}</p>}
          <table className="w-full text-sm">
            <tbody className="divide-y divide-gray-50">
              {lignes.map(t => (
                <tr key={t.id} className={t.actif ? '' : 'opacity-40'}>
                  <td className="py-2 pr-3 font-medium text-gray-800">{t.libelle || 'Sans libellé'}</td>
                  <td className="py-2 pr-3 text-xs text-gray-500">{criteres(t)}</td>
                  <td className="py-2 pr-3 text-right text-gray-700">{montantFr(t.montant)}</td>
                  <td className="py-2 text-right whitespace-nowrap">
                    <button onClick={() => ouvrir(t)} aria-label={`Modifier ${t.libelle}`} className="p-1.5 text-gray-400 hover:text-primary"><Pencil size={13} /></button>
                    <button onClick={() => supprimer.mutate(t.id)} aria-label={`Supprimer ${t.libelle}`} className="p-1.5 text-gray-400 hover:text-red-500"><Trash2 size={13} /></button>
                  </td>
                </tr>
              ))}
              {lignes.length === 0 && <tr><td className="py-4 text-sm text-gray-400">Aucune ligne : le tarif de base s'applique partout.</td></tr>}
            </tbody>
          </table>
          {edition === null ? (
            <button onClick={() => { setForm(TARIF_VIDE); setEdition('nouveau'); setErreur('') }} className="flex items-center gap-2 border border-gray-200 px-3 py-2 rounded-lg text-sm text-gray-700 hover:bg-gray-50"><Plus size={14} /> Ajouter une ligne</button>
          ) : (
            <div className="border border-gray-100 rounded-xl p-4 space-y-3 bg-gray-50/50">
              <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
                <div><label htmlFor={`${uid}-l`} className="text-xs font-medium text-gray-600 block mb-1">Libellé</label><input id={`${uid}-l`} value={form.libelle} className={INPUT} onChange={e => setForm(f => ({ ...f, libelle: e.target.value }))} /></div>
                <div><label htmlFor={`${uid}-m`} className="text-xs font-medium text-gray-600 block mb-1">Montant (€)</label><input id={`${uid}-m`} type="number" min={0} step={0.01} value={form.montant} className={INPUT} onChange={e => setForm(f => ({ ...f, montant: e.target.value }))} /></div>
                <div><label htmlFor={`${uid}-s`} className="text-xs font-medium text-gray-600 block mb-1">Bibliothèque</label><ChoixBibliotheque id={`${uid}-s`} valeur={form.site_id} commun="Toutes" className={INPUT} onChange={v => setForm(f => ({ ...f, site_id: v }))} /></div>
                <div><label htmlFor={`${uid}-c`} className="text-xs font-medium text-gray-600 block mb-1">Commune de résidence</label><input id={`${uid}-c`} value={form.commune} className={INPUT} placeholder="Toutes" onChange={e => setForm(f => ({ ...f, commune: e.target.value }))} /></div>
                <div><label htmlFor={`${uid}-t`} className="text-xs font-medium text-gray-600 block mb-1">Catégorie d'emprunteur</label>
                  <select id={`${uid}-t`} value={form.type_usager} className={INPUT} onChange={e => setForm(f => ({ ...f, type_usager: e.target.value }))}>
                    <option value="">Toutes</option><option value="individuel">Individuel</option><option value="collectivite">Collectivité</option>
                  </select></div>
                <div className="grid grid-cols-2 gap-2">
                  <div><label htmlFor={`${uid}-a1`} className="text-xs font-medium text-gray-600 block mb-1">Âge minimal</label><input id={`${uid}-a1`} type="number" min={0} value={form.age_min} className={INPUT} onChange={e => setForm(f => ({ ...f, age_min: e.target.value }))} /></div>
                  <div><label htmlFor={`${uid}-a2`} className="text-xs font-medium text-gray-600 block mb-1">Âge maximal</label><input id={`${uid}-a2`} type="number" min={0} value={form.age_max} className={INPUT} onChange={e => setForm(f => ({ ...f, age_max: e.target.value }))} /></div>
                </div>
                <div><label htmlFor={`${uid}-su`} className="text-xs font-medium text-gray-600 block mb-1">Support</label>
                  <select id={`${uid}-su`} value={form.support} className={INPUT} onChange={e => setForm(f => ({ ...f, support: e.target.value }))}>
                    <option value="">Tous</option>{(refs?.types_doc ?? []).map(t => <option key={t.code} value={t.code}>{t.label}</option>)}
                  </select></div>
                <div><label htmlFor={`${uid}-se`} className="text-xs font-medium text-gray-600 block mb-1">Section</label><input id={`${uid}-se`} list={`${uid}-se-l`} value={form.section} className={INPUT} placeholder="Toutes" onChange={e => setForm(f => ({ ...f, section: e.target.value }))} /><datalist id={`${uid}-se-l`}>{(refs?.sections ?? []).map(s => <option key={s} value={s} />)}</datalist></div>
                <div><label htmlFor={`${uid}-fo`} className="text-xs font-medium text-gray-600 block mb-1">Fonds</label>
                  <select id={`${uid}-fo`} value={form.fonds_id} className={INPUT} onChange={e => setForm(f => ({ ...f, fonds_id: e.target.value }))}>
                    <option value="">Tous</option>{(refs?.fonds ?? []).map(x => <option key={x.id} value={x.id}>{x.nom}</option>)}
                  </select></div>
              </div>
              <label className="flex items-center gap-2 text-sm text-gray-600 cursor-pointer"><input type="checkbox" checked={form.actif} onChange={e => setForm(f => ({ ...f, actif: e.target.checked }))} /> Ligne active</label>
              <div className="flex justify-end gap-2">
                <button onClick={() => setEdition(null)} className="px-3 py-2 text-sm text-gray-500">Annuler</button>
                <button onClick={() => enregistrer.mutate()} disabled={enregistrer.isPending} className="flex items-center gap-2 bg-primary text-white px-3 py-2 rounded-lg text-sm font-medium disabled:opacity-50"><Check size={14} /> Enregistrer</button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

const EMPTY: Omit<Abo, 'id'> = { nom: '', type_usager: 'tous', duree_mois: 12, quota_pret: 5, quota_reservation: 3, duree_pret_jours: 21, duree_prolongation_jours: 14, tarif: 0, mode_retard: 'aucun', tarif_retard_jour: 0.10, retard_amende_max: 5.00, suspension_jours_par_jour: 1, actif: true, site_id: null, quota_reseau: null }

export default function AdminAbonnements() {
  const uid = useId()
  const qc = useQueryClient()
  const [modal, setModal] = useState<null | 'create' | Abo>(null)
  const [form, setForm] = useState<Omit<Abo, 'id'>>(EMPTY)
  const [tarifs, setTarifs] = useState<Abo | null>(null)
  const [erreur, setErreur] = useState('')
  const { sites } = useSite()

  const { data: abos = [] } = useQuery<Abo[]>({
    queryKey: ['abonnements'],
    queryFn: () => axios.get('/api/admin/abonnements').then(r => r.data),
  })

  const createMut = useMutation({
    mutationFn: (b: Omit<Abo, 'id'>) => axios.post('/api/admin/abonnements', b),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['abonnements'] }); setModal(null); setErreur('') },
    onError: (e: any) => setErreur(e?.response?.data?.detail ?? "L'enregistrement a échoué"),
  })
  const updateMut = useMutation({
    mutationFn: ({ id, ...b }: Abo) => axios.put(`/api/admin/abonnements/${id}`, b),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['abonnements'] }); setModal(null); setErreur('') },
    onError: (e: any) => setErreur(e?.response?.data?.detail ?? "L'enregistrement a échoué"),
  })
  const deleteMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/admin/abonnements/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['abonnements'] }),
  })

  const save = () => {
    if (modal === 'create') createMut.mutate(form)
    else if (modal && typeof modal === 'object') updateMut.mutate({ ...form, id: modal.id })
  }

  const TYPE_LABELS: Record<string, string> = { individuel: 'Individuel', collectivite: 'Collectivité', tous: 'Tous' }

  const { sorted, sort, toggle } = useSort(abos, 'nom', 'asc')


  return (
    <div className="p-8 max-w-5xl">
      {tarifs && <TarifsAbonnement abo={tarifs} fermer={() => setTarifs(null)} />}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Types d'abonnement</h1>
          <p className="text-sm text-gray-400 mt-0.5">Abonnements, quotas et tarifs par bibliothèque, commune, catégorie, âge, support, section ou fonds</p>
        </div>
        <button onClick={() => { setForm(EMPTY); setModal('create') }}
          className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium shadow-btn hover:bg-primary-700">
          <Plus size={15} /> Nouveau type
        </button>
      </div>

      <div className="bg-white rounded-xl shadow-card overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 border-b border-gray-100">
            <tr>
              <SortHeader label="Nom" sortKey="nom" sort={sort} onSort={toggle} className="text-left px-4 py-3 text-xs font-semibold text-gray-500" />
              <SortHeader label="Public" sortKey="type_usager" sort={sort} onSort={toggle} className="text-left px-4 py-3 text-xs font-semibold text-gray-500" />
              {sites.length > 1 && <th className="text-left px-4 py-3 text-xs font-semibold text-gray-500">Bibliothèque</th>}
              <SortHeader label="Durée" sortKey="duree_mois" sort={sort} onSort={toggle} className="text-right px-4 py-3 text-xs font-semibold text-gray-500" />
              <SortHeader label="Prêts" sortKey="quota_pret" sort={sort} onSort={toggle} className="text-right px-4 py-3 text-xs font-semibold text-gray-500" />
              <SortHeader label="Résa." sortKey="quota_reservation" sort={sort} onSort={toggle} className="text-right px-4 py-3 text-xs font-semibold text-gray-500" />
              <SortHeader label="Durée prêt" sortKey="duree_pret_jours" sort={sort} onSort={toggle} className="text-right px-4 py-3 text-xs font-semibold text-gray-500" />
              <SortHeader label="Prolongation" sortKey="duree_prolongation_jours" sort={sort} onSort={toggle} className="text-right px-4 py-3 text-xs font-semibold text-gray-500" />
              <SortHeader label="Tarif" sortKey="tarif" sort={sort} onSort={toggle} className="text-right px-4 py-3 text-xs font-semibold text-gray-500" />
              <th className="px-4 py-3"></th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-50">
            {sorted.map(a => (
              <tr key={a.id} className={clsx('hover:bg-gray-50', !a.actif && 'opacity-40')}>
                <td className="px-4 py-3 font-medium text-gray-900">{a.nom}</td>
                <td className="px-4 py-3 text-gray-500 text-xs">{TYPE_LABELS[a.type_usager] ?? a.type_usager}</td>
                {sites.length > 1 && <td className="px-4 py-3 text-gray-500 text-xs">{sites.find(x => x.id === a.site_id)?.nom ?? 'Tout le réseau'}</td>}
                <td className="px-4 py-3 text-right text-gray-500">{a.duree_mois} mois</td>
                <td className="px-4 py-3 text-right text-gray-500">{a.quota_pret}</td>
                <td className="px-4 py-3 text-right text-gray-500">{a.quota_reservation}</td>
                <td className="px-4 py-3 text-right text-gray-500">{a.duree_pret_jours}j</td>
                <td className="px-4 py-3 text-right text-gray-500">{a.duree_prolongation_jours}j</td>
                <td className="px-4 py-3 text-right text-gray-500">{a.tarif > 0 ? montantFr(a.tarif) : 'Gratuit'}</td>
                <td className="px-4 py-3">
                  <div className="flex items-center justify-end gap-1">
                    <button onClick={() => setTarifs(a)} className="px-2 py-1 text-xs text-gray-500 border border-gray-200 rounded hover:text-primary hover:border-primary/40">Tarifs</button>
                    <button onClick={() => { setForm({ nom: a.nom, type_usager: a.type_usager, duree_mois: a.duree_mois, quota_pret: a.quota_pret, quota_reservation: a.quota_reservation, duree_pret_jours: a.duree_pret_jours ?? 21, duree_prolongation_jours: a.duree_prolongation_jours ?? 14, tarif: a.tarif, mode_retard: a.mode_retard ?? "aucun", tarif_retard_jour: a.tarif_retard_jour ?? 0.10, retard_amende_max: a.retard_amende_max ?? 5.00, suspension_jours_par_jour: a.suspension_jours_par_jour ?? 1, actif: a.actif, site_id: a.site_id, quota_reseau: a.quota_reseau }); setModal(a) }}
                      className="p-1.5 text-gray-400 hover:text-primary hover:bg-primary/5 rounded"><Pencil size={14} /></button>
                    <button onClick={() => deleteMut.mutate(a.id)}
                      className="p-1.5 text-gray-400 hover:text-red-500 hover:bg-red-50 rounded"><Trash2 size={14} /></button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {modal !== null && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-2xl shadow-xl w-full max-w-md max-h-[90vh] overflow-auto">
            <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100">
              <h2 className="font-semibold text-gray-900">{modal === 'create' ? 'Nouveau type' : 'Modifier'}</h2>
              <button onClick={() => setModal(null)} className="text-gray-400 hover:text-gray-600"><X size={18} /></button>
            </div>
            <div className="p-6 space-y-4">
              {erreur && <p role="alert" className="text-sm text-red-600 bg-red-50 rounded-lg px-3 py-2">{erreur}</p>}
              <div>
                <label htmlFor={`${uid}-1`} className="text-xs font-medium text-gray-600 block mb-1">Nom</label>
                <input id={`${uid}-1`} value={form.nom} onChange={e => setForm(f => ({...f, nom: e.target.value}))}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
              </div>
              <div>
                <label htmlFor={`${uid}-2`} className="text-xs font-medium text-gray-600 block mb-1">Public cible</label>
                <select id={`${uid}-2`} value={form.type_usager} onChange={e => setForm(f => ({...f, type_usager: e.target.value}))}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30">
                  <option value="tous">Tous</option>
                  <option value="individuel">Individuel</option>
                  <option value="collectivite">Collectivité</option>
                </select>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor={`${uid}-13`} className="text-xs font-medium text-gray-600 block mb-1">Bibliothèque</label>
                  <ChoixBibliotheque id={`${uid}-13`} valeur={form.site_id} commun="Tout le réseau"
                    onChange={v => setForm(f => ({ ...f, site_id: v }))}
                    className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
                </div>
                <div>
                  <label htmlFor={`${uid}-14`} className="text-xs font-medium text-gray-600 block mb-1">Quota du réseau</label>
                  <input id={`${uid}-14`} type="number" min={0} value={form.quota_reseau ?? ''} placeholder="Réglage général"
                    onChange={e => setForm(f => ({ ...f, quota_reseau: e.target.value ? Number(e.target.value) : null }))}
                    className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
                </div>
              </div>
              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label htmlFor={`${uid}-3`} className="text-xs font-medium text-gray-600 block mb-1">Durée abo. (mois)</label>
                  <input id={`${uid}-3`} type="number" min={1} value={form.duree_mois} onChange={e => setForm(f => ({...f, duree_mois: Number(e.target.value)}))}
                    className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
                </div>
                <div>
                  <label htmlFor={`${uid}-4`} className="text-xs font-medium text-gray-600 block mb-1">Quota prêts</label>
                  <input id={`${uid}-4`} type="number" min={0} value={form.quota_pret} onChange={e => setForm(f => ({...f, quota_pret: Number(e.target.value)}))}
                    className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
                </div>
                <div>
                  <label htmlFor={`${uid}-5`} className="text-xs font-medium text-gray-600 block mb-1">Quota résa.</label>
                  <input id={`${uid}-5`} type="number" min={0} value={form.quota_reservation} onChange={e => setForm(f => ({...f, quota_reservation: Number(e.target.value)}))}
                    className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor={`${uid}-6`} className="text-xs font-medium text-gray-600 block mb-1">Durée de prêt (jours)</label>
                  <input id={`${uid}-6`} type="number" min={1} value={form.duree_pret_jours} onChange={e => setForm(f => ({...f, duree_pret_jours: Number(e.target.value)}))}
                    className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
                </div>
                <div>
                  <label htmlFor={`${uid}-7`} className="text-xs font-medium text-gray-600 block mb-1">Durée de prolongation (jours)</label>
                  <input id={`${uid}-7`} type="number" min={1} value={form.duree_prolongation_jours} onChange={e => setForm(f => ({...f, duree_prolongation_jours: Number(e.target.value)}))}
                    className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
                </div>
              </div>
              <div>
                <label htmlFor={`${uid}-8`} className="text-xs font-medium text-gray-600 block mb-1">En cas de retard</label>
                <select id={`${uid}-8`} value={form.mode_retard} onChange={e => setForm(f => ({...f, mode_retard: e.target.value}))}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30">
                  <option value="aucun">Aucune sanction</option>
                  <option value="amende">Amende uniquement</option>
                  <option value="suspension">Suspension uniquement</option>
                  <option value="amende_et_suspension">Amende + Suspension</option>
                </select>
              </div>
              {(form.mode_retard === 'amende' || form.mode_retard === 'amende_et_suspension') && (
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label htmlFor={`${uid}-9`} className="text-xs font-medium text-gray-600 block mb-1">Tarif/jour (€)</label>
                    <input id={`${uid}-9`} type="number" min={0} step={0.01} value={form.tarif_retard_jour} onChange={e => setForm(f => ({...f, tarif_retard_jour: Number(e.target.value)}))}
                      className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
                  </div>
                  <div>
                    <label htmlFor={`${uid}-10`} className="text-xs font-medium text-gray-600 block mb-1">Plafond (€)</label>
                    <input id={`${uid}-10`} type="number" min={0} step={0.01} value={form.retard_amende_max} onChange={e => setForm(f => ({...f, retard_amende_max: Number(e.target.value)}))}
                      className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
                  </div>
                </div>
              )}
              {(form.mode_retard === 'suspension' || form.mode_retard === 'amende_et_suspension') && (
                <div>
                  <label htmlFor={`${uid}-11`} className="text-xs font-medium text-gray-600 block mb-1">Durée suspension (jours par jour de retard)</label>
                  <input id={`${uid}-11`} type="number" min={1} value={form.suspension_jours_par_jour} onChange={e => setForm(f => ({...f, suspension_jours_par_jour: Number(e.target.value)}))}
                    className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
                </div>
              )}
              <div>
                <label htmlFor={`${uid}-12`} className="text-xs font-medium text-gray-600 block mb-1">Tarif de base (€)</label>
                <input id={`${uid}-12`} type="number" min={0} step={0.01} value={form.tarif} onChange={e => setForm(f => ({...f, tarif: Number(e.target.value)}))}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
              </div>
              <label className="flex items-center gap-2 text-sm text-gray-600 cursor-pointer">
                <input type="checkbox" checked={form.actif} onChange={e => setForm(f => ({...f, actif: e.target.checked}))} />
                Actif
              </label>
            </div>
            <div className="flex justify-end gap-3 px-6 py-4 border-t border-gray-100">
              <button onClick={() => setModal(null)} className="px-4 py-2 text-sm text-gray-500 hover:text-gray-700">Annuler</button>
              <button onClick={save} disabled={createMut.isPending || updateMut.isPending}
                className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium shadow-btn hover:bg-primary-700 disabled:opacity-60">
                <Check size={14} /> Enregistrer
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
