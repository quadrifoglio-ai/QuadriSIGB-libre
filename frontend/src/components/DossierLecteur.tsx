import { useEffect, useId, useState } from 'react'
import { Mail, MessageSquare, FileText, Printer, Trash2, Plus, X, Send } from 'lucide-react'
import { api } from '../lib/api'
import { dateFr } from '../lib/format'
import { useSite } from '../contexts/SiteContext'
import { demander, messageErreur, notifier } from '../lib/dialogue'
import RichTextEditor from './RichTextEditor'

const champ = 'w-full border border-gray-200 rounded-lg px-3 py-2 text-sm'
const etiquette = 'text-xs font-medium text-gray-600 block mb-1'
const STATUTS: Record<string, string> = { envoye: 'Envoyé', erreur: 'Échec', simule: 'Simulé', a_imprimer: 'À imprimer', non_distribue: 'Non distribué', ecarte: 'Aucun canal' }
const TYPES: Record<string, string> = { retard: 'Rappel de retard', resa_disponible: 'Réservation disponible', abonnement_expire: 'Fin d\'abonnement', echeance_proche: 'Échéance proche', liste_emprunts: 'Liste des emprunts', courriel_lecteur: 'Courriel de l\'agent', mailing: 'Mailing' }

/** Inscriptions du lecteur : chaque bibliothèque garde son abonnement et son échéance. */
export function InscriptionsSite({ usagerId, abonnements }: { usagerId: number; abonnements: { id: number; nom: string }[] }) {
  const uid = useId()
  const { sites, siteActif } = useSite()
  const [lignes, setLignes] = useState<any[]>([])
  const [edition, setEdition] = useState<any | null>(null)
  const charger = () => api.get(`/usagers/${usagerId}/inscriptions`).then(r => setLignes(r.data))
  useEffect(() => { charger() }, [usagerId])
  async function enregistrer() {
    const corps = { site_id: Number(edition.site_id), type_abonnement_id: edition.type_abonnement_id ? Number(edition.type_abonnement_id) : null,
      date_inscription: edition.date_inscription || null, date_expiration: edition.date_expiration }
    try {
      if (edition.id) await api.put(`/reseau/usagers/${usagerId}/inscriptions/${edition.id}`, corps)
      else await api.post(`/reseau/usagers/${usagerId}/inscriptions`, corps)
      setEdition(null); charger(); notifier('Inscription enregistrée', 'succes')
    } catch (e) { notifier(messageErreur(e), 'erreur') }
  }
  async function retirer(l: any) {
    if (!await demander(`Retirer l'inscription à ${l.site_nom} ?`)) return
    try { await api.delete(`/reseau/usagers/${usagerId}/inscriptions/${l.id}`); charger() } catch (e) { notifier(messageErreur(e), 'erreur') }
  }
  return (
    <div className="border-t border-gray-100 pt-4" data-testid="inscriptions-site">
      <div className="flex items-center justify-between mb-1">
        <span className={etiquette}>Inscriptions par site</span>
        <button type="button" className="text-xs text-primary flex items-center gap-1" onClick={() => setEdition({ site_id: siteActif?.id ?? '', date_inscription: new Date().toISOString().slice(0, 10), date_expiration: '', type_abonnement_id: '' })}><Plus size={11} />Inscrire dans une bibliothèque</button>
      </div>
      <p className="text-[11px] text-gray-400 mb-2">Au guichet, l'échéance du site du prêt prime sur la date de la fiche.</p>
      {lignes.length > 0 && <table className="w-full text-xs">
        <thead><tr className="text-left text-gray-400"><th className="py-1 pr-3 font-medium">Site</th><th className="py-1 pr-3 font-medium">Abonnement</th><th className="py-1 pr-3 font-medium">Inscription</th><th className="py-1 pr-3 font-medium">Échéance</th><th /></tr></thead>
        <tbody>{lignes.map(l => (
          <tr key={l.id} className="border-t border-gray-50">
            <td className="py-1 pr-3">{l.site_nom ?? '—'}</td><td className="py-1 pr-3">{l.abonnement ?? '—'}</td>
            <td className="py-1 pr-3">{l.date_inscription ? dateFr(l.date_inscription) : '—'}</td>
            <td className={`py-1 pr-3 ${l.date_expiration && l.date_expiration < new Date().toISOString().slice(0, 10) ? 'text-red-600 font-medium' : ''}`}>{l.date_expiration ? dateFr(l.date_expiration) : '—'}</td>
            <td className="py-1 text-right whitespace-nowrap">
              <button type="button" className="text-primary mr-2" onClick={() => setEdition({ ...l, type_abonnement_id: abonnements.find(a => a.nom === l.abonnement)?.id ?? '' })}>Modifier</button>
              <button type="button" aria-label="Retirer l'inscription" className="text-gray-400 hover:text-red-500" onClick={() => retirer(l)}><Trash2 size={12} /></button>
            </td>
          </tr>))}</tbody>
      </table>}
      {edition && (
        <div className="mt-2 bg-gray-50 rounded-xl p-3 grid grid-cols-2 gap-3">
          <div><label className={etiquette} htmlFor={`${uid}-s`}>Bibliothèque</label>
            <select id={`${uid}-s`} className={champ} value={edition.site_id} onChange={e => setEdition({ ...edition, site_id: e.target.value })}><option value="">Choisir</option>{sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}</select></div>
          <div><label className={etiquette} htmlFor={`${uid}-a`}>Abonnement</label>
            <select id={`${uid}-a`} className={champ} value={edition.type_abonnement_id} onChange={e => setEdition({ ...edition, type_abonnement_id: e.target.value })}><option value="">Aucun</option>{abonnements.map(a => <option key={a.id} value={a.id}>{a.nom}</option>)}</select></div>
          <div><label className={etiquette} htmlFor={`${uid}-i`}>Inscription</label><input id={`${uid}-i`} type="date" className={champ} value={edition.date_inscription ?? ''} onChange={e => setEdition({ ...edition, date_inscription: e.target.value })} /></div>
          <div><label className={etiquette} htmlFor={`${uid}-e`}>Échéance</label><input id={`${uid}-e`} type="date" className={champ} value={edition.date_expiration ?? ''} onChange={e => setEdition({ ...edition, date_expiration: e.target.value })} /></div>
          <div className="col-span-2 flex justify-end gap-2">
            <button type="button" className="px-3 py-1.5 text-xs rounded-lg bg-white border border-gray-200" onClick={() => setEdition(null)}>Annuler</button>
            <button type="button" disabled={!edition.site_id || !edition.date_expiration} className="px-3 py-1.5 text-xs rounded-lg bg-primary text-white disabled:opacity-40" onClick={enregistrer}>Enregistrer</button>
          </div>
        </div>
      )}
    </div>
  )
}

