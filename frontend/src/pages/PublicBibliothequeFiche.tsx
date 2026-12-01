import { Link, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { ArrowLeft, Calendar, Clock, MapPin, Mail, Phone, Search } from 'lucide-react'
import LeafletMap from '../components/LeafletMap'
import CmsBlocsArea from '../components/cms/CmsBlocsArea'
import CmsRenderedHtml from '../components/cms/CmsRenderedHtml'
import CmsWidget from '../components/cms/CmsWidget'
import type { Bloc as CmsBloc } from '../components/cms/BlocEditor'
import PublicCarousel from './PublicCarousel'
import { StatutOuverture } from '../components/public/CarteReseau'
import { SectionArticles, SectionCoupsDeCoeur } from '../components/public/AccueilAlertes'
import { useAuth } from '../contexts/AuthContext'
import { useCmsLang } from '../hooks/useSiteConfig'
import { usePageMeta } from '../lib/usePageMeta'
import { sanitizeHtml } from '../lib/sanitizeHtml'

const JOURS = ['', 'Lundi', 'Mardi', 'Mercredi', 'Jeudi', 'Vendredi', 'Samedi', 'Dimanche']
const heure = (h?: string | null) => (h ? String(h).slice(0, 5).replace(':', ' h ') : '')

/** Accueil propre à une bibliothèque : présentation, horaires, services, actualités et blocs composés par l'équipe. */
export default function PublicBibliothequeFiche() {
  const { slug } = useParams<{ slug: string }>()
  const auth = useAuth()
  const isAdmin = auth.hasModuleAdmin('site_public')
  const [lang] = useCmsLang()
  const { data: site, isError, isLoading } = useQuery<any>({
    queryKey: ['public-bibliotheque', slug],
    queryFn: () => axios.get(`/api/public/bibliotheques/${slug}`).then(r => r.data),
    retry: false,
  })
  const blocSlug = site?.bloc_slug as string | undefined
  const { data: blocsPublics = [] } = useQuery<CmsBloc[]>({
    queryKey: ['public-blocs', blocSlug, lang],
    queryFn: () => axios.get('/api/public/blocs', { params: { slug: blocSlug, lang } }).then(r => r.data),
    enabled: !!blocSlug && !isAdmin,
  })
  const { data: blocsAdmin = [] } = useQuery<CmsBloc[]>({
    queryKey: ['admin-blocs'],
    queryFn: () => axios.get('/api/admin/site-public/blocs').then(r => r.data),
    enabled: isAdmin,
  })
  const blocs = isAdmin ? blocsAdmin.filter(b => b.slug === blocSlug).sort((a, b) => a.ordre - b.ordre) : blocsPublics
  const { data: agenda } = useQuery<any>({
    queryKey: ['public-agenda-site', site?.id],
    queryFn: () => axios.get('/api/public/agenda', { params: { page: 1, size: 4, site_id: site.id } }).then(r => r.data),
    enabled: !!site?.id,
  })
  usePageMeta({ title: site?.nom, description: site?.presentation ? String(site.presentation).replace(/<[^>]+>/g, '').slice(0, 160) : undefined, ogImage: site?.image_url })

  if (isLoading) return <div className="max-w-5xl mx-auto px-4 py-10 text-sm text-gray-600">Chargement…</div>
  if (isError || !site) {
    return (
      <div className="max-w-3xl mx-auto px-4 py-16 text-center">
        <p className="text-sm text-gray-700">Cette bibliothèque n'a pas de page sur le portail.</p>
        <Link to="/bibliotheque" className="text-sm text-primary underline mt-2 inline-block">Voir le réseau</Link>
      </div>
    )
  }
  const situe = site.latitude && site.longitude
  const horaires: any[] = site.horaires ?? []
  return (
    <div className="max-w-5xl mx-auto px-4 py-10 space-y-8">
      <div>
        <Link to="/bibliotheque" className="inline-flex items-center gap-1 text-sm text-gray-700 hover:text-primary mb-3"><ArrowLeft size={14} aria-hidden /> Le réseau</Link>
        <h1 className="text-3xl font-bold text-gray-900">{site.nom}</h1>
        <div className="mt-2"><StatutOuverture etat={site.ouverture} /></div>
      </div>
      {site.image_url && <img src={site.image_url} alt="" className="w-full max-h-80 object-cover rounded-2xl" />}
      {site.presentation && <CmsRenderedHtml html={sanitizeHtml(site.presentation)} className="prose-cms" />}

      <div className="grid md:grid-cols-2 gap-6">
        <section aria-labelledby="titre-acces" className="bg-white rounded-2xl border border-gray-100 p-5 text-sm text-gray-800 space-y-2">
          <h2 id="titre-acces" className="text-base font-semibold text-gray-900">Accès et contact</h2>
          {site.adresse && <p className="flex items-start gap-2"><MapPin size={14} className="mt-0.5 shrink-0 text-primary" aria-hidden /> {site.adresse}</p>}
          {site.telephone && <p className="flex items-center gap-2"><Phone size={14} className="text-primary" aria-hidden /> <a href={`tel:${site.telephone}`} className="hover:underline">{site.telephone}</a></p>}
          {site.email && <p className="flex items-center gap-2"><Mail size={14} className="text-primary" aria-hidden /> <a href={`mailto:${site.email}`} className="hover:underline">{site.email}</a></p>}
          {site.services?.length > 0 && (
            <div className="pt-2">
              <h3 className="text-sm font-semibold text-gray-900 mb-1">Services</h3>
              <ul className="flex flex-wrap gap-1.5">
                {site.services.map((s: any) => <li key={s.id} className="text-xs bg-primary/10 text-primary-800 px-2 py-0.5 rounded-full">{s.libelle}</li>)}
              </ul>
            </div>
          )}
          <Link to={`/catalogue?site_id=${site.id}`} className="inline-flex items-center gap-1.5 text-primary font-medium hover:underline pt-2">
            <Search size={14} aria-hidden /> Chercher dans le fonds de cette bibliothèque
          </Link>
        </section>
        <section aria-labelledby="titre-horaires" className="bg-white rounded-2xl border border-gray-100 p-5 text-sm text-gray-800">
          <h2 id="titre-horaires" className="text-base font-semibold text-gray-900 flex items-center gap-2 mb-2"><Clock size={15} className="text-primary" aria-hidden /> Horaires</h2>
          {horaires.length === 0 ? <p className="text-gray-600">Horaires non renseignés.</p> : (
            <dl className="space-y-1">
              {[1, 2, 3, 4, 5, 6, 7].map(j => {
                const plages = horaires.filter(h => h.jour === j && !h.ferme)
                return (
                  <div key={j} className="flex justify-between gap-4">
                    <dt className="font-medium">{JOURS[j]}</dt>
                    <dd>{plages.length ? plages.map(h => `${heure(h.heure_ouverture)} à ${heure(h.heure_fermeture)}`).join(', ') : 'Fermé'}</dd>
                  </div>
                )
              })}
            </dl>
          )}
        </section>
      </div>

      {situe && <LeafletMap sites={[site]} height={240} />}

      {blocSlug && (
        <CmsBlocsArea slug={blocSlug} blocs={blocs} page={null} publicQueryKey={['public-blocs', blocSlug]}
          renderBloc={b => b.type === 'carousel' && b.panier_id ? (
            <PublicCarousel key={b.id} panierId={b.panier_id} titre={b.titre} />
          ) : b.type === 'widget' && b.contenu ? (
            <CmsWidget key={b.id} url={b.contenu} titre={b.titre} />
          ) : (
            <div key={b.id} className="bg-primary/5 rounded-2xl overflow-hidden border border-primary/10">
              {b.image_url && <img src={b.image_url} alt={b.titre ?? ''} className="w-full max-h-64 object-cover" />}
              <div className="p-6">
                {b.titre && <h2 className="text-base font-semibold text-gray-900 mb-2">{b.titre}</h2>}
                {b.contenu && <CmsRenderedHtml html={sanitizeHtml(b.contenu)} className="prose-cms" />}
              </div>
            </div>
          )} />
      )}

      <SectionArticles siteId={site.id} />
      <SectionCoupsDeCoeur siteId={site.id} />

      {agenda?.events?.length > 0 && (
        <section aria-labelledby="titre-agenda-site">
          <h2 id="titre-agenda-site" className="flex items-center gap-2 text-base font-semibold text-gray-900 mb-3"><Calendar size={16} className="text-primary" aria-hidden /> Prochains rendez-vous</h2>
          <ul className="grid sm:grid-cols-2 gap-3">
            {agenda.events.map((e: any) => (
              <li key={e.uid} className="bg-white rounded-xl border border-gray-100 p-3">
                {String(e.url).startsWith('/')
                  ? <Link to={e.url} className="text-sm font-medium text-gray-900 hover:text-primary hover:underline">{e.titre}</Link>
                  : <a href={e.url} target="_blank" rel="noopener noreferrer" className="text-sm font-medium text-gray-900 hover:text-primary hover:underline">{e.titre}</a>}
                <p className="text-xs text-gray-600 mt-0.5">{e.date_affichage}</p>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}
