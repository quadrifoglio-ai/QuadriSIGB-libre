import { useEffect, useId, useState } from 'react'
import { IdCard, Plus, Trash2, ShieldAlert } from 'lucide-react'
import { api } from '../lib/api'
import { demander, messageErreur, notifier } from '../lib/dialogue'
import { dateFr } from '../lib/format'

const champ = 'w-full border border-gray-200 rounded-lg px-3 py-2 text-sm'
const etiquette = 'text-xs font-medium text-gray-600 block mb-1'
const GENRES = [['texte', 'Texte'], ['nombre', 'Nombre'], ['date', 'Date'], ['liste', 'Liste fermée'], ['case', 'Case à cocher']]
const ONGLETS = [['identite', 'Identité'], ['adresse', 'Adresse'], ['abonnement', 'Abonnement'], ['famille', 'Famille'], ['notes', 'Notes']]
const NEUF = { code: '', libelle: '', genre: 'texte', valeurs: [] as string[], obligatoire: false, visible: true, onglet: 'identite', position: 100, actif: true }

function Champs() {
  const uid = useId()
  const [liste, setListe] = useState<any[]>([])
  const [m, setM] = useState<any>(null)
  const charger = () => api.get('/fiche-lecteur/champs').then(r => setListe(r.data))
  useEffect(() => { charger() }, [])
  async function basculer(c: any, cle: string) {
    try { await api.put(`/fiche-lecteur/champs/${c.id}`, { ...c, [cle]: !c[cle] }); charger() } catch (e) { notifier(messageErreur(e), 'erreur') }
  }
  async function enregistrer() {
    try {
      if (m.id) await api.put(`/fiche-lecteur/champs/${m.id}`, m); else await api.post('/fiche-lecteur/champs', m)
      setM(null); charger()
    } catch (e) { notifier(messageErreur(e), 'erreur') }
  }
  return (
    <section className="bg-white border rounded-xl p-5 space-y-3" data-testid="champs-fiche">
      <div className="flex items-center justify-between"><h2 className="font-semibold text-gray-800">Champs de la fiche</h2>
        <button className="px-3 py-1.5 rounded-lg bg-primary text-white text-xs flex items-center gap-1" onClick={() => setM({ ...NEUF })}><Plus size={12} />Ajouter un champ</button></div>
      <p className="text-xs text-gray-500">Rendez un champ obligatoire, masquez-le, ou ajoutez les vôtres avec leur liste de valeurs. Le serveur applique ces règles à toute saisie.</p>
      {m && <div className="bg-gray-50 rounded-xl p-3 grid grid-cols-2 md:grid-cols-4 gap-3">
        <div><label className={etiquette} htmlFor={`${uid}-l`}>Libellé</label><input id={`${uid}-l`} className={champ} value={m.libelle} onChange={e => setM({ ...m, libelle: e.target.value })} /></div>
        <div><label className={etiquette} htmlFor={`${uid}-c`}>Code</label><input id={`${uid}-c`} className={champ} disabled={!!m.id} value={m.code} onChange={e => setM({ ...m, code: e.target.value })} placeholder="commune_origine" /></div>
        <div><label className={etiquette} htmlFor={`${uid}-g`}>Genre</label><select id={`${uid}-g`} className={champ} disabled={m.systeme} value={m.genre} onChange={e => setM({ ...m, genre: e.target.value })}>{GENRES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></div>
        <div><label className={etiquette} htmlFor={`${uid}-o`}>Onglet</label><select id={`${uid}-o`} className={champ} disabled={m.systeme} value={m.onglet} onChange={e => setM({ ...m, onglet: e.target.value })}>{ONGLETS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></div>
        {m.genre === 'liste' && <div className="col-span-2 md:col-span-4"><label className={etiquette} htmlFor={`${uid}-v`}>Valeurs permises, une par ligne</label><textarea id={`${uid}-v`} rows={3} className={champ} value={(m.valeurs ?? []).join('\n')} onChange={e => setM({ ...m, valeurs: e.target.value.split('\n') })} /></div>}
        <div><label className={etiquette} htmlFor={`${uid}-p`}>Ordre</label><input id={`${uid}-p`} type="number" className={champ} value={m.position} onChange={e => setM({ ...m, position: Number(e.target.value) })} /></div>
        <label className="flex items-center gap-2 text-sm self-end pb-2"><input type="checkbox" checked={m.obligatoire} onChange={e => setM({ ...m, obligatoire: e.target.checked })} />Obligatoire</label>
        <div className="col-span-2 flex justify-end gap-2 self-end"><button className="px-3 py-2 text-xs rounded-lg bg-white border" onClick={() => setM(null)}>Annuler</button><button disabled={!m.libelle?.trim()} className="px-3 py-2 text-xs rounded-lg bg-primary text-white disabled:opacity-40" onClick={enregistrer}>Enregistrer</button></div>
      </div>}
      <table className="w-full text-sm"><thead><tr className="text-left text-xs text-gray-400"><th className="py-1">Champ</th><th>Genre</th><th>Onglet</th><th className="text-center">Présent</th><th className="text-center">Obligatoire</th><th /></tr></thead>
        <tbody>{liste.map(c => (
          <tr key={c.id} className="border-t border-gray-50">
            <td className="py-1.5">{c.libelle}{c.systeme ? <span className="text-[10px] text-gray-400 ml-1">socle</span> : null}</td>
            <td className="text-xs">{GENRES.find(g => g[0] === c.genre)?.[1]}</td><td className="text-xs">{ONGLETS.find(o => o[0] === c.onglet)?.[1]}</td>
            <td className="text-center"><input aria-label={`${c.libelle} présent`} type="checkbox" checked={c.visible} onChange={() => basculer(c, 'visible')} /></td>
            <td className="text-center"><input aria-label={`${c.libelle} obligatoire`} type="checkbox" checked={c.obligatoire} onChange={() => basculer(c, 'obligatoire')} /></td>
            <td className="text-right whitespace-nowrap text-xs space-x-2"><button className="text-primary" onClick={() => setM(c)}>Modifier</button>
              {!c.systeme && <button aria-label={`Retirer ${c.libelle}`} className="text-gray-400 hover:text-red-500" onClick={async () => { if (await demander(`Retirer le champ « ${c.libelle} » et ses valeurs ?`)) { await api.delete(`/fiche-lecteur/champs/${c.id}`); charger() } }}><Trash2 size={12} className="inline" /></button>}</td>
          </tr>))}</tbody></table>
    </section>
  )
}

function Csp() {
  const uid = useId()
  const [l, setL] = useState<any[]>([]); const [n, setN] = useState({ code: '', libelle: '' })
  const charger = () => api.get('/fiche-lecteur/csp').then(r => setL(r.data))
  useEffect(() => { charger() }, [])
  async function poser(c: any) { try { await api.put('/fiche-lecteur/csp', c); charger() } catch (e) { notifier(messageErreur(e), 'erreur') } }
  return (
    <section className="bg-white border rounded-xl p-5 space-y-2" data-testid="csp">
      <h2 className="font-semibold text-gray-800">Catégories socioprofessionnelles</h2>
      <p className="text-xs text-gray-500">La liste part des groupes de l'INSEE. Vous pouvez la compléter ou la détailler.</p>
      {l.map(c => <div key={c.code} className="flex items-center gap-2 text-sm"><span className="w-10 text-xs text-gray-400">{c.code}</span><span className="flex-1">{c.libelle}</span>
        <label className="text-xs flex items-center gap-1"><input type="checkbox" checked={!!c.actif} onChange={e => poser({ ...c, actif: e.target.checked })} />Proposée</label></div>)}
      <div className="flex gap-2 pt-2">
        <label className="sr-only" htmlFor={`${uid}-c`}>Code</label><input id={`${uid}-c`} className={champ + ' w-24'} placeholder="Code" value={n.code} onChange={e => setN({ ...n, code: e.target.value })} />
        <label className="sr-only" htmlFor={`${uid}-l`}>Libellé</label><input id={`${uid}-l`} className={champ} placeholder="Libellé" value={n.libelle} onChange={e => setN({ ...n, libelle: e.target.value })} />
        <button disabled={!n.code.trim() || !n.libelle.trim()} className="px-3 rounded-lg bg-primary text-white text-xs disabled:opacity-40" onClick={() => { poser({ ...n, position: 100, actif: true }); setN({ code: '', libelle: '' }) }}>Ajouter</button>
      </div>
    </section>
  )
}

function Inactifs() {
  const uid = useId()
  const [mois, setMois] = useState(''); const [reglage, setReglage] = useState(0)
  const [comptes, setComptes] = useState<any[] | null>(null); const [choisis, setChoisis] = useState<number[]>([])
  useEffect(() => { api.get('/fiche-lecteur/inactifs').then(r => { setReglage(r.data.mois); setMois(String(r.data.mois || 36)) }) }, [])
  async function apercu() {
    const r = await api.get('/fiche-lecteur/inactifs', { params: { mois } })
    setComptes(r.data.comptes); setChoisis([])
  }
  async function poserDelai(v: number) {
    await api.put('/parametres/rgpd_purge_inactifs_mois', { valeur: String(v) }); setReglage(v)
    notifier(v ? `Anonymisation automatique après ${v} mois` : 'Anonymisation automatique arrêtée', 'succes')
  }
  async function anonymiser() {
    if (!await demander(`Anonymiser définitivement ${choisis.length} compte(s) ? L'opération ne se défait pas.`)) return
    try { const r = await api.post('/fiche-lecteur/inactifs/anonymiser', { usager_ids: choisis, mois: Number(mois) }); notifier(`${r.data.anonymises} compte(s) anonymisé(s)`, 'succes'); apercu() } catch (e) { notifier(messageErreur(e), 'erreur') }
  }
  return (
    <section className="bg-white border rounded-xl p-5 space-y-3" data-testid="inactifs">
      <h2 className="font-semibold text-gray-800 flex items-center gap-2"><ShieldAlert size={15} />Comptes inactifs</h2>
      <p className="text-xs text-gray-500">Un compte devient inactif quand ni inscription, ni carte, ni prêt ne l'ont fait vivre pendant le délai choisi. Un prêt en cours, une réservation, une dette ou un compte rattaché le protègent. L'anonymisation efface l'identité et garde les statistiques.</p>
      <p className="text-xs text-gray-700">Tâche de nuit : {reglage ? `active, après ${reglage} mois` : 'arrêtée'}.</p>
      <div className="flex flex-wrap items-end gap-3">
        <div><label className={etiquette} htmlFor={`${uid}-m`}>Délai, en mois</label><input id={`${uid}-m`} type="number" min={1} className={champ + ' w-28'} value={mois} onChange={e => setMois(e.target.value)} /></div>
        <button className="px-3 py-2 rounded-lg border text-xs" onClick={apercu}>Voir les comptes concernés</button>
        <button className="px-3 py-2 rounded-lg border text-xs" onClick={() => poserDelai(Number(mois) || 0)}>Activer la tâche de nuit avec ce délai</button>
        {reglage > 0 && <button className="px-3 py-2 rounded-lg border text-xs" onClick={() => poserDelai(0)}>Arrêter la tâche de nuit</button>}
      </div>
      {comptes && <div>
        <p className="text-sm text-gray-800 mb-1">{comptes.length} compte(s) concerné(s)</p>
        <div className="max-h-64 overflow-y-auto">{comptes.map(c => <label key={c.id} className="flex items-center gap-2 text-xs py-0.5"><input type="checkbox" checked={choisis.includes(c.id)} onChange={e => setChoisis(e.target.checked ? [...choisis, c.id] : choisis.filter(x => x !== c.id))} />{c.prenom} {c.nom} n° {c.numero}, échéance {dateFr(c.date_expiration, 'aucune')}, dernier prêt {dateFr(c.dernier_pret, 'aucun')}</label>)}</div>
        {comptes.length > 0 && <div className="flex gap-2 mt-2"><button className="text-xs text-primary" onClick={() => setChoisis(comptes.map(c => c.id))}>Tout cocher</button><button disabled={!choisis.length} className="px-3 py-1.5 rounded-lg bg-red-600 text-white text-xs disabled:opacity-40" onClick={anonymiser}>Anonymiser la sélection</button></div>}
      </div>}
    </section>
  )
}

/** Réglages de la fiche lecteur : champs, référentiel des catégories, conservation des comptes. */
export default function AdminFicheLecteur() {
  return (
    <div className="p-6 max-w-5xl mx-auto space-y-5">
      <div className="flex items-center gap-3"><IdCard className="text-primary" size={22} /><h1 className="text-xl font-bold text-gray-800">Fiche lecteur</h1></div>
      <Champs /><Csp /><Inactifs />
    </div>
  )
}
