import { useEffect, useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router-dom'
import axios from 'axios'
import { clsx } from 'clsx'
import { BellPlus, Check, ExternalLink, Quote, Search, Unlock, X } from 'lucide-react'

// Recherche publique unique : nos collections et l'index central, une requête.
//
// Le lecteur pose une seule question à deux fonds de nature différente : ce que
// la bibliothèque détient, et ce qui existe dans la littérature savante. Les
// deux ensembles sont affichés séparément, avec leur total, parce que les
// classements de deux moteurs ne se comparent pas et parce que « est-ce que nous
// l'avons » n'est pas « est-ce que cela existe ». L'écran le dit plutôt que de
// laisser croire à un catalogue enrichi.
//
// L'année et la langue sont des facettes communes : les cocher filtre les deux
// fonds à la fois, la traduction des codes de langue étant faite par le serveur.
// Les autres facettes restent propres aux articles.
//
// Ce que cette page affiche vient entièrement du serveur : l'index dit ce qui
// existe, et le rattachement de chaque référence aux bouquets souscrits est
// calculé par le résolveur. Aucun accès n'est deviné ici.
//
// L'état de la recherche est porté par l'adresse, de sorte qu'un résultat se
// partage par simple copie du lien et qu'un retour arrière retrouve la page
// précédente.

const PAR_PAGE = 10

interface Acces {
  bouquet_id: number
  bouquet?: string
  fournisseur?: string
  url?: string
  mode_acces?: string
  note_acces?: string
  annee_debut?: number
  annee_fin?: number
  embargo?: string
  libre_acces?: boolean
  acces_simultanes_libelle?: string | null
}

interface Reference {
  id: string
  titre: string
  auteurs?: string[]
  revue?: string
  editeur?: string
  annee?: number
  type?: string
  langue?: string
  doi?: string
  resume?: string
  sujets?: string[]
  volume?: string
  numero?: string
  pages?: string
  cite_par?: number
  libre_acces?: boolean
  url_libre_acces?: string
  note_locale?: string
  acces?: Acces[]
  accessible?: boolean
}

const TITRES_FACETTES: Record<string, string> = {
  type: 'Type de document',
  annee: 'Année de publication',
  langue: 'Langue',
  revue: 'Revue',
  sujets: 'Sujet',
  libre_acces: 'Accès',
  editeur: 'Éditeur',
}

const LANGUES: Record<string, string> = {
  fr: 'Français', en: 'Anglais', de: 'Allemand', es: 'Espagnol', it: 'Italien',
  pt: 'Portugais', nl: 'Néerlandais', ru: 'Russe', zh: 'Chinois', ja: 'Japonais',
  ar: 'Arabe', la: 'Latin',
}

// Les valeurs d'une facette ne s'affichent pas toutes telles qu'elles sont
// indexées : une langue se lit en toutes lettres, et un booléen n'a de sens pour
// un lecteur que traduit en phrase.
function libelleValeur(champ: string, valeur: string): string {
  if (champ === 'libre_acces') return valeur === 'true' ? 'En libre accès' : 'Sous licence'
  if (champ === 'langue') return LANGUES[valeur] ?? valeur
  return valeur
}

function citation(r: Reference): string {
  const bouts: string[] = []
  if (r.auteurs?.length) {
    bouts.push(r.auteurs.length > 3 ? `${r.auteurs.slice(0, 3).join(', ')} et al.` : r.auteurs.join(', '))
  }
  bouts.push(`« ${r.titre} »`)
  if (r.revue) bouts.push(r.revue)
  const localisation = [r.volume && `vol. ${r.volume}`, r.numero && `n° ${r.numero}`,
                        r.annee && String(r.annee), r.pages && `p. ${r.pages}`]
    .filter(Boolean).join(', ')
  if (localisation) bouts.push(localisation)
  if (r.doi) bouts.push(`https://doi.org/${r.doi}`)
  return bouts.join('. ') + '.'
}

export function ResultatAcces({ reference }: { reference: Reference }) {
  const acces = reference.acces ?? []
  if (acces.length) {
    return (
      <div className="mt-2 flex flex-wrap gap-2">
        {acces.map(a => (
          <a key={`${a.bouquet_id}-${a.url}`} href={a.url} target="_blank" rel="noreferrer"
             className="inline-flex items-center gap-1.5 rounded-lg bg-primary/10 px-2.5 py-1 text-xs
                        font-medium text-primary hover:bg-primary/20">
            <ExternalLink size={12} />
            Accéder au texte intégral
            {a.bouquet && <span className="font-normal text-primary/70">· {a.bouquet}</span>}
            {a.embargo && <span className="font-normal text-primary/70">· {a.embargo}</span>}
            {a.acces_simultanes_libelle && (
              <span className="font-normal text-primary/70">· {a.acces_simultanes_libelle}</span>
            )}
          </a>
        ))}
      </div>
    )
  }
  if (reference.libre_acces && reference.url_libre_acces) {
    return (
      <div className="mt-2">
        <a href={reference.url_libre_acces} target="_blank" rel="noreferrer"
           className="inline-flex items-center gap-1.5 rounded-lg bg-green-50 px-2.5 py-1 text-xs
                      font-medium text-green-700 hover:bg-green-100">
          <Unlock size={12} /> Disponible en libre accès
        </a>
      </div>
    )
  }
  return (
    <p className="mt-2 text-xs text-gray-500">
      Cette référence n'est pas comprise dans les abonnements de la bibliothèque.
      Elle peut être demandée par le prêt entre bibliothèques.
    </p>
  )
}

export function Notice({ reference, lien = true }: { reference: Reference; lien?: boolean }) {
  const [citationVisible, setCitationVisible] = useState(false)
  const details = [reference.revue, reference.annee ? String(reference.annee) : null,
                   reference.type].filter(Boolean).join(' · ')
  return (
    <article className="border-b border-gray-100 py-5 last:border-0">
      <h3 className="text-base font-semibold text-gray-900 leading-snug">
        {lien ? <Link to={`/articles/${reference.id}`} className="hover:text-primary">{reference.titre}</Link>
              : reference.titre}
      </h3>
      {!!reference.auteurs?.length && (
        <p className="mt-1 text-sm text-gray-600">
          {reference.auteurs.length > 6
            ? `${reference.auteurs.slice(0, 6).join(', ')} et ${reference.auteurs.length - 6} autres`
            : reference.auteurs.join(', ')}
        </p>
      )}
      {details && <p className="mt-0.5 text-xs text-gray-500">{details}</p>}
      {reference.resume && (
        <p className={clsx('mt-2 text-sm text-gray-600 leading-relaxed', lien && 'line-clamp-4')}>
          {reference.resume}
        </p>
      )}
      {!!reference.sujets?.length && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {reference.sujets.slice(0, 5).map(s => (
            <span key={s} className="rounded-full bg-gray-100 px-2 py-0.5 text-xs text-gray-600">{s}</span>
          ))}
        </div>
      )}
      {reference.note_locale && (
        <p className="mt-2 rounded-lg border-l-2 border-primary/40 bg-primary/5 px-3 py-2 text-sm text-gray-700">
          <span className="font-medium">Note de la bibliothèque : </span>{reference.note_locale}
        </p>
      )}
      <ResultatAcces reference={reference} />
      <div className="mt-2 flex items-center gap-3 text-xs text-gray-400">
        <button onClick={() => setCitationVisible(v => !v)}
                className="inline-flex items-center gap-1 hover:text-gray-700">
          <Quote size={12} /> Citer
        </button>
        {reference.doi && (
          <a href={`https://doi.org/${reference.doi}`} target="_blank" rel="noreferrer"
             className="hover:text-gray-700">doi : {reference.doi}</a>
        )}
        {!!reference.cite_par && <span>cité {reference.cite_par} fois</span>}
      </div>
      {citationVisible && (
        <p className="mt-2 select-all rounded-lg bg-gray-50 px-3 py-2 text-xs text-gray-700 leading-relaxed">
          {citation(reference)}
        </p>
      )}
    </article>
  )
}
// Enregistrer une recherche pour être averti de ses nouveautés. La veille porte
// la requête ET les filtres en cours : c'est bien la recherche affichée que le
// lecteur met sous surveillance, pas une approximation.

