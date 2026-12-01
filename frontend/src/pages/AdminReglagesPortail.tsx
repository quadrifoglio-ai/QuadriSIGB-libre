import { useEffect, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Plus, Save, Send, Settings, Trash2 } from 'lucide-react'
import { demander, notifier } from '../lib/dialogue'

const erreur = (e: any, defaut = "L'enregistrement a échoué.") => notifier(e?.response?.data?.detail || defaut, 'erreur')

type Champ = { cle: string; libelle: string; aide?: string; type?: 'oui_non' | 'nombre' | 'texte' | 'secret'; defaut?: string }
const GROUPES: { titre: string; champs: Champ[] }[] = [
  { titre: 'Articles', champs: [
    { cle: 'articles_actifs', libelle: 'Publier les articles sur le portail', type: 'oui_non', defaut: '1' },
    { cle: 'articles_validation_active', libelle: 'Exiger une validation avant publication', type: 'oui_non', defaut: '1' },
    { cle: 'articles_validation_nombre', libelle: 'Nombre de validations requises', type: 'nombre', defaut: '1' },
    { cle: 'articles_auteur_peut_valider', libelle: "L'auteur peut valider son propre article", type: 'oui_non', defaut: '0' },
  ] },
  { titre: 'Documents hébergés', champs: [
    { cle: 'cms_documents_extensions', libelle: 'Formats acceptés', aide: 'Séparés par des virgules, à choisir parmi : pdf, doc, docx, odt, xls, xlsx, ods, ppt, pptx, odp, txt, csv, jpg, jpeg, png, webp, gif, mp3, mp4, zip.' },
    { cle: 'cms_documents_taille_max_mo', libelle: 'Taille maximale par fichier (Mo)', type: 'nombre', defaut: '200' },
    { cle: 'cms_documents_quota_mo', libelle: 'Volume total alloué (Mo)', type: 'nombre', aide: '0 : sans limite.', defaut: '0' },
  ] },
  { titre: 'Recherche et notice', champs: [
    { cle: 'nouveautes_mois', libelle: 'Une nouveauté reste nouvelle pendant (mois)', type: 'nombre' },
    { cle: 'recherche_phonetique_active', libelle: 'Compléter les résultats par la recherche phonétique', type: 'oui_non', defaut: '1' },
    { cle: 'recherche_phonetique_seuil', libelle: 'Lancer la phonétique sous ce nombre de résultats', type: 'nombre' },
    { cle: 'reservation_exemplaire_active', libelle: 'Réserver sur un exemplaire précis', type: 'oui_non', defaut: '1' },
    { cle: 'reservation_choix_retrait', libelle: 'Choisir la bibliothèque de retrait', type: 'oui_non', defaut: '1' },
    { cle: 'suggestions_achat_actives', libelle: "Suggestions d'achat depuis le compte", type: 'oui_non', defaut: '1' },
    { cle: 'carte_services_active', libelle: 'Filtre par service sur la carte', type: 'oui_non', defaut: '1' },
  ] },
  { titre: 'Compte lecteur', champs: [
    { cle: 'historique_prets_actif', libelle: 'Afficher l\'historique des prêts', type: 'oui_non', defaut: '1' },
    { cle: 'lettre_information_active', libelle: "Proposer la lettre d'information", type: 'oui_non', defaut: '1' },
    { cle: 'alertes_echeance_jours', libelle: "Alerter sur l'accueil à tant de jours de l'échéance", type: 'nombre', defaut: '7' },
    { cle: 'prolongation_retard_interdite', libelle: 'Refuser la prolongation aux prêts en retard', type: 'oui_non', defaut: '1' },
    { cle: 'prolongation_reservation_interdite', libelle: 'Refuser la prolongation aux documents réservés', type: 'oui_non', defaut: '1' },
  ] },
  { titre: 'Sécurité des connexions', champs: [
    { cle: 'lecteur_verrou_seuil', libelle: 'Essais de code manqués avant de verrouiller la carte', type: 'nombre', aide: '0 : pas de verrou. Le compte se fait par carte, quelle que soit l\'adresse réseau.', defaut: '10' },
    { cle: 'lecteur_verrou_minutes', libelle: 'Durée du verrou de la carte (minutes)', type: 'nombre', aide: 'Une réinitialisation du mot de passe lève le verrou.', defaut: '15' },
    { cle: 'deconnexion_origines_admises', libelle: 'Sites admis après une déconnexion', aide: 'Origines séparées par des virgules, par exemple https://ent.exemple.fr. Une adresse absente de la liste, de PUBLIC_BASE_URL ou du registre CAS ne reçoit pas le visiteur.' },
  ] },
  { titre: 'Agenda', champs: [
    { cle: 'gac_url', libelle: "Adresse du module d'action culturelle (https)", aide: 'Réservé à l\'administrateur général : le jeton de passage de l\'agent part vers cette adresse.' },
    { cle: 'agenda_commentaires_actifs', libelle: 'Ouvrir les commentaires sur les événements', type: 'oui_non', defaut: '1' },
    { cle: 'agenda_champs_obligatoires', libelle: "Champs obligatoires de l'inscription", aide: 'Codes séparés par des virgules : nom, prenom, email, telephone, tranche_age. Chaque événement peut les remplacer.' },
  ] },
  { titre: 'Accessibilité et application', champs: [
    { cle: 'accessibilite_mode_actif', libelle: "Proposer l'affichage adapté sur toutes les pages", type: 'oui_non', defaut: '1' },
    { cle: 'version_allegee_active', libelle: 'Proposer la version allégée à bas débit', type: 'oui_non', defaut: '1' },
    { cle: 'accessibilite_declaration_date', libelle: "Date de la déclaration d'accessibilité", aide: 'En toutes lettres, par exemple 12 mars 2027. Sans date, la page publique ne la mentionne pas.' },
    { cle: 'accessibilite_contact', libelle: 'Adresse de contact pour signaler un problème d\'accessibilité' },
    { cle: 'pwa_notifications_actives', libelle: "Notifications de l'application", type: 'oui_non', defaut: '1' },
    { cle: 'web_push_contact', libelle: 'Adresse de contact annoncée aux services de notification' },
    { cle: 'web_push_hotes', libelle: 'Services de notification admis', aide: 'Noms de domaine séparés par des virgules. Sans cette liste, aucun appareil ne peut s\'abonner.' },
    { cle: 'portail_fuseau', libelle: 'Fuseau horaire du réseau', aide: 'Par exemple Europe/Paris. Il sert aux publications programmées et au statut ouvert ou fermé.' },
  ] },
]
const APIDAE: Champ[] = [
  { cle: 'apidae_url_recherche', libelle: 'Adresse de lecture (https)' },
  { cle: 'apidae_projet_id', libelle: 'Identifiant du projet' },
  { cle: 'apidae_cle_api', libelle: "Clé d'accès", type: 'secret' },
  { cle: 'apidae_selection_id', libelle: 'Identifiant de la sélection' },
  { cle: 'apidae_url_ecriture', libelle: "Adresse d'écriture (https)" },
  { cle: 'apidae_jeton_ecriture', libelle: "Jeton d'écriture", type: 'secret' },
]

