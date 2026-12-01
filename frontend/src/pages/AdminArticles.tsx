import { useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Check, ImagePlus, Newspaper, Pencil, Plus, Send, Trash2, Undo2, X } from 'lucide-react'
import RichTextEditor from '../components/RichTextEditor'
import { demander, notifier, saisir } from '../lib/dialogue'

const ETATS: Record<string, { libelle: string; classe: string }> = {
  brouillon: { libelle: 'Brouillon', classe: 'bg-gray-100 text-gray-700' },
  a_valider: { libelle: 'À valider', classe: 'bg-amber-100 text-amber-900' },
  refuse: { libelle: 'Refusé', classe: 'bg-red-100 text-red-800' },
  planifie: { libelle: 'Planifié', classe: 'bg-blue-100 text-blue-800' },
  publie: { libelle: 'Publié', classe: 'bg-green-100 text-green-800' },
  expire: { libelle: 'Expiré', classe: 'bg-gray-200 text-gray-700' },
}
const ACTIONS: Record<string, string> = {
  creation: 'Création', correction: 'Correction', soumission: 'Soumission', validation: 'Validation',
  refus: 'Refus', publication: 'Publication', retrait: 'Retrait',
}
const VIDE = { titre: '', chapo: '', contenu: '', image_une_url: '', image_une_alt: '', categorie_id: '', page_slug: '', site_id: '', centre_interet_id: '', date_publication: '', date_fin: '' }
type Formulaire = typeof VIDE & { id?: number; etat?: string; journal?: any[]; statut?: string; auteur_login?: string }

