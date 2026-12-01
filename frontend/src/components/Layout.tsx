import { Link, useLocation, useNavigate } from 'react-router-dom'
import {
  BookOpen, Search, Library, Shield, Upload, RefreshCw, LogOut,
  ChevronDown, ChevronRight, Users, HelpCircle, LayoutDashboard, Wrench,
  MapPin, Newspaper, Coins, UserCheck, ShoppingBasket,
  ArrowUpRight, ArrowDownLeft, ArrowRightLeft, BookMarked, CalendarClock, Package,
  UserPlus, BookCopy, ScrollText, Barcode, Cpu, ExternalLink, ClipboardList, BarChart3, GraduationCap,
  IdCard, Link as LinkIcon, Globe, Monitor, FileText, Calendar, Mail, Phone, Home,
  Settings, Database, Laptop, Wifi, Map, Coffee, Star, Folder, Bus, Download, Tag,
  Zap, PanelLeftClose, PanelLeft, ChevronLeft, Trash2, Layers, Palette,
  Building2, CreditCard, KeyRound, Activity, SlidersHorizontal, Server, Menu as MenuIcon, Bell,
  Blocks, History, ShieldCheck, Network, Lightbulb,
} from 'lucide-react'
import { clsx } from 'clsx'
import { useState, useEffect, useCallback } from 'react'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { useAuth } from '../contexts/AuthContext'
import { useSite } from '../contexts/SiteContext'
import { usePwaInstall } from '../hooks/usePwaInstall'
import CommandPalette, { openCommandPalette } from './CommandPalette'
import { calculerMenuActif } from '../lib/menu_actif'
import { useColonnesReglablesPartout } from '../hooks/useColonnesReglablesPartout'

const CUSTOM_ICON_MAP: Record<string, any> = {
  Link: LinkIcon, ExternalLink, Globe, Monitor, Users, BookOpen,
  FileText, Calendar, Mail, Phone, Home, Settings, Database,
  Shield, Laptop, Wifi, Map, Coffee, Star, Folder,
  BookCopy, Search, Library, UserPlus, Coins, UserCheck,
  ShoppingBasket, ArrowUpRight, ArrowDownLeft, ArrowRightLeft, BookMarked,
  CalendarClock, Package, Newspaper, ScrollText, Barcode, Cpu,
  ClipboardList, BarChart3, Upload, HelpCircle, Wrench,
  LayoutDashboard, RefreshCw, Bus, Download, Tag,
}

interface MenuConfig {
  visibility: Record<string, boolean>
  custom_items: Array<{
    id: number; item_key: string; custom_label: string; custom_url: string;
    custom_icon: string; custom_target: string; parent_group: string; position: number
  }>
}

// `module` rattache une entrée à un module optionnel : elle n'apparaît que si le
// module est actif. À ne pas confondre avec `key`, qui sert au masquage
// volontaire par l'établissement depuis Administration puis Menu navigation.
// Voir docs/MODULES.md et api/services/modules.py.
export interface NavItem { to: string; label: string; icon: any; key?: string; module?: string; _external?: boolean; _target?: string; adminOnly?: boolean }
export interface NavGroup { label: string; icon: any; items: NavItem[]; basePaths?: string[]; groupKey?: string; module?: string; adminOnly?: boolean }

