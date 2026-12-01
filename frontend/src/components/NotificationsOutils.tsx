import { useEffect, useId, useState } from 'react'
import { Download, Printer, Trash2, Plus } from 'lucide-react'
import { api } from '../lib/api'
import { dateFr } from '../lib/format'
import { useSite } from '../contexts/SiteContext'
import { demander, messageErreur, notifier } from '../lib/dialogue'

const champ = 'w-full border border-gray-200 rounded-lg px-3 py-2 text-sm'
const etiquette = 'text-xs font-medium text-gray-600 block mb-1'
const carte = 'bg-white border rounded-xl p-5 space-y-3'

function fichier(contenu: Blob, nom: string) {
  const a = document.createElement('a'); a.href = URL.createObjectURL(contenu); a.download = nom; a.click()
}

/** Niveaux de relance : délai, canaux propres, dernier rappel. */
export function NiveauxRelance({ niveaux, surChange }: { niveaux: any[]; surChange: (n: any[]) => void }) {
  const poser = (i: number, patch: any) => surChange(niveaux.map((n, j) => j === i ? { ...n, ...patch } : n))
  const canal = (i: number, c: string, v: boolean) => poser(i, { canaux: { email: true, sms: false, papier: false, ...(niveaux[i].canaux ?? {}), [c]: v } })
  return (
    <div className="mt-3 space-y-2" data-testid="niveaux-relance">
      {niveaux.map((nv, i) => (
        <div key={i} className="flex flex-wrap items-center gap-3 text-xs text-gray-600">
          <span className="font-semibold text-gray-400 w-14">Niveau {nv.niveau}</span>
          <label className="flex items-center gap-1">à<input aria-label={`Jours de retard du niveau ${nv.niveau}`} type="number" min={1} value={nv.jours} onChange={e => poser(i, { jours: parseInt(e.target.value) || 1 })} className="w-16 border rounded px-2 py-0.5 text-center text-sm" />jours de retard</label>
          {[['email', 'Courriel'], ['sms', 'SMS'], ['papier', 'Papier']].map(([c, l]) => (
            <label key={c} className="flex items-center gap-1"><input type="checkbox" checked={nv.canaux ? !!nv.canaux[c] : c === 'email'} onChange={e => canal(i, c, e.target.checked)} />{l}</label>))}
          <label className="flex items-center gap-1 font-medium"><input type="checkbox" checked={!!nv.dernier} onChange={e => surChange(niveaux.map((n, j) => ({ ...n, dernier: j === i ? e.target.checked : false })))} />Dernier rappel</label>
          {niveaux.length > 1 && <button type="button" aria-label={`Retirer le niveau ${nv.niveau}`} className="text-gray-400 hover:text-red-500" onClick={() => surChange(niveaux.filter((_, j) => j !== i))}><Trash2 size={12} /></button>}
        </div>))}
      <button type="button" className="text-xs text-primary flex items-center gap-1" onClick={() => { const dernier = niveaux[niveaux.length - 1] ?? { niveau: 0, jours: 0 }; surChange([...niveaux, { niveau: dernier.niveau + 1, jours: dernier.jours + 14 }]) }}><Plus size={11} />Ajouter un niveau</button>
    </div>
  )
}

