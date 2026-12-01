/**
 * Page publique « Recherche avancée » : composition de critères index par index,
 * pendant lecteur de l'écran professionnel du même nom. Consomme :
 *
 *   GET /api/public/catalogue/avance?c=index~operateur~valeur&…
 *   GET /api/public/catalogue/avance/referentiels
 *
 * L'intégralité de la requête est portée par l'adresse de la page : un lecteur
 * peut la mettre en favori, la transmettre ou revenir en arrière sans ressaisir
 * ses critères.
 */
import { useEffect, useId, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Search, Plus, Trash2, BookOpen, Check } from 'lucide-react'
import { clsx } from 'clsx'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import BookCover from '../components/BookCover'
import { TYPE_LABELS } from './PublicCatalogue'

// Les clés doivent rester celles de PUBLIC_INDEX côté serveur : elles voyagent
// telles quelles dans l'adresse de la page.
const INDEX = [
  { cle: 'tous', label: 'Tous les index' },
  { cle: 'titre', label: 'Titre' },
  { cle: 'auteur', label: 'Auteur' },
  { cle: 'sujet', label: 'Sujet' },
  { cle: 'editeur', label: 'Éditeur' },
  { cle: 'collection', label: 'Collection' },
  { cle: 'annee', label: 'Année de publication' },
  { cle: 'isbn', label: 'ISBN' },
  { cle: 'langue', label: 'Langue' },
  { cle: 'resume', label: 'Résumé' },
  { cle: 'indice', label: 'Indice de classification' },
]

const OPERATEURS = [
  { cle: 'contient', label: 'contient' },
  { cle: 'exact', label: 'est exactement' },
  { cle: 'commence', label: 'commence par' },
  { cle: 'finit', label: 'finit par' },
  { cle: 'sauf', label: 'ne contient pas' },
]

interface Critere { index: string; operateur: string; valeur: string }

interface Etat {
  criteres: Critere[]
  logique: string
  site: string
  localisation: string
  type: string
  indice: string
  dispo: boolean
}

interface ExemplairePublic {
  cote: string | null
  localisation: string | null
  section: string | null
  site: string | null
  statut: string
}

interface Hit {
  id: number
  titre: string
  auteur: string
  type_doc: string
  nb_exemplaires: number
  nb_disponibles: number
  exemplaires: ExemplairePublic[]
}

interface Resultat {
  hits: Hit[]
  total: number
  page: number
  limit: number
  criteres: { label: string; operateur: string; valeur: string }[]
}

interface Referentiels {
  sites: { id: number; nom: string }[]
  localisations: string[]
  types_doc: string[]
}

const CRITERE_VIDE: Critere = { index: 'titre', operateur: 'contient', valeur: '' }

function lireEtat(sp: URLSearchParams): Etat {
  const criteres = sp.getAll('c')
    .map(brut => {
      const [index, operateur, ...reste] = brut.split('~')
      return { index, operateur, valeur: reste.join('~') }
    })
    .filter(c => INDEX.some(i => i.cle === c.index) && OPERATEURS.some(o => o.cle === c.operateur))
  return {
    criteres: criteres.length ? criteres : [{ ...CRITERE_VIDE }],
    logique: sp.get('logique') === 'ou' ? 'ou' : 'et',
    site: sp.get('site') ?? '',
    localisation: sp.get('localisation') ?? '',
    type: sp.get('type') ?? '',
    indice: sp.get('indice') ?? '',
    dispo: sp.get('dispo') === '1',
  }
}

function ecrireEtat(etat: Etat, page: number): URLSearchParams {
  const sp = new URLSearchParams()
  etat.criteres
    .filter(c => c.valeur.trim())
    .forEach(c => sp.append('c', `${c.index}~${c.operateur}~${c.valeur.trim()}`))
  sp.set('logique', etat.logique)
  if (etat.site) sp.set('site', etat.site)
  if (etat.localisation) sp.set('localisation', etat.localisation)
  if (etat.type) sp.set('type', etat.type)
  if (etat.indice.trim()) sp.set('indice', etat.indice.trim())
  if (etat.dispo) sp.set('dispo', '1')
  if (page > 1) sp.set('page', String(page))
  return sp
}

// Paramètres de l'adresse traduits pour l'API : les noms courts servent au lecteur,
// les noms longs au serveur.
function parametresApi(sp: URLSearchParams): URLSearchParams {
  const out = new URLSearchParams()
  sp.getAll('c').forEach(c => out.append('c', c))
  out.set('logique', sp.get('logique') ?? 'et')
  if (sp.get('site')) out.set('site_id', sp.get('site')!)
  if (sp.get('localisation')) out.set('localisation', sp.get('localisation')!)
  if (sp.get('type')) out.set('type_doc', sp.get('type')!)
  if (sp.get('indice')) out.set('indice', sp.get('indice')!)
  if (sp.get('dispo') === '1') out.set('disponible', 'true')
  out.set('page', sp.get('page') ?? '1')
  out.set('limit', '20')
  return out
}