/** Responsables : plusieurs adultes peuvent répondre d'un même enfant. */
export function ResponsablesLecteur({ usagerId }: { usagerId: number }) {
  const uid = useId()
  const [d, setD] = useState<{ responsables: any[]; a_charge: any[] }>({ responsables: [], a_charge: [] })
  const [q, setQ] = useState(''); const [hits, setHits] = useState<any[]>([]); const [lien, setLien] = useState('')
  const charger = () => api.get(`/usagers/${usagerId}/responsables`).then(r => setD(r.data))
  useEffect(() => { charger() }, [usagerId])
  useEffect(() => {
    if (q.length < 2) { setHits([]); return }
    const t = setTimeout(() => api.get('/usagers', { params: { q, limit: 6 } }).then(r => setHits(r.data.items ?? [])), 300)
    return () => clearTimeout(t)
  }, [q])
  async function ajouter(responsable_id: number) {
    try { await api.post(`/usagers/${usagerId}/responsables`, { responsable_id, lien: lien || null, destinataire_avis: true }); setQ(''); setLien(''); charger() } catch (e) { notifier(messageErreur(e), 'erreur') }
  }
  return (
    <div className="border-t border-gray-100 pt-4 space-y-2" data-testid="responsables">
      <span className={etiquette}>Responsables <span className="text-gray-400 font-normal">(ils reçoivent les avis d'un mineur ou d'une personne protégée)</span></span>
      {d.responsables.map(r => (
        <div key={r.id} className="flex items-center justify-between p-2.5 bg-gray-50 rounded-lg text-sm">
          <span>{r.prenom} {r.nom} <span className="text-gray-400 text-xs">n° {r.numero}{r.lien ? `, ${r.lien}` : ''}{r.email ? '' : ', sans courriel'}</span></span>
          <button type="button" aria-label="Retirer ce responsable" className="text-gray-400 hover:text-red-500" onClick={async () => { await api.delete(`/usagers/${usagerId}/responsables/${r.id}`); charger() }}><X size={13} /></button>
        </div>))}
      <div className="grid grid-cols-3 gap-2">
        <div className="col-span-2 relative">
          <label className="sr-only" htmlFor={`${uid}-q`}>Chercher un responsable</label>
          <input id={`${uid}-q`} className={champ} placeholder="Ajouter un responsable : nom, numéro…" value={q} onChange={e => setQ(e.target.value)} />
          {hits.length > 0 && <ul className="absolute z-20 w-full bg-white border border-gray-200 rounded-xl shadow-lg mt-1 overflow-hidden">
            {hits.filter(h => h.id !== usagerId).map(h => <li key={h.id}><button type="button" className="w-full text-left px-3 py-2 text-sm hover:bg-gray-50" onClick={() => ajouter(h.id)}>{h.prenom} {h.nom} <span className="text-gray-400">n° {h.numero}</span></button></li>)}
          </ul>}
        </div>
        <div><label className="sr-only" htmlFor={`${uid}-l`}>Lien</label><input id={`${uid}-l`} className={champ} placeholder="Lien : mère, tuteur…" value={lien} onChange={e => setLien(e.target.value)} /></div>
      </div>
      {d.a_charge.length > 0 && <div><span className={etiquette}>Répond de</span>{d.a_charge.map(c => <a key={c.id} href={`/usagers/${c.usager_id}`} className="block text-sm text-primary hover:underline">{c.prenom} {c.nom} n° {c.numero}</a>)}</div>}
    </div>
  )
}

