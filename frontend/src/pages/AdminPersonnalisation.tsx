import { demander, notifier } from '../lib/dialogue'
import { useState, useEffect, useId } from 'react'
import axios from 'axios'
import { clsx } from 'clsx'
import { Palette, Type, Image as ImageIcon, Layout, Check, RefreshCw, Sparkles, RotateCcw, Share2, Languages, MapPin } from 'lucide-react'

const SOCIAL_FIELDS: { key: string; label: string; placeholder: string; hint?: string }[] = [
  { key: 'social_facebook',  label: 'Facebook',  placeholder: 'https://www.facebook.com/votre-page' },
  { key: 'social_x',         label: 'X (Twitter)', placeholder: 'https://x.com/votre-compte' },
  { key: 'social_instagram', label: 'Instagram', placeholder: 'https://www.instagram.com/votre-compte' },
  { key: 'social_linkedin',  label: 'LinkedIn',  placeholder: 'https://www.linkedin.com/company/votre-page' },
  { key: 'social_youtube',   label: 'YouTube',   placeholder: 'https://www.youtube.com/@votre-chaine' },
  { key: 'social_pinterest', label: 'Pinterest', placeholder: 'https://www.pinterest.fr/votre-compte' },
  { key: 'social_mastodon',  label: 'Mastodon',  placeholder: 'https://mastodon.social/@votre-compte', hint: 'Inclure le nom de l\'instance dans l\'URL.' },
  { key: 'social_bluesky',   label: 'Bluesky',   placeholder: 'https://bsky.app/profile/handle.bsky.social' },
]

interface ParamMap { [cle: string]: { valeur: string; description: string } }

const POLICES = [
  'Inter',
  'Roboto',
  'Open Sans',
  'Montserrat',
  'Lato',
  'Poppins',
  'Raleway',
  'Source Sans 3',
  'Nunito',
  'Work Sans',
]

const STYLE_PRESETS = [
  { value: 'doux',       label: 'Arrondi (défaut)', help: 'Coins 12/16/20 px : look contemporain' },
  { value: 'equilibre',  label: 'Équilibré',        help: 'Coins 8/12/16 px : sobre' },
  { value: 'net',        label: 'Net',              help: 'Coins 4/6/8 px : look plus structuré' },
]

const SHADOW_PRESETS = [
  { value: 'doux',    label: 'Douces (défaut)', help: 'Ombres subtiles dans la teinte primaire' },
  { value: 'marque',  label: 'Marquées',         help: 'Ombres neutres plus ancrées' },
  { value: 'aucune',  label: 'Aucune',           help: 'Interface plate sans profondeur' },
]

const DENSITY_PRESETS = [
  { value: 'confortable', label: 'Confortable (défaut)', help: 'Taille de base 16 px' },
  { value: 'compacte',    label: 'Compacte',              help: 'Réduction globale à 14 px : plus d\'info à l\'écran' },
]

/** Valeurs de référence pour le reset usine. Miroir des seeds dans init_db.py. */
const DEFAULTS: Record<string, string> = {
  couleur_primaire: '#1D6A96',
  couleur_accent:   '',
  police_sans:      'Inter',
  logo_url:         '',
  favicon_url:      '',
  banniere_url:     '',
  header_html:      '',
  footer_html:      '',
  style_preset:     'doux',
  shadow_preset:    'doux',
  density_preset:   'confortable',
  entete_disposition: 'gauche',
  accueil_disposition: 'blocs,articles,nouveautes,carte',
  css_personnalise: '',
  carte_fond_url:            '',
  carte_fond_attribution:    '',
  adresse_completion_active: '1',
  adresse_completion_url:    '',
}

const KEYS = Object.keys(DEFAULTS)