/** Réglages communs, et réglage de chaque bibliothèque en gestion décentralisée. */
export function ReglagesRappels() {
  const uid = useId()
  const { sites } = useSite()
  const [r, setR] = useState<any>(null)
  const [siteId, setSiteId] = useState(''); const [c, setC] = useState<any>(null)
  useEffect(() => { api.get('/admin/notifications/reglages').then(x => setR(x.data)) }, [])
  useEffect(() => {
    if (!siteId) { setC(null); return }
    api.get(`/admin/notifications/sites/${siteId}/config`).then(x => {
      const l = x.data.find((y: any) => y.type === 'retard')
      setC(l ?? { actif: true, canal_email: true, canal_sms: false, canal_papier: false, niveaux_relance: [{ jours: 7, niveau: 1 }], expediteur_nom: '', expediteur_courriel: '' })
    }).catch(e => notifier(messageErreur(e), 'erreur'))
  }, [siteId])
  if (!r) return null
  async function poser(cle: string, valeur: string) {
    setR({ ...r, [cle]: valeur })
    try { await api.put('/admin/notifications/reglages', { valeurs: { [cle]: valeur } }) } catch (e) { notifier(messageErreur(e), 'erreur') }
  }
  async function sauverSite() {
    try { await api.put(`/admin/notifications/sites/${siteId}/config/retard`, { ...c, actif: !!c.actif, canal_email: !!c.canal_email, canal_sms: !!c.canal_sms, canal_papier: !!c.canal_papier }); notifier('Réglages de la bibliothèque enregistrés', 'succes') } catch (e) { notifier(messageErreur(e), 'erreur') }
  }
  const coche = (cle: string, libelle: string) => <label className="flex items-center gap-2 text-sm text-gray-700"><input type="checkbox" checked={r[cle] === 'true'} onChange={e => poser(cle, e.target.checked ? 'true' : 'false')} />{libelle}</label>
  return (
    <div className="space-y-4" data-testid="reglages-rappels">
      <section className={carte}>
        <h3 className="font-semibold text-gray-800">Organisation des rappels</h3>
        <div><label className={etiquette} htmlFor={`${uid}-g`}>Gestion</label>
          <select id={`${uid}-g`} className={champ + ' max-w-md'} value={r.rappels_gestion} onChange={e => poser('rappels_gestion', e.target.value)}>
            <option value="centralisee">Centralisée : un seul réglage pour tout le réseau</option><option value="par_site">Par bibliothèque : chacune pour ses lecteurs</option></select></div>
        {coche('rappels_validation', "Faire valider les relances par un agent avant l'envoi")}
        {coche('rappels_regroupement_famille', 'Regrouper les rappels d\'une famille en un seul message')}
        {coche('dernier_rappel_non_reservable', 'Rendre non réservables les documents d\'un dernier rappel')}
        <div className="flex flex-wrap gap-4">
          <div><label className={etiquette} htmlFor={`${uid}-s`}>Suggestion d'achat après un dernier rappel (jours, 0 : jamais)</label><input id={`${uid}-s`} type="number" min={0} className={champ + ' w-28'} value={r.dernier_rappel_suggestion_jours} onChange={e => poser('dernier_rappel_suggestion_jours', e.target.value)} /></div>
          <div><label className={etiquette} htmlFor={`${uid}-a`}>Âge de la majorité pour les avis</label><input id={`${uid}-a`} type="number" min={1} className={champ + ' w-28'} value={r.age_majorite} onChange={e => poser('age_majorite', e.target.value)} /></div>
        </div>
      </section>
      <section className={carte}>
        <h3 className="font-semibold text-gray-800">Mise en page des lettres</h3>
        <div className="grid grid-cols-3 gap-3">
          <div><label className={etiquette} htmlFor={`${uid}-p`}>Police</label><select id={`${uid}-p`} className={champ} value={r.courrier_police} onChange={e => poser('courrier_police', e.target.value)}>{['Helvetica', 'Times', 'Courier'].map(x => <option key={x}>{x}</option>)}</select></div>
          <div><label className={etiquette} htmlFor={`${uid}-t`}>Taille</label><input id={`${uid}-t`} type="number" min={8} max={16} className={champ} value={r.courrier_taille} onChange={e => poser('courrier_taille', e.target.value)} /></div>
          <div><label className={etiquette} htmlFor={`${uid}-e`}>En-tête</label><input id={`${uid}-e`} className={champ} value={r.courrier_entete} placeholder="Nom de l'établissement" onChange={e => poser('courrier_entete', e.target.value)} /></div>
        </div>
      </section>
      <section className={carte}>
        <h3 className="font-semibold text-gray-800">Réglage d'une bibliothèque</h3>
        <p className="text-xs text-gray-500">Il vaut en gestion par bibliothèque, pour les lecteurs qui y sont rattachés.</p>
        <div><label className={etiquette} htmlFor={`${uid}-b`}>Bibliothèque</label><select id={`${uid}-b`} className={champ + ' max-w-md'} value={siteId} onChange={e => setSiteId(e.target.value)}><option value="">Choisir</option>{sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}</select></div>
        {c && <>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={!!c.actif} onChange={e => setC({ ...c, actif: e.target.checked })} />Rappels actifs pour cette bibliothèque</label>
          <div className="grid grid-cols-2 gap-3">
            <div><label className={etiquette} htmlFor={`${uid}-n`}>Nom de l'expéditeur</label><input id={`${uid}-n`} className={champ} value={c.expediteur_nom ?? ''} onChange={e => setC({ ...c, expediteur_nom: e.target.value })} /></div>
            <div><label className={etiquette} htmlFor={`${uid}-c`}>Adresse de l'expéditeur</label><input id={`${uid}-c`} className={champ} value={c.expediteur_courriel ?? ''} onChange={e => setC({ ...c, expediteur_courriel: e.target.value })} /></div>
          </div>
          <NiveauxRelance niveaux={c.niveaux_relance ?? []} surChange={n => setC({ ...c, niveaux_relance: n })} />
          <div className="flex justify-end"><button onClick={sauverSite} className="px-4 py-2 rounded-lg bg-primary text-white text-sm">Enregistrer</button></div>
        </>}
      </section>
    </div>
  )
}

