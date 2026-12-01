import { useEffect, useId, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import { Plus, RefreshCw, Save, X } from 'lucide-react'
import { notifier } from '../lib/dialogue'
import { messageErreur } from '../lib/acquisitions'

const inputCls = 'w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary'
const CHAMPS_FIXES = [['_fulltext', 'Toutes les zones'], ['titre', 'Titre'], ['auteur', 'Auteur']]

const CHAMPS_995: [string, string, string][] = [
  ['fournisseur', 'Fournisseur', 'a'], ['proprietaire', 'Propriétaire', 'b'], ['bibliotheque', 'Bibliothèque de rattachement', 'c'],
  ['section', 'Secteur', 'd'], ['localisation', 'Localisation', 'e'], ['code_barres', 'Code-barres', 'f'], ['cote', 'Cote', 'k'],
  ['circulation', 'Catégorie de circulation', 'o'], ['type_doc', 'Type de document', 'r'], ['note', 'Note', 'u'], ['prix', 'Prix', 'v'],
  ['budget', 'Ligne budgétaire', 'w'], ['statut', 'Statut', 'x'], ['nouveaute', 'Nouveauté', 'y'], ['visibilite', 'Visibilité au portail', 'z'],
]

export default function AdminCatalogueReglages() {
  const uid = useId()
  const qc = useQueryClient()
  const { data } = useQuery<Record<string, string>>({ queryKey: ['catalogue-reglages'], queryFn: () => axios.get('/api/catalogue/reglages').then(r => r.data) })
  const { data: facettes = [] } = useQuery<any[]>({ queryKey: ['facettes-cfg'], queryFn: () => axios.get('/api/search/facets').then(r => r.data) })
  const { data: types = [] } = useQuery<any[]>({ queryKey: ['types-notice', 'tous'], queryFn: () => axios.get('/api/types-notice', { params: { actifs: false } }).then(r => r.data) })
  const { data: rda } = useQuery<Record<string, { contenu: string; mediation: string; support: string }>>({ queryKey: ['catalogue-rda'], queryFn: () => axios.get('/api/catalogue/rda').then(r => r.data) })
  const [tableRda, setTableRda] = useState<Record<string, { contenu: string; mediation: string; support: string }>>({})
  useEffect(() => { if (rda) setTableRda(rda) }, [rda])
  const saveRda = useMutation({
    mutationFn: () => axios.put('/api/catalogue/rda', { correspondance: tableRda }),
    onSuccess: () => { notifier('Correspondance RDA enregistrée.', 'succes'); qc.invalidateQueries({ queryKey: ['catalogue-rda'] }) },
    onError: e => notifier(messageErreur(e), 'erreur'),
  })
  const [v, setV] = useState<Record<string, string>>({})
  const [raccourcis, setRaccourcis] = useState<{ label: string; zone: string; sous_zone: string }[]>([])
  const [motifs, setMotifs] = useState<string[]>([])
  const [nouveauMotif, setNouveauMotif] = useState('')
  const [nouveauType, setNouveauType] = useState({ code: '', libelle: '' })
  useEffect(() => {
    if (!data) return
    setV(data)
    try { setRaccourcis(data.recherche_raccourcis ? JSON.parse(data.recherche_raccourcis) : []) } catch { setRaccourcis([]) }
    setMotifs((data.codes_pilon || '').split(',').map(x => x.trim()).filter(Boolean))
  }, [data])
  const champs = (v.recherche_champs_simple || '').split(',').filter(Boolean)
  const tous = [...CHAMPS_FIXES, ...facettes.filter(f => f.actif && !CHAMPS_FIXES.some(c => c[0] === f.facet_key || c[1] === f.label)).map(f => [f.facet_key, f.label])]
  const basculer = (c: string, on: boolean) => setV(x => ({ ...x, recherche_champs_simple: (on ? [...champs, c] : champs.filter(k => k !== c)).join(',') }))
  const save = useMutation({
    mutationFn: () => axios.put('/api/catalogue/reglages', { reglages: {
      ...v, recherche_raccourcis: raccourcis.length ? JSON.stringify(raccourcis.filter(r => r.label && r.zone)) : '', codes_pilon: motifs.join(','),
    } }),
    onSuccess: () => { notifier('Réglages enregistrés.', 'succes'); qc.invalidateQueries({ queryKey: ['catalogue-reglages'] }); qc.invalidateQueries({ queryKey: ['recherche-raccourcis'] }) },
    onError: e => notifier(messageErreur(e), 'erreur'),
  })
  const reindex = useMutation({
    mutationFn: () => axios.post('/api/search/reindex'),
    onSuccess: r => notifier(`${r.data.indexed} notices réindexées : leurs clés phonétiques sont à jour.`, 'succes'),
    onError: e => notifier(messageErreur(e), 'erreur'),
  })
  const { data: modeles = [] } = useQuery<any[]>({ queryKey: ['exemplaire-templates'], queryFn: () => axios.get('/api/exemplaire-templates').then(r => r.data) })
  const [modele, setModele] = useState({ nom: '', section: '', localisation: '', cote: '', type_doc: '' })
  const majModeles = () => qc.invalidateQueries({ queryKey: ['exemplaire-templates'] })
  const creerModele = useMutation({
    mutationFn: () => axios.post('/api/exemplaire-templates', modele),
    onSuccess: () => { setModele({ nom: '', section: '', localisation: '', cote: '', type_doc: '' }); majModeles() },
    onError: e => notifier(messageErreur(e), 'erreur'),
  })
  const retirerModele = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/exemplaire-templates/${id}`),
    onSuccess: majModeles, onError: e => notifier(messageErreur(e), 'erreur'),
  })
  const typeMut = useMutation({
    mutationFn: (corps: any) => axios.put('/api/types-notice', corps),
    onSuccess: () => { setNouveauType({ code: '', libelle: '' }); qc.invalidateQueries({ queryKey: ['types-notice'] }) },
    onError: e => notifier(messageErreur(e), 'erreur'),
  })
  return (
    <div className="p-6 max-w-3xl space-y-5">
      <h1 className="text-xl font-bold text-gray-900">Réglages du catalogue</h1>

      <section className="bg-white rounded-xl shadow-card p-4 space-y-3">
        <h2 className="text-sm font-semibold text-gray-800">Recherche simple</h2>
        <fieldset><legend className="text-xs text-gray-500 mb-1.5">Champs interrogés. Aucun choix : toutes les zones, le titre, l'auteur et les facettes.</legend>
          <div className="flex flex-wrap gap-3">{tous.map(([c, l]) => <label key={c} className="text-sm flex items-center gap-1.5"><input type="checkbox" checked={champs.includes(c)} onChange={e => basculer(c, e.target.checked)} /> {l}</label>)}</div>
        </fieldset>
        <label className="text-sm flex items-center gap-2"><input type="checkbox" checked={v.recherche_phonetique_active !== '0'} onChange={e => setV(x => ({ ...x, recherche_phonetique_active: e.target.checked ? '1' : '0' }))} /> Compléter par la recherche phonétique</label>
        <div className="flex items-end gap-3">
          <div className="w-64"><label htmlFor={`${uid}-s`} className="text-xs text-gray-500 block mb-1">Quand la recherche rend moins de (résultats)</label><input id={`${uid}-s`} inputMode="numeric" value={v.recherche_phonetique_seuil ?? ''} onChange={e => setV(x => ({ ...x, recherche_phonetique_seuil: e.target.value }))} className={inputCls} /></div>
          <button onClick={() => reindex.mutate()} disabled={reindex.isPending} className="flex items-center gap-1.5 px-3 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 disabled:opacity-40"><RefreshCw size={14} /> Réindexer le catalogue</button>
        </div>
      </section>

      <section className="bg-white rounded-xl shadow-card p-4 space-y-2">
        <h2 className="text-sm font-semibold text-gray-800">Raccourcis de la recherche avancée</h2>
        <p className="text-xs text-gray-500">Sans raccourci déclaré, l'écran garde sa liste d'origine.</p>
        {raccourcis.map((r, i) => (
          <div key={i} className="flex gap-2">
            <input aria-label="Libellé" placeholder="Libellé" value={r.label} onChange={e => setRaccourcis(l => l.map((x, j) => j === i ? { ...x, label: e.target.value } : x))} className={inputCls} />
            <input aria-label="Zone" placeholder="Zone" value={r.zone} onChange={e => setRaccourcis(l => l.map((x, j) => j === i ? { ...x, zone: e.target.value } : x))} className={clsx(inputCls, 'w-24 font-mono')} />
            <input aria-label="Sous-zone" placeholder="Sous-zone" value={r.sous_zone} onChange={e => setRaccourcis(l => l.map((x, j) => j === i ? { ...x, sous_zone: e.target.value } : x))} className={clsx(inputCls, 'w-24 font-mono')} />
            <button aria-label="Retirer" onClick={() => setRaccourcis(l => l.filter((_, j) => j !== i))} className="p-2 text-gray-400 hover:text-red-500"><X size={14} /></button>
          </div>
        ))}
        <button onClick={() => setRaccourcis(l => [...l, { label: '', zone: '', sous_zone: 'a' }])} className="text-xs text-primary flex items-center gap-1"><Plus size={12} /> Ajouter un raccourci</button>
      </section>

      <section className="bg-white rounded-xl shadow-card p-4 space-y-2">
        <h2 className="text-sm font-semibold text-gray-800">Cote proposée</h2>
        <label htmlFor={`${uid}-c`} className="text-xs text-gray-500 block">Règle : {'{classe}'} indice 676 ou 686, {'{auteur3}'} et {'{titre3}'} trois lettres, {'{section}'}, {'{annee}'}, {'{type}'}</label>
        <input id={`${uid}-c`} value={v.cote_regle ?? ''} onChange={e => setV(x => ({ ...x, cote_regle: e.target.value }))} className={clsx(inputCls, 'font-mono')} />
      <div className="w-72 pt-2"><label htmlFor={`${uid}-tm`} className="text-xs text-gray-500 block mb-1">Tomes manquants : taux de présence minimal d'une série (%)</label><input id={`${uid}-tm`} inputMode="numeric" value={v.series_manques_taux_min ?? ''} onChange={e => setV(x => ({ ...x, series_manques_taux_min: e.target.value }))} className={inputCls} /></div>
      </section>

      <section className="bg-white rounded-xl shadow-card p-4 space-y-2">
        <h2 className="text-sm font-semibold text-gray-800">Motifs de désherbage</h2>
        <ul className="flex flex-wrap gap-2">{motifs.map(m => (
          <li key={m} className="flex items-center gap-1 bg-gray-100 rounded-full px-3 py-1 text-sm">{m}<button aria-label={`Retirer ${m}`} onClick={() => setMotifs(l => l.filter(x => x !== m))} className="text-gray-400 hover:text-red-500"><X size={12} /></button></li>
        ))}</ul>
        <div className="flex gap-2">
          <input aria-label="Nouveau motif" placeholder="Nouveau motif" value={nouveauMotif} onChange={e => setNouveauMotif(e.target.value)} className={inputCls} />
          <button disabled={!nouveauMotif.trim()} onClick={() => { setMotifs(l => [...l, nouveauMotif.trim().replace(/,/g, ' ')]); setNouveauMotif('') }} className="px-3 py-2 border border-gray-200 rounded-lg text-sm disabled:opacity-40">Ajouter</button>
        </div>
      </section>

      <button onClick={() => save.mutate()} className="flex items-center gap-1.5 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium"><Save size={14} /> Enregistrer ces réglages</button>

      <section className="bg-white rounded-xl shadow-card p-4 space-y-2">
        <h2 className="text-sm font-semibold text-gray-800">Modèles d'exemplaire</h2>
        <p className="text-xs text-gray-500">Un modèle préremplit la fiche d'exemplaire. Chaque grille peut désigner le sien.</p>
        <ul className="text-sm divide-y divide-gray-50">
          {modeles.map(m => (
            <li key={m.id} className="flex items-center gap-2 py-1.5">
              <span className="flex-1">{m.nom}<span className="text-xs text-gray-400"> {[m.section, m.localisation, m.cote, m.type_doc].filter(Boolean).join(' · ')}</span></span>
              <button aria-label={`Supprimer le modèle ${m.nom}`} onClick={() => retirerModele.mutate(m.id)} className="p-1 text-gray-400 hover:text-red-500"><X size={13} /></button>
            </li>
          ))}
        </ul>
        <div className="grid grid-cols-2 md:grid-cols-5 gap-2">
          {([['nom', 'Nom du modèle'], ['section', 'Section'], ['localisation', 'Localisation'], ['cote', 'Cote'], ['type_doc', "Type d'exemplaire"]] as const).map(([k, l]) => (
            <input key={k} aria-label={l} placeholder={l} value={modele[k]} onChange={e => setModele(x => ({ ...x, [k]: e.target.value }))} className={inputCls} />
          ))}
        </div>
        <button disabled={!modele.nom.trim()} onClick={() => creerModele.mutate()} className="px-3 py-2 border border-gray-200 rounded-lg text-sm disabled:opacity-40">Ajouter le modèle</button>
      </section>

      <section className="bg-white rounded-xl shadow-card p-4 space-y-2" data-testid="reglage-995">
        <h2 className="text-sm font-semibold text-gray-800">Export des exemplaires en zone 995</h2>
        <p className="text-xs text-gray-500">Chaque donnée de l'exemplaire sort dans la sous-zone indiquée. Une case vide l'écarte de l'export. La Recommandation 995 ne prévoit ni le prix, ni le budget, ni le statut, ni la nouveauté, ni la visibilité : ces données occupent des sous-zones locales.</p>
        <div className="grid md:grid-cols-2 gap-x-6 gap-y-1">
          {CHAMPS_995.map(([cle, libelle, defaut]) => {
            let table: Record<string, string> = {}
            try { table = v.export_995_correspondance ? JSON.parse(v.export_995_correspondance) : {} } catch { table = {} }
            return (
              <label key={cle} className="flex items-center justify-between gap-2 text-sm">
                <span className="text-gray-700">{libelle}</span>
                <input aria-label={`Sous-zone : ${libelle}`} maxLength={1} value={table[cle] ?? defaut}
                  onChange={e => setV(x => ({ ...x, export_995_correspondance: JSON.stringify({ ...table, [cle]: e.target.value.toLowerCase() }) }))}
                  className="w-12 border border-gray-200 rounded px-2 py-1 text-sm text-center font-mono" />
              </label>
            )
          })}
        </div>
        <button onClick={() => save.mutate()} className="flex items-center gap-1.5 px-3 py-1.5 bg-primary text-white rounded-lg text-sm"><Save size={13} /> Enregistrer</button>
      </section>

      <section className="bg-white rounded-xl shadow-card p-4 space-y-2" data-testid="reglage-rda">
        <h2 className="text-sm font-semibold text-gray-800">Éléments RDA par type de notice</h2>
        <p className="text-xs text-gray-500">Le bouton RDA de la notice ajoute ces valeurs en zones 181 (type de contenu), 182 (type de médiation) et 183 (type de support, liste RDAfrCarrier). Les valeurs livrées suivent la liste du Comité français Unimarc et le mémo de catalogage de l'Abes.</p>
        <table className="text-sm w-full">
          <thead className="text-xs text-gray-500"><tr><th className="text-left font-medium py-1">Type</th><th className="font-medium">Contenu</th><th className="font-medium">Médiation</th><th className="font-medium">Support</th></tr></thead>
          <tbody>
            {types.map(t => {
              const trio = tableRda[t.code] ?? { contenu: '', mediation: '', support: '' }
              const champ = (nom: 'contenu' | 'mediation' | 'support', taille: number) => (
                <td className="text-center py-0.5"><input aria-label={`${nom} : ${t.libelle}`} maxLength={taille} value={trio[nom]}
                  onChange={e => setTableRda(x => ({ ...x, [t.code]: { ...trio, [nom]: e.target.value.toLowerCase() } }))}
                  className="w-16 border border-gray-200 rounded px-2 py-1 text-center font-mono" /></td>
              )
              return <tr key={t.code}><td className="py-0.5 text-gray-700">{t.libelle}</td>{champ('contenu', 3)}{champ('mediation', 1)}{champ('support', 3)}</tr>
            })}
          </tbody>
        </table>
        <button onClick={() => saveRda.mutate()} className="flex items-center gap-1.5 px-3 py-1.5 bg-primary text-white rounded-lg text-sm"><Save size={13} /> Enregistrer la correspondance</button>
      </section>

      <section className="bg-white rounded-xl shadow-card p-4 space-y-2">
        <h2 className="text-sm font-semibold text-gray-800">Types de notice</h2>
        <p className="text-xs text-gray-500">Un nouveau type s'offre aussitôt au catalogage et aux grilles. Les types d'exemplaire se règlent dans Administration, Types de document.</p>
        <ul className="grid md:grid-cols-2 gap-1.5">
          {types.map(t => (
            <li key={t.code} className="flex items-center gap-2 text-sm">
              <input aria-label={`Libellé du type ${t.code}`} defaultValue={t.libelle} onBlur={e => { if (e.target.value !== t.libelle) typeMut.mutate({ ...t, libelle: e.target.value }) }} className={inputCls} />
              <label className="text-xs text-gray-500 flex items-center gap-1 shrink-0"><input type="checkbox" checked={t.actif} onChange={e => typeMut.mutate({ ...t, actif: e.target.checked })} /> Actif</label>
            </li>
          ))}
        </ul>
        <div className="flex gap-2 pt-1">
          <input aria-label="Code du type" placeholder="code_court" value={nouveauType.code} onChange={e => setNouveauType(x => ({ ...x, code: e.target.value }))} className={clsx(inputCls, 'w-40 font-mono')} />
          <input aria-label="Libellé du type" placeholder="Libellé" value={nouveauType.libelle} onChange={e => setNouveauType(x => ({ ...x, libelle: e.target.value }))} className={inputCls} />
          <button disabled={!nouveauType.code || !nouveauType.libelle} onClick={() => typeMut.mutate(nouveauType)} className="px-3 py-2 border border-gray-200 rounded-lg text-sm disabled:opacity-40">Ajouter</button>
        </div>
      </section>
    </div>
  )
}
