import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import { CheckCircle2, Clock, Download, KeyRound, Monitor, Plus, Printer, RefreshCw, Save, Search, Trash2, Users, X, XCircle } from 'lucide-react'

// Écrans d'administration de l'espace public numérique : réglages, droits, lecteurs,
// impression et bilan d'utilisation. La page Kiosk.tsx les range dans ses onglets.

const erreurDe = (e: any) => e?.response?.data?.detail
  ? (typeof e.response.data.detail === 'string' ? e.response.data.detail : 'Valeur refusée')
  : 'Opération impossible'

function dureeLisible(minutes: number) {
  if (minutes < 60) return `${minutes} min`
  const reste = minutes % 60
  return `${Math.floor(minutes / 60)} h${reste ? ` ${String(reste).padStart(2, '0')}` : ''}`
}

function Message({ m }: { m: { ok: boolean; texte: string } | null }) {
  if (!m) return null
  return <p role="status" className={clsx('text-sm rounded-lg px-3 py-2', m.ok ? 'bg-green-50 text-green-800' : 'bg-red-50 text-red-700')}>{m.texte}</p>
}

function Bloc({ titre, aide, children }: { titre: string; aide?: string; children: React.ReactNode }) {
  return (
    <section className="bg-white rounded-xl border border-gray-100 p-5">
      <h3 className="text-sm font-semibold text-gray-800">{titre}</h3>
      {aide && <p className="text-xs text-gray-500 mt-1 mb-3">{aide}</p>}
      <div className={aide ? '' : 'mt-3'}>{children}</div>
    </section>
  )
}

function Champ({ libelle, aide, children }: { libelle: string; aide?: string; children: React.ReactNode }) {
  return (
    <label className="block text-xs font-medium text-gray-600">
      {libelle}
      <div className="mt-1 font-normal">{children}</div>
      {aide && <span className="block mt-1 font-normal text-gray-400">{aide}</span>}
    </label>
  )
}

// ══════════════════════════════════════════════════════════════════════════════
//  Réglages
// ══════════════════════════════════════════════════════════════════════════════

