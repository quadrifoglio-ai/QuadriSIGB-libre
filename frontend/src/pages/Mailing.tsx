import { Fragment, useEffect, useId, useState } from 'react'
import { Mail, Save, Trash2, Download, Send, Paperclip, Image as ImageIcon, X, FileBarChart, Plus } from 'lucide-react'
import { api } from '../lib/api'
import { dateFr } from '../lib/format'
import { demander, messageErreur, notifier } from '../lib/dialogue'
import { useSite } from '../contexts/SiteContext'
import RichTextEditor from '../components/RichTextEditor'

const champ = 'w-full border border-gray-200 rounded-lg px-3 py-2 text-sm'
const etiquette = 'text-xs font-medium text-gray-600 block mb-1'
const SEPARATEURS = [['point-virgule', 'Point-virgule ( ; )'], ['virgule', 'Virgule ( , )'], ['tabulation', 'Tabulation'], ['barre', 'Barre verticale ( | )']]
const ETATS: Record<string, string> = { brouillon: 'Brouillon', en_cours: 'En cours', terminee: 'Terminée', interrompue: 'Interrompue' }

/** Un nom de fichier reste du texte, même placé dans un attribut du message. */
function echapper(texte: string) {
  return texte.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;')
}

function enregistrerFichier(contenu: Blob, nom: string) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(contenu); a.download = nom; a.click()
}

/** Liste à choix multiples compacte, cochée valeur par valeur. */
function Choix({ libelle, valeurs, choisis, surChange }: { libelle: string; valeurs: { v: string; l: string }[]; choisis: string[]; surChange: (l: string[]) => void }) {
  return (
    <fieldset className="border border-gray-100 rounded-lg p-2">
      <legend className="text-xs font-medium text-gray-600 px-1">{libelle}</legend>
      <div className="max-h-28 overflow-y-auto space-y-0.5">
        {valeurs.length === 0 && <p className="text-[11px] text-gray-400 px-1">Aucune valeur renseignée</p>}
        {valeurs.map(o => (
          <label key={o.v} className="flex items-center gap-1.5 text-xs text-gray-700 cursor-pointer">
            <input type="checkbox" checked={choisis.includes(o.v)} onChange={e => surChange(e.target.checked ? [...choisis, o.v] : choisis.filter(x => x !== o.v))} />{o.l}
          </label>))}
      </div>
    </fieldset>
  )
}