export const GROUPS: NavGroup[] = [
  {
    label: 'Usagers', icon: Users, groupKey: 'usagers',
    basePaths: ['/usagers', '/amendes', '/mailing'],
    items: [
      { to: '/usagers',        icon: Search,    label: 'Recherche',    key: 'usagers.recherche' },
      { to: '/mailing',        icon: Mail,      label: 'Mailing',      key: 'usagers.mailing' },
      { to: '/usagers/nouveau', icon: UserPlus, label: 'Inscription',  key: 'usagers.inscription' },
      { to: '/amendes',        icon: Coins,     label: 'Amendes',      key: 'usagers.amendes' },
    ],
  },
  {
    label: 'Catalogue', icon: BookOpen, groupKey: 'catalogue',
    basePaths: ['/notices', '/autorites', '/paniers', '/import', '/depots', '/exemplaires', '/recolement', '/exports', '/admin/thesaurus', '/admin/fonds', '/recherche-avancee', '/historique-catalogue'],
    items: [
      { to: '/notices',     icon: BookCopy,        label: 'Catalogage',     key: 'catalogue.catalogage' },
      { to: '/autorites',   icon: UserCheck,       label: 'Autorités',      key: 'catalogue.autorites' },
      { to: '/paniers',     icon: ShoppingBasket,  label: 'Paniers',        key: 'catalogue.paniers' },
      { to: '/exemplaires', icon: Barcode,         label: 'Exemplaires',    key: 'catalogue.exemplaires' },
      { to: '/ressources-electroniques', icon: Library, label: 'Ressources électroniques',
        key: 'catalogue.ressources-electroniques', module: 'ressources_electroniques' },
      { to: '/index-central', icon: Database, label: 'Index central',
        key: 'catalogue.index-central', module: 'index_central' },
      { to: '/usages-electroniques', icon: BarChart3, label: 'Usages électroniques',
        key: 'catalogue.usages-electroniques', module: 'enseignement_superieur' },
      { to: '/catalogue-collectif', icon: Library, label: 'Catalogue collectif',
        key: 'catalogue.catalogue-collectif', module: 'enseignement_superieur' },
      { to: '/circuits-universitaires', icon: GraduationCap, label: 'Circuits universitaires',
        key: 'catalogue.circuits-universitaires', module: 'enseignement_superieur' },
      { to: '/recherche-avancee', icon: Search,  label: 'Recherche avancée', key: 'catalogue.recherche-avancee' },
      { to: '/historique-catalogue', icon: History, label: 'Historique du catalogue', key: 'catalogue.historique' },
      { to: '/recolement',  icon: ClipboardList,   label: 'Récolement',     key: 'catalogue.recolement' },
      { to: '/import',      icon: Upload,          label: 'Import notices', key: 'catalogue.import' },
      { to: '/depots',      icon: Package,         label: 'Dépôts extérieurs', key: 'catalogue.depots' },
      { to: '/exports',     icon: Download,        label: 'Exports',        key: 'catalogue.exports' },
      { to: '/admin/thesaurus', icon: Tag,          label: 'Thésaurus',      key: 'catalogue.thesaurus' },
      { to: '/admin/fonds',     icon: Layers,       label: 'Fonds',          key: 'catalogue.fonds' },
    ],
  },
  {
    label: 'Circulation', icon: Library, groupKey: 'circulation',
    basePaths: ['/pret', '/retour', '/transits', '/circulation-outils', '/reservations', '/rfid', '/bibliobus', '/recherche-prets', '/recherche-reservations'],
    items: [
      { to: '/pret',                       icon: ArrowUpRight,  label: 'Prêt',                   key: 'circulation.pret' },
      { to: '/retour',                     icon: ArrowDownLeft, label: 'Retour',                 key: 'circulation.retour' },
      { to: '/transits',                   icon: ArrowRightLeft, label: 'Transits',               key: 'circulation.transits' },
      { to: '/recherche-prets',            icon: Search,        label: 'Recherche prêts',        key: 'circulation.recherche-prets' },
      { to: '/circulation-outils',         icon: Wrench,        label: 'Outils du guichet',      key: 'circulation.outils' },
      { to: '/reservations',               icon: CalendarClock, label: 'Réservations',           key: 'circulation.reservations' },
      { to: '/recherche-reservations',     icon: CalendarClock, label: 'Recherche réservations', key: 'circulation.recherche-reservations' },
      { to: '/peb',                        icon: ArrowRightLeft, label: 'Prêt entre bibliothèques', key: 'circulation.peb' },
      { to: '/rfid',                       icon: Cpu,           label: 'Platine RFID',           key: 'circulation.rfid' },
      { to: '/bibliobus',                  icon: Bus,           label: 'Bibliobus',              key: 'circulation.bibliobus' },
    ],
  },
  {
    label: 'Matériel', icon: Package, groupKey: 'materiel',
    basePaths: ['/materiel'],
    items: [
      { to: '/materiel/dashboard',  icon: LayoutDashboard, label: 'Tableau de bord', key: 'materiel.dashboard' },
      { to: '/materiel',            icon: Package,         label: 'Inventaire',      key: 'materiel.inventaire' },
      { to: '/materiel/calendrier', icon: CalendarClock,   label: 'Réservations',    key: 'materiel.reservations' },
    ],
  },
  {
    label: 'Désherbage', icon: Trash2, groupKey: 'desherbage',
    basePaths: ['/desherbage'],
    items: [
      { to: '/desherbage', icon: Trash2, label: 'Analyse', key: 'desherbage.analyse' },
    ],
  },
  {
    label: 'Périodiques', icon: Newspaper, groupKey: 'periodiques',
    basePaths: ['/periodiques'],
    items: [
      { to: '/periodiques',         icon: ScrollText,  label: 'Bulletinage',  key: 'periodiques.bulletinage' },
      { to: '/periodiques/nouveau', icon: BookMarked,  label: 'Abonnements', key: 'periodiques.abonnements' },
    ],
  },
  {
    label: 'Planning RH', icon: CalendarClock, groupKey: 'planning',
    basePaths: ['/planning'],
    items: [
      { to: '/planning', icon: CalendarClock, label: 'Planning', key: 'planning.planning' },
    ],
  },
  {
    label: 'Action culturelle', icon: CalendarClock, groupKey: 'action-culturelle',
    basePaths: ['/action-culturelle'],
    items: [
      { to: '/action-culturelle', icon: CalendarClock, label: 'Événements', key: 'action-culturelle.evenements' },
    ],
  },
  {
    label: 'Support', icon: HelpCircle, groupKey: 'support',
    basePaths: ['/support', '/avis-moderation', '/evolutions', '/feuille-de-route', '/versions', '/formation'],
    items: [
      { to: '/support', icon: HelpCircle, label: 'Tickets et assistance', key: 'support.tickets' },
      { to: '/evolutions', icon: Lightbulb, label: 'Évolutions du produit', key: 'support.evolutions' },
      { to: '/feuille-de-route', icon: Lightbulb, label: 'Feuille de route', key: 'support.feuille-de-route' },
      { to: '/versions', icon: Lightbulb, label: 'Versions du produit', key: 'support.versions' },
      { to: '/formation', icon: GraduationCap, label: 'Formation', key: 'support.formation' },
      { to: '/avis-moderation', icon: Star, label: 'Avis usagers', key: 'support.avis' },
    ],
  },
  {
    label: 'Acquisitions', icon: ShoppingBasket, groupKey: 'acquisitions',
    basePaths: ['/acquisitions'],
    items: [
      { to: '/acquisitions',              icon: ShoppingBasket, label: 'Commandes',          key: 'acquisitions.commandes' },
      { to: '/acquisitions/suivi',        icon: BookOpen,       label: 'Suivi et relances',  key: 'acquisitions.suivi' },
      { to: '/acquisitions/suggestions',  icon: BookOpen,       label: 'Suggestions',        key: 'acquisitions.suggestions' },
      { to: '/acquisitions/fournisseurs', icon: UserCheck,      label: 'Fournisseurs',       key: 'acquisitions.fournisseurs' },
      { to: '/acquisitions/factures',     icon: Coins,          label: 'Factures',            key: 'acquisitions.factures' },
      { to: '/acquisitions/politique-documentaire', icon: BarChart3, label: 'Pol. documentaire', key: 'acquisitions.poldoc' },
    ],
  },
  {
    label: 'Évaluation', icon: BarChart3, groupKey: 'evaluation',
    basePaths: ['/rapport-sll', '/stats', '/rapport-mensuel', '/analyse', '/frequentation', '/admin/pilotage-fonds', '/admin/rapports', '/admin/comptage-entrees'],
    items: [
      { to: '/stats',                 icon: BarChart3,     label: 'Stats à la demande',    key: 'evaluation.stats' },
      { to: '/stats/historique',      icon: BarChart3,     label: 'Historique du réseau',  key: 'evaluation.historique' },
      { to: '/rapport-mensuel',       icon: CalendarClock, label: 'Tableau de bord mensuel', key: 'evaluation.rapport-mensuel' },
      { to: '/admin/rapports',        icon: FileText,      label: 'Rapport mensuel (PDF)', key: 'evaluation.rapports-pdf' },
      { to: '/admin/comptage-entrees', icon: Users,        label: 'Comptage des entrées',  key: 'evaluation.comptage-entrees' },
      { to: '/rapport-sll',           icon: BarChart3,     label: 'Rapport SLL',           key: 'evaluation.rapport-sll', adminOnly: true },
      { to: '/analyse',               icon: BarChart3,     label: 'Analyse croisée',       key: 'evaluation.analyse' },
      { to: '/frequentation',         icon: BarChart3,     label: 'Fréquentation site',    key: 'evaluation.frequentation', adminOnly: true },
      { to: '/admin/pilotage-fonds',  icon: BarChart3,     label: 'Pilotage du fonds',     key: 'evaluation.pilotage-fonds' },
    ],
  },
  {
    label: 'Site public', icon: ExternalLink, groupKey: 'site-public',
    basePaths: ['/pages', '/admin/site-public', '/admin/personnalisation', '/admin/horaires', '/admin/notice-fields', '/admin/portail'],
    items: [
      { to: '/pages',                    icon: BookOpen,        label: 'Pages',                key: 'site-public.pages' },
      { to: '/admin/portail/articles',   icon: BookOpen,        label: 'Articles',             key: 'site-public.articles' },
      { to: '/admin/portail/agenda',     icon: CalendarClock,   label: 'Agenda',               key: 'site-public.agenda' },
      { to: '/admin/portail/reglages',   icon: Palette,         label: 'Réglages du portail',  key: 'site-public.reglages' },
      { to: '/admin/horaires',           icon: CalendarClock,   label: 'Horaires',             key: 'site-public.horaires' },
      { to: '/admin/notice-fields',      icon: BookOpen,        label: 'Affichage notices',    key: 'site-public.notice-fields' },
      { to: '/admin/personnalisation',   icon: Palette,         label: 'Personnalisation',     key: 'site-public.personnalisation' },
      { to: '/admin/pnb',                icon: ExternalLink,    label: 'Prêt numérique (PNB)', key: 'site-public.pnb' },
      { to: '/admin/site-public',        icon: ExternalLink,    label: 'Configuration',        key: 'site-public.configuration' },
    ],
  },
  {
    label: 'Postes Internet', icon: Monitor, groupKey: 'kiosk',
    basePaths: ['/kiosk'],
    adminOnly: true,
    items: [
      { to: '/kiosk', icon: Monitor, label: 'Gestion EPN', key: 'kiosk.gestion' },
    ],
  },
  {
    label: 'Documentation', icon: HelpCircle, groupKey: 'documentation',
    basePaths: ['/doc'],
    items: [
      { to: '/doc/fonctionnel', icon: BookOpen,  label: 'Fonctionnel', key: 'documentation.fonctionnel' },
      { to: '/doc/technique',   icon: Wrench,    label: 'Technique',   key: 'documentation.technique' },
      { to: '/doc/licence',     icon: Shield,    label: 'Licence',     key: 'documentation.licence' },
    ],
  },
  {
    label: 'Administration', icon: Shield, groupKey: 'administration', adminOnly: true,
    basePaths: ['/admin'],
    items: [
      { to: '/admin/utilisateurs',       icon: Users,              label: 'Utilisateurs',            key: 'admin.utilisateurs' },
      { to: '/admin/habilitations',      icon: ShieldCheck,        label: 'Habilitations',           key: 'admin.habilitations' },
      { to: '/admin/reseau',             icon: Network,            label: 'Fonctionnement du réseau', key: 'admin.reseau', adminOnly: true },
      { to: '/admin/sites',              icon: Building2,          label: 'Sites / Bibliothèques',   key: 'admin.sites' },
      { to: '/admin/parametres',         icon: Settings,           label: 'Paramètres généraux',     key: 'admin.parametres' },
      { to: '/admin/reprise',            icon: Database,           label: 'Reprise et fusion de bases', key: 'admin.reprise' },
      { to: '/admin/abonnements',        icon: CreditCard,         label: "Types d'abonnement",      key: 'admin.abonnements' },
      { to: '/admin/regles-circulation', icon: ArrowRightLeft,     label: 'Règles de circulation',   key: 'admin.regles-circulation' },
      { to: '/admin/notifications',      icon: Bell,               label: 'Notifications',           key: 'admin.notifications' },
      { to: '/admin/fiche-lecteur',      icon: IdCard,             label: 'Fiche lecteur',           key: 'admin.fiche-lecteur' },
      { to: '/admin/types-doc',          icon: Tag,                label: 'Types de document',       key: 'admin.types-doc' },
      { to: '/admin/zones-locales-exemplaire', icon: Tag,         label: 'Zones locales exemplaire', key: 'admin.zones-locales-exemplaire' },
      { to: '/admin/localisations',      icon: MapPin,             label: 'Localisations',           key: 'admin.localisations' },
      { to: '/admin/cotes',              icon: Tag,                label: 'Cotes validées',          key: 'admin.cotes' },
      { to: '/admin/facettes',           icon: SlidersHorizontal,  label: 'Facettes recherche',      key: 'admin.facettes' },
      { to: '/admin/regroupement-oeuvres', icon: Layers,          label: 'Regroupement par œuvre',  key: 'admin.regroupement-oeuvres' },
      { to: '/admin/catalog-sources',    icon: Globe,              label: 'Sources Z39.50 / SRU',    key: 'admin.catalog-sources' },
      { to: '/admin/sru',                icon: Globe,              label: 'Serveur SRU',             key: 'admin.sru' },
      { to: '/admin/rfid',               icon: Cpu,                label: 'RFID : configuration',    key: 'admin.rfid' },
      { to: '/admin/sip2',               icon: Server,             label: 'SIP2 : Automates',        key: 'admin.sip2' },
      { to: '/admin/materiel',           icon: Package,            label: 'Catégories matériel',     key: 'admin.materiel' },
      { to: '/admin/blocs-cms',          icon: FileText,           label: 'Pages & menu (CMS)',      key: 'admin.blocs-cms' },
      { to: '/admin/menu',               icon: MenuIcon,           label: 'Menu navigation',         key: 'admin.menu' },
      { to: '/admin/modules',            icon: Blocks,             label: 'Modules optionnels',      key: 'admin.modules' },
      { to: '/admin/api-keys',           icon: KeyRound,           label: 'Clés API',                key: 'admin.api-keys' },
      { to: '/admin/exploitation',       icon: Server,             label: 'Exploitation',            key: 'admin.exploitation', adminOnly: true },
      { to: '/admin/diagnostic',         icon: Activity,           label: 'Diagnostic système',      key: 'admin.diagnostic' },
    ],
  },
]

