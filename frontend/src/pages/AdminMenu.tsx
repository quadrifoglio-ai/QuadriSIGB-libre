import { useState, useId } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { ChevronDown, ChevronRight, Plus, Trash2, ExternalLink } from 'lucide-react'
import { clsx } from 'clsx'
import { demander } from '../lib/dialogue'

// ── Menu definition ─────────────────────────────────────────────────────────

interface MenuItem { key: string; label: string; path: string }
interface MenuGroup { key: string; label: string; items: MenuItem[] }

const STANDALONE_ITEMS: MenuItem[] = [
  { key: 'dashboard', label: 'Tableau de bord', path: '/dashboard' },
  { key: 'admin', label: 'Administration', path: '/admin' },
]

const MENU_GROUPS: MenuGroup[] = [
  { key: 'usagers', label: 'Usagers', items: [
    { key: 'usagers.recherche', label: 'Recherche', path: '/usagers' },
    { key: 'usagers.inscription', label: 'Inscription', path: '/usagers/nouveau' },
    { key: 'usagers.amendes', label: 'Amendes', path: '/amendes' },
  ]},
  { key: 'catalogue', label: 'Catalogue', items: [
    { key: 'catalogue.catalogage', label: 'Catalogage', path: '/notices' },
    { key: 'catalogue.autorites', label: 'Autorites', path: '/autorites' },
    { key: 'catalogue.paniers', label: 'Paniers', path: '/paniers' },
    { key: 'catalogue.exemplaires', label: 'Exemplaires', path: '/exemplaires' },
    { key: 'catalogue.recolement', label: 'Recolement', path: '/recolement' },
    { key: 'catalogue.import', label: 'Import notices', path: '/import' },
    { key: 'catalogue.depots', label: 'Dépôts extérieurs', path: '/depots' },
  ]},
  { key: 'circulation', label: 'Circulation', items: [
    { key: 'circulation.pret', label: 'Pret', path: '/pret?tab=pret' },
    { key: 'circulation.retour', label: 'Retour', path: '/pret?tab=retour' },
    { key: 'circulation.recherche-prets', label: 'Recherche prets', path: '/recherche-prets' },
    { key: 'circulation.reservations', label: 'Reservations', path: '/reservations' },
    { key: 'circulation.recherche-reservations', label: 'Recherche reservations', path: '/recherche-reservations' },
    { key: 'circulation.rfid', label: 'Platine RFID', path: '/rfid' },
    { key: 'circulation.bibliobus', label: 'Bibliobus', path: '/bibliobus' },
  ]},
  { key: 'materiel', label: 'Materiel', items: [
    { key: 'materiel.dashboard', label: 'Tableau de bord', path: '/materiel/dashboard' },
    { key: 'materiel.inventaire', label: 'Inventaire', path: '/materiel' },
    { key: 'materiel.reservations', label: 'Reservations', path: '/materiel/calendrier' },
  ]},
  { key: 'periodiques', label: 'Periodiques', items: [
    { key: 'periodiques.bulletinage', label: 'Bulletinage', path: '/periodiques' },
    { key: 'periodiques.abonnements', label: 'Abonnements', path: '/periodiques/nouveau' },
  ]},
  { key: 'planning', label: 'Planning RH', items: [
    { key: 'planning.planning', label: 'Planning', path: '/planning' },
  ]},
  { key: 'action-culturelle', label: 'Action culturelle', items: [
    { key: 'action-culturelle.evenements', label: 'Evenements', path: '/action-culturelle' },
  ]},
  { key: 'support', label: 'Support', items: [
    { key: 'support.tickets', label: 'Tickets et assistance', path: '/support' },
    { key: 'support.evolutions', label: 'Évolutions du produit', path: '/evolutions' },
    { key: 'support.formation', label: 'Formation', path: '/formation' },
  ]},
  { key: 'acquisitions', label: 'Acquisitions', items: [
    { key: 'acquisitions.commandes', label: 'Commandes', path: '/acquisitions' },
    { key: 'acquisitions.suggestions', label: 'Suggestions', path: '/acquisitions/suggestions' },
    { key: 'acquisitions.fournisseurs', label: 'Fournisseurs', path: '/acquisitions/fournisseurs' },
    { key: 'acquisitions.factures', label: 'Factures', path: '/acquisitions/factures' },
    { key: 'acquisitions.poldoc', label: 'Pol. documentaire', path: '/acquisitions/politique-documentaire' },
  ]},
  { key: 'evaluation', label: 'Evaluation', items: [
    { key: 'evaluation.stats', label: 'Stats a la demande', path: '/stats' },
    { key: 'evaluation.rapport-mensuel', label: 'Rapport mensuel', path: '/rapport-mensuel' },
    { key: 'evaluation.rapport-sll', label: 'Rapport SLL', path: '/rapport-sll' },
    { key: 'evaluation.analyse', label: 'Analyse croisee', path: '/analyse' },
    { key: 'evaluation.frequentation', label: 'Frequentation site', path: '/frequentation' },
  ]},
  { key: 'site-public', label: 'Site public', items: [
    { key: 'site-public.pages', label: 'Pages', path: '/pages' },
    { key: 'site-public.media', label: "Banque d'images", path: '/admin/media' },
    { key: 'site-public.horaires', label: 'Horaires', path: '/admin/horaires' },
    { key: 'site-public.notice-fields', label: 'Affichage notices', path: '/admin/notice-fields' },
    { key: 'site-public.pnb', label: 'Pret numerique (PNB)', path: '/admin/pnb' },
    { key: 'site-public.configuration', label: 'Configuration', path: '/admin/site-public' },
  ]},
  { key: 'documentation', label: 'Documentation', items: [
    { key: 'documentation.fonctionnel', label: 'Fonctionnel', path: '/doc/fonctionnel' },
    { key: 'documentation.technique', label: 'Technique', path: '/doc/technique' },
    { key: 'documentation.licence', label: 'Licence', path: '/doc/licence' },
  ]},
]

