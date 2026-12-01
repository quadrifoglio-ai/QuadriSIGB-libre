import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '../lib/api'
import { KeyRound, Plus, Trash2, Save } from 'lucide-react'
import { demander, notifier } from '../lib/dialogue'

/**
 * SSO sortant CAS : QuadriSIGB fournit l'identité de l'usager
 * aux ressources numériques tierces. Cette page gère l'activation globale et le
 * registre des services autorisés (avec libération d'attributs par service).
 */
interface Service {
  id: number
  nom: string
  service_url: string
  actif: number
  attr_nom: number
  attr_email: number
  attr_categorie: number
  attr_ville: number
}
interface Status { actif: boolean; nb_services_actifs: number }

const VIDE = { nom: '', service_url: '', actif: true, attr_nom: true, attr_email: true, attr_categorie: true, attr_ville: false }

export default function AdminCasSso() {
  const qc = useQueryClient()
  const [form, setForm] = useState({ ...VIDE })

  const { data: status } = useQuery<Status>({
    queryKey: ['cas-status'],
    queryFn: () => api.get('/cas/status').then(r => r.data),
  })
  const { data: services = [] } = useQuery<Service[]>({
    queryKey: ['cas-services'],
    queryFn: () => api.get('/cas/services').then(r => r.data),
  })
  const inval = () => {
    qc.invalidateQueries({ queryKey: ['cas-services'] })
    qc.invalidateQueries({ queryKey: ['cas-status'] })
  }

  const toggleActif = useMutation({
    mutationFn: (actif: boolean) => api.post(`/cas/config?actif=${actif}`),
    onSuccess: inval,
  })
  const create = useMutation({
    mutationFn: () => api.post('/cas/services', form),
    onSuccess: () => { inval(); setForm({ ...VIDE }) },
    onError: (e: any) => notifier(e?.response?.data?.detail || 'Erreur', 'erreur'),
  })
  const update = useMutation({
    mutationFn: (s: Service) => api.put(`/cas/services/${s.id}`, {
      nom: s.nom, service_url: s.service_url, actif: !!s.actif,
      attr_nom: !!s.attr_nom, attr_email: !!s.attr_email,
      attr_categorie: !!s.attr_categorie, attr_ville: !!s.attr_ville,
    }),
    onSuccess: inval,
  })
  const del = useMutation({
    mutationFn: (id: number) => api.delete(`/cas/services/${id}`),
    onSuccess: inval,
  })

  return (
    <div className="max-w-4xl mx-auto px-4 py-6">
      <h1 className="text-xl font-bold text-gray-900 flex items-center gap-2 mb-1">
        <KeyRound size={20} className="text-primary" /> SSO sortant : Ressources numériques (CAS)
      </h1>
      <p className="text-sm text-gray-500 mb-5">
        QuadriSIGB propage l'identité du lecteur (n° de carte, catégorie…) vers les ressources
        numériques qui consomment un SSO CAS. Chaque service doit être enregistré ici ;
        l'URL CAS à communiquer à l'éditeur est <code>https://&lt;votre-portail&gt;/api/cas</code>.
      </p>

      <div className="flex items-center justify-between gap-3 border border-gray-200 rounded-xl px-4 py-3 bg-white mb-6">
        <div>
          <div className="text-sm font-medium text-gray-800">Service SSO CAS</div>
          <div className="text-xs text-gray-500">
            {status?.actif ? `Actif : ${status.nb_services_actifs} service(s) autorisé(s)` : 'Désactivé'}
          </div>
        </div>
        <button onClick={() => toggleActif.mutate(!status?.actif)}
          className={`px-4 py-2 rounded-lg text-sm font-medium ${status?.actif ? 'bg-red-50 text-red-700 hover:bg-red-100' : 'bg-primary text-white hover:bg-primary/90'}`}>
          {status?.actif ? 'Désactiver' : 'Activer'}
        </button>
      </div>

      <div className="border border-gray-200 rounded-xl p-4 bg-white mb-6">
        <div className="text-sm font-semibold text-gray-700 mb-3">Ajouter un service</div>
        <div className="grid sm:grid-cols-2 gap-3 mb-3">
          <input value={form.nom} onChange={e => setForm({ ...form, nom: e.target.value })}
            placeholder="Nom (ex. : Cafeyn)"
            className="rounded-lg border border-gray-200 px-3 py-2 text-sm focus:ring-2 focus:ring-primary/30 focus:border-primary outline-none" />
          <input value={form.service_url} onChange={e => setForm({ ...form, service_url: e.target.value })}
            placeholder="URL de service autorisée (préfixe), ex. : https://cafeyn.example/"
            className="rounded-lg border border-gray-200 px-3 py-2 text-sm focus:ring-2 focus:ring-primary/30 focus:border-primary outline-none" />
        </div>
        <div className="flex flex-wrap gap-4 text-sm text-gray-600 mb-3">
          {([['attr_nom', 'Nom / prénom'], ['attr_email', 'E-mail'], ['attr_categorie', 'Catégorie'], ['attr_ville', 'Ville']] as const).map(([k, lbl]) => (
            <label key={k} className="inline-flex items-center gap-1.5">
              <input type="checkbox" checked={(form as any)[k]} onChange={e => setForm({ ...form, [k]: e.target.checked })} />
              {lbl}
            </label>
          ))}
        </div>
        <button onClick={() => create.mutate()} disabled={!form.nom || !form.service_url || create.isPending}
          className="inline-flex items-center gap-1.5 px-4 py-2 bg-primary text-white text-sm font-medium rounded-lg hover:bg-primary/90 disabled:opacity-50">
          <Plus size={14} /> Ajouter
        </button>
      </div>

      {services.length === 0 ? (
        <p className="text-sm text-gray-400">Aucun service enregistré.</p>
      ) : (
        <div className="space-y-2">
          {services.map((s, i) => (
            <div key={s.id} className="border border-gray-200 rounded-xl px-4 py-3 bg-white">
              <div className="grid sm:grid-cols-2 gap-3 mb-2">
                <input value={s.nom} onChange={e => { const c = [...services]; c[i] = { ...s, nom: e.target.value }; qc.setQueryData(['cas-services'], c) }}
                  className="rounded-lg border border-gray-200 px-3 py-1.5 text-sm outline-none focus:ring-2 focus:ring-primary/30" />
                <input value={s.service_url} onChange={e => { const c = [...services]; c[i] = { ...s, service_url: e.target.value }; qc.setQueryData(['cas-services'], c) }}
                  className="rounded-lg border border-gray-200 px-3 py-1.5 text-sm outline-none focus:ring-2 focus:ring-primary/30" />
              </div>
              <div className="flex flex-wrap items-center gap-4 text-sm text-gray-600">
                <label className="inline-flex items-center gap-1.5">
                  <input type="checkbox" checked={!!s.actif} onChange={e => { const c = [...services]; c[i] = { ...s, actif: e.target.checked ? 1 : 0 }; qc.setQueryData(['cas-services'], c) }} />
                  Actif
                </label>
                {([['attr_nom', 'Nom'], ['attr_email', 'E-mail'], ['attr_categorie', 'Catégorie'], ['attr_ville', 'Ville']] as const).map(([k, lbl]) => (
                  <label key={k} className="inline-flex items-center gap-1.5">
                    <input type="checkbox" checked={!!(s as any)[k]}
                      onChange={e => { const c = [...services]; c[i] = { ...s, [k]: e.target.checked ? 1 : 0 }; qc.setQueryData(['cas-services'], c) }} />
                    {lbl}
                  </label>
                ))}
                <div className="ml-auto flex items-center gap-2">
                  <button onClick={() => update.mutate(s)} className="inline-flex items-center gap-1 text-xs text-primary hover:underline">
                    <Save size={13} /> Enregistrer
                  </button>
                  <button onClick={async () => { if (await demander('Supprimer ce service ?')) del.mutate(s.id) }}
                    className="text-gray-300 hover:text-red-500"><Trash2 size={15} /></button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
