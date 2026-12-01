import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import axios from 'axios'
import { GitMerge, AlertTriangle, ArrowRight, Check, Search, X } from 'lucide-react'
import { clsx } from 'clsx'
import { useDebounce } from '../hooks/useDebounce'
import { useAuth } from '../contexts/AuthContext'
import { dateFr, montantFr } from '../lib/format'

interface Compte {
  id: number; numero: string; nom: string; prenom: string | null
  raison_sociale?: string | null
  date_naissance: string | null; email: string | null; telephone?: string | null
  code_postal?: string | null; ville?: string | null
  date_inscription?: string | null; date_expiration: string | null
  solde_portefeuille?: number; actif: number | boolean
  fusionne_dans_id?: number | null
  niveau?: string; motifs?: string[]
}

interface Transfert { table: string; libelle: string; nb: number }
interface Apercu {
  garde: Compte; absorbe: Compte; transferts: Transfert[]; inscriptions?: { site_id: number; site: string | null; date_expiration: string | null }[]
  total: number; solde_transfere: number; deja_fusionne: boolean
}
interface Detail { table: string; libelle: string; transferes: number; conserves_sur_absorbe: number }
interface Resultat {
  garde: Compte; absorbe: Compte; detail: Detail[]
  total_transfere: number; reliquat: number; solde_transfere: number
}

const libelle = (c: Compte) =>
  c.raison_sociale || `${c.nom}${c.prenom ? ' ' + c.prenom : ''}`

