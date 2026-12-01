import { useState, useEffect, useId } from 'react'
import { demander, notifier } from '../lib/dialogue'
import { messageErreur, useLignesBudgetaires } from '../lib/acquisitions'
import { useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { exemplairesApi, api, Exemplaire } from '../lib/api'
import { useSite } from '../contexts/SiteContext'
import { Plus, Trash2, Edit, Save, X, Package, CheckCircle2, Clock, AlertTriangle, XCircle, BookOpen, BookmarkPlus, Tag, ChevronDown, ChevronRight, History, ArrowRightLeft, RotateCcw, ArrowRight, ArrowDownLeft, UserX, Gauge, MapPin } from 'lucide-react'
import { clsx } from 'clsx'
import axios from 'axios'
import { dateFr, montantFr } from '../lib/format'
import { deplacementEnCours, mentionDeplacement, libelleTypeCote } from '../lib/localisation_exemplaire'
import type { TypeCote } from '../lib/localisation_exemplaire'
import { useStatutsExemplaire, useValeursExemplaire } from '../hooks/useStatutsExemplaire'

/** Une des trois zones locales, telle que l'établissement l'a paramétrée. */
interface ZoneLocale {
  numero: 1 | 2 | 3
  libelle: string
  aide: string
  actif: boolean
  valeurs: { id: number; valeur: string; ordre: number; actif: number }[]
}

/** Systèmes de cotation et zones locales : deux référentiels lus par plusieurs écrans. */
export function useTypesCote() {
  return useQuery<TypeCote[]>({
    queryKey: ['types-cote'],
    queryFn: () => axios.get('/api/exemplaires/refs/types-cote').then(r => r.data),
    staleTime: 5 * 60 * 1000,
  })
}

export function useZonesLocales() {
  return useQuery<ZoneLocale[]>({
    queryKey: ['zones-locales-exemplaire'],
    queryFn: () => axios.get('/api/zones-locales-exemplaire').then(r => r.data),
    staleTime: 5 * 60 * 1000,
  })
}

// Apparence des statuts que le logiciel connaît ; ceux de l'établissement prennent un badge neutre.
const APPARENCE_STATUT: Record<string, { color: string; icon: typeof CheckCircle2 }> = {
  disponible:    { color: 'text-green-600 bg-green-50',   icon: CheckCircle2 },
  pretee:        { color: 'text-blue-600 bg-blue-50',     icon: BookOpen },
  reservee:      { color: 'text-amber-600 bg-amber-50',   icon: Clock },
  en_traitement: { color: 'text-purple-600 bg-purple-50', icon: Package },
  perdue:        { color: 'text-red-600 bg-red-50',       icon: AlertTriangle },
  desherbee:     { color: 'text-gray-400 bg-gray-50',     icon: XCircle },
}
const APPARENCE_NEUTRE = { color: 'text-gray-600 bg-gray-100', icon: Package }

const emptyForm = (): Partial<Exemplaire> => ({
  code_barres: '',
  cote: '',
  // Laissé vide : l'API pose le système de cotation réglé sur la bibliothèque.
  cote_type: '',
  localisation: '',
  localisation_temporaire: '',
  localisation_temporaire_fin: '',
  zone_locale_1: '',
  zone_locale_2: '',
  zone_locale_3: '',
  section: '',
  type_doc: '',
  statut: 'disponible',
  pret_possible: true,
  reservable: true,
  etat_physique: 4,
  flottant: false,
  fonds_id: null as number | null,
  date_acquisition: new Date().toISOString().split('T')[0],
  prix: undefined,
  mode_acquisition: 'achat',
  origine_acquisition: '',
  nouveaute: false,
  note: '',
  note_interne: '',
})

function StatutBadge({ statut }: { statut: Exemplaire['statut'] }) {
  const { libelle } = useStatutsExemplaire()
  const s = APPARENCE_STATUT[statut] ?? APPARENCE_NEUTRE
  const Icon = s.icon
  return (
    <span className={clsx('inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded-full font-medium', s.color)}>
      <Icon size={11} />
      {libelle(statut)}
    </span>
  )
}

export function ExemplaireForm({
  initial,
  onSave,
  onCancel,
  saving,
  refsLoc = [],
  sites = [],
  initialTab = 'desc',
}: {
  initial: Partial<Exemplaire>
  onSave: (data: Partial<Exemplaire>) => void
  onCancel: () => void
  saving: boolean
  refsLoc?: { id: number; section: string; localisation: string }[]
  sites?: { id: number; nom: string }[]
  initialTab?: 'desc' | 'gestion'
}) {
  const uid = useId()
  const [form, setForm] = useState<Partial<Exemplaire>>(initial)
  const set = (k: keyof Exemplaire, v: unknown) => setForm(f => ({ ...f, [k]: v }))
  const noticeId = (initial as any).notice_id as number | undefined
  const { data: fournisseurs = [] } = useQuery<any[]>({ queryKey: ['acq-fournisseurs'], queryFn: () => axios.get('/api/acquisitions/fournisseurs').then(r => r.data).catch(() => []) })
  const enveloppes = useLignesBudgetaires()
  const setg = (k: string, v: unknown) => setForm(f => ({ ...f, [k]: v }))
  const [ftab, setFtab] = useState<'desc' | 'gestion'>(initialTab)
  const g = form as any
  const sections = [...new Set(refsLoc.map(r => r.section))].sort()
  const { data: codesPilon = [] } = useQuery({ queryKey: ['codes-pilon'], queryFn: () => exemplairesApi.codesPilon() })
  const localisations = refsLoc.filter(r => r.section === form.section).map(r => r.localisation).sort()
  const { data: typesCote = [] } = useTypesCote()
  const { data: zonesLocales = [] } = useZonesLocales()
  // Toutes les localisations connues du site servent de séjour provisoire : une
  // vitrine ou une salle surveillée figure déjà au référentiel des lieux.
  const lieuxProvisoires = [...new Set(refsLoc.map(r => r.localisation))].sort()
  const { actifs: statutsActifs } = useStatutsExemplaire()
  const codesGestion = useValeursExemplaire('gestion').filter(v => v.actif || v.code === form.code_gestion)
  // Une bibliothèque à préfixe numérote seule : le champ annonce le prochain code.
  const { data: prochainCode } = useQuery<{ code_barres: string | null }>({
    queryKey: ['prochain-code-barres', form.site_id],
    queryFn: () => axios.get('/api/reseau/code-barres/prochain', { params: { site_id: form.site_id } }).then(r => r.data),
    enabled: !!form.site_id && !initial?.id,
  })

  return (
    <div className="border border-primary/20 rounded-xl p-5 bg-primary/5 space-y-4">
      <div className="flex gap-1 border-b border-gray-200 -mt-1">
        {(['desc', 'gestion'] as const).map(t => (
          <button key={t} type="button" onClick={() => setFtab(t)}
            className={clsx("px-3 py-1.5 text-sm font-medium border-b-2 -mb-px",
              ftab === t ? "border-primary text-primary" : "border-transparent text-gray-400 hover:text-gray-600")}>
            {t === 'desc' ? 'Description' : 'Gestion'}
          </button>
        ))}
      </div>
      <div className={ftab === 'desc' ? 'space-y-4' : 'hidden'}>
      <div className="grid grid-cols-2 gap-3">
        <div className="col-span-2">
          <label htmlFor={`${uid}-1`} className="text-xs font-medium text-gray-500 block mb-1">Bibliothèque *</label>
          <select id={`${uid}-1`} value={form.site_id ?? ''} onChange={e => set('site_id' as any, e.target.value ? Number(e.target.value) : undefined)}
            className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary">
            <option value="">Choisir la bibliothèque</option>
            {sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor={`${uid}-2`} className="text-xs font-medium text-gray-500 block mb-1">Code-barres</label>
          <input id={`${uid}-2`} value={form.code_barres ?? ''} onChange={e => set('code_barres', e.target.value)}
            placeholder={prochainCode?.code_barres ? `${prochainCode.code_barres} (automatique)` : undefined}
            className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary font-mono" />
        </div>
        <div>
          <label htmlFor={`${uid}-3`} className="text-xs font-medium text-gray-500 block mb-1">Cote</label>
          <div className="flex gap-1.5">
            <input id={`${uid}-3`} value={form.cote ?? ''} onChange={e => set('cote', e.target.value)}
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
            {noticeId && (
              <button type="button" title="Proposer une cote d'après la notice" onClick={async () => {
                try {
                  const r = await axios.get('/api/catalogue/proposer-cote', { params: { notice_id: noticeId, section: form.section ?? '' } }).then(x => x.data)
                  if (r.cote) set('cote', r.cote); else notifier("La notice ne donne pas d'élément pour cette règle.", 'info')
                } catch (e) { notifier(messageErreur(e), 'erreur') }
              }} className="px-2 border border-gray-200 rounded-lg text-xs text-gray-600 hover:bg-gray-50 shrink-0">Proposer</button>
            )}
          </div>
        </div>
        <div>
          <label htmlFor={`${uid}-cote-type`} className="text-xs font-medium text-gray-500 block mb-1">Type de cote</label>
          <select id={`${uid}-cote-type`} value={form.cote_type ?? ''} onChange={e => set('cote_type', e.target.value)}
            className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary">
            <option value="">Système de la bibliothèque</option>
            {typesCote.map(t => <option key={t.code} value={t.code}>{t.libelle}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor={`${uid}-section`} className="text-xs font-medium text-gray-500 block mb-1">Section</label>
          {sections.length > 0 ? (
            <select id={`${uid}-section`} value={form.section ?? ''} onChange={e => { set('section', e.target.value); set('localisation', '') }}
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary">
              <option value="">Choisir</option>
              {sections.map(s => <option key={s} value={s}>{s}</option>)}
            </select>
          ) : (
            <input id={`${uid}-section`} value={form.section ?? ''} onChange={e => set('section', e.target.value)}
              placeholder="ex: Romans adultes"
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
          )}
        </div>
        <div>
          <label htmlFor={`${uid}-localisation`} className="text-xs font-medium text-gray-500 block mb-1">Localisation</label>
          {localisations.length > 0 ? (
            <select id={`${uid}-localisation`} value={form.localisation ?? ''} onChange={e => set('localisation', e.target.value)}
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary">
              <option value="">Choisir</option>
              {localisations.map(l => <option key={l} value={l}>{l}</option>)}
            </select>
          ) : (
            <input id={`${uid}-localisation`} value={form.localisation ?? ''} onChange={e => set('localisation', e.target.value)}
              placeholder="ex: Salle principale"
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
          )}
        </div>
        <div className="col-span-2 rounded-lg border border-amber-200/70 bg-amber-50/40 p-3">
          <p className="text-xs font-semibold text-amber-700 flex items-center gap-1.5 mb-2">
            <MapPin size={12} /> Déplacement provisoire
          </p>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor={`${uid}-loc-temp`} className="text-xs font-medium text-gray-500 block mb-1">Localisation temporaire</label>
              <input id={`${uid}-loc-temp`} list={`${uid}-lieux`} value={form.localisation_temporaire ?? ''}
                onChange={e => set('localisation_temporaire', e.target.value)}
                placeholder="ex: Exposition, salle surveillée, réserve"
                className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
              <datalist id={`${uid}-lieux`}>
                {lieuxProvisoires.map(l => <option key={l} value={l} />)}
              </datalist>
            </div>
            <div>
              <label htmlFor={`${uid}-loc-temp-fin`} className="text-xs font-medium text-gray-500 block mb-1">Retour prévu le</label>
              <input id={`${uid}-loc-temp-fin`} type="date" value={(form.localisation_temporaire_fin ?? '').slice(0, 10)}
                onChange={e => set('localisation_temporaire_fin', e.target.value)}
                className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
            </div>
          </div>
          <p className="text-[11px] text-gray-500 mt-2">
            {form.localisation_temporaire
              ? `Le catalogue public envoie le lecteur en ${form.localisation_temporaire}. ${form.localisation_temporaire_fin
                  ? `L'exemplaire regagne ${form.localisation || 'sa localisation'} le lendemain du ${dateFr(form.localisation_temporaire_fin)}.`
                  : 'Sans date de retour, il y restera jusqu’à ce que vous effaciez ce champ.'}`
              : 'La localisation permanente reste inscrite ci-dessus : renseignez ici le lieu où le document se trouve pendant son séjour.'}
          </p>
        </div>
        <div>
          <label htmlFor={`${uid}-4`} className="text-xs font-medium text-gray-500 block mb-1">Statut</label>
          <select id={`${uid}-4`} value={form.statut} onChange={e => set('statut', e.target.value)}
            className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary">
            {statutsActifs.map(s => <option key={s.code} value={s.code}>{s.libelle}</option>)}
          </select>
        </div>
        {form.statut === 'desherbee' && (
          <div>
            <label htmlFor={`${uid}-5`} className="text-xs font-medium text-gray-500 block mb-1">Code de pilon</label>
            <select id={`${uid}-5`} value={form.motif_pilon ?? ''} onChange={e => set('motif_pilon', e.target.value)}
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary">
              <option value="">Motif</option>
              {codesPilon.map(c => <option key={c} value={c}>{c}</option>)}
            </select>
          </div>
        )}
        <div>
          <label htmlFor={`${uid}-6`} className="text-xs font-medium text-gray-500 block mb-1">Type de document</label>
          <input id={`${uid}-6`} value={form.type_doc ?? ''} onChange={e => set('type_doc', e.target.value)}
            placeholder="ex: Roman, BD, CD..."
            className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
        </div>
        <div>
          <label htmlFor={`${uid}-7`} className="text-xs font-medium text-gray-500 block mb-1">Date d'acquisition</label>
          <input id={`${uid}-7`} type="date" value={form.date_acquisition ?? ''} onChange={e => set('date_acquisition', e.target.value)}
            className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
        </div>
        <div>
          <label htmlFor={`${uid}-8`} className="text-xs font-medium text-gray-500 block mb-1">Prix d'achat (€)</label>
          <input id={`${uid}-8`} type="number" step="0.01" value={form.prix ?? ''} onChange={e => set('prix', e.target.value ? parseFloat(e.target.value) : undefined)}
            className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
        </div>
        <div>
          <label htmlFor={`${uid}-9`} className="text-xs font-medium text-gray-500 block mb-1">Mode d'acquisition</label>
          <select id={`${uid}-9`} value={form.mode_acquisition ?? 'achat'} onChange={e => set('mode_acquisition', e.target.value)}
            className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary">
            <option value="achat">Achat</option>
            <option value="don">Don</option>
            <option value="echange">Échange</option>
            <option value="depot_legal">Dépôt légal</option>
            <option value="autre">Autre</option>
          </select>
        </div>
        <div>
          <label htmlFor={`${uid}-fourn`} className="text-xs font-medium text-gray-500 block mb-1">Fournisseur</label>
          <select id={`${uid}-fourn`} value={(form as any).fournisseur_id ?? ''} onChange={e => set('fournisseur_id' as any, e.target.value ? Number(e.target.value) : null)}
            className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary">
            <option value="">Aucun</option>
            {fournisseurs.map((f: any) => <option key={f.id} value={f.id}>{f.nom}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor={`${uid}-budget`} className="text-xs font-medium text-gray-500 block mb-1">Ligne budgétaire</label>
          <select id={`${uid}-budget`} value={(form as any).enveloppe_id ?? ''} onChange={e => set('enveloppe_id' as any, e.target.value ? Number(e.target.value) : null)}
            className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary">
            <option value="">Aucune</option>
            {enveloppes.map((v: any) => <option key={v.id} value={v.id}>{v.nom}</option>)}
          </select>
        </div>
        <div className="col-span-2">
          <label htmlFor={`${uid}-piege`} className="text-xs font-medium text-gray-500 block mb-1">Alerte au prêt et au retour</label>
          <input id={`${uid}-piege`} value={(form as any).message_circulation ?? ''} onChange={e => set('message_circulation' as any, e.target.value)}
            placeholder="Compter les 54 pièces, CD joint, document à vérifier"
            className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
        </div>
        {form.mode_acquisition && form.mode_acquisition !== 'achat' && (
        <div>
          <label htmlFor={`${uid}-10`} className="text-xs font-medium text-gray-500 block mb-1">Origine / donateur</label>
          <input id={`${uid}-10`} value={form.origine_acquisition ?? ''} onChange={e => set('origine_acquisition', e.target.value)}
            placeholder="Nom du donateur, source…"
            className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
        </div>
        )}
      </div>

      <div>
        <label htmlFor={`${uid}-11`} className="text-xs font-medium text-gray-500 block mb-1">Note publique</label>
        <input id={`${uid}-11`} value={form.note ?? ''} onChange={e => set('note', e.target.value)}
          className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
      </div>
      <div>
        <label htmlFor={`${uid}-12`} className="text-xs font-medium text-gray-500 block mb-1">Note interne</label>
        <input id={`${uid}-12`} value={form.note_interne ?? ''} onChange={e => set('note_interne', e.target.value)}
          className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
      </div>
      </div>

      <div className={ftab === 'gestion' ? 'space-y-4' : 'hidden'}>
      <div className="grid grid-cols-2 gap-3">
        <div>
          <label htmlFor={`${uid}-13`} className="text-xs font-medium text-gray-500 block mb-1">N° d'inventaire</label>
          <input id={`${uid}-13`} value={form.numero_inventaire ?? ''} onChange={e => set('numero_inventaire', e.target.value)}
            placeholder="Auto à la création"
            className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
        </div>
        <div>
          <label htmlFor={`${uid}-14`} className="text-xs font-medium text-gray-500 block mb-1">Tomaison</label>
          <input id={`${uid}-14`} value={form.tomaison ?? ''} onChange={e => set('tomaison', e.target.value)}
            className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
        </div>
        <div>
          <label htmlFor={`${uid}-15`} className="text-xs font-medium text-gray-500 block mb-1">Code de gestion</label>
          <select id={`${uid}-15`} value={form.code_gestion ?? ''} onChange={e => set('code_gestion', e.target.value)}
            className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary">
            <option value="">-</option>
            {codesGestion.map(v => <option key={v.code} value={v.code}>{v.libelle}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor={`${uid}-16`} className="text-xs font-medium text-gray-500 block mb-1">Note publique typée</label>
          <select id={`${uid}-16`} value={form.note_public_type ?? ''} onChange={e => set('note_public_type', e.target.value)}
            className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary">
            <option value="">-</option>
            <option value="consultation_sur_place">Consultation sur place</option>
            <option value="communication_differee">Communication différée</option>
            <option value="pret_collectivite">Prêt aux collectivités</option>
            <option value="exclu_du_pret">Exclu du prêt</option>
          </select>
        </div>
        <div>
          <label htmlFor={`${uid}-17`} className="text-xs font-medium text-gray-500 block mb-1">Code statistique (centre d'intérêt, genre…)</label>
          <input id={`${uid}-17`} value={form.code_statistique ?? ''} onChange={e => set('code_statistique', e.target.value)}
            className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
        </div>
        <div>
          <label htmlFor={`${uid}-18`} className="text-xs font-medium text-gray-500 block mb-1">Nombre de prêts cumulés</label>
          <input id={`${uid}-18`} type="number" value={g.nb_prets_total ?? ''} onChange={e => setg('nb_prets_total', e.target.value ? Number(e.target.value) : null)}
            className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
        </div>
        <div>
          <label htmlFor={`${uid}-19`} className="text-xs font-medium text-gray-500 block mb-1">Dernier prêt / circulation</label>
          <input id={`${uid}-19`} type="date" value={(g.date_derniere_circulation ?? '').slice(0, 10)} onChange={e => setg('date_derniere_circulation', e.target.value || null)}
            className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
        </div>
        <div>
          <label htmlFor={`${uid}-20`} className="text-xs font-medium text-gray-500 block mb-1">Date de création (auto)</label>
          <input id={`${uid}-20`} value={g.created_at ? dateFr(g.created_at) : ''} disabled
            className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm bg-gray-50 text-gray-400" />
        </div>
        {zonesLocales.map(zone => (
          <div key={zone.numero}>
            <label htmlFor={`${uid}-zl-${zone.numero}`} className="text-xs font-medium text-gray-500 block mb-1">
              {zone.libelle}
            </label>
            <select id={`${uid}-zl-${zone.numero}`}
              value={(form as any)[`zone_locale_${zone.numero}`] ?? ''}
              onChange={e => setg(`zone_locale_${zone.numero}`, e.target.value)}
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary">
              <option value="">-</option>
              {zone.valeurs.map(v => <option key={v.id} value={v.valeur}>{v.valeur}</option>)}
            </select>
            {zone.aide && <p className="text-[11px] text-gray-400 mt-1">{zone.aide}</p>}
          </div>
        ))}
        {zonesLocales.length === 0 && (
          <div className="col-span-2 text-[11px] text-gray-400">
            Aucune zone locale n'est ouverte. Un administrateur les nomme dans
            Administration → Zones locales exemplaire.
          </div>
        )}
        <div className="col-span-2 mt-1 pt-3 border-t border-gray-100">
          <DerniersPrets exemplaireId={(g as any).id} />
        </div>
      </div>
      </div>

      <div className={ftab === 'desc' ? 'space-y-4' : 'hidden'}>
      <div className="flex items-center gap-6">
        <label className="flex items-center gap-2 text-sm cursor-pointer">
          <input type="checkbox" checked={form.pret_possible ?? true} onChange={e => set('pret_possible', e.target.checked)} className="rounded" />
          <span className="text-gray-700">Prêtable</span>
        </label>
        <label className="flex items-center gap-2 text-sm cursor-pointer">
          <input type="checkbox" checked={!!(form.reservable ?? true)} onChange={e => set('reservable', e.target.checked)} className="rounded" />
          <span className="text-gray-700">Réservable</span>
        </label>
        <label className="flex items-center gap-2 text-sm cursor-pointer">
          <input type="checkbox" checked={form.flottant ?? false} onChange={e => set('flottant', e.target.checked)} className="rounded" />
          <span className="text-gray-700">Fonds flottant</span>
        </label>
        <label className="flex items-center gap-2 text-sm cursor-pointer">
          <input type="checkbox" checked={form.nouveaute ?? false} onChange={e => set('nouveaute', e.target.checked)} className="rounded" />
          <span className="text-gray-700">Nouveauté</span>
        </label>
        <div className="flex items-center gap-2 ml-4">
          <span className="text-sm text-gray-500">État :</span>
          <select value={form.etat_physique ?? 4} onChange={e => set('etat_physique', Number(e.target.value))}
            className="border border-gray-200 rounded-lg px-2 py-1 text-sm">
            <option value={5}>5 : Neuf</option>
            <option value={4}>4 : Bon</option>
            <option value={3}>3 : Usé</option>
            <option value={2}>2 : Abîmé</option>
            <option value={1}>1 : Impropre</option>
          </select>
        </div>
      </div>

      <div>
        <label htmlFor={`${uid}-fonds`} className="text-xs font-medium text-gray-600 block mb-1">Fonds</label>
        <FondsSelect id={`${uid}-fonds`} value={form.fonds_id ?? null} onChange={v => set('fonds_id', v)} />
      </div>
      </div>

      <div className="flex gap-2 pt-1">
        <button onClick={() => onSave(form)}
          disabled={saving || (!form.site_id && !initial?.id)}
          title={!form.site_id && !initial?.id ? 'Sélectionner une bibliothèque avant d\'enregistrer' : undefined}
          className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-primary-700 shadow-btn disabled:opacity-50 disabled:cursor-not-allowed">
          <Save size={14} /> {saving ? 'Enregistrement…' : 'Enregistrer'}
        </button>
        <button onClick={onCancel}
          className="flex items-center gap-2 bg-gray-100 text-gray-600 px-4 py-2 rounded-lg text-sm font-medium hover:bg-gray-200">
          <X size={14} /> Annuler
        </button>
      </div>
    </div>
  )
}

interface ThTerm { id: number; thesaurus_id: number; libelle: string; code: string; niveau: number; parent_id: number | null; thesaurus_nom: string }
interface ThTree { id: number; libelle: string; code: string; niveau: number; children: ThTree[] }
interface ThDef { id: number; nom: string; description: string; actif: boolean }

function flattenTree(nodes: ThTree[], prefix = ''): { id: number; label: string }[] {
  const result: { id: number; label: string }[] = []
  for (const n of nodes) {
    const label = prefix ? `${prefix} > ${n.libelle}` : n.libelle
    result.push({ id: n.id, label })
    if (n.children?.length) result.push(...flattenTree(n.children, label))
  }
  return result
}

function ThesaurusTags({ exemplaire }: { exemplaire: Exemplaire }) {
  const qc = useQueryClient()
  const [editing, setEditing] = useState(false)

  const { data: thesauri = [] } = useQuery<ThDef[]>({
    queryKey: ['thesauri'],
    queryFn: () => axios.get('/api/thesaurus').then(r => r.data),
  })

  const { data: assigned = [] } = useQuery<ThTerm[]>({
    queryKey: ['exemplaire-thesaurus', exemplaire.id],
    queryFn: () => axios.get(`/api/exemplaires/${exemplaire.id}/thesaurus`).then(r => r.data),
  })

  const saveMut = useMutation({
    mutationFn: (terme_ids: number[]) => axios.post(`/api/exemplaires/${exemplaire.id}/thesaurus`, { terme_ids }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['exemplaire-thesaurus', exemplaire.id] }); setEditing(false) },
  })

  if (!editing) {
    return (
      <div className="flex items-center gap-1.5 flex-wrap mt-1">
        {assigned.length > 0 && <Tag size={11} className="text-gray-300 shrink-0" />}
        {assigned.map(t => (
          <span key={t.id} className="text-[10px] bg-primary/10 text-primary px-2 py-0.5 rounded-full">{t.libelle}</span>
        ))}
        <button onClick={() => setEditing(true)}
          className="text-[10px] text-gray-400 hover:text-primary px-1">
          {assigned.length > 0 ? 'modifier' : '+ thesaurus'}
        </button>
      </div>
    )
  }

  return <ThesaurusEditor
    thesauri={thesauri}
    assigned={assigned}
    onSave={ids => saveMut.mutate(ids)}
    onCancel={() => setEditing(false)}
    saving={saveMut.isPending}
  />
}

function ThesaurusEditor({ thesauri, assigned, onSave, onCancel, saving }: {
  thesauri: ThDef[]; assigned: ThTerm[]; onSave: (ids: number[]) => void; onCancel: () => void; saving: boolean
}) {
  const [selectedIds, setSelectedIds] = useState<number[]>(assigned.map(t => t.id))

  return (
    <div className="mt-2 border border-primary/20 rounded-lg p-3 bg-primary/5">
      <p className="text-xs font-medium text-gray-600 mb-2 flex items-center gap-1"><Tag size={12} /> Thesaurus</p>
      {thesauri.map(th => (
        <ThesaurusSelect key={th.id} thesaurusId={th.id} nom={th.nom} selectedIds={selectedIds} onChange={setSelectedIds} />
      ))}
      <div className="flex gap-2 mt-2">
        <button onClick={() => onSave(selectedIds)} disabled={saving}
          className="flex items-center gap-1 text-xs bg-primary text-white px-3 py-1.5 rounded-lg hover:bg-primary/90">
          <Save size={12} /> {saving ? 'Enregistrement...' : 'Enregistrer'}
        </button>
        <button onClick={onCancel} className="text-xs text-gray-500 px-3 py-1.5 rounded-lg hover:bg-gray-100">Annuler</button>
      </div>
    </div>
  )
}

function ThesaurusSelect({ thesaurusId, nom, selectedIds, onChange }: {
  thesaurusId: number; nom: string; selectedIds: number[]; onChange: (ids: number[]) => void
}) {
  const { data: termes = [] } = useQuery<ThTree[]>({
    queryKey: ['thesaurus-termes', thesaurusId],
    queryFn: () => axios.get(`/api/thesaurus/${thesaurusId}/termes`).then(r => r.data),
  })
  const flatOptions = flattenTree(termes)

  const toggle = (id: number) => {
    onChange(selectedIds.includes(id) ? selectedIds.filter(x => x !== id) : [...selectedIds, id])
  }

  return (
    <div className="mb-2">
      <p className="text-[10px] font-medium text-gray-500 mb-1">{nom}</p>
      <div className="flex flex-wrap gap-1">
        {flatOptions.map(opt => (
          <button key={opt.id} onClick={() => toggle(opt.id)}
            className={clsx(
              'text-[10px] px-2 py-0.5 rounded-full border transition-colors',
              selectedIds.includes(opt.id)
                ? 'bg-primary text-white border-primary'
                : 'bg-white text-gray-600 border-gray-200 hover:border-primary',
            )}>
            {opt.label}
          </button>
        ))}
      </div>
    </div>
  )
}

interface LogEntry {
  id: number
  exemplaire_id: number
  notice_id: number | null
  code_barres: string | null
  type_event: string
  usager_id: number | null
  usager_nom: string | null
  site_id: number | null
  site_nom: string | null
  details: Record<string, unknown> | null
  anonymise: boolean
  created_at: string | null
}

const EVENT_CONFIG: Record<string, { label: string; color: string; bgColor: string; icon: typeof BookOpen }> = {
  pret:               { label: 'Pret',             color: 'text-blue-600',   bgColor: 'bg-blue-50',   icon: BookOpen },
  retour:             { label: 'Retour',           color: 'text-green-600',  bgColor: 'bg-green-50',  icon: RotateCcw },
  prolongation:       { label: 'Prolongation',     color: 'text-amber-600',  bgColor: 'bg-amber-50',  icon: Clock },
  transit_depart:     { label: 'Transit depart',   color: 'text-purple-600', bgColor: 'bg-purple-50', icon: ArrowRight },
  transit_reception:  { label: 'Transit reception', color: 'text-teal-600',  bgColor: 'bg-teal-50',   icon: ArrowDownLeft },
  perte:              { label: 'Perte',            color: 'text-red-600',    bgColor: 'bg-red-50',    icon: AlertTriangle },
  desherbage:         { label: 'Desherbage',       color: 'text-gray-500',   bgColor: 'bg-gray-50',   icon: XCircle },
}

function formatEventDescription(entry: LogEntry): string {
  const d = entry.details || {}
  switch (entry.type_event) {
    case 'pret': {
      const who = entry.anonymise ? '[anonymise]' : (entry.usager_nom || '?')
      const ret = d.date_retour_prevue ? ` : retour prevu ${String(d.date_retour_prevue)}` : ''
      return `Prete a ${who}${ret}`
    }
    case 'retour': {
      const site = entry.site_nom || '?'
      const retard = d.retard_jours && Number(d.retard_jours) > 0 ? ` (retard ${d.retard_jours}j)` : ''
      return `Retourne a ${site}${retard}`
    }
    case 'prolongation': {
      const nd = d.nouvelle_date ? String(d.nouvelle_date) : '?'
      return `Prolonge jusqu'au ${nd}`
    }
    case 'transit_depart': {
      const dest = d.site_destination ? String(d.site_destination) : '?'
      return `En transit vers ${dest}`
    }
    case 'transit_reception': {
      const site = entry.site_nom || '?'
      return `Recu a ${site}`
    }
    case 'perte':
      return 'Signale perdu'
    case 'desherbage':
      return 'Desherbe'
    default:
      return entry.type_event
  }
}

function HistoriqueCirculation({ exemplaireId }: { exemplaireId: number }) {
  const [open, setOpen] = useState(false)

  const { data: entries = [], isLoading } = useQuery<LogEntry[]>({
    queryKey: ['exemplaire-historique', exemplaireId],
    queryFn: () => axios.get(`/api/exemplaires/${exemplaireId}/historique?limit=50`).then(r => r.data),
    enabled: open,
  })

  return (
    <div className="mt-2">
      <button
        onClick={() => setOpen(!open)}
        className="flex items-center gap-1.5 text-[11px] text-gray-400 hover:text-primary transition-colors"
      >
        {open ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
        <History size={11} />
        Historique de circulation
        {open && entries.length > 0 && (
          <span className="bg-gray-100 text-gray-500 px-1.5 py-0.5 rounded-full text-[10px]">{entries.length}</span>
        )}
      </button>

      {open && (
        <div className="mt-2 ml-3 border-l-2 border-gray-100 pl-3 space-y-1.5">
          {isLoading && <p className="text-[11px] text-gray-300">Chargement...</p>}
          {!isLoading && entries.length === 0 && (
            <p className="text-[11px] text-gray-300">Aucun evenement enregistre</p>
          )}
          {entries.map(entry => {
            const cfg = EVENT_CONFIG[entry.type_event] || EVENT_CONFIG['pret']
            const Icon = cfg.icon
            const isAnon = entry.anonymise
            return (
              <div key={entry.id} className="flex items-start gap-2 group">
                <div className={clsx('p-1 rounded-md shrink-0 mt-0.5', cfg.bgColor, cfg.color)}>
                  {isAnon ? <UserX size={10} /> : <Icon size={10} />}
                </div>
                <div className="min-w-0">
                  <p className={clsx('text-[11px] leading-snug', isAnon ? 'text-gray-400 italic' : 'text-gray-600')}>
                    {formatEventDescription(entry)}
                  </p>
                  <p className="text-[10px] text-gray-300">
                    {entry.created_at ? new Date(entry.created_at).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' }) : ''}
                    {entry.site_nom && entry.type_event === 'pret' ? ` : ${entry.site_nom}` : ''}
                  </p>
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

function FondsSelect({ id, value, onChange }: { id?: string; value: number | null; onChange: (v: number | null) => void }) {
  const [fonds, setFonds] = useState<any[]>([])
  useEffect(() => {
    import('../lib/api').then(({ api }) => {
      api.get('/fonds').then(r => setFonds(r.data || []))
    })
  }, [])
  if (fonds.length === 0) return null
  return (
    <select id={id} value={value ?? ''} onChange={e => onChange(e.target.value ? Number(e.target.value) : null)}
      className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm">
      <option value="">Aucun fonds</option>
      {fonds.map((f: any) => <option key={f.id} value={f.id}>{f.nom}</option>)}
    </select>
  )
}

function DerniersPrets({ exemplaireId }: { exemplaireId?: number }) {
  const { data: prets = [] } = useQuery<any[]>({
    queryKey: ['derniers-prets', exemplaireId],
    queryFn: () => axios.get(`/api/exemplaires/${exemplaireId}/derniers-prets`).then(r => r.data),
    enabled: !!exemplaireId,
  })
  const d = (x: any) => dateFr(x)
  return (
    <div>
      <div className="text-xs font-semibold text-gray-500 mb-1">3 derniers prêts (réclamation, suivi)</div>
      {prets.length === 0 ? (
        <div className="text-xs text-gray-400">Aucun prêt enregistré pour cet exemplaire.</div>
      ) : (
        <table className="w-full text-xs">
          <thead>
            <tr className="text-left text-gray-400">
              <th className="font-medium py-1 pr-3">Emprunteur</th>
              <th className="font-medium pr-3">Prêté le</th>
              <th className="font-medium pr-3">Échéance</th>
              <th className="font-medium pr-3">Rendu le</th>
              <th className="font-medium pr-3">Lieu retour</th>
              <th className="font-medium">Statut</th>
            </tr>
          </thead>
          <tbody>
            {prets.map((p: any) => (
              <tr key={p.id} className="text-gray-700">
                <td className="py-1 pr-3">{p.emprunteur || p.usager_numero || ''}</td>
                <td className="pr-3">{d(p.date_pret)}</td>
                <td className={clsx("pr-3", p.statut === 'en_cours' && p.date_retour_prevue && p.date_retour_prevue < new Date().toISOString().slice(0, 10) && "text-red-600 font-medium")}>{d(p.date_retour_prevue)}</td>
                <td className="pr-3">{d(p.date_retour_effective)}</td>
                <td className="pr-3">{p.lieu_retour || ''}</td>
                <td>{p.statut === 'en_cours' ? 'en cours' : 'rendu'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}

function GestionPanel({ ex }: { ex: any }) {
  const d = (x: any) => (x ? dateFr(x) : null)
  const { data: typesCote = [] } = useTypesCote()
  const { data: zonesLocales = [] } = useZonesLocales()
  const F = ({ l, v }: { l: string; v: any }) => (
    <div>
      <div className="text-gray-400">{l}</div>
      <div className="text-gray-800 font-medium">{v != null && v !== "" ? String(v) : ""}</div>
    </div>
  )
  return (
    <div className="mt-1 mb-2 ml-1 bg-amber-50/40 border border-amber-200/50 rounded-xl p-4">
      <div className="text-xs font-semibold text-amber-700 uppercase tracking-wide mb-3">Données de gestion</div>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-x-6 gap-y-2 text-xs">
        <F l="Cote" v={ex.cote} />
        <F l="Type de cote" v={libelleTypeCote(ex.cote_type, typesCote)} />
        <F l="Localisation permanente" v={ex.localisation} />
        <F l="Localisation temporaire" v={deplacementEnCours(ex) ? ex.localisation_temporaire : null} />
        <F l="Retour prévu le" v={deplacementEnCours(ex) ? d(ex.localisation_temporaire_fin) : null} />
        {zonesLocales.map(zone => (
          <F key={zone.numero} l={zone.libelle} v={ex[`zone_locale_${zone.numero}`]} />
        ))}
        <F l="Code-barres" v={ex.code_barres} />
        <F l="Date de création" v={d(ex.created_at)} />
        <F l="Date d'acquisition" v={d(ex.date_acquisition)} />
        <F l="Dernier prêt / circulation" v={d(ex.date_derniere_circulation)} />
        <F l="Nombre de prêts cumulés" v={ex.nb_prets_total} />
        <F l="Code de gestion" v={ex.code_gestion} />
        <F l="Dernier récolement" v={d(ex.date_dernier_vu)} />
        <F l="N° inventaire" v={ex.numero_inventaire} />
        <F l="Statut" v={<StatutBadge statut={(ex as any).statut_affiche ?? ex.statut} />} />
        <F l="Mode d'acquisition" v={ex.mode_acquisition} />
        <F l="Prix" v={ex.prix != null ? montantFr(ex.prix) : null} />
      </div>
      <div className="mt-3 pt-3 border-t border-amber-200/50">
        <DerniersPrets exemplaireId={ex.id} />
      </div>
    </div>
  )
}

export default function ExemplairesPanel({ noticeId }: { noticeId: number }) {
  const qc = useQueryClient()
  const navigate = useNavigate()
  const key = ['exemplaires', noticeId]
  const { siteActif, sitesAgent: sites } = useSite()
  const { actifs: statutsActifs } = useStatutsExemplaire()

  const { data: refsLoc = [] } = useQuery({
    queryKey: ['refs-localisation', siteActif?.id, 'with-used'],
    queryFn: () => api.get('/refs/localisations', { params: { site_id: siteActif?.id, include_used: '1' } }).then(r => r.data),
    enabled: !!siteActif,
  })

  const { data: exemplaires = [], isLoading } = useQuery({
    queryKey: key,
    queryFn: () => exemplairesApi.byNotice(noticeId),
  })
  const { data: grilleDuType } = useQuery<any>({
    queryKey: ['grille-du-type', noticeId],
    queryFn: async () => {
      const n = await axios.get(`/api/notices/${noticeId}`).then(r => r.data)
      return axios.get(`/api/grilles/by_type/${n.type_doc}`).then(r => r.data)
    },
  })

  const [creating, setCreating] = useState(false)
  const [editingId, setEditingId] = useState<number | null>(null)
  const [gestionId, setGestionId] = useState<number | null>(null)
  const [templateKey, setTemplateKey] = useState(0)
  const [selectedTemplate, setSelectedTemplate] = useState<Record<string, unknown> | null>(null)

  const { data: templates = [] } = useQuery({
    queryKey: ['exemplaire-templates'],
    queryFn: () => api.get('/exemplaire-templates').then(r => r.data),
  })

  const createMut = useMutation({
    mutationFn: (data: Partial<Exemplaire>) => exemplairesApi.create(noticeId, { ...data, site_id: (data as any).site_id ?? siteActif?.id }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: key }); setCreating(false) },
    onError: e => notifier(messageErreur(e), 'erreur'),
  })

  const updateMut = useMutation({
    mutationFn: ({ id, data }: { id: number; data: Partial<Exemplaire> }) =>
      exemplairesApi.update(id, data),
    onSuccess: () => { qc.invalidateQueries({ queryKey: key }); setEditingId(null) },
    onError: e => notifier(messageErreur(e), 'erreur'),
  })

  const deleteMut = useMutation({
    mutationFn: ({ id, cascade }: { id: number; cascade?: boolean }) => exemplairesApi.delete(id, cascade),
    onSuccess: () => qc.invalidateQueries({ queryKey: key }),
  })

  // suppression du dernier exemplaire → proposer la suppression de la notice
  const supprimerExemplaire = async (id: number) => {
    const dernier = exemplaires.length === 1
    if (dernier) {
      if (!await demander("C'est le dernier exemplaire de cette notice. Le supprimer ?", 'Supprimer')) return
      const aussiNotice = await demander('Supprimer aussi la notice bibliographique, devenue sans exemplaire ?', 'Supprimer aussi la notice')
      deleteMut.mutate({ id, cascade: aussiNotice }, {
        onSuccess: (r: any) => { if (r?.notice_supprimee) navigate('/notices') },
      })
    } else {
      if (await demander('Supprimer cet exemplaire ?', 'Supprimer')) deleteMut.mutate({ id })
    }
  }

  const statutMut = useMutation({
    mutationFn: ({ id, statut }: { id: number; statut: string }) =>
      exemplairesApi.changeStatut(id, statut),
    onSuccess: () => qc.invalidateQueries({ queryKey: key }),
  })

  if (isLoading) return <div className="p-4 text-gray-400 text-sm">Chargement…</div>

  return (
    <div className="p-6">
      <div className="flex items-center justify-between mb-4">
        <div>
          <h2 className="text-sm font-semibold text-gray-700">
            Exemplaires
            <span className="ml-2 bg-primary/10 text-primary text-xs px-2 py-0.5 rounded-full">{exemplaires.length}</span>
          </h2>
          {exemplaires.length > 0 && (
            <p className="text-xs text-gray-400 mt-0.5">
              {exemplaires.filter(e => e.statut === 'disponible').length} disponible(s) ·{' '}
              {exemplaires.filter(e => e.statut === 'pretee').length} prêtée(s)
            </p>
          )}
        </div>
        {!creating && (
          <div className="flex items-center gap-2">
            {templates.length > 0 && (
              <select
                value=""
                onChange={e => {
                  const tpl = templates.find((t: Record<string, unknown>) => t.id === Number(e.target.value))
                  if (tpl) { setSelectedTemplate(tpl); setTemplateKey(k => k + 1); setCreating(true); setEditingId(null) }
                }}
                className="text-xs border border-gray-200 rounded-lg px-2 py-2 text-gray-500 focus:outline-none focus:border-primary"
              >
                <option value="">Depuis un modèle…</option>
                {templates.map((t: Record<string, unknown>) => <option key={String(t.id)} value={String(t.id)}>{String(t.nom)}</option>)}
              </select>
            )}
            <button
              onClick={() => {
                // La grille du type de document peut désigner le modèle à appliquer d'office.
                const defaut = templates.find((t: Record<string, unknown>) => t.id === grilleDuType?.exemplaire_template_id)
                setSelectedTemplate(defaut ?? null); setTemplateKey(k => k + 1); setCreating(true); setEditingId(null)
              }}
              className="flex items-center gap-1.5 bg-primary text-white text-xs px-3 py-2 rounded-lg hover:bg-primary-700 shadow-btn"
            >
              <Plus size={13} /> Ajouter un exemplaire
            </button>
          </div>
        )}
      </div>

      {creating && (
        <div className="mb-4">
          {selectedTemplate && (
            <div className="mb-2 flex items-center gap-2 text-xs text-primary bg-primary/5 border border-primary/20 rounded-lg px-3 py-1.5">
              <BookmarkPlus size={12}/>Modèle : <strong>{String(selectedTemplate.nom)}</strong>
            </div>
          )}
          <ExemplaireForm
            key={templateKey}
            initial={selectedTemplate ? {
              notice_id: noticeId,
              cote: String(selectedTemplate.cote ?? ''),
              localisation: String(selectedTemplate.localisation ?? ''),
              section: String(selectedTemplate.section ?? ''),
              type_doc: String(selectedTemplate.type_doc ?? ''),
              pret_possible: Boolean(selectedTemplate.pret_possible),
              reservable: selectedTemplate.reservable !== undefined ? Boolean(selectedTemplate.reservable) : true,
              etat_physique: Number(selectedTemplate.etat_physique ?? 4),
              note: String(selectedTemplate.note ?? ''),
              note_interne: String(selectedTemplate.note_interne ?? ''),
              statut: 'disponible',
              code_barres: '',
              date_acquisition: new Date().toISOString().split('T')[0],
            } : { ...emptyForm(), site_id: siteActif?.id, notice_id: noticeId } as any}
            onSave={data => createMut.mutate(data)}
            onCancel={() => { setCreating(false); setSelectedTemplate(null) }}
            saving={createMut.isPending}
            refsLoc={refsLoc}
            sites={sites}
          />
        </div>
      )}

      {exemplaires.length === 0 && !creating ? (
        <div className="text-center py-10 text-gray-300 text-sm border-2 border-dashed border-gray-100 rounded-xl">
          <Package size={32} className="mx-auto mb-2 opacity-40" />
          Aucun exemplaire : ajoutez-en un !
        </div>
      ) : (
        <div className="space-y-2">
          {exemplaires.map(ex => (
            <div key={ex.id}>
              {editingId === ex.id ? (
                <ExemplaireForm
                  initial={ex}
                  onSave={data => updateMut.mutate({ id: ex.id, data })}
                  onCancel={() => setEditingId(null)}
                  saving={updateMut.isPending}
                  refsLoc={refsLoc}
                  sites={sites}
                />
              ) : (
                <div className="bg-white border border-gray-100 rounded-xl px-4 py-3 flex items-center gap-4 hover:border-gray-200 transition-colors">
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      {ex.code_barres && (
                        <button onClick={() => { setEditingId(ex.id); setCreating(false) }}
                          title="Éditer l'exemplaire"
                          className="font-mono text-xs bg-gray-50 border border-gray-200 px-2 py-0.5 rounded hover:border-primary hover:text-primary cursor-pointer transition-colors">
                          {ex.code_barres}
                        </button>
                      )}
                      {ex.cote && (
                        <span className="text-sm font-medium text-gray-800">{ex.cote}</span>
                      )}
                      <StatutBadge statut={(ex as any).statut_affiche ?? ex.statut} />
                      {(ex as any).pret_hors_site && <span className="ml-1 text-[11px] text-gray-500" data-testid="pret-hors-site">à {(ex as any).pret_hors_site}</span>}
                      {(ex as any).transit_vers && <span className="ml-1 text-[11px] text-amber-700" data-testid="transit-vers">vers {(ex as any).transit_vers}</span>}
                      {(ex as any).site_present_nom && <span className="ml-1 text-[11px] text-gray-500" data-testid="site-present">actuellement à {(ex as any).site_present_nom}</span>}
                      {!ex.pret_possible && (
                        <span className="text-xs bg-orange-50 text-orange-600 px-2 py-0.5 rounded-full">Exclu du prêt</span>
                      )}
                      {ex.reservable === false || ex.reservable === 0 ? (
                        <span className="text-xs bg-purple-50 text-purple-600 px-2 py-0.5 rounded-full">Non réservable</span>
                      ) : null}
                      {ex.etat_physique && ex.etat_physique <= 2 && (
                        <span className={`text-xs px-2 py-0.5 rounded-full ${ex.etat_physique === 1 ? 'bg-red-50 text-red-600' : 'bg-orange-50 text-orange-600'}`}>
                          {ex.etat_physique === 1 ? 'Impropre' : 'Abîmé'}
                        </span>
                      )}
                      {ex.flottant && (
                        <span className="text-xs bg-cyan-50 text-cyan-600 px-2 py-0.5 rounded-full">Flottant</span>
                      )}
                      {deplacementEnCours(ex) && (
                        <span className="text-xs bg-amber-50 text-amber-700 px-2 py-0.5 rounded-full flex items-center gap-1"
                          title={mentionDeplacement(ex)}>
                          <MapPin size={10} /> {ex.localisation_temporaire}
                        </span>
                      )}
                    </div>
                    {deplacementEnCours(ex) && (
                      <p className="text-[11px] text-amber-700 mt-1">{mentionDeplacement(ex)}</p>
                    )}
                    <div className="flex items-center gap-3 mt-1 text-xs text-gray-400 flex-wrap">
                      {ex.localisation && <span>{ex.localisation}</span>}
                      {ex.section && <span>· {ex.section}</span>}
                      {ex.date_acquisition && <span>· Acq. {dateFr(ex.date_acquisition)}</span>}
                      {ex.prix != null && <span>· {montantFr(ex.prix)}</span>}
                      {ex.note && <span>· {ex.note}</span>}
                    </div>
                    <ThesaurusTags exemplaire={ex} />
                    <HistoriqueCirculation exemplaireId={ex.id} />
                  </div>

                  {/* Changement de statut rapide */}
                  <select
                    value={ex.statut}
                    onChange={e => statutMut.mutate({ id: ex.id, statut: e.target.value })}
                    className="text-xs border border-gray-200 rounded px-2 py-1 shrink-0"
                  >
                    {statutsActifs.map(s => <option key={s.code} value={s.code}>{s.libelle}</option>)}
                  </select>

                  <div className="flex items-center gap-1 shrink-0">
                    <button onClick={() => setGestionId(gid => gid === ex.id ? null : ex.id)}
                      title="Données de gestion (prêts cumulés, dernière circulation, code gestion…)"
                      className={clsx("flex items-center gap-1 px-2 py-1 rounded border text-xs font-medium",
                        gestionId === ex.id ? "border-amber-300 bg-amber-50 text-amber-700"
                          : "border-gray-200 text-gray-500 hover:bg-amber-50 hover:text-amber-700 hover:border-amber-200")}>
                      <Gauge size={13} /> Gestion
                    </button>
                    <button onClick={() => { setEditingId(ex.id); setCreating(false) }}
                      className="p-1.5 rounded hover:bg-gray-100 text-gray-400 hover:text-primary">
                      <Edit size={14} />
                    </button>
                    <button onClick={() => supprimerExemplaire(ex.id)}
                      className="p-1.5 rounded hover:bg-red-50 text-gray-400 hover:text-red-500">
                      <Trash2 size={14} />
                    </button>
                  </div>
                </div>
              )}
              {gestionId === ex.id && editingId !== ex.id && <GestionPanel ex={ex} />}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