export const STANDALONE_BASE: NavItem[] = [
  { to: '/dashboard', icon: LayoutDashboard, label: 'Tableau de bord', key: 'dashboard' },
  { to: '/admin/grilles', icon: Shield, label: 'Administration', key: 'admin' },
]


function NavGroupItem({ group, actif, toActif }: { group: NavGroup; actif: boolean; toActif: string | null }) {
  const isActive = actif
  const [open, setOpen] = useState(isActive)
  const Icon = group.icon

  // Le menu déplie le groupe que l'URL désigne. Sans cela, l'entrée allumée
  // reste cachée dans un groupe replié dès que la navigation change de groupe,
  // le composant restant monté d'une page à l'autre. Le repli manuel tient
  // toujours : l'effet ne joue qu'au passage d'un groupe à l'état actif.
  useEffect(() => { if (actif) setOpen(true) }, [actif])

  return (
    <div>
      <button
        onClick={() => setOpen(o => !o)}
        className={clsx(
          'w-full flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors',
          isActive ? 'text-white bg-white/10' : 'text-white/60 hover:text-white hover:bg-white/10'
        )}
      >
        <Icon size={16} className="shrink-0" />
        <span className="flex-1 text-left">{group.label}</span>
        {open ? <ChevronDown size={13} className="opacity-50" /> : <ChevronRight size={13} className="opacity-50" />}
      </button>

      {open && (
        <div className="ml-4 mt-0.5 space-y-0.5 border-l border-white/10 pl-3">
          {group.items.map((item) => {
            const { to, icon: IIcon, label, _external, _target } = item
            if (_external) {
              return (
                <a key={to} href={to} target={_target || '_blank'} rel="noopener noreferrer"
                  className="flex items-center gap-2.5 px-2 py-1.5 rounded-lg text-xs font-medium transition-colors text-white/50 hover:text-white hover:bg-white/10"
                >
                  <IIcon size={13} className="shrink-0" />
                  {label}
                  <ExternalLink size={10} className="opacity-40 ml-auto" />
                </a>
              )
            }
            const baseTo = to.split('?')[0]
            const active = toActif === baseTo
            return (
              <Link key={to} to={to}
                className={clsx(
                  'flex items-center gap-2.5 px-2 py-1.5 rounded-lg text-xs font-medium transition-colors',
                  active ? 'text-white bg-primary' : 'text-white/50 hover:text-white hover:bg-white/10'
                )}
              >
                <IIcon size={13} className="shrink-0" />
                {label}
              </Link>
            )
          })}
        </div>
      )}
    </div>
  )
}