function Formulaire({ groupes }: { groupes: { titre: string; champs: Champ[] }[] }) {
  const qc = useQueryClient()
  const { data } = useQuery<Record<string, string>>({ queryKey: ['portail-reglages'], queryFn: () => axios.get('/api/admin/portail/reglages').then(r => r.data) })
  const [valeurs, setValeurs] = useState<Record<string, string>>({})
  useEffect(() => { if (data) setValeurs(data) }, [data])
  async function enregistrer() {
    const cles = groupes.flatMap(g => g.champs.map(c => c.cle))
    const corps = Object.fromEntries(cles.filter(c => valeurs[c] !== undefined && valeurs[c] !== data?.[c]).map(c => [c, valeurs[c]]))
    try {
      await axios.put('/api/admin/portail/reglages', corps)
      qc.invalidateQueries({ queryKey: ['portail-reglages'] })
      qc.invalidateQueries({ queryKey: ['public-params'] })
      notifier('Réglages enregistrés.', 'succes')
    } catch (e) { erreur(e) }
  }
  const champ = 'border border-gray-300 rounded-lg px-3 py-2 text-sm w-full'
  return (
    <div className="space-y-5">
      {groupes.map(g => (
        <section key={g.titre} aria-label={g.titre} className="bg-white rounded-xl border border-gray-200 p-5">
          <h3 className="text-sm font-semibold text-gray-900 mb-3">{g.titre}</h3>
          <div className="grid md:grid-cols-2 gap-x-6 gap-y-3">
            {g.champs.map(c => c.type === 'oui_non' ? (
              <label key={c.cle} className="flex items-center gap-2 text-sm text-gray-800 self-center">
                <input type="checkbox" checked={(valeurs[c.cle] ?? c.defaut ?? '0') === '1'} onChange={e => setValeurs(v => ({ ...v, [c.cle]: e.target.checked ? '1' : '0' }))} />
                {c.libelle}
              </label>
            ) : (
              <label key={c.cle} className="text-xs font-medium text-gray-700 space-y-1 block">
                <span>{c.libelle}</span>
                <input type={c.type === 'nombre' ? 'number' : c.type === 'secret' ? 'password' : 'text'} min={0} autoComplete="off" value={valeurs[c.cle] ?? c.defaut ?? ''}
                  onChange={e => setValeurs(v => ({ ...v, [c.cle]: e.target.value }))} className={champ} />
                {c.aide && <span className="block font-normal text-gray-600">{c.aide}</span>}
              </label>
            ))}
          </div>
        </section>
      ))}
      <button onClick={enregistrer} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-primary text-white text-sm font-medium hover:bg-primary/90"><Save size={14} aria-hidden /> Enregistrer</button>
    </div>
  )
}