/** Sélection des relances : ce qu'on coche est exactement ce qui part. */
export function SelectionRelances() {
  const uid = useId()
  const { sites } = useSite()
  const [liste, setListe] = useState<any[]>([]); const [t, setT] = useState<any>(null); const [choix, setChoix] = useState<number[]>([]); const [siteId, setSiteId] = useState('')
  const charger = () => api.get('/admin/notifications/tournees').then(r => setListe(r.data))
  useEffect(() => { charger() }, [])
  async function ouvrir(id: number) {
    const r = await api.get(`/admin/notifications/tournees/${id}`)
    setT(r.data); setChoix(r.data.lignes.filter((l: any) => l.retenue).map((l: any) => l.id))
  }
  async function preparer() {
    try { const r = await api.post('/admin/notifications/tournees', { site_id: siteId ? Number(siteId) : null }); await charger(); ouvrir(r.data.id) } catch (e) { notifier(messageErreur(e), 'erreur') }
  }
  async function envoyer() {
    if (!await demander(`Envoyer ${choix.length} relance(s) ? Les autres reviendront à la prochaine tournée.`)) return
    try { const r = await api.post(`/admin/notifications/tournees/${t.id}/envoyer`, { retenues: choix }); notifier(`${r.data.envoyes} relance(s) envoyée(s), ${r.data.ecartes} écartée(s)`, 'succes'); setT(null); charger() } catch (e) { notifier(messageErreur(e), 'erreur') }
  }
  const canaux = (c: any) => [c.email && 'courriel', c.sms && 'SMS', c.papier && 'courrier'].filter(Boolean).join(', ') || 'aucun canal'
  return (
    <div className="space-y-4" data-testid="selection-relances">
      <section className={carte}>
        <div className="flex flex-wrap items-end gap-3">
          <div><label className={etiquette} htmlFor={`${uid}-s`}>Bibliothèque</label><select id={`${uid}-s`} className={champ} value={siteId} onChange={e => setSiteId(e.target.value)}><option value="">Tout le réseau</option>{sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}</select></div>
          <button onClick={preparer} className="px-4 py-2 rounded-lg bg-primary text-white text-sm">Préparer les relances</button>
        </div>
        {liste.filter(x => x.statut === 'preparee').map(x => <button key={x.id} className="block text-sm text-primary hover:underline" onClick={() => ouvrir(x.id)}>Tournée du {dateFr(x.created_at)}, {x.site_nom ?? 'réseau'}, {x.lignes} relance(s){x.origine === 'automatique' ? ', préparée par la procédure' : ''}</button>)}
      </section>
      {t && <section className={carte}>
        <div className="flex items-center justify-between"><h3 className="font-semibold text-gray-800">{t.lignes.length} relance(s) préparée(s)</h3>
          <div className="space-x-3 text-xs"><button className="text-primary" onClick={() => setChoix(t.lignes.map((l: any) => l.id))}>Tout cocher</button><button className="text-primary" onClick={() => setChoix([])}>Tout décocher</button></div></div>
        {t.lignes.map((l: any) => (
          <label key={l.id} className="flex items-start gap-3 border-t border-gray-50 pt-2 text-sm cursor-pointer">
            <input type="checkbox" className="mt-1" checked={choix.includes(l.id)} onChange={e => setChoix(e.target.checked ? [...choix, l.id] : choix.filter(x => x !== l.id))} />
            <span className="flex-1"><strong>{l.destinataire.prenom} {l.destinataire.nom}</strong> <span className="text-xs text-gray-400">n° {l.destinataire.numero}, niveau {l.niveau}, par {canaux(l.canaux)}</span>
              <ul className="text-xs text-gray-600 mt-0.5">{l.documents.map((d: any) => <li key={d.id}>{d.titre ?? 'Document'} : {d.retard} j de retard{l.destinataire.nom !== d.nom ? `, emprunté par ${d.prenom ?? ''} ${d.nom}` : ''}</li>)}</ul></span>
          </label>))}
        <div className="flex justify-end"><button disabled={!t.lignes.length} onClick={envoyer} className="px-4 py-2 rounded-lg bg-primary text-white text-sm disabled:opacity-40">Envoyer la sélection</button></div>
      </section>}
    </div>
  )
}