// ── Toggle switch ───────────────────────────────────────────────────────────

function Toggle({ on, onClick, disabled, libelle }: { on: boolean; onClick: () => void; disabled?: boolean; libelle: string }) {
  return (
    <button onClick={onClick} disabled={disabled}
      role="switch" aria-checked={on} aria-label={`Afficher « ${libelle} » dans le menu`}
      className={clsx('relative w-10 h-5 rounded-full transition-colors', on ? 'bg-primary' : 'bg-gray-200', disabled && 'opacity-40 cursor-not-allowed')}>
      <span className={clsx('absolute top-0.5 w-4 h-4 rounded-full bg-white shadow transition-transform', on ? 'left-5' : 'left-0.5')} />
    </button>
  )
}

// ── Types ───────────────────────────────────────────────────────────────────

interface MenuConfigRow {
  id: number; item_key: string; visible: boolean; is_custom: boolean
  custom_label: string | null; custom_url: string | null; custom_icon: string | null
  custom_target: string | null; parent_group: string | null; position: number
}

// ── Component ───────────────────────────────────────────────────────────────

export default function AdminMenu() {
  const uid = useId()
  const qc = useQueryClient()
  const { data: config = [] } = useQuery<MenuConfigRow[]>({
    queryKey: ['admin-menu-config'],
    queryFn: () => axios.get('/api/admin/menu').then(r => r.data),
  })

  const visMap = new Map(config.filter(c => !c.is_custom).map(c => [c.item_key, c.visible]))
  const customItems = config.filter(c => c.is_custom)

  const toggleMut = useMutation({
    mutationFn: ({ key, visible }: { key: string; visible: boolean }) =>
      axios.put(`/api/admin/menu/${key}`, { visible }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin-menu-config'] }),
  })

  const addCustomMut = useMutation({
    mutationFn: (body: any) => axios.post('/api/admin/menu/custom', body),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['admin-menu-config'] }); setShowForm(false); resetForm() },
  })

  const deleteCustomMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/admin/menu/custom/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin-menu-config'] }),
  })

  const [showForm, setShowForm] = useState(false)
  const [form, setForm] = useState({ custom_label: '', custom_url: '', parent_group: '', custom_target: '_blank' })
  const resetForm = () => setForm({ custom_label: '', custom_url: '', parent_group: '', custom_target: '_blank' })

  const isVisible = (key: string) => visMap.get(key) !== false
  const handleToggle = (key: string) => toggleMut.mutate({ key, visible: !isVisible(key) })

  const [expanded, setExpanded] = useState<Set<string>>(new Set())
  const toggleExpand = (key: string) => {
    setExpanded(prev => { const next = new Set(prev); next.has(key) ? next.delete(key) : next.add(key); return next })
  }

  return (
    <div className="p-8 max-w-3xl">
      <h1 className="text-2xl font-bold text-gray-900 mb-1">Configuration du menu</h1>
      <p className="text-sm text-gray-500 mb-6">Afficher ou masquer les items du menu. Les items masques restent accessibles par URL.</p>

      {/* Standalone items */}
      <div className="bg-white rounded-xl border border-gray-100 shadow-sm mb-6">
        <div className="px-4 py-3 border-b border-gray-100">
          <span className="text-xs font-semibold text-gray-400 uppercase tracking-wide">Items principaux</span>
        </div>
        <div className="divide-y divide-gray-50">
          {STANDALONE_ITEMS.map(item => (
            <div key={item.key} className="flex items-center gap-3 px-4 py-3">
              <span className="text-sm font-medium text-gray-700 flex-1">{item.label}</span>
              <span className="text-xs text-gray-300 mr-3">{item.path}</span>
              <Toggle on={isVisible(item.key)} onClick={() => handleToggle(item.key)} libelle={item.label} />
            </div>
          ))}
        </div>
      </div>

      {/* Groups */}
      <div className="bg-white rounded-xl border border-gray-100 shadow-sm mb-6">
        <div className="px-4 py-3 border-b border-gray-100">
          <span className="text-xs font-semibold text-gray-400 uppercase tracking-wide">Modules</span>
        </div>
        <div className="divide-y divide-gray-50">
          {MENU_GROUPS.map(group => {
            const groupKey = `group.${group.key}`
            const groupVisible = isVisible(groupKey)
            const isOpen = expanded.has(group.key)
            const groupCustom = customItems.filter(c => c.parent_group === group.key)

            return (
              <div key={group.key}>
                <div className="flex items-center gap-3 px-4 py-3">
                  <button onClick={() => toggleExpand(group.key)} className="text-gray-400 hover:text-gray-600">
                    {isOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                  </button>
                  <button onClick={() => toggleExpand(group.key)} className="text-sm font-medium text-gray-700 flex-1 text-left">
                    {group.label}
                    <span className="text-xs text-gray-300 ml-2">{group.items.length + groupCustom.length} items</span>
                  </button>
                  <Toggle on={groupVisible} onClick={() => handleToggle(groupKey)} libelle={group.label} />
                </div>

                {isOpen && (
                  <div className={clsx('ml-10 mr-4 mb-3 border-l-2 pl-4 space-y-0.5', !groupVisible && 'opacity-40')}>
                    {group.items.map(item => (
                      <div key={item.key} className="flex items-center gap-3 py-2">
                        <span className="text-sm text-gray-600 flex-1">{item.label}</span>
                        <span className="text-xs text-gray-300 mr-3">{item.path}</span>
                        <Toggle on={isVisible(item.key)} onClick={() => handleToggle(item.key)} disabled={!groupVisible} libelle={item.label} />
                      </div>
                    ))}

                    {groupCustom.map(c => (
                      <div key={c.id} className="flex items-center gap-3 py-2 bg-blue-50/50 rounded-lg px-2">
                        <ExternalLink size={13} className="text-blue-500 shrink-0" />
                        <span className="text-sm text-blue-700 flex-1">{c.custom_label}</span>
                        <span className="text-xs text-blue-300 mr-1 truncate max-w-40">{c.custom_url}</span>
                        <button onClick={async () => { if (await demander(`Supprimer "${c.custom_label}" ?`)) deleteCustomMut.mutate(c.id) }}
                          className="text-red-300 hover:text-red-500">
                          <Trash2 size={14} />
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      </div>

      {/* Add custom link */}
      <div className="bg-white rounded-xl border border-gray-100 shadow-sm">
        <div className="px-4 py-3 border-b border-gray-100 flex items-center justify-between">
          <span className="text-xs font-semibold text-gray-400 uppercase tracking-wide">Liens personnalises</span>
          {!showForm && (
            <button onClick={() => setShowForm(true)}
              className="flex items-center gap-1.5 text-xs font-medium text-primary hover:text-primary/80">
              <Plus size={14} /> Ajouter un lien
            </button>
          )}
        </div>

        {showForm && (
          <div className="p-4 space-y-4">
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label htmlFor={`${uid}-1`} className="block text-xs font-medium text-gray-500 mb-1">Libelle</label>
                <input id={`${uid}-1`} type="text" value={form.custom_label}
                  onChange={e => setForm({ ...form, custom_label: e.target.value })}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-primary/20 focus:border-primary outline-none"
                  placeholder="Mon lien" />
              </div>
              <div>
                <label htmlFor={`${uid}-2`} className="block text-xs font-medium text-gray-500 mb-1">URL</label>
                <input id={`${uid}-2`} type="text" value={form.custom_url}
                  onChange={e => setForm({ ...form, custom_url: e.target.value })}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-primary/20 focus:border-primary outline-none"
                  placeholder="https://..." />
              </div>
              <div>
                <label htmlFor={`${uid}-3`} className="block text-xs font-medium text-gray-500 mb-1">Groupe parent</label>
                <select id={`${uid}-3`} value={form.parent_group} onChange={e => setForm({ ...form, parent_group: e.target.value })}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-primary/20 focus:border-primary outline-none">
                  <option value="">Aucun (racine)</option>
                  {MENU_GROUPS.map(g => <option key={g.key} value={g.key}>{g.label}</option>)}
                </select>
              </div>
              <div>
                <label htmlFor={`${uid}-4`} className="block text-xs font-medium text-gray-500 mb-1">Cible</label>
                <select id={`${uid}-4`} value={form.custom_target} onChange={e => setForm({ ...form, custom_target: e.target.value })}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-primary/20 focus:border-primary outline-none">
                  <option value="_blank">Nouvel onglet</option>
                  <option value="_self">Meme fenetre</option>
                </select>
              </div>
            </div>
            <div className="flex gap-2 justify-end">
              <button onClick={() => { setShowForm(false); resetForm() }}
                className="px-4 py-2 text-sm text-gray-500 hover:text-gray-700">Annuler</button>
              <button onClick={() => {
                if (!form.custom_label || !form.custom_url) return
                addCustomMut.mutate({ ...form, custom_icon: 'ExternalLink', position: 99 })
              }}
                disabled={!form.custom_label || !form.custom_url}
                className="px-4 py-2 text-sm font-medium text-white bg-primary rounded-lg hover:bg-primary/90 disabled:opacity-40">
                Ajouter
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
