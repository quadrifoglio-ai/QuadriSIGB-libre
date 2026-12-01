import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { CalendarDays, Check, Download, ImagePlus, Pencil, Plus, Trash2, Upload, UserCheck, X } from 'lucide-react'
import { demander, notifier } from '../lib/dialogue'

const STATUTS: Record<string, string> = { brouillon: 'Brouillon', publie: 'Publié', annule: 'Annulé', termine: 'Terminé' }
const STATUTS_INSCRIPTION: Record<string, string> = { inscrit: 'Inscrit', liste_attente: "Liste d'attente", present: 'Présent', absent: 'Absent', annule: 'Annulé' }
const FAMILLES: Record<string, string> = { categorie: "Types d'événement", public: 'Publics', duree: 'Durées (code en minutes)', tranche_age: "Tranches d'âge", champ_inscription: "Champs de l'inscription" }
const VIDE = {
  titre: '', description: '', categorie: 'animation', date_debut: '', date_fin: '', lieu: '', capacite: '', intervenant: '', public_cible: 'tout_public', site_id: '',
  gratuit: true, tarif: '', statut: 'brouillon', publier_site: true, image_url: '', inscription_active: true,
  date_ouverture_inscriptions: '', date_cloture_inscriptions: '', champs_obligatoires: '', commentaires_actifs: true,
}
type Formulaire = typeof VIDE & { id?: number; inscriptions?: any[] }
const pourSaisie = (v?: string | null) => (v ? String(v).replace(' ', 'T').slice(0, 16) : '')
const dateCourte = (v?: string | null) => (v ? new Date(v).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' }) : '')
const erreur = (e: any, defaut = "L'action a échoué.") => notifier(e?.response?.data?.detail || defaut, 'erreur')

function Fiche({ initial, criteres, sites, fermer }: { initial: Formulaire; criteres: any[]; sites: any[]; fermer: () => void }) {
  const [f, setF] = useState<Formulaire>(initial)
  const [occupe, setOccupe] = useState(false)
  const pose = (cle: string, valeur: unknown) => setF(x => ({ ...x, [cle]: valeur }))
  const options = (famille: string) => criteres.filter(c => c.famille === famille && c.actif)
  const obligatoires = f.champs_obligatoires ? f.champs_obligatoires.split(',').map(x => x.trim()).filter(Boolean) : []

  async function recharger(id: number) {
    const r = await axios.get(`/api/action-culturelle/evenements/${id}`)
    setF(x => ({ ...x, inscriptions: r.data.inscriptions }))
  }
  async function enregistrer() {
    if (!f.titre.trim() || !f.date_debut) { notifier('Le titre et la date de début sont obligatoires.', 'erreur'); return }
    const corps = {
      ...f, id: undefined, inscriptions: undefined, capacite: f.capacite ? Number(f.capacite) : null, site_id: f.site_id ? Number(f.site_id) : null, tarif: f.tarif ? Number(String(f.tarif).replace(',', '.')) : null,
      date_fin: f.date_fin || null, date_ouverture_inscriptions: f.date_ouverture_inscriptions || null, date_cloture_inscriptions: f.date_cloture_inscriptions || null,
      champs_obligatoires: f.champs_obligatoires || null, image_url: f.image_url || null,
    }
    setOccupe(true)
    try {
      if (f.id) await axios.put(`/api/action-culturelle/evenements/${f.id}`, corps)
      else await axios.post('/api/action-culturelle/evenements', corps)
      notifier('Événement enregistré.', 'succes')
      fermer()
    } catch (e) { erreur(e, "L'enregistrement a échoué.") } finally { setOccupe(false) }
  }
  async function deposerImage(e: React.ChangeEvent<HTMLInputElement>) {
    const fichier = e.target.files?.[0]
    e.target.value = ''
    if (!fichier || !f.id) return
    const corps = new FormData()
    corps.append('file', fichier)
    try {
      const r = await axios.post(`/api/action-culturelle/evenements/${f.id}/image`, corps)
      pose('image_url', r.data.url)
    } catch (err) { erreur(err, "Le dépôt de l'image a échoué.") }
  }
  async function statutInscription(id: number, statut: string) {
    try {
      await axios.patch(`/api/action-culturelle/inscriptions/${id}/statut`, null, { params: { statut } })
      if (f.id) recharger(f.id)
    } catch (e) { erreur(e) }
  }
  async function verifierCarte(id: number) {
    try {
      await axios.post(`/api/action-culturelle/inscriptions/${id}/rattacher`)
      notifier("Carte vérifiée : l'inscription est rattachée au lecteur.", 'succes')
      if (f.id) recharger(f.id)
    } catch (e) { erreur(e) }
  }
  const champ = 'border border-gray-300 rounded-lg px-3 py-2 text-sm w-full'
  const etiquette = 'text-xs font-medium text-gray-700 space-y-1 block'
  return (
    <div className="fixed inset-0 z-50 bg-black/40 flex justify-center items-start overflow-auto p-4" onKeyDown={e => { if (e.key === 'Escape') fermer() }}>
      <div role="dialog" aria-modal="true" aria-label={f.id ? "Modifier l'événement" : 'Nouvel événement'} className="bg-white rounded-2xl shadow-xl w-full max-w-4xl p-6 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold text-gray-900">{f.id ? "Modifier l'événement" : 'Nouvel événement'}</h2>
          <button onClick={fermer} aria-label="Fermer" className="p-1.5 rounded-lg hover:bg-gray-100"><X size={18} aria-hidden /></button>
        </div>
        <label className={etiquette}><span>Titre (obligatoire)</span><input value={f.titre} onChange={e => pose('titre', e.target.value)} className={champ} /></label>
        <label className={etiquette}><span>Description</span><textarea rows={4} value={f.description} onChange={e => pose('description', e.target.value)} className={champ} /></label>
        <div className="grid md:grid-cols-3 gap-3">
          <label className={etiquette}><span>Début (obligatoire)</span><input type="datetime-local" value={f.date_debut} onChange={e => pose('date_debut', e.target.value)} className={champ} /></label>
          <label className={etiquette}><span>Fin</span><input type="datetime-local" value={f.date_fin} onChange={e => pose('date_fin', e.target.value)} className={champ} /></label>
          <label className={etiquette}><span>Type</span>
            <select value={f.categorie} onChange={e => pose('categorie', e.target.value)} className={champ}>
              {options('categorie').map(c => <option key={c.code} value={c.code}>{c.libelle}</option>)}
            </select></label>
          <label className={etiquette}><span>Public</span>
            <select value={f.public_cible} onChange={e => pose('public_cible', e.target.value)} className={champ}>
              {options('public').map(c => <option key={c.code} value={c.code}>{c.libelle}</option>)}
            </select></label>
          <label className={etiquette}><span>Bibliothèque</span>
            <select value={f.site_id} onChange={e => pose('site_id', e.target.value)} className={champ}>
              <option value="">Aucune</option>{sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
            </select></label>
          <label className={etiquette}><span>Lieu</span><input value={f.lieu} onChange={e => pose('lieu', e.target.value)} className={champ} /></label>
          <label className={etiquette}><span>Intervenant</span><input value={f.intervenant} onChange={e => pose('intervenant', e.target.value)} className={champ} /></label>
          <label className={etiquette}><span>Jauge (places)</span><input type="number" min={0} value={f.capacite} onChange={e => pose('capacite', e.target.value)} className={champ} /></label>
          <label className={etiquette}><span>Tarif (€, si payant)</span><input value={f.tarif} disabled={f.gratuit} onChange={e => pose('tarif', e.target.value)} className={`${champ} disabled:bg-gray-100`} /></label>
          <label className={etiquette}><span>Statut</span>
            <select value={f.statut} onChange={e => pose('statut', e.target.value)} className={champ}>
              {Object.entries(STATUTS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select></label>
        </div>
        <div className="flex flex-wrap gap-x-6 gap-y-2 text-sm text-gray-800">
          <label className="flex items-center gap-1.5"><input type="checkbox" checked={f.gratuit} onChange={e => pose('gratuit', e.target.checked)} /> Gratuit</label>
          <label className="flex items-center gap-1.5"><input type="checkbox" checked={f.publier_site} onChange={e => pose('publier_site', e.target.checked)} /> Publier sur le portail</label>
          <label className="flex items-center gap-1.5"><input type="checkbox" checked={f.commentaires_actifs} onChange={e => pose('commentaires_actifs', e.target.checked)} /> Ouvrir les commentaires</label>
          <label className="flex items-center gap-1.5"><input type="checkbox" checked={f.inscription_active} onChange={e => pose('inscription_active', e.target.checked)} /> Inscription en ligne</label>
        </div>
        {f.inscription_active && (
          <fieldset className="border border-gray-200 rounded-xl p-4 space-y-3">
            <legend className="text-xs font-semibold text-gray-700 px-1">Inscription</legend>
            <div className="grid md:grid-cols-2 gap-3">
              <label className={etiquette}><span>Ouverture des inscriptions</span><input type="datetime-local" value={f.date_ouverture_inscriptions} onChange={e => pose('date_ouverture_inscriptions', e.target.value)} className={champ} /></label>
              <label className={etiquette}><span>Clôture des inscriptions</span><input type="datetime-local" value={f.date_cloture_inscriptions} onChange={e => pose('date_cloture_inscriptions', e.target.value)} className={champ} /></label>
            </div>
            <div role="group" aria-label="Champs obligatoires pour cet événement">
              <p className="text-xs font-medium text-gray-700 mb-1">Champs obligatoires. Sans choix, le réglage général du portail s'applique.</p>
              <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-gray-800">
                {options('champ_inscription').map(c => (
                  <label key={c.code} className="flex items-center gap-1.5">
                    <input type="checkbox" checked={obligatoires.includes(c.code)}
                      onChange={e => pose('champs_obligatoires', (e.target.checked ? [...obligatoires, c.code] : obligatoires.filter(x => x !== c.code)).join(','))} />
                    {c.libelle}
                  </label>
                ))}
              </div>
            </div>
          </fieldset>
        )}
        <div className="flex items-center gap-3">
          {f.image_url && <img src={f.image_url} alt="" className="w-28 h-20 object-cover rounded-lg border border-gray-200" />}
          {f.id
            ? <label className="inline-flex items-center gap-1.5 text-sm font-medium text-primary cursor-pointer underline"><ImagePlus size={15} aria-hidden /> Déposer la photo de l'animation
                <input type="file" accept=".jpg,.jpeg,.png,.webp,.gif" className="sr-only" onChange={deposerImage} /></label>
            : <p className="text-xs text-gray-600">Enregistrez l'événement pour y déposer une photo.</p>}
        </div>
        <div className="flex gap-2 pt-2 border-t border-gray-100">
          <button disabled={occupe} onClick={enregistrer} className="px-4 py-2 rounded-lg bg-primary text-white text-sm font-medium hover:bg-primary/90 disabled:opacity-50">Enregistrer</button>
          <button onClick={fermer} className="px-4 py-2 rounded-lg bg-gray-100 text-sm font-medium hover:bg-gray-200">Fermer</button>
        </div>
        {f.id && (
          <section aria-labelledby="titre-inscrits">
            <h3 id="titre-inscrits" className="text-sm font-semibold text-gray-900 mb-2">Inscriptions</h3>
            {f.inscriptions?.length ? (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="text-left text-xs font-semibold text-gray-700"><tr>
                    <th scope="col" className="py-1.5 pr-3">Personne</th><th scope="col" className="py-1.5 pr-3">Contact</th><th scope="col" className="py-1.5 pr-3">Carte</th><th scope="col" className="py-1.5 pr-3">Places</th><th scope="col" className="py-1.5">Statut</th>
                  </tr></thead>
                  <tbody className="divide-y divide-gray-100">
                    {f.inscriptions.map(i => (
                      <tr key={i.id}>
                        <td className="py-1.5 pr-3">{i.nom_complet || i.nom}</td>
                        <td className="py-1.5 pr-3 text-xs text-gray-700">{[i.email, i.telephone].filter(Boolean).join(' · ')}</td>
                        <td className="py-1.5 pr-3 text-xs">{i.numero_carte}
                          {!!i.carte_a_verifier && <button onClick={() => verifierCarte(i.id)} className="ml-2 inline-flex items-center gap-1 text-primary underline"><UserCheck size={12} aria-hidden /> Vérifier</button>}
                        </td>
                        <td className="py-1.5 pr-3">{i.nb_places}</td>
                        <td className="py-1.5">
                          <select value={i.statut} aria-label={`Statut de ${i.nom_complet || i.nom}`} onChange={e => statutInscription(i.id, e.target.value)} className="border border-gray-300 rounded-lg px-1.5 py-1 text-xs">
                            {Object.entries(STATUTS_INSCRIPTION).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                          </select>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <p className="text-sm text-gray-600">Aucune inscription.</p>}
          </section>
        )}
      </div>
    </div>
  )
}

function Evenements({ criteres, sites }: { criteres: any[]; sites: any[] }) {
  const qc = useQueryClient()
  const [statut, setStatut] = useState('')
  const [edition, setEdition] = useState<Formulaire | null>(null)
  const { data: evenements = [] } = useQuery<any[]>({
    queryKey: ['agenda-evenements', statut],
    queryFn: () => axios.get('/api/action-culturelle/evenements', { params: { statut, limit: 300 } }).then(r => r.data),
  })
  async function ouvrir(id: number) {
    const r = await axios.get(`/api/action-culturelle/evenements/${id}`)
    const e = r.data
    setEdition({
      ...VIDE, ...Object.fromEntries(Object.entries(e).map(([k, v]) => [k, v ?? ''])) as any, id: e.id,
      date_debut: pourSaisie(e.date_debut), date_fin: pourSaisie(e.date_fin),
      date_ouverture_inscriptions: pourSaisie(e.date_ouverture_inscriptions), date_cloture_inscriptions: pourSaisie(e.date_cloture_inscriptions),
      gratuit: !!e.gratuit, publier_site: !!e.publier_site, inscription_active: !!e.inscription_active, commentaires_actifs: !!e.commentaires_actifs,
      capacite: e.capacite ?? '', tarif: e.tarif ?? '', site_id: e.site_id ? String(e.site_id) : '', inscriptions: e.inscriptions,
    })
  }
  async function supprimer(e: any) {
    if (!await demander(`Supprimer « ${e.titre} » et ses inscriptions ?`, 'Supprimer')) return
    await axios.delete(`/api/action-culturelle/evenements/${e.id}`).catch(x => erreur(x))
    qc.invalidateQueries({ queryKey: ['agenda-evenements'] })
  }
  return (
    <>
      <div className="flex items-center justify-between flex-wrap gap-3 mb-4">
        <select value={statut} onChange={e => setStatut(e.target.value)} aria-label="Statut" className="border border-gray-300 rounded-lg px-2 py-1.5 text-sm">
          <option value="">Tous les statuts</option>{Object.entries(STATUTS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <button onClick={() => setEdition({ ...VIDE })} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-primary text-white text-sm font-medium hover:bg-primary/90"><Plus size={15} aria-hidden /> Nouvel événement</button>
      </div>
      <div className="bg-white rounded-xl border border-gray-200 overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-left text-xs font-semibold text-gray-700"><tr>
            <th scope="col" className="px-4 py-2.5">Événement</th><th scope="col" className="px-4 py-2.5">Date</th><th scope="col" className="px-4 py-2.5">Bibliothèque</th><th scope="col" className="px-4 py-2.5">Statut</th><th scope="col" className="px-4 py-2.5">Inscrits</th><th scope="col" className="px-4 py-2.5"><span className="sr-only">Actions</span></th>
          </tr></thead>
          <tbody className="divide-y divide-gray-100">
            {evenements.map(e => (
              <tr key={e.id}>
                <td className="px-4 py-2.5 font-medium text-gray-900">{e.titre}{e.apidae_id ? <span className="ml-2 text-xs font-normal text-gray-600">APIDAE</span> : null}</td>
                <td className="px-4 py-2.5 text-gray-700 whitespace-nowrap">{dateCourte(e.date_debut)}</td>
                <td className="px-4 py-2.5 text-gray-700">{e.site_nom}</td>
                <td className="px-4 py-2.5 text-gray-700">{STATUTS[e.statut] ?? e.statut}</td>
                <td className="px-4 py-2.5 text-gray-700">{e.nb_inscrits ?? 0}{e.capacite ? ` / ${e.capacite}` : ''}</td>
                <td className="px-4 py-2.5 whitespace-nowrap text-right">
                  <button onClick={() => ouvrir(e.id)} aria-label={`Ouvrir ${e.titre}`} className="p-1.5 text-gray-600 hover:text-primary"><Pencil size={14} aria-hidden /></button>
                  <button onClick={() => supprimer(e)} aria-label={`Supprimer ${e.titre}`} className="p-1.5 text-gray-600 hover:text-red-700"><Trash2 size={14} aria-hidden /></button>
                </td>
              </tr>
            ))}
            {evenements.length === 0 && <tr><td colSpan={6} className="px-4 py-10 text-center text-gray-600">Aucun événement.</td></tr>}
          </tbody>
        </table>
      </div>
      {edition && <Fiche initial={edition} criteres={criteres} sites={sites} fermer={() => { setEdition(null); qc.invalidateQueries({ queryKey: ['agenda-evenements'] }) }} />}
    </>
  )
}

function Moderation() {
  const qc = useQueryClient()
  const [statut, setStatut] = useState('en_attente')
  const { data: commentaires = [] } = useQuery<any[]>({
    queryKey: ['agenda-commentaires', statut],
    queryFn: () => axios.get('/api/action-culturelle/commentaires', { params: { statut } }).then(r => r.data),
  })
  async function decider(id: number, decision: string) {
    await axios.patch(`/api/action-culturelle/commentaires/${id}`, null, { params: { statut: decision } }).catch(e => erreur(e))
    qc.invalidateQueries({ queryKey: ['agenda-commentaires'] })
  }
  return (
    <>
      <select value={statut} onChange={e => setStatut(e.target.value)} aria-label="Commentaires à afficher" className="border border-gray-300 rounded-lg px-2 py-1.5 text-sm mb-4">
        <option value="en_attente">À modérer</option><option value="publie">Publiés</option><option value="rejete">Rejetés</option>
      </select>
      <ul className="space-y-3">
        {commentaires.map(c => (
          <li key={c.id} className="bg-white rounded-xl border border-gray-200 p-4">
            <p className="text-xs text-gray-600 mb-1">{c.titre} · {c.auteur} · {dateCourte(c.created_at)}</p>
            <p className="text-sm text-gray-900 whitespace-pre-line">{c.texte}</p>
            <div className="flex gap-2 mt-2">
              {c.statut !== 'publie' && <button onClick={() => decider(c.id, 'publie')} className="inline-flex items-center gap-1 text-xs font-medium text-white bg-green-700 px-3 py-1.5 rounded-lg hover:bg-green-800"><Check size={12} aria-hidden /> Publier</button>}
              {c.statut !== 'rejete' && <button onClick={() => decider(c.id, 'rejete')} className="inline-flex items-center gap-1 text-xs font-medium text-white bg-red-700 px-3 py-1.5 rounded-lg hover:bg-red-800"><X size={12} aria-hidden /> Rejeter</button>}
            </div>
          </li>
        ))}
        {commentaires.length === 0 && <li className="text-sm text-gray-600">Aucun commentaire.</li>}
      </ul>
    </>
  )
}

function Criteres({ criteres }: { criteres: any[] }) {
  const qc = useQueryClient()
  const [nouveau, setNouveau] = useState<Record<string, { code: string; libelle: string }>>({})
  const recharger = () => qc.invalidateQueries({ queryKey: ['agenda-referentiels'] })
  async function modifier(c: any, champs: object) {
    await axios.put(`/api/action-culturelle/referentiels/${c.id}`, { code: c.code, libelle: c.libelle, ordre: c.ordre, actif: !!c.actif, ...champs }).catch(e => erreur(e))
    recharger()
  }
  async function ajouter(famille: string, e: React.FormEvent) {
    e.preventDefault()
    const ligne = nouveau[famille]
    try {
      await axios.post(`/api/action-culturelle/referentiels/${famille}`, { code: ligne?.code ?? '', libelle: ligne?.libelle ?? '', ordre: 99, actif: true })
      setNouveau(n => ({ ...n, [famille]: { code: '', libelle: '' } }))
      recharger()
    } catch (err) { erreur(err) }
  }
  const champ = 'border border-gray-300 rounded-lg px-2 py-1 text-sm'
  return (
    <div className="grid md:grid-cols-2 gap-5">
      {Object.entries(FAMILLES).map(([famille, titre]) => (
        <section key={famille} aria-label={titre} className="bg-white rounded-xl border border-gray-200 p-4">
          <h3 className="text-sm font-semibold text-gray-900 mb-2">{titre}</h3>
          <ul className="space-y-1.5 mb-3">
            {criteres.filter(c => c.famille === famille).map(c => (
              <li key={c.id} className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={!!c.actif} aria-label={`Activer ${c.libelle}`} onChange={e => modifier(c, { actif: e.target.checked })} />
                <input defaultValue={c.libelle} aria-label={`Libellé de ${c.code}`} onBlur={e => { if (e.target.value !== c.libelle) modifier(c, { libelle: e.target.value }) }} className={`${champ} flex-1`} />
                <code className="text-xs text-gray-600">{c.code}</code>
              </li>
            ))}
          </ul>
          {famille !== 'champ_inscription' && (
            <form onSubmit={e => ajouter(famille, e)} className="flex gap-2">
              <input value={nouveau[famille]?.code ?? ''} placeholder="Code" aria-label="Code" onChange={e => setNouveau(n => ({ ...n, [famille]: { ...n[famille], code: e.target.value, libelle: n[famille]?.libelle ?? '' } }))} className={`${champ} w-24`} />
              <input value={nouveau[famille]?.libelle ?? ''} placeholder="Libellé" aria-label="Libellé" onChange={e => setNouveau(n => ({ ...n, [famille]: { ...n[famille], libelle: e.target.value, code: n[famille]?.code ?? '' } }))} className={`${champ} flex-1 min-w-0`} />
              <button aria-label="Ajouter" className="px-2 rounded-lg bg-gray-100 hover:bg-gray-200"><Plus size={14} aria-hidden /></button>
            </form>
          )}
        </section>
      ))}
    </div>
  )
}

function Apidae() {
  const qc = useQueryClient()
  const [bilan, setBilan] = useState<string | null>(null)
  async function agir(chemin: string, formule: (d: any) => string) {
    setBilan(null)
    try {
      const r = await axios.post(`/api/action-culturelle/apidae/${chemin}`)
      setBilan(formule(r.data))
      qc.invalidateQueries({ queryKey: ['agenda-evenements'] })
    } catch (e: any) { setBilan(e?.response?.data?.detail || "L'opération a échoué.") }
  }
  async function telecharger() {
    try {
      const r = await axios.get('/api/action-culturelle/apidae/export.json', { responseType: 'blob' })
      const url = URL.createObjectURL(r.data)
      const lien = document.createElement('a')
      lien.href = url; lien.download = 'agenda_apidae.json'; lien.click()
      URL.revokeObjectURL(url)
    } catch (e) { erreur(e) }
  }
  const bouton = 'inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-gray-100 text-sm font-medium hover:bg-gray-200'
  return (
    <div className="bg-white rounded-xl border border-gray-200 p-5 max-w-2xl">
      <p className="text-sm text-gray-800 mb-1">Le connecteur lit et dépose les manifestations à l'aide du compte APIDAE de la collectivité.</p>
      <p className="text-sm text-gray-600 mb-4">L'adresse, le projet, la sélection et les clés se règlent dans Site public &gt; Réglages du portail, onglet Raccordements.</p>
      <div className="flex flex-wrap gap-2">
        <button onClick={() => agir('essai', d => `Le raccordement répond : ${d.objets_lus} manifestation lue à l'essai.`)} className={bouton}><Check size={14} aria-hidden /> Vérifier le raccordement</button>
        <button onClick={() => agir('importer', d => `Import : ${d.lus} manifestations lues, ${d.crees} créées, ${d.mis_a_jour} mises à jour, ${d.ignores} ignorées.`)} className={bouton}><Download size={14} aria-hidden /> Importer</button>
        <button onClick={() => agir('exporter', d => `Dépôt : ${d.deposes} manifestations envoyées.`)} className={bouton}><Upload size={14} aria-hidden /> Déposer l'agenda</button>
        <button onClick={telecharger} className={bouton}><Download size={14} aria-hidden /> Télécharger le fichier</button>
      </div>
      {bilan && <p role="status" className="text-sm text-gray-900 mt-4">{bilan}</p>}
    </div>
  )
}

const ONGLETS = [['evenements', 'Événements'], ['moderation', 'Commentaires'], ['criteres', 'Critères'], ['apidae', 'APIDAE']] as const

/** Agenda du portail : saisie des événements, inscriptions, modération, critères et connecteur APIDAE. */
export default function AdminAgendaPortail() {
  const [onglet, setOnglet] = useState<typeof ONGLETS[number][0]>('evenements')
  const { data: criteres = [] } = useQuery<any[]>({ queryKey: ['agenda-referentiels'], queryFn: () => axios.get('/api/action-culturelle/referentiels').then(r => r.data) })
  const { data: sites = [] } = useQuery<any[]>({ queryKey: ['public-sites'], queryFn: () => axios.get('/api/public/sites').then(r => r.data) })
  return (
    <div className="p-6 max-w-6xl mx-auto">
      <h1 className="text-xl font-bold text-gray-900 flex items-center gap-2 mb-1"><CalendarDays size={20} className="text-primary" aria-hidden /> Agenda du portail</h1>
      <p className="text-sm text-gray-600 mb-4">Un événement paraît sur le portail lorsqu'il est au statut « Publié » et marqué « Publier sur le portail ».</p>
      <div role="tablist" aria-label="Sections de l'agenda" className="flex flex-wrap gap-1 border-b border-gray-200 mb-5">
        {ONGLETS.map(([cle, libelle]) => (
          <button key={cle} role="tab" aria-selected={onglet === cle} onClick={() => setOnglet(cle)}
            className={`px-4 py-2 text-sm font-medium border-b-2 -mb-px ${onglet === cle ? 'border-primary text-primary' : 'border-transparent text-gray-700 hover:text-gray-900'}`}>{libelle}</button>
        ))}
      </div>
      {onglet === 'evenements' && <Evenements criteres={criteres} sites={sites} />}
      {onglet === 'moderation' && <Moderation />}
      {onglet === 'criteres' && <Criteres criteres={criteres} />}
      {onglet === 'apidae' && <Apidae />}
    </div>
  )
}