function Criteres({ criteres, surChange, ref_ }: { criteres: any; surChange: (c: any) => void; ref_: any }) {
  const uid = useId()
  const liste = (cle: string) => (criteres[cle] ?? []).map(String)
  const poser = (cle: string, v: any) => surChange({ ...criteres, [cle]: v })
  return (
    <div className="grid grid-cols-1 md:grid-cols-3 gap-3" data-testid="criteres">
      <Choix libelle="Public" valeurs={(ref_.types_usager ?? []).map((t: any) => ({ v: t.code, l: t.libelle }))} choisis={liste('types_usager')} surChange={l => poser('types_usager', l)} />
      <Choix libelle="Catégorie socioprofessionnelle" valeurs={(ref_.csp ?? []).map((t: any) => ({ v: t.code, l: t.libelle }))} choisis={liste('csp')} surChange={l => poser('csp', l)} />
      <Choix libelle="Bibliothèque" valeurs={(ref_.sites ?? []).map((t: any) => ({ v: String(t.id), l: t.nom }))} choisis={liste('sites')} surChange={l => poser('sites', l)} />
      <Choix libelle="Secteur" valeurs={(ref_.secteurs ?? []).map((v: string) => ({ v, l: v }))} choisis={liste('secteurs')} surChange={l => poser('secteurs', l)} />
      <Choix libelle="Lieu d'habitation" valeurs={(ref_.villes ?? []).map((v: string) => ({ v, l: v }))} choisis={liste('villes')} surChange={l => poser('villes', l)} />
      <Choix libelle="Abonnement" valeurs={(ref_.abonnements ?? []).map((t: any) => ({ v: String(t.id), l: t.nom }))} choisis={liste('abonnements')} surChange={l => poser('abonnements', l)} />
      {(ref_.centres ?? []).length > 0 && <Choix libelle="Centres d'intérêt" valeurs={ref_.centres.map((t: any) => ({ v: String(t.id), l: t.libelle }))} choisis={liste('centres')} surChange={l => poser('centres', l)} />}
      <div className="grid grid-cols-2 gap-2">
        <div><label className={etiquette} htmlFor={`${uid}-min`}>Âge de</label><input id={`${uid}-min`} type="number" min={0} className={champ} value={criteres.age_min ?? ''} onChange={e => poser('age_min', e.target.value)} /></div>
        <div><label className={etiquette} htmlFor={`${uid}-max`}>à</label><input id={`${uid}-max`} type="number" min={0} className={champ} value={criteres.age_max ?? ''} onChange={e => poser('age_max', e.target.value)} /></div>
      </div>
      <div><label className={etiquette} htmlFor={`${uid}-emp`}>A emprunté depuis (mois)</label><input id={`${uid}-emp`} type="number" min={1} className={champ} value={criteres.emprunteurs_depuis_mois ?? ''} onChange={e => poser('emprunteurs_depuis_mois', e.target.value)} /></div>
      <div className="grid grid-cols-2 gap-2">
        <div><label className={etiquette} htmlFor={`${uid}-ch`}>Autre champ</label>
          <select id={`${uid}-ch`} className={champ} value={criteres.champ_code ?? ''} onChange={e => poser('champ_code', e.target.value)}><option value="">-</option>{(ref_.champs ?? []).map((c: any) => <option key={c.code} value={c.code}>{c.libelle}</option>)}</select></div>
        <div><label className={etiquette} htmlFor={`${uid}-val`}>Valeur</label><input id={`${uid}-val`} className={champ} value={criteres.champ_valeur ?? ''} onChange={e => poser('champ_valeur', e.target.value)} /></div>
      </div>
      <label className="flex items-center gap-2 text-xs text-gray-700"><input type="checkbox" checked={!!criteres.abonnement_valide} onChange={e => poser('abonnement_valide', e.target.checked)} />Abonnement en cours de validité</label>
    </div>
  )
}

function usePublic(criteres: any, lettre: boolean) {
  const [a, setA] = useState<any>(null)
  useEffect(() => {
    const t = setTimeout(() => api.post('/mailing/apercu', { criteres, lettre_information: lettre }).then(r => setA(r.data)).catch(() => setA(null)), 300)
    return () => clearTimeout(t)
  }, [JSON.stringify(criteres), lettre])
  return a
}