export function ReglagesTab() {
  const qc = useQueryClient()
  const { data } = useQuery<any>({ queryKey: ['kiosk-reglages'], queryFn: () => axios.get('/api/kiosk/reglages').then(r => r.data) })
  const [v, setV] = useState<Record<string, any>>({})
  const [message, setMessage] = useState<{ ok: boolean; texte: string } | null>(null)
  const [cle, setCle] = useState<string | null>(null)
  const [renouveler, setRenouveler] = useState(false)
  const [essai, setEssai] = useState<{ ok: boolean; texte: string } | null>(null)

  useEffect(() => { if (data) setV(data.valeurs) }, [data])
  const set = (cleReglage: string, valeur: any) => setV(ancien => ({ ...ancien, [cleReglage]: valeur }))

  const enregistrer = useMutation({
    mutationFn: (valeurs: Record<string, any>) => axios.put('/api/kiosk/reglages', { valeurs }),
    onSuccess: () => { setMessage({ ok: true, texte: 'Réglages enregistrés.' }); qc.invalidateQueries({ queryKey: ['kiosk-reglages'] }) },
    onError: e => setMessage({ ok: false, texte: erreurDe(e) }),
  })
  const generer = useMutation({
    mutationFn: () => axios.post('/api/kiosk/cle-filtrage').then(r => r.data.cle),
    onSuccess: c => { setCle(c); setRenouveler(false); qc.invalidateQueries({ queryKey: ['kiosk-reglages'] }) },
  })
  const tester = useMutation({
    mutationFn: () => axios.post('/api/kiosk/impression/tester', { url: v.kiosk_impression_url }).then(r => r.data),
    onSuccess: r => setEssai({ ok: true, texte: `La file répond : ${r.nom || 'sans nom'}, ${r.etat}${r.message ? ` (${r.message})` : ''}. Rien n’a été imprimé.` }),
    onError: e => setEssai({ ok: false, texte: erreurDe(e) }),
  })

  if (!data || !Object.keys(v).length) return <p className="text-sm text-gray-400">Chargement…</p>

  const nombre = (cleReglage: string, props: any = {}) => (
    <input type="number" value={v[cleReglage]} onChange={e => set(cleReglage, e.target.value)} className="input w-full" {...props} />
  )
  const paliers = [
    { libelle: 'Forte affluence', minutes: 15 },
    { libelle: 'Affluence normale', minutes: 60 },
    { libelle: 'Faible affluence', minutes: 180 },
  ]

  return (
    <div className="space-y-5">
      {!data.module_actif && (
        <p className="text-sm bg-amber-50 border border-amber-200 text-amber-800 rounded-lg px-3 py-2">
          Le module reste coupé pour les postes et les lecteurs : activez-le dans Administration, Paramètres généraux.
        </p>
      )}
      <Message m={message} />

      <Bloc titre="Durée des sessions"
        aide="Le créneau courant vaut pour toute session ouverte sans durée précise. Changez-le en un geste selon l’affluence du moment : les sessions déjà ouvertes gardent leur fin.">
        <div className="flex flex-wrap gap-2 mb-4">
          {paliers.map(p => (
            <button key={p.minutes} type="button"
              className={clsx('px-3 py-1.5 rounded-lg border text-sm', Number(v.kiosk_duree_session) === p.minutes ? 'bg-primary text-white border-primary' : 'border-gray-200 text-gray-600 hover:border-primary/40')}
              onClick={() => { set('kiosk_duree_session', p.minutes); enregistrer.mutate({ kiosk_duree_session: p.minutes }) }}>
              {p.libelle} : {dureeLisible(p.minutes)}
            </button>
          ))}
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <Champ libelle="Créneau courant (minutes)">{nombre('kiosk_duree_session', { min: v.kiosk_duree_min, max: v.kiosk_duree_max })}</Champ>
          <Champ libelle="Durée la plus courte (minutes)">{nombre('kiosk_duree_min', { min: 1 })}</Champ>
          <Champ libelle="Durée la plus longue (minutes)">{nombre('kiosk_duree_max', { min: 1 })}</Champ>
        </div>
      </Bloc>

      <Bloc titre="Réservation des postes" aide="Le mode de chaque poste (libre accès, réservation, ou les deux) se choisit dans l’onglet Postes.">
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <Champ libelle="Réservation par les lecteurs">
            <select value={v.kiosk_resa_active} onChange={e => set('kiosk_resa_active', e.target.value)} className="input w-full">
              <option value="1">Ouverte</option>
              <option value="0">Fermée</option>
            </select>
          </Champ>
          <Champ libelle="Avance et retard admis (minutes)" aide="Passé ce retard, le créneau se libère.">{nombre('kiosk_resa_carence', { min: 0 })}</Champ>
          <Champ libelle="Réservation à l’avance (jours)">{nombre('kiosk_resa_horizon', { min: 0 })}</Champ>
          <Champ libelle="Créneaux par lecteur et par jour">{nombre('kiosk_resa_max_jour', { min: 1 })}</Champ>
        </div>
      </Bloc>

      <Bloc titre="Identification et heure">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <Champ libelle="Fuseau horaire"><input value={v.kiosk_fuseau} onChange={e => set('kiosk_fuseau', e.target.value)} className="input w-full" /></Champ>
          <Champ libelle="Échecs tolérés par carte en quinze minutes" aide="La même limite fait tomber un code saisi de travers.">{nombre('kiosk_tentatives_max', { min: 1 })}</Champ>
          <Champ libelle="Validité du code remis au lecteur (minutes)" aide="Session ouverte par un agent.">{nombre('kiosk_code_session_duree', { min: 1 })}</Champ>
          <Champ libelle="Validité du code d’enrôlement (minutes)" aide="Le temps d’aller jusqu’au poste.">{nombre('kiosk_code_enrolement_duree', { min: 1 })}</Champ>
          <Champ libelle="Profil sans âge ni catégorie" aide="Code d’un profil de l’onglet Droits."><input value={v.kiosk_profil_defaut} onChange={e => set('kiosk_profil_defaut', e.target.value)} className="input w-full" /></Champ>
        </div>
      </Bloc>

      <Bloc titre="Impression contingentée" aide="L’adresse désigne une file CUPS, jointe par le protocole IPP. Le contrôle interroge la file sans rien imprimer : seule une page imprimée prouve que l’imprimante fonctionne.">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
          <Champ libelle="Impression">
            <select value={v.kiosk_impression_active} onChange={e => set('kiosk_impression_active', e.target.value)} className="input w-full">
              <option value="0">Fermée</option>
              <option value="1">Ouverte</option>
            </select>
          </Champ>
          <Champ libelle="Adresse de la file" aide="Exemple : ipp://impression.local:631/printers/accueil">
            <input value={v.kiosk_impression_url} onChange={e => set('kiosk_impression_url', e.target.value)} className="input w-full font-mono" />
          </Champ>
          <Champ libelle="Utilisateur présenté à la file"><input value={v.kiosk_impression_utilisateur} onChange={e => set('kiosk_impression_utilisateur', e.target.value)} className="input w-full" /></Champ>
          <div className="self-end flex flex-wrap items-center gap-3">
            <button type="button" className="btn-secondary inline-flex items-center gap-2" disabled={!v.kiosk_impression_url || tester.isPending} onClick={() => { setEssai(null); tester.mutate() }}>
              <RefreshCw size={13} className={tester.isPending ? 'animate-spin' : ''} /> Interroger la file
            </button>
          </div>
        </div>
        <Message m={essai} />
        <div className="grid grid-cols-2 md:grid-cols-5 gap-4 mt-3">
          <Champ libelle="Crédits par page en noir">{nombre('kiosk_impression_cout_noir', { min: 0 })}</Champ>
          <Champ libelle="Crédits par page en couleur">{nombre('kiosk_impression_cout_couleur', { min: 0 })}</Champ>
          <Champ libelle="Dotation mensuelle" aide="Sauf catégorie qui en fixe une.">{nombre('kiosk_impression_dotation', { min: 0 })}</Champ>
          <Champ libelle="Taille maximale (Mo)" aide="15 Mo au plus.">{nombre('kiosk_impression_taille_max', { min: 1, max: 15 })}</Champ>
          <Champ libelle="Conservation (heures)">{nombre('kiosk_impression_conservation', { min: 1 })}</Champ>
        </div>
      </Bloc>

      <button className="btn-primary inline-flex items-center gap-2" onClick={() => enregistrer.mutate(v)} disabled={enregistrer.isPending}>
        <Save size={14} /> Enregistrer les réglages
      </button>

      <Bloc titre="Clé du serveur de filtrage" aide="Le proxy présente cette clé pour lire le profil à appliquer à chaque poste : elle ne donne accès à rien d’autre. Chaque poste a son propre secret, délivré à son enrôlement dans l’onglet Postes.">
        {cle ? (
          <div className="bg-amber-50 border border-amber-200 rounded-lg p-3">
            <p className="text-xs text-amber-800 mb-2">Notez cette clé maintenant : elle ne s’affichera plus, la base n’en garde qu’une empreinte. Portez-la dans <code>KIOSK_CLE_FILTRAGE</code> sur le serveur du proxy.</p>
            <code className="text-sm font-mono break-all select-all">{cle}</code>
          </div>
        ) : data.cle_filtrage_generee && !renouveler ? (
          <div className="flex flex-wrap items-center gap-3 text-sm text-gray-600">
            <CheckCircle2 size={15} className="text-green-600" /> Une clé est en service.
            <button className="btn-secondary inline-flex items-center gap-2" onClick={() => setRenouveler(true)}><KeyRound size={13} /> Renouveler</button>
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-3 text-sm">
            {renouveler && <span className="text-amber-800">L’ancienne clé cessera aussitôt de valoir : le proxy gardera sa dernière configuration jusqu’à la pose de la nouvelle.</span>}
            <button className="btn-primary inline-flex items-center gap-2" onClick={() => generer.mutate()}><KeyRound size={13} /> Générer la clé</button>
            {renouveler && <button className="btn-secondary" onClick={() => setRenouveler(false)}>Annuler</button>}
          </div>
        )}
      </Bloc>
    </div>
  )
}

