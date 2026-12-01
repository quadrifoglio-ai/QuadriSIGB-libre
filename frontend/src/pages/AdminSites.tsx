import { useState, useId, useMemo } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { api } from '../lib/api'
import { Plus, Pencil, X, Check, MapPin, Building2, Trash2, Truck, Receipt,
  Users, Network, Printer, ArrowLeft } from 'lucide-react'
import { clsx } from 'clsx'

interface Site {
  id: number; code: string; nom: string; adresse?: string; complement?: string
  code_postal?: string; ville?: string; telephone?: string; email?: string
  logo_url?: string; latitude?: number; longitude?: number; actif: boolean; reseau_id?: number
  // Système de cotation proposé d'office aux exemplaires créés dans cette bibliothèque
  cote_type_defaut?: string
  prefixe_code_barres?: string | null
  longueur_code_barres?: number | string | null
  quota_pret_max?: number | string | null
  livraison_intitule?: string; livraison_adresse?: string; livraison_complement?: string
  livraison_code_postal?: string; livraison_ville?: string; livraison_contact?: string
  livraison_horaires?: string
  facturation_intitule?: string; facturation_adresse?: string; facturation_complement?: string
  facturation_code_postal?: string; facturation_ville?: string; facturation_email?: string
  facturation_siret?: string; facturation_code_service?: string
}

interface Contact {
  id: number; site_id: number; fonction: string; nom: string; email: string
  telephone: string; note: string; position: number; actif: boolean | number
}
interface Plage {
  id: number; site_id: number; libelle: string; cidr: string; usage_prevu: string
  note: string; actif: boolean | number
}
interface Imprimante {
  id: number; site_id: number; nom: string; file_impression: string; usage_prevu: string
  emplacement: string; adresse_ip: string; par_defaut: boolean | number; actif: boolean | number
}

// Le formulaire garde latitude/longitude en texte pendant la saisie (input type number),
// alors que l'API les renvoie en nombre : le type de formulaire tolère les deux.
type SiteForm = Omit<Site, 'id' | 'latitude' | 'longitude'> & { latitude: number | string | null; longitude: number | string | null }

const EMPTY: SiteForm = {
  code: '', nom: '', adresse: '', complement: '', code_postal: '',
  ville: '', telephone: '', email: '', logo_url: '', latitude: '', longitude: '', actif: true,
  cote_type_defaut: 'dewey',
  prefixe_code_barres: '', longueur_code_barres: '', quota_pret_max: '',
  livraison_intitule: '', livraison_adresse: '', livraison_complement: '',
  livraison_code_postal: '', livraison_ville: '', livraison_contact: '', livraison_horaires: '',
  facturation_intitule: '', facturation_adresse: '', facturation_complement: '',
  facturation_code_postal: '', facturation_ville: '', facturation_email: '',
  facturation_siret: '', facturation_code_service: '',
}

const USAGES_PLAGE: Record<string, string> = {
  publique: 'Postes en accès libre et réseau sans fil',
  professionnelle: 'Postes des agents',
  automate: 'Automates de prêt et platines',
  impression: 'Imprimantes et serveurs d’impression',
  autre: 'Autre usage',
}
const USAGES_IMPRIMANTE: Record<string, string> = {
  etiquettes: 'Étiquettes de cote et de code-barres',
  tickets: 'Tickets de réservation et de transit',
  recus: 'Reçus de prêt et de paiement',
  bureautique: 'Impression courante',
  autre: 'Autre usage',
}

const INPUT = 'w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30'

/** Champ de saisie dont l'étiquette est reliée par htmlFor à un identifiant dérivé de useId.
 *  Passer par un composant garantit que le lien existe partout : un champ ajouté
 *  à la main finit tôt ou tard sans étiquette associée, et le lecteur d'écran
 *  annonce alors « zone de texte » sans dire de quoi il s'agit. */
function Champ({ uid, nom, label, value, onChange, type = 'text', placeholder, aide, className }: {
  uid: string; nom: string; label: string; value: string
  onChange: (v: string) => void; type?: string; placeholder?: string
  aide?: string; className?: string
}) {
  const id = `${uid}-${nom}`
  const aideId = aide ? `${id}-aide` : undefined
  return (
    <div className={className}>
      <label htmlFor={id} className="text-xs font-medium text-gray-600 block mb-1">{label}</label>
      <input id={id} type={type} value={value} placeholder={placeholder}
        aria-describedby={aideId}
        onChange={e => onChange(e.target.value)} className={INPUT} />
      {aide && <p id={aideId} className="text-xs text-gray-400 mt-1">{aide}</p>}
    </div>
  )
}