/** Écrire au lecteur à partir d'un modèle, sans quitter sa fiche. */
export function CourrielLecteur({ usagerId, onClose }: { usagerId: number; onClose: () => void }) {
  const uid = useId()
  const [modeles, setModeles] = useState<any[]>([])
  const [sujet, setSujet] = useState(''); const [corps, setCorps] = useState(''); const [envoi, setEnvoi] = useState(false); const [erreur, setErreur] = useState('')
  useEffect(() => { api.get('/mailing/modeles', { params: { usage: 'lecteur' } }).then(r => setModeles(r.data)) }, [])
  async function envoyer() {
    setEnvoi(true); setErreur('')
    try { await api.post(`/usagers/${usagerId}/courriel`, { sujet, corps }); notifier('Courriel envoyé', 'succes'); onClose() }
    catch (e) { setErreur(messageErreur(e)) } finally { setEnvoi(false) }
  }
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" role="dialog" aria-modal="true" aria-label="Écrire au lecteur">
      <div className="bg-white rounded-2xl shadow-2xl w-full max-w-2xl p-6 space-y-3 max-h-[90vh] overflow-y-auto">
        <h2 className="text-lg font-semibold text-gray-900">Écrire au lecteur</h2>
        <div><label className={etiquette} htmlFor={`${uid}-m`}>Modèle</label>
          <select id={`${uid}-m`} className={champ} defaultValue="" onChange={e => { const m = modeles.find(x => String(x.id) === e.target.value); if (m) { setSujet(m.sujet); setCorps(m.corps) } }}>
            <option value="">Choisir un modèle</option>{modeles.map(m => <option key={m.id} value={m.id}>{m.titre}</option>)}
          </select></div>
        <div><label className={etiquette} htmlFor={`${uid}-s`}>Objet</label><input id={`${uid}-s`} className={champ} value={sujet} onChange={e => setSujet(e.target.value)} /></div>
        <div><span className={etiquette}>Message</span><RichTextEditor key={sujet ? sujet.length : 0} value={corps} onChange={setCorps} /></div>
        <p className="text-[11px] text-gray-400">Variables : {'{{prenom}}'}, {'{{nom}}'}, {'{{numero}}'}, {'{{nom_bibliotheque}}'}.</p>
        {erreur && <p className="text-sm text-red-600" role="alert">{erreur}</p>}
        <div className="flex justify-end gap-2">
          <button onClick={onClose} className="px-4 py-2 rounded-lg bg-gray-100 text-sm">Annuler</button>
          <button onClick={envoyer} disabled={!sujet.trim() || !corps.trim() || envoi} className="px-4 py-2 rounded-lg bg-primary text-white text-sm font-medium disabled:opacity-40 flex items-center gap-2"><Send size={13} />Envoyer</button>
        </div>
      </div>
    </div>
  )
}

