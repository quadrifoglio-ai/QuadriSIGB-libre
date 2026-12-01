import { useState, useId } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Clock, Save, CheckCircle2, CalendarOff, Plus, Trash2, Pencil, Landmark,
  Network, Building2, DoorOpen, CalendarPlus } from 'lucide-react'
import { clsx } from 'clsx'
import { demander } from '../lib/dialogue'

const JOURS = ['', 'Lundi', 'Mardi', 'Mercredi', 'Jeudi', 'Vendredi', 'Samedi', 'Dimanche']

interface Site { id: number; nom: string }
interface Horaire { site_id: number; jour_semaine: number; heure_ouverture: string | null; heure_fermeture: string | null; ferme: boolean }
interface Fermeture {
  id: number; site_id: number | null; reseau_id: number | null; portee: string
  date_debut: string; date_fin: string; mode: string; date_retour_fixe: string | null
  motif: string; ouverture: number | boolean; source: string
  heritee: boolean; derogation: boolean; couverte_par: number[]; modifiable_ici: boolean
}

const LIBELLE_PORTEE: Record<string, string> = {
  institution: 'Établissement',
  reseau: 'Réseau de bibliothèques',
  site: 'Cette bibliothèque',
}
const ICONE_PORTEE: Record<string, any> = {
  institution: Landmark, reseau: Network, site: Building2,
}
const LIBELLE_MODE: Record<string, string> = {
  decompte: 'Décomptée : la durée du prêt est allongée d’autant',
  non_decompte: 'Non décomptée : la date de retour glisse à la réouverture',
  retour_fixe: 'Retour fixe : une date commune pour tous les prêts concernés',
}
const MODE_COURT: Record<string, string> = {
  decompte: 'décomptée', non_decompte: 'non décomptée', retour_fixe: 'retour fixe',
}

function defaultHoraires(siteId: number): Horaire[] {
  return Array.from({ length: 7 }, (_, i) => ({
    site_id: siteId,
    jour_semaine: i + 1,
    heure_ouverture: i < 5 ? '09:00' : null,
    heure_fermeture: i < 5 ? '18:00' : null,
    ferme: i >= 5,
  }))
}

const jourFr = (d: string) => new Date(d).toLocaleDateString('fr-FR')