function FormulaireVeille({ requete, facettes, onFerme }:
                          { requete: string; facettes: string[]; onFerme: () => void }) {
  const [courriel, setCourriel] = useState('')
  const [libelle, setLibelle] = useState(requete)
  const [frequence, setFrequence] = useState('hebdomadaire')
  const [etat, setEtat] = useState<'saisie' | 'enregistree'>('saisie')
  const [erreur, setErreur] = useState<string | null>(null)

  const enregistrer = useMutation({
    mutationFn: () => axios.post('/api/public/index-central/veille',
      { courriel, libelle, requete, facettes, frequence }).then(r => r.data),
    onSuccess: () => setEtat('enregistree'),
    onError: (e: any) => setErreur(e?.response?.data?.detail ?? "L'enregistrement a échoué."),
  })

  if (etat === 'enregistree') {
    return (
      <div className="mb-5 rounded-xl border border-green-200 bg-green-50 px-4 py-3">
        <p className="flex items-start gap-2 text-sm text-green-800">
          <Check size={15} className="mt-0.5 shrink-0" />
          <span>
            Votre veille est enregistrée. Vous recevrez un message à {courriel} dès que de
            nouvelles références répondront à cette recherche. Chaque message porte un lien
            pour l'arrêter.
          </span>
        </p>
        <button onClick={onFerme} className="mt-2 text-xs text-green-800 underline">Fermer</button>
      </div>
    )
  }

  return (
    <form onSubmit={e => { e.preventDefault(); setErreur(null); enregistrer.mutate() }}
          className="mb-5 rounded-xl border border-gray-200 bg-gray-50 p-4">
      <div className="mb-3 flex items-start justify-between gap-4">
        <p className="text-sm text-gray-600">
          Être averti quand de nouvelles références répondront à cette recherche.
          Les filtres que vous avez posés font partie de la veille.
        </p>
        <button type="button" onClick={onFerme} aria-label="Fermer"
                className="text-gray-400 hover:text-gray-600"><X size={15} /></button>
      </div>

      <div className="grid gap-3 sm:grid-cols-3">
        <label className="block">
          <span className="mb-1 block text-xs font-medium text-gray-600">Votre adresse</span>
          <input type="email" required value={courriel} onChange={e => setCourriel(e.target.value)}
                 placeholder="prenom.nom@exemple.fr"
                 className="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm
                            focus:border-primary focus:outline-none" />
        </label>
        <label className="block">
          <span className="mb-1 block text-xs font-medium text-gray-600">Nom de la veille</span>
          <input value={libelle} onChange={e => setLibelle(e.target.value)}
                 placeholder="Sobriété énergétique"
                 className="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm
                            focus:border-primary focus:outline-none" />
        </label>
        <label className="block">
          <span className="mb-1 block text-xs font-medium text-gray-600">Fréquence</span>
          <select value={frequence} onChange={e => setFrequence(e.target.value)}
                  className="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm
                             focus:border-primary focus:outline-none">
            <option value="hebdomadaire">Chaque semaine</option>
            <option value="mensuelle">Chaque mois</option>
          </select>
        </label>
      </div>

      {erreur && <p className="mt-2 text-sm text-amber-700">{erreur}</p>}

      <button type="submit" disabled={enregistrer.isPending}
              className="mt-3 rounded-xl bg-primary px-5 py-2 text-sm font-medium text-white
                         hover:bg-primary/90 disabled:opacity-50">
        {enregistrer.isPending ? 'Enregistrement…' : 'Enregistrer la veille'}
      </button>
      <p className="mt-2 text-xs text-gray-500">
        Votre adresse ne sert qu'à cet envoi. Un message vide n'est jamais expédié :
        vous n'êtes averti que lorsqu'il y a du nouveau.
      </p>
    </form>
  )
}