/** Liste des emprunts sous toutes ses formes, et dates de retour. */
export function OutilsEmprunts({ usagerId, prets, surChange }: { usagerId: number; prets: any[]; surChange: () => void }) {
  const uid = useId()
  const [portee, setPortee] = useState('tous'); const [date_, setDate] = useState(''); const [pretId, setPretId] = useState('')
  async function ouvrir(format: string) {
    const r = await api.get(`/usagers/${usagerId}/emprunts/liste`, { params: { format }, responseType: 'blob' })
    const url = URL.createObjectURL(r.data)
    if (format === 'pdf') { window.open(url, '_blank') } else { const a = document.createElement('a'); a.href = url; a.download = 'emprunts.txt'; a.click() }
  }
  async function envoyer(canal: string) {
    try { const r = await api.post(`/usagers/${usagerId}/emprunts/envoyer`, { canal }); notifier(`Liste envoyée à ${r.data.destinataire}`, 'succes') } catch (e) { notifier(messageErreur(e), 'erreur') }
  }
  async function changer() {
    try {
      const r = await api.post(`/usagers/${usagerId}/date-retour`, { portee, nouvelle_date: date_, pret_id: portee === 'un' ? Number(pretId) : null })
      notifier(`${r.data.modifies.length} date(s) de retour modifiée(s)` + (r.data.hors_perimetre ? `, ${r.data.hors_perimetre} relevant d'une autre bibliothèque` : '') + (r.data.cartes_fermees?.length ? `, ${r.data.cartes_fermees.length} carte(s) fermée(s) laissée(s) telles quelles` : ''), 'succes')
      surChange()
    } catch (e) { notifier(messageErreur(e), 'erreur') }
  }
  const bouton = 'flex items-center gap-1.5 px-2.5 py-1.5 text-xs border border-gray-200 rounded-lg text-gray-600 hover:bg-gray-50'
  return (
    <div className="border border-gray-100 rounded-xl p-3 space-y-3" data-testid="outils-emprunts">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs font-medium text-gray-600 mr-1">Liste des emprunts</span>
        <button type="button" className={bouton} onClick={() => ouvrir('pdf')}><Printer size={12} />Imprimer, PDF</button>
        <button type="button" className={bouton} onClick={() => ouvrir('txt')}><FileText size={12} />Texte</button>
        <button type="button" className={bouton} onClick={() => envoyer('email')}><Mail size={12} />Courriel</button>
        <button type="button" className={bouton} onClick={() => envoyer('sms')}><MessageSquare size={12} />SMS</button>
      </div>
      <div className="flex flex-wrap items-end gap-2">
        <div><label className={etiquette} htmlFor={`${uid}-p`}>Nouvelle date de retour pour</label>
          <select id={`${uid}-p`} className={champ} value={portee} onChange={e => setPortee(e.target.value)}><option value="tous">Tous ses documents</option><option value="un">Un document</option><option value="famille">Toute la famille</option></select></div>
        {portee === 'un' && <div className="flex-1 min-w-40"><label className={etiquette} htmlFor={`${uid}-d`}>Document</label>
          <select id={`${uid}-d`} className={champ} value={pretId} onChange={e => setPretId(e.target.value)}><option value="">Choisir</option>{prets.map(p => <option key={p.id} value={p.id}>{p.titre}</option>)}</select></div>}
        <div><label className={etiquette} htmlFor={`${uid}-n`}>Date</label><input id={`${uid}-n`} type="date" className={champ} value={date_} onChange={e => setDate(e.target.value)} /></div>
        <button type="button" disabled={!date_ || (portee === 'un' && !pretId)} onClick={changer} className="px-3 py-2 rounded-lg bg-primary text-white text-xs font-medium disabled:opacity-40">Appliquer</button>
      </div>
    </div>
  )
}

/** Inscrire le lecteur à une animation depuis sa carte. */
export function AnimationsLecteur({ usagerId, fiche }: { usagerId: number; fiche: { nom?: string; prenom?: string; email?: string; telephone?: string } }) {
  const [d, setD] = useState<{ inscriptions: any[]; a_venir: any[] }>({ inscriptions: [], a_venir: [] })
  const charger = () => api.get(`/usagers/${usagerId}/animations`).then(r => setD(r.data))
  useEffect(() => { charger() }, [usagerId])
  async function inscrire(id: number) {
    try {
      await api.post(`/action-culturelle/evenements/${id}/inscriptions`, { usager_id: usagerId, nom: `${fiche.prenom ?? ''} ${fiche.nom ?? ''}`.trim(), email: fiche.email ?? '', telephone: fiche.telephone ?? '', nb_places: 1 })
      notifier('Lecteur inscrit', 'succes'); charger()
    } catch (e) { notifier(messageErreur(e), 'erreur') }
  }
  const dejaInscrit = new Set(d.inscriptions.map(i => i.evenement_id))
  return (
    <div className="space-y-4" data-testid="animations-lecteur">
      <div><p className="text-xs text-gray-400 uppercase font-medium mb-2">À venir</p>
        {d.a_venir.length === 0 && <p className="text-sm text-gray-400">Aucune animation publiée à venir.</p>}
        {d.a_venir.map(e => (
          <div key={e.id} className="flex items-center justify-between gap-3 p-2.5 bg-gray-50 rounded-lg mb-1 text-sm">
            <span>{e.titre} <span className="text-xs text-gray-400">{dateFr(e.date_debut)}{e.capacite ? `, ${e.inscrits}/${e.capacite} places` : ''}</span></span>
            {dejaInscrit.has(e.id) ? <span className="text-xs text-green-700">Inscrit</span> : <button type="button" className="text-xs text-primary font-medium" onClick={() => inscrire(e.id)}>Inscrire</button>}
          </div>))}
      </div>
      {d.inscriptions.length > 0 && <div><p className="text-xs text-gray-400 uppercase font-medium mb-2">Inscriptions</p>
        {d.inscriptions.map(i => <p key={i.id} className="text-sm text-gray-700">{i.titre} <span className="text-xs text-gray-400">{dateFr(i.date_debut)}, {i.statut === 'liste_attente' ? "liste d'attente" : i.statut}</span></p>)}</div>}
    </div>
  )
}

