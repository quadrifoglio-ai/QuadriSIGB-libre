import { useId, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Plus, Trash2, Check, X, CreditCard } from 'lucide-react'
import ChoixBibliotheque from './ChoixBibliotheque'
import { useSite } from '../contexts/SiteContext'
import { montantFr, dateFr } from '../lib/format'

interface Carte {
  id: number; numero: string | null; numero_ancien: string | null; site_id: number | null; site_nom: string | null
  type_abonnement_id: number | null; abonnement_nom: string | null
  date_inscription: string | null; date_expiration: string | null
  cotisation: number | null; cotisation_reglee: boolean; actif: boolean; note: string | null
}
interface Abo { id: number; nom: string; tarif: number }

const INPUT = 'w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30'
const VIDE = { site_id: null as number | null, numero: '', type_abonnement_id: '', date_expiration: '', cotisation: '', cotisation_reglee: false, note: '' }

function detailErreur(e: any) {
  return e?.response?.data?.detail ?? "L'enregistrement a échoué"
}

export default function CartesLecteur({ usagerId }: { usagerId: number }) {
  const uid = useId()
  const qc = useQueryClient()
  const { perimetre, sitesAgent } = useSite()
  const [ouvert, setOuvert] = useState(false)
  const [form, setForm] = useState(VIDE)
  const [erreur, setErreur] = useState('')
  const [aSupprimer, setASupprimer] = useState<number | null>(null)
  // Un agent limité à une seule bibliothèque n'a rien à choisir.
  const siteChoisi = form.site_id ?? (sitesAgent.length === 1 ? sitesAgent[0].id : null)

  const { data } = useQuery<{ mode: string; cartes: Carte[] }>({
    queryKey: ['cartes-lecteur', usagerId],
    queryFn: () => axios.get(`/api/reseau/usagers/${usagerId}/cartes`).then(r => r.data),
  })
  const { data: abos = [] } = useQuery<Abo[]>({
    queryKey: ['abonnements'],
    queryFn: () => axios.get('/api/admin/abonnements').then(r => r.data),
  })
  const mode = data?.mode ?? perimetre?.cartes_mode ?? 'unique'

  // Dès que la bibliothèque et l'abonnement sont connus, l'écran propose la cotisation applicable.
  const { data: tarif } = useQuery<{ montant: number; origine: string; ligne: { libelle: string } | null }>({
    queryKey: ['tarif-lecteur', usagerId, form.site_id, form.type_abonnement_id],
    queryFn: () => axios.get(`/api/reseau/usagers/${usagerId}/tarif`, {
      params: { type_abonnement_id: form.type_abonnement_id, site_id: form.site_id ?? undefined },
    }).then(r => r.data),
    enabled: ouvert && !!form.type_abonnement_id,
  })

  const rafraichir = () => qc.invalidateQueries({ queryKey: ['cartes-lecteur', usagerId] })
  const creer = useMutation({
    mutationFn: () => axios.post(`/api/reseau/usagers/${usagerId}/cartes`, {
      site_id: siteChoisi,
      numero: form.numero || null,
      type_abonnement_id: form.type_abonnement_id ? Number(form.type_abonnement_id) : null,
      date_expiration: form.date_expiration || null,
      cotisation: form.cotisation !== '' ? Number(form.cotisation) : null,
      cotisation_reglee: form.cotisation_reglee,
      note: form.note || null,
    }),
    onSuccess: () => { rafraichir(); setOuvert(false); setForm(VIDE); setErreur('') },
    onError: e => setErreur(detailErreur(e)),
  })
  const modifier = useMutation({
    mutationFn: (c: Carte & { cotisation_reglee: boolean }) => axios.put(`/api/reseau/cartes/${c.id}`, c),
    onSuccess: rafraichir,
    onError: e => setErreur(detailErreur(e)),
  })
  const supprimer = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/reseau/cartes/${id}`),
    onSuccess: () => { rafraichir(); setASupprimer(null) },
    onError: e => { setErreur(detailErreur(e)); setASupprimer(null) },
  })

  const cartes = data?.cartes ?? []

  return (
    <div className="space-y-4">
      <div className="flex items-start justify-between gap-4">
        <p className="text-sm text-gray-500 max-w-2xl">
          {mode === 'multiple'
            ? "Le réseau fonctionne avec une carte par bibliothèque. Chaque carte porte son numéro, son abonnement, sa validité et sa cotisation."
            : "Le réseau fonctionne en carte unique : le numéro de la fiche vaut partout. Chaque ligne fixe l'abonnement et la cotisation du lecteur dans une bibliothèque."}
        </p>
        <button onClick={() => { setForm(VIDE); setErreur(''); setOuvert(true) }}
          className="flex items-center gap-2 bg-primary text-white px-3 py-2 rounded-lg text-sm font-medium shrink-0">
          <Plus size={14} /> {mode === 'multiple' ? 'Établir une carte' : 'Ajouter des droits'}
        </button>
      </div>

      {erreur && <p role="alert" className="text-sm text-red-600 bg-red-50 rounded-lg px-3 py-2">{erreur}</p>}

      {ouvert && (
        <div className="border border-gray-100 rounded-xl p-4 space-y-3 bg-gray-50/50">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor={`${uid}-site`} className="text-xs font-medium text-gray-600 block mb-1">Bibliothèque *</label>
              <ChoixBibliotheque id={`${uid}-site`} valeur={siteChoisi} className={INPUT}
                onChange={v => setForm(f => ({ ...f, site_id: v }))} />
            </div>
            <div>
              <label htmlFor={`${uid}-abo`} className="text-xs font-medium text-gray-600 block mb-1">Type d'abonnement</label>
              <select id={`${uid}-abo`} value={form.type_abonnement_id} className={INPUT}
                onChange={e => setForm(f => ({ ...f, type_abonnement_id: e.target.value }))}>
                <option value="">Celui de la fiche</option>
                {abos.map(a => <option key={a.id} value={a.id}>{a.nom}</option>)}
              </select>
            </div>
            {mode === 'multiple' && (
              <div>
                <label htmlFor={`${uid}-num`} className="text-xs font-medium text-gray-600 block mb-1">Numéro de carte</label>
                <input id={`${uid}-num`} value={form.numero} placeholder="Attribué automatiquement" className={INPUT}
                  onChange={e => setForm(f => ({ ...f, numero: e.target.value }))} />
              </div>
            )}
            <div>
              <label htmlFor={`${uid}-fin`} className="text-xs font-medium text-gray-600 block mb-1">Fin de validité</label>
              <input id={`${uid}-fin`} type="date" value={form.date_expiration} className={INPUT}
                onChange={e => setForm(f => ({ ...f, date_expiration: e.target.value }))} />
              <p className="text-[11px] text-gray-400 mt-1">Vide : calculée d'après la durée de l'abonnement.</p>
            </div>
            <div>
              <label htmlFor={`${uid}-cot`} className="text-xs font-medium text-gray-600 block mb-1">Cotisation (€)</label>
              <input id={`${uid}-cot`} type="number" min={0} step={0.01} value={form.cotisation} className={INPUT}
                placeholder={tarif ? String(tarif.montant) : ''}
                onChange={e => setForm(f => ({ ...f, cotisation: e.target.value }))} />
              {tarif && (
                <p className="text-[11px] text-gray-400 mt-1">
                  Tarif applicable : {montantFr(tarif.montant)}
                  {tarif.ligne ? ` (${tarif.ligne.libelle || 'ligne de tarif'})` : ' (tarif de base)'}.
                </p>
              )}
            </div>
          </div>
          <label className="flex items-center gap-2 text-sm text-gray-600 cursor-pointer">
            <input type="checkbox" checked={form.cotisation_reglee}
              onChange={e => setForm(f => ({ ...f, cotisation_reglee: e.target.checked }))} />
            Cotisation réglée
          </label>
          <div className="flex justify-end gap-2">
            <button onClick={() => setOuvert(false)} className="px-3 py-2 text-sm text-gray-500">Annuler</button>
            <button onClick={() => creer.mutate()} disabled={creer.isPending || !siteChoisi}
              className="flex items-center gap-2 bg-primary text-white px-3 py-2 rounded-lg text-sm font-medium disabled:opacity-50">
              <Check size={14} /> Enregistrer
            </button>
          </div>
        </div>
      )}

      {cartes.length === 0 && !ouvert && (
        <div className="py-10 text-center text-sm text-gray-400">
          <CreditCard size={28} className="mx-auto mb-2 opacity-40" />
          Aucune carte ni droit propre à une bibliothèque : l'abonnement de la fiche s'applique.
        </div>
      )}
      {cartes.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-xs text-gray-500 border-b border-gray-100">
              <tr>
                <th className="text-left py-2 pr-3 font-medium">Bibliothèque</th>
                <th className="text-left py-2 pr-3 font-medium">Numéro</th>
                <th className="text-left py-2 pr-3 font-medium">Abonnement</th>
                <th className="text-left py-2 pr-3 font-medium">Validité</th>
                <th className="text-right py-2 pr-3 font-medium">Cotisation</th>
                <th className="text-center py-2 pr-3 font-medium">Réglée</th>
                <th className="text-center py-2 pr-3 font-medium">Active</th>
                <th />
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-50">
              {cartes.map(c => (
                <tr key={c.id} className={c.actif ? '' : 'opacity-50'}>
                  <td className="py-2 pr-3 text-gray-800">{c.site_nom ?? ''}</td>
                  <td className="py-2 pr-3 font-mono text-xs text-gray-600">
                    {c.numero ?? (c.numero_ancien ? <span title="Ancien numéro, encore reconnu">{c.numero_ancien} (ancien)</span> : 'Numéro de la fiche')}
                  </td>
                  <td className="py-2 pr-3 text-gray-600">{c.abonnement_nom ?? 'Celui de la fiche'}</td>
                  <td className="py-2 pr-3 text-gray-600">{c.date_expiration ? dateFr(c.date_expiration) : 'Sans limite'}</td>
                  <td className="py-2 pr-3 text-right text-gray-600">{c.cotisation != null ? montantFr(c.cotisation) : ''}</td>
                  <td className="py-2 pr-3 text-center">
                    <input type="checkbox" checked={c.cotisation_reglee} aria-label={`Cotisation réglée, ${c.site_nom ?? ''}`}
                      onChange={e => modifier.mutate({ ...c, cotisation_reglee: e.target.checked })} />
                  </td>
                  <td className="py-2 pr-3 text-center">
                    <input type="checkbox" checked={c.actif} aria-label={`Carte active, ${c.site_nom ?? ''}`}
                      onChange={e => modifier.mutate({ ...c, actif: e.target.checked })} />
                  </td>
                  <td className="py-2 text-right whitespace-nowrap">
                    {aSupprimer === c.id ? (
                      <span className="inline-flex items-center gap-1">
                        <button onClick={() => supprimer.mutate(c.id)} className="text-xs text-red-600 font-medium px-2 py-1 rounded hover:bg-red-50">Confirmer</button>
                        <button onClick={() => setASupprimer(null)} aria-label="Renoncer" className="p-1 text-gray-400"><X size={13} /></button>
                      </span>
                    ) : (
                      <button onClick={() => setASupprimer(c.id)} aria-label={`Supprimer la carte de ${c.site_nom ?? ''}`}
                        className="p-1.5 rounded text-gray-400 hover:text-red-500 hover:bg-red-50"><Trash2 size={13} /></button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
