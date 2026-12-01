import { useState, useEffect, useId } from 'react'
import { Bell, Mail, MessageSquare, Printer, Play, RefreshCw, ChevronDown, ChevronUp, Save, Eye } from 'lucide-react'
import { api } from '../lib/api'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'
import { BoiteEssai, ConnecteurCourriel, CourriersAImprimer, DerniersRappels, NiveauxRelance, NonDistribues, ReglagesRappels, SelectionRelances } from '../components/NotificationsOutils'

const TYPES = [
  { key: 'retard',            label: 'Documents en retard',        color: 'text-red-600',    bg: 'bg-red-50',    border: 'border-red-200' },
  { key: 'resa_disponible',   label: 'Réservations disponibles',   color: 'text-blue-600',   bg: 'bg-blue-50',   border: 'border-blue-200' },
  { key: 'abonnement_expire', label: 'Abonnements expirant',       color: 'text-amber-600',  bg: 'bg-amber-50',  border: 'border-amber-200' },
  { key: 'echeance_proche',   label: 'Avant la date de retour',    color: 'text-green-700',  bg: 'bg-green-50',  border: 'border-green-200' },
]
const CANAUX = [
  { key: 'email',  label: 'Courriel',   Icon: Mail },
  { key: 'sms',    label: 'SMS',     Icon: MessageSquare },
  { key: 'papier', label: 'Papier',  Icon: Printer },
]
const VARS = {
  retard: [
    '{{prenom}}','{{nom}}','{{nom_bibliotheque}}',
    '{{nb_documents}}',
    '{{liste_documents}}', '{{montant_penalites}}',
  ],
  echeance_proche: [
    '{{prenom}}','{{nom}}','{{nom_bibliotheque}}',
    '{{nb_documents}}','{{liste_documents}}','{{date_retour}}',
  ],
  resa_disponible: [
    '{{prenom}}','{{nom}}','{{nom_bibliotheque}}',
    '{{titre}}','{{auteur}}','{{type_doc}}',
    '{{site_nom}}','{{date_expiration_resa}}',
  ],
  abonnement_expire: [
    '{{prenom}}','{{nom}}','{{nom_bibliotheque}}',
    '{{date_expiration}}','{{type_abonnement}}','{{site_nom}}',
  ],
}
// liste_documents inclut pour chaque document : titre / auteur [type_doc] : localisation (site) · retard : N j, prévu le JJ/MM/AAAA

