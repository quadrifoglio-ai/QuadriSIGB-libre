import { PrioritesReservation } from '../components/ReservationsAlertes'
import { useState, useEffect, useId } from 'react'
import axios from 'axios'
import { Check, RefreshCw, Globe, BookOpen, Clock, ArrowLeftRight, Wallet, Monitor, BookMarked, ShieldCheck } from 'lucide-react'
import { clsx } from 'clsx'

interface ParamMap { [cle: string]: { valeur: string; description: string } }

const JOURS_LABELS = ['Dim.', 'Lun.', 'Mar.', 'Mer.', 'Jeu.', 'Ven.', 'Sam.']

export default function AdminParametres() {
  const [params, setParams] = useState<ParamMap>({})
  const [dirty, setDirty] = useState<Record<string, string>>({})
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    axios.get('/api/parametres').then(r => { setParams(r.data); setLoading(false) }).catch(() => setLoading(false))
  }, [])

  const val = (cle: string) => dirty[cle] ?? params[cle]?.valeur ?? ''
  const set = (cle: string, v: string) => setDirty(d => ({ ...d, [cle]: v }))
  const toggle = (cle: string) => set(cle, val(cle) === 'true' ? 'false' : 'true')

  const jours = val('jours_ouverture').split(',').filter(Boolean).map(Number)
  const toggleJour = (j: number) => {
    const cur = val('jours_ouverture').split(',').filter(Boolean).map(Number)
    const next = cur.includes(j) ? cur.filter(x => x !== j) : [...cur, j].sort()
    set('jours_ouverture', next.join(','))
  }

  async function save() {
    if (!Object.keys(dirty).length) return
    setSaving(true)
    try {
      await Promise.all(
        Object.entries(dirty).map(([cle, valeur]) =>
          axios.put(`/api/parametres/${cle}`, { valeur })
        )
      )
      setParams(p => {
        const next = { ...p }
        Object.entries(dirty).forEach(([k, v]) => { next[k] = { ...next[k], valeur: v } })
        return next
      })
      setDirty({})
      setSaved(true)
      setTimeout(() => setSaved(false), 2500)
    } finally { setSaving(false) }
  }

  if (loading) return <div className="p-8 text-gray-400 text-sm">Chargement…</div>

  const hasDirty = Object.keys(dirty).length > 0

  return (
    <div className="p-8 max-w-2xl">
      <div className="flex items-center justify-between mb-8">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Paramètres généraux</h1>
          <p className="text-sm text-gray-400 mt-0.5">Configuration globale du réseau</p>
        </div>
        <button onClick={save} disabled={!hasDirty || saving}
          className={clsx(
            'flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-all',
            saved ? 'bg-green-500 text-white' :
            hasDirty ? 'bg-primary text-white hover:bg-primary/90' :
            'bg-gray-100 text-gray-400 cursor-not-allowed'
          )}>
          {saving ? <RefreshCw size={14} className="animate-spin"/> : <Check size={14}/>}
          {saved ? 'Enregistré !' : 'Enregistrer'}
        </button>
      </div>

      <div className="space-y-6">

        {/* Identité du réseau */}
        <Section icon={Globe} title="Identité du réseau">
          <Field label="Nom du réseau">
            <input value={val('nom_reseau')} onChange={e => set('nom_reseau', e.target.value)}
              placeholder="Mon réseau de lecture publique"
              className="input" />
          </Field>
          <Field label="URL du logo" hint="Lien vers une image (PNG/SVG recommandé)">
            <input value={val('logo_reseau_url')} onChange={e => set('logo_reseau_url', e.target.value)}
              placeholder="https://…"
              className="input" />
            {val('logo_reseau_url') && (
              <img src={val('logo_reseau_url')} alt="Aperçu logo"
                className="mt-2 h-12 object-contain rounded border border-gray-100 bg-gray-50 px-2" />
            )}
          </Field>
          <Field label="Adresse publique du portail"
            hint="Racine des liens envoyés par courriel et des adresses des entités exposées au moissonnage">
            <input value={val('url_publique')} onChange={e => set('url_publique', e.target.value)}
              type="url" placeholder="https://catalogue.maville.fr"
              className="input" />
          </Field>
          <Field label="Email de contact">
            <input value={val('email_contact')} onChange={e => set('email_contact', e.target.value)}
              type="email" placeholder="contact@maville.fr"
              className="input" />
          </Field>
        </Section>

        {/* Circulation */}
        <Section icon={ArrowLeftRight} title="Circulation">
          <Toggle
            label="Circulation intersite"
            hint="Un usager peut emprunter dans n'importe quel site du réseau"
            checked={val('circulation_intersite') === 'true'}
            onChange={() => toggle('circulation_intersite')}
          />
          <Toggle
            label="Retour au site d'origine"
            hint="Un exemplaire doit être rendu dans le site auquel il appartient"
            checked={val('retour_site_origine') === 'true'}
            onChange={() => toggle('retour_site_origine')}
          />
        </Section>

        {/* Réservations */}
        <Section icon={BookMarked} title="Réservations">
          <Toggle
            label="Transit des réservations"
            hint="Permet à l'usager de choisir le site de retrait lors d'une réservation en ligne"
            checked={val('reservation_transit') === 'true'}
            onChange={() => toggle('reservation_transit')}
          />
          <Toggle
            label="Réservation sur documents disponibles"
            hint="Autorise la réservation même lorsqu'un exemplaire est disponible en rayon"
            checked={val('reservation_sur_disponible') === 'true'}
            onChange={() => toggle('reservation_sur_disponible')}
          />
          <Field label="Durée de mise à disposition" hint="Nombre de jours pour venir chercher une réservation disponible">
            <input type="number" min={1} max={90} value={val('duree_expiration_resa') || '7'}
              onChange={e => set('duree_expiration_resa', e.target.value)}
              className="input w-24" />
            <span className="text-xs text-gray-400 ml-2">jours</span>
          </Field>
          <Toggle
            label="Notification immédiate au retour"
            hint="Notifier l'usager dès qu'un retour active sa réservation (sinon, attendre la mise à disposition manuelle)"
            checked={val('notification_resa_immediate') !== 'false'}
            onChange={() => set('notification_resa_immediate', val('notification_resa_immediate') === 'false' ? 'true' : 'false')}
          />
          <Toggle label="Réserver dès la suggestion d'achat" hint="Le lecteur qui dépose une suggestion peut demander à réserver le document : il prend place dans la file à la date de sa demande" checked={val('reservation_sur_suggestion') === 'true'} onChange={() => toggle('reservation_sur_suggestion')} />
          <Toggle label="Réserver un titre en commande" hint="L'agent peut réserver un titre commandé mais pas encore reçu" checked={val('reservation_anticipee_active') === '1'} onChange={() => set('reservation_anticipee_active', val('reservation_anticipee_active') === '1' ? '0' : '1')} />
          <PrioritesReservation />
        </Section>

        <Section icon={ArrowLeftRight} title="Guichet">
          <Toggle label="Signal sonore" hint="Le guichet émet un son lors d'une alerte ; chaque poste peut le couper" checked={val('circulation_signal_sonore') !== 'false'} onChange={() => set('circulation_signal_sonore', val('circulation_signal_sonore') === 'false' ? 'true' : 'false')} />
          <Toggle label="Signaler un document déjà emprunté" hint="Seulement pour les lecteurs qui ont choisi de conserver leur historique" checked={val('alerte_deja_emprunte') === 'true'} onChange={() => toggle('alerte_deja_emprunte')} />
          <Field label="Signal de renouvellement" hint="Le guichet alerte à l'approche de l'échéance"><input type="number" min={0} value={val('usager_alerte_renouvellement_jours') || '30'} onChange={e => set('usager_alerte_renouvellement_jours', e.target.value)} className="input w-24" /><span className="text-xs text-gray-400 ml-2">jours</span></Field>
          <Field label="Durée en mode de secours" hint="Retenue pour un prêt saisi en panne quand aucune règle ne s'applique"><input type="number" min={1} value={val('circulation_secours_duree_jours') || '21'} onChange={e => set('circulation_secours_duree_jours', e.target.value)} className="input w-24" /><span className="text-xs text-gray-400 ml-2">jours</span></Field>
          <Field label="Mailing : taille d'un lot" hint="Nombre de courriels envoyés avant la pause"><input type="number" min={1} value={val('mailing_taille_lot') || '50'} onChange={e => set('mailing_taille_lot', e.target.value)} className="input w-24" /></Field>
          <Field label="Mailing : pause entre deux lots" hint="Le logiciel n'impose aucune limite d'envoi ; ce réglage suit celle du serveur de messagerie"><input type="number" min={0} value={val('mailing_pause_secondes') || '10'} onChange={e => set('mailing_pause_secondes', e.target.value)} className="input w-24" /><span className="text-xs text-gray-400 ml-2">secondes</span></Field>
        </Section>

        {/* Porte-monnaie */}
        <Section icon={Wallet} title="Porte-monnaie usager">
          <Toggle
            label="Activer le porte-monnaie"
            hint="Permet de gérer un solde par usager (encaissements, amendes, frais divers)"
            checked={val('portefeuille_actif') === '1'}
            onChange={() => set('portefeuille_actif', val('portefeuille_actif') === '1' ? '0' : '1')}
          />
        </Section>

        {/* Prêt entre bibliothèques (PEB) */}
        <Section icon={ArrowLeftRight} title="Prêt entre bibliothèques (PEB)">
          <Toggle
            label="Demande de PEB depuis le portail public"
            hint="Affiche un bouton « Demander en prêt entre bibliothèques » sur la fiche d'un document indisponible et la rubrique « Mes demandes PEB » dans le compte lecteur. Le module PEB côté professionnel reste accessible quoi qu'il arrive."
            checked={val('peb_portail_actif') === '1'}
            onChange={() => set('peb_portail_actif', val('peb_portail_actif') === '1' ? '0' : '1')}
          />
        </Section>

        {/* Postes Internet (EPN) */}
        <Section icon={Monitor} title="Postes Internet (EPN)">
          <Toggle
            label="Module Postes Internet (EPN)"
            hint="Gestion des postes internet publics, sessions, réservations et quotas"
            checked={val('kiosk_actif') === '1'}
            onChange={() => set('kiosk_actif', val('kiosk_actif') === '1' ? '0' : '1')}
          />
        </Section>

        {/* Sécurité : Double authentification (OTP e-mail) */}
        <Section icon={ShieldCheck} title="Sécurité : second facteur"
          hint="Exigence par classe de compte. Application d'authentification : l'agent en enrôle une à sa prochaine connexion. Code par courriel : la messagerie doit être réglée et le compte porter une adresse.">
          {([['mfa_exigence_admin_general', 'Administrateurs généraux'],
             ['mfa_exigence_admin_module', 'Administrateurs de module (comptes portant un droit de module)'],
             ['mfa_exigence_agent', 'Agents et bénévoles (comptes sans droit de module)']] as const).map(([cle, libelle]) => (
            <Field key={cle} label={libelle}>
              <select aria-label={libelle} className="input" value={val(cle)} onChange={e => set(cle, e.target.value)}>
                <option value="">selon l'interrupteur général</option>
                <option value="aucun">mot de passe seul</option>
                <option value="courriel">code par courriel</option>
                <option value="totp">application d'authentification</option>
              </select>
            </Field>
          ))}
          <Toggle
            label="Interrupteur général du back-office : code par courriel"
            hint="Impose, à la connexion de tout agent dont la classe ci-dessus suit l'interrupteur, le mot de passe puis un code reçu par e-mail."
            checked={val('mfa_staff_actif') === '1'}
            onChange={() => set('mfa_staff_actif', val('mfa_staff_actif') === '1' ? '0' : '1')}
          />
          <Toggle
            label="Portail public (comptes lecteurs)"
            hint="Impose, à la connexion des usagers sur le portail (numéro d'abonné), un code à usage unique reçu par e-mail."
            checked={val('mfa_patron_actif') === '1'}
            onChange={() => set('mfa_patron_actif', val('mfa_patron_actif') === '1' ? '0' : '1')}
          />
          <Field label="Durée de validité du code" hint="Délai au-delà duquel un code OTP expire">
            <input type="number" min={1} max={60} value={val('mfa_validity_minutes') || '10'}
              onChange={e => set('mfa_validity_minutes', e.target.value)}
              className="input w-24" />
            <span className="text-xs text-gray-400 ml-2">minutes</span>
          </Field>
        </Section>

        {/* Protection des données : durées de conservation */}
        <Section icon={ShieldCheck} title="Protection des données"
          hint="Durées au-delà desquelles un prêt rendu et le journal de circulation cessent de désigner un lecteur">
          <Field label="Conservation du lien entre un prêt rendu et son emprunteur"
            hint="Passé ce délai, le prêt ne désigne plus personne. Les lecteurs qui ont demandé à garder leur historique ne sont pas concernés.">
            <input type="number" min={1} max={120} value={val('retention_prets_mois') || '2'}
              onChange={e => set('retention_prets_mois', e.target.value)}
              className="input w-24" />
            <span className="text-xs text-gray-400 ml-2">mois</span>
          </Field>
          <Field label="Conservation du nom de l'emprunteur dans le journal de circulation"
            hint="Le journal continue de dire ce qui est arrivé à l'exemplaire, sans dire à qui.">
            <input type="number" min={1} max={120} value={val('retention_journal_mois') || '3'}
              onChange={e => set('retention_journal_mois', e.target.value)}
              className="input w-24" />
            <span className="text-xs text-gray-400 ml-2">mois</span>
          </Field>
          <p className="text-xs text-gray-500">
            Les prêts anonymisés restent comptés. Les codes qui décrivent l'emprunteur : catégorie
            de population, composante, niveau d'étude, diplôme, type d'abonnement, tranche d'âge
            sont relevés sur la ligne de prêt au moment de la transaction et survivent à
            l'effacement du lien vers le compte, ce qui permet de produire les statistiques de
            l'année écoulée. Le détail est dans la documentation, à la fiche « Cycle de vie d'une
            donnée de prêt ».
          </p>
        </Section>

        {/* Horaires */}
        <Section icon={Clock} title="Horaires d'ouverture" hint="Utilisés pour le calcul des dates de retour">
          <FieldGroup label="Jours ouvrés">
            <div className="flex gap-2 flex-wrap">
              {JOURS_LABELS.map((label, j) => (
                <button key={j} type="button" onClick={() => toggleJour(j)}
                  className={clsx(
                    'px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors',
                    jours.includes(j)
                      ? 'bg-primary text-white border-primary'
                      : 'bg-white text-gray-500 border-gray-200 hover:border-gray-300'
                  )}>
                  {label}
                </button>
              ))}
            </div>
          </FieldGroup>
          <div className="grid grid-cols-2 gap-4">
            <Field label="Heure d'ouverture">
              <input type="time" value={val('heure_ouverture')} onChange={e => set('heure_ouverture', e.target.value)}
                className="input" />
            </Field>
            <Field label="Heure de fermeture">
              <input type="time" value={val('heure_fermeture')} onChange={e => set('heure_fermeture', e.target.value)}
                className="input" />
            </Field>
          </div>
        </Section>

        {/* Site public & OpenAgenda */}
        <Section icon={Globe} title="Site public">
          <Field label="Nom de la bibliothèque (site public)">
            <input value={val('nom_bibliotheque')} onChange={e => set('nom_bibliotheque', e.target.value)}
              placeholder="ex : Bibliothèque de XYZ" className="input" />
          </Field>
          <Field label="Description courte" hint="Affichée sur la page d'accueil publique">
            <input value={val('site_description')} onChange={e => set('site_description', e.target.value)}
              placeholder="ex : Ouverte à tous les habitants de la commune" className="input" />
          </Field>
          <Field label="Slug OpenAgenda" hint="Dernière partie de l'URL : openagenda.com/mon-agenda">
            <input value={val('openagenda_slug')} onChange={e => set('openagenda_slug', e.target.value)}
              placeholder="ex : quadrisigb" className="input" />
          </Field>
          <Field label="Clé publique OpenAgenda" hint="openagenda.com/settings/profile → Clé publique">
            <input value={val('openagenda_key')} onChange={e => set('openagenda_key', e.target.value)}
              placeholder="••••••••••••••••••••••••••••••••" className="input font-mono" />
          </Field>
        </Section>

        {/* Connecteur Webkiosk */}
        <WebkioskConfig />

        {/* Info catalogue */}
        <Section icon={BookOpen} title="Catalogue">
          <div className="bg-blue-50 border border-blue-100 rounded-lg px-4 py-3 text-sm text-blue-700">
            Le catalogue est commun à tous les sites. Les exemplaires sont localisés par site.
            La gestion des grilles UNIMARC se fait dans <strong>Grilles de saisie</strong>.
          </div>
        </Section>

      </div>
    </div>
  )
}