function ChercheCompte({ label, exclu, onChoisir }: {
  label: string
  exclu?: number | null
  onChoisir: (c: Compte) => void
}) {
  const [q, setQ] = useState('')
  const [resultats, setResultats] = useState<Compte[]>([])
  const dq = useDebounce(q, 300)

  useEffect(() => {
    if (dq.trim().length < 2) { setResultats([]); return }
    let annule = false
    axios.get('/api/usagers', { params: { q: dq, limit: 8 } })
      .then(r => { if (!annule) setResultats((r.data?.items ?? []) as Compte[]) })
      .catch(() => { if (!annule) setResultats([]) })
    return () => { annule = true }
  }, [dq])

  return (
    <div>
      <label className="text-xs font-medium text-gray-600 block mb-1">{label}</label>
      <div className="relative">
        <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-300" />
        <input value={q} onChange={e => setQ(e.target.value)}
          placeholder="Nom, prénom, numéro de carte, adresse électronique…"
          className="w-full border border-gray-200 rounded-lg pl-9 pr-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
      </div>
      {resultats.length > 0 && (
        <ul className="mt-2 border border-gray-200 rounded-xl overflow-hidden divide-y divide-gray-100">
          {resultats.filter(c => c.id !== exclu).map(c => (
            <li key={c.id}>
              <button type="button" onClick={() => { onChoisir(c); setQ(''); setResultats([]) }}
                className="w-full text-left px-3 py-2 text-sm hover:bg-gray-50 flex items-center justify-between gap-2">
                <span className="truncate">
                  {libelle(c)} <span className="text-gray-400 text-xs">n° {c.numero}</span>
                </span>
                {!c.actif && <span className="text-xs text-gray-400 shrink-0">inactif</span>}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function FicheCompte({ compte, role, onRetirer }: {
  compte: Compte | null; role: 'garde' | 'absorbe'; onRetirer: () => void
}) {
  const garde = role === 'garde'
  if (!compte) {
    return (
      <div className="border border-dashed border-gray-200 rounded-xl p-4 text-sm text-gray-400">
        {garde ? 'Aucun compte conservé sélectionné.' : 'Aucun compte à absorber sélectionné.'}
      </div>
    )
  }
  return (
    <div className={clsx('rounded-xl p-4 border',
      garde ? 'border-emerald-200 bg-emerald-50' : 'border-amber-200 bg-amber-50')}>
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className={clsx('text-xs font-medium uppercase tracking-wide',
            garde ? 'text-emerald-700' : 'text-amber-700')}>
            {garde ? 'Compte conservé' : 'Compte absorbé puis désactivé'}
          </p>
          <p className="text-sm font-semibold text-gray-900 truncate">{libelle(compte)}</p>
          <p className="text-xs text-gray-500">n° {compte.numero}</p>
        </div>
        <button type="button" onClick={onRetirer} className="text-gray-400 hover:text-gray-600" aria-label="Retirer ce compte">
          <X size={15} />
        </button>
      </div>
      <dl className="mt-3 space-y-1 text-xs text-gray-600">
        <div className="flex gap-2"><dt className="w-32 text-gray-400">Naissance</dt><dd>{dateFr(compte.date_naissance)}</dd></div>
        <div className="flex gap-2"><dt className="w-32 text-gray-400">Courriel</dt><dd className="truncate">{compte.email || ''}</dd></div>
        <div className="flex gap-2"><dt className="w-32 text-gray-400">Inscription</dt><dd>{dateFr(compte.date_inscription)}</dd></div>
        <div className="flex gap-2"><dt className="w-32 text-gray-400">Expiration</dt><dd>{dateFr(compte.date_expiration)}</dd></div>
        <div className="flex gap-2"><dt className="w-32 text-gray-400">Porte-monnaie</dt><dd>{montantFr(compte.solde_portefeuille ?? 0)}</dd></div>
        <div className="flex gap-2"><dt className="w-32 text-gray-400">État</dt><dd>{compte.actif ? 'actif' : 'inactif'}</dd></div>
      </dl>
    </div>
  )
}

export default function AdminFusionUsagers() {
  const navigate = useNavigate()
  const { isAdminGeneral } = useAuth()

  const [garde, setGarde] = useState<Compte | null>(null)
  const [absorbe, setAbsorbe] = useState<Compte | null>(null)
  const [apercu, setApercu] = useState<Apercu | null>(null)
  const [proches, setProches] = useState<Compte[]>([])
  const [confirme, setConfirme] = useState(false)
  const [enCours, setEnCours] = useState(false)
  const [erreur, setErreur] = useState<string | null>(null)
  const [resultat, setResultat] = useState<Resultat | null>(null)

  // Comptes proches du compte conservé : la fusion part presque toujours d'un
  // doublon repéré, autant le proposer directement.
  useEffect(() => {
    setProches([])
    if (!garde) return
    let annule = false
    axios.get('/api/usagers/doublons', {
      params: {
        nom: garde.nom, prenom: garde.prenom ?? '',
        date_naissance: garde.date_naissance || undefined,
        email: garde.email || undefined,
        exclure_id: garde.id,
      },
    }).then(r => { if (!annule) setProches((r.data?.items ?? []) as Compte[]) })
      .catch(() => { if (!annule) setProches([]) })
    return () => { annule = true }
  }, [garde])

  // Aperçu chiffré dès que les deux comptes sont désignés.
  useEffect(() => {
    setApercu(null); setConfirme(false); setErreur(null)
    if (!garde || !absorbe) return
    let annule = false
    axios.get('/api/usagers/fusion/apercu', { params: { garde_id: garde.id, absorbe_id: absorbe.id } })
      .then(r => { if (!annule) setApercu(r.data as Apercu) })
      .catch(e => { if (!annule) setErreur(e?.response?.data?.detail ?? 'Aperçu impossible') })
    return () => { annule = true }
  }, [garde, absorbe])

  if (!isAdminGeneral) {
    return (
      <div className="p-8">
        <h1 className="text-2xl font-bold text-gray-900 mb-2">Fusion de comptes lecteurs</h1>
        <p className="text-sm text-gray-500">
          Cette opération est réservée à l'administration générale. Demandez la fusion
          à un administrateur de la bibliothèque.
        </p>
      </div>
    )
  }

  const lancer = () => {
    if (!garde || !absorbe) return
    setEnCours(true); setErreur(null)
    axios.post('/api/usagers/fusion', { garde_id: garde.id, absorbe_id: absorbe.id })
      .then(r => {
        setResultat(r.data as Resultat)
        setGarde(null); setAbsorbe(null); setApercu(null); setConfirme(false)
      })
      .catch(e => setErreur(e?.response?.data?.detail ?? 'La fusion a échoué'))
      .finally(() => setEnCours(false))
  }

  return (
    <div className="p-8 max-w-4xl">
      <div className="flex items-center gap-3 mb-2">
        <GitMerge size={20} className="text-primary" />
        <h1 className="text-2xl font-bold text-gray-900">Fusion de comptes lecteurs</h1>
      </div>
      <p className="text-sm text-gray-500 mb-6">
        Quand un lecteur possède deux comptes, tout est ramené sur celui que vous conservez :
        les prêts en cours et l'historique, les réservations, les amendes, les marqueurs et le
        solde du porte-monnaie. Le second compte est désactivé, jamais supprimé, et l'opération
        est inscrite au journal d'audit.
      </p>

      {resultat && (
        <div className="mb-6 rounded-xl border border-emerald-200 bg-emerald-50 p-4">
          <div className="flex items-start gap-3">
            <Check size={18} className="text-emerald-600 mt-0.5 shrink-0" />
            <div className="flex-1">
              <p className="text-sm font-medium text-emerald-800">
                Fusion effectuée : {resultat.total_transfere} élément(s) transféré(s) vers le
                compte n° {resultat.garde.numero}
                {resultat.solde_transfere ? `, dont ${montantFr(resultat.solde_transfere)} de porte-monnaie` : ''}.
              </p>
              <ul className="mt-2 text-xs text-emerald-900 space-y-0.5">
                {resultat.detail.map(d => (
                  <li key={d.table}>
                    {d.libelle} : {d.transferes}
                    {d.conserves_sur_absorbe > 0 &&
                      ` (${d.conserves_sur_absorbe} laissé(s) sur le compte absorbé : doublon déjà présent sur le compte conservé)`}
                  </li>
                ))}
              </ul>
              <p className="mt-2 text-xs text-emerald-900">
                Le compte n° {resultat.absorbe.numero} est désactivé et reste consultable.
              </p>
              <div className="mt-3 flex gap-2">
                <button onClick={() => navigate(`/usagers/${resultat.garde.id}`)}
                  className="px-3 py-1.5 bg-primary text-white rounded-lg text-xs font-medium hover:bg-primary-700">
                  Ouvrir le compte conservé
                </button>
                <button onClick={() => setResultat(null)}
                  className="px-3 py-1.5 bg-white border border-emerald-200 text-emerald-800 rounded-lg text-xs hover:bg-emerald-100">
                  Fusionner deux autres comptes
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      <div className="bg-white rounded-xl shadow-card p-6 space-y-5">
        <div className="grid grid-cols-2 gap-5">
          <div className="space-y-3">
            <ChercheCompte label="Compte à conserver" exclu={absorbe?.id} onChoisir={setGarde} />
            <FicheCompte compte={garde} role="garde" onRetirer={() => setGarde(null)} />
          </div>
          <div className="space-y-3">
            <ChercheCompte label="Compte à absorber" exclu={garde?.id} onChoisir={setAbsorbe} />
            <FicheCompte compte={absorbe} role="absorbe" onRetirer={() => setAbsorbe(null)} />
          </div>
        </div>

        {garde && !absorbe && proches.length > 0 && (
          <div className="rounded-xl border border-gray-200 p-4">
            <p className="text-sm font-medium text-gray-700 mb-2">
              Comptes proches de {libelle(garde)}
            </p>
            <ul className="space-y-2">
              {proches.map(c => (
                <li key={c.id} className="flex items-center justify-between gap-3">
                  <span className="text-sm text-gray-600 truncate">
                    {libelle(c)} <span className="text-gray-400 text-xs">n° {c.numero}</span>
                    {c.motifs?.length ? <span className="text-xs text-gray-400"> : {c.motifs.join(' · ')}</span> : null}
                  </span>
                  <button type="button" onClick={() => setAbsorbe(c)}
                    className="px-3 py-1.5 bg-gray-100 text-gray-600 rounded-lg text-xs hover:bg-gray-200 shrink-0">
                    Absorber ce compte
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}

        {erreur && (
          <p className="text-sm text-red-600">{erreur}</p>
        )}

        {apercu && (
          <div className="rounded-xl border border-gray-200 p-4">
            <div className="flex items-center gap-2 text-sm font-medium text-gray-700 mb-3">
              <span>n° {apercu.absorbe.numero}</span>
              <ArrowRight size={14} className="text-gray-400" />
              <span>n° {apercu.garde.numero}</span>
            </div>
            {!!apercu.inscriptions?.length && (
              <div className="mb-3 text-sm" data-testid="fusion-inscriptions">
                <p className="font-medium text-gray-700 mb-1">Inscriptions après fusion : chaque site garde son échéance</p>
                <ul className="text-xs text-gray-600 space-y-0.5">{apercu.inscriptions.map(i => <li key={i.site_id}>{i.site ?? `Site ${i.site_id}`} : {dateFr(i.date_expiration)}</li>)}</ul>
              </div>
            )}
            {apercu.transferts.length === 0 ? (
              <p className="text-sm text-gray-500">
                Le compte à absorber ne porte aucun prêt, aucune réservation ni aucune amende.
                Il sera simplement désactivé.
              </p>
            ) : (
              <table className="w-full text-sm">
                <caption className="sr-only">Éléments transférés par la fusion</caption>
                <tbody className="divide-y divide-gray-100">
                  {apercu.transferts.map(t => (
                    <tr key={t.table}>
                      <td className="py-1.5 text-gray-600">{t.libelle}</td>
                      <td className="py-1.5 text-right font-medium text-gray-900">{t.nb}</td>
                    </tr>
                  ))}
                  {apercu.solde_transfere > 0 && (
                    <tr>
                      <td className="py-1.5 text-gray-600">Solde du porte-monnaie</td>
                      <td className="py-1.5 text-right font-medium text-gray-900">
                        {montantFr(apercu.solde_transfere)}
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            )}

            <div className="mt-4 flex items-start gap-3 rounded-lg bg-amber-50 border border-amber-200 p-3">
              <AlertTriangle size={16} className="text-amber-500 shrink-0 mt-0.5" />
              <p className="text-xs text-amber-800">
                La fusion ne s'annule pas d'un clic : les rattachements devraient être repris un
                à un pour revenir en arrière. Vérifiez qu'il s'agit bien du même lecteur.
              </p>
            </div>

            <label className="mt-3 flex items-center gap-2 text-sm text-gray-600 cursor-pointer">
              <input type="checkbox" checked={confirme} onChange={e => setConfirme(e.target.checked)} />
              J'ai vérifié que ces deux comptes appartiennent au même lecteur.
            </label>

            <div className="mt-3 flex justify-end">
              <button type="button" onClick={lancer} disabled={!confirme || enCours}
                className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium shadow-btn hover:bg-primary-700 disabled:opacity-50">
                <GitMerge size={14} />
                {enCours ? 'Fusion en cours…' : 'Fusionner les deux comptes'}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