export function CourriersAImprimer() {
  const [l, setL] = useState<any[]>([]); const [choix, setChoix] = useState<number[]>([])
  const charger = () => api.get('/admin/notifications/courriers').then(r => { setL(r.data); setChoix(r.data.map((c: any) => c.id)) })
  useEffect(() => { charger() }, [])
  const [format, setFormat] = useState('pdf')
  async function imprimer() {
    try {
      const r = await api.post('/admin/notifications/courriers/planche', { ids: choix, marquer: true, format }, { responseType: 'blob' })
      const url = URL.createObjectURL(r.data)
      if (format === 'pdf') window.open(url, '_blank')
      else { const a = document.createElement('a'); a.href = url; a.download = `courriers.${format}`; a.click() }
      charger()
    } catch (e) { notifier('Impression impossible', 'erreur') }
  }
  return (
    <section className={carte} data-testid="courriers">
      <div className="flex items-center justify-between"><h3 className="font-semibold text-gray-800">{l.length} lettre(s) à imprimer</h3>
        <label className="ml-auto mr-2 text-xs text-gray-500 flex items-center gap-1.5">Format
          <select aria-label="Format des lettres" value={format} onChange={e => setFormat(e.target.value)} className="border border-gray-200 rounded-lg px-2 py-1.5 text-sm">
            <option value="pdf">PDF</option><option value="docx">Word (.docx)</option><option value="odt">OpenDocument (.odt)</option>
          </select></label>
        <button disabled={!choix.length} onClick={imprimer} className="px-4 py-2 rounded-lg bg-primary text-white text-sm flex items-center gap-2 disabled:opacity-40"><Printer size={13} />Imprimer la sélection</button></div>
      <p className="text-xs text-gray-500">Le fichier porte une lettre par page, à la mise en forme des documents de gestion. Les lettres sorties quittent cette liste.</p>
      {l.map(c => <label key={c.id} className="flex items-center gap-2 text-sm border-t border-gray-50 pt-1.5"><input type="checkbox" checked={choix.includes(c.id)} onChange={e => setChoix(e.target.checked ? [...choix, c.id] : choix.filter(x => x !== c.id))} />{c.destinataire_nom}<span className="text-xs text-gray-400">{c.adresse} {c.code_postal} {c.ville}, niveau {c.niveau}, {dateFr(c.created_at)}</span>{!c.adresse && <span className="text-xs text-red-600">sans adresse</span>}</label>)}
    </section>
  )
}