type Colonne = { cle: string; libelle: string; type?: 'texte' | 'nombre' | 'oui_non' | 'date' | 'couleur'; aide?: string }
const REFERENTIELS: { nom: string; titre: string; aide: string; cle?: string; colonnes: Colonne[] }[] = [
  { nom: 'categories', titre: "Catégories d'articles", aide: "Elles classent les articles et servent de filtre sur la page Actualités.", colonnes: [{ cle: 'libelle', libelle: 'Libellé' }, { cle: 'ordre', libelle: 'Ordre', type: 'nombre' }, { cle: 'actif', libelle: 'Actif', type: 'oui_non' }] },
  { nom: 'centres-interet', titre: "Centres d'intérêt", aide: "Le lecteur les coche dans son compte. La requête alimente ses suggestions de documents.", colonnes: [{ cle: 'libelle', libelle: 'Libellé' }, { cle: 'requete', libelle: 'Requête au catalogue' }, { cle: 'ordre', libelle: 'Ordre', type: 'nombre' }, { cle: 'actif', libelle: 'Actif', type: 'oui_non' }] },
  { nom: 'services', titre: 'Services des bibliothèques', aide: 'Cette liste nourrit le filtre de la carte. Chaque bibliothèque coche les siens dans l\'onglet Bibliothèques.', colonnes: [{ cle: 'libelle', libelle: 'Libellé' }, { cle: 'ordre', libelle: 'Ordre', type: 'nombre' }, { cle: 'actif', libelle: 'Actif', type: 'oui_non' }] },
  { nom: 'liens-enrichissement', titre: 'Liens vers des sites tiers', aide: 'Sur la notice, ces liens renvoient vers un site tiers (avis, fiche de film). Variables du modèle : {titre}, {auteur}, {isbn}. Aucun appel au site tiers ne part du portail.', colonnes: [{ cle: 'libelle', libelle: 'Libellé' }, { cle: 'url_modele', libelle: 'Modèle de lien (https)' }, { cle: 'types_doc', libelle: 'Types de document (vide : tous)' }, { cle: 'ordre', libelle: 'Ordre', type: 'nombre' }, { cle: 'actif', libelle: 'Actif', type: 'oui_non' }] },
  { nom: 'natures-medias', titre: 'Natures de média', aide: "Elles qualifient les vidéos, bandes-annonces et extraits d'une notice. Un média rapatrié porte la nature donnée par sa source si elle figure ici, sinon la nature par défaut de la source.", cle: 'code', colonnes: [{ cle: 'code', libelle: 'Code' }, { cle: 'libelle', libelle: 'Libellé' }, { cle: 'ordre', libelle: 'Ordre', type: 'nombre' }, { cle: 'actif', libelle: 'Actif', type: 'oui_non' }] },
  { nom: 'habillages', titre: 'Habillages événementiels', aide: 'Le temps de sa période, un habillage remplace les couleurs, la bannière et le logo du portail.', colonnes: [{ cle: 'nom', libelle: 'Nom' }, { cle: 'date_debut', libelle: 'Début', type: 'date' }, { cle: 'date_fin', libelle: 'Fin', type: 'date' }, { cle: 'couleur_primaire', libelle: 'Couleur principale', type: 'couleur' }, { cle: 'couleur_accent', libelle: "Couleur d'accent", type: 'couleur' }, { cle: 'banniere_url', libelle: 'Bannière (adresse)' }, { cle: 'logo_url', libelle: 'Logo (adresse)' }, { cle: 'actif', libelle: 'Actif', type: 'oui_non' }] },
  { nom: 'gabarits', titre: 'Gabarits de page', aide: 'Chaque page choisit son gabarit dans Pages.', cle: 'code', colonnes: [{ cle: 'code', libelle: 'Code' }, { cle: 'libelle', libelle: 'Libellé' }, { cle: 'largeur_max', libelle: 'Largeur maximale (px)', type: 'nombre' }, { cle: 'avec_sommaire', libelle: 'Sommaire', type: 'oui_non' }, { cle: 'ordre', libelle: 'Ordre', type: 'nombre' }, { cle: 'actif', libelle: 'Actif', type: 'oui_non' }] },
  { nom: 'modules-application', titre: "Modules de l'application", aide: 'Le lecteur choisit dans cette liste ceux qui paraissent dans sa barre sur téléphone.', cle: 'code', colonnes: [{ cle: 'code', libelle: 'Code' }, { cle: 'libelle', libelle: 'Libellé' }, { cle: 'chemin', libelle: 'Adresse (commence par /)' }, { cle: 'icone', libelle: 'Icône' }, { cle: 'ordre', libelle: 'Ordre', type: 'nombre' }, { cle: 'actif', libelle: 'Actif', type: 'oui_non' }, { cle: 'par_defaut', libelle: 'Par défaut', type: 'oui_non' }] },
]

function CelluleLigne({ colonne, valeur, poser, verrou }: { colonne: Colonne; valeur: any; poser: (v: any) => void; verrou?: boolean }) {
  const classe = 'border border-gray-300 rounded-lg px-2 py-1 text-sm w-full min-w-24 disabled:bg-gray-100'
  if (colonne.type === 'oui_non') return <input type="checkbox" aria-label={colonne.libelle} checked={!!Number(valeur)} onChange={e => poser(e.target.checked ? 1 : 0)} />
  if (colonne.type === 'date') return <input type="datetime-local" aria-label={colonne.libelle} value={valeur ? String(valeur).slice(0, 16) : ''} onChange={e => poser(e.target.value)} className={classe} />
  if (colonne.type === 'couleur') return <input type="color" aria-label={colonne.libelle} value={valeur || '#1d6a96'} onChange={e => poser(e.target.value)} className="w-10 h-7" />
  return <input type={colonne.type === 'nombre' ? 'number' : 'text'} aria-label={colonne.libelle} disabled={verrou} value={valeur ?? ''} onChange={e => poser(e.target.value)} className={classe} />
}

