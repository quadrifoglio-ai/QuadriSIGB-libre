import { useEffect, useId, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import { Plus, Save, Trash2, X } from 'lucide-react'
import { demander, notifier } from '../lib/dialogue'
import { messageErreur } from '../lib/acquisitions'
import { useSite } from '../contexts/SiteContext'
import { useStatutsExemplaire } from '../hooks/useStatutsExemplaire'

const inputCls = 'w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary'
const VIDE = {
  code: '', nom: '', description: '', format: 'unimarc', separateur: ';', encodage: 'utf-8', type_doc: '', colonnes: {}, renommages: {},
  zones_ignorees: '', zones_ajoutees: [], creer_exemplaires: false, correspondance_995: {}, correspondance_valeurs: {}, site_id: null,
  fonds_id: null, statut_exemplaire: '', doublon: 'none', criteres_doublon: '', lier_autorites: false, zones_protegees: '', url_notice: '',
  est_depot: false, actif: true,
}
const CHAMPS_995 = [
  ['code_barres', 'Code-barres'], ['cote', 'Cote'], ['section', 'Section'], ['localisation_libelle', 'Localisation'],
  ['type_exemplaire', "Type d'exemplaire"], ['site_code', 'Bibliothèque'], ['statut', 'Statut'], ['note', 'Note'], ['proprietaire', 'Propriétaire'],
]
const LIBELLES_CRITERE: Record<string, string> = {
  isbn: 'ISBN', ean: 'EAN', issn: 'ISSN', titre_auteur: 'Titre et auteur', titre_auteur_editeur: 'Titre, auteur et éditeur', titre_edition: 'Titre et édition',
}

/** Table à deux colonnes pour une correspondance : une ligne par couple source et cible. */
function Paires({ titre, gauche, droite, valeur, onChange, options }: {
  titre: string; gauche: string; droite: string; valeur: Record<string, string>; onChange: (v: Record<string, string>) => void; options?: string[][]
}) {
  const [lignes, setLignes] = useState<[string, string][]>(Object.entries(valeur ?? {}))
  useEffect(() => { setLignes(Object.entries(valeur ?? {})) }, [JSON.stringify(valeur)]) // eslint-disable-line
  const pousser = (l: [string, string][]) => { setLignes(l); onChange(Object.fromEntries(l.filter(([a, b]) => a && b))) }
  return (
    <fieldset className="border border-gray-100 rounded-lg p-3">
      <legend className="text-xs font-semibold text-gray-600 px-1">{titre}</legend>
      <div className="space-y-1.5">
        {lignes.map(([a, b], i) => (
          <div key={i} className="flex gap-2 items-center">
            <input aria-label={gauche} placeholder={gauche} value={a} onChange={e => pousser(lignes.map((x, j) => j === i ? [e.target.value, x[1]] : x))} className={clsx(inputCls, 'font-mono')} />
            {options
              ? <select aria-label={droite} value={b} onChange={e => pousser(lignes.map((x, j) => j === i ? [x[0], e.target.value] : x))} className={inputCls}>
                  <option value="">Ignorer</option>{options.map(o => <option key={o[0]} value={o[0]}>{o[1]}</option>)}</select>
              : <input aria-label={droite} placeholder={droite} value={b} onChange={e => pousser(lignes.map((x, j) => j === i ? [x[0], e.target.value] : x))} className={clsx(inputCls, 'font-mono')} />}
            <button type="button" aria-label="Retirer cette ligne" onClick={() => pousser(lignes.filter((_, j) => j !== i))} className="p-1.5 text-gray-400 hover:text-red-500"><X size={14} /></button>
          </div>
        ))}
      </div>
      <button type="button" onClick={() => setLignes([...lignes, ['', '']])} className="mt-2 text-xs text-primary flex items-center gap-1"><Plus size={12} /> Ajouter une ligne</button>
    </fieldset>
  )
}

export default function AdminImportProfils() {
  const uid = useId()
  const qc = useQueryClient()
  const { sitesAgent: sites } = useSite()
  const { actifs: statuts } = useStatutsExemplaire()
  const { data: profils = [] } = useQuery<any[]>({ queryKey: ['import-profils-admin'], queryFn: () => axios.get('/api/import/profils').then(r => r.data) })
  const { data: fonds = [] } = useQuery<any[]>({ queryKey: ['fonds'], queryFn: () => axios.get('/api/fonds').then(r => r.data).catch(() => []) })
  const { data: types = [] } = useQuery<any[]>({ queryKey: ['types-notice'], queryFn: () => axios.get('/api/types-notice').then(r => r.data) })
  const { data: reglages } = useQuery<any>({ queryKey: ['import-reglages'], queryFn: () => axios.get('/api/import/reglages').then(r => r.data) })
  const [p, setP] = useState<any | null>(null)
  const [valeursTexte, setValeursTexte] = useState('')
  const ouvrir = (x: any) => { setP({ ...VIDE, ...x }); setValeursTexte(JSON.stringify(x.correspondance_valeurs ?? {}, null, 1)) }
  const maj = (k: string, v: unknown) => setP((o: any) => ({ ...o, [k]: v }))
  const critere = (brut: string) => (brut || '').split(',').filter(Boolean)
  const enregistrer = useMutation({
    mutationFn: () => {
      let correspondance_valeurs = {}
      try { correspondance_valeurs = JSON.parse(valeursTexte || '{}') } catch { throw new Error('json') }
      const corps = { ...p, correspondance_valeurs, type_doc: p.type_doc || null, site_id: p.site_id || null, fonds_id: p.fonds_id || null }
      return p.id ? axios.put(`/api/import/profils/${p.id}`, corps) : axios.post('/api/import/profils', corps)
    },
    onSuccess: () => { notifier('Profil enregistré.', 'succes'); setP(null); qc.invalidateQueries({ queryKey: ['import-profils-admin'] }); qc.invalidateQueries({ queryKey: ['import-profils'] }) },
    onError: (e: any) => notifier(e?.message === 'json' ? 'La correspondance des valeurs doit rester un JSON valide.' : messageErreur(e), 'erreur'),
  })
  const supprimer = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/import/profils/${id}`),
    onSuccess: () => { setP(null); qc.invalidateQueries({ queryKey: ['import-profils-admin'] }) },
    onError: e => notifier(messageErreur(e), 'erreur'),
  })
  const [crit, setCrit] = useState<string[]>([])
  const [proteges, setProteges] = useState('')
  useEffect(() => { if (reglages) { setCrit(critere(reglages.criteres_doublon)); setProteges(reglages.zones_protegees) } }, [reglages])
  const reglagesMut = useMutation({
    mutationFn: () => axios.put('/api/import/reglages', { criteres_doublon: crit.join(','), zones_protegees: proteges }),
    onSuccess: () => notifier('Réglages enregistrés.', 'succes'), onError: e => notifier(messageErreur(e), 'erreur'),
  })

  return (
    <div className="p-6 max-w-5xl">
      <h1 className="text-xl font-bold text-gray-900 mb-1">Profils d'import</h1>
      <p className="text-sm text-gray-500 mb-5">Un profil décrit le fichier d'une source et la façon de le recevoir. Chaque source s'ajoute ici, sans développement.</p>

      <section className="bg-white rounded-xl shadow-card p-4 mb-5 space-y-3">
        <h2 className="text-sm font-semibold text-gray-800">Doublons et zones protégées, pour tous les imports</h2>
        <div className="flex flex-wrap gap-3">
          {(reglages?.criteres_disponibles ?? []).map((c: string) => (
            <label key={c} className="text-sm flex items-center gap-1.5"><input type="checkbox" checked={crit.includes(c)} onChange={e => setCrit(e.target.checked ? [...crit, c] : crit.filter(x => x !== c))} /> {LIBELLES_CRITERE[c] ?? c}</label>
          ))}
        </div>
        <p className="text-xs text-gray-500">Le produit essaie les critères dans l'ordre où vous les cochez : {crit.map(c => LIBELLES_CRITERE[c] ?? c).join(', puis ') || 'aucun'}.</p>
        <div className="flex items-end gap-3">
          <div className="w-64"><label htmlFor={`${uid}-zp`} className="text-xs text-gray-500 block mb-1">Zones préservées au remplacement</label><input id={`${uid}-zp`} value={proteges} onChange={e => setProteges(e.target.value)} className={clsx(inputCls, 'font-mono')} /></div>
          <button disabled={!crit.length} onClick={() => reglagesMut.mutate()} className="flex items-center gap-1.5 px-3 py-2 border border-gray-200 rounded-lg text-sm text-gray-700 disabled:opacity-40"><Save size={14} /> Enregistrer</button>
        </div>
      </section>

      <div className="flex justify-end mb-3">
        <button onClick={() => ouvrir(VIDE)} className="flex items-center gap-1.5 px-3 py-2 bg-primary text-white rounded-lg text-sm"><Plus size={14} /> Nouveau profil</button>
      </div>
      <div className="bg-white rounded-xl shadow-card divide-y divide-gray-50">
        {profils.map(x => (
          <button key={x.id} onClick={() => ouvrir(x)} className="w-full text-left px-4 py-3 hover:bg-gray-50">
            <span className="font-medium text-gray-900">{x.nom}</span>
            {!x.actif && <span className="ml-2 text-xs text-gray-400">inactif</span>}
            <span className="ml-2 text-xs text-gray-400 uppercase">{x.format}</span>
            {x.creer_exemplaires && <span className="ml-2 text-xs text-blue-600">exemplaires</span>}
            {x.est_depot && <span className="ml-2 text-xs text-amber-600">dépôt</span>}
            {x.description && <span className="block text-xs text-gray-500 mt-0.5">{x.description}</span>}
          </button>
        ))}
      </div>

      {p && (
        <div className="fixed inset-0 z-50 flex items-start justify-center bg-black/40 p-4 overflow-auto" onClick={() => setP(null)}>
          <form role="dialog" aria-modal="true" aria-label="Profil d'import" onKeyDown={e => { if (e.key === 'Escape') setP(null) }}
            onSubmit={e => { e.preventDefault(); enregistrer.mutate() }} onClick={e => e.stopPropagation()}
            className="bg-white rounded-2xl shadow-2xl p-6 max-w-3xl w-full space-y-3">
            <h2 className="font-semibold text-gray-900">{p.id ? p.nom : 'Nouveau profil'}</h2>
            <div className="grid md:grid-cols-2 gap-3">
              <div><label htmlFor={`${uid}-n`} className="text-xs text-gray-500 block mb-1">Nom *</label><input id={`${uid}-n`} value={p.nom} onChange={e => maj('nom', e.target.value)} className={inputCls} autoFocus /></div>
              <div><label htmlFor={`${uid}-c`} className="text-xs text-gray-500 block mb-1">Code *</label><input id={`${uid}-c`} disabled={!!p.id} value={p.code} onChange={e => maj('code', e.target.value)} className={clsx(inputCls, 'font-mono')} placeholder="ma_source" /></div>
              <div className="md:col-span-2"><label htmlFor={`${uid}-d`} className="text-xs text-gray-500 block mb-1">Description</label><input id={`${uid}-d`} value={p.description ?? ''} onChange={e => maj('description', e.target.value)} className={inputCls} /></div>
              <div><label htmlFor={`${uid}-f`} className="text-xs text-gray-500 block mb-1">Format</label>
                <select id={`${uid}-f`} value={p.format} onChange={e => maj('format', e.target.value)} className={inputCls}>
                  <option value="unimarc">UNIMARC ISO 2709</option><option value="intermarc">Intermarc</option><option value="marc21">MARC 21 ISO 2709</option>
                  <option value="marcxml">MarcXML</option><option value="dublincore">Dublin Core</option><option value="csv">Fichier tabulé</option></select></div>
              <div><label htmlFor={`${uid}-t`} className="text-xs text-gray-500 block mb-1">Type de notice imposé</label>
                <select id={`${uid}-t`} value={p.type_doc ?? ''} onChange={e => maj('type_doc', e.target.value)} className={inputCls}>
                  <option value="">Celui du fichier</option>{types.map(t => <option key={t.code} value={t.code}>{t.libelle}</option>)}</select></div>
            </div>
            {p.format === 'csv' && <>
              <div className="grid grid-cols-2 gap-3">
                <div><label htmlFor={`${uid}-sep`} className="text-xs text-gray-500 block mb-1">Séparateur</label><input id={`${uid}-sep`} value={p.separateur} onChange={e => maj('separateur', e.target.value)} className={inputCls} /></div>
                <div><label htmlFor={`${uid}-enc`} className="text-xs text-gray-500 block mb-1">Encodage</label><input id={`${uid}-enc`} value={p.encodage} onChange={e => maj('encodage', e.target.value)} className={inputCls} /></div>
              </div>
              <Paires titre="Colonnes du fichier" gauche="En-tête de colonne" droite="Zone, par exemple 200$a" valeur={p.colonnes} onChange={v => maj('colonnes', v)} />
            </>}
            {p.format !== 'csv' && <Paires titre="Zones renommées" gauche="Zone du fichier" droite="Zone du catalogue" valeur={p.renommages} onChange={v => maj('renommages', v)} />}
            <div className="grid md:grid-cols-2 gap-3">
              <div><label htmlFor={`${uid}-zi`} className="text-xs text-gray-500 block mb-1">Zones à écarter (par exemple 9XX, 856)</label><input id={`${uid}-zi`} value={p.zones_ignorees ?? ''} onChange={e => maj('zones_ignorees', e.target.value)} className={clsx(inputCls, 'font-mono')} /></div>
              <div><label htmlFor={`${uid}-zp2`} className="text-xs text-gray-500 block mb-1">Zones préservées, propres à cette source</label><input id={`${uid}-zp2`} value={p.zones_protegees ?? ''} onChange={e => maj('zones_protegees', e.target.value)} className={clsx(inputCls, 'font-mono')} placeholder="Réglage général" /></div>
              <div><label htmlFor={`${uid}-dd`} className="text-xs text-gray-500 block mb-1">Doublons, par défaut</label>
                <select id={`${uid}-dd`} value={p.doublon} onChange={e => maj('doublon', e.target.value)} className={inputCls}>
                  <option value="none">Toujours ajouter</option><option value="isbn">Ignorer</option><option value="replace">Remplacer</option></select></div>
              <div><label htmlFor={`${uid}-cd`} className="text-xs text-gray-500 block mb-1">Critères propres, séparés par une virgule</label><input id={`${uid}-cd`} value={p.criteres_doublon ?? ''} onChange={e => maj('criteres_doublon', e.target.value)} className={clsx(inputCls, 'font-mono')} placeholder="ean,titre_auteur" /></div>
              <div className="md:col-span-2"><label htmlFor={`${uid}-u`} className="text-xs text-gray-500 block mb-1">Adresse de la notice chez le fournisseur, avec {'{isbn}'} (https)</label><input id={`${uid}-u`} value={p.url_notice ?? ''} onChange={e => maj('url_notice', e.target.value)} className={clsx(inputCls, 'font-mono')} /></div>
            </div>
            <div className="flex flex-wrap gap-4 text-sm">
              <label className="flex items-center gap-1.5"><input type="checkbox" checked={p.creer_exemplaires} onChange={e => maj('creer_exemplaires', e.target.checked)} /> Créer les exemplaires de la 995</label>
              <label className="flex items-center gap-1.5"><input type="checkbox" checked={p.est_depot} onChange={e => maj('est_depot', e.target.checked)} /> Ouvrir un dépôt à suivre</label>
              <label className="flex items-center gap-1.5"><input type="checkbox" checked={p.lier_autorites} onChange={e => maj('lier_autorites', e.target.checked)} /> Lier les autorités</label>
              <label className="flex items-center gap-1.5"><input type="checkbox" checked={p.actif} onChange={e => maj('actif', e.target.checked)} /> Actif</label>
            </div>
            {p.creer_exemplaires && <>
              <Paires titre="Lecture de la 995" gauche="Sous-zone" droite="Champ de l'exemplaire" valeur={p.correspondance_995} onChange={v => maj('correspondance_995', v)} options={CHAMPS_995} />
              <div className="grid md:grid-cols-3 gap-3">
                <div><label htmlFor={`${uid}-si`} className="text-xs text-gray-500 block mb-1">Bibliothèque par défaut</label>
                  <select id={`${uid}-si`} value={p.site_id ?? ''} onChange={e => maj('site_id', e.target.value ? Number(e.target.value) : null)} className={inputCls}><option value="">Au moment de l'import</option>{sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}</select></div>
                <div><label htmlFor={`${uid}-fo`} className="text-xs text-gray-500 block mb-1">Fonds</label>
                  <select id={`${uid}-fo`} value={p.fonds_id ?? ''} onChange={e => maj('fonds_id', e.target.value ? Number(e.target.value) : null)} className={inputCls}><option value="">Aucun</option>{fonds.map(f => <option key={f.id} value={f.id}>{f.nom}</option>)}</select></div>
                <div><label htmlFor={`${uid}-st`} className="text-xs text-gray-500 block mb-1">Statut donné</label>
                  <select id={`${uid}-st`} value={p.statut_exemplaire ?? ''} onChange={e => maj('statut_exemplaire', e.target.value)} className={inputCls}><option value="">Disponible</option>{statuts.map(s => <option key={s.code} value={s.code}>{s.libelle}</option>)}</select></div>
              </div>
              <div><label htmlFor={`${uid}-cv`} className="text-xs text-gray-500 block mb-1">Correspondance des valeurs, au format JSON</label>
                <textarea id={`${uid}-cv`} rows={3} value={valeursTexte} onChange={e => setValeursTexte(e.target.value)} className={clsx(inputCls, 'font-mono text-xs')} placeholder='{"section": {"ADU": "Adultes"}, "site_code": {"MDA": 3}}' /></div>
            </>}
            <div className="flex gap-2 pt-2">
              {p.id && !p.systeme && (
                <button type="button" onClick={async () => { if (await demander(`Supprimer le profil « ${p.nom} » ?`, 'Supprimer')) supprimer.mutate(p.id) }} className="flex items-center gap-1.5 px-3 py-2 text-sm text-red-600"><Trash2 size={14} /> Supprimer</button>
              )}
              <span className="flex-1" />
              <button type="button" onClick={() => setP(null)} className="px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600">Annuler</button>
              <button type="submit" disabled={!p.nom.trim() || !p.code.trim()} className="px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium disabled:opacity-40">Enregistrer</button>
            </div>
          </form>
        </div>
      )}
    </div>
  )
}
