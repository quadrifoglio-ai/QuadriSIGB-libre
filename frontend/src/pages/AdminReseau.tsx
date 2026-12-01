import { useEffect, useId, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import axios from 'axios'
import { Network, Plus, Pencil, Trash2, Check, X, Save, Barcode } from 'lucide-react'
import { ValeurExemplaire } from '../hooks/useStatutsExemplaire'
import { useSite } from '../contexts/SiteContext'
import { notifier } from '../lib/dialogue'
import { messageErreur } from '../lib/acquisitions'

interface Reglages {
  acquisitions_mode: string; usagers_visibilite: string; cartes_mode: string
  quota_pret: number; comptes_limites: number
}
interface Apercu { mode: string; numeros_retires: number; lecteurs: number; droits_conserves: number }
interface Ecarts { total: number; lignes: { exemplaire_id: number; notice_id: number; code_barres: string; cote: string | null; site_nom: string; prefixe: string }[] }

const INPUT = 'w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30'
const detail = (e: any) => e?.response?.data?.detail ?? "L'opération a échoué"

function Carte({ titre, children }: { titre: string; children: React.ReactNode }) {
  return (
    <section className="bg-white rounded-xl shadow-card p-6 space-y-4">
      <h2 className="font-semibold text-gray-900">{titre}</h2>
      {children}
    </section>
  )
}

function ReglagesReseau() {
  const uid = useId()
  const qc = useQueryClient()
  const { reloadSites } = useSite()
  const { data } = useQuery<Reglages>({
    queryKey: ['reseau-reglages'],
    queryFn: () => axios.get('/api/reseau/reglages').then(r => r.data),
  })
  const [form, setForm] = useState({ acquisitions_mode: 'autonome', usagers_visibilite: 'reseau', quota_pret: 0 })
  const [message, setMessage] = useState('')
  useEffect(() => {
    if (data) setForm({ acquisitions_mode: data.acquisitions_mode, usagers_visibilite: data.usagers_visibilite, quota_pret: data.quota_pret })
  }, [data])

  const enregistrer = useMutation({
    mutationFn: () => axios.put('/api/reseau/reglages', form),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['reseau-reglages'] }); reloadSites(); setMessage('Réglages enregistrés.') },
    onError: e => setMessage(detail(e)),
  })

  return (
    <Carte titre="Réglages généraux">
      <p className="text-sm text-gray-500">
        {data?.comptes_limites
          ? `${data.comptes_limites} compte(s) sont limités à leurs bibliothèques. `
          : "Aucun compte n'est encore limité : tous les agents couvrent le réseau. "}
        La liste se règle sur la fiche de chaque <Link to="/admin/utilisateurs" className="text-primary underline">utilisateur</Link> ou
        dans un <Link to="/admin/habilitations" className="text-primary underline">profil d'habilitation</Link>.
      </p>
      <div className="grid md:grid-cols-3 gap-4">
        <div>
          <label htmlFor={`${uid}-acq`} className="text-xs font-medium text-gray-600 block mb-1">Acquisitions</label>
          <select id={`${uid}-acq`} value={form.acquisitions_mode} className={INPUT}
            onChange={e => setForm(f => ({ ...f, acquisitions_mode: e.target.value }))}>
            <option value="autonome">Autonomes par bibliothèque</option>
            <option value="groupe">Gestion groupée</option>
          </select>
          <p className="text-[11px] text-gray-400 mt-1">
            Autonomes : budgets, comptes, fournisseurs et commandes restent invisibles des autres bibliothèques.
            Groupées : tout agent ayant accès aux acquisitions gère l'ensemble.
          </p>
        </div>
        <div>
          <label htmlFor={`${uid}-usa`} className="text-xs font-medium text-gray-600 block mb-1">Abonnés visibles d'un agent limité</label>
          <select id={`${uid}-usa`} value={form.usagers_visibilite} className={INPUT}
            onChange={e => setForm(f => ({ ...f, usagers_visibilite: e.target.value }))}>
            <option value="reseau">Tout le réseau</option>
            <option value="site">Ses bibliothèques seulement</option>
          </select>
          <p className="text-[11px] text-gray-400 mt-1">
            Dans les deux cas, un agent limité ne modifie que les lecteurs de ses bibliothèques.
          </p>
        </div>
        <div>
          <label htmlFor={`${uid}-quota`} className="text-xs font-medium text-gray-600 block mb-1">Quota de prêts du réseau</label>
          <input id={`${uid}-quota`} type="number" min={0} value={form.quota_pret} className={INPUT}
            onChange={e => setForm(f => ({ ...f, quota_pret: Number(e.target.value) }))} />
          <p className="text-[11px] text-gray-400 mt-1">
            Prêts simultanés d'un lecteur sur tout le réseau ; 0 pour aucun plafond. Un abonnement ou une règle peut préciser ce plafond.
            Le quota de chaque bibliothèque se règle sur sa <Link to="/admin/sites" className="text-primary underline">fiche</Link>.
          </p>
        </div>
      </div>
      <div className="flex items-center gap-3">
        <button onClick={() => enregistrer.mutate()} disabled={enregistrer.isPending}
          className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-50">
          <Save size={14} /> Enregistrer
        </button>
        {message && <span role="status" className="text-sm text-gray-500">{message}</span>}
      </div>
    </Carte>
  )
}

