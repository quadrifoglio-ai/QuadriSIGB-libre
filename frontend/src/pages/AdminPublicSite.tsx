import { Globe, Palette, Calendar, Monitor, CheckCircle2, Clock, MapPin, Info } from 'lucide-react'

const ROUTES = [
  { path: '/',               desc: 'Accueil : catalogue (redirect vers /catalogue)' },
  { path: '/catalogue',      desc: 'Recherche dans le catalogue (OPAC)' },
  { path: '/catalogue/:id',  desc: 'Fiche d\'une notice avec exemplaires et disponibilité' },
  { path: '/agenda',         desc: 'Agenda culturel (OpenAgenda)' },
  { path: '/bibliotheque',   desc: 'Infos pratiques, horaires, plan OpenStreetMap' },
  { path: '/mon-compte/login', desc: 'Connexion lecteur (numéro de carte + mot de passe)' },
  { path: '/mon-compte',     desc: 'Espace lecteur : prêts en cours, prolongation, réservations' },
]

const API_ENDPOINTS = [
  { method: 'GET',  path: '/api/public/params',                         auth: false, desc: 'Paramètres publics (nom biblio, couleur, OpenAgenda slug)' },
  { method: 'GET',  path: '/api/public/sites',                          auth: false, desc: 'Liste des sites avec horaires' },
  { method: 'GET',  path: '/api/public/catalogue',                      auth: false, desc: 'Recherche OPAC (q, type_doc, disponible, site_id, page, limit)' },
  { method: 'GET',  path: '/api/public/catalogue/:id',                  auth: false, desc: 'Fiche notice complète + exemplaires' },
  { method: 'POST', path: '/api/public/auth/login',                     auth: false, desc: 'Authentification lecteur (numero + mot de passe) → JWT 1h' },
  { method: 'GET',  path: '/api/public/mon-compte/prets',               auth: true,  desc: 'Prêts en cours du lecteur connecté' },
  { method: 'POST', path: '/api/public/mon-compte/prets/:id/renouveler',auth: true,  desc: 'Prolonger un prêt' },
  { method: 'GET',  path: '/api/public/mon-compte/reservations',        auth: true,  desc: 'Réservations du lecteur connecté' },
]

const PARAMS = [
  { cle: 'nom_bibliotheque', desc: 'Nom affiché dans l\'en-tête du site public', def: 'Bibliothèque municipale' },
  { cle: 'theme_couleur',    desc: 'Couleur principale du site (hex)',            def: '#1D6A96' },
  { cle: 'openagenda_slug',  desc: 'Slug de l\'agenda OpenAgenda',                def: '(vide)' },
  { cle: 'site_description', desc: 'Texte d\'accroche en page d\'accueil',        def: '(vide)' },
]

export default function AdminPublicSite() {
  return (
    <div className="p-8 max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
          <Globe size={22} className="text-primary" />
          Site public : OPAC & espace lecteur
        </h1>
        <p className="text-sm text-gray-400 mt-1">
          Site accessible aux usagers, intégré à la même instance QuadriSIGB
        </p>
      </div>

      {/* Statut */}
      <div className="bg-white rounded-2xl border border-gray-200 p-5">
        <h2 className="text-sm font-semibold text-gray-700 mb-4 flex items-center gap-2">
          <Monitor size={15} className="text-primary" /> Pages disponibles
        </h2>
        <div className="space-y-0">
          {ROUTES.map(({ path, desc }) => (
            <div key={path} className="flex items-start gap-3 py-2 border-b border-gray-50 last:border-0">
              <CheckCircle2 size={14} className="text-green-500 shrink-0 mt-0.5" />
              <code className="text-xs font-mono text-primary w-52 shrink-0">{path}</code>
              <p className="text-sm text-gray-500 flex-1">{desc}</p>
            </div>
          ))}
        </div>
      </div>

      {/* API */}
      <div className="bg-white rounded-2xl border border-gray-200 p-5">
        <h2 className="text-sm font-semibold text-gray-700 mb-4 flex items-center gap-2">
          <Globe size={15} className="text-primary" /> Endpoints API publics
        </h2>
        <div className="space-y-0">
          {API_ENDPOINTS.map(({ method, path, auth, desc }) => (
            <div key={path + method} className="flex items-start gap-3 py-2 border-b border-gray-50 last:border-0">
              <span className={`text-xs font-mono font-bold w-10 shrink-0 mt-0.5 ${method === 'GET' ? 'text-blue-600' : 'text-green-600'}`}>
                {method}
              </span>
              <code className="text-xs font-mono text-gray-700 w-60 shrink-0">{path}</code>
              <div className="flex-1 min-w-0">
                <p className="text-xs text-gray-500">{desc}</p>
                {auth && (
                  <span className="text-xs text-orange-600 font-medium">JWT lecteur requis</span>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Paramètres */}
      <div className="bg-white rounded-2xl border border-gray-200 p-5">
        <h2 className="text-sm font-semibold text-gray-700 mb-4 flex items-center gap-2">
          <Palette size={15} className="text-primary" /> Paramètres de personnalisation
        </h2>
        <p className="text-xs text-gray-400 mb-3">
          À configurer dans <code>parametres_globaux</code> via la base de données ou un futur éditeur admin.
        </p>
        <div className="space-y-2">
          {PARAMS.map(({ cle, desc, def }) => (
            <div key={cle} className="border border-gray-100 rounded-lg p-3">
              <code className="text-xs text-primary font-mono">{cle}</code>
              <p className="text-xs text-gray-500 mt-0.5">{desc}</p>
              <p className="text-xs text-gray-300 mt-0.5">Défaut : {def}</p>
            </div>
          ))}
        </div>
      </div>

      {/* Auth lecteur */}
      <div className="bg-white rounded-2xl border border-gray-200 p-5">
        <h2 className="text-sm font-semibold text-gray-700 mb-3 flex items-center gap-2">
          <MapPin size={15} className="text-primary" /> Authentification lecteur
        </h2>

        <div className="p-3 bg-blue-50 border border-blue-200 rounded-xl text-xs text-blue-700 flex gap-2">
          <Info size={13} className="shrink-0 mt-0.5" />
          <span>
            Le mot de passe lecteur est stocké en bcrypt dans <code>usagers.sip2_pin</code> (même champ que SIP2).
            <strong> Le mot de passe est obligatoire</strong> : un compte sans mot de passe ne peut pas se connecter au site public.
            Il se définit à la création de l'usager ou via la fonction « Mot de passe oublié » du site public.
          </span>
        </div>
      </div>
    </div>
  )
}