function Referentiel({ nom, titre, aide, cle = 'id', colonnes }: typeof REFERENTIELS[number]) {
  const qc = useQueryClient()
  const requete = ['portail-referentiel', nom]
  const { data: lignes = [] } = useQuery<any[]>({ queryKey: requete, queryFn: () => axios.get(`/api/admin/portail/referentiels/${nom}`).then(r => r.data) })
  const [brouillons, setBrouillons] = useState<Record<string, any>>({})
  const [nouvelle, setNouvelle] = useState<Record<string, any>>({ actif: 1 })
  const recharger = () => qc.invalidateQueries({ queryKey: requete })
  async function enregistrer(ligne: any) {
    const id = ligne[cle]
    try {
      await axios.put(`/api/admin/portail/referentiels/${nom}/${encodeURIComponent(id)}`, { ...ligne, ...brouillons[id] })
      setBrouillons(b => { const c = { ...b }; delete c[id]; return c })
      recharger()
    } catch (e) { erreur(e) }
  }
  async function ajouter() {
    try {
      await axios.post(`/api/admin/portail/referentiels/${nom}`, nouvelle)
      setNouvelle({ actif: 1 })
      recharger()
    } catch (e) { erreur(e, "L'ajout a échoué.") }
  }
  async function supprimer(ligne: any) {
    if (!await demander(`Supprimer « ${ligne.libelle ?? ligne.nom} » ?`, 'Supprimer')) return
    await axios.delete(`/api/admin/portail/referentiels/${nom}/${encodeURIComponent(ligne[cle])}`).catch(e => erreur(e, 'La suppression a échoué.'))
    recharger()
  }
  return (
    <section aria-label={titre} className="bg-white rounded-xl border border-gray-200 p-5">
      <h3 className="text-sm font-semibold text-gray-900">{titre}</h3>
      <p className="text-xs text-gray-600 mb-3">{aide}</p>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr className="text-left text-xs font-semibold text-gray-700">
            {colonnes.map(c => <th key={c.cle} scope="col" className="py-1 pr-2">{c.libelle}</th>)}
            <th scope="col" className="py-1"><span className="sr-only">Actions</span></th>
          </tr></thead>
          <tbody>
            {lignes.map(l => {
              const id = l[cle]
              const courante = { ...l, ...brouillons[id] }
              return (
                <tr key={id} className="border-t border-gray-50">
                  {colonnes.map(c => (
                    <td key={c.cle} className="py-1 pr-2">
                      <CelluleLigne colonne={c} valeur={courante[c.cle]} verrou={c.cle === cle}
                        poser={v => setBrouillons(b => ({ ...b, [id]: { ...b[id], [c.cle]: v } }))} />
                    </td>
                  ))}
                  <td className="py-1 whitespace-nowrap">
                    <button onClick={() => enregistrer(l)} disabled={!brouillons[id]} aria-label="Enregistrer la ligne" className="p-1.5 text-gray-600 hover:text-primary disabled:opacity-30"><Save size={14} aria-hidden /></button>
                    <button onClick={() => supprimer(l)} aria-label="Supprimer la ligne" className="p-1.5 text-gray-600 hover:text-red-700"><Trash2 size={14} aria-hidden /></button>
                  </td>
                </tr>
              )
            })}
            <tr className="border-t border-gray-200">
              {colonnes.map(c => (
                <td key={c.cle} className="py-1.5 pr-2">
                  <CelluleLigne colonne={c} valeur={nouvelle[c.cle]} poser={v => setNouvelle(n => ({ ...n, [c.cle]: v }))} />
                </td>
              ))}
              <td className="py-1.5"><button onClick={ajouter} aria-label="Ajouter la ligne" className="p-1.5 text-primary"><Plus size={15} aria-hidden /></button></td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  )
}