export default function AdminHoraires() {
  const uid = useId()
  const qc = useQueryClient()
  const [saved, setSaved] = useState(false)

  const { data: sites = [] } = useQuery<Site[]>({
    queryKey: ['sites'],
    queryFn: () => axios.get('/api/sites').then(r => r.data),
  })
  const [siteId, setSiteId] = useState<number | null>(null)
  const activeSiteId = siteId ?? (sites[0]?.id ?? null)

  const { data: horairesDb = [] } = useQuery<Horaire[]>({
    queryKey: ['admin-horaires', activeSiteId],
    queryFn: () => axios.get('/api/admin/site-public/horaires', { params: { site_id: activeSiteId } }).then(r => r.data),
    enabled: !!activeSiteId,
  })

  const base = horairesDb.length === 7 ? horairesDb : defaultHoraires(activeSiteId ?? 1)
  const [horaires, setHoraires] = useState<Horaire[] | null>(null)
  const current = horaires ?? base

  const saveMut = useMutation({
    mutationFn: (data: Horaire[]) => axios.put('/api/admin/site-public/horaires', data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['admin-horaires', activeSiteId] })
      qc.invalidateQueries({ queryKey: ['public-sites'] })
      setSaved(true)
      setTimeout(() => setSaved(false), 2500)
      setHoraires(null)
    },
  })

  function update(jour: number, field: keyof Horaire, value: any) {
    setHoraires(prev => (prev ?? base).map(h =>
      h.jour_semaine === jour ? { ...h, [field]: value } : h
    ))
  }

  const inputCls = "border border-gray-200 rounded-lg px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30 w-28"

  return (
    <div className="p-8 max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
          <Clock size={20} className="text-primary" /> Horaires et fermetures
        </h1>
        <p className="text-sm text-gray-400 mt-1">
          Horaires hebdomadaires, fermetures communes à l'établissement et calendrier propre à chaque bibliothèque
        </p>
      </div>

      {sites.length > 1 && (
        <div className="flex gap-2 flex-wrap">
          {sites.map(s => (
            <button key={s.id} onClick={() => { setSiteId(s.id); setHoraires(null) }}
              className={clsx('px-4 py-2 rounded-lg text-sm font-medium border transition-colors',
                activeSiteId === s.id ? 'bg-primary text-white border-primary'
                  : 'border-gray-200 text-gray-600 hover:bg-gray-50')}>
              {s.nom}
            </button>
          ))}
        </div>
      )}

      {/* ── Horaires hebdomadaires ── */}
      <div className="bg-white rounded-2xl border border-gray-200 overflow-hidden">
        <div className="px-6 py-4 border-b border-gray-100 flex items-center justify-between">
          <span className="text-sm font-medium text-gray-700">
            {sites.find(s => s.id === activeSiteId)?.nom ?? ''}
          </span>
          <button
            onClick={() => saveMut.mutate(current)}
            disabled={saveMut.isPending}
            className="flex items-center gap-2 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">
            {saved ? <CheckCircle2 size={14} /> : <Save size={14} />}
            {saved ? 'Enregistré' : 'Enregistrer'}
          </button>
        </div>

        <div className="divide-y divide-gray-50">
          {current.map(h => (
            <div key={h.jour_semaine} className="flex items-center gap-4 px-6 py-3">
              <span className="text-sm font-medium text-gray-700 w-24">{JOURS[h.jour_semaine]}</span>
              <label className="flex items-center gap-2 text-sm text-gray-500 cursor-pointer mr-4">
                <input type="checkbox" checked={h.ferme}
                  onChange={e => update(h.jour_semaine, 'ferme', e.target.checked)} />
                Fermé
              </label>
              {!h.ferme && (
                <>
                  <input type="time" value={h.heure_ouverture ?? ''} className={inputCls}
                    aria-label={`Heure d'ouverture du ${JOURS[h.jour_semaine].toLowerCase()}`}
                    onChange={e => update(h.jour_semaine, 'heure_ouverture', e.target.value || null)} />
                  <span className="text-gray-400 text-sm">–</span>
                  <input type="time" value={h.heure_fermeture ?? ''} className={inputCls}
                    aria-label={`Heure de fermeture du ${JOURS[h.jour_semaine].toLowerCase()}`}
                    onChange={e => update(h.jour_semaine, 'heure_fermeture', e.target.value || null)} />
                </>
              )}
            </div>
          ))}
        </div>
      </div>

      {activeSiteId && <Fermetures siteId={activeSiteId} uid={uid} />}
    </div>
  )
}

