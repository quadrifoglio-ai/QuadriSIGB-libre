import { useState, useId } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import {
  HelpCircle, Plus, X, ChevronRight, MessageSquare, Send, Trash2,
  AlertTriangle, Clock, CheckCircle2, Bot, Phone, Mail, Globe,
} from 'lucide-react'
import { dateFr, dateHeureFr } from '../lib/format'
import { useAuth } from '../contexts/AuthContext'
import { useConfirmation } from '../components/BoiteConfirmation'
import { detail } from '../components/EnrolementTotp'

interface Ticket {
  id: number; usager_id: number | null; agent_login: string; titre: string
  description: string; categorie: string; statut: string; reponse_ia: string
  urgence_ia: string; created_at: string; usager_nom: string; nb_commentaires: number
  commentaires?: { id: number; auteur: string; texte: string; source: string; created_at: string }[]
  nature?: string; gravite?: string | null; gravite_initiale?: string | null; accuse_le?: string | null
  pris_en_charge_le?: string | null; contournement_le?: string | null; resolu_le?: string | null; clos_le?: string | null
  suspendu_depuis?: string | null
  delais?: {
    accuse?: { echeance: string; le: string | null; repute: boolean; tenu: boolean | null }
    correction?: { echeance: string; le: string | null; tenu: boolean | null; retard_minutes: number; suspendu: boolean }
  }
}
interface FicheGuichet {
  plages_en_clair: string; ouvert: boolean; telephone: string; courriel: string; adresse_web: string
  niveaux: { code: string; libelle: string; definition: string }[]
}

const ACTIONS: { action: string; libelle: string; visible: (t: Ticket) => boolean; texte?: string }[] = [
  { action: 'accuser', libelle: 'Accuser réception', visible: t => !t.accuse_le && !t.resolu_le },
  { action: 'prendre_en_charge', libelle: 'Prendre en charge', visible: t => !t.pris_en_charge_le && !t.resolu_le },
  { action: 'suspendre', libelle: 'Suspendre le décompte', visible: t => !t.suspendu_depuis && !t.resolu_le, texte: "Motif de la suspension : ce que la collectivité doit apporter" },
  { action: 'reprendre', libelle: 'Reprendre le décompte', visible: t => !!t.suspendu_depuis },
  { action: 'contourner', libelle: 'Livrer un contournement', visible: t => !t.contournement_le && !t.resolu_le && !t.suspendu_depuis, texte: 'Procédure de contournement' },
  { action: 'resoudre', libelle: 'Livrer la correction', visible: t => !t.resolu_le && !t.suspendu_depuis, texte: 'Correction livrée' },
  { action: 'clore', libelle: 'Clore', visible: t => !!t.resolu_le && !t.clos_le },
  { action: 'rouvrir', libelle: 'Rouvrir', visible: t => !!t.resolu_le, texte: 'Motif de la réouverture' },
]

function Delai({ titre, echeance, le, tenu, note }: { titre: string; echeance?: string; le?: string | null; tenu?: boolean | null; note?: string }) {
  return (
    <div className="bg-gray-50 rounded-lg px-3 py-2 text-xs">
      <p className="text-gray-500">{titre}</p>
      <p className="text-gray-800">{le ? `fait le ${dateHeureFr(le)}` : echeance ? `avant le ${dateHeureFr(echeance)}` : ''}</p>
      {le && echeance && <p className="text-gray-400">échéance : {dateHeureFr(echeance)}</p>}
      <p className={clsx('font-medium', tenu === true ? 'text-green-700' : tenu === false ? 'text-red-600' : 'text-gray-500')}>
        {tenu === true ? 'délai tenu' : tenu === false ? 'délai dépassé' : 'en cours'}{note ? `, ${note}` : ''}
      </p>
    </div>
  )
}

const CATEGORIES = [
  { value: 'pret_retour', label: 'Prêt / Retour' },
  { value: 'inscription', label: 'Inscription' },
  { value: 'catalogue', label: 'Catalogue' },
  { value: 'reservation', label: 'Réservation' },
  { value: 'informatique', label: 'Informatique' },
  { value: 'suggestion', label: 'Suggestion' },
  { value: 'autre', label: 'Autre' },
]
const STATUTS = {
  ouvert: { label: 'Ouvert', color: 'bg-red-50 text-red-600', icon: AlertTriangle },
  en_cours: { label: 'En cours', color: 'bg-amber-50 text-amber-600', icon: Clock },
  resolu: { label: 'Résolu', color: 'bg-green-50 text-green-600', icon: CheckCircle2 },
  ferme: { label: 'Fermé', color: 'bg-gray-100 text-gray-400', icon: CheckCircle2 },
}
const URGENCES = { haute: 'bg-red-100 text-red-700', normale: 'bg-amber-50 text-amber-600', faible: 'bg-gray-50 text-gray-400' }

