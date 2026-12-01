import { useEffect, useId, useRef, useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import { Save, Bookmark, Plus } from 'lucide-react'
import { notifier } from '../lib/dialogue'
import { messageErreur } from '../lib/acquisitions'
import { useSite } from '../contexts/SiteContext'
import { useStatutsExemplaire } from '../hooks/useStatutsExemplaire'

const inputCls = 'w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary'
const FAMILLES = [
  { code: 'type_fournisseur', titre: 'Types de fournisseur' },
  { code: 'etat_fournisseur', titre: 'Réponses des fournisseurs' },
  { code: 'anomalie', titre: 'Anomalies de réception' },
  { code: 'motif_annulation', titre: "Motifs d'annulation" },
]

function Reglages() {
  const uid = useId()
  const { actifs: statuts } = useStatutsExemplaire()
  const { data } = useQuery<Record<string, string>>({ queryKey: ['acq-reglages'], queryFn: () => axios.get('/api/acquisitions/reglages').then(r => r.data) })
  const [v, setV] = useState<Record<string, string>>({})
  useEffect(() => { if (data) setV(data) }, [data])
  const qc = useQueryClient()
  const save = useMutation({
    mutationFn: () => axios.put('/api/acquisitions/reglages', { reglages: v }),
    onSuccess: () => { notifier('Réglages enregistrés.', 'succes'); qc.invalidateQueries({ queryKey: ['acq-reglages'] }) },
    onError: e => notifier(messageErreur(e), 'erreur'),
  })
  const coche = (cle: string, libelle: string, aide: string) => (
    <label className="flex items-start gap-2.5 text-sm cursor-pointer">
      <input type="checkbox" className="mt-0.5" checked={v[cle] === '1'} onChange={e => setV(x => ({ ...x, [cle]: e.target.checked ? '1' : '0' }))} />
      <span><span className="font-medium text-gray-800">{libelle}</span><span className="block text-xs text-gray-500">{aide}</span></span>
    </label>
  )
  return (
    <div className="bg-white rounded-xl shadow-card p-5 space-y-4 max-w-2xl">
      <div><label htmlFor={`${uid}-s`} className="text-xs text-gray-500 block mb-1">Statut de l'exemplaire après sa réception</label>
        <select id={`${uid}-s`} value={v.acq_statut_apres_reception ?? ''} onChange={e => setV(x => ({ ...x, acq_statut_apres_reception: e.target.value }))} className={inputCls}>
          {statuts.map(s => <option key={s.code} value={s.code}>{s.libelle}</option>)}
        </select></div>
      <div><label htmlFor={`${uid}-c`} className="text-xs text-gray-500 block mb-1">Entrée de la notice au catalogue</label>
        <select id={`${uid}-c`} value={v.acq_notice_au_catalogue ?? 'commande'} onChange={e => setV(x => ({ ...x, acq_notice_au_catalogue: e.target.value }))} className={inputCls}>
          <option value="commande">Dès l'envoi de la commande</option>
          <option value="reception">À la réception du document</option>
        </select></div>
      {coche('catalogue_affiche_commandes', 'Signaler les titres en commande au portail', 'La notice commandée paraît au portail avec le badge « En commande ». Sans cette option, elle reste en cours de catalogage.')}
      {coche('reservation_anticipee_active', 'Réserver un titre encore en commande', "L'agent et le lecteur réservent avant la réception ; le premier réservataire reçoit l'exemplaire à son arrivée.")}
      {coche('acq_reservation_depuis_suggestion', "Réserver le titre pour le lecteur qui l'a suggéré", 'Accepter sa suggestion lui réserve aussitôt le titre.')}
      {coche('acq_suggestions_validation_restreinte', 'Réserver la décision sur les suggestions', 'Seul un agent doté du droit Acquisitions, à régler dans Utilisateurs, accepte ou rejette une suggestion.')}
      <div><label htmlFor={`${uid}-d`} className="text-xs text-gray-500 block mb-1">Délai avant de proposer une relance (jours)</label>
        <input id={`${uid}-d`} inputMode="numeric" value={v.acq_relance_delai ?? ''} onChange={e => setV(x => ({ ...x, acq_relance_delai: e.target.value }))} className={clsx(inputCls, 'w-32')} /></div>
      <div><label htmlFor={`${uid}-t`} className="text-xs text-gray-500 block mb-1">Texte d'introduction de la lettre de relance</label>
        <textarea id={`${uid}-t`} rows={3} value={v.acq_relance_texte ?? ''} onChange={e => setV(x => ({ ...x, acq_relance_texte: e.target.value }))} className={inputCls} /></div>
      <button onClick={() => save.mutate()} className="flex items-center gap-1.5 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium"><Save size={14} /> Enregistrer</button>
    </div>
  )
}

function Valeurs() {
  const uid = useId()
  const qc = useQueryClient()
  const { data = [] } = useQuery<any[]>({ queryKey: ['acq-valeurs'], queryFn: () => axios.get('/api/acquisitions/valeurs').then(r => r.data) })
  const [nouveau, setNouveau] = useState<Record<string, { code: string; libelle: string }>>({})
  const ecrire = useMutation({
    mutationFn: (corps: any) => axios.put('/api/acquisitions/valeurs', corps),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['acq-valeurs'] }),
    onError: e => notifier(messageErreur(e), 'erreur'),
  })
  return (
    <div className="grid md:grid-cols-2 gap-4">
      {FAMILLES.map(f => {
        const n = nouveau[f.code] ?? { code: '', libelle: '' }
        return (
          <section key={f.code} className="bg-white rounded-xl shadow-card p-4">
            <h2 className="font-semibold text-gray-800 mb-3 text-sm">{f.titre}</h2>
            <ul className="space-y-1.5 mb-3">
              {data.filter(v => v.famille === f.code).map(v => (
                <li key={v.code} className="flex items-center gap-2">
                  <input aria-label={`Libellé de ${v.code}`} defaultValue={v.libelle} onBlur={e => { if (e.target.value !== v.libelle) ecrire.mutate({ ...v, libelle: e.target.value }) }} className={inputCls} />
                  <label className="text-xs text-gray-500 flex items-center gap-1 shrink-0"><input type="checkbox" checked={v.actif} onChange={e => ecrire.mutate({ ...v, actif: e.target.checked })} /> Active</label>
                </li>
              ))}
            </ul>
            <div className="flex gap-2">
              <input aria-label={`Code, ${f.titre}`} placeholder="code_court" value={n.code} onChange={e => setNouveau(x => ({ ...x, [f.code]: { ...n, code: e.target.value } }))} className={clsx(inputCls, 'w-32 font-mono')} />
              <input aria-label={`Libellé, ${f.titre}`} id={`${uid}-${f.code}`} placeholder="Libellé" value={n.libelle} onChange={e => setNouveau(x => ({ ...x, [f.code]: { ...n, libelle: e.target.value } }))} className={inputCls} />
              <button disabled={!n.code || !n.libelle} aria-label={`Ajouter à ${f.titre}`} onClick={() => { ecrire.mutate({ famille: f.code, code: n.code, libelle: n.libelle, position: 100 }); setNouveau(x => ({ ...x, [f.code]: { code: '', libelle: '' } })) }}
                className="px-3 py-2 border border-gray-200 rounded-lg disabled:opacity-40"><Plus size={14} /></button>
            </div>
          </section>
        )
      })}
    </div>
  )
}