function WebkioskConfig() {
  const [url, setUrl] = useState('')
  const [key, setKey] = useState('')
  const [status, setStatus] = useState<{ enabled: boolean; url_configured: boolean; key_configured: boolean; url?: string } | null>(null)
  const [saving, setSaving] = useState(false)
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)

  useEffect(() => {
    axios.get('/api/webkiosk/status').then(r => { setStatus(r.data); if (r.data?.url) setUrl(r.data.url) }).catch(() => {})
  }, [])

  const save = async () => {
    setSaving(true); setMsg(null)
    try {
      const r = await axios.post('/api/webkiosk/config', { webkiosk_url: url.trim(), webkiosk_public_key: key.trim() })
      setStatus(s => ({ ...(s || { enabled: false, url_configured: false, key_configured: false }), ...r.data, url: url.trim() }))
      setKey(''); setMsg({ ok: true, text: 'Connecteur Webkiosk enregistré.' })
    } catch (e: any) {
      setMsg({ ok: false, text: e?.response?.data?.detail || "Échec de l'enregistrement." })
    } finally { setSaving(false) }
  }

  return (
    <Section icon={Monitor} title="Connecteur Webkiosk (réservation de postes)"
      hint={status?.enabled ? 'configuré' : 'non configuré'}>
      <Field label="URL de l'instance Webkiosk" hint="Adresse de l'instance Aesis Webkiosk (https://…)">
        <input value={url} onChange={e => setUrl(e.target.value)} placeholder="https://webkiosk.exemple.fr" className="input" />
      </Field>
      <Field label="Clé publique RSA (PEM)" hint={status?.key_configured ? 'Une clé est déjà enregistrée : laissez vide pour la conserver, ou collez-en une nouvelle.' : 'Collez la clé publique fournie par l\'instance Webkiosk.'}>
        <textarea value={key} onChange={e => setKey(e.target.value)} rows={4}
          placeholder={'-----BEGIN PUBLIC KEY-----\n…\n-----END PUBLIC KEY-----'}
          className="input font-mono text-xs" />
      </Field>
      {msg && <p className={clsx('text-xs', msg.ok ? 'text-green-600' : 'text-red-600')}>{msg.text}</p>}
      <button onClick={save} disabled={saving || !url.trim() || (!key.trim() && !status?.key_configured)}
        className="px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">
        {saving ? 'Enregistrement…' : 'Enregistrer le connecteur'}
      </button>
    </Section>
  )
}

