import { useEffect, useId, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Smartphone, Save, Loader2, RefreshCw, Plug, KeyRound } from 'lucide-react'
import { dateHeureFr } from '../lib/format'
import { demander, notifier } from '../lib/dialogue'

interface Champ { cle: string; libelle: string; genre?: 'case' | 'secret' | 'choix' | 'site' | 'nombre'; options?: [string, string][] }

const CONNECTEUR: Champ[] = [
  { cle: 'pnb_actif', libelle: 'Prêt de livres numériques ouvert aux lecteurs', genre: 'case' },
  { cle: 'pnb_mode', libelle: 'Hub', genre: 'choix', options: [['dilicom', 'Dilicom (prêts réels)'], ['demonstration', 'Démonstration (prêts fictifs, aucun échange)']] },
  { cle: 'pnb_hub_url', libelle: 'Adresse du hub Dilicom (vide : serveur de production)' },
  { cle: 'pnb_gln', libelle: 'GLN de la collectivité contractante' },
  { cle: 'pnb_password', libelle: 'Mot de passe du hub', genre: 'secret' },
]
const REGLES: Champ[] = [
  { cle: 'pnb_site_id', libelle: 'Bibliothèque qui prête les livres numériques', genre: 'site' },
  { cle: 'pnb_exiger_inscription_site', libelle: 'Réserver le prêt aux lecteurs inscrits dans cette bibliothèque', genre: 'case' },
  { cle: 'pnb_quota_simultanes', libelle: 'Prêts en cours au plus par lecteur', genre: 'nombre' },
  { cle: 'pnb_quota_mensuel', libelle: 'Prêts au plus par lecteur sur trente jours', genre: 'nombre' },
  { cle: 'pnb_duree_jours', libelle: 'Durée d\'un prêt (jours)', genre: 'nombre' },
  { cle: 'pnb_types_abonnement', libelle: 'Types d\'abonnement admis (numéros séparés par des virgules ; vide : tous)' },
  { cle: 'pnb_acces', libelle: 'Mode d\'accès', genre: 'choix', options: [['DOWNLOAD', 'Téléchargement'], ['STREAMING', 'Lecture en ligne']] },
  { cle: 'pnb_localisation', libelle: 'Lieu de lecture', genre: 'choix', options: [['EX_SITU', 'Hors les murs'], ['IN_SITU', 'Dans la bibliothèque']] },
]
const SPECIFICATION: Champ[] = [
  { cle: 'pnb_chemin_pret', libelle: 'Opération de prêt' },
  { cle: 'pnb_chemin_retour', libelle: 'Opération de retour anticipé' },
  { cle: 'pnb_chemin_offres', libelle: 'Opération de lecture des offres acquises' },
  { cle: 'pnb_champ_lien', libelle: 'Champ de la réponse qui porte le lien de téléchargement' },
]

const css = 'w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/40'