const TYPES_ACQUISITIONS = [{ code: 'bon_commande', libelle: 'Bon de commande' }, { code: 'relance', libelle: 'Lettre de relance' }]

export function Modeles({ types = TYPES_ACQUISITIONS }: { types?: { code: string; libelle: string }[] }) {
  const uid = useId()
  const qc = useQueryClient()
  const { sitesAgent: sites } = useSite()
  const [type, setType] = useState('bon_commande')
  const [site, setSite] = useState('')
  const { data } = useQuery<any>({
    queryKey: ['acq-modele', type, site],
    queryFn: () => axios.get('/api/acquisitions/modeles', { params: { type_document: type, site_id: site || undefined } }).then(r => r.data),
  })
  const [m, setM] = useState<any>(null)
  useEffect(() => { if (data) setM(data) }, [data])
  const logo = useRef<HTMLInputElement>(null)
  const save = useMutation({
    mutationFn: () => axios.put('/api/acquisitions/modeles', {
      type_document: type, site_id: site ? Number(site) : null, police: m.police, taille: Number(m.taille), couleur: m.couleur,
      entete: m.entete, pied: m.pied, colonnes: m.colonnes, tri: m.tri,
    }),
    onSuccess: () => { notifier('Mise en forme enregistrée.', 'succes'); qc.invalidateQueries({ queryKey: ['acq-modele'] }) },
    onError: e => notifier(messageErreur(e), 'erreur'),
  })
  async function deposerLogo(f: File) {
    const fd = new FormData()
    fd.append('fichier', f)
    try {
      await axios.post('/api/acquisitions/modeles/logo', fd, { params: { type_document: type, site_id: site || undefined } })
      notifier('Logo enregistré.', 'succes')
      qc.invalidateQueries({ queryKey: ['acq-modele'] })
    } catch (e) { notifier(messageErreur(e), 'erreur') }
  }
  if (!m) return null
  const LIBELLE_TRI: Record<string, string> = { titre: 'Titre', auteur: 'Auteur', editeur: 'Éditeur', section: 'Section', prix_unitaire: 'Prix' }
  return (
    <div className="bg-white rounded-xl shadow-card p-5 max-w-3xl space-y-4">
      <div className="grid md:grid-cols-2 gap-3">
        <div><label htmlFor={`${uid}-d`} className="text-xs text-gray-500 block mb-1">Document</label>
          <select id={`${uid}-d`} value={type} onChange={e => setType(e.target.value)} className={inputCls}>{types.map(t => <option key={t.code} value={t.code}>{t.libelle}</option>)}</select></div>
        {sites.length > 1 && <div><label htmlFor={`${uid}-b`} className="text-xs text-gray-500 block mb-1">Bibliothèque</label>
          <select id={`${uid}-b`} value={site} onChange={e => setSite(e.target.value)} className={inputCls}><option value="">Tout le réseau</option>{sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}</select></div>}
        <div><label htmlFor={`${uid}-p`} className="text-xs text-gray-500 block mb-1">Police</label>
          <select id={`${uid}-p`} value={m.police} onChange={e => setM({ ...m, police: e.target.value })} className={inputCls}>
            <option value="helvetica">Helvetica</option><option value="times">Times</option><option value="courier">Courier</option></select></div>
        <div className="grid grid-cols-2 gap-3">
          <div><label htmlFor={`${uid}-t`} className="text-xs text-gray-500 block mb-1">Taille (points)</label><input id={`${uid}-t`} type="number" min={6} max={14} value={m.taille} onChange={e => setM({ ...m, taille: e.target.value })} className={inputCls} /></div>
          <div><label htmlFor={`${uid}-c`} className="text-xs text-gray-500 block mb-1">Couleur</label><input id={`${uid}-c`} type="color" value={m.couleur} onChange={e => setM({ ...m, couleur: e.target.value })} className="w-full h-[38px] border border-gray-200 rounded-lg" /></div>
        </div>
        {type === 'bon_commande' && <div><label htmlFor={`${uid}-o`} className="text-xs text-gray-500 block mb-1">Tri des lignes</label>
          <select id={`${uid}-o`} value={m.tri} onChange={e => setM({ ...m, tri: e.target.value })} className={inputCls}>{(m.tris ?? []).map((t: string) => <option key={t} value={t}>{LIBELLE_TRI[t] ?? t}</option>)}</select></div>}
        <div><span className="text-xs text-gray-500 block mb-1">Logo {m.a_logo ? '(déposé)' : '(aucun)'}</span>
          <input ref={logo} aria-label="Logo" type="file" accept="image/png,image/jpeg" className="text-sm" onChange={e => { const f = e.target.files?.[0]; if (f) deposerLogo(f) }} /></div>
      </div>
      <div><label htmlFor={`${uid}-e`} className="text-xs text-gray-500 block mb-1">En-tête</label><textarea id={`${uid}-e`} rows={3} value={m.entete} onChange={e => setM({ ...m, entete: e.target.value })} className={inputCls} placeholder="Adresse de facturation, service, mention réglementaire" /></div>
      <div><label htmlFor={`${uid}-f`} className="text-xs text-gray-500 block mb-1">Pied de page</label><textarea id={`${uid}-f`} rows={2} value={m.pied} onChange={e => setM({ ...m, pied: e.target.value })} className={inputCls} /></div>
      {type === 'bon_commande' && (
        <fieldset><legend className="text-xs text-gray-500 mb-1">Colonnes du bon</legend>
          <div className="flex flex-wrap gap-3">
            {(m.colonnes_disponibles ?? []).map((c: any) => (
              <label key={c.code} className="text-sm flex items-center gap-1.5"><input type="checkbox" checked={m.colonnes.includes(c.code)}
                onChange={e => setM({ ...m, colonnes: e.target.checked ? (m.colonnes_disponibles.map((x: any) => x.code).filter((x: string) => m.colonnes.includes(x) || x === c.code)) : m.colonnes.filter((x: string) => x !== c.code) })} /> {c.libelle}</label>
            ))}
          </div></fieldset>
      )}
      <button onClick={() => save.mutate()} className="flex items-center gap-1.5 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium"><Save size={14} /> Enregistrer</button>
    </div>
  )
}