export function DerniersRappels() {
  const [l, setL] = useState<any[]>([])
  useEffect(() => { api.get('/admin/notifications/derniers-rappels').then(r => setL(r.data)) }, [])
  return (
    <section className={carte} data-testid="derniers-rappels">
      <div className="flex items-center justify-between"><h3 className="font-semibold text-gray-800">{l.length} document(s) en dernier rappel</h3>
        <button onClick={async () => fichier((await api.get('/admin/notifications/derniers-rappels', { params: { format: 'csv' }, responseType: 'blob' })).data, 'derniers_rappels.csv')} className="px-3 py-2 rounded-lg border text-sm flex items-center gap-2"><Download size={13} />Exporter</button></div>
      <table className="w-full text-xs"><thead><tr className="text-left text-gray-400"><th className="py-1">Rappel</th><th>Document</th><th>Bibliothèque</th><th>Lecteur</th><th>Réservable</th><th>Suggestion d'achat</th></tr></thead>
        <tbody>{l.map(d => <tr key={d.id} className="border-t border-gray-50"><td className="py-1">{dateFr(d.date_rappel)}</td><td>{d.titre}<span className="text-gray-400 font-mono ml-1">{d.code_barres}</span></td><td>{d.site_nom}</td><td>{d.prenom} {d.nom}</td><td>{d.reservable ? 'oui' : 'non'}</td><td>{d.suggestion_id ? `n° ${d.suggestion_id}` : 'à venir'}</td></tr>)}</tbody></table>
    </section>
  )
}

export function NonDistribues() {
  const uid = useId()
  const [l, setL] = useState<any[]>([]); const [adresse, setAdresse] = useState('')
  const charger = () => api.get('/admin/notifications/non-distribues').then(r => setL(r.data))
  useEffect(() => { charger() }, [])
  async function declarer() { try { await api.post('/admin/notifications/non-distribues', { email: adresse }); setAdresse(''); charger() } catch (e) { notifier(messageErreur(e), 'erreur') } }
  async function relever() { try { const r = await api.post('/admin/notifications/non-distribues/relever'); notifier(r.data.configuree ? `${r.data.reconnus} retour(s) reconnu(s) sur ${r.data.lus} message(s)` : 'Aucune boîte de retours configurée ou mode d\'essai', 'info'); charger() } catch (e) { notifier(messageErreur(e), 'erreur') } }
  return (
    <section className={carte} data-testid="non-distribues">
      <h3 className="font-semibold text-gray-800">Courriels non distribués</h3>
      <p className="text-xs text-gray-500">La liste réunit les refus du serveur d'envoi et les retours de la boîte configurée dans les canaux. Le courrier remplace le courriel de ces lecteurs jusqu'à la correction de leur adresse.</p>
      <div className="flex flex-wrap items-end gap-2">
        <div><label className={etiquette} htmlFor={`${uid}-a`}>Déclarer une adresse revenue</label><input id={`${uid}-a`} className={champ} value={adresse} onChange={e => setAdresse(e.target.value)} /></div>
        <button disabled={!adresse.includes('@')} onClick={declarer} className="px-3 py-2 rounded-lg border text-sm disabled:opacity-40">Déclarer</button>
        <button onClick={relever} className="px-3 py-2 rounded-lg border text-sm">Relever la boîte des retours</button>
      </div>
      <table className="w-full text-xs"><thead><tr className="text-left text-gray-400"><th className="py-1">Date</th><th>Lecteur</th><th>Adresse</th><th>Motif</th></tr></thead>
        <tbody>{l.map(d => <tr key={d.id} className="border-t border-gray-50"><td className="py-1">{dateFr(d.date_envoi)}</td><td><a className="text-primary hover:underline" href={`/usagers/${d.usager_id}`}>{d.prenom} {d.nom}</a></td><td>{d.destinataire}</td><td className="text-red-600">{d.message_erreur}</td></tr>)}
          {l.length === 0 && <tr><td colSpan={4} className="py-4 text-center text-gray-400">Aucun retour</td></tr>}</tbody></table>
    </section>
  )
}

