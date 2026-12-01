import { useEffect, useId, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Link } from 'react-router-dom'
import { Layers, Link2, Unlink } from 'lucide-react'
import { demander, messageErreur, notifier } from '../lib/dialogue'

interface Entite { id: number; forme_retenue: string; entite_lrm?: string | null; langue_expression?: string | null;
  forme_oeuvre?: string | null; version_expression?: string | null; date_oeuvre?: string | null }
interface Manifestation { notice_id: number; titre: string; items: number; expression_id: number | null }
interface Arbre { oeuvre: Entite; expressions: (Entite & { manifestations: Manifestation[] })[]; manifestations_sans_expression: Manifestation[] }
interface Lien { oeuvre: Entite | null; expression: Entite | null; source: string | null; arbre: Arbre | null }

const css = 'w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/40'

/** Œuvre et expression de la notice (modèle LRM) : la notice décrit la manifestation, ses exemplaires les items. */
export default function OeuvreExpressionPanel({ noticeId }: { noticeId: number }) {
  const uid = useId()
  const qc = useQueryClient()
  const { data } = useQuery<Lien>({ queryKey: ['notice-lrm', noticeId], queryFn: () => axios.get(`/api/catalogue/notices/${noticeId}/lrm`).then(r => r.data) })
  const [recherche, setRecherche] = useState('')
  const { data: oeuvres = [] } = useQuery<any[]>({
    queryKey: ['oeuvres', recherche], enabled: recherche.trim().length >= 2,
    queryFn: () => axios.get('/api/catalogue/oeuvres', { params: { q: recherche } }).then(r => r.data) })
  const [oeuvreId, setOeuvreId] = useState<number | null>(null)
  const [nouvelle, setNouvelle] = useState({ titre: '', auteur: '', date: '', forme: '' })
  const [expressionId, setExpressionId] = useState<number | null>(null)
  const [expression, setExpression] = useState({ langue: '', contenu: '', version: '', date: '' })
  const { data: arbreChoisi } = useQuery<Arbre>({
    queryKey: ['oeuvre', oeuvreId], enabled: !!oeuvreId,
    queryFn: () => axios.get(`/api/catalogue/oeuvres/${oeuvreId}`).then(r => r.data) })
  useEffect(() => {
    if (data?.oeuvre) { setOeuvreId(data.oeuvre.id); setExpressionId(data.expression?.id ?? null) }
  }, [data])

  const relier = useMutation({
    mutationFn: () => {
      const corps: any = oeuvreId ? { oeuvre_id: oeuvreId } : { oeuvre: nouvelle }
      if (expressionId) corps.expression_id = expressionId
      else if (expression.langue || expression.contenu || expression.version) corps.expression = expression
      return axios.put(`/api/catalogue/notices/${noticeId}/lrm`, corps).then(r => r.data)
    },
    onSuccess: d => {
      notifier(`Notice reliée ; points d'accès écrits : ${d.zones_ecrites.join(', ')}.`, 'succes')
      qc.invalidateQueries({ queryKey: ['notice-lrm', noticeId] }); qc.invalidateQueries({ queryKey: ['notice', String(noticeId)] })
      qc.invalidateQueries({ queryKey: ['oeuvre'] })
    },
    onError: e => notifier(messageErreur(e), 'erreur'),
  })
  const detacher = useMutation({
    mutationFn: () => axios.delete(`/api/catalogue/notices/${noticeId}/lrm`),
    onSuccess: () => { setOeuvreId(null); setExpressionId(null); qc.invalidateQueries({ queryKey: ['notice-lrm', noticeId] }); notifier('Notice détachée de son œuvre.', 'succes') },
  })

  const arbre = data?.arbre
  return (
    <div className="p-4 sm:p-6 space-y-5 max-w-4xl">
      <section aria-labelledby={`${uid}-etat`} className="bg-white border border-gray-200 rounded-xl p-4">
        <h2 id={`${uid}-etat`} className="text-sm font-semibold text-gray-800 flex items-center gap-2 mb-2"><Layers size={15} aria-hidden="true" /> Œuvre, expression, manifestation</h2>
        {!data?.oeuvre ? (
          <p className="text-sm text-gray-600">Cette notice n'est rattachée à aucune œuvre. Cherchez l'œuvre qu'elle matérialise ou décrivez-la ci-dessous.</p>
        ) : (
          <div className="text-sm text-gray-800 space-y-1">
            <p><strong>Œuvre</strong> : {data.oeuvre.forme_retenue} <span className="text-gray-600">(autorité n° {data.oeuvre.id})</span></p>
            <p><strong>Expression</strong> : {data.expression ? `${data.expression.forme_retenue}` : 'non précisée'}</p>
            <p className="text-gray-600">Rattachement : {data.source === 'saisi' ? 'saisi au catalogage' : data.source === 'reprise' ? 'apporté par la reprise' : 'déduit du titre et de l\'auteur par le regroupement'}</p>
          </div>
        )}
        {arbre && (
          <div className="mt-3 border-t border-gray-100 pt-3">
            <h3 className="text-xs font-semibold text-gray-700 uppercase mb-1">Les réalisations de cette œuvre</h3>
            <ul className="text-sm space-y-2">
              {arbre.expressions.map(e => (
                <li key={e.id}>
                  <span className="font-medium">{[e.langue_expression, e.version_expression, e.forme_oeuvre].filter(Boolean).join(' · ') || e.forme_retenue}</span>
                  <ul className="ml-4 list-disc">
                    {e.manifestations.map(m => <li key={m.notice_id}><Link className="text-primary underline" to={`/notices/${m.notice_id}`}>{m.titre || `Notice ${m.notice_id}`}</Link> — {m.items} exemplaire(s)</li>)}
                  </ul>
                </li>
              ))}
              {arbre.manifestations_sans_expression.length > 0 && (
                <li><span className="font-medium">Expression non précisée</span>
                  <ul className="ml-4 list-disc">{arbre.manifestations_sans_expression.map(m => <li key={m.notice_id}>{m.titre || `Notice ${m.notice_id}`} — {m.items} exemplaire(s)</li>)}</ul>
                </li>
              )}
            </ul>
          </div>
        )}
      </section>

      <fieldset className="bg-white border border-gray-200 rounded-xl p-4 space-y-3">
        <legend className="px-2 text-sm font-semibold text-gray-800">Œuvre</legend>
        <div>
          <label htmlFor={`${uid}-q`} className="block text-sm font-medium text-gray-700 mb-1">Chercher une œuvre existante</label>
          <input id={`${uid}-q`} value={recherche} onChange={e => setRecherche(e.target.value)} className={css} placeholder="Titre ou auteur" />
          {oeuvres.length > 0 && (
            <ul className="mt-1 border border-gray-200 rounded-lg divide-y" role="listbox" aria-label="Œuvres trouvées">
              {oeuvres.map(o => (
                <li key={o.id}><button type="button" role="option" aria-selected={oeuvreId === o.id}
                  onClick={() => { setOeuvreId(o.id); setExpressionId(null); setRecherche('') }}
                  className="w-full text-left px-3 py-1.5 text-sm hover:bg-gray-50">{o.forme_retenue} <span className="text-gray-600">— {o.manifestations} notice(s), {o.expressions} expression(s)</span></button></li>
              ))}
            </ul>
          )}
        </div>
        {oeuvreId ? (
          <p className="text-sm">Œuvre retenue : <strong>{arbreChoisi?.oeuvre.forme_retenue ?? data?.oeuvre?.forme_retenue}</strong>
            <button type="button" className="ml-2 text-primary underline" onClick={() => { setOeuvreId(null); setExpressionId(null) }}>en décrire une autre</button></p>
        ) : (
          <div className="grid sm:grid-cols-2 gap-3">
            {([['titre', 'Titre de l\'œuvre'], ['auteur', 'Auteur (Nom, Prénom), vide pour une œuvre anonyme'], ['date', 'Date de l\'œuvre'], ['forme', 'Forme de l\'œuvre (roman, opéra…)']] as const).map(([cle, libelle]) => (
              <div key={cle}>
                <label htmlFor={`${uid}-o-${cle}`} className="block text-sm font-medium text-gray-700 mb-1">{libelle}</label>
                <input id={`${uid}-o-${cle}`} value={nouvelle[cle]} onChange={e => setNouvelle(n => ({ ...n, [cle]: e.target.value }))} className={css} />
              </div>
            ))}
          </div>
        )}
      </fieldset>

      <fieldset className="bg-white border border-gray-200 rounded-xl p-4 space-y-3">
        <legend className="px-2 text-sm font-semibold text-gray-800">Expression</legend>
        {(arbreChoisi?.expressions.length ?? 0) > 0 && (
          <div>
            <label htmlFor={`${uid}-e`} className="block text-sm font-medium text-gray-700 mb-1">Expression existante de l'œuvre</label>
            <select id={`${uid}-e`} value={expressionId ?? ''} onChange={e => setExpressionId(e.target.value ? Number(e.target.value) : null)} className={css}>
              <option value="">Nouvelle expression ou expression non précisée</option>
              {arbreChoisi!.expressions.map(e => <option key={e.id} value={e.id}>{[e.langue_expression, e.version_expression, e.forme_oeuvre].filter(Boolean).join(' · ') || e.forme_retenue}</option>)}
            </select>
          </div>
        )}
        {!expressionId && (
          <div className="grid sm:grid-cols-2 gap-3">
            {([['langue', 'Langue (code ISO 639-2 : fre, eng…)'], ['contenu', 'Type de contenu (texte, musique exécutée…)'], ['version', 'Version (abrégée, révisée…)'], ['date', 'Date de l\'expression']] as const).map(([cle, libelle]) => (
              <div key={cle}>
                <label htmlFor={`${uid}-x-${cle}`} className="block text-sm font-medium text-gray-700 mb-1">{libelle}</label>
                <input id={`${uid}-x-${cle}`} value={expression[cle]} onChange={e => setExpression(x => ({ ...x, [cle]: e.target.value }))} className={css} />
              </div>
            ))}
          </div>
        )}
      </fieldset>

      <div className="flex flex-wrap gap-2">
        <button type="button" onClick={() => relier.mutate()} disabled={relier.isPending || (!oeuvreId && !nouvelle.titre.trim())}
          className="flex items-center gap-2 px-4 py-2 bg-primary text-white rounded-lg text-sm disabled:opacity-50"><Link2 size={14} aria-hidden="true" /> Relier la notice</button>
        {data?.oeuvre && (
          <button type="button" onClick={async () => { if (await demander('Détacher cette notice de son œuvre et retirer ses points d\'accès 506, 507, 576 et 577 ?', 'Détacher')) detacher.mutate() }}
            className="flex items-center gap-2 px-4 py-2 border border-gray-300 rounded-lg text-sm"><Unlink size={14} aria-hidden="true" /> Détacher</button>
        )}
      </div>
    </div>
  )
}