function Section({ icon: Icon, title, hint, children }: { icon: any; title: string; hint?: string; children: React.ReactNode }) {
  return (
    <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
      <div className="px-5 py-3.5 border-b border-gray-100 flex items-center gap-2">
        <Icon size={15} className="text-primary"/>
        <span className="text-sm font-semibold text-gray-800">{title}</span>
        {hint && <span className="text-xs text-gray-400 ml-1"> : {hint}</span>}
      </div>
      <div className="p-5 space-y-4">{children}</div>
    </div>
  )
}

function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <div>
      <label className="block">
        <span className="text-xs font-medium text-gray-600 block mb-1">
          {label}{hint && <span className="text-gray-400 font-normal ml-1"> : {hint}</span>}
        </span>
        {children}
      </label>
    </div>
  )
}

/** Variante pour un ensemble de commandes : la mention titre le groupe, elle ne titre pas un champ. */
function FieldGroup({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  const uid = useId()
  return (
    <div role="group" aria-labelledby={uid}>
      <span id={uid} className="text-xs font-medium text-gray-600 block mb-1">
        {label}{hint && <span className="text-gray-400 font-normal ml-1"> : {hint}</span>}
      </span>
      {children}
    </div>
  )
}

function Toggle({ label, hint, checked, onChange }: { label: string; hint?: string; checked: boolean; onChange: () => void }) {
  return (
    <div className="flex items-start justify-between gap-4">
      <div>
        <p className="text-sm font-medium text-gray-700">{label}</p>
        {hint && <p className="text-xs text-gray-400 mt-0.5">{hint}</p>}
      </div>
      <button type="button" onClick={onChange}
        role="switch" aria-checked={checked} aria-label={label}
        className={clsx(
          'relative shrink-0 w-10 h-5 rounded-full transition-colors mt-0.5',
          checked ? 'bg-primary' : 'bg-gray-200'
        )}>
        <span className={clsx(
          'absolute top-0.5 w-4 h-4 bg-white rounded-full shadow transition-transform',
          checked ? 'translate-x-5' : 'translate-x-0.5'
        )}/>
      </button>
    </div>
  )
}