function Bibliotheques() {
  const qc = useQueryClient()
  const { data: fiches = [] } = useQuery<any[]>({ queryKey: ['portail-bibliotheques'], queryFn: () => axios.get('/api/admin/portail/bibliotheques').then(r => r.data) })
  const { data: services = [] } = useQuery<any[]>({ queryKey: ['portail-referentiel', 'services'], queryFn: () => axios.get('/api/admin/portail/referentiels/services').then(r => r.data) })
  const [brouillons, setBrouillons] = useState<Record<number, any>>({})
  const pose = (id: number, cle: string, valeur: any) => setBrouillons(b => ({ ...b, [id]: { ...b[id], [cle]: valeur } }))
  async function enregistrer(f: any) {
    const v = { ...f, ...brouillons[f.id] }
    try {
      await axios.put(`/api/admin/portail/bibliotheques/${f.id}`, { slug: v.slug ?? '', presentation: v.presentation || null, image_url: v.image_url || null, services: v.services ?? [] })
      setBrouillons(b => { const c = { ...b }; delete c[f.id]; return c })
      qc.invalidateQueries({ queryKey: ['portail-bibliotheques'] })
      notifier('Page de la bibliothèque enregistrée.', 'succes')
    } catch (e) { erreur(e) }
  }
  const champ = 'border border-gray-300 rounded-lg px-3 py-1.5 text-sm w-full'
  return (
    <div className="space-y-4">
      <p className="text-sm text-gray-700">Chaque bibliothèque dispose d'une adresse propre, référencée et reliée à la carte. Un agent habilité compose ses blocs depuis cette page, en mode édition.</p>
      {fiches.map(f => {
        const v = { ...f, ...brouillons[f.id] }
        return (
          <section key={f.id} aria-label={f.nom} className="bg-white rounded-xl border border-gray-200 p-5 space-y-3">
            <div className="flex items-center justify-between gap-3">
              <h3 className="text-sm font-semibold text-gray-900">{f.nom}</h3>
              {f.slug && <a href={`/bibliotheques/${f.slug}`} target="_blank" rel="noopener noreferrer" className="text-xs text-primary underline">Voir et composer la page<span className="sr-only"> (nouvel onglet)</span></a>}
            </div>
            <div className="grid md:grid-cols-2 gap-3">
              <label className="text-xs font-medium text-gray-700 space-y-1 block"><span>Adresse de la page : /bibliotheques/…</span><input value={v.slug ?? ''} onChange={e => pose(f.id, 'slug', e.target.value)} className={champ} /></label>
              <label className="text-xs font-medium text-gray-700 space-y-1 block"><span>Image (adresse)</span><input value={v.image_url ?? ''} onChange={e => pose(f.id, 'image_url', e.target.value)} className={champ} /></label>
            </div>
            <label className="text-xs font-medium text-gray-700 space-y-1 block"><span>Présentation</span><textarea rows={3} value={v.presentation ?? ''} onChange={e => pose(f.id, 'presentation', e.target.value)} className={champ} /></label>
            {services.length > 0 && (
              <fieldset><legend className="text-xs font-medium text-gray-700 mb-1">Services proposés</legend>
                <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-gray-800">
                  {services.map(s => (
                    <label key={s.id} className="flex items-center gap-1.5">
                      <input type="checkbox" checked={(v.services ?? []).includes(s.id)}
                        onChange={e => pose(f.id, 'services', e.target.checked ? [...(v.services ?? []), s.id] : (v.services ?? []).filter((x: number) => x !== s.id))} />
                      {s.libelle}
                    </label>
                  ))}
                </div>
              </fieldset>
            )}
            <button onClick={() => enregistrer(f)} disabled={!brouillons[f.id]} className="px-3 py-1.5 rounded-lg bg-primary text-white text-xs font-medium hover:bg-primary/90 disabled:opacity-40">Enregistrer</button>
          </section>
        )
      })}
    </div>
  )
}

const CONNECTEUR_VIDE = { nom: '', protocole: 'opds', url_recherche: '', logo_url: '', correspondance: '', mode_authentification: 'aucune', url_acces_modele: '', secret_partage: '', cle_acces: '', etat_deploiement: 'inclus', delai_secondes: 5, ordre: 0, actif: false }
const MODES: Record<string, string> = { aucune: 'Sans identification', cas: 'Serveur CAS du portail', carte: 'Numéro de carte transmis', url_signee: 'Adresse signée' }
const ETATS: Record<string, string> = { deploye: 'Déployé', inclus: 'Inclus', developpement: 'En développement' }

const SOURCE_VIDE = { libelle: '', url_modele: '', cle_acces: '', cle_entete: '', chemin_liste: '', champ_url: 'url', champ_titre: 'titre', champ_nature: '', nature_defaut: 'video', delai_secondes: 6, actif: true }