function Selecteur({ uid, nom, label, value, onChange, options }: {
  uid: string; nom: string; label: string; value: string
  onChange: (v: string) => void; options: Record<string, string>
}) {
  const id = `${uid}-${nom}`
  return (
    <div>
      <label htmlFor={id} className="text-xs font-medium text-gray-600 block mb-1">{label}</label>
      <select id={id} value={value} onChange={e => onChange(e.target.value)} className={INPUT}>
        {Object.entries(options).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
      </select>
    </div>
  )
}

function Onglets({ courant, sur, items }: {
  courant: string; sur: (v: string) => void
  items: { cle: string; label: string; icone: React.ReactNode }[]
}) {
  return (
    <div className="flex gap-1 border-b border-gray-100 px-6" role="tablist">
      {items.map(t => (
        <button key={t.cle} role="tab" aria-selected={courant === t.cle}
          onClick={() => sur(t.cle)}
          className={clsx('flex items-center gap-1.5 px-3 py-2 text-sm border-b-2 -mb-px',
            courant === t.cle ? 'border-primary text-primary font-medium'
              : 'border-transparent text-gray-500 hover:text-gray-700')}>
          {t.icone} {t.label}
        </button>
      ))}
    </div>
  )
}

export default function AdminSites() {
  const uid = useId()
  const qc = useQueryClient()
  const [erreurSite, setErreurSite] = useState('')
  const { data: reseaux } = useQuery({ queryKey: ['reseaux'], queryFn: () => api.get('/sites/reseaux').then(r => r.data) })
  const [modal, setModal] = useState<null | 'create' | Site>(null)
  const [onglet, setOnglet] = useState('identite')
  const [form, setForm] = useState<SiteForm>(EMPTY)
  const [complements, setComplements] = useState<Site | null>(null)
  const f = (k: keyof SiteForm) => (v: string) => setForm(x => ({ ...x, [k]: v }))

  const { data: sites = [] } = useQuery<Site[]>({
    queryKey: ['sites'],
    queryFn: () => axios.get('/api/sites').then(r => r.data),
  })
  const { data: typesCote = [] } = useQuery<{ code: string; libelle: string }[]>({
    queryKey: ['types-cote'],
    queryFn: () => axios.get('/api/exemplaires/refs/types-cote').then(r => r.data),
  })

  const createMut = useMutation({
    mutationFn: (b: SiteForm) => axios.post('/api/sites', b),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['sites'] }); setModal(null); setErreurSite('') },
    onError: (e: any) => setErreurSite(e?.response?.data?.detail ?? "L'enregistrement a échoué"),
  })
  const updateMut = useMutation({
    mutationFn: ({ id, ...b }: SiteForm & { id: number }) => axios.put(`/api/sites/${id}`, b),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['sites'] }); setModal(null); setErreurSite('') },
    onError: (e: any) => setErreurSite(e?.response?.data?.detail ?? "L'enregistrement a échoué"),
  })

  const save = () => {
    // Un champ numérique vidé arrive en texte vide : l'API attend alors une absence de valeur.
    const nombre = (v: unknown) => (v === '' || v === undefined || v === null ? null : Number(v))
    const corps = {
      ...form, latitude: nombre(form.latitude), longitude: nombre(form.longitude),
      longueur_code_barres: nombre(form.longueur_code_barres), quota_pret_max: nombre(form.quota_pret_max),
    }
    if (modal === 'create') createMut.mutate(corps)
    else if (modal && typeof modal === 'object') updateMut.mutate({ ...corps, id: modal.id })
  }

  const openEdit = (s: Site) => {
    setForm({ ...EMPTY, ...Object.fromEntries(
      Object.keys(EMPTY).map(k => [k, (s as any)[k] ?? (k === 'actif' ? true : '')])) } as SiteForm)
    setOnglet('identite')
    setModal(s)
  }

  if (complements) {
    return <ComplementsSite site={complements} retour={() => setComplements(null)} />
  }

  return (
    <div className="p-8 max-w-3xl">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Sites / Bibliothèques</h1>
          <p className="text-sm text-gray-400 mt-0.5">Fiche, adresses de livraison et de facturation, correspondants, réseau et impression</p>
        </div>
        <button onClick={() => { setForm(EMPTY); setOnglet('identite'); setModal('create') }}
          className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-primary/90">
          <Plus size={15} /> Nouveau site
        </button>
      </div>

      <div className="space-y-3">
        {sites.map(s => (
          <div key={s.id} className={clsx('bg-white rounded-xl border border-gray-200 p-4 flex items-start gap-4', !s.actif && 'opacity-50')}>
            <div className="w-10 h-10 rounded-lg bg-primary/10 flex items-center justify-center shrink-0">
              <Building2 size={18} className="text-primary" />
            </div>
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-2">
                <p className="font-semibold text-gray-900">{s.nom}</p>
                <span className="text-xs text-gray-400 font-mono bg-gray-100 px-2 py-0.5 rounded">{s.code}</span>
                {!s.actif && <span className="text-xs text-red-500 bg-red-50 px-2 py-0.5 rounded">Inactif</span>}
              </div>
              {(s.adresse || s.ville) && (
                <p className="text-sm text-gray-500 mt-0.5 flex items-center gap-1">
                  <MapPin size={11} />
                  {[s.adresse, s.code_postal, s.ville].filter(Boolean).join(' ')}
                </p>
              )}
              <div className="flex flex-wrap gap-3 mt-1">
                {s.telephone && <p className="text-xs text-gray-400">{s.telephone}</p>}
                {s.email && <p className="text-xs text-gray-400">{s.email}</p>}
                {s.livraison_adresse && <p className="text-xs text-gray-400 flex items-center gap-1"><Truck size={10} /> livraison distincte</p>}
                {s.facturation_adresse && <p className="text-xs text-gray-400 flex items-center gap-1"><Receipt size={10} /> facturation distincte</p>}
              </div>
            </div>
            <div className="flex gap-1 shrink-0">
              <button onClick={() => setComplements(s)} title="Correspondants, plages d'adresses, imprimantes"
                className="px-2 py-1.5 text-xs text-gray-500 hover:text-primary hover:bg-primary/5 rounded">
                Compléments
              </button>
              <button onClick={() => openEdit(s)} aria-label={`Modifier ${s.nom}`}
                className="p-1.5 text-gray-400 hover:text-primary hover:bg-primary/5 rounded">
                <Pencil size={14} />
              </button>
            </div>
          </div>
        ))}
        {sites.length === 0 && (
          <p className="text-sm text-gray-400 bg-white rounded-xl border border-gray-200 p-6 text-center">
            Aucune bibliothèque enregistrée.
          </p>
        )}
      </div>

      {modal !== null && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-2xl shadow-xl w-full max-w-lg max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100 sticky top-0 bg-white z-10">
              <h2 className="font-semibold text-gray-900">{modal === 'create' ? 'Nouveau site' : 'Modifier le site'}</h2>
              <button onClick={() => setModal(null)} aria-label="Fermer" className="text-gray-400 hover:text-gray-600"><X size={18} /></button>
            </div>
            <Onglets courant={onglet} sur={setOnglet} items={[
              { cle: 'identite', label: 'Identité', icone: <Building2 size={13} /> },
              { cle: 'livraison', label: 'Livraison', icone: <Truck size={13} /> },
              { cle: 'facturation', label: 'Facturation', icone: <Receipt size={13} /> },
            ]} />

            {onglet === 'identite' && (
              <div className="p-6 space-y-4">
                <div className="grid grid-cols-3 gap-3">
                  <Champ uid={uid} nom="code" label="Code *" value={form.code} onChange={f('code')} placeholder="BIB1" />
                  <Champ uid={uid} nom="nom" label="Nom *" value={form.nom} onChange={f('nom')} placeholder="Médiathèque centrale" className="col-span-2" />
                </div>
                <Champ uid={uid} nom="adresse" label="Adresse" value={form.adresse ?? ''} onChange={f('adresse')} />
                <Champ uid={uid} nom="complement" label="Complément" value={form.complement ?? ''} onChange={f('complement')} />
                <div className="grid grid-cols-3 gap-3">
                  <Champ uid={uid} nom="cp" label="Code postal" value={form.code_postal ?? ''} onChange={f('code_postal')} />
                  <Champ uid={uid} nom="ville" label="Ville" value={form.ville ?? ''} onChange={f('ville')} className="col-span-2" />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <Champ uid={uid} nom="tel" label="Téléphone" value={form.telephone ?? ''} onChange={f('telephone')} />
                  <Champ uid={uid} nom="email" label="Courriel" value={form.email ?? ''} onChange={f('email')} type="email" />
                </div>
                <Champ uid={uid} nom="logo" label="Adresse du logo" value={form.logo_url ?? ''} onChange={f('logo_url')} placeholder="https://…" />
                <div className="grid grid-cols-2 gap-3">
                  <Champ uid={uid} nom="lat" label="Latitude" value={String(form.latitude ?? '')} onChange={f('latitude')} type="number" placeholder="48.7897" />
                  <Champ uid={uid} nom="lng" label="Longitude" value={String(form.longitude ?? '')} onChange={f('longitude')} type="number" placeholder="2.4547" />
                </div>
                <div>
                  <label htmlFor={`${uid}-cote-type`} className="text-xs font-medium text-gray-600 block mb-1">
                    Type de cote par défaut
                  </label>
                  <select id={`${uid}-cote-type`} value={form.cote_type_defaut ?? ''}
                    onChange={e => setForm(x => ({ ...x, cote_type_defaut: e.target.value }))}
                    className={INPUT}>
                    <option value="">Aucun</option>
                    {typesCote.map(t => <option key={t.code} value={t.code}>{t.libelle}</option>)}
                  </select>
                  <p className="text-xs text-gray-400 mt-1">
                    Proposé d'office aux exemplaires créés ici. Le catalogueur peut s'en écarter
                    exemplaire par exemplaire.
                  </p>
                </div>
                {erreurSite && <p role="alert" className="text-sm text-red-600 bg-red-50 rounded-lg px-3 py-2">{erreurSite}</p>}
                <div className="grid grid-cols-3 gap-3">
                  <div>
                    <label htmlFor={`${uid}-prefixe`} className="text-xs font-medium text-gray-600 block mb-1">Préfixe des codes-barres</label>
                    <input id={`${uid}-prefixe`} value={form.prefixe_code_barres ?? ''} className={INPUT}
                      onChange={e => setForm(x => ({ ...x, prefixe_code_barres: e.target.value }))} />
                  </div>
                  <div>
                    <label htmlFor={`${uid}-longueur`} className="text-xs font-medium text-gray-600 block mb-1">Longueur d'un code</label>
                    <input id={`${uid}-longueur`} type="number" min={1} value={form.longueur_code_barres ?? ''} placeholder="10" className={INPUT}
                      onChange={e => setForm(x => ({ ...x, longueur_code_barres: e.target.value }))} />
                  </div>
                  <div>
                    <label htmlFor={`${uid}-quota`} className="text-xs font-medium text-gray-600 block mb-1">Quota de prêts</label>
                    <input id={`${uid}-quota`} type="number" min={0} value={form.quota_pret_max ?? ''} placeholder="Aucun" className={INPUT}
                      onChange={e => setForm(x => ({ ...x, quota_pret_max: e.target.value }))} />
                  </div>
                  <p className="col-span-3 text-xs text-gray-400">
                    Avec un préfixe, le logiciel numérote seul les exemplaires créés ici et refuse le code d'une autre
                    bibliothèque. Le quota borne les prêts simultanés d'un lecteur dans cette bibliothèque.
                  </p>
                </div>
                <label className="flex items-center gap-2 text-sm text-gray-600 cursor-pointer">
                  <input type="checkbox" checked={form.actif} onChange={e => setForm(x => ({ ...x, actif: e.target.checked }))} />
                  Site actif
                </label>
                {reseaux && reseaux.length > 1 && (
                  <div>
                    <label htmlFor={`${uid}-reseau`} className="text-xs font-medium text-gray-600 block mb-1">Réseau</label>
                    <select id={`${uid}-reseau`} value={form.reseau_id ?? ''}
                      onChange={e => setForm(x => ({ ...x, reseau_id: e.target.value ? Number(e.target.value) : undefined }))}
                      className={INPUT}>
                      {reseaux.map((r: any) => <option key={r.id} value={r.id}>{r.nom}</option>)}
                    </select>
                  </div>
                )}
              </div>
            )}

            {onglet === 'livraison' && (
              <div className="p-6 space-y-4">
                <p className="text-xs text-gray-500 bg-gray-50 rounded-lg p-3">
                  Ces champs partent sur les bons de commande. Laissés vides, l'adresse
                  postale de la fiche est utilisée.
                </p>
                <Champ uid={uid} nom="liv-intitule" label="Destinataire" value={form.livraison_intitule ?? ''} onChange={f('livraison_intitule')} placeholder="Quai de livraison : bâtiment P" />
                <Champ uid={uid} nom="liv-adresse" label="Adresse de livraison" value={form.livraison_adresse ?? ''} onChange={f('livraison_adresse')} />
                <Champ uid={uid} nom="liv-complement" label="Complément" value={form.livraison_complement ?? ''} onChange={f('livraison_complement')} />
                <div className="grid grid-cols-3 gap-3">
                  <Champ uid={uid} nom="liv-cp" label="Code postal" value={form.livraison_code_postal ?? ''} onChange={f('livraison_code_postal')} />
                  <Champ uid={uid} nom="liv-ville" label="Ville" value={form.livraison_ville ?? ''} onChange={f('livraison_ville')} className="col-span-2" />
                </div>
                <Champ uid={uid} nom="liv-contact" label="Personne à prévenir" value={form.livraison_contact ?? ''} onChange={f('livraison_contact')} />
                <Champ uid={uid} nom="liv-horaires" label="Créneaux de réception" value={form.livraison_horaires ?? ''} onChange={f('livraison_horaires')}
                  placeholder="8h-12h du lundi au vendredi"
                  aide="Le transporteur lit cette mention sur le bon : elle évite les présentations hors créneau." />
              </div>
            )}

            {onglet === 'facturation' && (
              <div className="p-6 space-y-4">
                <p className="text-xs text-gray-500 bg-gray-50 rounded-lg p-3">
                  Adresse portée sur les factures fournisseurs. Elle désigne souvent
                  l'agence comptable et non la bibliothèque.
                </p>
                <Champ uid={uid} nom="fac-intitule" label="Raison sociale" value={form.facturation_intitule ?? ''} onChange={f('facturation_intitule')} placeholder="Agence comptable de l'université" />
                <Champ uid={uid} nom="fac-adresse" label="Adresse de facturation" value={form.facturation_adresse ?? ''} onChange={f('facturation_adresse')} />
                <Champ uid={uid} nom="fac-complement" label="Complément" value={form.facturation_complement ?? ''} onChange={f('facturation_complement')} />
                <div className="grid grid-cols-3 gap-3">
                  <Champ uid={uid} nom="fac-cp" label="Code postal" value={form.facturation_code_postal ?? ''} onChange={f('facturation_code_postal')} />
                  <Champ uid={uid} nom="fac-ville" label="Ville" value={form.facturation_ville ?? ''} onChange={f('facturation_ville')} className="col-span-2" />
                </div>
                <Champ uid={uid} nom="fac-email" label="Courriel de facturation" value={form.facturation_email ?? ''} onChange={f('facturation_email')} type="email" />
                <div className="grid grid-cols-2 gap-3">
                  <Champ uid={uid} nom="fac-siret" label="SIRET" value={form.facturation_siret ?? ''} onChange={f('facturation_siret')} />
                  <Champ uid={uid} nom="fac-service" label="Code service" value={form.facturation_code_service ?? ''} onChange={f('facturation_code_service')}
                    aide="Code attendu par le portail de facturation." />
                </div>
              </div>
            )}

            <div className="flex justify-end gap-3 px-6 py-4 border-t border-gray-100 sticky bottom-0 bg-white">
              <button onClick={() => setModal(null)} className="px-4 py-2 text-sm text-gray-500 hover:text-gray-700">Annuler</button>
              <button onClick={save} disabled={!form.code || !form.nom || createMut.isPending || updateMut.isPending}
                className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-60">
                <Check size={14} /> Enregistrer
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

/** Correspondants, plages d'adresses et imprimantes d'une bibliothèque. */
function ComplementsSite({ site, retour }: { site: Site; retour: () => void }) {
  const [onglet, setOnglet] = useState('contacts')
  return (
    <div className="p-8 max-w-3xl">
      <button onClick={retour} className="flex items-center gap-1 text-sm text-gray-500 hover:text-primary mb-4">
        <ArrowLeft size={14} /> Retour aux bibliothèques
      </button>
      <h1 className="text-2xl font-bold text-gray-900">{site.nom}</h1>
      <p className="text-sm text-gray-400 mt-0.5 mb-6">
        Correspondants par fonction, plages d'adresses réseau reconnues et imprimantes rattachées
      </p>
      <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
        <Onglets courant={onglet} sur={setOnglet} items={[
          { cle: 'contacts', label: 'Contacts', icone: <Users size={13} /> },
          { cle: 'plages', label: 'Plages d’adresses', icone: <Network size={13} /> },
          { cle: 'imprimantes', label: 'Imprimantes', icone: <Printer size={13} /> },
        ]} />
        {onglet === 'contacts' && <ContactsSite siteId={site.id} />}
        {onglet === 'plages' && <PlagesSite siteId={site.id} />}
        {onglet === 'imprimantes' && <ImprimantesSite siteId={site.id} />}
      </div>
    </div>
  )
}

/** Fabrique les trois listes filles, qui partagent le même cycle de vie. */
function useListeFille<T>(siteId: number, chemin: string, cle: string) {
  const qc = useQueryClient()
  const invalider = () => qc.invalidateQueries({ queryKey: [cle, siteId] })
  const { data = [] } = useQuery<T[]>({
    queryKey: [cle, siteId],
    queryFn: () => axios.get(`/api/sites/${siteId}/${chemin}`).then(r => r.data),
  })
  const creer = useMutation({
    mutationFn: (b: any) => axios.post(`/api/sites/${siteId}/${chemin}`, b),
    onSuccess: invalider,
  })
  const modifier = useMutation({
    mutationFn: ({ id, ...b }: any) => axios.put(`/api/sites/${siteId}/${chemin}/${id}`, b),
    onSuccess: invalider,
  })
  const supprimer = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/sites/${siteId}/${chemin}/${id}`),
    onSuccess: invalider,
  })
  return { data, creer, modifier, supprimer }
}

function Erreur({ de }: { de: any }) {
  const message = de?.response?.data?.detail
  if (!message) return null
  return <p role="alert" className="text-sm text-red-600 bg-red-50 rounded-lg px-3 py-2">{String(message)}</p>
}

function ContactsSite({ siteId }: { siteId: number }) {
  const uid = useId()
  const { data, creer, modifier, supprimer } = useListeFille<Contact>(siteId, 'contacts', 'site-contacts')
  const vide = { fonction: '', nom: '', email: '', telephone: '', note: '', position: 0, actif: true }
  const [form, setForm] = useState<any>(vide)
  const [edition, setEdition] = useState<number | null>(null)
  const enregistrer = () => {
    if (edition) modifier.mutate({ id: edition, ...form }, { onSuccess: () => { setForm(vide); setEdition(null) } })
    else creer.mutate(form, { onSuccess: () => setForm(vide) })
  }
  return (
    <div className="p-6 space-y-4">
      <p className="text-xs text-gray-500">
        Le correspondant se cherche par sa fonction : c'est elle qui reste quand la
        personne change de poste.
      </p>
      <ul className="divide-y divide-gray-100">
        {data.map(c => (
          <li key={c.id} className="py-2.5 flex items-start gap-3">
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium text-gray-900">
                {c.fonction}{!c.actif && <span className="ml-2 text-xs text-gray-400">(inactif)</span>}
              </p>
              <p className="text-xs text-gray-500">
                {[c.nom, c.email, c.telephone].filter(Boolean).join(' · ') || 'Poste vacant'}
              </p>
              {c.note && <p className="text-xs text-gray-400 mt-0.5">{c.note}</p>}
            </div>
            <button onClick={() => { setEdition(c.id); setForm({ ...c, actif: !!c.actif }) }}
              aria-label={`Modifier ${c.fonction}`} className="p-1.5 text-gray-400 hover:text-primary rounded"><Pencil size={13} /></button>
            <button onClick={() => supprimer.mutate(c.id)} aria-label={`Supprimer ${c.fonction}`}
              className="p-1.5 text-gray-400 hover:text-red-500 rounded"><Trash2 size={13} /></button>
          </li>
        ))}
        {data.length === 0 && <li className="py-3 text-sm text-gray-400">Aucun correspondant déclaré.</li>}
      </ul>
      <div className="border-t border-gray-100 pt-4 space-y-3">
        <h3 className="text-sm font-medium text-gray-700">{edition ? 'Modifier le correspondant' : 'Ajouter un correspondant'}</h3>
        <div className="grid grid-cols-2 gap-3">
          <Champ uid={uid} nom="fonction" label="Fonction *" value={form.fonction} onChange={v => setForm({ ...form, fonction: v })} placeholder="Responsable des acquisitions" />
          <Champ uid={uid} nom="nom" label="Nom" value={form.nom} onChange={v => setForm({ ...form, nom: v })} />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <Champ uid={uid} nom="email" label="Courriel" value={form.email} onChange={v => setForm({ ...form, email: v })} type="email" />
          <Champ uid={uid} nom="tel" label="Téléphone" value={form.telephone} onChange={v => setForm({ ...form, telephone: v })} />
        </div>
        <Champ uid={uid} nom="note" label="Note" value={form.note} onChange={v => setForm({ ...form, note: v })} />
        <label className="flex items-center gap-2 text-sm text-gray-600 cursor-pointer">
          <input type="checkbox" checked={form.actif} onChange={e => setForm({ ...form, actif: e.target.checked })} />
          Correspondant en fonction
        </label>
        <Erreur de={creer.error || modifier.error} />
        <div className="flex gap-2">
          <button onClick={enregistrer} disabled={form.fonction.trim().length < 2 || creer.isPending || modifier.isPending}
            className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-60">
            <Check size={14} /> {edition ? 'Enregistrer' : 'Ajouter'}
          </button>
          {edition && <button onClick={() => { setEdition(null); setForm(vide) }} className="px-4 py-2 text-sm text-gray-500 hover:text-gray-700">Annuler</button>}
        </div>
      </div>
    </div>
  )
}

function PlagesSite({ siteId }: { siteId: number }) {
  const uid = useId()
  const { data, creer, modifier, supprimer } = useListeFille<Plage>(siteId, 'plages-ip', 'site-plages')
  const vide = { cidr: '', libelle: '', usage_prevu: 'publique', note: '', actif: true }
  const [form, setForm] = useState<any>(vide)
  const [edition, setEdition] = useState<number | null>(null)
  const [essai, setEssai] = useState('')
  const [resultat, setResultat] = useState<any>(null)
  const enregistrer = () => {
    if (edition) modifier.mutate({ id: edition, ...form }, { onSuccess: () => { setForm(vide); setEdition(null) } })
    else creer.mutate(form, { onSuccess: () => setForm(vide) })
  }
  const tester = async () => {
    const r = await axios.get('/api/sites/reconnaissance', { params: { ip: essai } })
    setResultat(r.data)
  }
  return (
    <div className="p-6 space-y-4">
      <p className="text-xs text-gray-500">
        Une plage se note en CIDR. L'adresse d'un poste est acceptée et ramenée à son
        sous-réseau : « 193.51.24.17/24 » devient « 193.51.24.0/24 ».
      </p>
      <ul className="divide-y divide-gray-100">
        {data.map(p => (
          <li key={p.id} className="py-2.5 flex items-start gap-3">
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium text-gray-900 font-mono">
                {p.cidr}{!p.actif && <span className="ml-2 text-xs font-sans text-gray-400">(inactive)</span>}
              </p>
              <p className="text-xs text-gray-500">
                {[p.libelle, USAGES_PLAGE[p.usage_prevu]].filter(Boolean).join(' · ')}
              </p>
              {p.note && <p className="text-xs text-gray-400 mt-0.5">{p.note}</p>}
            </div>
            <button onClick={() => { setEdition(p.id); setForm({ ...p, actif: !!p.actif }) }}
              aria-label={`Modifier ${p.cidr}`} className="p-1.5 text-gray-400 hover:text-primary rounded"><Pencil size={13} /></button>
            <button onClick={() => supprimer.mutate(p.id)} aria-label={`Supprimer ${p.cidr}`}
              className="p-1.5 text-gray-400 hover:text-red-500 rounded"><Trash2 size={13} /></button>
          </li>
        ))}
        {data.length === 0 && <li className="py-3 text-sm text-gray-400">Aucune plage déclarée.</li>}
      </ul>
      <div className="border-t border-gray-100 pt-4 space-y-3">
        <h3 className="text-sm font-medium text-gray-700">{edition ? 'Modifier la plage' : 'Déclarer une plage'}</h3>
        <div className="grid grid-cols-2 gap-3">
          <Champ uid={uid} nom="cidr" label="Plage *" value={form.cidr} onChange={v => setForm({ ...form, cidr: v })} placeholder="193.51.24.0/24" />
          <Champ uid={uid} nom="libelle" label="Libellé" value={form.libelle} onChange={v => setForm({ ...form, libelle: v })} placeholder="Salle de lecture" />
        </div>
        <Selecteur uid={uid} nom="usage" label="Usage" value={form.usage_prevu} onChange={v => setForm({ ...form, usage_prevu: v })} options={USAGES_PLAGE} />
        <Champ uid={uid} nom="note" label="Note" value={form.note} onChange={v => setForm({ ...form, note: v })} />
        <label className="flex items-center gap-2 text-sm text-gray-600 cursor-pointer">
          <input type="checkbox" checked={form.actif} onChange={e => setForm({ ...form, actif: e.target.checked })} />
          Plage reconnue
        </label>
        <Erreur de={creer.error || modifier.error} />
        <div className="flex gap-2">
          <button onClick={enregistrer} disabled={!form.cidr.trim() || creer.isPending || modifier.isPending}
            className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-60">
            <Check size={14} /> {edition ? 'Enregistrer' : 'Ajouter'}
          </button>
          {edition && <button onClick={() => { setEdition(null); setForm(vide) }} className="px-4 py-2 text-sm text-gray-500 hover:text-gray-700">Annuler</button>}
        </div>
      </div>
      <div className="border-t border-gray-100 pt-4 space-y-2">
        <h3 className="text-sm font-medium text-gray-700">Vérifier une adresse</h3>
        <p className="text-xs text-gray-500">
          Rend la bibliothèque qu'une adresse désigne, toutes plages confondues. La
          déclaration la plus étroite l'emporte.
        </p>
        <div className="flex gap-2 items-end">
          <Champ uid={uid} nom="essai" label="Adresse à vérifier" value={essai} onChange={setEssai} placeholder="193.51.24.17" className="flex-1" />
          <button onClick={tester} disabled={!essai.trim()}
            className="px-4 py-2 border border-gray-200 rounded-lg text-sm hover:bg-gray-50 disabled:opacity-60">Vérifier</button>
        </div>
        {resultat && (
          <p className="text-sm bg-gray-50 rounded-lg px-3 py-2" role="status">
            {resultat.reconnue
              ? <>Reconnue : <strong>{resultat.site.nom}</strong> par la plage <span className="font-mono">{resultat.site.cidr}</span>{resultat.site.libelle ? ` (${resultat.site.libelle})` : ''}.</>
              : <>Aucune plage déclarée ne contient cette adresse.</>}
          </p>
        )}
      </div>
    </div>
  )
}

function ImprimantesSite({ siteId }: { siteId: number }) {
  const uid = useId()
  const { data, creer, modifier, supprimer } = useListeFille<Imprimante>(siteId, 'imprimantes', 'site-imprimantes')
  const vide = { nom: '', file_impression: '', usage_prevu: 'etiquettes', emplacement: '', adresse_ip: '', par_defaut: false, actif: true }
  const [form, setForm] = useState<any>(vide)
  const [edition, setEdition] = useState<number | null>(null)
  const parUsage = useMemo(() => {
    const g: Record<string, Imprimante[]> = {}
    data.forEach(i => { (g[i.usage_prevu] ||= []).push(i) })
    return g
  }, [data])
  const enregistrer = () => {
    if (edition) modifier.mutate({ id: edition, ...form }, { onSuccess: () => { setForm(vide); setEdition(null) } })
    else creer.mutate(form, { onSuccess: () => setForm(vide) })
  }
  return (
    <div className="p-6 space-y-4">
      <p className="text-xs text-gray-500">
        Le nom de file est celui que le poste expose au pilote d'impression. Une seule
        imprimante par défaut est retenue pour chaque usage.
      </p>
      {Object.entries(parUsage).map(([usage, liste]) => (
        <div key={usage}>
          <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-1">{USAGES_IMPRIMANTE[usage] ?? usage}</h3>
          <ul className="divide-y divide-gray-100">
            {liste.map(i => (
              <li key={i.id} className="py-2.5 flex items-start gap-3">
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium text-gray-900">
                    {i.nom}
                    {!!i.par_defaut && <span className="ml-2 text-xs text-primary bg-primary/10 px-2 py-0.5 rounded">par défaut</span>}
                    {!i.actif && <span className="ml-2 text-xs text-gray-400">(hors service)</span>}
                  </p>
                  <p className="text-xs text-gray-500 font-mono">{i.file_impression || 'file non renseignée'}</p>
                  {(i.emplacement || i.adresse_ip) && (
                    <p className="text-xs text-gray-400 mt-0.5">{[i.emplacement, i.adresse_ip].filter(Boolean).join(' · ')}</p>
                  )}
                </div>
                <button onClick={() => { setEdition(i.id); setForm({ ...i, par_defaut: !!i.par_defaut, actif: !!i.actif }) }}
                  aria-label={`Modifier ${i.nom}`} className="p-1.5 text-gray-400 hover:text-primary rounded"><Pencil size={13} /></button>
                <button onClick={() => supprimer.mutate(i.id)} aria-label={`Supprimer ${i.nom}`}
                  className="p-1.5 text-gray-400 hover:text-red-500 rounded"><Trash2 size={13} /></button>
              </li>
            ))}
          </ul>
        </div>
      ))}
      {data.length === 0 && <p className="text-sm text-gray-400">Aucune imprimante rattachée.</p>}
      <div className="border-t border-gray-100 pt-4 space-y-3">
        <h3 className="text-sm font-medium text-gray-700">{edition ? 'Modifier l’imprimante' : 'Rattacher une imprimante'}</h3>
        <div className="grid grid-cols-2 gap-3">
          <Champ uid={uid} nom="nom" label="Nom d'usage *" value={form.nom} onChange={v => setForm({ ...form, nom: v })} placeholder="Étiquettes banque 1" />
          <Champ uid={uid} nom="file" label="Nom de file" value={form.file_impression} onChange={v => setForm({ ...form, file_impression: v })} placeholder="ZDesigner-GK420d" />
        </div>
        <Selecteur uid={uid} nom="usage" label="Usage" value={form.usage_prevu} onChange={v => setForm({ ...form, usage_prevu: v })} options={USAGES_IMPRIMANTE} />
        <div className="grid grid-cols-2 gap-3">
          <Champ uid={uid} nom="emplacement" label="Emplacement" value={form.emplacement} onChange={v => setForm({ ...form, emplacement: v })} placeholder="Banque de prêt, rez-de-chaussée" />
          <Champ uid={uid} nom="ip" label="Adresse réseau" value={form.adresse_ip} onChange={v => setForm({ ...form, adresse_ip: v })} />
        </div>
        <label className="flex items-center gap-2 text-sm text-gray-600 cursor-pointer">
          <input type="checkbox" checked={form.par_defaut} onChange={e => setForm({ ...form, par_defaut: e.target.checked })} />
          Imprimante par défaut pour cet usage
        </label>
        <label className="flex items-center gap-2 text-sm text-gray-600 cursor-pointer">
          <input type="checkbox" checked={form.actif} onChange={e => setForm({ ...form, actif: e.target.checked })} />
          En service
        </label>
        <Erreur de={creer.error || modifier.error} />
        <div className="flex gap-2">
          <button onClick={enregistrer} disabled={!form.nom.trim() || creer.isPending || modifier.isPending}
            className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-60">
            <Check size={14} /> {edition ? 'Enregistrer' : 'Ajouter'}
          </button>
          {edition && <button onClick={() => { setEdition(null); setForm(vide) }} className="px-4 py-2 text-sm text-gray-500 hover:text-gray-700">Annuler</button>}
        </div>
      </div>
    </div>
  )
}