// ══════════════════════════════════════════════════════════════════════════════
//  Droits : profils et catégories
// ══════════════════════════════════════════════════════════════════════════════

const PROFIL_VIDE = { code: '', libelle: '', age_min: '', age_max: '', severite: 10, categories_bloquees: '', acces: true, duree_max_minutes: '', pour_usager: true, pour_poste: true, sans_identification: false, actif: true, ordre: 10 }

export function DroitsTab() {
  const qc = useQueryClient()
  const { data: profils = [] } = useQuery<any[]>({ queryKey: ['kiosk-profils'], queryFn: () => axios.get('/api/kiosk/profils').then(r => r.data) })
  const { data: categories = [] } = useQuery<any[]>({ queryKey: ['kiosk-categories'], queryFn: () => axios.get('/api/kiosk/categories').then(r => r.data) })
  const [edition, setEdition] = useState<any | null>(null)
  const [suppression, setSuppression] = useState<any | null>(null)
  const [message, setMessage] = useState<{ ok: boolean; texte: string } | null>(null)

  const supprimer = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/kiosk/profils/${id}`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['kiosk-profils'] }); setSuppression(null) },
    onError: e => { setMessage({ ok: false, texte: erreurDe(e) }); setSuppression(null) },
  })

  return (
    <div className="space-y-5">
      <Message m={message} />
      <Bloc titre="Profils"
        aide="Le système retient pour chaque lecteur le profil posé sur sa fiche, sinon celui de son âge, sinon celui de sa catégorie. Sur un poste, le plus strict du lecteur et du poste s’applique, d’après la sévérité.">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-xs text-gray-500 text-left border-b border-gray-100">
              <tr>
                <th className="py-2 pr-3 font-medium">Profil</th><th className="py-2 pr-3 font-medium">Âge</th><th className="py-2 pr-3 font-medium">Accès</th>
                <th className="py-2 pr-3 font-medium">Durée maximale</th><th className="py-2 pr-3 font-medium">Sévérité</th><th className="py-2 pr-3 font-medium">Usage</th><th className="py-2 pr-3 font-medium">Catégories bloquées</th><th />
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-50">
              {profils.map(p => (
                <tr key={p.id} className={p.actif ? '' : 'opacity-50'}>
                  <td className="py-2 pr-3"><span className="font-medium text-gray-900">{p.libelle}</span><span className="block text-xs text-gray-400 font-mono">{p.code}</span></td>
                  <td className="py-2 pr-3 text-gray-600">{p.age_max != null ? (p.age_min ? `${p.age_min} à ${p.age_max} ans` : `Jusqu’à ${p.age_max} ans`) : p.age_min != null ? `${p.age_min} ans et plus` : ''}</td>
                  <td className="py-2 pr-3">{p.acces ? <CheckCircle2 size={14} className="text-green-600" aria-label="Autorisé" /> : <XCircle size={14} className="text-red-500" aria-label="Refusé" />}</td>
                  <td className="py-2 pr-3 text-gray-600">{p.duree_max_minutes ? dureeLisible(p.duree_max_minutes) : 'Sans plafond'}</td>
                  <td className="py-2 pr-3 text-gray-600">{p.severite}</td>
                  <td className="py-2 pr-3 text-gray-600 text-xs">{[p.pour_usager ? 'lecteur' : '', p.pour_poste ? 'poste' : ''].filter(Boolean).join(', ')}{p.sans_identification ? ', sans identification' : ''}</td>
                  <td className="py-2 pr-3 text-xs text-gray-500 max-w-xs truncate" title={p.categories_bloquees}>{p.categories_bloquees}</td>
                  <td className="py-2 text-right whitespace-nowrap">
                    <button className="text-xs text-primary hover:underline mr-3" onClick={() => setEdition({ ...p, age_min: p.age_min ?? '', age_max: p.age_max ?? '', duree_max_minutes: p.duree_max_minutes ?? '' })}>Modifier</button>
                    <button aria-label={`Supprimer ${p.libelle}`} className="text-gray-400 hover:text-red-600" onClick={() => setSuppression(p)}><Trash2 size={13} /></button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <button className="btn-secondary inline-flex items-center gap-2 mt-3" onClick={() => setEdition({ ...PROFIL_VIDE })}><Plus size={13} /> Ajouter un profil</button>
      </Bloc>

      <Bloc titre="Droits par catégorie d’abonné" aide="Laissez la durée vide pour suivre le réglage général, et la dotation vide pour suivre la dotation générale.">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-xs text-gray-500 text-left border-b border-gray-100">
              <tr>
                <th className="py-2 pr-3 font-medium">Catégorie</th><th className="py-2 pr-3 font-medium">Accès aux postes</th><th className="py-2 pr-3 font-medium">Durée maximale (min)</th>
                <th className="py-2 pr-3 font-medium">Minutes par jour</th><th className="py-2 pr-3 font-medium">Minutes par semaine</th><th className="py-2 pr-3 font-medium">Profil sans date de naissance</th><th className="py-2 pr-3 font-medium">Crédits par mois</th><th />
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-50">
              {categories.filter(c => c.actif !== 0).map(c => <LigneCategorie key={c.id} categorie={c} profils={profils} />)}
            </tbody>
          </table>
        </div>
      </Bloc>

      {edition && <ProfilModal profil={edition} onClose={() => setEdition(null)} />}
      {suppression && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50" onClick={() => setSuppression(null)}>
          <div role="dialog" aria-modal="true" className="bg-white rounded-2xl p-6 w-full max-w-sm shadow-2xl" onClick={e => e.stopPropagation()}>
            <h3 className="text-lg font-bold text-gray-900 mb-4">Supprimer le profil « {suppression.libelle} » ?</h3>
            <div className="flex gap-3">
              <button className="btn-secondary flex-1" onClick={() => setSuppression(null)}>Annuler</button>
              <button className="btn-primary flex-1" onClick={() => supprimer.mutate(suppression.id)}>Supprimer</button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

function LigneCategorie({ categorie, profils }: { categorie: any; profils: any[] }) {
  const qc = useQueryClient()
  const initial = () => ({
    kiosk_acces: !!categorie.kiosk_acces, kiosk_duree_max: categorie.kiosk_duree_max ?? '',
    minutes_internet_jour: categorie.minutes_internet_jour ?? 60, minutes_internet_semaine: categorie.minutes_internet_semaine ?? 300,
    kiosk_profil_defaut: categorie.kiosk_profil_defaut ?? '', kiosk_credits_mensuels: categorie.kiosk_credits_mensuels ?? '',
  })
  const [f, setF] = useState(initial)
  const [etat, setEtat] = useState<string | null>(null)
  const enregistrer = useMutation({
    mutationFn: () => axios.put(`/api/kiosk/categories/${categorie.id}`, {
      ...f,
      kiosk_duree_max: f.kiosk_duree_max === '' ? null : Number(f.kiosk_duree_max),
      kiosk_credits_mensuels: f.kiosk_credits_mensuels === '' ? null : Number(f.kiosk_credits_mensuels),
      kiosk_profil_defaut: f.kiosk_profil_defaut || null,
      minutes_internet_jour: Number(f.minutes_internet_jour), minutes_internet_semaine: Number(f.minutes_internet_semaine),
    }),
    onSuccess: () => { setEtat('Enregistré'); qc.invalidateQueries({ queryKey: ['kiosk-categories'] }) },
    onError: e => setEtat(erreurDe(e)),
  })
  const num = (cle: 'kiosk_duree_max' | 'minutes_internet_jour' | 'minutes_internet_semaine' | 'kiosk_credits_mensuels') => (
    <input type="number" min={0} aria-label={`${cle} de ${categorie.nom}`} value={f[cle]} onChange={e => setF(a => ({ ...a, [cle]: e.target.value }))} className="input w-24" />
  )
  return (
    <tr>
      <td className="py-2 pr-3 font-medium text-gray-900">{categorie.nom}</td>
      <td className="py-2 pr-3"><input type="checkbox" aria-label={`Accès de ${categorie.nom}`} checked={f.kiosk_acces} onChange={e => setF(a => ({ ...a, kiosk_acces: e.target.checked }))} /></td>
      <td className="py-2 pr-3">{num('kiosk_duree_max')}</td>
      <td className="py-2 pr-3">{num('minutes_internet_jour')}</td>
      <td className="py-2 pr-3">{num('minutes_internet_semaine')}</td>
      <td className="py-2 pr-3">
        <select aria-label={`Profil de ${categorie.nom}`} value={f.kiosk_profil_defaut} onChange={e => setF(a => ({ ...a, kiosk_profil_defaut: e.target.value }))} className="input w-36">
          <option value="">Réglage général</option>
          {profils.filter(p => p.pour_usager && p.actif).map(p => <option key={p.code} value={p.code}>{p.libelle}</option>)}
        </select>
      </td>
      <td className="py-2 pr-3">{num('kiosk_credits_mensuels')}</td>
      <td className="py-2 text-right whitespace-nowrap">
        <button className="btn-secondary text-xs" onClick={() => { setEtat(null); enregistrer.mutate() }}>Enregistrer</button>
        {etat && <span className="block text-xs text-gray-500 mt-1">{etat}</span>}
      </td>
    </tr>
  )
}

function ProfilModal({ profil, onClose }: { profil: any; onClose: () => void }) {
  const qc = useQueryClient()
  const [f, setF] = useState(profil)
  const set = (cle: string, valeur: any) => setF((a: any) => ({ ...a, [cle]: valeur }))
  const entier = (v: any) => (v === '' || v === null ? null : Number(v))
  const enregistrer = useMutation({
    mutationFn: () => {
      const corps = { ...f, age_min: entier(f.age_min), age_max: entier(f.age_max), duree_max_minutes: entier(f.duree_max_minutes),
        severite: Number(f.severite), ordre: Number(f.ordre), acces: !!f.acces, pour_usager: !!f.pour_usager, pour_poste: !!f.pour_poste,
        sans_identification: !!f.sans_identification, actif: !!f.actif }
      return f.id ? axios.put(`/api/kiosk/profils/${f.id}`, corps) : axios.post('/api/kiosk/profils', corps)
    },
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['kiosk-profils'] }); onClose() },
  })
  const texte = (cle: string, libelle: string, aide?: string, autres: any = {}) => (
    <Champ libelle={libelle} aide={aide}><input value={f[cle]} onChange={e => set(cle, e.target.value)} className="input w-full" {...autres} /></Champ>
  )
  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4" onClick={onClose}>
      <div role="dialog" aria-modal="true" className="bg-white rounded-2xl p-6 w-full max-w-lg shadow-2xl max-h-[90vh] overflow-y-auto" onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-bold text-gray-900">{f.id ? 'Modifier le profil' : 'Ajouter un profil'}</h3>
          <button onClick={onClose} aria-label="Fermer" className="text-gray-400 hover:text-gray-600"><X size={18} /></button>
        </div>
        <div className="grid grid-cols-2 gap-3">
          {texte('libelle', 'Libellé')}
          {texte('code', 'Code', 'Minuscules, sans accent. Il ne change plus ensuite.', { disabled: !!f.id })}
          {texte('age_min', 'Âge minimal', undefined, { type: 'number', min: 0 })}
          {texte('age_max', 'Âge maximal', undefined, { type: 'number', min: 0 })}
          {texte('duree_max_minutes', 'Durée maximale (minutes)', 'Vide : sans plafond propre.', { type: 'number', min: 1 })}
          {texte('severite', 'Sévérité', 'Le plus sévère du poste et du lecteur l’emporte.', { type: 'number' })}
          {texte('ordre', 'Rang d’affichage', undefined, { type: 'number' })}
        </div>
        <div className="mt-3">
          <Champ libelle="Catégories bloquées par le proxy" aide="Noms des listes, séparés par des virgules : adult, gambling, malware…">
            <textarea value={f.categories_bloquees} rows={3} onChange={e => set('categories_bloquees', e.target.value)} className="input w-full" />
          </Champ>
        </div>
        <div className="grid grid-cols-2 gap-2 mt-3 text-sm text-gray-700">
          {([['acces', 'Accès aux postes autorisé'], ['pour_usager', 'Applicable à un lecteur'], ['pour_poste', 'Applicable à un poste'], ['sans_identification', 'Poste sans identification (catalogue seul)'], ['actif', 'Profil actif']] as const).map(([cle, libelle]) => (
            <label key={cle} className="flex items-center gap-2"><input type="checkbox" checked={!!f[cle]} onChange={e => set(cle, e.target.checked)} /> {libelle}</label>
          ))}
        </div>
        {enregistrer.isError && <p className="bg-red-50 text-red-700 text-xs rounded-lg p-3 mt-3">{erreurDe(enregistrer.error)}</p>}
        <div className="flex gap-3 mt-5">
          <button className="btn-secondary flex-1" onClick={onClose}>Annuler</button>
          <button className="btn-primary flex-1" disabled={!f.libelle || !f.code || enregistrer.isPending} onClick={() => enregistrer.mutate()}>Enregistrer</button>
        </div>
      </div>
    </div>
  )
}

// ══════════════════════════════════════════════════════════════════════════════
//  Lecteurs : profil, quota, crédits
// ══════════════════════════════════════════════════════════════════════════════

export function LecteursTab() {
  const [recherche, setRecherche] = useState('')
  const [resultats, setResultats] = useState<any[]>([])
  const [choisi, setChoisi] = useState<any | null>(null)

  useEffect(() => {
    if (recherche.length < 2) { setResultats([]); return }
    const attente = setTimeout(() => {
      axios.get('/api/usagers', { params: { q: recherche, limit: 10 } })
        .then(r => setResultats(r.data.items || r.data || [])).catch(() => setResultats([]))
    }, 350)
    return () => clearTimeout(attente)
  }, [recherche])

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
      <div className="bg-white rounded-xl border border-gray-100 p-4">
        <div className="relative mb-3">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
          <input value={recherche} onChange={e => setRecherche(e.target.value)} aria-label="Rechercher un lecteur" placeholder="Nom ou numéro de carte" className="input pl-9 w-full" />
        </div>
        <ul className="space-y-1">
          {resultats.map(u => (
            <li key={u.id}>
              <button onClick={() => setChoisi(u)} className={clsx('w-full text-left px-3 py-2 rounded-lg hover:bg-gray-50', choisi?.id === u.id && 'bg-primary/5')}>
                <span className="text-sm font-medium text-gray-900">{u.prenom} {u.nom}</span>
                <span className="block text-xs text-gray-400">{u.numero}</span>
              </button>
            </li>
          ))}
        </ul>
      </div>
      <div className="lg:col-span-2">
        {choisi ? <FicheLecteur key={choisi.id} usagerId={choisi.id} /> : <p className="text-sm text-gray-400 p-4">Choisissez un lecteur pour voir son profil, son temps restant et ses crédits.</p>}
      </div>
    </div>
  )
}

const SOURCES: Record<string, string> = { fiche: 'posé sur la fiche', age: 'déduit de l’âge', categorie: 'donné par la catégorie', defaut: 'réglage général' }
const MOTIFS: Record<string, string> = { dotation: 'Dotation', debit: 'Impression', remboursement: 'Remboursement', ajustement: 'Ajustement' }

function FicheLecteur({ usagerId }: { usagerId: number }) {
  const qc = useQueryClient()
  const cle = ['kiosk-lecteur', usagerId]
  const { data } = useQuery<any>({ queryKey: cle, queryFn: () => axios.get(`/api/kiosk/lecteurs/${usagerId}`).then(r => r.data) })
  const { data: profils = [] } = useQuery<any[]>({ queryKey: ['kiosk-profils'], queryFn: () => axios.get('/api/kiosk/profils').then(r => r.data) })
  const [delta, setDelta] = useState('')
  const [commentaire, setCommentaire] = useState('')
  const [message, setMessage] = useState<{ ok: boolean; texte: string } | null>(null)

  const profil = useMutation({
    mutationFn: (code: string) => axios.put(`/api/kiosk/lecteurs/${usagerId}/profil`, { profil_code: code || null }),
    onSuccess: r => { qc.setQueryData(cle, r.data); setMessage({ ok: true, texte: 'Profil enregistré.' }) },
    onError: e => setMessage({ ok: false, texte: erreurDe(e) }),
  })
  const credits = useMutation({
    mutationFn: () => axios.post(`/api/kiosk/lecteurs/${usagerId}/credits`, { delta: Number(delta), commentaire: commentaire || null }),
    onSuccess: r => { qc.setQueryData(cle, r.data); setDelta(''); setCommentaire(''); setMessage({ ok: true, texte: 'Crédits mis à jour.' }) },
    onError: e => setMessage({ ok: false, texte: erreurDe(e) }),
  })
  if (!data) return <p className="text-sm text-gray-400 p-4">Chargement…</p>
  const d = data.droits

  return (
    <div className="space-y-4">
      <Message m={message} />
      <Bloc titre={`${d.prenom || ''} ${d.nom}`.trim()}>
        {!d.acces && <p className="text-sm text-red-700 bg-red-50 rounded-lg px-3 py-2 mb-3">{d.motif_refus}</p>}
        <dl className="grid grid-cols-2 md:grid-cols-4 gap-3 text-sm mb-4">
          <div><dt className="text-xs text-gray-400">Âge</dt><dd>{d.age ?? 'Non renseigné'}</dd></div>
          <div><dt className="text-xs text-gray-400">Catégorie</dt><dd>{d.categorie || 'Aucune'}</dd></div>
          <div><dt className="text-xs text-gray-400">Reste du jour</dt><dd>{data.quota.reste_jour} / {data.quota.limite_jour} min</dd></div>
          <div><dt className="text-xs text-gray-400">Reste de la semaine</dt><dd>{data.quota.reste_semaine} / {data.quota.limite_semaine} min</dd></div>
        </dl>
        <Champ libelle="Profil de ce lecteur" aide={`Actuellement : ${d.profil?.libelle || 'aucun'}, ${SOURCES[d.profil_source] || ''}.`}>
          <select value={d.profil_impose || ''} onChange={e => profil.mutate(e.target.value)} className="input w-full md:w-64">
            <option value="">Automatique (âge, puis catégorie)</option>
            {profils.filter(p => p.pour_usager && p.actif).map(p => <option key={p.code} value={p.code}>{p.libelle}</option>)}
          </select>
        </Champ>
      </Bloc>
      <Bloc titre="Crédits d’impression">
        <p className="text-2xl font-bold text-gray-900 mb-3">{data.solde_credits}</p>
        <p className="text-xs text-gray-500 mb-2">Un nombre négatif retire des crédits.</p>
        <form className="flex flex-wrap items-end gap-3 mb-4" onSubmit={e => { e.preventDefault(); credits.mutate() }}>
          <Champ libelle="Ajouter ou retirer"><input type="number" required value={delta} onChange={e => setDelta(e.target.value)} className="input w-28" /></Champ>
          <Champ libelle="Motif"><input value={commentaire} onChange={e => setCommentaire(e.target.value)} className="input w-56" /></Champ>
          <button type="submit" disabled={!delta || credits.isPending} className="btn-primary">Appliquer</button>
        </form>
        {data.mouvements.length > 0 && (
          <table className="w-full text-xs">
            <tbody className="divide-y divide-gray-50">
              {data.mouvements.map((m: any, i: number) => (
                <tr key={i}>
                  <td className={clsx('py-1.5 pr-3 font-semibold tabular-nums', m.delta > 0 ? 'text-green-600' : 'text-red-500')}>{m.delta > 0 ? `+${m.delta}` : m.delta}</td>
                  <td className="py-1.5 pr-3 text-gray-600">{MOTIFS[m.motif] || m.motif}</td>
                  <td className="py-1.5 pr-3 text-gray-500">{m.commentaire || ''}</td>
                  <td className="py-1.5 pr-3 text-gray-400">{m.agent || ''}</td>
                  <td className="py-1.5 text-gray-400 text-right">{new Date(m.created_at).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Bloc>
    </div>
  )
}

// ══════════════════════════════════════════════════════════════════════════════
//  Impression : travaux déposés
// ══════════════════════════════════════════════════════════════════════════════

const STATUTS_TRAVAIL: Record<string, { libelle: string; couleur: string }> = {
  en_attente: { libelle: 'En attente', couleur: 'bg-gray-100 text-gray-600' },
  envoi: { libelle: 'Envoi en cours', couleur: 'bg-blue-50 text-blue-700' },
  envoye: { libelle: 'Envoyé à la file', couleur: 'bg-blue-50 text-blue-700' },
  imprime: { libelle: 'Imprimé', couleur: 'bg-green-50 text-green-700' },
  erreur: { libelle: 'Échec', couleur: 'bg-red-50 text-red-700' },
  annule: { libelle: 'Retiré', couleur: 'bg-gray-100 text-gray-500' },
  expire: { libelle: 'Expiré', couleur: 'bg-amber-50 text-amber-700' },
}

export function ImpressionTab() {
  const qc = useQueryClient()
  const [statut, setStatut] = useState('')
  const [message, setMessage] = useState<{ ok: boolean; texte: string } | null>(null)
  const { data: travaux = [] } = useQuery<any[]>({
    queryKey: ['kiosk-travaux', statut],
    queryFn: () => axios.get('/api/kiosk/impression/travaux', { params: statut ? { statut } : {} }).then(r => r.data),
    refetchInterval: 30000,
  })
  const action = useMutation({
    mutationFn: ({ id, geste }: { id: number; geste: string }) => axios.post(`/api/kiosk/impression/travaux/${id}/${geste}`),
    onSuccess: () => { setMessage(null); qc.invalidateQueries({ queryKey: ['kiosk-travaux'] }) },
    onError: e => { setMessage({ ok: false, texte: erreurDe(e) }); qc.invalidateQueries({ queryKey: ['kiosk-travaux'] }) },
  })
  return (
    <div className="space-y-4">
      <Message m={message} />
      <div className="flex items-center gap-3">
        <select aria-label="Filtrer par état" value={statut} onChange={e => setStatut(e.target.value)} className="input w-auto">
          <option value="">Tous les états</option>
          {Object.entries(STATUTS_TRAVAIL).map(([code, s]) => <option key={code} value={code}>{s.libelle}</option>)}
        </select>
        <span className="text-xs text-gray-400">L’adresse de la file et le coût des pages se règlent dans l’onglet Réglages, les crédits d’un lecteur dans l’onglet Lecteurs.</span>
      </div>
      <div className="bg-white rounded-xl border border-gray-100 overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 border-b border-gray-100 text-xs text-gray-500 text-left">
            <tr>
              <th className="px-4 py-3 font-medium">Déposé le</th><th className="px-4 py-3 font-medium">Lecteur</th><th className="px-4 py-3 font-medium">Document</th>
              <th className="px-4 py-3 font-medium">Origine</th><th className="px-4 py-3 font-medium">Pages</th><th className="px-4 py-3 font-medium">Crédits</th><th className="px-4 py-3 font-medium">État</th><th />
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-50">
            {travaux.map(t => {
              const s = STATUTS_TRAVAIL[t.statut] || { libelle: t.statut, couleur: 'bg-gray-100 text-gray-600' }
              return (
                <tr key={t.id}>
                  <td className="px-4 py-2 text-xs text-gray-500 whitespace-nowrap">{new Date(t.created_at).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })}</td>
                  <td className="px-4 py-2"><span className="text-gray-900">{t.usager_prenom} {t.usager_nom}</span><span className="block text-xs text-gray-400">{t.usager_numero}</span></td>
                  <td className="px-4 py-2 text-gray-700 break-all">{t.nom_fichier}{t.erreur && <span className="block text-xs text-red-600">{t.erreur}</span>}</td>
                  <td className="px-4 py-2 text-xs text-gray-500">{t.origine === 'poste' ? (t.poste_nom || 'Poste') : 'Portail ou téléphone'}</td>
                  <td className="px-4 py-2 text-gray-600">{t.pages} × {t.copies}{t.couleur ? ', couleur' : ''}</td>
                  <td className="px-4 py-2 text-gray-600">{t.credits}</td>
                  <td className="px-4 py-2"><span className={clsx('text-xs px-2 py-0.5 rounded-full font-medium', s.couleur)}>{s.libelle}</span></td>
                  <td className="px-4 py-2 text-right whitespace-nowrap text-xs space-x-3">
                    {(t.statut === 'en_attente' || t.statut === 'erreur') && <>
                      <button className="text-primary hover:underline" onClick={() => action.mutate({ id: t.id, geste: 'lancer' })}>Imprimer</button>
                      <button className="text-red-600 hover:underline" onClick={() => action.mutate({ id: t.id, geste: 'annuler' })}>Retirer</button>
                    </>}
                    {t.statut === 'envoye' && <button className="text-primary hover:underline" onClick={() => action.mutate({ id: t.id, geste: 'actualiser' })}>Relire l’état</button>}
                  </td>
                </tr>
              )
            })}
            {travaux.length === 0 && <tr><td colSpan={8} className="px-4 py-8 text-center text-gray-400 text-sm"><Printer size={18} className="mx-auto mb-2" />Aucun document déposé.</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  )
}

// ══════════════════════════════════════════════════════════════════════════════
//  Bilan d'utilisation
// ══════════════════════════════════════════════════════════════════════════════

function Barres({ titre, lignes, cle, format }: { titre: string; lignes: any[]; cle: string; format?: (v: any) => string }) {
  const max = Math.max(1, ...lignes.map(l => l.sessions))
  return (
    <Bloc titre={titre}>
      {lignes.length === 0 ? <p className="text-sm text-gray-400">Aucune session sur cette période.</p> : (
        <ul className="space-y-1.5">
          {lignes.map(l => (
            <li key={String(l[cle])} className="flex items-center gap-2 text-xs">
              <span className="w-28 shrink-0 truncate text-gray-600" title={String(l[cle])}>{format ? format(l[cle]) : l[cle]}</span>
              <span className="flex-1 bg-gray-100 rounded h-3 overflow-hidden"><span className="block h-3 bg-primary/60 rounded" style={{ width: `${(l.sessions / max) * 100}%` }} /></span>
              <span className="w-32 shrink-0 text-right tabular-nums text-gray-500">{l.sessions} session{l.sessions > 1 ? 's' : ''}, {dureeLisible(l.minutes)}</span>
            </li>
          ))}
        </ul>
      )}
    </Bloc>
  )
}

function Tuile({ libelle, valeur, icone: Icone }: { libelle: string; valeur: string | number; icone: any }) {
  return (
    <div className="bg-white rounded-xl border border-gray-100 p-4 flex items-center gap-3">
      <Icone size={18} className="text-primary" aria-hidden />
      <div><p className="text-xl font-bold text-gray-900">{valeur}</p><p className="text-xs text-gray-400">{libelle}</p></div>
    </div>
  )
}

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
const LIBELLES_RESA: Record<string, string> = { confirmee: 'À venir', utilisee: 'Honorées', annulee: 'Annulées', expiree: 'Non honorées' }

export function BilanUsage({ sites }: { sites: { id: number; nom: string }[] }) {
  const aujourdhui = new Date()
  const [du, setDu] = useState(iso(new Date(aujourdhui.getTime() - 29 * 86400000)))
  const [au, setAu] = useState(iso(aujourdhui))
  const [site, setSite] = useState('')
  const params = { du, au, ...(site ? { site_id: site } : {}) }
  const { data, isError, error } = useQuery<any>({
    queryKey: ['kiosk-bilan', params],
    queryFn: () => axios.get('/api/kiosk/stats/usage', { params }).then(r => r.data),
    retry: false,
  })
  const exporter = async () => {
    const reponse = await axios.get('/api/kiosk/stats/usage.csv', { params, responseType: 'blob' })
    const url = URL.createObjectURL(reponse.data)
    const lien = document.createElement('a')
    lien.href = url
    lien.download = `epn-${du}-${au}.csv`
    lien.click()
    URL.revokeObjectURL(url)
  }
  return (
    <div className="space-y-5">
      <div className="bg-white rounded-xl border border-gray-100 p-4 flex flex-wrap items-end gap-4">
        <Champ libelle="Du"><input type="date" value={du} onChange={e => setDu(e.target.value)} className="input" /></Champ>
        <Champ libelle="Au"><input type="date" value={au} onChange={e => setAu(e.target.value)} className="input" /></Champ>
        <Champ libelle="Site">
          <select value={site} onChange={e => setSite(e.target.value)} className="input">
            <option value="">Tous les sites</option>
            {sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
          </select>
        </Champ>
        <button className="btn-secondary inline-flex items-center gap-2 ml-auto" onClick={exporter}><Download size={13} /> Exporter en CSV</button>
      </div>
      {isError && <p className="text-sm text-red-700">{erreurDe(error)}</p>}
      {data && (
        <>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <Tuile libelle="Sessions" valeur={data.sessions} icone={Monitor} />
            <Tuile libelle="Lecteurs distincts" valeur={data.lecteurs_distincts} icone={Users} />
            <Tuile libelle="Temps total" valeur={dureeLisible(data.minutes_totales)} icone={Clock} />
            <Tuile libelle="Durée moyenne" valeur={`${data.duree_moyenne} min`} icone={Clock} />
          </div>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <Barres titre="Fréquentation par heure" lignes={data.par_heure} cle="heure" format={h => `${h} h`} />
            <Barres titre="Par poste" lignes={data.par_poste} cle="poste" />
            <Barres titre="Par profil appliqué" lignes={data.par_profil} cle="profil" />
            <Barres titre="Par catégorie d’abonné" lignes={data.par_categorie} cle="categorie" />
            <Barres titre="Par jour" lignes={data.par_jour} cle="jour" format={j => new Date(j).toLocaleDateString('fr-FR')} />
            <Bloc titre="Réservations et impression">
              <dl className="grid grid-cols-2 gap-3 text-sm mb-4">
                {['utilisee', 'expiree', 'annulee', 'confirmee'].map(c => (
                  <div key={c}><dt className="text-xs text-gray-400">{LIBELLES_RESA[c]}</dt><dd className="font-semibold">{data.reservations[c] || 0}</dd></div>
                ))}
              </dl>
              <p className="text-xs text-gray-500 mb-1">Prolongations accordées : {dureeLisible(data.minutes_prolongees)}</p>
              {data.impressions.length === 0 ? <p className="text-xs text-gray-400">Aucun document déposé.</p> : (
                <ul className="text-xs text-gray-600 space-y-1">
                  {data.impressions.map((i: any) => (
                    <li key={i.statut}>{STATUTS_TRAVAIL[i.statut]?.libelle || i.statut} : {i.travaux} document{i.travaux > 1 ? 's' : ''}, {i.pages} page{i.pages > 1 ? 's' : ''}, {i.credits} crédits</li>
                  ))}
                </ul>
              )}
            </Bloc>
          </div>
        </>
      )}
    </div>
  )
}