function Publics({ ref_, requetes, recharger }: { ref_: any; requetes: any[]; recharger: () => void }) {
  const uid = useId()
  const [criteres, setCriteres] = useState<any>({})
  const [titre, setTitre] = useState('')
  const [separateur, setSeparateur] = useState('point-virgule')
  const a = usePublic(criteres, false)
  async function enregistrer() {
    try { await api.post('/mailing/requetes', { titre, criteres }); setTitre(''); recharger(); notifier('Requête enregistrée', 'succes') } catch (e) { notifier(messageErreur(e), 'erreur') }
  }
  async function exporter() {
    const r = await api.post('/mailing/publipostage', { criteres, separateur }, { responseType: 'blob' })
    enregistrerFichier(r.data, 'publipostage.csv')
  }
  return (
    <div className="space-y-4">
      <div className="bg-white border rounded-xl p-4 space-y-3">
        <div className="flex items-center gap-2">
          <label className="sr-only" htmlFor={`${uid}-req`}>Requête enregistrée</label>
          <select id={`${uid}-req`} className={champ + ' max-w-xs'} defaultValue="" onChange={e => { const r = requetes.find(x => String(x.id) === e.target.value); setCriteres(r ? r.criteres : {}) }}>
            <option value="">Partir d'une requête enregistrée…</option>{requetes.map(r => <option key={r.id} value={r.id}>{r.titre}</option>)}
          </select>
          <button className="text-xs text-gray-500 hover:text-gray-700" onClick={() => setCriteres({})}>Tout effacer</button>
        </div>
        <Criteres criteres={criteres} surChange={setCriteres} ref_={ref_} />
      </div>
      <div className="bg-white border rounded-xl p-4">
        <p className="text-sm text-gray-800" data-testid="decompte">
          <strong>{a?.lecteurs ?? '…'}</strong> lecteurs répondent à ces critères, <strong>{a?.joignables_courriel ?? '…'}</strong> joignables par courriel, <strong>{a?.joignables_lettre ?? '…'}</strong> acceptent la lettre d'information.
        </p>
        {a?.extrait?.length > 0 && <table className="w-full text-xs mt-3"><thead><tr className="text-left text-gray-400"><th className="py-1">Lecteur</th><th>Courriel</th><th>Ville</th><th>Bibliothèque</th></tr></thead>
          <tbody>{a.extrait.map((d: any) => <tr key={d.id} className="border-t border-gray-50"><td className="py-1">{d.prenom} {d.nom}</td><td>{d.email}</td><td>{d.ville}</td><td>{d.site_nom}</td></tr>)}</tbody></table>}
        <div className="flex flex-wrap items-end gap-3 mt-4 pt-3 border-t border-gray-100">
          <div className="flex-1 min-w-48"><label className={etiquette} htmlFor={`${uid}-t`}>Enregistrer cette requête</label><input id={`${uid}-t`} className={champ} value={titre} onChange={e => setTitre(e.target.value)} placeholder="Titre de la requête" /></div>
          <button disabled={!titre.trim()} onClick={enregistrer} className="px-3 py-2 rounded-lg border border-gray-200 text-sm flex items-center gap-1.5 disabled:opacity-40"><Save size={13} />Enregistrer</button>
          <div><label className={etiquette} htmlFor={`${uid}-sep`}>Séparateur du fichier de publipostage</label>
            <select id={`${uid}-sep`} className={champ} value={separateur} onChange={e => setSeparateur(e.target.value)}>{SEPARATEURS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></div>
          <button onClick={exporter} className="px-3 py-2 rounded-lg border border-gray-200 text-sm flex items-center gap-1.5"><Download size={13} />Publipostage</button>
        </div>
      </div>
      {requetes.length > 0 && <div className="bg-white border rounded-xl p-4"><p className={etiquette}>Requêtes enregistrées</p>
        {requetes.map(r => <div key={r.id} className="flex items-center justify-between py-1 text-sm border-t border-gray-50"><button className="text-primary hover:underline" onClick={() => setCriteres(r.criteres)}>{r.titre}</button>
          <button aria-label={`Retirer la requête ${r.titre}`} className="text-gray-400 hover:text-red-500" onClick={async () => { if (await demander(`Retirer la requête « ${r.titre} » ?`)) { await api.delete(`/mailing/requetes/${r.id}`); recharger() } }}><Trash2 size={13} /></button></div>)}
      </div>}
    </div>
  )
}

function Redaction({ id, ref_, requetes, modeles, surFin }: { id: number | null; ref_: any; requetes: any[]; modeles: any[]; surFin: () => void }) {
  const uid = useId()
  const { siteActif } = useSite()
  const [c, setC] = useState<any>({ titre: '', sujet: '', corps: '', criteres: {}, lettre_information: true, masquer_destinataires: true, expediteur_libelle: '' })
  const [campagneId, setCampagneId] = useState<number | null>(id)
  const [pieces, setPieces] = useState<any[]>([])
  const [version, setVersion] = useState(0)
  const a = usePublic(c.criteres, c.lettre_information)
  useEffect(() => {
    if (!id) return
    api.get(`/mailing/campagnes/${id}`).then(r => { setC(r.data); setPieces(r.data.pieces); setVersion(v => v + 1) })
  }, [id])
  async function sauver(): Promise<number | null> {
    const corps = { titre: c.titre, sujet: c.sujet, corps: c.corps, criteres: c.criteres, requete_id: c.requete_id ?? null, lettre_information: !!c.lettre_information,
      masquer_destinataires: !!c.masquer_destinataires, expediteur_libelle: c.expediteur_libelle || null, site_id: c.site_id ?? null }
    try {
      if (campagneId) { await api.put(`/mailing/campagnes/${campagneId}`, corps); return campagneId }
      const r = await api.post('/mailing/campagnes', corps); setCampagneId(r.data.id); return r.data.id
    } catch (e) { notifier(messageErreur(e), 'erreur'); return null }
  }
  async function joindre(fichier: File, en_ligne: boolean) {
    const ident = await sauver()
    if (!ident) return
    const f = new FormData(); f.append('fichier', fichier)
    try {
      const r = await api.post(`/mailing/campagnes/${ident}/pieces`, f, { params: { en_ligne } })
      setPieces(l => [...l, { id: r.data.id, fichier: fichier.name, en_ligne }])
      if (en_ligne) { setC((x: any) => ({ ...x, corps: `${x.corps}<p><img src="${echapper(r.data.cid)}" alt="${echapper(fichier.name)}"></p>` })); setVersion(v => v + 1) }
    } catch (e) { notifier(messageErreur(e), 'erreur') }
  }
  async function lancer() {
    const ident = await sauver()
    if (!ident) return
    if (!await demander(`Envoyer à ${c.lettre_information ? a?.joignables_lettre : a?.joignables_courriel} destinataires ?`)) return
    try { const r = await api.post(`/mailing/campagnes/${ident}/lancer`); notifier(`Envoi lancé vers ${r.data.total} destinataires`, 'succes'); surFin() } catch (e) { notifier(messageErreur(e), 'erreur') }
  }
  return (
    <div className="space-y-4" data-testid="redaction">
      <div className="bg-white border rounded-xl p-4 space-y-3">
        <div className="grid grid-cols-2 gap-3">
          <div><label className={etiquette} htmlFor={`${uid}-t`}>Titre interne</label><input id={`${uid}-t`} className={champ} value={c.titre} onChange={e => setC({ ...c, titre: e.target.value })} /></div>
          <div><label className={etiquette} htmlFor={`${uid}-m`}>Partir d'un modèle</label>
            <select id={`${uid}-m`} className={champ} defaultValue="" onChange={e => { const m = modeles.find(x => String(x.id) === e.target.value); if (m) { setC({ ...c, sujet: m.sujet, corps: m.corps }); setVersion(v => v + 1) } }}><option value="">Aucun</option>{modeles.map(m => <option key={m.id} value={m.id}>{m.titre}</option>)}</select></div>
          <div><label className={etiquette} htmlFor={`${uid}-s`}>Objet</label><input id={`${uid}-s`} className={champ} value={c.sujet} onChange={e => setC({ ...c, sujet: e.target.value })} /></div>
          <div><label className={etiquette} htmlFor={`${uid}-x`}>Expéditeur <span className="text-gray-400 font-normal">(vide : celui du connecteur)</span></label><input id={`${uid}-x`} className={champ} value={c.expediteur_libelle ?? ''} onChange={e => setC({ ...c, expediteur_libelle: e.target.value })} placeholder="Médiathèque <contact@exemple.org>" /></div>
        </div>
        <div><span className={etiquette}>Message</span><RichTextEditor key={version} value={c.corps} onChange={h => setC((x: any) => ({ ...x, corps: h }))} /></div>
        <p className="text-[11px] text-gray-400">Variables : {'{{prenom}}'}, {'{{nom}}'}, {'{{numero}}'}, {'{{site_nom}}'}, {'{{nom_bibliotheque}}'}. Liens et mise en forme viennent de la barre d'outils. Une image insérée paraît dans le message reçu ; l'éditeur montre son nom.</p>
        <div className="flex flex-wrap items-center gap-2">
          <label className="px-3 py-1.5 rounded-lg border border-gray-200 text-xs flex items-center gap-1.5 cursor-pointer"><Paperclip size={12} />Joindre un fichier<input type="file" className="hidden" onChange={e => { const f = e.target.files?.[0]; if (f) joindre(f, false); e.target.value = '' }} /></label>
          <label className="px-3 py-1.5 rounded-lg border border-gray-200 text-xs flex items-center gap-1.5 cursor-pointer"><ImageIcon size={12} />Insérer une image<input type="file" accept="image/*" className="hidden" onChange={e => { const f = e.target.files?.[0]; if (f) joindre(f, true); e.target.value = '' }} /></label>
          {pieces.map(p => <span key={p.id} className="text-xs bg-gray-100 rounded-full px-2 py-1 flex items-center gap-1">{p.fichier}<button aria-label={`Retirer ${p.fichier}`} onClick={async () => { await api.delete(`/mailing/campagnes/${campagneId}/pieces/${p.id}`); setPieces(l => l.filter(x => x.id !== p.id)) }}><X size={11} /></button></span>)}
        </div>
      </div>
      <div className="bg-white border rounded-xl p-4 space-y-3">
        <div className="flex items-center gap-2">
          <label className="sr-only" htmlFor={`${uid}-r`}>Requête</label>
          <select id={`${uid}-r`} className={champ + ' max-w-xs'} value={c.requete_id ?? ''} onChange={e => { const r = requetes.find(x => String(x.id) === e.target.value); setC({ ...c, requete_id: r?.id ?? null, criteres: r ? r.criteres : c.criteres }) }}>
            <option value="">Destinataires : critères libres</option>{requetes.map(r => <option key={r.id} value={r.id}>{r.titre}</option>)}
          </select>
        </div>
        <Criteres criteres={c.criteres} surChange={v => setC({ ...c, criteres: v, requete_id: null })} ref_={ref_} />
        <div className="flex flex-wrap gap-5 text-sm text-gray-700">
          <label className="flex items-center gap-2"><input type="checkbox" checked={!!c.lettre_information} onChange={e => setC({ ...c, lettre_information: e.target.checked })} />Lettre d'information : respecter le refus du lecteur et ajouter le lien de désinscription</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={!!c.masquer_destinataires} onChange={e => setC({ ...c, masquer_destinataires: e.target.checked })} />Masquer les destinataires : un message par personne</label>
        </div>
        <p className="text-sm text-gray-800"><strong data-testid="destinataires-joignables">{(c.lettre_information ? a?.joignables_lettre : a?.joignables_courriel) ?? '…'}</strong> destinataires joignables.</p>
      </div>
      <div className="flex justify-end gap-2">
        <button onClick={surFin} className="px-4 py-2 rounded-lg bg-gray-100 text-sm">Fermer</button>
        <button disabled={!c.titre.trim() || !c.sujet.trim()} onClick={async () => { if (await sauver()) notifier('Brouillon enregistré', 'succes') }} className="px-4 py-2 rounded-lg border border-gray-200 text-sm disabled:opacity-40">Enregistrer le brouillon</button>
        <button disabled={!c.titre.trim() || !c.sujet.trim() || !c.corps.trim()} onClick={lancer} className="px-4 py-2 rounded-lg bg-primary text-white text-sm font-medium flex items-center gap-2 disabled:opacity-40"><Send size={13} />Envoyer</button>
      </div>
    </div>
  )
}

function Campagnes({ ref_, requetes, modeles }: { ref_: any; requetes: any[]; modeles: any[] }) {
  const [liste, setListe] = useState<any[]>([])
  const [ouverte, setOuverte] = useState<number | 'nouvelle' | null>(null)
  const [detail, setDetail] = useState<any>(null)
  const charger = () => api.get('/mailing/campagnes').then(r => setListe(r.data))
  useEffect(() => { charger() }, [ouverte])
  useEffect(() => {
    if (!liste.some(c => c.statut === 'en_cours')) return
    const t = setInterval(charger, 5000); return () => clearInterval(t)
  }, [liste])
  if (ouverte) return <Redaction id={ouverte === 'nouvelle' ? null : ouverte} ref_={ref_} requetes={requetes} modeles={modeles} surFin={() => setOuverte(null)} />
  async function exporter(id: number) {
    const r = await api.get(`/mailing/campagnes/${id}/destinataires.csv`, { responseType: 'blob' })
    enregistrerFichier(r.data, `destinataires_${id}.csv`)
  }
  return (
    <div className="space-y-3">
      <div className="flex justify-end"><button onClick={() => setOuverte('nouvelle')} className="px-4 py-2 rounded-lg bg-primary text-white text-sm font-medium flex items-center gap-2"><Plus size={14} />Nouvelle campagne</button></div>
      <div className="bg-white border rounded-xl overflow-hidden">
        <table className="w-full text-sm"><thead className="bg-gray-50 text-xs text-gray-400 uppercase"><tr><th className="px-4 py-2 text-left">Campagne</th><th className="px-4 py-2 text-left">État</th><th className="px-4 py-2 text-right">Envoyés</th><th className="px-4 py-2 text-right">Échecs</th><th className="px-4 py-2 text-left">Lancée le</th><th /></tr></thead>
          <tbody>{liste.map(c => (
            <tr key={c.id} className="border-t border-gray-50">
              <td className="px-4 py-2">{c.titre}<span className="block text-xs text-gray-400">{c.sujet}</span></td>
              <td className="px-4 py-2 text-xs">{ETATS[c.statut] ?? c.statut}</td>
              <td className="px-4 py-2 text-right">{c.envoyes}/{c.total}</td><td className={`px-4 py-2 text-right ${c.erreurs ? 'text-red-600' : ''}`}>{c.erreurs}</td>
              <td className="px-4 py-2 text-xs">{dateFr(c.lancee_le)}</td>
              <td className="px-4 py-2 text-right whitespace-nowrap space-x-2 text-xs">
                {c.statut === 'brouillon' && <button className="text-primary" onClick={() => setOuverte(c.id)}>Reprendre</button>}
                {c.statut === 'en_cours' && <button className="text-red-600" onClick={async () => { await api.post(`/mailing/campagnes/${c.id}/interrompre`); charger() }}>Interrompre</button>}
                {c.statut !== 'brouillon' && <button className="text-primary" onClick={() => api.get(`/mailing/campagnes/${c.id}`).then(r => setDetail(r.data))}>Détail</button>}
                <button className="text-primary" onClick={() => exporter(c.id)}>Destinataires</button>
                {c.statut !== 'en_cours' && <button aria-label={`Supprimer ${c.titre}`} className="text-gray-400 hover:text-red-500" onClick={async () => { if (await demander(`Supprimer la campagne « ${c.titre} » ?`)) { await api.delete(`/mailing/campagnes/${c.id}`); charger() } }}><Trash2 size={12} className="inline" /></button>}
              </td>
            </tr>))}
            {liste.length === 0 && <tr><td colSpan={6} className="px-4 py-8 text-center text-gray-400">Aucune campagne</td></tr>}
          </tbody></table>
      </div>
      {detail && <div className="bg-white border rounded-xl p-4"><div className="flex justify-between mb-2"><p className="text-sm font-semibold">{detail.titre}</p><button aria-label="Fermer le détail" onClick={() => setDetail(null)}><X size={14} /></button></div>
        <table className="w-full text-xs"><thead><tr className="text-left text-gray-400"><th>Adresse</th><th>État</th><th>Motif</th></tr></thead><tbody>{detail.destinataires.map((d: any) => <tr key={d.id} className="border-t border-gray-50"><td className="py-1">{d.email}</td><td>{d.statut === 'envoye' ? 'Envoyé' : d.statut === 'erreur' ? 'Échec' : 'En attente'}</td><td className="text-red-600">{d.erreur}</td></tr>)}</tbody></table></div>}
    </div>
  )
}

function Modeles({ modeles, recharger }: { modeles: any[]; recharger: () => void }) {
  const uid = useId()
  const [m, setM] = useState<any>(null)
  const [version, setVersion] = useState(0)
  async function enregistrer() {
    try {
      if (m.id) await api.put(`/mailing/modeles/${m.id}`, m); else await api.post('/mailing/modeles', m)
      setM(null); recharger(); notifier('Modèle enregistré', 'succes')
    } catch (e) { notifier(messageErreur(e), 'erreur') }
  }
  if (m) return (
    <div className="bg-white border rounded-xl p-4 space-y-3">
      <div className="grid grid-cols-3 gap-3">
        <div><label className={etiquette} htmlFor={`${uid}-t`}>Titre</label><input id={`${uid}-t`} className={champ} value={m.titre} onChange={e => setM({ ...m, titre: e.target.value })} /></div>
        <div><label className={etiquette} htmlFor={`${uid}-s`}>Objet</label><input id={`${uid}-s`} className={champ} value={m.sujet} onChange={e => setM({ ...m, sujet: e.target.value })} /></div>
        <div><label className={etiquette} htmlFor={`${uid}-u`}>Usage</label><select id={`${uid}-u`} className={champ} value={m.usage_modele} onChange={e => setM({ ...m, usage_modele: e.target.value })}><option value="tous">Fiche lecteur et campagnes</option><option value="lecteur">Fiche lecteur</option><option value="campagne">Campagnes</option></select></div>
      </div>
      <RichTextEditor key={version} value={m.corps} onChange={h => setM((x: any) => ({ ...x, corps: h }))} />
      <div className="flex justify-end gap-2"><button className="px-4 py-2 rounded-lg bg-gray-100 text-sm" onClick={() => setM(null)}>Annuler</button><button disabled={!m.titre?.trim() || !m.sujet?.trim()} onClick={enregistrer} className="px-4 py-2 rounded-lg bg-primary text-white text-sm disabled:opacity-40">Enregistrer</button></div>
    </div>
  )
  return (
    <div className="space-y-2">
      <div className="flex justify-end"><button onClick={() => { setM({ titre: '', sujet: '', corps: '', usage_modele: 'tous', actif: true }); setVersion(v => v + 1) }} className="px-4 py-2 rounded-lg bg-primary text-white text-sm flex items-center gap-2"><Plus size={14} />Nouveau modèle</button></div>
      {modeles.map(x => <div key={x.id} className="bg-white border rounded-xl px-4 py-3 flex items-center justify-between text-sm"><span>{x.titre}<span className="block text-xs text-gray-400">{x.sujet}</span></span>
        <span className="space-x-3 text-xs"><button className="text-primary" onClick={() => { setM(x); setVersion(v => v + 1) }}>Modifier</button><button className="text-red-600" onClick={async () => { if (await demander(`Retirer le modèle « ${x.titre} » ?`)) { await api.delete(`/mailing/modeles/${x.id}`); recharger() } }}>Retirer</button></span></div>)}
    </div>
  )
}

function Rapports() {
  const [l, setL] = useState<any[]>([])
  const [ouvert, setOuvert] = useState<number | null>(null)
  useEffect(() => { api.get('/mailing/echanges').then(r => setL(r.data)) }, [])
  return (
    <div className="bg-white border rounded-xl overflow-hidden" data-testid="rapports-echange">
      <table className="w-full text-sm"><thead className="bg-gray-50 text-xs text-gray-400 uppercase"><tr><th className="px-4 py-2 text-left">Date</th><th className="px-4 py-2 text-left">Sens</th><th className="px-4 py-2 text-left">Objet</th><th className="px-4 py-2 text-left">Agent</th><th className="px-4 py-2 text-right">Lignes</th><th className="px-4 py-2 text-right">Refus</th></tr></thead>
        <tbody>{l.map(r => <Fragment key={r.id}>
          <tr className="border-t border-gray-50" onClick={() => setOuvert(ouvert === r.id ? null : r.id)}>
            <td className="px-4 py-2 text-xs">{dateFr(r.created_at)}</td><td className="px-4 py-2 text-xs">{r.sens === 'import' ? 'Import' : 'Export'}</td><td className="px-4 py-2">{r.objet}{r.fichier ? ` (${r.fichier})` : ''}</td><td className="px-4 py-2 text-xs">{r.agent_login}</td><td className="px-4 py-2 text-right">{r.nb_lignes}</td>
            <td className={`px-4 py-2 text-right ${r.nb_refus ? 'text-red-600 cursor-pointer underline' : ''}`}>{r.nb_refus}</td>
          </tr>
          {ouvert === r.id && r.detail.length > 0 && <tr><td colSpan={6} className="px-4 py-2 bg-gray-50"><ul className="text-xs space-y-0.5">{r.detail.map((d: any, i: number) => <li key={i}>Ligne {d.ligne} : {d.titre} : {d.motif}</li>)}</ul></td></tr>}
        </Fragment>)}
          {l.length === 0 && <tr><td colSpan={6} className="px-4 py-8 text-center text-gray-400">Aucun échange enregistré</td></tr>}
        </tbody></table>
    </div>
  )
}

/** Outil unique de mailing, de lettre d'information et de publipostage. */
export default function Mailing() {
  const [onglet, setOnglet] = useState<'public' | 'campagnes' | 'modeles' | 'rapports'>('public')
  const [ref_, setRef] = useState<any>({})
  const [requetes, setRequetes] = useState<any[]>([])
  const [modeles, setModeles] = useState<any[]>([])
  const chargerRequetes = () => api.get('/mailing/requetes').then(r => setRequetes(r.data))
  const chargerModeles = () => api.get('/mailing/modeles').then(r => setModeles(r.data))
  useEffect(() => { api.get('/mailing/referentiels').then(r => setRef(r.data)); chargerRequetes(); chargerModeles() }, [])
  return (
    <div className="p-6 max-w-6xl mx-auto">
      <div className="flex items-center gap-3 mb-6"><Mail className="text-primary" size={22} /><h1 className="text-xl font-bold text-gray-800">Mailing et lettre d'information</h1></div>
      <div className="flex gap-1 mb-6 bg-gray-100 rounded-xl p-1 w-fit">
        {([['public', 'Public et publipostage'], ['campagnes', 'Campagnes'], ['modeles', 'Modèles'], ['rapports', "Rapports d'échange"]] as const).map(([k, l]) => (
          <button key={k} onClick={() => setOnglet(k)} className={`px-4 py-2 rounded-lg text-sm font-medium ${onglet === k ? 'bg-white shadow text-gray-800' : 'text-gray-500 hover:text-gray-700'}`}>{k === 'rapports' && <FileBarChart size={13} className="inline mr-1" />}{l}</button>))}
      </div>
      {onglet === 'public' && <Publics ref_={ref_} requetes={requetes} recharger={chargerRequetes} />}
      {onglet === 'campagnes' && <Campagnes ref_={ref_} requetes={requetes} modeles={modeles} />}
      {onglet === 'modeles' && <Modeles modeles={modeles} recharger={chargerModeles} />}
      {onglet === 'rapports' && <Rapports />}
    </div>
  )
}