export default function AdminPersonnalisation() {
  const [params, setParams] = useState<ParamMap>({})
  const [dirty, setDirty] = useState<Record<string, string>>({})
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [nomPolice, setNomPolice] = useState('')

  useEffect(() => {
    axios.get('/api/parametres').then(r => { setParams(r.data); setLoading(false) }).catch(() => setLoading(false))
  }, [])

  const val = (cle: string) => dirty[cle] ?? params[cle]?.valeur ?? ''
  const set = (cle: string, v: string) => setDirty(d => ({ ...d, [cle]: v }))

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
        Object.entries(dirty).forEach(([k, v]) => { next[k] = { ...next[k], valeur: v, description: next[k]?.description || '' } })
        return next
      })
      setDirty({})
      setSaved(true)
      setTimeout(() => setSaved(false), 2500)
    } finally {
      setSaving(false)
    }
  }

  async function deposerPolice(e: React.ChangeEvent<HTMLInputElement>) {
    const fichier = e.target.files?.[0]
    e.target.value = ''
    if (!fichier) return
    const corps = new FormData()
    corps.append('file', fichier)
    try {
      const r = await axios.post('/api/admin/portail/police', corps, { params: { nom: nomPolice.trim() } })
      setParams(p => ({ ...p, police_fichier_nom: { valeur: r.data.nom, description: '' }, police_fichier_url: { valeur: r.data.url, description: '' } }))
      set('police_sans', r.data.nom)
      setNomPolice('')
      notifier('Police déposée : enregistrez pour l\'appliquer.', 'succes')
    } catch (err: any) {
      notifier(err?.response?.data?.detail || 'Le dépôt de la police a échoué.', 'erreur')
    }
  }

  async function resetUsine() {
    const ok = await demander("Remettre tous les paramètres de personnalisation à leur valeur d'usine ? Cette action ne peut pas être annulée.", 'Remettre à zéro')
    if (!ok) return
    setSaving(true)
    try {
      await Promise.all(
        Object.entries(DEFAULTS).map(([cle, valeur]) =>
          axios.put(`/api/parametres/${cle}`, { valeur })
        )
      )
      setParams(p => {
        const next = { ...p }
        Object.entries(DEFAULTS).forEach(([k, v]) => { next[k] = { ...next[k], valeur: v, description: next[k]?.description || '' } })
        return next
      })
      setDirty({})
      setSaved(true)
      setTimeout(() => setSaved(false), 2500)
    } finally {
      setSaving(false)
    }
  }

  if (loading) return <div className="p-8 text-gray-400 text-sm">Chargement…</div>

  const hasDirty = Object.keys(dirty).some(k => KEYS.includes(k))
  const couleur = val('couleur_primaire') || '#1D6A96'
  const police = val('police_sans') || 'Inter'
  const policeCharte = val('police_fichier_nom')

  return (
    <div className="p-8 max-w-2xl">
      <div className="flex items-center justify-between mb-8">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
            <Palette size={22} className="text-primary" /> Personnalisation du site public
          </h1>
          <p className="text-sm text-gray-400 mt-0.5">Couleurs, typographie, logo et contenus additionnels</p>
        </div>
        <div className="flex items-center gap-2">
          <button onClick={resetUsine} disabled={saving}
            className="flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-medium text-gray-500 hover:text-red-600 hover:bg-red-50 transition-colors"
            title="Remettre tous les réglages à leur valeur par défaut">
            <RotateCcw size={13} /> Réglages d'origine
          </button>
          <button onClick={save} disabled={!hasDirty || saving}
            className={clsx(
              'flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-all',
              saved ? 'bg-green-500 text-white' :
              hasDirty ? 'bg-primary text-white hover:bg-primary/90' :
              'bg-gray-100 text-gray-400 cursor-not-allowed'
            )}>
            {saving ? <RefreshCw size={14} className="animate-spin" /> : <Check size={14} />}
            {saved ? 'Enregistré !' : 'Enregistrer'}
          </button>
        </div>
      </div>

      <div className="space-y-6">

        {/* Palette */}
        <Section icon={Palette} title="Palette de couleurs">
          <Field label="Couleur principale" hint="Impacte header, boutons, liens actifs">
            <div className="flex items-center gap-3">
              <input type="color" value={couleur}
                onChange={e => set('couleur_primaire', e.target.value)}
                className="w-12 h-10 rounded-lg border border-gray-200 cursor-pointer" />
              <input type="text" value={couleur}
                onChange={e => set('couleur_primaire', e.target.value)}
                pattern="^#[0-9A-Fa-f]{6}$"
                className="input font-mono text-sm w-32" />
              <div className="flex-1 flex items-center gap-2">
                <div className="flex-1 h-10 rounded-lg border border-gray-200 flex items-center px-4 text-white text-sm font-medium"
                     style={{ background: couleur }}>
                  Aperçu bouton primaire
                </div>
              </div>
            </div>
          </Field>
          <Field label="Couleur d'accent" hint="Filet de l'en-tête et du pied de page, marques de mise en valeur. Vide : couleur principale">
            <div className="flex items-center gap-3">
              <input type="color" value={val('couleur_accent') || '#ffffff'}
                onChange={e => set('couleur_accent', e.target.value)}
                className="w-12 h-10 rounded-lg border border-gray-200 cursor-pointer" />
              <input type="text" value={val('couleur_accent')}
                onChange={e => set('couleur_accent', e.target.value)}
                placeholder="#____"
                className="input font-mono text-sm w-32" />
            </div>
          </Field>
        </Section>

        {/* Typographie */}
        <Section icon={Type} title="Typographie">
          <Field label="Police principale" hint="Servie par l'application : le navigateur du lecteur n'appelle aucun site tiers">
            <div className="space-y-2">
              <select value={police} onChange={e => set('police_sans', e.target.value)} className="input">
                {POLICES.map(p => <option key={p} value={p}>{p}</option>)}
                {policeCharte && <option value={policeCharte}>{policeCharte} (police de la charte)</option>}
              </select>
              <div className="flex flex-wrap items-center gap-2">
                <input type="text" value={nomPolice} onChange={e => setNomPolice(e.target.value)} aria-label="Nom de la police de la charte"
                  placeholder="Nom de la police de la charte" className="input flex-1" />
                <label className={clsx('px-3 py-2 rounded-lg text-xs font-medium', nomPolice.trim() ? 'bg-gray-100 text-gray-700 cursor-pointer hover:bg-gray-200' : 'bg-gray-50 text-gray-400')}>
                  Déposer le fichier (WOFF2, WOFF, TTF, OTF)
                  <input type="file" accept=".woff2,.woff,.ttf,.otf" className="hidden" disabled={!nomPolice.trim()} onChange={deposerPolice} />
                </label>
              </div>
              <div className="mt-2 p-3 rounded-lg bg-gray-50 border border-gray-100 text-sm"
                   style={{ fontFamily: `"${police}", system-ui, sans-serif` }}>
                Exemple d'aperçu : Portez ce vieux whisky au juge blond qui fume 0123456789
              </div>
            </div>
          </Field>
        </Section>

        {/* Apparence globale : presets */}
        <Section icon={Sparkles} title="Apparence globale" hint="Presets cohérents, appliqués immédiatement sur tout le site public">
          <FieldGroup label="Style des arrondis" hint="Rayon des boutons, cards et champs">
            <PresetSelect options={STYLE_PRESETS} value={val('style_preset') || 'doux'}
              onChange={v => set('style_preset', v)} />
          </FieldGroup>
          <FieldGroup label="Intensité des ombres" hint="Profondeur visuelle des cartes et boutons">
            <PresetSelect options={SHADOW_PRESETS} value={val('shadow_preset') || 'doux'}
              onChange={v => set('shadow_preset', v)} />
          </FieldGroup>
          <FieldGroup label="Densité de l'interface" hint="Taille globale : le mode compact réduit tout de 12 %">
            <PresetSelect options={DENSITY_PRESETS} value={val('density_preset') || 'confortable'}
              onChange={v => set('density_preset', v)} />
          </FieldGroup>
        </Section>

        {/* Disposition */}
        <Section icon={Sparkles} title="Disposition des éléments" hint="Position du logo, ordre des sections de l'accueil, feuille de style de la charte">
          <Field label="Position du logo dans l'en-tête">
            <select value={val('entete_disposition') || 'gauche'} onChange={e => set('entete_disposition', e.target.value)} className="input">
              <option value="gauche">À gauche, le menu à sa suite</option>
              <option value="centre">Centré, le menu en dessous</option>
              <option value="droite">À droite, le menu à gauche</option>
            </select>
          </Field>
          <Field label="Sections de l'accueil, dans l'ordre d'affichage" hint="Sections possibles, séparées par des virgules : blocs, articles, coups-de-coeur, nouveautes, carte. Retirer un nom masque la section.">
            <input value={val('accueil_disposition')} onChange={e => set('accueil_disposition', e.target.value)} className="input" />
          </Field>
          <Field label="Feuille de style de la charte" hint="Règles CSS ajoutées au portail. Le navigateur n'y suit ni @import ni adresse extérieure.">
            <textarea rows={5} value={val('css_personnalise')} onChange={e => set('css_personnalise', e.target.value)} className="input font-mono text-xs" />
          </Field>
        </Section>

        {/* Identité visuelle */}
        <Section icon={ImageIcon} title="Identité visuelle">
          <Field label="URL du logo" hint="Affiché dans le header du site public (PNG/SVG transparent recommandé)">
            <input value={val('logo_url')} onChange={e => set('logo_url', e.target.value)}
              placeholder="https://…" className="input" />
            {val('logo_url') && (
              <img src={val('logo_url')} alt="Aperçu logo"
                className="mt-2 h-12 object-contain rounded border border-gray-100 bg-gray-50 px-2" />
            )}
          </Field>
          <Field label="URL du favicon" hint="Idéalement 32×32 px ou SVG">
            <input value={val('favicon_url')} onChange={e => set('favicon_url', e.target.value)}
              placeholder="https://…" className="input" />
            {val('favicon_url') && (
              <img src={val('favicon_url')} alt="Aperçu favicon"
                className="mt-2 h-8 w-8 object-contain rounded border border-gray-100 bg-gray-50" />
            )}
          </Field>
          <Field label="URL de la bannière d'accueil" hint="Image large affichée en haut de la page d'accueil (optionnel)">
            <input value={val('banniere_url')} onChange={e => set('banniere_url', e.target.value)}
              placeholder="https://…" className="input" />
            {val('banniere_url') && (
              <img src={val('banniere_url')} alt="Aperçu bannière"
                className="mt-2 h-24 w-full object-cover rounded border border-gray-100 bg-gray-50" />
            )}
          </Field>
        </Section>

        {/* Réseaux sociaux */}
        <Section icon={Share2} title="Réseaux sociaux" hint="Les boutons n'apparaissent dans le pied de page du site public que si une URL est renseignée">
          {SOCIAL_FIELDS.map(f => {
            const v = val(f.key)
            const valid = !v || /^https?:\/\//i.test(v)
            return (
              <Field key={f.key} label={f.label} hint={f.hint}>
                <input value={v} onChange={e => set(f.key, e.target.value)}
                  placeholder={f.placeholder}
                  className={clsx('input', !valid && 'border-amber-300 focus:ring-amber-200')} />
                {!valid && (
                  <p className="text-xs text-amber-600 mt-1">L'URL doit commencer par <code>http://</code> ou <code>https://</code>.</p>
                )}
              </Field>
            )
          })}
        </Section>

        {/* Traduction automatique (Google Translate) */}
        <Section icon={Languages} title="Traduction automatique" hint="Widget Google Translate dans le pied de page : réservé aux organismes non-commerciaux (établissements éducatifs, gouvernementaux, ONG)">
          <Field label="Activer la traduction automatique">
            <span className="flex items-center gap-2 text-sm text-gray-700">
              <input type="checkbox"
                checked={val('google_translate_actif') === '1'}
                onChange={e => set('google_translate_actif', e.target.checked ? '1' : '0')} />
              Afficher un sélecteur de langue alimenté par Google Translate dans le pied de page du site public
            </span>
            <p className="text-xs text-gray-500 mt-2">
              Le contenu institutionnel critique (mentions légales, présentation, charte) gagne à être traduit manuellement (depuis l'écran <em>Pages &amp; menu</em>, bouton « Créer une version English » dans les réglages d'une page). Le widget Google complète sur les pages éditoriales longues.
            </p>
            <p className="text-xs text-gray-500">
              Conditions d'utilisation Google : depuis 2020, le widget est réservé aux organismes non-commerciaux (universités, BU, collectivités, ONG, sites éducatifs ou de recherche). Cocher cette case n'a de valeur juridique que si votre établissement entre dans ce périmètre.
            </p>
          </Field>
          <Field label="Langues proposées" hint="Codes ISO séparés par des virgules. Vide = toutes les langues Google Translate (~130).">
            <input value={val('google_translate_languages')}
              onChange={e => set('google_translate_languages', e.target.value)}
              placeholder="fr,en,es,de,it,nl,ar,zh-CN,pt,ru"
              className="input font-mono text-xs" />
          </Field>
        </Section>

        <Section icon={MapPin} title="Cartes et adresses"
          hint="Ce que le navigateur de vos lecteurs a le droit de joindre">
          <Field label="Fond de plan des cartes"
            hint="Gabarit de tuiles, par exemple https://tuiles.ma-collectivite.fr/{z}/{x}/{y}.png">
            <input value={val('carte_fond_url')}
              onChange={e => set('carte_fond_url', e.target.value)}
              placeholder="Vide : aucune tuile extérieure n'est chargée"
              className="input font-mono text-xs" />
            <p className="text-xs text-gray-500 mt-2">
              Tant que ce champ est vide, les cartes du site public s'affichent sur un canevas neutre : quadrillage des degrés, échelle métrique et repères des sites. Les positions et les distances restent lisibles, et le navigateur du lecteur ne joint aucun domaine extérieur. Renseignez ici le serveur de tuiles de votre collectivité, ou celui d'un fournisseur avec lequel vous avez contracté, pour retrouver un fond cartographique complet.
            </p>
          </Field>
          <Field label="Mention du fournisseur de fond de plan"
            hint="Affichée dans le coin de la carte. La plupart des fournisseurs l'exigent.">
            <input value={val('carte_fond_attribution')}
              onChange={e => set('carte_fond_attribution', e.target.value)}
              placeholder="© Nom du fournisseur"
              className="input text-sm" />
          </Field>
          <Field label="Propositions d'adresses à la saisie">
            <span className="flex items-center gap-2 text-sm text-gray-700">
              <input type="checkbox"
                checked={val('adresse_completion_active') !== '0'}
                onChange={e => set('adresse_completion_active', e.target.checked ? '1' : '0')} />
              Proposer des adresses normalisées pendant la saisie, dans la fiche lecteur et dans l'espace personnel
            </span>
            <p className="text-xs text-gray-500 mt-2">
              L'appel au service de normalisation part du serveur de la bibliothèque, jamais du navigateur : le service ne voit ni le lecteur, ni l'agent. Décocher laisse la saisie entièrement libre, sans proposition.
            </p>
          </Field>
          <Field label="Service de normalisation d'adresses"
            hint="Vide : Base Adresse Nationale (service public français).">
            <input value={val('adresse_completion_url')}
              onChange={e => set('adresse_completion_url', e.target.value)}
              placeholder="https://api-adresse.data.gouv.fr/search/"
              className="input font-mono text-xs" />
          </Field>
        </Section>

        {/* Contenus additionnels */}
        <Section icon={Layout} title="Contenus additionnels (HTML libre)" hint="Injectés dans le header et le footer">
          <Field label="Header additionnel" hint="Liens mairie, partenaires, bandeau d'information…">
            <textarea value={val('header_html')} onChange={e => set('header_html', e.target.value)}
              rows={4}
              placeholder={'<div class="text-xs text-gray-500">Service de la Ville de XXX : <a href="…">retour mairie</a></div>'}
              className="input font-mono text-xs" />
          </Field>
          <Field label="Footer additionnel" hint="Mentions complémentaires, logos de partenaires, crédits…">
            <textarea value={val('footer_html')} onChange={e => set('footer_html', e.target.value)}
              rows={6}
              placeholder={'<p>Direction des Affaires Culturelles<br>Place de la République, 59000 XXX</p>'}
              className="input font-mono text-xs" />
          </Field>
          <div className="bg-amber-50 border border-amber-100 rounded-lg px-4 py-3 text-xs text-amber-700">
            Attention : le HTML injecté n'est pas assaini. Ne collez que du contenu maîtrisé (pas de saisie utilisateur).
          </div>
        </Section>

      </div>
    </div>
  )
}

function Section({ icon: Icon, title, hint, children }: { icon: any; title: string; hint?: string; children: React.ReactNode }) {
  return (
    <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
      <div className="px-5 py-3.5 border-b border-gray-100 flex items-center gap-2">
        <Icon size={15} className="text-primary" />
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

interface PresetOption { value: string; label: string; help: string }

function PresetSelect({ options, value, onChange }: { options: PresetOption[]; value: string; onChange: (v: string) => void }) {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
      {options.map(opt => (
        <button key={opt.value} type="button" onClick={() => onChange(opt.value)}
          className={clsx(
            'text-left border rounded-lg p-3 transition-all',
            value === opt.value
              ? 'border-primary bg-primary/5 ring-2 ring-primary/30'
              : 'border-gray-200 hover:border-gray-300 bg-white'
          )}>
          <div className={clsx('text-sm font-medium', value === opt.value ? 'text-primary' : 'text-gray-800')}>
            {opt.label}
          </div>
          <div className="text-xs text-gray-500 mt-0.5 leading-snug">{opt.help}</div>
        </button>
      ))}
    </div>
  )
}
