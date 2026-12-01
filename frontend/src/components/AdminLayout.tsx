import { Link, useLocation } from "react-router-dom"
import { ChevronLeft, ExternalLink, Monitor, LayoutGrid, Settings, SlidersHorizontal, Users, CreditCard, Building2, Globe, MapPin, Tag, Cpu, Server, Clock, FileText, Bell, ArrowRightLeft, KeyRound, Package, RefreshCw, Activity, Menu, Palette, BarChart3, Zap, Webhook, Newspaper, Sparkles, MessageSquare, UserPlus, ShieldCheck, CalendarClock, Shuffle, Map as MapIcon, Library, ListOrdered, Archive, ShieldAlert, GitMerge, Layers, Network } from 'lucide-react'
import { clsx } from 'clsx'
import { useAuth } from '../contexts/AuthContext'

const ADMIN_NAV: Array<{ to: string; icon: any; label: string; adminOnly?: boolean; module?: string }> = [
  { to: '/admin/grilles',             icon: LayoutGrid,        label: 'Grilles de saisie',       module: 'catalogage' },
  { to: '/admin/facettes',            icon: SlidersHorizontal, label: 'Facettes recherche',      module: 'catalogage' },
  { to: '/admin/catalogue-reglages',  icon: SlidersHorizontal, label: 'Réglages du catalogue',   adminOnly: true },
  { to: '/admin/import-profils',      icon: SlidersHorizontal, label: "Profils d'import",        module: 'catalogage' },
  { to: '/admin/acquisitions',        icon: SlidersHorizontal, label: 'Acquisitions',            adminOnly: true },
  { to: '/admin/documents-gestion',   icon: SlidersHorizontal, label: 'Documents de gestion',    module: 'parametres' },
  { to: '/admin/regroupement-oeuvres', icon: Layers,           label: 'Regroupement par œuvre',  module: 'catalogage' },
  { to: '/admin/controle-integrite',  icon: ShieldCheck,       label: 'Contrôle d\'intégrité',   module: 'catalogage' },
  { to: '/admin/synonymes',           icon: Shuffle,           label: 'Synonymes recherche',     module: 'catalogage' },
  { to: '/admin/rameau',              icon: Library,           label: 'Référentiel Rameau',      module: 'catalogage' },
  { to: '/admin/ead',                 icon: Archive,           label: 'Fonds patrimoniaux (EAD)', module: 'catalogage' },
  { to: '/admin/index-matieres',      icon: ListOrdered,       label: 'Index des matières',      module: 'catalogage' },
  { to: '/admin/utilisateurs',        icon: Users,             label: 'Utilisateurs',            adminOnly: true },
  { to: '/admin/habilitations',       icon: ShieldCheck,       label: 'Habilitations',           adminOnly: true },
  { to: '/admin/annuaire',            icon: KeyRound,          label: 'Annuaire LDAP / AD',      adminOnly: true },
  { to: '/admin/abonnements',         icon: CreditCard,        label: 'Types d\'abonnement',    module: 'usagers' },
  { to: '/admin/preinscriptions',     icon: UserPlus,          label: 'Demandes d\'inscription', module: 'usagers' },
  { to: '/admin/reinscriptions',      icon: CalendarClock,     label: 'Réinscriptions',          module: 'usagers' },
  { to: '/admin/fusion-usagers',      icon: GitMerge,          label: 'Fusion de comptes',       adminOnly: true },
  { to: '/admin/reseau',              icon: Network,           label: 'Fonctionnement du réseau', adminOnly: true },
  { to: '/admin/sites',               icon: Building2,         label: 'Sites / Bibliothèques',  adminOnly: true },
  { to: '/admin/parametres',          icon: Settings,          label: 'Paramètres généraux',     module: 'parametres' },
  { to: '/admin/catalog-sources',     icon: Globe,             label: 'Sources Z39.50 / SRU',   module: 'catalogage' },
  { to: '/admin/oai-sources',         icon: Globe,             label: 'Sources OAI moissonnées', module: 'catalogage' },
  { to: '/admin/liens-casses',        icon: Globe,             label: 'Liens cassés (DAM)',      module: 'catalogage' },
  { to: '/admin/dam-contrats',        icon: KeyRound,          label: 'Droits d\'accès DAM',      module: 'catalogage' },
  { to: '/admin/localisations',       icon: MapPin,            label: 'Localisations',           module: 'catalogage' },
  { to: '/admin/cotes',               icon: Tag,               label: 'Cotes validées',          module: 'catalogage' },
  { to: '/admin/rfid',                icon: Cpu,               label: 'RFID',                    module: 'rfid' },
  { to: '/admin/sip2',                icon: Server,            label: 'SIP2 : Automates',       adminOnly: true },
  { to: '/admin/site-public',         icon: Monitor,           label: 'Site public',             module: 'site_public' },
  { to: '/admin/personnalisation',    icon: Palette,           label: 'Personnalisation',        module: 'site_public' },
  { to: '/admin/portail/reglages',    icon: Settings,          label: 'Réglages du portail',     module: 'site_public' },
  { to: '/admin/portail/agenda',      icon: CalendarClock,     label: 'Agenda du portail',       module: 'action_culturelle' },
  { to: '/admin/pilotage-fonds',      icon: BarChart3,         label: 'Pilotage du fonds',       module: 'catalogage' },
  { to: '/admin/expositions',         icon: Sparkles,          label: 'Expositions virtuelles',  module: 'catalogage' },
  { to: '/admin/contributions',       icon: MessageSquare,     label: 'Contributions lecteurs',  module: 'catalogage' },
  { to: '/admin/rapports',            icon: FileText,          label: 'Rapports mensuels',       module: 'parametres' },
  { to: '/admin/rapports-programmes', icon: CalendarClock,     label: 'Rapports programmés',     module: 'parametres' },
  { to: '/admin/carto-stats',         icon: MapIcon,           label: 'Cartographie stats',      module: 'parametres' },
  { to: '/admin/comptage-entrees',    icon: Users,             label: 'Comptage des entrées',    module: 'parametres' },
  { to: '/admin/horaires',            icon: Clock,             label: 'Horaires d\'ouverture',  module: 'site_public' },
  { to: '/admin/blocs-cms',           icon: FileText,          label: 'Pages & menu',            module: 'site_public' },
  { to: '/admin/veille',              icon: Newspaper,         label: 'Veille (actualités)',     module: 'site_public' },
  { to: '/admin/rss-externes',        icon: Newspaper,         label: 'Flux RSS externes',       module: 'site_public' },
  { to: '/admin/notice-fields',       icon: FileText,          label: 'Affichage notices',       module: 'site_public' },
  { to: '/admin/notifications',       icon: Bell,              label: 'Notifications',           module: 'parametres' },
  { to: '/admin/regles-circulation',  icon: ArrowRightLeft,    label: 'Règles de circulation',   module: 'circulation' },
  { to: '/admin/rules',               icon: Zap,               label: 'Automatismes',            module: 'parametres' },
  { to: '/admin/webhooks',            icon: Webhook,           label: 'Webhooks',                module: 'parametres' },
  { to: '/admin/types-doc',           icon: Tag,               label: 'Types de document',       module: 'catalogage' },
  { to: '/admin/zones-locales-exemplaire', icon: Tag,          label: 'Zones locales exemplaire', module: 'catalogage' },
  { to: '/admin/thesaurus',           icon: Tag,               label: 'Thésaurus',               module: 'catalogage' },
  { to: '/admin/api-keys',            icon: KeyRound,          label: 'Clés API',                adminOnly: true },
  { to: '/admin/sso-cas',             icon: KeyRound,          label: 'SSO ressources num.',     adminOnly: true },
  { to: '/admin/materiel',            icon: Package,           label: 'Catégories matériel',     module: 'materiel' },
  { to: '/admin/supervision-securite', icon: ShieldAlert,      label: 'Supervision sécurité',    adminOnly: true },
  { to: '/admin/diagnostic',          icon: Activity,          label: 'Diagnostic',              adminOnly: true },
  { to: '/admin/exploitation',        icon: Server,            label: 'Exploitation',            adminOnly: true },
  { to: '/admin/preprod',             icon: Server,            label: 'Préproduction',           adminOnly: true },
  { to: '/admin/reprise',             icon: GitMerge,          label: 'Reprise et fusion de bases', adminOnly: true },
  { to: '/admin/menu',                icon: Menu,              label: 'Menu navigation',         adminOnly: true },
  { to: '/admin/sru',                 icon: Globe,             label: 'Serveur SRU',             adminOnly: true },
  { to: '/convertisseur',             icon: RefreshCw,         label: 'Convertisseur MARC',      module: 'catalogage' },
]

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  const { pathname } = useLocation()
  const { isAdminGeneral, hasModuleAdmin } = useAuth()
  return (
    <div className="flex h-full">
      <aside className="w-52 bg-white border-r border-gray-100 flex flex-col pt-4">
        <Link to="/" className="flex items-center gap-2 px-4 py-2 text-sm text-gray-400 hover:text-gray-700 mb-2">
          <ChevronLeft size={14} /> Retour
        </Link>
        <div className="px-4 pb-3 border-b border-gray-100">
          <span className="text-xs font-semibold text-gray-400 uppercase tracking-wide">Administration</span>
        </div>
        <nav className="p-3 space-y-1">
          {ADMIN_NAV.filter(item => {
            if (item.adminOnly) return isAdminGeneral
            if (item.module) return isAdminGeneral || hasModuleAdmin(item.module)
            return true
          }).map(({ to, icon: Icon, label }) => (
            <Link key={to} to={to}
              className={clsx('flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors',
                pathname.startsWith(to) ? 'bg-primary/10 text-primary' : 'text-gray-500 hover:text-gray-800 hover:bg-gray-50')}>
              <Icon size={15} />
              {label}
            </Link>
          ))}
        </nav>
        <div className="mt-auto px-4 py-4 border-t border-gray-100">
          <a href="/" target="_blank" rel="noopener noreferrer"
            className="flex items-center gap-2 text-xs text-gray-400 hover:text-primary px-3 py-2 rounded-lg hover:bg-primary/5 transition-colors">
            <ExternalLink size={12} /> Voir le site public
          </a>
        </div>
      </aside>
      <div className="flex-1 overflow-auto">{children}</div>
    </div>
  )
}