/** Tout ce qui est parti vers ce lecteur, par tous les canaux. */
export function CommunicationsLecteur({ usagerId }: { usagerId: number }) {
  const [l, setL] = useState<any[]>([])
  useEffect(() => { api.get(`/usagers/${usagerId}/communications`).then(r => setL(r.data)) }, [usagerId])
  if (!l.length) return <p className="text-sm text-gray-400 py-4 text-center" data-testid="communications-lecteur">Aucun message envoyé à ce lecteur.</p>
  return (
    <table className="w-full text-xs" data-testid="communications-lecteur">
      <thead><tr className="text-left text-gray-400"><th className="py-1 pr-2 font-medium">Date</th><th className="py-1 pr-2 font-medium">Message</th><th className="py-1 pr-2 font-medium">Canal</th><th className="py-1 pr-2 font-medium">Destinataire</th><th className="py-1 font-medium">État</th></tr></thead>
      <tbody>{l.map(c => (
        <tr key={c.id} className="border-t border-gray-50">
          <td className="py-1 pr-2 whitespace-nowrap">{dateFr(c.date_envoi)}</td>
          <td className="py-1 pr-2">{c.sujet || TYPES[c.type] || c.type}</td>
          <td className="py-1 pr-2">{c.canal === 'email' ? 'Courriel' : c.canal === 'sms' ? 'SMS' : 'Courrier'}</td>
          <td className="py-1 pr-2 truncate max-w-[10rem]">{c.destinataire}</td>
          <td className={`py-1 ${['erreur', 'non_distribue', 'ecarte'].includes(c.statut) ? 'text-red-600' : ''}`}>{STATUTS[c.statut] ?? c.statut}{c.message_erreur ? ` : ${c.message_erreur}` : ''}</td>
        </tr>))}</tbody>
    </table>
  )
}

/** Champs ajoutés par l'établissement, rangés dans l'onglet choisi. */
export function ChampsPersonnalises({ champs, onglet, valeurs, surChange }: { champs: any[]; onglet: string; valeurs: Record<string, string>; surChange: (code: string, v: string) => void }) {
  const uid = useId()
  const liste = champs.filter(c => !c.systeme && c.actif && c.visible && c.onglet === onglet)
  if (!liste.length) return null
  return (
    <div className="grid grid-cols-2 gap-3" data-testid="champs-personnalises">
      {liste.map(c => (
        <div key={c.id}>
          <label className={etiquette} htmlFor={`${uid}-${c.code}`}>{c.libelle}{c.obligatoire ? ' *' : ''}</label>
          {c.genre === 'liste' ? (
            <select id={`${uid}-${c.code}`} className={champ} value={valeurs[c.code] ?? ''} onChange={e => surChange(c.code, e.target.value)}><option value="">-</option>{c.valeurs.map((v: string) => <option key={v} value={v}>{v}</option>)}</select>
          ) : c.genre === 'case' ? (
            <input id={`${uid}-${c.code}`} type="checkbox" checked={valeurs[c.code] === '1'} onChange={e => surChange(c.code, e.target.checked ? '1' : '')} />
          ) : (
            <input id={`${uid}-${c.code}`} className={champ} type={c.genre === 'date' ? 'date' : c.genre === 'nombre' ? 'number' : 'text'} value={valeurs[c.code] ?? ''} onChange={e => surChange(c.code, e.target.value)} />
          )}
        </div>))}
    </div>
  )
}