const pourSaisie = (v?: string | null) => (v ? String(v).slice(0, 16) : '')
const dateCourte = (v?: string | null) => (v ? new Date(v).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' }) : '')

function Editeur({ initial, peutValider, validationActive, categories, sites, centres, pages, fermer }: {
  initial: Formulaire; peutValider: boolean; validationActive: boolean
  categories: any[]; sites: any[]; centres: any[]; pages: any[]; fermer: () => void
}) {
  const [f, setF] = useState<Formulaire>(initial)
  const [occupe, setOccupe] = useState(false)
  const fichier = useRef<HTMLInputElement>(null)
  const pose = (cle: keyof typeof VIDE, valeur: string) => setF(x => ({ ...x, [cle]: valeur }))

  async function enregistrer(): Promise<number | null> {
    if (!f.titre.trim()) { notifier('Le titre est obligatoire.', 'erreur'); return null }
    if (f.image_une_url && !f.image_une_alt.trim()) { notifier("Décrivez l'image à la une : les lecteurs non voyants n'ont que ce texte.", 'erreur'); return null }
    const corps = {
      titre: f.titre, chapo: f.chapo || null, contenu: f.contenu || null, image_une_url: f.image_une_url || null, image_une_alt: f.image_une_alt || null,
      categorie_id: f.categorie_id ? Number(f.categorie_id) : null, page_slug: f.page_slug || null, site_id: f.site_id ? Number(f.site_id) : null,
      centre_interet_id: f.centre_interet_id ? Number(f.centre_interet_id) : null,
      date_publication: f.date_publication || null, date_fin: f.date_fin || null,
    }
    setOccupe(true)
    try {
      if (f.id) { await axios.put(`/api/admin/portail/articles/${f.id}`, corps); return f.id }
      const r = await axios.post('/api/admin/portail/articles', corps)
      setF(x => ({ ...x, id: r.data.id }))
      return r.data.id
    } catch (e: any) {
      notifier(e?.response?.data?.detail || "L'enregistrement a échoué.", 'erreur')
      return null
    } finally { setOccupe(false) }
  }
  async function deposerImage(e: React.ChangeEvent<HTMLInputElement>) {
    const document_ = e.target.files?.[0]
    e.target.value = ''
    if (!document_) return
    const corps = new FormData()
    corps.append('file', document_)
    try {
      const r = await axios.post('/api/admin/site-public/documents', corps)
      pose('image_une_url', r.data.url)
    } catch (err: any) { notifier(err?.response?.data?.detail || "Le dépôt de l'image a échoué.", 'erreur') }
  }
  async function agir(action: string, corps: object = {}, message = 'Enregistré.') {
    const id = await enregistrer()
    if (!id) return
    try {
      await axios.post(`/api/admin/portail/articles/${id}/${action}`, corps)
      notifier(message, 'succes')
      fermer()
    } catch (e: any) { notifier(e?.response?.data?.detail || "L'action a échoué.", 'erreur') }
  }
  async function refuser() {
    const motif = await saisir('Motif du refus, transmis au rédacteur', '', true)
    if (motif === null) return
    try {
      await axios.post(`/api/admin/portail/articles/${f.id}/refuser`, { commentaire: motif })
      notifier("L'article retourne à son auteur.", 'succes')
      fermer()
    } catch (e: any) { notifier(e?.response?.data?.detail || 'Le refus a échoué.', 'erreur') }
  }

  const champ = 'border border-gray-300 rounded-lg px-3 py-2 text-sm w-full'
  const etiquette = 'text-xs font-medium text-gray-700 space-y-1 block'
  const statut = f.statut ?? 'brouillon'
  return (
    <div className="fixed inset-0 z-50 bg-black/40 flex justify-center items-start overflow-auto p-4" onKeyDown={e => { if (e.key === 'Escape') fermer() }}>
      <div role="dialog" aria-modal="true" aria-label={f.id ? "Modifier l'article" : 'Nouvel article'} className="bg-white rounded-2xl shadow-xl w-full max-w-4xl p-6 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold text-gray-900">{f.id ? "Modifier l'article" : 'Nouvel article'}</h2>
          <button onClick={fermer} aria-label="Fermer" className="p-1.5 rounded-lg hover:bg-gray-100"><X size={18} aria-hidden /></button>
        </div>
        <label className={etiquette}><span>Titre (obligatoire)</span><input value={f.titre} onChange={e => pose('titre', e.target.value)} className={champ} /></label>
        <label className={etiquette}><span>Chapeau</span><textarea rows={2} value={f.chapo} onChange={e => pose('chapo', e.target.value)} className={champ} /></label>
        <div className="grid md:grid-cols-[auto_1fr] gap-4 items-start">
          <div className="w-44">
            <span className="text-xs font-medium text-gray-700 block mb-1">Image à la une</span>
            {f.image_une_url
              ? <img src={f.image_une_url} alt={f.image_une_alt} className="w-44 h-28 object-cover rounded-lg border border-gray-200" />
              : <div className="w-44 h-28 rounded-lg border border-dashed border-gray-300 flex items-center justify-center text-gray-500"><ImagePlus size={22} aria-hidden /></div>}
            <div className="flex gap-2 mt-2">
              <button type="button" onClick={() => fichier.current?.click()} className="text-xs font-medium text-primary underline">Déposer</button>
              {f.image_une_url && <button type="button" onClick={() => pose('image_une_url', '')} className="text-xs font-medium text-gray-700 underline">Retirer</button>}
            </div>
            <input ref={fichier} type="file" accept=".jpg,.jpeg,.png,.webp,.gif" className="hidden" aria-label="Fichier de l'image à la une" onChange={deposerImage} />
          </div>
          <label className={etiquette}><span>Description de l'image, pour les lecteurs d'écran</span>
            <input value={f.image_une_alt} onChange={e => pose('image_une_alt', e.target.value)} className={champ} /></label>
        </div>
        <div>
          <span className="text-xs font-medium text-gray-700 block mb-1">Contenu</span>
          <RichTextEditor value={f.contenu} onChange={v => pose('contenu', v)} />
        </div>
        <div className="grid md:grid-cols-2 lg:grid-cols-4 gap-3">
          <label className={etiquette}><span>Catégorie</span>
            <select value={f.categorie_id} onChange={e => pose('categorie_id', e.target.value)} className={champ}>
              <option value="">Aucune</option>{categories.map(c => <option key={c.id} value={c.id}>{c.libelle}</option>)}
            </select></label>
          <label className={etiquette}><span>Page</span>
            <select value={f.page_slug} onChange={e => pose('page_slug', e.target.value)} className={champ}>
              <option value="">Aucune</option>{pages.map(p => <option key={p.slug} value={p.slug}>{p.titre}</option>)}
            </select></label>
          <label className={etiquette}><span>Bibliothèque</span>
            <select value={f.site_id} onChange={e => pose('site_id', e.target.value)} className={champ}>
              <option value="">Tout le réseau</option>{sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
            </select></label>
          <label className={etiquette}><span>Centre d'intérêt</span>
            <select value={f.centre_interet_id} onChange={e => pose('centre_interet_id', e.target.value)} className={champ}>
              <option value="">Aucun</option>{centres.map(c => <option key={c.id} value={c.id}>{c.libelle}</option>)}
            </select></label>
          <label className={etiquette}><span>Publier à partir du</span>
            <input type="datetime-local" value={f.date_publication} onChange={e => pose('date_publication', e.target.value)} className={champ} /></label>
          <label className={etiquette}><span>Retirer le</span>
            <input type="datetime-local" value={f.date_fin} onChange={e => pose('date_fin', e.target.value)} className={champ} /></label>
        </div>
        <div className="flex flex-wrap gap-2 pt-2 border-t border-gray-100">
          <button disabled={occupe} onClick={async () => { if (await enregistrer()) { notifier('Enregistré.', 'succes'); fermer() } }} className="px-4 py-2 rounded-lg bg-gray-100 text-sm font-medium hover:bg-gray-200 disabled:opacity-50">Enregistrer</button>
          {validationActive && ['brouillon', 'refuse'].includes(statut) && (
            <button disabled={occupe} onClick={() => agir('soumettre', {}, "L'article attend sa validation.")} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-primary text-white text-sm font-medium hover:bg-primary/90 disabled:opacity-50"><Send size={14} aria-hidden /> Soumettre à la validation</button>
          )}
          {validationActive && statut === 'a_valider' && peutValider && (
            <>
              <button disabled={occupe} onClick={() => agir('valider', { date_publication: f.date_publication || null }, 'Validation enregistrée.')} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-green-700 text-white text-sm font-medium hover:bg-green-800 disabled:opacity-50"><Check size={14} aria-hidden /> Valider</button>
              <button disabled={occupe} onClick={refuser} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-red-700 text-white text-sm font-medium hover:bg-red-800 disabled:opacity-50"><X size={14} aria-hidden /> Refuser</button>
            </>
          )}
          {!validationActive && statut !== 'publie' && (
            <button disabled={occupe} onClick={() => agir('publier', { date_publication: f.date_publication || null }, 'Article publié.')} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-primary text-white text-sm font-medium hover:bg-primary/90 disabled:opacity-50"><Send size={14} aria-hidden /> Publier</button>
          )}
          {statut === 'publie' && (
            <button disabled={occupe} onClick={() => agir('retirer', {}, "L'article est retiré du portail.")} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-gray-100 text-sm font-medium hover:bg-gray-200 disabled:opacity-50"><Undo2 size={14} aria-hidden /> Retirer du portail</button>
          )}
        </div>
        {f.journal && f.journal.length > 0 && (
          <details className="text-sm text-gray-800">
            <summary className="cursor-pointer font-medium">Journal de l'article</summary>
            <ul className="mt-2 space-y-1 text-xs">
              {f.journal.map(j => <li key={j.id}>{dateCourte(j.created_at)} · {ACTIONS[j.action] ?? j.action} par {j.user_login}{j.commentaire ? ` : ${j.commentaire}` : ''}</li>)}
            </ul>
          </details>
        )}
      </div>
    </div>
  )
}

/** Articles du portail : rédaction, circuit de validation par profils distincts, publication à l'heure près. */
export default function AdminArticles() {
  const qc = useQueryClient()
  const [filtres, setFiltres] = useState({ statut: '', categorie_id: '', page_slug: '', site_id: '', q: '' })
  const [edition, setEdition] = useState<Formulaire | null>(null)
  const actifs = Object.fromEntries(Object.entries(filtres).filter(([, v]) => v))
  const { data } = useQuery<any>({
    queryKey: ['admin-articles', filtres],
    queryFn: () => axios.get('/api/admin/portail/articles', { params: actifs }).then(r => r.data),
  })
  const { data: categories = [] } = useQuery<any[]>({ queryKey: ['public-articles-categories'], queryFn: () => axios.get('/api/public/articles/categories').then(r => r.data) })
  const { data: sites = [] } = useQuery<any[]>({ queryKey: ['public-sites'], queryFn: () => axios.get('/api/public/sites').then(r => r.data) })
  const { data: centres = [] } = useQuery<any[]>({ queryKey: ['public-centres-interet'], queryFn: () => axios.get('/api/public/centres-interet').then(r => r.data) })
  const { data: nav = [] } = useQuery<any[]>({ queryKey: ['public-nav', 'fr'], queryFn: () => axios.get('/api/public/nav', { params: { lang: 'fr' } }).then(r => r.data) })
  const recharger = () => qc.invalidateQueries({ queryKey: ['admin-articles'] })

  async function ouvrir(id: number) {
    const r = await axios.get(`/api/admin/portail/articles/${id}`)
    const a = r.data
    setEdition({
      ...VIDE, id: a.id, titre: a.titre, chapo: a.chapo ?? '', contenu: a.contenu ?? '', image_une_url: a.image_une_url ?? '', image_une_alt: a.image_une_alt ?? '',
      categorie_id: a.categorie_id ? String(a.categorie_id) : '', page_slug: a.page_slug ?? '', site_id: a.site_id ? String(a.site_id) : '',
      centre_interet_id: a.centre_interet_id ? String(a.centre_interet_id) : '', date_publication: pourSaisie(a.date_publication), date_fin: pourSaisie(a.date_fin),
      etat: a.etat, statut: a.statut, journal: a.journal, auteur_login: a.auteur_login,
    })
  }
  async function supprimer(a: any) {
    if (!await demander(`Supprimer l'article « ${a.titre} » ?`, 'Supprimer')) return
    try {
      await axios.delete(`/api/admin/portail/articles/${a.id}`)
      recharger()
    } catch (e: any) { notifier(e?.response?.data?.detail || 'La suppression a échoué.', 'erreur') }
  }
  const champ = 'border border-gray-300 rounded-lg px-2 py-1.5 text-sm'
  const articles: any[] = data?.articles ?? []
  return (
    <div className="p-6 max-w-6xl mx-auto">
      <div className="flex items-center justify-between flex-wrap gap-3 mb-5">
        <div>
          <h1 className="text-xl font-bold text-gray-900 flex items-center gap-2"><Newspaper size={20} className="text-primary" aria-hidden /> Articles du portail</h1>
          <p className="text-sm text-gray-600 mt-0.5">
            {data?.validation_active ? 'Un rédacteur soumet ; une personne habilitée valide et publie.' : 'La validation est coupée : les personnes habilitées publient directement.'}
          </p>
        </div>
        <button onClick={() => setEdition({ ...VIDE })} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-primary text-white text-sm font-medium hover:bg-primary/90"><Plus size={15} aria-hidden /> Nouvel article</button>
      </div>
      <form className="flex flex-wrap gap-3 mb-4" onSubmit={e => e.preventDefault()} aria-label="Filtres des articles">
        <input type="search" value={filtres.q} onChange={e => setFiltres(f => ({ ...f, q: e.target.value }))} placeholder="Titre" aria-label="Rechercher par titre" className={champ} />
        <select value={filtres.statut} onChange={e => setFiltres(f => ({ ...f, statut: e.target.value }))} aria-label="Statut" className={champ}>
          <option value="">Tous les statuts</option>{Object.entries(ETATS).map(([k, v]) => <option key={k} value={k}>{v.libelle}</option>)}
        </select>
        <select value={filtres.categorie_id} onChange={e => setFiltres(f => ({ ...f, categorie_id: e.target.value }))} aria-label="Catégorie" className={champ}>
          <option value="">Toutes les catégories</option>{categories.map(c => <option key={c.id} value={c.id}>{c.libelle}</option>)}
        </select>
        <select value={filtres.page_slug} onChange={e => setFiltres(f => ({ ...f, page_slug: e.target.value }))} aria-label="Page" className={champ}>
          <option value="">Toutes les pages</option>{nav.map(p => <option key={p.slug} value={p.slug}>{p.titre}</option>)}
        </select>
        <select value={filtres.site_id} onChange={e => setFiltres(f => ({ ...f, site_id: e.target.value }))} aria-label="Bibliothèque" className={champ}>
          <option value="">Toutes les bibliothèques</option>{sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
        </select>
      </form>
      <div className="bg-white rounded-xl border border-gray-200 overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-left text-xs font-semibold text-gray-700">
            <tr>
              <th scope="col" className="px-4 py-2.5">Titre</th><th scope="col" className="px-4 py-2.5">Statut</th>
              <th scope="col" className="px-4 py-2.5">Catégorie</th><th scope="col" className="px-4 py-2.5">Bibliothèque</th>
              <th scope="col" className="px-4 py-2.5">Publication</th><th scope="col" className="px-4 py-2.5">Auteur</th><th scope="col" className="px-4 py-2.5"><span className="sr-only">Actions</span></th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {articles.map(a => (
              <tr key={a.id}>
                <td className="px-4 py-2.5 font-medium text-gray-900">{a.titre}</td>
                <td className="px-4 py-2.5"><span className={`text-xs font-medium px-2 py-0.5 rounded-full ${ETATS[a.etat]?.classe ?? ''}`}>{ETATS[a.etat]?.libelle ?? a.etat}</span></td>
                <td className="px-4 py-2.5 text-gray-700">{a.categorie}</td>
                <td className="px-4 py-2.5 text-gray-700">{a.site_nom}</td>
                <td className="px-4 py-2.5 text-gray-700 whitespace-nowrap">{dateCourte(a.date_publication)}</td>
                <td className="px-4 py-2.5 text-gray-700">{a.auteur_login}</td>
                <td className="px-4 py-2.5 whitespace-nowrap text-right">
                  <button onClick={() => ouvrir(a.id)} aria-label={`Ouvrir ${a.titre}`} className="p-1.5 text-gray-600 hover:text-primary"><Pencil size={14} aria-hidden /></button>
                  <button onClick={() => supprimer(a)} aria-label={`Supprimer ${a.titre}`} className="p-1.5 text-gray-600 hover:text-red-700"><Trash2 size={14} aria-hidden /></button>
                </td>
              </tr>
            ))}
            {data && articles.length === 0 && <tr><td colSpan={7} className="px-4 py-10 text-center text-gray-600">Aucun article.</td></tr>}
          </tbody>
        </table>
      </div>
      {edition && (
        <Editeur initial={edition} peutValider={!!data?.peut_valider} validationActive={!!data?.validation_active} categories={categories} sites={sites} centres={centres}
          pages={nav} fermer={() => { setEdition(null); recharger() }} />
      )}
    </div>
  )
}