/** Le lien du signet : il lit le titre et l'ISBN de la page du fournisseur, puis ouvre notre fiche de contrôle. */
export function codeSignet(origine: string): string {
  return `javascript:(function(){var d=document,t=d.body?d.body.innerText:'',h=d.documentElement.innerHTML,` +
    `q=function(s){var e=d.querySelector(s);return e?(e.content||e.getAttribute('content')||''):''},` +
    `m=q('meta[property="books:isbn"]')||q('meta[itemprop="isbn"]')||q('meta[name="isbn"]')||((t+' '+h).match(/97[89][-\\s]?(?:\\d[-\\s]?){9}\\d/)||[''])[0],` +
    `n=q('meta[property="og:title"]')||d.title,a=q('meta[property="books:author"]')||q('meta[name="author"]'),` +
    `u='${origine}/acquisitions/signet?isbn='+encodeURIComponent(m.replace(/[-\\s]/g,''))+'&titre='+encodeURIComponent(n)+'&auteur='+encodeURIComponent(a)+'&url='+encodeURIComponent(location.href);` +
    `window.open(u,'signet','width=720,height=780')})()`
}

function Signet() {
  const lien = useRef<HTMLAnchorElement>(null)
  const code = codeSignet(window.location.origin)
  // Le navigateur refuse qu'on écrive ce genre d'adresse dans le rendu : on la pose sur l'élément.
  useEffect(() => { lien.current?.setAttribute('href', code) }, [code])
  return (
    <div className="bg-white rounded-xl shadow-card p-5 max-w-3xl space-y-3 text-sm text-gray-700">
      <h2 className="font-semibold text-gray-900 flex items-center gap-2"><Bookmark size={16} className="text-primary" /> Signet vers le catalogue</h2>
      <p>Sur le site d'un fournisseur, ce signet lit le titre et l'ISBN de la page et ouvre une fiche : l'agent y voit si le titre figure au catalogue, en commande ou en suggestion, puis l'ajoute à une commande en brouillon.</p>
      <ol className="list-decimal pl-5 space-y-1">
        <li>Affichez la barre de favoris du navigateur.</li>
        <li>Faites glisser le bouton ci-dessous dans la barre.</li>
        <li>Sur la fiche d'un livre chez votre fournisseur, cliquez sur ce favori.</li>
      </ol>
      <a ref={lien} draggable onClick={e => e.preventDefault()} className="inline-flex items-center gap-2 px-4 py-2 bg-primary text-white rounded-lg font-medium cursor-grab">
        <Bookmark size={14} /> Vers le catalogue
      </a>
      <p className="text-xs text-gray-500">Certains sites interdisent l'exécution des favoris actifs par leur politique de sécurité. Sur ces sites, copiez l'ISBN et saisissez-le dans la fiche, à l'adresse /acquisitions/signet.</p>
    </div>
  )
}

export default function AdminAcquisitions() {
  const [onglet, setOnglet] = useState<'reglages' | 'valeurs' | 'modeles' | 'signet'>('reglages')
  return (
    <div className="p-6">
      <h1 className="text-xl font-bold text-gray-900 mb-4">Paramétrage des acquisitions</h1>
      <div className="flex gap-1 border-b border-gray-200 mb-5" role="tablist">
        {([['reglages', 'Circuit'], ['valeurs', 'Valeurs de référence'], ['modeles', 'Bons et lettres'], ['signet', 'Signet fournisseur']] as const).map(([k, l]) => (
          <button key={k} role="tab" aria-selected={onglet === k} onClick={() => setOnglet(k)}
            className={clsx('px-4 py-2 text-sm font-medium border-b-2 -mb-px', onglet === k ? 'border-primary text-primary' : 'border-transparent text-gray-500')}>{l}</button>
        ))}
      </div>
      {onglet === 'reglages' && <Reglages />}
      {onglet === 'valeurs' && <Valeurs />}
      {onglet === 'modeles' && <Modeles />}
      {onglet === 'signet' && <Signet />}
    </div>
  )
}