function ModeCartes() {
  const qc = useQueryClient()
  const { reloadSites } = useSite()
  const [message, setMessage] = useState('')
  const [confirmer, setConfirmer] = useState(false)
  const { data: apercu } = useQuery<Apercu>({
    queryKey: ['reseau-cartes-apercu'],
    queryFn: () => axios.get('/api/reseau/cartes-mode/apercu').then(r => r.data),
  })
  const changer = useMutation({
    mutationFn: (mode: string) => axios.post('/api/reseau/cartes-mode', { mode }),
    onSuccess: r => {
      qc.invalidateQueries({ queryKey: ['reseau-cartes-apercu'] }); qc.invalidateQueries({ queryKey: ['reseau-reglages'] })
      qc.invalidateQueries({ queryKey: ['cartes-lecteur'] }); reloadSites()
      setConfirmer(false)
      setMessage(`Mode enregistré. ${r.data.cartes_modifiees} carte(s) modifiée(s).`)
    },
    onError: e => setMessage(detail(e)),
  })
  const unique = apercu?.mode !== 'multiple'
  return (
    <Carte titre="Cartes de lecteur">
      <p className="text-sm text-gray-500">
        {unique
          ? "Le réseau fonctionne en carte unique : le numéro de la fiche vaut partout. Les droits et la cotisation peuvent rester différents d'une bibliothèque à l'autre."
          : "Le réseau fonctionne en réseau partiel : un lecteur tient une carte par bibliothèque, et une bibliothèque refuse le prêt à un lecteur rattaché ailleurs qui n'y a pas de carte."}
      </p>
      {unique ? (
        <button onClick={() => changer.mutate('multiple')} disabled={changer.isPending}
          className="px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-700 hover:bg-gray-50 disabled:opacity-50">
          Passer à une carte par bibliothèque
        </button>
      ) : confirmer ? (
        <div className="border border-amber-200 bg-amber-50 rounded-lg p-3 space-y-2">
          <p className="text-sm text-amber-900">
            {apercu?.numeros_retires ?? 0} numéro(s) de carte seront retirés pour {apercu?.lecteurs ?? 0} lecteur(s).
            Ces anciens numéros identifieront encore le lecteur. {apercu?.droits_conserves ?? 0} ligne(s) de droits et de cotisation
            restent en place, bibliothèque par bibliothèque. Un retour au mode précédent rétablit les numéros.
          </p>
          <div className="flex gap-2">
            <button onClick={() => changer.mutate('unique')} disabled={changer.isPending}
              className="px-3 py-1.5 bg-primary text-white rounded-lg text-sm font-medium disabled:opacity-50">Passer à la carte unique</button>
            <button onClick={() => setConfirmer(false)} className="px-3 py-1.5 text-sm text-gray-600">Renoncer</button>
          </div>
        </div>
      ) : (
        <button onClick={() => setConfirmer(true)}
          className="px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-700 hover:bg-gray-50">
          Évoluer vers la carte unique
        </button>
      )}
      {message && <p role="status" className="text-sm text-gray-500">{message}</p>}
    </Carte>
  )
}

const VALEUR_VIDE = { code: '', libelle: '', pretable: false, reservable: true, visible_portail: true, position: 100, actif: true }