/** Calendrier des fermetures d'une bibliothèque, héritage compris. */
function Fermetures({ siteId, uid }: { siteId: number; uid: string }) {
  const qc = useQueryClient()
  const { data } = useQuery<{ site_id: number; reseau_id: number | null; fermetures: Fermeture[] }>({
    queryKey: ['admin-fermetures-heritage', siteId],
    queryFn: () => axios.get('/api/admin/site-public/fermetures/heritage', { params: { site_id: siteId } }).then(r => r.data),
  })
  const fermetures = data?.fermetures ?? []
  const reseauId = data?.reseau_id ?? null

  const invalider = () => {
    qc.invalidateQueries({ queryKey: ['admin-fermetures-heritage', siteId] })
    qc.invalidateQueries({ queryKey: ['admin-fermetures'] })
    qc.invalidateQueries({ queryKey: ['public-sites'] })
  }

  const [portee, setPortee] = useState('site')
  const [mode, setMode] = useState('non_decompte')
  const [debut, setDebut] = useState('')
  const [fin, setFin] = useState('')
  const [motif, setMotif] = useState('')
  const [retourFixe, setRetourFixe] = useState('')
  const [ouverture, setOuverture] = useState(false)
  const [annee, setAnnee] = useState(String(new Date().getFullYear() + 1))
  const [droitLocal, setDroitLocal] = useState(false)
  const [edition, setEdition] = useState<number | null>(null)

  const reinitialiser = () => {
    setDebut(''); setFin(''); setMotif(''); setRetourFixe('')
    setOuverture(false); setPortee('site'); setMode('non_decompte'); setEdition(null)
  }

  const ajouter = useMutation({
    mutationFn: (b: any) => axios.post('/api/admin/site-public/fermetures', b),
    onSuccess: () => { reinitialiser(); invalider() },
  })
  const modifier = useMutation({
    mutationFn: ({ id, ...b }: any) => axios.put(`/api/admin/site-public/fermetures/${id}`, b),
    onSuccess: () => { reinitialiser(); invalider() },
  })
  const supprimer = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/admin/site-public/fermetures/${id}`),
    onSuccess: invalider,
  })
  const genererFeries = useMutation({
    mutationFn: (b: any) => axios.post('/api/admin/site-public/fermetures/jours-feries', b).then(r => r.data),
    onSuccess: invalider,
  })
  const retirerFeries = useMutation({
    mutationFn: (a: number) => axios.delete(`/api/admin/site-public/fermetures/jours-feries/${a}`).then(r => r.data),
    onSuccess: invalider,
  })

  const soumettre = () => {
    if (!debut || !fin) return
    const corps = {
      portee, mode, date_debut: debut, date_fin: fin, motif, ouverture,
      site_id: portee === 'site' ? siteId : null,
      reseau_id: portee === 'reseau' ? reseauId : null,
      date_retour_fixe: mode === 'retour_fixe' ? (retourFixe || null) : null,
    }
    // La correction se fait sur place et non par suppression puis recréation :
    // une ligne recréée change d'identifiant, donc de rang dans la préséance à
    // portée égale, et une dérogation qui la visait cesse de la contredire.
    if (edition) modifier.mutate({ id: edition, ...corps })
    else ajouter.mutate(corps)
  }

  const ouvrirEdition = (f: Fermeture) => {
    setEdition(f.id)
    setPortee(f.portee)
    setMode(f.mode)
    setDebut(f.date_debut.slice(0, 10))
    setFin(f.date_fin.slice(0, 10))
    setMotif(f.motif ?? '')
    setRetourFixe(f.date_retour_fixe ? f.date_retour_fixe.slice(0, 10) : '')
    setOuverture(!!f.ouverture)
  }

  /** Pose une dérogation locale couvrant exactement la période héritée. */
  const seDemarquer = (f: Fermeture) => {
    ajouter.mutate({
      portee: 'site', site_id: siteId, reseau_id: null, mode: 'non_decompte',
      date_debut: f.date_debut, date_fin: f.date_fin, date_retour_fixe: null,
      ouverture: true,
      motif: `Ouverture maintenue : ${f.motif || 'fermeture commune'}`,
    })
  }

  const erreur = (ajouter.error || modifier.error || genererFeries.error) as any
  const resultat = genererFeries.data as any
  const retrait = retirerFeries.data as any

  return (
    <>
      <div className="bg-white rounded-2xl border border-gray-200 overflow-hidden">
        <div className="px-6 py-4 border-b border-gray-100">
          <h2 className="text-base font-semibold text-gray-900 flex items-center gap-2">
            <CalendarOff size={16} className="text-primary" /> Fermetures exceptionnelles
          </h2>
          <p className="text-xs text-gray-400 mt-0.5">
            Les fermetures déclarées au niveau de l'établissement ou du réseau valent pour cette
            bibliothèque sans être saisies de nouveau. La déclaration la plus fine l'emporte.
          </p>
        </div>

        {fermetures.length > 0 ? (
          <ul className="divide-y divide-gray-50">
            {fermetures.map(f => {
              const Icone = ICONE_PORTEE[f.portee] ?? Building2
              return (
                <li key={f.id} className="flex items-start justify-between gap-4 px-6 py-3">
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <Icone size={13} className="text-gray-400 shrink-0" />
                      <span className="text-sm font-medium text-gray-700">
                        {jourFr(f.date_debut)}{f.date_debut !== f.date_fin && ` – ${jourFr(f.date_fin)}`}
                      </span>
                      {f.derogation
                        ? <span className="text-xs text-green-700 bg-green-50 px-2 py-0.5 rounded flex items-center gap-1">
                            <DoorOpen size={11} /> ouverture maintenue
                          </span>
                        : <span className="text-xs text-gray-500 bg-gray-100 px-2 py-0.5 rounded">{MODE_COURT[f.mode] ?? f.mode}</span>}
                      <span className="text-xs text-gray-400">{LIBELLE_PORTEE[f.portee] ?? f.portee}</span>
                      {f.source === 'ferie' && <span className="text-xs text-gray-400 bg-gray-50 px-2 py-0.5 rounded">jour férié</span>}
                    </div>
                    {f.motif && <p className="text-sm text-gray-500 mt-0.5">{f.motif}</p>}
                    {f.mode === 'retour_fixe' && f.date_retour_fixe && !f.derogation && (
                      <p className="text-xs text-gray-400 mt-0.5">Retour imposé au {jourFr(f.date_retour_fixe)}</p>
                    )}
                    {f.heritee && f.couverte_par.length > 0 && (
                      <p className="text-xs text-green-700 mt-0.5">Cette bibliothèque s'en écarte déjà.</p>
                    )}
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    {f.heritee && f.couverte_par.length === 0 && (
                      <button onClick={() => seDemarquer(f)} disabled={ajouter.isPending}
                        className="text-xs text-gray-500 hover:text-primary border border-gray-200 rounded px-2 py-1">
                        S'en écarter
                      </button>
                    )}
                    {f.modifiable_ici ? (
                      <>
                        <button onClick={() => ouvrirEdition(f)} aria-label="Modifier cette fermeture"
                          className="text-gray-300 hover:text-primary transition-colors">
                          <Pencil size={14} />
                        </button>
                        <button
                          onClick={async () => { if (await demander('Supprimer cette fermeture ?')) supprimer.mutate(f.id) }}
                          aria-label="Supprimer cette fermeture"
                          className="text-gray-300 hover:text-red-500 transition-colors">
                          <Trash2 size={14} />
                        </button>
                      </>
                    ) : (
                      <span className="text-xs text-gray-300" title="Se modifie au niveau où elle est déclarée">héritée</span>
                    )}
                  </div>
                </li>
              )
            })}
          </ul>
        ) : (
          <div className="px-6 py-6 text-sm text-gray-400 text-center">Aucune fermeture, ni commune ni locale.</div>
        )}

        <div className="px-6 py-4 border-t border-gray-100 bg-gray-50/50 space-y-3">
          <h3 className="text-sm font-medium text-gray-700">
            {edition ? 'Modifier la fermeture' : 'Déclarer une fermeture'}
          </h3>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor={`${uid}-portee`} className="block text-xs text-gray-500 mb-1">Niveau</label>
              <select id={`${uid}-portee`} value={portee}
                onChange={e => { setPortee(e.target.value); if (e.target.value !== 'site') setOuverture(false) }}
                className="w-full border border-gray-200 rounded-lg px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30">
                <option value="institution">Établissement : toutes les bibliothèques</option>
                {reseauId !== null && <option value="reseau">Réseau : les bibliothèques rattachées</option>}
                <option value="site">Cette bibliothèque seulement</option>
              </select>
            </div>
            <div>
              <label htmlFor={`${uid}-mode`} className="block text-xs text-gray-500 mb-1">Effet sur les prêts</label>
              <select id={`${uid}-mode`} value={mode} onChange={e => setMode(e.target.value)} disabled={ouverture}
                className="w-full border border-gray-200 rounded-lg px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30 disabled:bg-gray-100">
                {Object.entries(LIBELLE_MODE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </div>
          </div>
          <div className="flex items-end gap-3 flex-wrap">
            <div>
              <label htmlFor={`${uid}-debut`} className="block text-xs text-gray-500 mb-1">Date de début</label>
              <input id={`${uid}-debut`} type="date" value={debut} onChange={e => setDebut(e.target.value)}
                className="border border-gray-200 rounded-lg px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
            </div>
            <div>
              <label htmlFor={`${uid}-fin`} className="block text-xs text-gray-500 mb-1">Date de fin</label>
              <input id={`${uid}-fin`} type="date" value={fin} onChange={e => setFin(e.target.value)} min={debut}
                className="border border-gray-200 rounded-lg px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
            </div>
            {mode === 'retour_fixe' && !ouverture && (
              <div>
                <label htmlFor={`${uid}-fixe`} className="block text-xs text-gray-500 mb-1">Date de retour imposée</label>
                <input id={`${uid}-fixe`} type="date" value={retourFixe} onChange={e => setRetourFixe(e.target.value)}
                  className="border border-gray-200 rounded-lg px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
              </div>
            )}
            <div className="flex-1 min-w-[160px]">
              <label htmlFor={`${uid}-motif`} className="block text-xs text-gray-500 mb-1">Motif</label>
              <input id={`${uid}-motif`} type="text" value={motif} onChange={e => setMotif(e.target.value)}
                placeholder="Fermeture de fin d'année"
                className="w-full border border-gray-200 rounded-lg px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
            </div>
          </div>
          {portee === 'site' && (
            <div className="flex items-start gap-2">
              <input id={`${uid}-ouverture`} type="checkbox" checked={ouverture} className="mt-0.5"
                onChange={e => setOuverture(e.target.checked)} />
              <label htmlFor={`${uid}-ouverture`} className="text-sm text-gray-600 cursor-pointer">
                La bibliothèque reste ouverte sur cette période
                <span className="block text-xs text-gray-400">
                  Écart à une fermeture commune : les prêts sont calculés comme un jour ordinaire.
                </span>
              </label>
            </div>
          )}
          {erreur?.response?.data?.detail && (
            <p role="alert" className="text-sm text-red-600 bg-red-50 rounded-lg px-3 py-2">
              {String(erreur.response.data.detail)}
            </p>
          )}
          <div className="flex gap-2">
            <button onClick={soumettre} disabled={!debut || !fin || ajouter.isPending || modifier.isPending}
              className="flex items-center gap-1.5 px-4 py-1.5 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">
              <Plus size={14} /> {edition ? 'Enregistrer' : 'Ajouter'}
            </button>
            {edition && (
              <button onClick={reinitialiser} className="px-4 py-1.5 text-sm text-gray-500 hover:text-gray-700">
                Annuler
              </button>
            )}
          </div>
        </div>
      </div>

      <div className="bg-white rounded-2xl border border-gray-200 overflow-hidden">
        <div className="px-6 py-4 border-b border-gray-100">
          <h2 className="text-base font-semibold text-gray-900 flex items-center gap-2">
            <CalendarPlus size={16} className="text-primary" /> Jours fériés
          </h2>
          <p className="text-xs text-gray-400 mt-0.5">
            Les onze jours fériés d'une année civile s'inscrivent au niveau de l'établissement,
            décomptés de la durée des prêts. L'opération se rejoue sans créer de doublon et ne
            touche à aucune fermeture saisie à la main.
          </p>
        </div>
        <div className="px-6 py-4 space-y-3">
          <div className="flex items-end gap-3 flex-wrap">
            <div>
              <label htmlFor={`${uid}-annee`} className="block text-xs text-gray-500 mb-1">Année civile</label>
              <input id={`${uid}-annee`} type="number" value={annee} onChange={e => setAnnee(e.target.value)}
                min={1970} max={2200}
                className="border border-gray-200 rounded-lg px-2 py-1.5 text-sm w-28 focus:outline-none focus:ring-2 focus:ring-primary/30" />
            </div>
            <div className="flex items-center gap-2 pb-2">
              <input id={`${uid}-alsace`} type="checkbox" checked={droitLocal}
                onChange={e => setDroitLocal(e.target.checked)} />
              <label htmlFor={`${uid}-alsace`} className="text-sm text-gray-600 cursor-pointer">
                Droit local d'Alsace-Moselle
              </label>
            </div>
            <button onClick={() => genererFeries.mutate({ annee: Number(annee), droit_local: droitLocal })}
              disabled={genererFeries.isPending}
              className="flex items-center gap-1.5 px-4 py-1.5 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">
              <CalendarPlus size={14} /> Générer
            </button>
            <button onClick={async () => { if (await demander(`Retirer les jours fériés générés pour ${annee} ?`)) retirerFeries.mutate(Number(annee)) }}
              disabled={retirerFeries.isPending}
              className="px-4 py-1.5 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50 disabled:opacity-40">
              Retirer
            </button>
          </div>
          {resultat && (
            <p role="status" className="text-sm text-gray-600 bg-gray-50 rounded-lg px-3 py-2">
              {resultat.nb_crees} jour{resultat.nb_crees > 1 ? 's' : ''} férié{resultat.nb_crees > 1 ? 's' : ''} créé{resultat.nb_crees > 1 ? 's' : ''} pour {resultat.annee}
              {resultat.nb_deja_presents > 0 && `, ${resultat.nb_deja_presents} déjà présents`}.
            </p>
          )}
          {retrait && (
            <p role="status" className="text-sm text-gray-600 bg-gray-50 rounded-lg px-3 py-2">
              {retrait.supprimes} jour{retrait.supprimes > 1 ? 's' : ''} férié{retrait.supprimes > 1 ? 's' : ''} retiré{retrait.supprimes > 1 ? 's' : ''} pour {retrait.annee}.
            </p>
          )}
        </div>
      </div>
    </>
  )
}