// ── Recherche unique : le catalogue et l'index, une seule requête ─────────────

const PORTEES: { cle: string; label: string }[] = [
  { cle: 'tout', label: 'Tout' },
  { cle: 'catalogue', label: 'Nos collections' },
  { cle: 'index', label: 'Articles et publications' },
]

function NoticeCatalogue({ notice }: { notice: any }) {
  const disponibles = notice.nb_disponibles ?? 0
  const exemplaires = notice.nb_exemplaires ?? 0
  return (
    <article className="border-b border-gray-100 py-4 last:border-0">
      <h3 className="text-sm font-semibold leading-snug text-gray-900">
        <Link to={`/catalogue/${notice.id}`} className="hover:text-primary">{notice.titre}</Link>
      </h3>
      <p className="mt-0.5 text-xs text-gray-500">
        {[notice.auteur, notice.annee, notice.type_doc].filter(Boolean).join(' · ')}
      </p>
      {!!exemplaires && (
        <p className="mt-1 text-xs">
          {disponibles > 0
            ? <span className="font-medium text-green-700">{disponibles} exemplaire{disponibles > 1 ? 's' : ''} disponible{disponibles > 1 ? 's' : ''}</span>
            : <span className="text-amber-700">Tous les exemplaires sont empruntés</span>}
        </p>
      )}
    </article>
  )
}