export default function AdminNotifications() {
  const uid = useId()
  const [tab, setTab] = useState<'config'|'reglages'|'selection'|'courriers'|'derniers'|'retours'|'modeles'|'log'|'canaux'|'essai'>('config')
  const [configs, setConfigs]     = useState<any[]>([])
  const [templates, setTemplates] = useState<any[]>([])
  const [log, setLog]             = useState<any[]>([])
  const [smsConfig, setSmsConfig] = useState<any>({})
  const [courrierConfig, setCourrierConfig] = useState<any>({})
  const [running, setRunning]     = useState<string|null>(null)
  const [runResult, setRunResult] = useState<any>(null)
  const [editTpl, setEditTpl]     = useState<any>(null)
  const [saving, setSaving]       = useState(false)
  const [expandLevels, setExpandLevels] = useState<string|null>(null)
  const { sorted: sortedLog, sort: logSort, toggle: logSortBy } = useSort<any>(log)

  useEffect(() => { loadAll() }, [])

  async function loadAll() {
    const [c, t, l, s, co] = await Promise.all([
      api.get('/admin/notifications/config').then(r => r.data),
      api.get('/admin/notifications/templates').then(r => r.data),
      api.get('/admin/notifications/log?limit=100').then(r => r.data),
      api.get('/admin/notifications/sms-config').then(r => r.data),
      api.get('/admin/notifications/courrier-config').then(r => r.data),
    ])
    setConfigs(c); setTemplates(t); setLog(l); setSmsConfig(s); setCourrierConfig(co)
  }

  function getConfig(type: string) { return configs.find(c => c.type === type) || {} }

  async function saveConfig(type: string, patch: any) {
    const cfg = { ...getConfig(type), ...patch }
    await api.put(`/admin/notifications/config/${type}`, {
      actif: cfg.actif ?? false,
      canal_email: cfg.canal_email ?? true,
      canal_sms: cfg.canal_sms ?? false,
      canal_papier: cfg.canal_papier ?? false,
      bascule_courrier: cfg.bascule_courrier ?? true,
      niveaux_relance: cfg.niveaux_relance ?? null,
      jours_avant_expiration: cfg.jours_avant_expiration ?? 30,
      heure_envoi: cfg.heure_envoi ?? '08:00',
    })
    const r = await api.get('/admin/notifications/config')
    setConfigs(r.data)
  }

  async function runType(type: string, simulate = false) {
    setRunning(type); setRunResult(null)
    try {
      const r = await api.post(`/admin/notifications/run/${type}?simulate=${simulate}`)
      setRunResult({ type, ...r.data })
    } catch(e: any) {
      setRunResult({ type, error: e.message })
    } finally {
      setRunning(null)
      const l = await api.get('/admin/notifications/log?limit=100')
      setLog(l.data)
    }
  }

  async function saveTpl() {
    if (!editTpl) return
    setSaving(true)
    await api.put(`/admin/notifications/templates/${editTpl.id}`, {
      sujet: editTpl.sujet, corps: editTpl.corps, actif: editTpl.actif
    })
    setSaving(false)
    setEditTpl(null)
    const t = await api.get('/admin/notifications/templates')
    setTemplates(t.data)
  }

  async function saveSms() {
    setSaving(true)
    await api.put('/admin/notifications/sms-config', smsConfig)
    setSaving(false)
  }

  async function saveCourrier() {
    setSaving(true)
    await api.put('/admin/notifications/courrier-config', courrierConfig)
    setSaving(false)
  }

  return (
    <div className="p-6 max-w-5xl mx-auto">
      <div className="flex items-center gap-3 mb-6">
        <Bell className="text-primary" size={22} />
        <h1 className="text-xl font-bold text-gray-800">Notifications</h1>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-1 mb-6 bg-gray-100 rounded-xl p-1 w-fit">
        {([['config','Configuration'],['reglages','Organisation'],['selection','Sélection des relances'],['courriers','Courriers à imprimer'],['derniers','Derniers rappels'],['retours','Non distribués'],['modeles','Modèles'],['canaux','Canaux'],['log','Historique'],['essai',"Boîte d'essai"]] as const).map(([k,l]) => (
          <button key={k} onClick={() => setTab(k as any)}
            className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${tab===k ? 'bg-white shadow text-gray-800' : 'text-gray-500 hover:text-gray-700'}`}>
            {l}
          </button>
        ))}
      </div>

      {/* ── CONFIG ── */}
      {tab === 'config' && (
        <div className="space-y-4">
          {runResult && (
            <div className={`p-4 rounded-xl text-sm border ${runResult.error ? 'bg-red-50 border-red-200 text-red-700' : 'bg-green-50 border-green-200 text-green-700'}`}>
              {runResult.error ? `Erreur : ${runResult.error}` :
               runResult.skipped ? `Non traité : ${runResult.reason}` :
               runResult.tournee ? `Relances préparées : ${runResult.tournee.lignes}, à valider dans « Sélection des relances »` :
               runResult.processed === undefined ? 'Tournée terminée : voir l\'historique' :
               runResult.simulate ? `Simulation : ${runResult.processed} message(s) partiraient` : `${runResult.processed} message(s) traité(s)`}
            </div>
          )}

          {TYPES.map(({ key, label, color, bg, border }) => {
            const cfg = getConfig(key)
            const isRetard = key === 'retard'
            const isAbo    = key === 'abonnement_expire'
            return (
              <div key={key} className={`border rounded-xl overflow-hidden ${border}`}>
                <div className={`${bg} px-5 py-4 flex items-center justify-between`}>
                  <div className="flex items-center gap-3">
                    <label className="flex items-center gap-2 cursor-pointer select-none">
                      <input type="checkbox" checked={!!cfg.actif}
                        onChange={e => saveConfig(key, { actif: e.target.checked })}
                        className="w-4 h-4 accent-primary" />
                      <span className={`font-semibold ${color}`}>{label}</span>
                    </label>
                  </div>
                  <div className="flex items-center gap-3">
                    <div className="flex items-center gap-2 text-sm text-gray-500">
                      {CANAUX.map(({ key: ck, label: cl, Icon }) => (
                        <label key={ck} className="flex items-center gap-1 cursor-pointer">
                          <input type="checkbox"
                            checked={!!cfg[`canal_${ck}`]}
                            onChange={e => saveConfig(key, { [`canal_${ck}`]: e.target.checked })}
                            className="w-3.5 h-3.5 accent-primary" />
                          <Icon size={13} /><span>{cl}</span>
                        </label>
                      ))}
                    </div>
                    <button onClick={() => runType(key, true)} disabled={!!running}
                      className="text-xs text-gray-400 hover:text-gray-600 px-2 py-1 rounded border border-gray-200 hover:border-gray-300">
                      Simuler
                    </button>
                    <button onClick={() => runType(key, false)} disabled={!!running || !cfg.actif}
                      className="flex items-center gap-1 text-xs font-semibold bg-primary text-white px-3 py-1.5 rounded-lg disabled:opacity-40">
                      {running === key ? <RefreshCw size={12} className="animate-spin" /> : <Play size={12} />}
                      Envoyer
                    </button>
                  </div>
                </div>

                <div className="bg-white px-5 py-3 flex items-center gap-6 text-sm text-gray-600">
                  {key === 'echeance_proche' && (
                    <label className="flex items-center gap-2">
                      Envoyer
                      <input type="number" min={1} max={30} value={cfg.jours_avant_expiration ?? 3}
                        onChange={e => saveConfig(key, { jours_avant_expiration: parseInt(e.target.value) })}
                        className="w-16 border rounded px-2 py-0.5 text-center text-sm" />
                      jours avant la date de retour
                    </label>
                  )}
                  {isAbo && (
                    <label className="flex items-center gap-2">
                      Envoyer
                      <input type="number" min={1} max={90}
                        value={cfg.jours_avant_expiration ?? 30}
                        onChange={e => saveConfig(key, { jours_avant_expiration: parseInt(e.target.value) })}
                        className="w-16 border rounded px-2 py-0.5 text-center text-sm" />
                      jours avant expiration
                    </label>
                  )}
                  {isRetard && (
                    <div className="w-full">
                      <button onClick={() => setExpandLevels(expandLevels === key ? null : key)}
                        className="flex items-center gap-1 text-sm text-primary hover:underline">
                        {expandLevels === key ? <ChevronUp size={14}/> : <ChevronDown size={14}/>}
                        Niveaux de relance
                      </button>
                      {expandLevels === key && (
                        <NiveauxRelance niveaux={cfg.niveaux_relance || []} surChange={n => saveConfig(key, { niveaux_relance: n })} />
                      )}
                      <label className="flex items-center gap-2 text-xs text-gray-600 mt-2">
                        <input type="checkbox" checked={cfg.bascule_courrier !== 0 && cfg.bascule_courrier !== false} onChange={e => saveConfig(key, { bascule_courrier: e.target.checked })} />
                        Passer au courrier quand le lecteur n'a pas d'adresse de courriel valable
                      </label>
                    </div>
                  )}
                  {key === 'resa_disponible' && <span className="text-gray-400 text-xs italic">Déclenché à chaque disponibilité</span>}
                </div>
              </div>
            )
          })}

          <div className="flex justify-end pt-2">
            <button onClick={() => runType('all', false)} disabled={!!running}
              className="flex items-center gap-2 bg-primary text-white px-5 py-2 rounded-xl font-semibold text-sm disabled:opacity-40">
              {running === 'all' ? <RefreshCw size={14} className="animate-spin"/> : <Play size={14}/>}
              Tout envoyer maintenant
            </button>
          </div>
        </div>
      )}

      {tab === 'reglages' && <ReglagesRappels />}
      {tab === 'selection' && <SelectionRelances />}
      {tab === 'courriers' && <CourriersAImprimer />}
      {tab === 'derniers' && <DerniersRappels />}
      {tab === 'retours' && <NonDistribues />}
      {tab === 'essai' && <BoiteEssai />}

      {/* ── TEMPLATES ── */}
      {tab === 'modeles' && (
        <div>
          {editTpl ? (
            <div className="bg-white border rounded-xl p-5">
              <div className="flex items-center justify-between mb-4">
                <h3 className="font-semibold text-gray-700">
                  {TYPES.find(t=>t.key===editTpl.type)?.label}, {editTpl.canal}, niveau {editTpl.niveau}
                </h3>
                <div className="flex gap-2">
                  <button onClick={() => setEditTpl(null)} className="text-sm text-gray-400 px-3 py-1.5 border rounded-lg">Annuler</button>
                  {editTpl.canal === 'papier' && (
                    <a href={`/api/admin/notifications/courrier-preview/${editTpl.id}`} target="_blank"
                      className="flex items-center gap-1 text-sm text-gray-600 px-3 py-1.5 border rounded-lg hover:bg-gray-50">
                      <Eye size={13}/> Aperçu PDF
                    </a>
                  )}
                  {/* L'aperçu montre le message tel qu'il partira, habillage
                      compris : l'agent qui modifie un modèle voit le résultat
                      sans avoir à déclencher un envoi réel. */}
                  {editTpl.canal === 'email' && (
                    <a href={`/api/admin/notifications/apercu-html/${editTpl.id}`} target="_blank"
                      className="flex items-center gap-1 text-sm text-gray-600 px-3 py-1.5 border rounded-lg hover:bg-gray-50">
                      <Eye size={13}/> Aperçu du courriel
                    </a>
                  )}
                  <button onClick={saveTpl} disabled={saving}
                    className="flex items-center gap-2 bg-primary text-white text-sm px-4 py-1.5 rounded-lg font-semibold">
                    {saving ? <RefreshCw size={12} className="animate-spin"/> : <Save size={12}/>} Enregistrer
                  </button>
                </div>
              </div>
              {editTpl.canal === 'email' && (
                <input value={editTpl.sujet || ''}
                  onChange={e => setEditTpl({...editTpl, sujet: e.target.value})}
                  className="w-full border rounded-lg px-3 py-2 text-sm mb-3"
                  placeholder="Objet du courriel" />
              )}
              <textarea value={editTpl.corps || ''}
                onChange={e => setEditTpl({...editTpl, corps: e.target.value})}
                rows={12}
                className="w-full border rounded-lg px-3 py-2 text-sm font-mono resize-y" />
              <div className="mt-3">
                <p className="text-xs text-gray-400 mb-2 font-semibold uppercase tracking-wide">Variables disponibles</p>
                <div className="flex flex-wrap gap-1.5">
                  {(VARS[editTpl.type as keyof typeof VARS] || []).map(v => (
                    <button key={v} onClick={() => setEditTpl({...editTpl, corps: editTpl.corps + v})}
                      className="text-xs font-mono bg-gray-100 hover:bg-primary/10 text-gray-600 hover:text-primary px-2 py-0.5 rounded border border-gray-200">
                      {v}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            <div className="space-y-3">
              <HabillageCourriel />
              {TYPES.map(({ key, label }) => (
                <div key={key}>
                  <p className="text-xs font-bold text-gray-400 uppercase tracking-wide mb-2">{label}</p>
                  <div className="grid grid-cols-1 gap-2">
                    {templates.filter(t => t.type === key).map(tpl => (
                      <div key={tpl.id}
                        className="bg-white border rounded-xl px-4 py-3 flex items-center justify-between hover:border-primary/40 transition-colors">
                        <div className="flex items-center gap-3">
                          {CANAUX.find(c=>c.key===tpl.canal) && (() => {
                            const { Icon } = CANAUX.find(c=>c.key===tpl.canal)!
                            return <Icon size={15} className="text-gray-400"/>
                          })()}
                          <div>
                            <span className="text-sm font-medium text-gray-700 capitalize">{tpl.canal}</span>
                            <span className="text-xs text-gray-400 ml-2">· niveau {tpl.niveau}</span>
                          </div>
                          {tpl.sujet && <span className="text-xs text-gray-400 ml-2 truncate max-w-xs">{tpl.sujet}</span>}
                        </div>
                        <button onClick={() => setEditTpl(tpl)}
                          className="text-xs text-primary hover:underline font-medium">Éditer</button>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* ── CANAUX ── */}
      {tab === 'canaux' && (
        <div className="space-y-6">
          <ConnecteurCourriel />
          {/* SMS */}
          <div className="bg-white border rounded-xl p-5">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-2">
                <MessageSquare size={18} className="text-primary"/>
                <h3 className="font-semibold text-gray-800">SMS</h3>
                <label className="flex items-center gap-1.5 ml-3 cursor-pointer">
                  <input type="checkbox" checked={!!smsConfig.actif}
                    onChange={e => setSmsConfig({...smsConfig, actif: e.target.checked})}
                    className="w-4 h-4 accent-primary"/>
                  <span className="text-sm text-gray-600">Activé</span>
                </label>
              </div>
              <button onClick={saveSms} disabled={saving}
                className="flex items-center gap-2 bg-primary text-white text-sm px-4 py-1.5 rounded-lg font-semibold">
                {saving ? <RefreshCw size={12} className="animate-spin"/> : <Save size={12}/>} Enregistrer
              </button>
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label htmlFor={`${uid}-1`} className="text-xs font-semibold text-gray-500 uppercase mb-1 block">Fournisseur</label>
                <select id={`${uid}-1`} value={smsConfig.fournisseur || 'ovh'}
                  onChange={e => setSmsConfig({...smsConfig, fournisseur: e.target.value})}
                  className="w-full border rounded-lg px-3 py-2 text-sm">
                  <option value="ovh">OVH SMS</option>
                  <option value="custom">Passerelle réglable (adresse HTTP)</option>
                  <option value="journal">Journal d'essai : rien ne part</option>
                </select>
              </div>
            </div>
            {smsConfig.fournisseur === 'journal' ? (
              <p className="text-xs text-gray-500 mt-3">Les SMS s'arrêtent dans la boîte d'essai.</p>
            ) : (smsConfig.fournisseur || 'ovh') === 'ovh' ? (
              <div className="grid grid-cols-2 gap-4 mt-4">
                {[
                  ['ovh_app_key','Application Key'],['ovh_app_secret','Application Secret'],
                  ['ovh_consumer_key','Consumer Key'],['ovh_service_sms','Service SMS (ex: sms-xx00000-1)'],
                  ['ovh_expediteur','Expéditeur (11 car. max)'],
                ].map(([k,l]) => (
                  <div key={k}>
                    <label htmlFor={`${uid}-${k}`} className="text-xs font-semibold text-gray-500 uppercase mb-1 block">{l}</label>
                    <input id={`${uid}-${k}`} type={k.includes('secret')||k.includes('consumer') ? 'password' : 'text'}
                      value={smsConfig[k] || ''}
                      onChange={e => setSmsConfig({...smsConfig, [k]: e.target.value})}
                      className="w-full border rounded-lg px-3 py-2 text-sm font-mono" />
                  </div>
                ))}
              </div>
            ) : (
              <div className="mt-4 space-y-3">
                <div>
                  <label htmlFor={`${uid}-2`} className="text-xs font-semibold text-gray-500 uppercase mb-1 block">Adresse de la passerelle</label>
                  <input id={`${uid}-2`} value={smsConfig.custom_url || ''} onChange={e => setSmsConfig({...smsConfig, custom_url: e.target.value})}
                    className="w-full border rounded-lg px-3 py-2 text-sm font-mono" placeholder="https://api.votrefournisseur.com/sms"/>
                </div>
                <div>
                  <label htmlFor={`${uid}-3`} className="text-xs font-semibold text-gray-500 uppercase mb-1 block">Corps de la requête (template)</label>
                  <textarea id={`${uid}-3`} value={smsConfig.custom_body_template || ''}
                    onChange={e => setSmsConfig({...smsConfig, custom_body_template: e.target.value})}
                    rows={3} className="w-full border rounded-lg px-3 py-2 text-sm font-mono"
                    placeholder={'{"to":"{{telephone}}","text":"{{message}}"}'}/>
                  <p className="text-xs text-gray-400 mt-1">Variables : {`{{telephone}}`} et {`{{message}}`}</p>
                </div>
              </div>
            )}
          </div>

          {/* Courrier */}
          <div className="bg-white border rounded-xl p-5">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-2">
                <Printer size={18} className="text-primary"/>
                <h3 className="font-semibold text-gray-800">Courrier papier</h3>
                <label className="flex items-center gap-1.5 ml-3 cursor-pointer">
                  <input type="checkbox" checked={!!courrierConfig.actif}
                    onChange={e => setCourrierConfig({...courrierConfig, actif: e.target.checked})}
                    className="w-4 h-4 accent-primary"/>
                  <span className="text-sm text-gray-600">Activé</span>
                </label>
              </div>
              <button onClick={saveCourrier} disabled={saving}
                className="flex items-center gap-2 bg-primary text-white text-sm px-4 py-1.5 rounded-lg font-semibold">
                {saving ? <RefreshCw size={12} className="animate-spin"/> : <Save size={12}/>} Enregistrer
              </button>
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label htmlFor={`${uid}-4`} className="text-xs font-semibold text-gray-500 uppercase mb-1 block">Mode</label>
                <select id={`${uid}-4`} value={courrierConfig.fournisseur || 'manuel'}
                  onChange={e => setCourrierConfig({...courrierConfig, fournisseur: e.target.value})}
                  className="w-full border rounded-lg px-3 py-2 text-sm">
                  <option value="manuel">Manuel (PDF à imprimer)</option>
                  <option value="laposte">La Poste API (envoi automatique)</option>
                </select>
                <p className="text-xs text-gray-400 mt-1">
                  {courrierConfig.fournisseur === 'laposte'
                    ? "Les courriers sont envoyés automatiquement via l'API La Poste."
                    : "Un PDF est généré pour chaque courrier. Vous les imprimez et les envoyez manuellement."}
                </p>
              </div>
              {courrierConfig.fournisseur === 'laposte' && (
                <>
                  <div>
                    <label htmlFor={`${uid}-5`} className="text-xs font-semibold text-gray-500 uppercase mb-1 block">Clé API La Poste</label>
                    <input id={`${uid}-5`} type="password" value={courrierConfig.laposte_api_key || ''}
                      onChange={e => setCourrierConfig({...courrierConfig, laposte_api_key: e.target.value})}
                      className="w-full border rounded-lg px-3 py-2 text-sm font-mono"/>
                  </div>
                  <div>
                    <label htmlFor={`${uid}-6`} className="text-xs font-semibold text-gray-500 uppercase mb-1 block">Type d'envoi</label>
                    <select id={`${uid}-6`} value={courrierConfig.laposte_mode || 'NORMAL'}
                      onChange={e => setCourrierConfig({...courrierConfig, laposte_mode: e.target.value})}
                      className="w-full border rounded-lg px-3 py-2 text-sm">
                      <option value="NORMAL">Lettre ordinaire</option>
                      <option value="LR">Lettre recommandée</option>
                      <option value="LRE">Lettre recommandée électronique</option>
                    </select>
                  </div>
                </>
              )}
            </div>
          </div>
        </div>
      )}

      {/* ── LOG ── */}
      {tab === 'log' && (
        <div className="bg-white border rounded-xl overflow-hidden">
          <div className="px-5 py-3 border-b flex items-center justify-between">
            <span className="text-sm font-semibold text-gray-600">{log.length} entrées récentes</span>
            <button onClick={loadAll} className="text-xs text-gray-400 hover:text-primary flex items-center gap-1">
              <RefreshCw size={12}/> Rafraîchir
            </button>
          </div>
          <table className="w-full text-sm">
            <thead className="bg-gray-50 text-xs text-gray-400 uppercase tracking-wide">
              <tr>
                <SortHeader label="Date" sortKey="date_envoi" sort={logSort} onSort={logSortBy} className="px-4 py-3 text-left" />
                <SortHeader label="Type" sortKey="type" sort={logSort} onSort={logSortBy} className="px-4 py-3 text-left" />
                <SortHeader label="Canal" sortKey="canal" sort={logSort} onSort={logSortBy} className="px-4 py-3 text-left" />
                <SortHeader label="Niv." sortKey="niveau" sort={logSort} onSort={logSortBy} className="px-4 py-3 text-left" />
                <th className="px-4 py-3 text-left">Usager</th>
                <SortHeader label="Destinataire" sortKey="destinataire" sort={logSort} onSort={logSortBy} className="px-4 py-3 text-left" />
                <SortHeader label="Statut" sortKey="statut" sort={logSort} onSort={logSortBy} className="px-4 py-3 text-left" />
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-50">
              {sortedLog.map(l => (
                <tr key={l.id} className="hover:bg-gray-50">
                  <td className="px-4 py-2.5 text-gray-500 text-xs whitespace-nowrap">
                    {new Date(l.date_envoi).toLocaleString('fr-FR')}
                  </td>
                  <td className="px-4 py-2.5">
                    <span className={`text-xs font-medium ${TYPES.find(t=>t.key===l.type)?.color}`}>
                      {TYPES.find(t=>t.key===l.type)?.label ?? ({ courriel_lecteur: "Courriel de l'agent", mailing: 'Mailing', liste_emprunts: 'Liste des emprunts' } as Record<string, string>)[l.type] ?? l.type}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 capitalize text-gray-600 text-xs">{l.canal}</td>
                  <td className="px-4 py-2.5 text-gray-400 text-xs">{l.niveau}</td>
                  <td className="px-4 py-2.5 text-gray-700 text-xs">
                    {l.prenom} {l.nom}
                  </td>
                  <td className="px-4 py-2.5 text-gray-500 text-xs truncate max-w-[180px]">{l.destinataire}</td>
                  <td className="px-4 py-2.5">
                    <span className={`inline-block px-2 py-0.5 rounded-full text-xs font-semibold ${
                      l.statut==='envoye' ? 'bg-green-100 text-green-700' :
                      l.statut==='simule' ? 'bg-blue-100 text-blue-700' :
                      'bg-red-100 text-red-700'}`}>
                      {({ envoye: 'Envoyé', simule: 'Simulé', erreur: 'Échec', a_imprimer: 'À imprimer', non_distribue: 'Non distribué', ecarte: 'Aucun canal' } as Record<string, string>)[l.statut] ?? l.statut}
                    </span>
                    {l.message_erreur && <span className="ml-2 text-xs text-red-500 truncate">{l.message_erreur}</span>}
                  </td>
                </tr>
              ))}
              {log.length === 0 && (
                <tr><td colSpan={7} className="px-4 py-8 text-center text-gray-400 text-sm">Aucune notification envoyée</td></tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

/**
 * Habillage HTML des courriels.
 *
 * Un seul interrupteur, et aucun réglage de charte ici : le logo et les
 * couleurs sont ceux de la personnalisation du catalogue public, pour qu'un
 * changement d'identité visuelle n'ait pas à être répété. Le corps en texte
 * simple part dans le même message quoi qu'il arrive, ce qui explique que
 * l'interrupteur ne présente aucun risque pour un destinataire qui refuse le
 * HTML.
 */
function HabillageCourriel() {
  const uid = useId()
  const [actif, setActif] = useState<boolean | null>(null)
  const [enregistrement, setEnregistrement] = useState(false)

  useEffect(() => {
    api.get('/parametres')
      .then(r => setActif((r.data?.courriel_habillage_html?.valeur ?? 'true') !== 'false'))
      .catch(() => setActif(true))
  }, [])

  const basculer = async (valeur: boolean) => {
    setActif(valeur)
    setEnregistrement(true)
    try {
      await api.put('/parametres/courriel_habillage_html', { valeur: valeur ? 'true' : 'false' })
    } finally {
      setEnregistrement(false)
    }
  }

  return (
    <section className="bg-white border rounded-xl px-4 py-3 mb-4" aria-labelledby={`${uid}-titre`}>
      <div className="flex items-start justify-between gap-4">
        <div>
          <h3 id={`${uid}-titre`} className="text-sm font-semibold text-gray-700">Habillage des courriels</h3>
          <p className="text-xs text-gray-500 mt-1 max-w-2xl">
            En-tête au logo de l'établissement, mise en forme du corps et pied de page.
            Le logo et les couleurs viennent de la page Personnalisation. Le corps en texte
            simple part dans le même message : un destinataire qui refuse le HTML reçoit le
            modèle tel qu'il est saisi ici.
          </p>
        </div>
        <label htmlFor={`${uid}-actif`} className="flex items-center gap-2 text-sm text-gray-600 shrink-0 cursor-pointer">
          <input id={`${uid}-actif`} type="checkbox" className="h-4 w-4 accent-primary"
            checked={actif ?? true} disabled={actif === null || enregistrement}
            onChange={e => basculer(e.target.checked)} />
          Activé
        </label>
      </div>
    </section>
  )
}