function useMenuConfig(): MenuConfig | null {
  const [config, setConfig] = useState<MenuConfig | null>(null)
  const { token } = useAuth()
  useEffect(() => {
    if (!token) return
    axios.get('/api/menu-config').then(r => setConfig(r.data)).catch(() => {})
  }, [token])
  return config
}

/** État effectif des modules optionnels, prérequis compris.
 *
 *  Tant que la réponse n'est pas là, on renvoie null et le menu se comporte
 *  comme si aucun module n'était actif : mieux vaut une entrée qui apparaît une
 *  demi-seconde plus tard qu'une entrée qui s'affiche puis disparaît. */
function useModulesActifs(): Record<string, boolean> | null {
  const { token } = useAuth()
  // react-query et non un useEffect : l'écran d'activation invalide la clé
  // « modules-actifs », le menu se met donc à jour sans recharger la page.
  const { data } = useQuery<Record<string, boolean>>({
    queryKey: ['modules-actifs'],
    queryFn: () => axios.get('/api/modules/actifs').then(r => r.data),
    enabled: Boolean(token),
    staleTime: 5 * 60 * 1000,
  })
  return data ?? null
}

function applyMenuConfig(
  menuConfig: MenuConfig | null,
  standaloneItems: NavItem[],
  isAdmin: boolean,
  modules: Record<string, boolean> | null,
) {
  const isVisible = (key?: string) => {
    if (!key || !menuConfig) return true
    return menuConfig.visibility[key] !== false
  }

  // Une entrée rattachée à un module n'apparaît que si ce module est actif.
  // Les routes correspondantes répondent 404 quand il est éteint : afficher
  // l'entrée quand même produirait un écran mort.
  const moduleOuvert = (cle?: string) => !cle || Boolean(modules?.[cle])

  const affichable = (item: NavItem) =>
    isVisible(item.key) && moduleOuvert(item.module) && (!item.adminOnly || isAdmin)

  // Filter standalone items
  const standalone = standaloneItems.filter(affichable)

  // Filter groups and their items, inject custom items
  const groups = GROUPS
    .filter(g => isVisible(`group.${g.groupKey}`) && moduleOuvert(g.module) && (!g.adminOnly || isAdmin))
    .map(g => {
      const filteredItems = g.items.filter(affichable)
      // Inject custom items for this group
      const customForGroup = (menuConfig?.custom_items ?? [])
        .filter(c => c.parent_group === g.groupKey)
        .sort((a, b) => a.position - b.position)
        .map(c => ({
          to: c.custom_url,
          label: c.custom_label,
          icon: CUSTOM_ICON_MAP[c.custom_icon] || LinkIcon,
          key: c.item_key,
          _external: true,
          _target: c.custom_target,
        }))
      return { ...g, items: [...filteredItems, ...customForGroup] }
    })
    .filter(g => g.items.length > 0)

  return { standalone, groups }
}