export default function PublicIndexCentral() {
  const [params, setParams] = useSearchParams()
  const [saisie, setSaisie] = useState(params.get('q') ?? '')
  const [veilleOuverte, setVeilleOuverte] = useState(false)

  const q = params.get('q') ?? ''
  const page = Number(params.get('page') ?? 1)
  const portee = params.get('portee') ?? 'tout'
  const tri = params.get('tri') ?? ''
  const accessibleSeulement = params.get('acces') === '1'
  const facettes = params.getAll('facette')
  const annees = params.getAll('annee')
  const langues = params.getAll('langue')

  useEffect(() => { setSaisie(q) }, [q])

  // Une modification de critère ramène toujours à la première page : rester en
  // page 7 après avoir coché une facette donnerait un écran vide sans raison
  // apparente.
  const modifier = (maj: (p: URLSearchParams) => void, gardePage = false) => {
    const p = new URLSearchParams(params)
    maj(p)
    if (!gardePage) p.delete('page')
    setParams(p)
  }

  // Cliquer une valeur déjà retenue la retire : c'est le même bouton qui pose et
  // qui lève le filtre, comme partout ailleurs dans l'application.
  const basculer = (nom: string, valeur: string) => modifier(p => {
    const actuelles = p.getAll(nom)
    const restantes = actuelles.filter(v => v !== valeur)
    const finales = restantes.length === actuelles.length ? [...actuelles, valeur] : restantes
    p.delete(nom)
    finales.forEach(v => p.append(nom, v))
  })

  const requete = {
    q, page, par_page: PAR_PAGE, portee, tri: tri || undefined,
    accessible_seulement: accessibleSeulement || undefined,
    facette: facettes, annee: annees, langue: langues,
  }
  const { data, isLoading, isError } = useQuery<any>({
    queryKey: ['public-decouverte', requete],
    queryFn: () => axios.get('/api/public/index-central/recherche-unifiee', { params: requete })
      .then(r => r.data),
    retry: false,
    placeholderData: (prev: any) => prev,
  })

  const catalogue = data?.catalogue ?? { total: 0, resultats: [] }
  const index = data?.index ?? { total: 0, resultats: [] }
  const communes: Record<string, Record<string, number>> = data?.facettes_communes ?? {}
  const distributionIndex: Record<string, Record<string, number>> = index?.facettes ?? {}
  const pages = Math.max(1, Math.ceil(Math.max(catalogue.total ?? 0, index.total ?? 0) / PAR_PAGE))

  if (isError) {
    return (
      <div className="mx-auto max-w-6xl px-4 py-10">
        <h1 className="mb-2 text-2xl font-bold text-gray-900">Recherche</h1>
        <p className="text-sm text-gray-500">Cette rubrique n'est pas disponible actuellement.</p>
      </div>
    )
  }

  const filtresPoses = [
    ...annees.map(v => ({ nom: 'annee', valeur: v, label: `Année : ${v}` })),
    ...langues.map(v => ({ nom: 'langue', valeur: v, label: `Langue : ${libelleValeur('langue', v)}` })),
    ...facettes.map(f => {
      const [champ, ...reste] = f.split(':')
      return { nom: 'facette', valeur: f,
               label: `${TITRES_FACETTES[champ] ?? champ} : ${libelleValeur(champ, reste.join(':'))}` }
    }),
  ]

  return (
    <div className="mx-auto max-w-6xl px-4 py-10">
      <h1 className="mb-1 text-2xl font-bold text-gray-900">Recherche</h1>
      <p className="mb-6 max-w-3xl text-sm text-gray-600">
        Une seule recherche interroge nos collections et un index de références savantes :
        articles de revues, chapitres et communications. Les documents que nous détenons et
        les publications qui existent ailleurs sont présentés séparément, parce qu'ils ne
        répondent pas à la même question. Quand un texte est compris dans nos abonnements,
        le lien d'accès apparaît sous la référence.
      </p>

      <form onSubmit={e => { e.preventDefault(); modifier(p => { saisie ? p.set('q', saisie) : p.delete('q') }) }}
            className="mb-5">
        <div className="flex gap-2">
          <div className="relative flex-1">
            <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
            <input value={saisie} onChange={e => setSaisie(e.target.value)}
                   aria-label="Termes de la recherche"
                   placeholder="Titre, auteur, sujet, mots du résumé…"
                   className="w-full rounded-xl border border-gray-200 py-2.5 pl-10 pr-3 text-sm
                              focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary" />
          </div>
          <button type="submit"
                  className="rounded-xl bg-primary px-5 py-2.5 text-sm font-medium text-white hover:bg-primary/90">
            Rechercher
          </button>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-2 text-sm">
          <div className="flex gap-1" role="group" aria-label="Portée de la recherche">
            {PORTEES.map(p => (
              <button key={p.cle} type="button"
                      onClick={() => modifier(x => { p.cle === 'tout' ? x.delete('portee') : x.set('portee', p.cle) })}
                      aria-pressed={portee === p.cle}
                      className={clsx('rounded-lg px-3 py-1 text-sm font-medium transition-colors',
                        portee === p.cle ? 'bg-primary/10 text-primary' : 'text-gray-600 hover:bg-gray-100')}>
                {p.label}
              </button>
            ))}
          </div>
          {portee !== 'catalogue' && (
            <>
              <label className="inline-flex items-center gap-2 text-gray-600">
                <input type="checkbox" checked={accessibleSeulement}
                       onChange={e => modifier(p => { e.target.checked ? p.set('acces', '1') : p.delete('acces') })}
                       className="rounded border-gray-300 text-primary focus:ring-primary" />
                Seulement les articles auxquels nous donnons accès
              </label>
              <label className="inline-flex items-center gap-2 text-gray-600">
                Trier les articles par
                <select value={tri}
                        onChange={e => modifier(p => { e.target.value ? p.set('tri', e.target.value) : p.delete('tri') })}
                        className="rounded-lg border border-gray-200 px-2 py-1 text-sm focus:border-primary focus:outline-none">
                  <option value="">Pertinence</option>
                  <option value="annee">Année, la plus récente d'abord</option>
                  <option value="cite_par">Nombre de citations</option>
                </select>
              </label>
            </>
          )}
        </div>
      </form>

      {(q || facettes.length || annees.length || langues.length) && !veilleOuverte && (
        <button onClick={() => setVeilleOuverte(true)}
                className="mb-5 inline-flex items-center gap-2 rounded-xl border border-gray-200
                           px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50">
          <BellPlus size={14} /> Être averti des nouveautés de cette recherche
        </button>
      )}

      {veilleOuverte && (
        <FormulaireVeille requete={q}
                          facettes={[...facettes,
                                     ...annees.map(a => `annee:${a}`),
                                     ...langues.map(l => `langue:${l}`)]}
                          onFerme={() => setVeilleOuverte(false)} />
      )}

      {!!filtresPoses.length && (
        <div className="mb-4 flex flex-wrap items-center gap-2">
          {filtresPoses.map(f => (
            <button key={`${f.nom}-${f.valeur}`} onClick={() => basculer(f.nom, f.valeur)}
                    className="inline-flex items-center gap-1.5 rounded-full bg-primary/10 px-3 py-1
                               text-xs font-medium text-primary hover:bg-primary/20">
              {f.label}
              <span aria-hidden>×</span>
              <span className="sr-only">Retirer ce filtre</span>
            </button>
          ))}
          <button onClick={() => modifier(p => { p.delete('facette'); p.delete('annee'); p.delete('langue') })}
                  className="text-xs text-gray-500 underline hover:text-gray-700">
            Tout retirer
          </button>
        </div>
      )}

      <div className="grid gap-8 md:grid-cols-[240px_1fr]">
        <aside>
          <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-gray-400">
            Filtres portant sur les deux fonds
          </p>
          {['annee', 'langue'].map(axe => {
            const valeurs = communes[axe] ?? {}
            if (!Object.keys(valeurs).length) return null
            const retenues = axe === 'annee' ? annees : langues
            return (
              <section key={axe} className="mb-6">
                <h2 className="mb-2 text-xs font-semibold uppercase tracking-wide text-gray-500">
                  {TITRES_FACETTES[axe] ?? axe}
                </h2>
                <ul className="space-y-1">
                  {Object.entries(valeurs).slice(0, 10).map(([valeur, nb]) => (
                    <li key={valeur}>
                      <button onClick={() => basculer(axe, valeur)}
                              className={clsx('flex w-full items-baseline justify-between gap-2 rounded-lg px-2 py-1 text-left text-sm',
                                retenues.includes(valeur) ? 'bg-primary/10 font-medium text-primary'
                                                          : 'text-gray-600 hover:bg-gray-50')}>
                        <span className="truncate">{libelleValeur(axe, valeur)}</span>
                        <span className="shrink-0 text-xs text-gray-400">{nb}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </section>
            )
          })}

          {portee !== 'catalogue' && (
            <>
              <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-gray-400">
                Filtres propres aux articles
              </p>
              {Object.entries(distributionIndex)
                .filter(([champ, v]) => champ !== 'annee' && champ !== 'langue' && Object.keys(v ?? {}).length)
                .map(([champ, valeurs]) => (
                  <section key={champ} className="mb-6">
                    <h2 className="mb-2 text-xs font-semibold uppercase tracking-wide text-gray-500">
                      {TITRES_FACETTES[champ] ?? champ}
                    </h2>
                    <ul className="space-y-1">
                      {Object.entries(valeurs).slice(0, 8).map(([valeur, nb]) => {
                        const cle = `${champ}:${valeur}`
                        return (
                          <li key={valeur}>
                            <button onClick={() => basculer('facette', cle)}
                                    className={clsx('flex w-full items-baseline justify-between gap-2 rounded-lg px-2 py-1 text-left text-sm',
                                      facettes.includes(cle) ? 'bg-primary/10 font-medium text-primary'
                                                             : 'text-gray-600 hover:bg-gray-50')}>
                              <span className="truncate">{libelleValeur(champ, valeur)}</span>
                              <span className="shrink-0 text-xs text-gray-400">{nb}</span>
                            </button>
                          </li>
                        )
                      })}
                    </ul>
                  </section>
                ))}
            </>
          )}
        </aside>

        <div>
          {isLoading && <p className="text-sm text-gray-500" role="status">Recherche en cours…</p>}

          {portee !== 'index' && (
            <section className="mb-10">
              <h2 className="mb-1 text-sm font-semibold uppercase tracking-wide text-gray-500">
                Dans nos collections
              </h2>
              {catalogue.indisponible ? (
                <p className="text-sm text-amber-700">
                  La recherche dans nos collections est momentanément indisponible.
                  Les articles et publications restent interrogeables.
                </p>
              ) : (
                <>
                  <p className="mb-2 text-sm text-gray-500">
                    {catalogue.total === 0 ? 'Aucun document de nos collections ne correspond.'
                      : `${(catalogue.total ?? 0).toLocaleString('fr-FR')} document${catalogue.total > 1 ? 's' : ''}`}
                  </p>
                  {(catalogue.resultats ?? []).map((n: any) => <NoticeCatalogue key={n.id} notice={n} />)}
                </>
              )}
            </section>
          )}

          {portee !== 'catalogue' && (
            <section>
              <h2 className="mb-1 text-sm font-semibold uppercase tracking-wide text-gray-500">
                Articles et publications
              </h2>
              <p className="mb-2 text-sm text-gray-500">
                {index.total === 0 ? 'Aucune référence ne correspond à cette recherche.'
                  : `${(index.total ?? 0).toLocaleString('fr-FR')} référence${index.total > 1 ? 's' : ''}`}
                {index.duree_ms != null && index.total > 0 && (
                  <span className="text-gray-400"> · {index.duree_ms} ms</span>
                )}
              </p>
              {(index.resultats ?? []).map((r: Reference) => <Notice key={r.id} reference={r} />)}
            </section>
          )}

          {pages > 1 && (
            <nav className="mt-6 flex items-center justify-center gap-3" aria-label="Pagination">
              <button disabled={page <= 1}
                      onClick={() => modifier(p => p.set('page', String(page - 1)), true)}
                      className="rounded-lg border border-gray-200 px-3 py-1.5 text-sm disabled:opacity-40">
                Précédent
              </button>
              <span className="text-sm text-gray-500">Page {page} sur {pages}</span>
              <button disabled={page >= pages}
                      onClick={() => modifier(p => p.set('page', String(page + 1)), true)}
                      className="rounded-lg border border-gray-200 px-3 py-1.5 text-sm disabled:opacity-40">
                Suivant
              </button>
            </nav>
          )}
        </div>
      </div>
    </div>
  )
}
