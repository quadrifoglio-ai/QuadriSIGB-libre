import { useEffect, useId, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { BookUser, Check, Loader2, Plug, Plus, Save, Trash2, X } from 'lucide-react'
import { demander, notifier } from '../lib/dialogue'

type Valeur = string | boolean
type Reglages = Record<string, Valeur>

interface Champ { cle: string; libelle: string; genre?: 'texte' | 'secret' | 'case' | 'zone' | 'choix'; options?: [string, string][] }

const CONNEXION: Champ[] = [
  { cle: 'ldap_actif', libelle: 'Connexion des agents par l\'annuaire', genre: 'case' },
  { cle: 'ldap_type', libelle: 'Nature de l\'annuaire', genre: 'choix', options: [['ldap', 'LDAP (OpenLDAP, 389 Directory…)'], ['active_directory', 'Active Directory']] },
  { cle: 'ldap_serveur', libelle: 'Serveur' },
  { cle: 'ldap_port', libelle: 'Port' },
  { cle: 'ldap_securite', libelle: 'Chiffrement de la liaison', genre: 'choix', options: [['ldaps', 'LDAPS (port 636 en général)'], ['starttls', 'StartTLS (port 389 en général)']] },
  { cle: 'ldap_verifier_certificat', libelle: 'Vérifier le certificat du serveur', genre: 'case' },
  { cle: 'ldap_ca_pem', libelle: 'Certificat de l\'autorité (PEM), si elle est interne', genre: 'zone' },
  { cle: 'ldap_delai_secondes', libelle: 'Délai d\'attente (secondes)' },
  { cle: 'ldap_bind_dn', libelle: 'Compte de service (nom distinctif)' },
  { cle: 'ldap_bind_password', libelle: 'Mot de passe du compte de service', genre: 'secret' },
]

const RECHERCHE: Champ[] = [
  { cle: 'ldap_base_dn', libelle: 'Base de recherche des agents' },
  { cle: 'ldap_filtre_utilisateur', libelle: 'Filtre de recherche ({login} = identifiant saisi)' },
  { cle: 'ldap_attr_login', libelle: 'Attribut de l\'identifiant de connexion' },
  { cle: 'ldap_attr_identifiant', libelle: 'Attribut immuable qui rattache le compte (entryUUID sous OpenLDAP, objectGUID sous Active Directory)' },
  { cle: 'ldap_attr_nom', libelle: 'Attribut du nom' },
  { cle: 'ldap_attr_prenom', libelle: 'Attribut du prénom' },
  { cle: 'ldap_attr_email', libelle: 'Attribut du courriel' },
  { cle: 'ldap_attr_groupes', libelle: 'Attribut des groupes de l\'entrée (memberOf)' },
  { cle: 'ldap_base_groupes', libelle: 'Base de recherche des groupes (si l\'entrée ne les liste pas)' },
  { cle: 'ldap_filtre_groupes', libelle: 'Filtre des groupes ({dn} = nom distinctif de la personne)' },
]

const COMPTES: Champ[] = [
  { cle: 'ldap_creer_comptes', libelle: 'Créer le compte du SIGB à la première connexion', genre: 'case' },
  { cle: 'ldap_maj_droits', libelle: 'Recopier à chaque connexion les droits du profil de ses groupes', genre: 'case' },
  { cle: 'ldap_profil_defaut', libelle: 'Code du profil attribué sans groupe correspondant (vide : refus)' },
  { cle: 'ldap_comptes_locaux', libelle: 'Les comptes créés dans le SIGB gardent leur mot de passe local', genre: 'case' },
  { cle: 'ldap_repli_injoignable', libelle: 'Annuaire injoignable : admettre le dernier mot de passe accepté par l\'annuaire', genre: 'case' },
  { cle: 'ldap_rattacher_existants', libelle: 'Rattacher à l\'annuaire un compte local de même identifiant', genre: 'case' },
]

const LECTEURS: Champ[] = [
  { cle: 'ldap_lecteurs_actif', libelle: 'Connexion des lecteurs au portail par l\'annuaire', genre: 'case' },
  { cle: 'ldap_lecteurs_base_dn', libelle: 'Base de recherche des lecteurs (vide : celle des agents)' },
  { cle: 'ldap_lecteurs_filtre', libelle: 'Filtre de recherche d\'un lecteur' },
  { cle: 'ldap_lecteurs_attr_carte', libelle: 'Attribut du numéro de carte' },
  { cle: 'ldap_lecteurs_rattacher_courriel', libelle: 'Rattacher par son courriel un lecteur que ni son entrée ni sa carte ne désignent (jamais une fiche déjà liée)', genre: 'case' },
  { cle: 'ldap_lecteurs_creer', libelle: 'Inscrire le lecteur inconnu à sa première connexion', genre: 'case' },
  { cle: 'ldap_lecteurs_site_id', libelle: 'Bibliothèque d\'inscription (numéro du site)' },
  { cle: 'ldap_lecteurs_abonnement_id', libelle: 'Type d\'abonnement attribué (numéro)' },
]

interface Correspondance { id: number; groupe: string; profil_id: number; priorite: number; actif: boolean; profil_nom?: string }
interface Profil { id: number; code: string; nom: string }
interface Etape { etape: string; ok: boolean; detail: string }

const champCss = 'w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/40'

function Bloc({ titre, champs, valeurs, changer }: { titre: string; champs: Champ[]; valeurs: Reglages; changer: (c: string, v: Valeur) => void }) {
  const uid = useId()
  return (
    <fieldset className="bg-white rounded-2xl border border-gray-200 p-5 space-y-3">
      <legend className="px-2 text-sm font-semibold text-gray-800">{titre}</legend>
      {champs.map(ch => {
        const id = `${uid}-${ch.cle}`
        const valeur = valeurs[ch.cle]
        if (ch.genre === 'case') return (
          <label key={ch.cle} htmlFor={id} className="flex items-start gap-2 text-sm text-gray-700 cursor-pointer">
            <input id={id} type="checkbox" checked={valeur === true} onChange={e => changer(ch.cle, e.target.checked)}
              className="mt-0.5 w-4 h-4 rounded border-gray-300 text-primary focus:ring-primary/40" />
            <span>{ch.libelle}</span>
          </label>
        )
        return (
          <div key={ch.cle}>
            <label htmlFor={id} className="block text-sm font-medium text-gray-700 mb-1">{ch.libelle}</label>
            {ch.genre === 'zone' ? (
              <textarea id={id} rows={4} value={String(valeur ?? '')} onChange={e => changer(ch.cle, e.target.value)}
                className={`${champCss} font-mono text-xs`} spellCheck={false} />
            ) : ch.genre === 'choix' ? (
              <select id={id} value={String(valeur ?? '')} onChange={e => changer(ch.cle, e.target.value)} className={champCss}>
                {ch.options!.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select>
            ) : (
              <input id={id} type={ch.genre === 'secret' ? 'password' : 'text'} value={String(valeur ?? '')}
                autoComplete={ch.genre === 'secret' ? 'new-password' : 'off'} spellCheck={false}
                onChange={e => changer(ch.cle, e.target.value)} className={champCss} />
            )}
          </div>
        )
      })}
    </fieldset>
  )
}

function Rattachement() {
  const uid = useId()
  const [r, setR] = useState({ cible: 'agent', fiche_id: '', identifiant: '', dn: '' })
  const envoyer = useMutation({
    mutationFn: () => axios.post('/api/admin/annuaire/rattachements', { ...r, fiche_id: Number(r.fiche_id) }),
    onSuccess: () => { notifier('Fiche rattachée à l\'entrée de l\'annuaire.', 'succes'); setR(x => ({ ...x, fiche_id: '', identifiant: '', dn: '' })) },
    onError: (e: any) => notifier(e?.response?.data?.detail ?? 'Rattachement impossible.', 'erreur'),
  })
  const detacher = useMutation({
    mutationFn: () => axios.delete(`/api/admin/annuaire/rattachements/${r.cible}/${Number(r.fiche_id)}`),
    onSuccess: () => notifier('Fiche détachée de l\'annuaire.', 'succes'),
    onError: (e: any) => notifier(e?.response?.data?.detail ?? 'Détachement impossible.', 'erreur'),
  })
  return (
    <section className="bg-white rounded-2xl border border-gray-200 p-5 space-y-3" aria-labelledby={`${uid}-rat`}>
      <h2 id={`${uid}-rat`} className="text-sm font-semibold text-gray-800">Rattacher une fiche à l'annuaire</h2>
      <p className="text-sm text-gray-600">Une fiche déjà marquée d'un nom distinctif ou d'un autre identifiant ne se rattache jamais seule à la connexion. On la rattache ici, avec l'identifiant immuable que donne l'essai de connexion.</p>
      <div className="grid sm:grid-cols-[9rem_8rem_1fr] gap-2">
        <div>
          <label htmlFor={`${uid}-c`} className="block text-xs font-medium text-gray-700 mb-1">Fiche</label>
          <select id={`${uid}-c`} value={r.cible} onChange={e => setR(x => ({ ...x, cible: e.target.value }))} className={champCss}>
            <option value="agent">Compte d'agent</option><option value="lecteur">Lecteur</option>
          </select>
        </div>
        <div>
          <label htmlFor={`${uid}-f`} className="block text-xs font-medium text-gray-700 mb-1">Numéro de fiche</label>
          <input id={`${uid}-f`} inputMode="numeric" value={r.fiche_id} onChange={e => setR(x => ({ ...x, fiche_id: e.target.value.replace(/\D/g, '') }))} className={champCss} />
        </div>
        <div>
          <label htmlFor={`${uid}-i`} className="block text-xs font-medium text-gray-700 mb-1">Identifiant immuable</label>
          <input id={`${uid}-i`} value={r.identifiant} onChange={e => setR(x => ({ ...x, identifiant: e.target.value }))} className={`${champCss} font-mono`} spellCheck={false} />
        </div>
      </div>
      <div>
        <label htmlFor={`${uid}-d`} className="block text-xs font-medium text-gray-700 mb-1">Nom distinctif, pour l'affichage (facultatif)</label>
        <input id={`${uid}-d`} value={r.dn} onChange={e => setR(x => ({ ...x, dn: e.target.value }))} className={champCss} spellCheck={false} />
      </div>
      <div className="flex gap-2">
        <button type="button" disabled={!r.fiche_id || !r.identifiant.trim() || envoyer.isPending} onClick={() => envoyer.mutate()}
          className="px-4 py-2 bg-primary text-white rounded-lg text-sm disabled:opacity-50">Rattacher</button>
        <button type="button" disabled={!r.fiche_id || detacher.isPending}
          onClick={async () => { if (await demander('Détacher cette fiche de l\'annuaire ?', 'Détacher')) detacher.mutate() }}
          className="px-4 py-2 border border-gray-300 rounded-lg text-sm disabled:opacity-50">Détacher</button>
      </div>
    </section>
  )
}

export default function AdminAnnuaire() {
  const uid = useId()
  const qc = useQueryClient()
  const { data } = useQuery({ queryKey: ['annuaire'], queryFn: () => axios.get('/api/admin/annuaire').then(r => r.data) })
  const { data: correspondances = [] } = useQuery<Correspondance[]>({
    queryKey: ['annuaire-correspondances'], queryFn: () => axios.get('/api/admin/annuaire/correspondances').then(r => r.data) })
  const { data: profils = [] } = useQuery<Profil[]>({
    queryKey: ['habilitations-profils'], queryFn: () => axios.get('/api/admin/habilitations/profils').then(r => r.data) })
  const { data: comptes = [] } = useQuery<any[]>({
    queryKey: ['annuaire-comptes'], queryFn: () => axios.get('/api/admin/annuaire/comptes').then(r => r.data) })

  const [valeurs, setValeurs] = useState<Reglages>({})
  useEffect(() => { if (data?.reglages) setValeurs(data.reglages) }, [data])
  const changer = (cle: string, v: Valeur) => setValeurs(ancien => ({ ...ancien, [cle]: v }))

  const appliquerModeleAd = () => {
    if (!data?.modele_active_directory) return
    setValeurs(ancien => ({ ...ancien, ...data.modele_active_directory, ldap_type: 'active_directory' }))
    notifier('Filtres et attributs d\'Active Directory proposés : vérifiez-les, puis enregistrez.', 'info')
  }

  const enregistrer = useMutation({
    mutationFn: () => { const { secret_defini, ...envoi } = valeurs; return axios.put('/api/admin/annuaire', envoi).then(r => r.data) },
    onSuccess: d => { setValeurs(d); qc.invalidateQueries({ queryKey: ['annuaire'] }); notifier('Réglages de l\'annuaire enregistrés.', 'succes') },
    onError: (e: any) => notifier(e?.response?.data?.detail ?? 'Enregistrement impossible.', 'erreur'),
  })

  const [essaiLogin, setEssaiLogin] = useState('')
  const [essaiMdp, setEssaiMdp] = useState('')
  const [etapes, setEtapes] = useState<Etape[] | null>(null)
  const tester = useMutation({
    mutationFn: () => { const { secret_defini, ...reglages } = valeurs
      return axios.post('/api/admin/annuaire/tester', { reglages, login: essaiLogin, mot_de_passe: essaiMdp }).then(r => r.data) },
    onSuccess: d => setEtapes(d.etapes),
    onError: (e: any) => notifier(e?.response?.data?.detail ?? 'Essai impossible.', 'erreur'),
  })

  const [nouvelle, setNouvelle] = useState({ groupe: '', profil_id: 0, priorite: 100 })
  const ajouter = useMutation({
    mutationFn: () => axios.post('/api/admin/annuaire/correspondances', { ...nouvelle, actif: true }),
    onSuccess: () => { setNouvelle({ groupe: '', profil_id: 0, priorite: 100 }); qc.invalidateQueries({ queryKey: ['annuaire-correspondances'] }) },
    onError: (e: any) => notifier(e?.response?.data?.detail ?? 'Ajout impossible.', 'erreur'),
  })
  const modifier = useMutation({
    mutationFn: (c: Correspondance) => axios.put(`/api/admin/annuaire/correspondances/${c.id}`,
      { groupe: c.groupe, profil_id: c.profil_id, priorite: c.priorite, actif: c.actif }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['annuaire-correspondances'] }),
    onError: (e: any) => notifier(e?.response?.data?.detail ?? 'Modification impossible.', 'erreur'),
  })
  const supprimer = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/admin/annuaire/correspondances/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['annuaire-correspondances'] }),
  })

  return (
    <div className="p-4 sm:p-8 max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
          <BookUser size={22} className="text-primary" aria-hidden="true" /> Annuaire LDAP ou Active Directory
        </h1>
        <p className="text-sm text-gray-600 mt-1">
          Les agents se connectent avec leur identifiant et leur mot de passe de l'annuaire de la collectivité.
          Leurs groupes décident du profil qu'ils reçoivent dans le SIGB. Les lecteurs peuvent aussi, sur option, se connecter au portail par l'annuaire.
        </p>
      </div>

      <div className="flex flex-wrap gap-2">
        <button type="button" onClick={appliquerModeleAd}
          className="px-3 py-2 text-sm rounded-lg border border-gray-300 hover:bg-gray-50">Proposer les réglages d'Active Directory</button>
      </div>

      <Bloc titre="Connexion au serveur" champs={CONNEXION} valeurs={valeurs} changer={changer} />
      <Bloc titre="Recherche des agents et de leurs groupes" champs={RECHERCHE} valeurs={valeurs} changer={changer} />
      <Bloc titre="Comptes du SIGB" champs={COMPTES} valeurs={valeurs} changer={changer} />
      <Bloc titre="Lecteurs du portail" champs={LECTEURS} valeurs={valeurs} changer={changer} />

      <div className="flex gap-2">
        <button type="button" onClick={() => enregistrer.mutate()} disabled={enregistrer.isPending}
          className="flex items-center gap-2 px-5 py-2.5 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-50">
          {enregistrer.isPending ? <Loader2 size={14} className="animate-spin" aria-hidden="true" /> : <Save size={14} aria-hidden="true" />} Enregistrer
        </button>
      </div>

      <section className="bg-white rounded-2xl border border-gray-200 p-5 space-y-3" aria-labelledby={`${uid}-essai`}>
        <h2 id={`${uid}-essai`} className="text-sm font-semibold text-gray-800">Tester la connexion</h2>
        <p className="text-sm text-gray-600">L'essai joue les réglages affichés, même non enregistrés. Sans identifiant, il vérifie la seule liaison du compte de service.</p>
        <div className="grid sm:grid-cols-2 gap-3">
          <div>
            <label htmlFor={`${uid}-el`} className="block text-sm font-medium text-gray-700 mb-1">Identifiant d'un agent</label>
            <input id={`${uid}-el`} value={essaiLogin} onChange={e => setEssaiLogin(e.target.value)} className={champCss} autoComplete="off" />
          </div>
          <div>
            <label htmlFor={`${uid}-em`} className="block text-sm font-medium text-gray-700 mb-1">Son mot de passe (facultatif)</label>
            <input id={`${uid}-em`} type="password" value={essaiMdp} onChange={e => setEssaiMdp(e.target.value)} className={champCss} autoComplete="new-password" />
          </div>
        </div>
        <button type="button" onClick={() => tester.mutate()} disabled={tester.isPending}
          className="flex items-center gap-2 px-4 py-2 rounded-lg text-sm border border-primary text-primary hover:bg-primary/5 disabled:opacity-50">
          {tester.isPending ? <Loader2 size={14} className="animate-spin" aria-hidden="true" /> : <Plug size={14} aria-hidden="true" />} Tester la connexion
        </button>
        {etapes && (
          <ol className="space-y-1 text-sm" aria-live="polite">
            {etapes.map((e, i) => (
              <li key={i} className={`flex gap-2 ${e.ok ? 'text-green-800' : 'text-red-800'}`}>
                {e.ok ? <Check size={16} aria-label="réussi" /> : <X size={16} aria-label="échec" />}
                <span><strong>{e.etape}</strong> : {e.detail}</span>
              </li>
            ))}
          </ol>
        )}
      </section>

      <section className="bg-white rounded-2xl border border-gray-200 p-5 space-y-3" aria-labelledby={`${uid}-corr`}>
        <h2 id={`${uid}-corr`} className="text-sm font-semibold text-gray-800">Groupes de l'annuaire et profils du SIGB</h2>
        <p className="text-sm text-gray-600">Un groupe se désigne par son nom distinctif complet ou par son seul nom commun. La première correspondance trouvée, par priorité croissante, donne le profil. Les profils se définissent à la page Habilitations.</p>
        <table className="w-full text-sm">
          <thead><tr className="text-left text-gray-600"><th className="py-1">Groupe</th><th>Profil</th><th>Priorité</th><th>Active</th><th><span className="sr-only">Actions</span></th></tr></thead>
          <tbody>
            {correspondances.map(c => (
              <tr key={c.id} className="border-t border-gray-100">
                <td className="py-1 pr-2 break-all">{c.groupe}</td>
                <td className="pr-2">
                  <select aria-label={`Profil du groupe ${c.groupe}`} value={c.profil_id} className="border border-gray-300 rounded px-2 py-1"
                    onChange={e => modifier.mutate({ ...c, profil_id: Number(e.target.value) })}>
                    {profils.map(p => <option key={p.id} value={p.id}>{p.nom}</option>)}
                  </select>
                </td>
                <td className="pr-2">
                  <input aria-label={`Priorité du groupe ${c.groupe}`} type="number" defaultValue={c.priorite} className="w-20 border border-gray-300 rounded px-2 py-1"
                    onBlur={e => Number(e.target.value) !== c.priorite && modifier.mutate({ ...c, priorite: Number(e.target.value) })} />
                </td>
                <td><input type="checkbox" aria-label={`Correspondance active pour ${c.groupe}`} checked={c.actif} onChange={e => modifier.mutate({ ...c, actif: e.target.checked })} /></td>
                <td>
                  <button type="button" aria-label={`Supprimer la correspondance ${c.groupe}`} className="p-1 text-red-700 hover:bg-red-50 rounded"
                    onClick={async () => { if (await demander(`Supprimer la correspondance du groupe « ${c.groupe} » ?`, 'Supprimer')) supprimer.mutate(c.id) }}>
                    <Trash2 size={15} aria-hidden="true" />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="grid sm:grid-cols-[1fr_12rem_6rem_auto] gap-2 items-end">
          <div>
            <label htmlFor={`${uid}-ng`} className="block text-xs font-medium text-gray-700 mb-1">Groupe</label>
            <input id={`${uid}-ng`} value={nouvelle.groupe} onChange={e => setNouvelle(n => ({ ...n, groupe: e.target.value }))}
              placeholder="cn=sigb-catalogueurs,ou=groupes,dc=example,dc=org" className={champCss} />
          </div>
          <div>
            <label htmlFor={`${uid}-np`} className="block text-xs font-medium text-gray-700 mb-1">Profil</label>
            <select id={`${uid}-np`} value={nouvelle.profil_id} onChange={e => setNouvelle(n => ({ ...n, profil_id: Number(e.target.value) }))} className={champCss}>
              <option value={0}>Choisir…</option>
              {profils.map(p => <option key={p.id} value={p.id}>{p.nom}</option>)}
            </select>
          </div>
          <div>
            <label htmlFor={`${uid}-npr`} className="block text-xs font-medium text-gray-700 mb-1">Priorité</label>
            <input id={`${uid}-npr`} type="number" value={nouvelle.priorite} onChange={e => setNouvelle(n => ({ ...n, priorite: Number(e.target.value) }))} className={champCss} />
          </div>
          <button type="button" disabled={!nouvelle.groupe.trim() || !nouvelle.profil_id || ajouter.isPending} onClick={() => ajouter.mutate()}
            className="flex items-center gap-1 px-3 py-2 bg-primary text-white rounded-lg text-sm disabled:opacity-50">
            <Plus size={14} aria-hidden="true" /> Ajouter
          </button>
        </div>
      </section>

      <Rattachement />

      <section className="bg-white rounded-2xl border border-gray-200 p-5" aria-labelledby={`${uid}-cpt`}>
        <h2 id={`${uid}-cpt`} className="text-sm font-semibold text-gray-800 mb-2">Comptes ouverts par l'annuaire</h2>
        {comptes.length === 0 ? <p className="text-sm text-gray-600">Aucun agent ne s'est encore connecté par l'annuaire.</p> : (
          <table className="w-full text-sm">
            <thead><tr className="text-left text-gray-600"><th className="py-1">Identifiant</th><th>Nom</th><th>Profil</th><th>Dernière connexion</th><th>État</th></tr></thead>
            <tbody>
              {comptes.map(c => (
                <tr key={c.id} className="border-t border-gray-100">
                  <td className="py-1">{c.login}</td><td>{c.prenom} {c.nom}</td><td>{c.profil_nom ?? '—'}</td>
                  <td>{c.ldap_synchro_le ? new Date(c.ldap_synchro_le.replace(' ', 'T')).toLocaleString('fr-FR') : '—'}</td>
                  <td>{c.actif ? 'ouvert' : 'désactivé'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  )
}