export default function PublicRechercheAvancee() {
  const uid = useId()
  const [sp, setSp] = useSearchParams()
  const cle = sp.toString()
  const [etat, setEtat] = useState<Etat>(() => lireEtat(sp))

  // Le formulaire suit l'adresse et non l'inverse : revenir en arrière dans le
  // navigateur doit reposer la recherche précédente, champs compris.
  useEffect(() => { setEtat(lireEtat(new URLSearchParams(cle))) }, [cle])

  const page = Number(sp.get('page') ?? 1)
  const lancee = sp.getAll('c').length > 0 || ['site', 'localisation', 'type', 'indice', 'dispo'].some(k => sp.get(k))

  const { data: refs } = useQuery<Referentiels>({
    queryKey: ['public-avance-referentiels'],
    queryFn: () => axios.get('/api/public/catalogue/avance/referentiels').then(r => r.data),
    staleTime: 10 * 60 * 1000,
  })

  const { data, isFetching, isError } = useQuery<Resultat>({
    queryKey: ['public-avance', cle],
    queryFn: () => axios.get('/api/public/catalogue/avance', { params: parametresApi(new URLSearchParams(cle)) }).then(r => r.data),
    enabled: lancee,
  })

  const majCritere = (i: number, champ: keyof Critere, valeur: string) =>
    setEtat(e => ({ ...e, criteres: e.criteres.map((c, idx) => idx === i ? { ...c, [champ]: valeur } : c) }))

  const totalPages = data ? Math.ceil(data.total / data.limit) : 0

  return (
    <div className="max-w-5xl mx-auto px-4 py-8">
      <header className="mb-6">
        <h1 className="text-2xl font-bold text-gray-900">Recherche avancée</h1>
        <p className="text-sm text-gray-500 mt-1">
          Composez votre recherche index par index. Entre guillemets, l'expression est cherchée
          telle quelle ; l'astérisque remplace la fin d'un mot (<code>litté*</code>).
        </p>
        <Link to="/catalogue" className="inline-block mt-2 text-sm text-primary hover:underline">
          Revenir à la recherche simple
        </Link>
      </header>

      <form
        onSubmit={e => { e.preventDefault(); setSp(ecrireEtat(etat, 1)) }}
        className="bg-white border border-gray-100 rounded-2xl p-5 space-y-5"
        role="search" aria-label="Recherche avancée dans le catalogue"
      >
        <fieldset className="min-w-0 space-y-3">
          <legend className="text-sm font-semibold text-gray-800 mb-2">Critères</legend>

          {etat.criteres.map((c, i) => (
            <div key={i} className="flex flex-wrap items-end gap-2">
              {i > 0 && (
                <span className="text-xs font-semibold text-primary w-10 pb-2.5 shrink-0" aria-hidden>
                  {etat.logique === 'ou' ? 'OU' : 'ET'}
                </span>
              )}
              {i === 0 && <span className="w-10 shrink-0 hidden sm:block" aria-hidden />}

              <div>
                <label htmlFor={`${uid}-index-${i}`} className="sr-only">Index du critère {i + 1}</label>
                <select id={`${uid}-index-${i}`} value={c.index}
                  onChange={e => majCritere(i, 'index', e.target.value)}
                  className="text-sm border border-gray-200 rounded-lg px-2.5 py-2 bg-white focus:outline-none focus:ring-2 focus:ring-primary/30">
                  {INDEX.map(idx => <option key={idx.cle} value={idx.cle}>{idx.label}</option>)}
                </select>
              </div>

              <div>
                <label htmlFor={`${uid}-op-${i}`} className="sr-only">Opérateur du critère {i + 1}</label>
                <select id={`${uid}-op-${i}`} value={c.operateur}
                  onChange={e => majCritere(i, 'operateur', e.target.value)}
                  className="text-sm border border-gray-200 rounded-lg px-2.5 py-2 bg-white focus:outline-none focus:ring-2 focus:ring-primary/30">
                  {OPERATEURS.map(o => <option key={o.cle} value={o.cle}>{o.label}</option>)}
                </select>
              </div>

              <div className="flex-1 min-w-0 basis-40 sm:min-w-[12rem]">
                <label htmlFor={`${uid}-val-${i}`} className="sr-only">Valeur du critère {i + 1}</label>
                <input id={`${uid}-val-${i}`} type="text" value={c.valeur}
                  onChange={e => majCritere(i, 'valeur', e.target.value)}
                  placeholder="Saisissez un mot, ou « une expression exacte »"
                  className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary" />
              </div>

              <button type="button"
                onClick={() => setEtat(e => ({ ...e, criteres: e.criteres.length <= 1 ? e.criteres : e.criteres.filter((_, idx) => idx !== i) }))}
                disabled={etat.criteres.length <= 1}
                className="p-2 rounded-lg text-gray-600 hover:text-red-700 hover:bg-red-50 disabled:opacity-40 disabled:hover:bg-transparent">
                <Trash2 size={15} aria-hidden />
                <span className="sr-only">Supprimer le critère {i + 1}</span>
              </button>
            </div>
          ))}

          <div className="flex flex-wrap items-center gap-4 pt-1">
            <button type="button"
              onClick={() => setEtat(e => ({ ...e, criteres: [...e.criteres, { ...CRITERE_VIDE }] }))}
              className="inline-flex items-center gap-1.5 text-sm text-primary hover:underline">
              <Plus size={14} aria-hidden /> Ajouter un critère
            </button>

            <div className="flex flex-wrap items-center gap-2 min-w-0">
              <label htmlFor={`${uid}-logique`} className="text-sm text-gray-600">Combinaison</label>
              <select id={`${uid}-logique`} value={etat.logique}
                onChange={e => setEtat(s => ({ ...s, logique: e.target.value }))}
                className="max-w-full text-sm border border-gray-200 rounded-lg px-2.5 py-1.5 bg-white focus:outline-none focus:ring-2 focus:ring-primary/30">
                <option value="et">tous les critères (ET)</option>
                <option value="ou">au moins un critère (OU)</option>
              </select>
            </div>
          </div>
        </fieldset>

        <fieldset className="border-t border-gray-100 pt-4">
          <legend className="text-sm font-semibold text-gray-800 mb-2">Où chercher</legend>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <label htmlFor={`${uid}-site`} className="block text-xs font-medium text-gray-600 mb-1">Bibliothèque</label>
              <select id={`${uid}-site`} value={etat.site}
                onChange={e => setEtat(s => ({ ...s, site: e.target.value }))}
                className="w-full text-sm border border-gray-200 rounded-lg px-2.5 py-2 bg-white focus:outline-none focus:ring-2 focus:ring-primary/30">
                <option value="">Toutes</option>
                {refs?.sites.map(s => <option key={s.id} value={String(s.id)}>{s.nom}</option>)}
              </select>
            </div>

            <div>
              <label htmlFor={`${uid}-localisation`} className="block text-xs font-medium text-gray-600 mb-1">Localisation</label>
              <select id={`${uid}-localisation`} value={etat.localisation}
                onChange={e => setEtat(s => ({ ...s, localisation: e.target.value }))}
                className="w-full text-sm border border-gray-200 rounded-lg px-2.5 py-2 bg-white focus:outline-none focus:ring-2 focus:ring-primary/30">
                <option value="">Toutes</option>
                {refs?.localisations.map(l => <option key={l} value={l}>{l}</option>)}
              </select>
            </div>

            <div>
              <label htmlFor={`${uid}-type`} className="block text-xs font-medium text-gray-600 mb-1">Type de document</label>
              <select id={`${uid}-type`} value={etat.type}
                onChange={e => setEtat(s => ({ ...s, type: e.target.value }))}
                className="w-full text-sm border border-gray-200 rounded-lg px-2.5 py-2 bg-white focus:outline-none focus:ring-2 focus:ring-primary/30">
                <option value="">Tous</option>
                {refs?.types_doc.map(t => <option key={t} value={t}>{TYPE_LABELS[t] ?? t}</option>)}
              </select>
            </div>

            <div>
              <label htmlFor={`${uid}-indice`} className="block text-xs font-medium text-gray-600 mb-1">Indice de classification</label>
              <input id={`${uid}-indice`} type="text" value={etat.indice}
                onChange={e => setEtat(s => ({ ...s, indice: e.target.value }))}
                placeholder="843, 5…"
                className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary" />
            </div>
          </div>

          <div className="mt-3 flex items-center gap-2">
            <input id={`${uid}-dispo`} type="checkbox" checked={etat.dispo}
              onChange={e => setEtat(s => ({ ...s, dispo: e.target.checked }))}
              className="w-4 h-4 rounded border-gray-300 text-primary focus:ring-primary/30" />
            <label htmlFor={`${uid}-dispo`} className="text-sm text-gray-700 cursor-pointer">
              Documents empruntables et disponibles seulement
            </label>
          </div>
        </fieldset>

        <div className="flex items-center gap-3 border-t border-gray-100 pt-4">
          <button type="submit"
            className="inline-flex items-center gap-1.5 px-5 py-2.5 bg-primary text-white rounded-xl text-sm font-medium hover:bg-primary/90">
            <Search size={15} aria-hidden /> Rechercher
          </button>
          <button type="button"
            onClick={() => { setEtat(lireEtat(new URLSearchParams())); setSp(new URLSearchParams()) }}
            className="text-sm text-gray-500 hover:text-gray-800">
            Effacer les critères
          </button>
        </div>
      </form>

      <div className="mt-8" aria-live="polite">
        {isFetching && <p className="text-sm text-gray-400">Recherche en cours…</p>}

        {isError && !isFetching && (
          <p className="text-sm text-amber-700 bg-amber-50 border border-amber-100 rounded-lg px-4 py-3">
            La recherche n'a pas abouti. Modifiez un critère puis relancez.
          </p>
        )}

        {!isFetching && data && (
          <>
            <p className="text-sm text-gray-500 mb-4">
              {data.total === 0
                ? 'Aucun document ne répond à ces critères.'
                : `${data.total} résultat${data.total > 1 ? 's' : ''}`}
            </p>

            {data.criteres.length > 0 && (
              <ul className="flex flex-wrap gap-2 mb-4">
                {data.criteres.map((c, i) => (
                  <li key={i} className="text-xs bg-primary/10 text-primary px-2.5 py-1 rounded-full">
                    {c.label} {OPERATEURS.find(o => o.cle === c.operateur)?.label ?? c.operateur} « {c.valeur} »
                  </li>
                ))}
              </ul>
            )}

            <ul className="space-y-3">
              {data.hits.map(hit => (
                <li key={hit.id}>
                  <Link to={`/catalogue/${hit.id}`}
                    className="flex gap-4 p-4 bg-white rounded-xl border border-gray-100 hover:border-primary/30 hover:shadow-sm transition-all group">
                    <div className="shrink-0">
                      <BookCover noticeId={hit.id} size="M" className="w-12 h-16" />
                    </div>
                    <div className="flex-1 min-w-0">
                      <h2 className="font-semibold text-gray-900 text-sm leading-snug group-hover:text-primary transition-colors">
                        {hit.titre}
                      </h2>
                      {hit.auteur && <p className="text-sm text-gray-500 mt-0.5 truncate">{hit.auteur}</p>}
                      <div className="flex flex-wrap items-center gap-2 mt-2">
                        {hit.type_doc && (
                          <span className="text-xs text-gray-400 bg-gray-100 px-2 py-0.5 rounded-full">
                            {TYPE_LABELS[hit.type_doc] ?? hit.type_doc}
                          </span>
                        )}
                        <span className={clsx(
                          'inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full',
                          hit.nb_disponibles > 0 ? 'text-green-700 bg-green-50' : 'text-orange-600 bg-orange-50'
                        )}>
                          {hit.nb_disponibles > 0 ? <><Check size={10} aria-hidden /> Disponible</> : 'Emprunté'}
                        </span>
                      </div>
                      {hit.exemplaires.length > 0 && (
                        <p className="text-xs text-gray-400 mt-1.5 truncate">
                          {[...new Set(hit.exemplaires.map(e => [e.site, e.localisation, e.cote].filter(Boolean).join(' · ')))]
                            .filter(Boolean).slice(0, 3).join(' : ')}
                        </p>
                      )}
                    </div>
                  </Link>
                </li>
              ))}
            </ul>

            {totalPages > 1 && (
              <nav className="flex justify-center gap-2 mt-8" aria-label="Pagination">
                <button onClick={() => setSp(ecrireEtat(etat, page - 1))} disabled={page <= 1}
                  className="px-4 py-2 rounded-lg border border-gray-200 text-sm disabled:opacity-40 hover:bg-gray-50">
                  Page précédente
                </button>
                <span className="px-4 py-2 text-sm text-gray-600" aria-current="page">{page} / {totalPages}</span>
                <button onClick={() => setSp(ecrireEtat(etat, page + 1))} disabled={page >= totalPages}
                  className="px-4 py-2 rounded-lg border border-gray-200 text-sm disabled:opacity-40 hover:bg-gray-50">
                  Page suivante
                </button>
              </nav>
            )}
          </>
        )}

        {!lancee && (
          <div className="text-center py-12">
            <BookOpen size={40} className="mx-auto text-gray-200 mb-4" aria-hidden />
            <p className="text-gray-400 text-sm">Renseignez au moins un critère, puis lancez la recherche.</p>
          </div>
        )}
      </div>
    </div>
  )
}