export function BoiteEssai() {
  const [l, setL] = useState<any[]>([]); const [ouvert, setOuvert] = useState<number | null>(null)
  const charger = () => api.get('/admin/notifications/boite-essai').then(r => setL(r.data))
  useEffect(() => { charger() }, [])
  return (
    <section className={carte} data-testid="boite-essai">
      <div className="flex items-center justify-between"><h3 className="font-semibold text-gray-800">Boîte d'essai</h3>
        <button className="text-xs text-red-600" onClick={async () => { if (await demander('Vider la boîte d\'essai ?')) { await api.delete('/admin/notifications/boite-essai'); charger() } }}>Vider</button></div>
      <p className="text-xs text-gray-500">Avec le connecteur « journal », aucun message ne quitte l'instance : il s'arrête ici, tel qu'il serait parti.</p>
      {l.map(m => <div key={m.id} className="border-t border-gray-50 pt-1.5 text-sm"><button className="text-left w-full" onClick={() => setOuvert(ouvert === m.id ? null : m.id)}><span className="text-xs text-gray-400 mr-2">{dateFr(m.created_at)} {m.canal === 'sms' ? 'SMS' : 'Courriel'}</span>{m.destinataire} {m.sujet ? `: ${m.sujet}` : ''}{m.pieces ? ` (${m.pieces} pièce(s))` : ''}</button>
        {ouvert === m.id && <pre className="whitespace-pre-wrap text-xs bg-gray-50 rounded p-2 mt-1 max-h-60 overflow-y-auto">{m.corps}</pre>}</div>)}
      {l.length === 0 && <p className="text-sm text-gray-400">Vide</p>}
    </section>
  )
}

/** Connecteur de courriel : le serveur d'envoi, sa boîte de retours, ou le journal d'essai. */
export function ConnecteurCourriel() {
  const uid = useId()
  const [c, setC] = useState<any>(null)
  useEffect(() => { api.get('/admin/notifications/smtp-config').then(r => setC(r.data)) }, [])
  if (!c) return null
  async function enregistrer() { try { await api.put('/admin/notifications/smtp-config', c); notifier('Connecteur enregistré', 'succes') } catch (e) { notifier(messageErreur(e), 'erreur') } }
  const texte = (cle: string, libelle: string, secret = false) => <div><label className={etiquette} htmlFor={`${uid}-${cle}`}>{libelle}</label><input id={`${uid}-${cle}`} type={secret ? 'password' : 'text'} autoComplete="off" className={champ} value={c[cle] ?? ''} onChange={e => setC({ ...c, [cle]: e.target.value })} /></div>
  return (
    <section className={carte} data-testid="connecteur-courriel">
      <div className="flex items-center justify-between"><h3 className="font-semibold text-gray-800">Courriel</h3><button onClick={enregistrer} className="px-4 py-1.5 rounded-lg bg-primary text-white text-sm font-semibold">Enregistrer</button></div>
      {c.essai_impose && <p className="text-xs rounded-lg bg-amber-50 border border-amber-200 text-amber-800 px-3 py-2">Cette instance impose le mode d'essai : aucun message ne part, quel que soit ce réglage.</p>}
      <div><label className={etiquette} htmlFor={`${uid}-c`}>Connecteur</label>
        <select id={`${uid}-c`} className={champ + ' max-w-md'} value={c.connecteur} onChange={e => setC({ ...c, connecteur: e.target.value })}>
          <option value="environnement">Serveur défini à l'installation</option><option value="smtp">Serveur d'envoi réglé ici</option><option value="journal">Journal d'essai : rien ne part</option></select></div>
      {c.connecteur === 'smtp' && <div className="grid grid-cols-2 gap-3">{texte('hote', 'Serveur')}{texte('port', 'Port')}{texte('identifiant', 'Identifiant')}{texte('secret', 'Mot de passe', true)}{texte('expediteur', 'Expéditeur')}</div>}
      <p className="text-xs font-medium text-gray-700 pt-2">Boîte des retours (IMAP sur TLS), pour repérer les courriels non distribués</p>
      <div className="grid grid-cols-3 gap-3">{texte('boite_retours_hote', 'Serveur')}{texte('boite_retours_identifiant', 'Identifiant')}{texte('boite_retours_secret', 'Mot de passe', true)}</div>
    </section>
  )
}