// ── Mode Accueil (zéro formation) ─────────────────────────────────────────────

const ACCUEIL_ITEMS = [
  { to: '/notices', icon: Search, label: 'Catalogue', desc: 'Rechercher un document', color: 'from-blue-500 to-blue-600' },
  { to: '/pret', icon: ArrowUpRight, label: 'Prêt', desc: 'Enregistrer un prêt', color: 'from-green-500 to-green-600' },
  { to: '/retour', icon: ArrowDownLeft, label: 'Retour', desc: 'Enregistrer un retour', color: 'from-amber-500 to-amber-600' },
  { to: '/reservations', icon: BookMarked, label: 'Réservations', desc: 'Gérer les réservations', color: 'from-purple-500 to-purple-600' },
]

function AccueilScreen({ onExit, siteNom, userName }: { onExit: () => void; siteNom: string; userName: string }) {
  const navigate = useNavigate()
  return (
    <div className="fixed inset-0 z-[100] bg-gray-900 flex flex-col">
      {/* Header */}
      <div className="flex items-center justify-between px-8 py-4 bg-gray-900 border-b border-white/10">
        <div>
          <span className="text-white font-bold text-xl tracking-tight">QuadriSIGB</span>
          {siteNom && <span className="text-white/40 text-sm ml-3"> : {siteNom}</span>}
        </div>
        <div className="flex items-center gap-4">
          <span className="text-white/40 text-sm">{userName}</span>
          <button onClick={onExit}
            className="flex items-center gap-2 px-3 py-1.5 rounded-lg text-xs font-medium text-white/50 hover:text-white hover:bg-white/10 border border-white/10 transition-colors">
            Mode complet <span className="text-white/30 ml-1">F2</span>
          </button>
        </div>
      </div>

      {/* Gros boutons */}
      <div className="flex-1 flex items-center justify-center p-8">
        <div className="grid grid-cols-2 gap-6 max-w-2xl w-full">
          {ACCUEIL_ITEMS.map(({ to, icon: Icon, label, desc, color }) => (
            <button key={to} onClick={() => { onExit(); navigate(to) }}
              className={`bg-gradient-to-br ${color} rounded-2xl p-8 text-left text-white shadow-lg hover:scale-[1.02] hover:shadow-xl transition-all duration-200 group`}>
              <Icon size={40} className="mb-4 opacity-80 group-hover:opacity-100 transition-opacity" />
              <div className="text-2xl font-bold mb-1">{label}</div>
              <div className="text-white/70 text-sm">{desc}</div>
            </button>
          ))}
        </div>
      </div>

      {/* Footer */}
      <div className="px-8 py-3 border-t border-white/10 text-center">
        <span className="text-white/20 text-xs">Appuyez sur <kbd className="bg-white/10 px-1.5 py-0.5 rounded text-white/40 font-mono">F2</kbd> pour basculer vers le mode complet &middot; <kbd className="bg-white/10 px-1.5 py-0.5 rounded text-white/40 font-mono">Ctrl+K</kbd> pour rechercher une action</span>
      </div>
    </div>
  )
}


