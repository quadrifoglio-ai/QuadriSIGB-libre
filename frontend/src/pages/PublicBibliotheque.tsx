import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { Link } from 'react-router-dom'
import { MapPin, Phone, Mail, Clock } from 'lucide-react'
import CarteReseau from '../components/public/CarteReseau'
import { ExportWidget } from '../components/public/AccueilAlertes'

const JOURS = ['', 'Lundi', 'Mardi', 'Mercredi', 'Jeudi', 'Vendredi', 'Samedi', 'Dimanche']

function fmt(t: string | null) {
  if (!t) return ''
  return t.slice(0, 5)
}

export default function PublicBibliotheque() {
  const { data: sites = [] } = useQuery({
    queryKey: ['public-sites'],
    queryFn: () => axios.get('/api/public/sites').then(r => r.data),
  })
  const { data: params = {} } = useQuery({
    queryKey: ['public-params'],
    queryFn: () => axios.get('/api/public/params').then(r => r.data),
  })
  const { data: blocs = [] } = useQuery<{id:number; slug:string; titre:string|null; contenu:string|null; image_url:string|null}[]>({
    queryKey: ['public-blocs-bib'],
    queryFn: () => axios.get('/api/public/blocs', { params: { slug: 'bibliotheque' } }).then(r => r.data),
  })

  return (
    <div className="max-w-3xl mx-auto px-4 py-10 space-y-10">

      {/* Titre */}
      <div>
        <h1 className="text-3xl font-bold text-gray-900">{params.nom_bibliotheque ?? 'La bibliothèque'}</h1>
        {params.site_description && (
          <p className="text-gray-500 mt-2 text-base leading-relaxed">{params.site_description}</p>
        )}
      </div>

      {/* Carte réseau */}
      <CarteReseau />
      <ExportWidget nom="bibliotheques" libelle="Récupérer la liste des bibliothèques" />

      <p className="text-sm text-gray-500">
        <Link to="/carte" className="text-primary font-medium hover:underline inline-flex items-center gap-1">
          <MapPin size={14} /> Voir la carte des documents géolocalisés
        </Link>
      </p>

      {/* Blocs CMS */}
      {blocs.map(b => (
        <div key={b.id} className="rounded-2xl overflow-hidden border border-gray-100 bg-white shadow-sm">
          {b.image_url && <img src={b.image_url} alt={b.titre ?? ''} className="w-full max-h-64 object-cover" />}
          <div className="p-6 text-gray-700">
          {b.titre && <h2 className="text-lg font-semibold text-gray-900 mb-2">{b.titre}</h2>}
          <p className="whitespace-pre-line text-sm">{b.contenu}</p>
          </div>
        </div>
      ))}

      {/* Sites */}
      {sites.map((s: any) => (
        <div key={s.id} className="bg-white rounded-2xl border border-gray-100 shadow-sm overflow-hidden">
          <div className="px-6 py-5 border-b border-gray-50">
            <h2 className="text-lg font-semibold text-gray-900">{s.nom}</h2>
          </div>

          <div className="grid md:grid-cols-2 gap-0 divide-y md:divide-y-0 md:divide-x divide-gray-50">
            {/* Infos pratiques */}
            <div className="px-6 py-5 space-y-3">
              <h3 className="text-xs font-semibold text-gray-400 uppercase tracking-wide mb-4">Infos pratiques</h3>
              {(s.adresse || s.ville) && (
                <div className="flex gap-3">
                  <MapPin size={16} className="text-primary shrink-0 mt-0.5" />
                  <div className="text-sm text-gray-700">
                    {s.adresse && <div>{s.adresse}</div>}
                    {s.complement && <div>{s.complement}</div>}
                    {(s.code_postal || s.ville) && <div>{[s.code_postal, s.ville].filter(Boolean).join(' ')}</div>}
                  </div>
                </div>
              )}
              {s.telephone && (
                <div className="flex gap-3">
                  <Phone size={16} className="text-primary shrink-0 mt-0.5" />
                  <a href={`tel:${s.telephone}`} className="text-sm text-gray-700 hover:text-primary">{s.telephone}</a>
                </div>
              )}
              {s.email && (
                <div className="flex gap-3">
                  <Mail size={16} className="text-primary shrink-0 mt-0.5" />
                  <a href={`mailto:${s.email}`} className="text-sm text-gray-700 hover:text-primary">{s.email}</a>
                </div>
              )}
              {!s.adresse && !s.telephone && !s.email && (
                <p className="text-sm text-gray-300 italic">Coordonnées non renseignées</p>
              )}
            </div>

            {/* Horaires */}
            <div className="px-6 py-5">
              <h3 className="text-xs font-semibold text-gray-400 uppercase tracking-wide mb-4 flex items-center gap-2">
                <Clock size={13} /> Horaires d'ouverture
              </h3>
              {s.horaires.length === 0 ? (
                <p className="text-sm text-gray-300 italic">Horaires non renseignés</p>
              ) : (
                <div className="space-y-1">
                  {Array.from({length: 7}, (_, i) => i + 1).map(jour => {
                    const plages = s.horaires
                      .filter((x: any) => x.jour === jour && !x.ferme)
                      .sort((a: any, b: any) => (a.heure_ouverture || '').localeCompare(b.heure_ouverture || ''))
                    return (
                      <div key={jour} className="flex items-baseline justify-between py-1.5 border-b border-gray-50 last:border-0">
                        <span className="text-sm text-gray-700 w-24">{JOURS[jour]}</span>
                        {plages.length === 0 ? (
                          <span className="text-xs text-gray-400">Fermé</span>
                        ) : (
                          <span className="text-sm text-gray-700 font-medium text-right">
                            {plages.map((h: any, i: number) => (
                              <span key={i}>{i > 0 && ' | '}{fmt(h.heure_ouverture)} – {fmt(h.heure_fermeture)}</span>
                            ))}
                          </span>
                        )}
                      </div>
                    )
                  })}
                </div>
              )}
            </div>
          </div>
        </div>
      ))}
    </div>
  )
}