export default function Support() {
  const uid = useId()
  const qc = useQueryClient()
  const { isAdminGeneral, isDemo } = useAuth()
  const peutTraiter = isAdminGeneral && !isDemo
  const [demander, boite] = useConfirmation()
  const [filtreStatut, setFiltreStatut] = useState('')
  const [filtreNature, setFiltreNature] = useState('')
  const [nature, setNature] = useState<'demande' | 'anomalie'>('anomalie')
  const [gravite, setGravite] = useState('')
  const [erreur, setErreur] = useState('')
  const [geste, setGeste] = useState<null | { action: string; libelle: string; texte: string }>(null)
  const [gesteTexte, setGesteTexte] = useState('')
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [showNew, setShowNew] = useState(false)
  const [form, setForm] = useState({ titre: '', description: '', categorie: 'autre' })
  const [commentTexte, setCommentTexte] = useState('')

  const { data: tickets = [] } = useQuery<Ticket[]>({
    queryKey: ['support-tickets', filtreStatut, filtreNature],
    queryFn: () => axios.get('/api/support', { params: { statut: filtreStatut || undefined, nature: filtreNature || undefined } }).then(r => r.data),
  })
  const { data: fiche } = useQuery<FicheGuichet>({ queryKey: ['guichet'], queryFn: () => axios.get('/api/support/guichet').then(r => r.data) })
  const { data: ticketDetail } = useQuery<Ticket>({
    queryKey: ['support-ticket', selectedId],
    queryFn: () => axios.get(`/api/support/${selectedId}`).then(r => r.data),
    enabled: !!selectedId,
  })

  const createMut = useMutation({
    mutationFn: () => axios.post('/api/support', { ...form, nature, gravite: nature === 'anomalie' ? gravite : undefined }),
    onError: (e: unknown) => setErreur(detail(e, 'Le ticket n\'a pas été créé.')),
    onSuccess: r => { setErreur(''); qc.invalidateQueries({ queryKey: ['support-tickets'] }); setSelectedId(r.data.id); setShowNew(false); setForm({ titre: '', description: '', categorie: 'autre' }) },
  })
  const advanceMut = useMutation({
    mutationFn: (tid: number) => axios.patch(`/api/support/${tid}/statut`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['support-tickets'] }); qc.invalidateQueries({ queryKey: ['support-ticket', selectedId] }) },
  })
  const commentMut = useMutation({
    mutationFn: () => axios.post(`/api/support/${selectedId}/commentaires`, { texte: commentTexte }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['support-ticket', selectedId] }); setCommentTexte('') },
  })
  const actionMut = useMutation({
    mutationFn: (corps: { action: string; texte?: string }) => axios.post(`/api/support/${selectedId}/action`, corps),
    onSuccess: () => { setErreur(''); setGeste(null); setGesteTexte(''); qc.invalidateQueries({ queryKey: ['support-tickets'] }); qc.invalidateQueries({ queryKey: ['support-ticket', selectedId] }) },
    onError: (e: unknown) => setErreur(detail(e, 'Geste refusé.')),
  })
  const deleteMut = useMutation({
    mutationFn: (tid: number) => axios.delete(`/api/support/${tid}`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['support-tickets'] }); setSelectedId(null) },
  })

  const libelleGravite = (code?: string | null) => fiche?.niveaux.find(n => n.code === code)?.libelle ?? code
  const inputCls = "w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary"

  return (
    <div className="flex h-screen">
      {boite}
      {/* Liste tickets */}
      <div className="w-96 bg-white border-r border-gray-100 flex flex-col shrink-0">
        <div className="p-4 border-b border-gray-100 space-y-3">
          <div className="flex items-center justify-between">
            <h1 className="text-lg font-bold text-gray-900 flex items-center gap-2"><HelpCircle size={18} className="text-primary" /> Support</h1>
            <button onClick={() => setShowNew(true)} className="flex items-center gap-1 bg-primary text-white px-3 py-1.5 rounded-lg text-xs font-medium"><Plus size={13} /> Nouveau</button>
          </div>
          {fiche && (
            <div className={clsx('rounded-lg px-3 py-2 text-xs', fiche.ouvert ? 'bg-green-50 text-green-800' : 'bg-gray-50 text-gray-600')} data-testid="guichet-horaires">
              <p className="font-medium">Guichet {fiche.ouvert ? 'ouvert' : 'fermé'} : {fiche.plages_en_clair}</p>
              <p className="mt-0.5 flex flex-wrap gap-x-3">
                {fiche.telephone && <span className="inline-flex items-center gap-1"><Phone size={11} /> {fiche.telephone}</span>}
                {fiche.courriel && <span className="inline-flex items-center gap-1"><Mail size={11} /> {fiche.courriel}</span>}
                {fiche.adresse_web && <a href={fiche.adresse_web} className="inline-flex items-center gap-1 underline"><Globe size={11} /> guichet en ligne</a>}
              </p>
              <p className="mt-0.5">Toute anomalie déclarée ici reçoit son horodatage et ses échéances, à toute heure.</p>
            </div>
          )}
          <select aria-label="Nature des tickets" value={filtreNature} onChange={e => setFiltreNature(e.target.value)} className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm">
            <option value="">Toutes les natures</option>
            <option value="anomalie">Anomalies</option>
            <option value="demande">Demandes</option>
          </select>
          <select aria-label="Statut des tickets" value={filtreStatut} onChange={e => setFiltreStatut(e.target.value)} className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm">
            <option value="">Tous les statuts</option>
            {Object.entries(STATUTS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
          </select>
        </div>
        <div className="flex-1 overflow-auto">
          {tickets.map(t => {
            const s = STATUTS[t.statut as keyof typeof STATUTS] ?? STATUTS.ouvert
            return (
              <button key={t.id} onClick={() => setSelectedId(t.id)}
                className={clsx('w-full text-left px-4 py-3 border-b border-gray-50 hover:bg-gray-50',
                  selectedId === t.id && 'bg-primary/5 border-l-2 border-l-primary')}>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-medium text-gray-800 truncate">{t.titre}</span>
                  {t.nature !== 'anomalie' && <span className={clsx('text-[10px] px-2 py-0.5 rounded-full font-medium shrink-0', URGENCES[t.urgence_ia as keyof typeof URGENCES])}>{t.urgence_ia}</span>}
                </div>
                <div className="flex items-center gap-2 mt-1">
                  <span className={clsx('text-[10px] px-1.5 py-0.5 rounded font-medium', s.color)}>{s.label}</span>
                  {t.nature === 'anomalie' && <span className="text-[10px] px-1.5 py-0.5 rounded font-medium bg-violet-50 text-violet-700">{fiche?.niveaux.find(n => n.code === t.gravite)?.libelle ?? t.gravite}</span>}
                  {t.delais?.correction?.tenu === false && <span className="text-[10px] px-1.5 py-0.5 rounded font-medium bg-red-100 text-red-700">en retard</span>}
                  <span className="text-[10px] text-gray-400">{t.categorie}</span>
                  {t.nb_commentaires > 0 && <span className="text-[10px] text-gray-400 flex items-center gap-0.5"><MessageSquare size={9} />{t.nb_commentaires}</span>}
                </div>
                <p className="text-xs text-gray-400 mt-0.5">{t.usager_nom || t.agent_login} · {dateFr(t.created_at)}</p>
              </button>
            )
          })}
          {tickets.length === 0 && <div className="py-12 text-center text-gray-300 text-sm">Aucun ticket</div>}
        </div>
      </div>

      {/* Détail ticket */}
      <div className="flex-1 overflow-auto flex flex-col">
        {!selectedId && <div className="flex-1 flex items-center justify-center text-gray-300 text-sm">Sélectionnez un ticket</div>}
        {ticketDetail && (
          <>
            <div className="p-6 border-b border-gray-100">
              <div className="flex items-center justify-between mb-2">
                <h2 className="text-lg font-bold text-gray-900">{ticketDetail.titre}</h2>
                <div className="flex items-center gap-2">
                  {ticketDetail.statut !== 'ferme' && ticketDetail.nature !== 'anomalie' && (
                    <button onClick={() => advanceMut.mutate(ticketDetail.id)}
                      className="flex items-center gap-1.5 bg-primary text-white px-3 py-1.5 rounded-lg text-xs font-medium hover:bg-primary/90">
                      <ChevronRight size={13} /> {ticketDetail.statut === 'ouvert' ? 'Prendre en charge' : ticketDetail.statut === 'en_cours' ? 'Résoudre' : 'Fermer'}
                    </button>
                  )}
                  {peutTraiter && ticketDetail.nature !== 'anomalie' && (
                    <button aria-label="Supprimer ce ticket" onClick={async () => { if (await demander('Supprimer ce ticket ?', 'Supprimer')) deleteMut.mutate(ticketDetail.id) }}
                      className="p-1.5 rounded hover:bg-red-50 text-gray-400 hover:text-red-500"><Trash2 size={14} /></button>
                  )}
                </div>
              </div>
              <div className="flex items-center gap-3 text-xs text-gray-400">
                <span className={clsx('px-2 py-0.5 rounded font-medium', STATUTS[ticketDetail.statut as keyof typeof STATUTS]?.color)}>{ticketDetail.statut}</span>
                {ticketDetail.nature !== 'anomalie' && <span className={clsx('px-2 py-0.5 rounded font-medium', URGENCES[ticketDetail.urgence_ia as keyof typeof URGENCES])}>Urgence : {ticketDetail.urgence_ia}</span>}
                <span>{CATEGORIES.find(c => c.value === ticketDetail.categorie)?.label}</span>
                <span>{ticketDetail.usager_nom || ticketDetail.agent_login}</span>
                <span>{dateFr(ticketDetail.created_at)}</span>
              </div>
              {ticketDetail.description && <p className="mt-3 text-sm text-gray-700 bg-gray-50 rounded-lg p-4">{ticketDetail.description}</p>}
              {ticketDetail.nature === 'anomalie' && ticketDetail.delais?.correction && (
                <div className="mt-3" data-testid="delais">
                  <div className="grid sm:grid-cols-3 gap-2">
                    <div className="bg-gray-50 rounded-lg px-3 py-2 text-xs">
                      <p className="text-gray-500">Gravité</p>
                      <p className="text-gray-800 font-medium">{libelleGravite(ticketDetail.gravite)}{ticketDetail.gravite_initiale !== ticketDetail.gravite ? ` (déclarée ${libelleGravite(ticketDetail.gravite_initiale)?.toLowerCase()})` : ''}</p>
                      <p className="text-gray-500">Déclarée le {dateHeureFr(ticketDetail.created_at)}</p>
                    </div>
                    <Delai titre="Accusé de réception" echeance={ticketDetail.delais.accuse?.echeance} le={ticketDetail.delais.accuse?.le} tenu={ticketDetail.delais.accuse?.tenu} note={ticketDetail.delais.accuse?.repute ? 'réputé acquis' : undefined} />
                    <Delai titre="Correction" echeance={ticketDetail.delais.correction.echeance} le={ticketDetail.delais.correction.le} tenu={ticketDetail.delais.correction.tenu}
                      note={ticketDetail.delais.correction.suspendu ? 'décompte suspendu' : ticketDetail.delais.correction.retard_minutes ? `${ticketDetail.delais.correction.retard_minutes} min de retard` : undefined} />
                  </div>
                  {peutTraiter && (
                    <div className="flex flex-wrap gap-2 mt-3">
                      {ACTIONS.filter(a => a.visible(ticketDetail)).map(a => (
                        <button key={a.action} onClick={() => { setErreur(''); if (a.texte) { setGeste({ action: a.action, libelle: a.libelle, texte: a.texte }); setGesteTexte('') } else actionMut.mutate({ action: a.action }) }}
                          className="px-3 py-1.5 border border-gray-200 rounded-lg text-xs text-gray-700 hover:bg-gray-50">{a.libelle}</button>
                      ))}
                    </div>
                  )}
                  {geste && (
                    <div className="mt-3 border border-gray-200 rounded-lg p-3">
                      <label htmlFor="geste-texte" className="block text-xs text-gray-500 mb-1">{geste.texte}</label>
                      <textarea id="geste-texte" rows={2} className={inputCls} value={gesteTexte} onChange={e => setGesteTexte(e.target.value)} />
                      <div className="flex gap-2 mt-2">
                        <button onClick={() => setGeste(null)} className="px-3 py-1.5 border border-gray-200 rounded-lg text-xs text-gray-600">Annuler</button>
                        <button disabled={!gesteTexte.trim()} onClick={() => actionMut.mutate({ action: geste.action, texte: gesteTexte })} className="px-3 py-1.5 bg-primary text-white rounded-lg text-xs font-medium disabled:opacity-40">{geste.libelle}</button>
                      </div>
                    </div>
                  )}
                  {erreur && <p role="alert" className="text-sm text-red-600 mt-2">{erreur}</p>}
                </div>
              )}
            </div>

            {/* Commentaires */}
            <div className="flex-1 overflow-auto p-6 space-y-3">
              {(ticketDetail.commentaires ?? []).map(c => (
                <div key={c.id} className={clsx('rounded-xl px-4 py-3 max-w-[80%]',
                  c.source === 'ia' ? 'bg-purple-50 border border-purple-200 ml-auto' :
                  c.source === 'agent' ? 'bg-blue-50 border border-blue-200 ml-auto' :
                  'bg-gray-50 border border-gray-200')}>
                  <div className="flex items-center gap-2 mb-1">
                    {c.source === 'ia' && <Bot size={12} className="text-purple-500" />}
                    <span className="text-xs font-medium text-gray-600">{c.auteur}</span>
                    <span className="text-[10px] text-gray-400">{dateHeureFr(c.created_at)}</span>
                  </div>
                  <p className="text-sm text-gray-700 whitespace-pre-wrap">{c.texte}</p>
                </div>
              ))}
            </div>

            {/* Saisie commentaire */}
            {ticketDetail.statut !== 'ferme' && (
              <div className="p-4 border-t border-gray-100">
                <div className="flex gap-2">
                  <input value={commentTexte} onChange={e => setCommentTexte(e.target.value)}
                    onKeyDown={e => { if (e.key === 'Enter' && commentTexte.trim()) commentMut.mutate() }}
                    placeholder="Écrire un commentaire…" className={inputCls} />
                  <button onClick={() => { if (commentTexte.trim()) commentMut.mutate() }}
                    className="px-4 py-2 bg-primary text-white rounded-lg text-sm hover:bg-primary/90">
                    <Send size={14} />
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </div>

      {/* Modal nouveau ticket */}
      {showNew && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={() => setShowNew(false)}>
          <div className="bg-white rounded-2xl shadow-2xl p-6 max-w-md w-full mx-4" onClick={e => e.stopPropagation()}>
            <h2 className="font-semibold text-gray-900 mb-4">Nouveau ticket</h2>
            <div className="space-y-3">
              <fieldset className="flex gap-4 text-sm text-gray-700">
                <legend className="sr-only">Nature du ticket</legend>
                <label className="flex items-center gap-1.5"><input type="radio" name="nature" checked={nature === 'anomalie'} onChange={() => setNature('anomalie')} /> Anomalie du logiciel</label>
                <label className="flex items-center gap-1.5"><input type="radio" name="nature" checked={nature === 'demande'} onChange={() => setNature('demande')} /> Autre demande</label>
              </fieldset>
              {nature === 'anomalie' && (
                <div>
                  <label htmlFor="ticket-gravite" className="text-xs text-gray-500 mb-1 block">Gravité *</label>
                  <select id="ticket-gravite" value={gravite} onChange={e => setGravite(e.target.value)} className={inputCls}>
                    <option value="">Choisissez</option>
                    {fiche?.niveaux.map(n => <option key={n.code} value={n.code}>{n.libelle}</option>)}
                  </select>
                  {gravite && <p className="text-xs text-gray-500 mt-1">{fiche?.niveaux.find(n => n.code === gravite)?.definition}</p>}
                </div>
              )}
              <div><label htmlFor={`${uid}-1`} className="text-xs text-gray-500 mb-1 block">Titre *</label><input id={`${uid}-1`} value={form.titre} onChange={e => setForm(f => ({ ...f, titre: e.target.value }))} className={inputCls} autoFocus /></div>
              <div><label htmlFor={`${uid}-2`} className="text-xs text-gray-500 mb-1 block">Catégorie</label>
                <select id={`${uid}-2`} value={form.categorie} onChange={e => setForm(f => ({ ...f, categorie: e.target.value }))} className={inputCls}>
                  {CATEGORIES.map(c => <option key={c.value} value={c.value}>{c.label}</option>)}
                </select>
              </div>
              <div><label htmlFor={`${uid}-3`} className="text-xs text-gray-500 mb-1 block">Description</label>
                <textarea id={`${uid}-3`} value={form.description} onChange={e => setForm(f => ({ ...f, description: e.target.value }))} rows={4} className={inputCls + ' resize-none'} />
              </div>
              {erreur && <p role="alert" className="text-sm text-red-600">{erreur}</p>}
              <div className="flex gap-3 pt-2">
                <button onClick={() => setShowNew(false)} className="flex-1 px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600">Annuler</button>
                <button onClick={() => createMut.mutate()} disabled={!form.titre.trim() || createMut.isPending || (nature === 'anomalie' && !gravite)}
                  className="flex-1 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">
                  {createMut.isPending ? 'Triage IA…' : 'Créer'}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