function SourcesMedias() {
  const qc = useQueryClient()
  const { data: sources = [] } = useQuery<any[]>({ queryKey: ['medias-sources'], queryFn: () => axios.get('/api/admin/portail/medias-sources').then(r => r.data) })
  const { data: natures = [] } = useQuery<{ code: string; libelle: string }[]>({ queryKey: ['medias-natures'], queryFn: () => axios.get('/api/notices/medias/natures').then(r => r.data) })
  const [edition, setEdition] = useState<any | null>(null)
  const recharger = () => qc.invalidateQueries({ queryKey: ['medias-sources'] })
  async function enregistrer(e: React.FormEvent) {
    e.preventDefault()
    const { id, ...corps } = edition
    try {
      if (id) await axios.put(`/api/admin/portail/medias-sources/${id}`, corps)
      else await axios.post('/api/admin/portail/medias-sources', corps)
      setEdition(null); recharger()
    } catch (err) { erreur(err) }
  }
  async function supprimer(s: any) {
    if (!await demander(`Retirer la source « ${s.libelle} » ? Les médias déjà rapatriés restent sur leurs notices.`, 'Retirer')) return
    await axios.delete(`/api/admin/portail/medias-sources/${s.id}`).catch(x => erreur(x, 'La suppression a échoué.'))
    recharger()
  }
  const champ = 'border border-gray-300 rounded-lg px-3 py-1.5 text-sm w-full'
  const etiquette = 'text-xs font-medium text-gray-700 space-y-1 block'
  const pose = (cle: string, valeur: unknown) => setEdition((x: any) => ({ ...x, [cle]: valeur }))
  return (
    <section aria-label="Sources de vidéos et d'extraits" className="bg-white rounded-xl border border-gray-200 p-5" data-testid="sources-medias">
      <div className="flex items-center justify-between gap-3 mb-1">
        <h3 className="text-sm font-semibold text-gray-900">Sources de vidéos et d'extraits</h3>
        <button onClick={() => setEdition({ ...SOURCE_VIDE })} className="inline-flex items-center gap-1 text-xs font-medium text-primary"><Plus size={13} aria-hidden /> Ajouter</button>
      </div>
      <p className="text-xs text-gray-600 mb-3">Une source est un service en https qui répond en JSON. Le produit ne contient aucune adresse ni aucune clé : le compte et la documentation viennent du fournisseur que la bibliothèque choisit. Le catalogueur rapatrie les médias depuis l'onglet Mise en valeur de la notice.</p>
      <ul className="divide-y divide-gray-100">
        {sources.map(s => (
          <li key={s.id} className="flex flex-wrap items-center gap-3 py-2 text-sm">
            <span className="font-medium text-gray-900 flex-1 min-w-40">{s.libelle} <span className="font-normal text-gray-600">· {s.actif ? 'active' : 'coupée'}{s.cle_acces ? ' · clé enregistrée' : ''}</span></span>
            <button onClick={() => setEdition(s)} className="text-xs text-primary underline">Modifier</button>
            <button onClick={() => supprimer(s)} className="text-xs text-red-700 underline">Retirer</button>
          </li>
        ))}
        {sources.length === 0 && <li className="text-sm text-gray-500 py-2">Aucune source déclarée : les catalogueurs saisissent les médias à la main.</li>}
      </ul>
      {edition && (
        <form onSubmit={enregistrer} className="grid sm:grid-cols-2 gap-3 mt-3 border-t border-gray-100 pt-3">
          <label className={etiquette}>Libellé<input required className={champ} value={edition.libelle} onChange={e => pose('libelle', e.target.value)} /></label>
          <label className={etiquette}>Clé d'accès, si le service en exige une<input type="password" autoComplete="new-password" className={champ} value={edition.cle_acces} onChange={e => pose('cle_acces', e.target.value)} /></label>
          <label className={etiquette}>En-tête qui porte la clé, si le service l'accepte (recommandé)<input className={champ} value={edition.cle_entete ?? ''} onChange={e => pose('cle_entete', e.target.value)} /></label>
          <label className={`${etiquette} sm:col-span-2`}>Modèle d'adresse (https). Variables : {'{isbn}'}, {'{ean}'}, {'{titre}'}, {'{auteur}'}, {'{cle}'}<input required className={champ} value={edition.url_modele} onChange={e => pose('url_modele', e.target.value)} /></label>
          <label className={etiquette}>Chemin de la liste dans la réponse (vide : la réponse elle-même)<input className={champ} value={edition.chemin_liste ?? ''} onChange={e => pose('chemin_liste', e.target.value)} /></label>
          <label className={etiquette}>Champ de l'adresse du média<input required className={champ} value={edition.champ_url} onChange={e => pose('champ_url', e.target.value)} /></label>
          <label className={etiquette}>Champ du titre<input className={champ} value={edition.champ_titre ?? ''} onChange={e => pose('champ_titre', e.target.value)} /></label>
          <label className={etiquette}>Champ de la nature<input className={champ} value={edition.champ_nature ?? ''} onChange={e => pose('champ_nature', e.target.value)} /></label>
          <label className={etiquette}>Nature par défaut<select className={champ} value={edition.nature_defaut} onChange={e => pose('nature_defaut', e.target.value)}>{natures.map(n => <option key={n.code} value={n.code}>{n.libelle}</option>)}</select></label>
          <label className={etiquette}>Délai de réponse, en secondes<input type="number" min={1} max={30} className={champ} value={edition.delai_secondes} onChange={e => pose('delai_secondes', Number(e.target.value))} /></label>
          <label className="text-sm text-gray-700 flex items-center gap-2"><input type="checkbox" checked={!!edition.actif} onChange={e => pose('actif', e.target.checked)} /> Source active</label>
          <div className="sm:col-span-2 flex gap-2">
            <button className="px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium">Enregistrer</button>
            <button type="button" onClick={() => setEdition(null)} className="px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-700">Annuler</button>
          </div>
        </form>
      )}
    </section>
  )
}