function ReferentielExemplaire({ famille, titre, intro }: { famille: 'statut' | 'gestion'; titre: string; intro: string }) {
  const uid = useId()
  const qc = useQueryClient()
  const [edition, setEdition] = useState<'nouveau' | ValeurExemplaire | null>(null)
  const [form, setForm] = useState(VALEUR_VIDE)
  const [erreur, setErreur] = useState('')
  const [aSupprimer, setASupprimer] = useState<string | null>(null)
  const { data: valeurs = [] } = useQuery<ValeurExemplaire[]>({
    queryKey: ['valeurs-exemplaire', famille],
    queryFn: () => axios.get('/api/reseau/statuts-exemplaire', { params: { famille } }).then(r => r.data),
  })
  const rafraichir = () => qc.invalidateQueries({ queryKey: ['valeurs-exemplaire', famille] })
  const enregistrer = useMutation({
    mutationFn: () => edition === 'nouveau'
      ? axios.post('/api/reseau/statuts-exemplaire', { ...form, famille })
      : axios.put(`/api/reseau/statuts-exemplaire/${famille}/${(edition as ValeurExemplaire).code}`, { ...form, famille }),
    onSuccess: () => { rafraichir(); setEdition(null); setErreur('') },
    onError: e => setErreur(detail(e)),
  })
  const supprimer = useMutation({
    mutationFn: (code: string) => axios.delete(`/api/reseau/statuts-exemplaire/${famille}/${code}`),
    onSuccess: () => { rafraichir(); setASupprimer(null); setErreur('') },
    onError: e => { setErreur(detail(e)); setASupprimer(null) },
  })
  const ouvrir = (v: ValeurExemplaire) => {
    setForm({ code: v.code, libelle: v.libelle, pretable: v.pretable, reservable: v.reservable, visible_portail: v.visible_portail, position: v.position, actif: v.actif })
    setEdition(v); setErreur('')
  }
  const estStatut = famille === 'statut'
  const verrouPret = edition && edition !== 'nouveau' && estStatut && ['disponible', 'pretee', 'desherbee'].includes(edition.code)

  return (
    <Carte titre={titre}>
      <div className="flex items-start justify-between gap-4">
        <p className="text-sm text-gray-500 max-w-3xl">{intro}</p>
        <button onClick={() => { setForm(VALEUR_VIDE); setEdition('nouveau'); setErreur('') }}
          className="flex items-center gap-2 bg-primary text-white px-3 py-2 rounded-lg text-sm font-medium shrink-0">
          <Plus size={14} /> Ajouter
        </button>
      </div>
      {erreur && <p role="alert" className="text-sm text-red-600 bg-red-50 rounded-lg px-3 py-2">{erreur}</p>}
      {edition && (
        <div className="border border-gray-100 rounded-xl p-4 space-y-3 bg-gray-50/50">
          <div className="grid md:grid-cols-3 gap-3">
            <div>
              <label htmlFor={`${uid}-code`} className="text-xs font-medium text-gray-600 block mb-1">Code *</label>
              <input id={`${uid}-code`} value={form.code} disabled={edition !== 'nouveau'} className={INPUT}
                onChange={e => setForm(f => ({ ...f, code: e.target.value }))} placeholder="exposition" />
              <p className="text-[11px] text-gray-400 mt-1">Minuscules sans accent, chiffres et tirets bas. Il ne change plus ensuite.</p>
            </div>
            <div>
              <label htmlFor={`${uid}-lib`} className="text-xs font-medium text-gray-600 block mb-1">Libellé *</label>
              <input id={`${uid}-lib`} value={form.libelle} className={INPUT}
                onChange={e => setForm(f => ({ ...f, libelle: e.target.value }))} />
            </div>
            <div>
              <label htmlFor={`${uid}-pos`} className="text-xs font-medium text-gray-600 block mb-1">Position dans les listes</label>
              <input id={`${uid}-pos`} type="number" value={form.position} className={INPUT}
                onChange={e => setForm(f => ({ ...f, position: Number(e.target.value) }))} />
            </div>
          </div>
          <div className="flex flex-wrap gap-5 text-sm text-gray-700">
            {estStatut && (
              <>
                <label className="flex items-center gap-2 cursor-pointer">
                  <input type="checkbox" checked={form.pretable} disabled={!!verrouPret}
                    onChange={e => setForm(f => ({ ...f, pretable: e.target.checked }))} /> Autorise le prêt
                </label>
                <label className="flex items-center gap-2 cursor-pointer">
                  <input type="checkbox" checked={form.reservable}
                    onChange={e => setForm(f => ({ ...f, reservable: e.target.checked }))} /> Compte pour la réservation
                </label>
                <label className="flex items-center gap-2 cursor-pointer">
                  <input type="checkbox" checked={form.visible_portail}
                    onChange={e => setForm(f => ({ ...f, visible_portail: e.target.checked }))} /> Paraît au portail
                </label>
              </>
            )}
            <label className="flex items-center gap-2 cursor-pointer">
              <input type="checkbox" checked={form.actif}
                onChange={e => setForm(f => ({ ...f, actif: e.target.checked }))} /> Proposé à la saisie
            </label>
          </div>
          <div className="flex justify-end gap-2">
            <button onClick={() => setEdition(null)} className="px-3 py-2 text-sm text-gray-500">Annuler</button>
            <button onClick={() => enregistrer.mutate()} disabled={enregistrer.isPending || !form.code || !form.libelle}
              className="flex items-center gap-2 bg-primary text-white px-3 py-2 rounded-lg text-sm font-medium disabled:opacity-50">
              <Check size={14} /> Enregistrer
            </button>
          </div>
        </div>
      )}
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-xs text-gray-500 border-b border-gray-100">
            <tr>
              <th className="text-left py-2 pr-3 font-medium">Libellé</th>
              <th className="text-left py-2 pr-3 font-medium">Code</th>
              {estStatut && <th className="text-center py-2 pr-3 font-medium">Prêt</th>}
              {estStatut && <th className="text-center py-2 pr-3 font-medium">Réservation</th>}
              {estStatut && <th className="text-center py-2 pr-3 font-medium">Portail</th>}
              <th className="text-right py-2 pr-3 font-medium">Exemplaires</th>
              <th />
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-50">
            {valeurs.map(v => (
              <tr key={v.code} className={v.actif ? '' : 'opacity-50'}>
                <td className="py-2 pr-3 text-gray-800">{v.libelle}</td>
                <td className="py-2 pr-3 font-mono text-xs text-gray-500">{v.code}{v.systeme ? ' (logiciel)' : ''}</td>
                {estStatut && <td className="py-2 pr-3 text-center">{v.pretable ? <Check size={14} className="text-green-500 mx-auto" /> : <X size={14} className="text-gray-300 mx-auto" />}</td>}
                {estStatut && <td className="py-2 pr-3 text-center">{v.reservable ? <Check size={14} className="text-green-500 mx-auto" /> : <X size={14} className="text-gray-300 mx-auto" />}</td>}
                {estStatut && <td className="py-2 pr-3 text-center">{v.visible_portail ? <Check size={14} className="text-green-500 mx-auto" /> : <X size={14} className="text-gray-300 mx-auto" />}</td>}
                <td className="py-2 pr-3 text-right text-gray-500">{v.nb_exemplaires ?? 0}</td>
                <td className="py-2 text-right whitespace-nowrap">
                  <button onClick={() => ouvrir(v)} aria-label={`Modifier ${v.libelle}`} className="p-1.5 rounded text-gray-400 hover:text-primary hover:bg-primary/5"><Pencil size={13} /></button>
                  {!v.systeme && (aSupprimer === v.code ? (
                    <span className="inline-flex items-center gap-1">
                      <button onClick={() => supprimer.mutate(v.code)} className="text-xs text-red-600 font-medium px-2 py-1 rounded hover:bg-red-50">Confirmer</button>
                      <button onClick={() => setASupprimer(null)} aria-label="Renoncer" className="p-1 text-gray-400"><X size={13} /></button>
                    </span>
                  ) : (
                    <button onClick={() => setASupprimer(v.code)} aria-label={`Supprimer ${v.libelle}`} className="p-1.5 rounded text-gray-400 hover:text-red-500 hover:bg-red-50"><Trash2 size={13} /></button>
                  ))}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Carte>
  )
}

function StatutHorsSite() {
  const uid = useId()
  const qc = useQueryClient()
  const { data } = useQuery<Record<string, string>>({ queryKey: ['catalogue-reglages'], queryFn: () => axios.get('/api/catalogue/reglages').then(r => r.data) })
  const { data: statuts = [] } = useQuery<ValeurExemplaire[]>({
    queryKey: ['valeurs-exemplaire', 'statut'],
    queryFn: () => axios.get('/api/reseau/statuts-exemplaire', { params: { famille: 'statut' } }).then(r => r.data),
  })
  const enregistrer = useMutation({
    mutationFn: (valeur: string) => axios.put('/api/catalogue/reglages', { reglages: { statut_pret_hors_site: valeur } }),
    onSuccess: () => {
      notifier('Statut du prêt hors site enregistré.', 'succes')
      qc.invalidateQueries({ queryKey: ['catalogue-reglages'] }); qc.invalidateQueries({ queryKey: ['valeurs-exemplaire'] })
    },
    onError: e => notifier(messageErreur(e), 'erreur'),
  })
  if (!data) return null
  return (
    <Carte titre="Prêt hors de la bibliothèque d'appartenance">
      <p className="text-sm text-gray-500 mb-3">Le document prêté par une autre bibliothèque que la sienne affiche ce statut jusqu'à son retour. Il compte toujours comme prêté pour les quotas, les réservations et les statistiques. Un document rendu hors de sa bibliothèque passe au statut « En transit » vers sa destination.</p>
      <label htmlFor={`${uid}-s`} className="text-xs text-gray-500 block mb-1">Statut affiché</label>
      <select id={`${uid}-s`} value={data.statut_pret_hors_site ?? ''} onChange={e => enregistrer.mutate(e.target.value)} className="border border-gray-200 rounded-lg px-3 py-2 text-sm">
        <option value="">Aucun : le document reste « Prêtée »</option>
        {statuts.filter(s => s.actif && s.code !== 'pretee').map(s => <option key={s.code} value={s.code}>{s.libelle}</option>)}
      </select>
    </Carte>
  )
}

function EcartsCodesBarres() {
  const { data } = useQuery<Ecarts>({
    queryKey: ['reseau-ecarts-codes'],
    queryFn: () => axios.get('/api/reseau/code-barres/ecarts').then(r => r.data),
  })
  return (
    <Carte titre="Codes-barres hors préfixe">
      <p className="text-sm text-gray-500">
        Le préfixe de chaque bibliothèque se règle sur sa <Link to="/admin/sites" className="text-primary underline">fiche</Link>.
        Le logiciel contrôle tout code nouveau ou modifié. Un exemplaire déjà étiqueté garde son code et paraît ci-dessous.
      </p>
      {data?.total === 0 && <p className="text-sm text-gray-400 flex items-center gap-2"><Barcode size={15} /> Aucun écart.</p>}
      {!!data?.total && (
        <div className="overflow-x-auto">
          <p className="text-sm text-gray-700 mb-2">{data.total} exemplaire(s), dont les {data.lignes.length} premiers :</p>
          <table className="w-full text-sm">
            <thead className="text-xs text-gray-500 border-b border-gray-100">
              <tr>
                <th className="text-left py-2 pr-3 font-medium">Bibliothèque</th>
                <th className="text-left py-2 pr-3 font-medium">Préfixe attendu</th>
                <th className="text-left py-2 pr-3 font-medium">Code-barres</th>
                <th className="text-left py-2 font-medium">Cote</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-50">
              {data.lignes.map(l => (
                <tr key={l.exemplaire_id}>
                  <td className="py-2 pr-3 text-gray-700">{l.site_nom}</td>
                  <td className="py-2 pr-3 font-mono text-xs text-gray-500">{l.prefixe}</td>
                  <td className="py-2 pr-3 font-mono text-xs"><Link to={`/notices/${l.notice_id}`} className="text-primary underline">{l.code_barres}</Link></td>
                  <td className="py-2 text-gray-500">{l.cote ?? ''}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Carte>
  )
}

export default function AdminReseau() {
  return (
    <div className="p-8 max-w-5xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3"><Network size={24} className="text-primary" /> Fonctionnement du réseau</h1>
        <p className="text-sm text-gray-400 mt-0.5">Cloisonnement des bibliothèques, quotas, cartes, statuts et codes-barres</p>
      </div>
      <ReglagesReseau />
      <ModeCartes />
      <ReferentielExemplaire famille="statut" titre="Statuts d'exemplaire"
        intro="Le logiciel pose lui-même les statuts marqués « logiciel » au prêt, au retour et au transit : on peut en changer le libellé, pas les retirer. Les autres appartiennent à l'établissement. Un panier applique un statut à tout un lot, et la recherche d'exemplaires les filtre." />
      <ReferentielExemplaire famille="gestion" titre="Codes de gestion"
        intro="Qualifient un exemplaire sans changer sa disponibilité : abîmé, en reliure, à vérifier. Ils se posent à l'unité ou par panier et se recherchent comme les statuts." />
      <StatutHorsSite />
      <EcartsCodesBarres />
    </div>
  )
}