export default function AdminPnb() {
  const uid = useId()
  const qc = useQueryClient()
  const { data } = useQuery({ queryKey: ['pnb-reglages'], queryFn: () => axios.get('/api/pnb/reglages').then(r => r.data) })
  const { data: etat } = useQuery({ queryKey: ['pnb-status'], queryFn: () => axios.get('/api/pnb/status').then(r => r.data) })
  const { data: prets = [] } = useQuery<any[]>({ queryKey: ['pnb-prets'], queryFn: () => axios.get('/api/pnb/prets').then(r => r.data) })
  const [v, setV] = useState<Record<string, string>>({})
  useEffect(() => { if (data?.reglages) setV(data.reglages) }, [data])
  const rafraichir = () => ['pnb-reglages', 'pnb-status', 'pnb-prets'].forEach(k => qc.invalidateQueries({ queryKey: [k] }))

  const enregistrer = useMutation({
    mutationFn: () => axios.put('/api/pnb/reglages', v).then(r => r.data),
    onSuccess: () => { rafraichir(); notifier('Réglages du prêt numérique enregistrés.', 'succes') },
    onError: (e: any) => notifier(e?.response?.data?.detail ?? 'Enregistrement impossible.', 'erreur'),
  })
  const useAction = (url: string, succes: (d: any) => string) => useMutation({
    mutationFn: () => axios.post(url).then(r => r.data),
    onSuccess: d => { rafraichir(); notifier(succes(d), 'succes') },
    onError: (e: any) => notifier(e?.response?.data?.detail ?? 'Opération impossible.', 'erreur'),
  })
  const tester = useAction('/api/pnb/test-connexion', d => d.message ?? 'Connexion réussie.')
  const synchroniser = useAction('/api/pnb/sync', d => `${d.titres_crees} titre(s) créé(s), ${d.titres_maj} mis à jour (${d.fichiers_onix} fichier(s) ONIX).`)
  const offres = useAction('/api/pnb/offres/actualiser', d => `${d.exemplaires_mis_a_jour} exemplaire(s) numérique(s) mis à jour.`)

  async function rendre(p: any) {
    if (!(await demander(`Rendre pour ${p.usager_prenom ?? ''} ${p.usager_nom ?? ''} le livre « ${p.titre ?? ''} » ?`, 'Rendre'))) return
    try { await axios.post(`/api/pnb/prets/${p.id}/rendre`); rafraichir(); notifier('Prêt rendu, licence libérée.', 'succes') }
    catch (e: any) { notifier(e?.response?.data?.detail ?? 'Retour impossible.', 'erreur') }
  }

  const bloc = (titre: string, champs: Champ[], aide?: string) => (
    <fieldset className="bg-white rounded-2xl border border-gray-200 p-5 space-y-3">
      <legend className="px-2 text-sm font-semibold text-gray-800">{titre}</legend>
      {aide && <p className="text-sm text-gray-600">{aide}</p>}
      {champs.map(ch => {
        const id = `${uid}-${ch.cle}`
        if (ch.genre === 'case') return (
          <label key={ch.cle} htmlFor={id} className="flex items-center gap-2 text-sm text-gray-700">
            <input id={id} type="checkbox" checked={v[ch.cle] === '1'} onChange={e => setV(x => ({ ...x, [ch.cle]: e.target.checked ? '1' : '0' }))}
              className="w-4 h-4 rounded border-gray-300 text-primary focus:ring-primary/40" />
            {ch.libelle}
          </label>
        )
        return (
          <div key={ch.cle}>
            <label htmlFor={id} className="block text-sm font-medium text-gray-700 mb-1">{ch.libelle}</label>
            {ch.genre === 'choix' ? (
              <select id={id} value={v[ch.cle] ?? ''} onChange={e => setV(x => ({ ...x, [ch.cle]: e.target.value }))} className={css}>
                {ch.options!.map(([val, lib]) => <option key={val} value={val}>{lib}</option>)}
              </select>
            ) : ch.genre === 'site' ? (
              <select id={id} value={v[ch.cle] ?? ''} onChange={e => setV(x => ({ ...x, [ch.cle]: e.target.value }))} className={css}>
                <option value="">Choisir une bibliothèque</option>
                {(data?.sites ?? []).map((s: any) => <option key={s.id} value={String(s.id)}>{s.nom}</option>)}
              </select>
            ) : (
              <input id={id} type={ch.genre === 'secret' ? 'password' : ch.genre === 'nombre' ? 'number' : 'text'} min={0}
                autoComplete={ch.genre === 'secret' ? 'new-password' : 'off'} value={v[ch.cle] ?? ''}
                onChange={e => setV(x => ({ ...x, [ch.cle]: e.target.value }))} className={css} />
            )}
          </div>
        )
      })}
    </fieldset>
  )

  return (
    <div className="p-4 sm:p-8 max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
          <Smartphone size={22} className="text-primary" aria-hidden="true" /> Prêt numérique en bibliothèque
        </h1>
        <p className="text-sm text-gray-600 mt-1">
          Les lecteurs empruntent les livres numériques acquis auprès de Dilicom depuis la fiche du catalogue,
          les rendent avant l'échéance depuis leur compte, et le SIGB tient les licences, les quotas et les échéances.
        </p>
      </div>

      {etat && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3" aria-live="polite">
          {[['Mode', etat.mode === 'demonstration' ? 'Démonstration' : 'Dilicom'], ['Bibliothèque qui prête', etat.site_preteur_nom ?? 'non désignée'],
            ['Prêts en cours', etat.prets_en_cours], ['Prêts sur trente jours', etat.prets_trente_jours]].map(([l, val]) => (
            <div key={String(l)} className="bg-white border border-gray-200 rounded-xl p-3">
              <p className="text-xs text-gray-600">{l}</p><p className="text-base font-semibold text-gray-900">{val}</p>
            </div>
          ))}
        </div>
      )}

      {bloc('Connexion au hub', CONNECTEUR)}
      {bloc('Règles de prêt', REGLES)}
      {bloc('Spécification du hub', SPECIFICATION,
        'Dilicom remet sa spécification à chaque collectivité contractante. Les opérations et le champ du lien suivent les valeurs usuelles du hub ; on les ajuste ici si la spécification reçue en diffère.')}

      <button type="button" onClick={() => enregistrer.mutate()} disabled={enregistrer.isPending}
        className="flex items-center gap-2 px-5 py-2.5 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-50">
        {enregistrer.isPending ? <Loader2 size={14} className="animate-spin" aria-hidden="true" /> : <Save size={14} aria-hidden="true" />} Enregistrer
      </button>

      <section className="bg-white rounded-2xl border border-gray-200 p-5 space-y-3" aria-labelledby={`${uid}-hub`}>
        <h2 id={`${uid}-hub`} className="text-sm font-semibold text-gray-800 flex items-center gap-2"><Plug size={15} aria-hidden="true" /> Catalogue et licences</h2>
        <p className="text-sm text-gray-600">
          {etat?.exemplaires_numeriques ?? 0} exemplaire(s) numérique(s) en base
          {etat?.derniere_sync && <> · dernière synchronisation : {dateHeureFr(etat.derniere_sync)}</>}.
          Le catalogue se synchronise chaque nuit, les licences ensuite ; les boutons le font à la demande.
        </p>
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => tester.mutate()} disabled={tester.isPending} className="px-4 py-2 border border-gray-300 rounded-lg text-sm hover:bg-gray-50">Tester la connexion</button>
          <button type="button" onClick={() => synchroniser.mutate()} disabled={synchroniser.isPending} className="flex items-center gap-2 px-4 py-2 border border-gray-300 rounded-lg text-sm hover:bg-gray-50">
            <RefreshCw size={13} aria-hidden="true" /> Synchroniser le catalogue</button>
          <button type="button" onClick={() => offres.mutate()} disabled={offres.isPending} className="flex items-center gap-2 px-4 py-2 border border-gray-300 rounded-lg text-sm hover:bg-gray-50">
            <KeyRound size={13} aria-hidden="true" /> Actualiser les licences</button>
        </div>
      </section>

      <section className="bg-white rounded-2xl border border-gray-200 p-5" aria-labelledby={`${uid}-prets`}>
        <h2 id={`${uid}-prets`} className="text-sm font-semibold text-gray-800 mb-2">Prêts en cours</h2>
        {prets.length === 0 ? <p className="text-sm text-gray-600">Aucun livre numérique en prêt.</p> : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="text-left text-gray-600"><th className="py-1">Titre</th><th>Lecteur</th><th>Depuis</th><th>Jusqu'au</th><th><span className="sr-only">Actions</span></th></tr></thead>
              <tbody>
                {prets.map(p => (
                  <tr key={p.id} className="border-t border-gray-100">
                    <td className="py-1 pr-2">{p.titre ?? p.ean13}</td>
                    <td className="pr-2">{p.usager_prenom} {p.usager_nom} <span className="text-gray-600">({p.usager_numero})</span></td>
                    <td className="pr-2">{dateHeureFr(p.date_pret)}</td>
                    <td className="pr-2">{dateHeureFr(p.date_fin)}</td>
                    <td><button type="button" onClick={() => rendre(p)} className="px-2 py-1 border border-gray-300 rounded text-xs hover:bg-gray-50">Rendre</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  )
}