function Connecteurs() {
  const qc = useQueryClient()
  const { data: connecteurs = [] } = useQuery<any[]>({ queryKey: ['portail-connecteurs'], queryFn: () => axios.get('/api/admin/portail/connecteurs').then(r => r.data) })
  const [edition, setEdition] = useState<any | null>(null)
  const [bilan, setBilan] = useState<string | null>(null)
  const recharger = () => qc.invalidateQueries({ queryKey: ['portail-connecteurs'] })
  async function enregistrer(e: React.FormEvent) {
    e.preventDefault()
    const { id, created_at, updated_at, ...corps } = edition
    try {
      if (id) await axios.put(`/api/admin/portail/connecteurs/${id}`, { ...corps, actif: !!corps.actif })
      else await axios.post('/api/admin/portail/connecteurs', { ...corps, actif: !!corps.actif })
      setEdition(null); recharger()
    } catch (err) { erreur(err) }
  }
  async function essayer(id: number) {
    setBilan(null)
    try {
      const r = await axios.post(`/api/admin/portail/connecteurs/${id}/essai`, null, { params: { q: 'histoire' } })
      setBilan(r.data.ok ? `Le connecteur répond : ${r.data.nombre} résultat(s).` : `Le connecteur ne répond pas : ${r.data.erreur ?? 'erreur inconnue'}.`)
    } catch (err: any) { setBilan(err?.response?.data?.detail || "L'essai a échoué.") }
  }
  async function supprimer(c: any) {
    if (!await demander(`Supprimer le connecteur « ${c.nom} » ?`, 'Supprimer')) return
    await axios.delete(`/api/admin/portail/connecteurs/${c.id}`).catch(x => erreur(x, 'La suppression a échoué.'))
    recharger()
  }
  const champ = 'border border-gray-300 rounded-lg px-3 py-1.5 text-sm w-full'
  const etiquette = 'text-xs font-medium text-gray-700 space-y-1 block'
  const pose = (cle: string, valeur: unknown) => setEdition((x: any) => ({ ...x, [cle]: valeur }))
  return (
    <section aria-label="Connecteurs de ressources numériques" className="bg-white rounded-xl border border-gray-200 p-5">
      <div className="flex items-center justify-between gap-3 mb-1">
        <h3 className="text-sm font-semibold text-gray-900">Connecteurs de ressources numériques</h3>
        <button onClick={() => setEdition({ ...CONNECTEUR_VIDE })} className="inline-flex items-center gap-1 text-xs font-medium text-primary"><Plus size={13} aria-hidden /> Ajouter</button>
      </div>
      <p className="text-xs text-gray-600 mb-3">Un connecteur interroge une plateforme en https (OPDS, SRU ou JSON) lors de chaque recherche. Il demande le compte et l'adresse fournis par la plateforme.</p>
      <ul className="divide-y divide-gray-100">
        {connecteurs.map(c => (
          <li key={c.id} className="flex flex-wrap items-center gap-3 py-2 text-sm">
            <span className="font-medium text-gray-900 flex-1 min-w-40">{c.nom} <span className="font-normal text-gray-600">· {c.protocole.toUpperCase()} · {ETATS[c.etat_deploiement]} · {c.actif ? 'actif' : 'coupé'}</span></span>
            <button onClick={() => essayer(c.id)} className="text-xs text-primary underline">Essayer</button>
            <button onClick={() => setEdition(c)} className="text-xs text-primary underline">Modifier</button>
            <button onClick={() => supprimer(c)} className="text-xs text-red-700 underline">Supprimer</button>
          </li>
        ))}
        {connecteurs.length === 0 && <li className="py-2 text-sm text-gray-600">Aucun connecteur raccordé.</li>}
      </ul>
      {bilan && <p role="status" className="text-sm text-gray-900 mt-2">{bilan}</p>}
      {edition && (
        <form onSubmit={enregistrer} className="mt-4 border-t border-gray-100 pt-4 grid md:grid-cols-2 gap-3">
          <label className={etiquette}><span>Nom (obligatoire)</span><input required value={edition.nom} onChange={e => pose('nom', e.target.value)} className={champ} /></label>
          <label className={etiquette}><span>Protocole</span>
            <select value={edition.protocole} onChange={e => pose('protocole', e.target.value)} className={champ}><option value="opds">OPDS</option><option value="sru">SRU</option><option value="json">JSON</option></select></label>
          <label className={`${etiquette} md:col-span-2`}><span>Adresse de recherche en https, avec {'{q}'} ; variables facultatives {'{max}'} et {'{cle}'}</span>
            <input required value={edition.url_recherche} onChange={e => pose('url_recherche', e.target.value)} className={champ} /></label>
          {edition.protocole === 'json' && (
            <label className={`${etiquette} md:col-span-2`}><span>Correspondance des champs (objet JSON : resultats, titre, auteur, url, image, date, genre)</span>
              <textarea rows={3} value={edition.correspondance ?? ''} onChange={e => pose('correspondance', e.target.value)} className={`${champ} font-mono`} /></label>
          )}
          <label className={etiquette}><span>Logo (adresse)</span><input value={edition.logo_url ?? ''} onChange={e => pose('logo_url', e.target.value)} className={champ} /></label>
          <label className={etiquette}><span>Clé d'accès à la recherche</span><input type="password" autoComplete="off" value={edition.cle_acces ?? ''} onChange={e => pose('cle_acces', e.target.value)} className={champ} /></label>
          <label className={etiquette}><span>Accès du lecteur</span>
            <select value={edition.mode_authentification} onChange={e => pose('mode_authentification', e.target.value)} className={champ}>{Object.entries(MODES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
          <label className={etiquette}><span>Secret partagé (adresse signée)</span><input type="password" autoComplete="off" value={edition.secret_partage ?? ''} onChange={e => pose('secret_partage', e.target.value)} className={champ} /></label>
          <label className={`${etiquette} md:col-span-2`}><span>Modèle d'accès ; variables {'{carte}'}, {'{horodatage}'}, {'{signature}'}, {'{cible}'}</span><input value={edition.url_acces_modele ?? ''} onChange={e => pose('url_acces_modele', e.target.value)} className={champ} /></label>
          <label className={etiquette}><span>État à déclarer</span>
            <select value={edition.etat_deploiement} onChange={e => pose('etat_deploiement', e.target.value)} className={champ}>{Object.entries(ETATS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
          <label className={etiquette}><span>Délai de réponse (secondes, 15 au plus)</span><input type="number" min={1} max={15} value={edition.delai_secondes} onChange={e => pose('delai_secondes', Number(e.target.value))} className={champ} /></label>
          <label className="flex items-center gap-2 text-sm text-gray-800"><input type="checkbox" checked={!!edition.actif} onChange={e => pose('actif', e.target.checked)} /> Interroger ce connecteur à chaque recherche</label>
          <div className="md:col-span-2 flex gap-2">
            <button className="px-4 py-2 rounded-lg bg-primary text-white text-sm font-medium hover:bg-primary/90">Enregistrer</button>
            <button type="button" onClick={() => setEdition(null)} className="px-4 py-2 rounded-lg bg-gray-100 text-sm font-medium hover:bg-gray-200">Annuler</button>
          </div>
        </form>
      )}
    </section>
  )
}

function Lettres() {
  const qc = useQueryClient()
  const { data: lettres = [] } = useQuery<any[]>({ queryKey: ['portail-lettres'], queryFn: () => axios.get('/api/admin/portail/lettres').then(r => r.data) })
  async function envoyer(l: any) {
    if (!await demander(`Envoyer « ${l.sujet} » aux lecteurs abonnés ?`, 'Envoyer')) return
    try {
      const r = await axios.post(`/api/admin/portail/lettres/${l.id}/envoyer`)
      notifier(`${r.data.envoyes} courriel(s) envoyé(s) sur ${r.data.destinataires}.`, 'succes')
      qc.invalidateQueries({ queryKey: ['portail-lettres'] })
    } catch (err) { erreur(err, "L'envoi a échoué.") }
  }
  const champ = 'border border-gray-300 rounded-lg px-3 py-1.5 text-sm w-full'
  return (
    <div className="grid lg:grid-cols-2 gap-5">
      <section className="bg-white rounded-xl border border-gray-200 p-5 space-y-2">
        <h3 className="text-sm font-semibold text-gray-900">Nouvelle lettre d'information</h3>
        <p className="text-sm text-gray-600">La lettre se rédige dans l'outil de mailing : il réunit les centres d'intérêt, tous les autres critères, les images, les pièces jointes et les requêtes enregistrées.</p>
        <a href="/mailing" className="inline-block px-3 py-1.5 rounded-lg bg-primary text-white text-sm">Ouvrir le mailing</a>
      </section>
      <section aria-label="Lettres" className="bg-white rounded-xl border border-gray-200 p-5">
        <h3 className="text-sm font-semibold text-gray-900 mb-2">Lettres</h3>
        <ul className="divide-y divide-gray-100">
          {lettres.map(l => (
            <li key={l.id} className="py-2 flex items-center justify-between gap-3 text-sm">
              <span className="min-w-0"><span className="font-medium text-gray-900">{l.sujet}</span>
                <span className="block text-xs text-gray-600">{l.centre ?? 'Tous les abonnés'}{l.statut === 'envoyee' ? ` · ${l.nb_envoyes} sur ${l.nb_destinataires} envoyés le ${new Date(l.envoyee_le).toLocaleDateString('fr-FR')}` : ''}</span></span>
              {l.statut !== 'envoyee' && <button onClick={() => envoyer(l)} className="inline-flex items-center gap-1 text-xs font-medium text-primary shrink-0"><Send size={12} aria-hidden /> Envoyer</button>}
            </li>
          ))}
          {lettres.length === 0 && <li className="py-2 text-sm text-gray-600">Aucune lettre.</li>}
        </ul>
      </section>
    </div>
  )
}

const ONGLETS = [['reglages', 'Réglages'], ['listes', 'Listes et gabarits'], ['bibliotheques', 'Bibliothèques'], ['raccordements', 'Raccordements'], ['lettres', "Lettres d'information"]] as const

/** Réglages du portail : tout ce qu'une collectivité peut changer sans nouvelle livraison. */
export default function AdminReglagesPortail() {
  const [onglet, setOnglet] = useState<typeof ONGLETS[number][0]>('reglages')
  return (
    <div className="p-6 max-w-6xl mx-auto">
      <h1 className="text-xl font-bold text-gray-900 flex items-center gap-2 mb-4"><Settings size={20} className="text-primary" aria-hidden /> Réglages du portail</h1>
      <div role="tablist" aria-label="Sections des réglages" className="flex flex-wrap gap-1 border-b border-gray-200 mb-5">
        {ONGLETS.map(([cle, libelle]) => (
          <button key={cle} role="tab" aria-selected={onglet === cle} onClick={() => setOnglet(cle)}
            className={`px-4 py-2 text-sm font-medium border-b-2 -mb-px ${onglet === cle ? 'border-primary text-primary' : 'border-transparent text-gray-700 hover:text-gray-900'}`}>{libelle}</button>
        ))}
      </div>
      {onglet === 'reglages' && <Formulaire groupes={GROUPES} />}
      {onglet === 'listes' && <div className="space-y-5">{REFERENTIELS.map(r => <Referentiel key={r.nom} {...r} />)}</div>}
      {onglet === 'bibliotheques' && <Bibliotheques />}
      {onglet === 'raccordements' && (
        <div className="space-y-5">
          <Connecteurs />
          <SourcesMedias />
          <Formulaire groupes={[{ titre: 'Raccordement APIDAE (les opérations se lancent dans Site public > Agenda)', champs: APIDAE }]} />
        </div>
      )}
      {onglet === 'lettres' && <Lettres />}
    </div>
  )
}