export default function Layout({ children }: { children: React.ReactNode }) {
  const { pathname } = useLocation()
  useColonnesReglablesPartout()
  const { user, logout, isAdminGeneral, isDemo, hasModuleAdmin } = useAuth()
  const { sitesAgent: sites, siteActif, setSiteActif } = useSite()
  const [siteMenuOpen, setSiteMenuOpen] = useState(false)
  const [userMenuOpen, setUserMenuOpen] = useState(false)
  const [accueil, setAccueil] = useState(false)
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem('sidebar-collapsed') === '1')
  const menuConfig = useMenuConfig()
  const modulesActifs = useModulesActifs()
  const { canInstall, promptInstall } = usePwaInstall()

  const toggleCollapsed = useCallback((v?: boolean) => {
    setCollapsed(c => { const next = v ?? !c; localStorage.setItem('sidebar-collapsed', next ? '1' : '0'); return next })
  }, [])

  // F2 toggle
  const handleKeyDown = useCallback((e: KeyboardEvent) => {
    if (e.key === 'F2') { e.preventDefault(); setAccueil(a => !a) }
  }, [])
  useEffect(() => {
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [handleKeyDown])

  // Show "Administration" only if admin_general or has at least one module permission
  const hasAnyModulePerm = isAdminGeneral || [
    'catalogage', 'circulation', 'usagers', 'periodiques', 'rfid',
    'parametres', 'planning', 'action_culturelle', 'materiel', 'site_public', 'portail_redaction', 'portail_validation', 'acquisitions',
  ].some(m => hasModuleAdmin(m))
  const standaloneItems = STANDALONE_BASE.filter(item => item.key !== 'admin' || hasAnyModulePerm)

  const { standalone: filteredStandalone, groups: filteredGroups } = applyMenuConfig(menuConfig, standaloneItems, isAdminGeneral, modulesActifs)
  // Une seule entrée du menu s'allume, celle que l'URL désigne le plus précisément.
  const menuActif = calculerMenuActif(pathname, filteredGroups, filteredStandalone)

  return (
    <>
    {accueil && (
      <AccueilScreen
        onExit={() => { setAccueil(false); toggleCollapsed(true) }}
        siteNom={siteActif?.nom ?? ''}
        userName={`${user?.prenom ?? ''} ${user?.nom ?? ''}`.trim()}
      />
    )}
    <div className="flex h-screen bg-surface">
      {isDemo && (
        <div className="fixed top-0 left-0 right-0 z-50 bg-amber-500 text-white text-center py-1 text-xs font-medium tracking-wide">
          MODE DEMONSTRATION : consultation uniquement
        </div>
      )}
      <aside className={clsx(
          'bg-sidebar flex flex-col shrink-0 transition-all duration-200',
          collapsed ? 'w-14' : 'w-56',
          isDemo && 'mt-6'
        )}>
        <div className={clsx("border-b border-white/10 flex items-center", collapsed ? "px-1 py-3 justify-center" : "px-5 py-4")}>
          {collapsed ? (
            <button onClick={() => toggleCollapsed(false)}
              className="w-10 h-10 flex items-center justify-center rounded-xl bg-primary/80 hover:bg-primary text-white transition-colors"
              title="Ouvrir le menu">
              <ChevronRight size={22} />
            </button>
          ) : (
            <div className="flex items-center justify-between w-full">
              <div>
                <span className="text-white font-bold text-lg tracking-tight">QuadriSIGB</span>
                <Link to="/versions" className="text-white/40 hover:text-white/70 text-xs block" title="Versions du produit">v{__APP_VERSION__}</Link>
              </div>
              <button onClick={() => toggleCollapsed(true)}
                className="w-8 h-8 flex items-center justify-center rounded-lg bg-white/10 hover:bg-white/20 text-white/60 hover:text-white transition-colors"
                title="Replier le menu">
                <ChevronLeft size={18} />
              </button>
            </div>
          )}
        </div>

        <nav className={clsx("flex-1 overflow-y-auto", collapsed ? "p-1.5 space-y-1" : "p-3 space-y-0.5")}>
          {collapsed ? (
            <>
              {filteredStandalone.map(({ to, icon: Icon, label }) => (
                <Link key={to} to={to} title={label}
                  className={clsx(
                    'flex items-center justify-center p-2 rounded-lg transition-colors',
                    menuActif.to === to.split('?')[0]
                      ? 'bg-primary text-white'
                      : 'text-white/50 hover:text-white hover:bg-white/10'
                  )}>
                  <Icon size={16} />
                </Link>
              ))}
              <div className="border-t border-white/10 my-1" />
              {filteredGroups.map(g => (
                <Link key={g.label} to={g.items[0]?.to ?? '#'} title={g.label}
                  className={clsx(
                    'flex items-center justify-center p-2 rounded-lg transition-colors',
                    menuActif.group === g
                      ? 'text-white bg-white/10'
                      : 'text-white/50 hover:text-white hover:bg-white/10'
                  )}>
                  <g.icon size={16} />
                </Link>
              ))}
            </>
          ) : (
            <>
              {filteredStandalone.map(({ to, icon: Icon, label }) => (
                <Link key={to} to={to}
                  className={clsx(
                    'flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors',
                    menuActif.to === to.split('?')[0]
                      ? 'bg-primary text-white'
                      : 'text-white/60 hover:text-white hover:bg-white/10'
                  )}>
                  <Icon size={16} />
                  {label}
                </Link>
              ))}
              <div className="pt-2 pb-1">
                <span className="text-white/25 text-xs uppercase tracking-wider px-3">Modules</span>
              </div>
              {filteredGroups.map(g => (
                <NavGroupItem key={g.label} group={g} actif={menuActif.group === g} toActif={menuActif.to} />
              ))}
            </>
          )}
        </nav>

        {!collapsed && <div className="p-3 space-y-1 border-t border-white/10">
          {sites.length > 0 && (
            <div className="relative mb-1">
              <button onClick={() => setSiteMenuOpen(o => !o)}
                className="w-full flex items-center gap-2 px-3 py-2 rounded-lg text-sm text-white/70 hover:text-white hover:bg-white/10 transition-colors">
                <MapPin size={14} className="shrink-0 text-primary/80" />
                <span className="flex-1 text-left truncate text-xs">{siteActif?.nom ?? ''}</span>
                {sites.length > 1 && <ChevronDown size={11} className="opacity-50" />}
              </button>
              {siteMenuOpen && sites.length > 1 && (
                <div className="absolute bottom-full left-0 right-0 mb-1 bg-white rounded-xl shadow-xl border border-gray-100 overflow-hidden z-50">
                  {sites.map(s => (
                    <button key={s.id} onClick={() => { setSiteActif(s); setSiteMenuOpen(false) }}
                      className={clsx('w-full text-left px-3 py-2.5 text-sm hover:bg-gray-50',
                        siteActif?.id === s.id ? 'font-semibold text-primary' : 'text-gray-700')}>
                      <p className="truncate">{s.nom}</p>
                      {s.ville && <p className="text-xs text-gray-400">{s.ville}</p>}
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}

          {canInstall && (
            <button onClick={promptInstall}
              className="w-full flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors text-primary/80 hover:text-white hover:bg-white/10">
              <Download size={16} />
              <span className="flex-1 text-left">Installer l'appli</span>
            </button>
          )}
          <button onClick={() => setAccueil(true)}
            className="w-full flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors text-white/40 hover:text-white hover:bg-white/10">
            <Zap size={16} />
            <span className="flex-1 text-left">Accueil</span>
            <kbd className="text-[10px] bg-white/10 px-1.5 py-0.5 rounded text-white/30 font-mono">F2</kbd>
          </button>
          <a href="/" target="_blank" rel="noopener noreferrer"
            className="flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors text-white/40 hover:text-white hover:bg-white/10">
            <ExternalLink size={16} />
            Site public
          </a>
          <div className="relative">
            <button onClick={() => setUserMenuOpen(o => !o)}
              className="w-full flex items-center gap-2 px-3 py-2 rounded-lg text-sm text-white/60 hover:text-white hover:bg-white/10 transition-colors">
              <div className="w-6 h-6 rounded-full bg-primary/60 flex items-center justify-center text-xs font-bold text-white shrink-0">
                {user?.prenom?.[0]?.toUpperCase() ?? '?'}
              </div>
              <span className="flex-1 text-left truncate">{user?.prenom} {user?.nom}</span>
              <ChevronDown size={12} />
            </button>
            {userMenuOpen && (
              <div className="absolute bottom-full left-0 right-0 mb-1 bg-white rounded-xl shadow-xl border border-gray-100 overflow-hidden z-50">
                <div className="px-3 py-2 border-b border-gray-100">
                  <p className="text-xs font-medium text-gray-700">{user?.prenom} {user?.nom}</p>
                  <p className="text-xs text-gray-400">{user?.login}</p>
                </div>
                {/* Réglages propres au compte : ils n'ont rien à faire dans
                    l'administration, qui ne concerne que l'établissement. */}
                <Link to="/preferences" onClick={() => setUserMenuOpen(false)}
                  className="w-full flex items-center gap-2 px-3 py-2.5 text-sm text-gray-600 hover:bg-gray-50 border-b border-gray-100">
                  <SlidersHorizontal size={13} />
                  Préférences du compte
                </Link>
                <Link to="/securite-compte" onClick={() => setUserMenuOpen(false)}
                  className="w-full flex items-center gap-2 px-3 py-2.5 text-sm text-gray-600 hover:bg-gray-50 border-b border-gray-100">
                  <ShieldCheck size={13} />
                  Sécurité du compte
                </Link>
                <button onClick={() => { setUserMenuOpen(false); logout() }}
                  className="w-full flex items-center gap-2 px-3 py-2.5 text-sm text-red-600 hover:bg-red-50">
                  <LogOut size={13} />
                  Se déconnecter
                </button>
              </div>
            )}
          </div>
        </div>}
      </aside>
      <div className={clsx('flex-1 flex flex-col overflow-hidden', isDemo && 'mt-6')}>
        <div className="border-b border-gray-100 bg-white px-4 py-2 flex items-center justify-end shrink-0">
          <button
            data-quick-search
            onClick={() => openCommandPalette()}
            className="flex items-center gap-2 px-3 py-1.5 rounded-lg text-xs text-gray-500 bg-gray-50 hover:bg-gray-100 border border-gray-200 transition-colors"
            title="Palette de commandes"
          >
            <Search size={13} className="text-gray-400" />
            <span>Rechercher une page, une action…</span>
            <kbd className="ml-2 font-mono text-[10px] text-gray-500 border border-gray-200 rounded px-1.5 py-0.5 bg-white">Ctrl+K</kbd>
          </button>
        </div>
        <main className="flex-1 overflow-auto">{children}</main>
        <footer className="border-t border-gray-100 bg-white py-2 px-6 text-center text-xs text-gray-400 shrink-0">
          QuadriSIGB : © 2026{' '}
          <a href="https://quadrifoglio.ai" target="_blank" rel="noopener" className="font-semibold text-primary hover:underline">Quadrifoglio.ai</a>
        </footer>
      </div>
    </div>
    <CommandPalette />
    </>
  )
}
