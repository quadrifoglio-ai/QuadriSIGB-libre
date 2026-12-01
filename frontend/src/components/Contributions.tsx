/**
 * Bloc « Contributions des lecteurs » à intégrer dans la fiche publique
 * d'une notice. Affiche les contributions validées + formulaire de
 * soumission (transcription, correction OCR, identification, témoignage).
 */
import { useState, useId } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Users, MessageSquare, Type, Eye, ScanText, Send, ShieldAlert } from 'lucide-react'
import { usePatronAuth } from '../contexts/PublicAuthContext'

type Type = 'transcription' | 'correction_ocr' | 'identification' | 'temoignage' | 'annotation'

const LABELS: Record<Type, string> = {
  transcription: 'Transcription',
  correction_ocr: 'Correction d\'OCR',
  identification: 'Identification',
  temoignage: 'Témoignage',
  annotation: 'Annotation',
}

const ICONS: Record<Type, any> = {
  transcription: Type,
  correction_ocr: ScanText,
  identification: Eye,
  temoignage: MessageSquare,
  annotation: MessageSquare,
}

interface Contribution {
  id: number
  type_contribution: Type
  contenu: string
  auteur: string
  created_at: string
  page?: number | null
  notice_image_id?: number | null
}

interface PublicParams {
  contributions_actif?: string
  contributions_types_actifs?: string
  contributions_anonymes?: string
}

export default function Contributions({ noticeId }: { noticeId: number }) {
  const uid = useId()
  const qc = useQueryClient()
  const { token: patronToken, patron } = usePatronAuth()
  const [showForm, setShowForm] = useState(false)
  const [type, setType] = useState<Type>('transcription')
  const [contenu, setContenu] = useState('')
  const [auteurLibelle, setAuteurLibelle] = useState('')
  const [submitted, setSubmitted] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const { data: params } = useQuery<PublicParams>({
    queryKey: ['public-params'],
    queryFn: () => axios.get('/api/public/params').then(r => r.data),
    staleTime: 60_000,
  })

  const actif = params?.contributions_actif === '1' || params?.contributions_actif === 'true'
  const anonymesAutorises = params?.contributions_anonymes === '1' || params?.contributions_anonymes === 'true'
  const typesActifs = (params?.contributions_types_actifs ?? 'transcription,correction_ocr,identification,temoignage')
    .split(',').map(s => s.trim()).filter(Boolean) as Type[]

  const { data: contribs = [] } = useQuery<Contribution[]>({
    queryKey: ['contributions', noticeId],
    queryFn: () => axios.get(`/api/public/contributions/notice/${noticeId}`).then(r => r.data),
    enabled: !!noticeId && actif,
  })

  const submitMut = useMutation({
    mutationFn: () => {
      const headers: Record<string, string> = {}
      if (patronToken) headers.Authorization = `Bearer ${patronToken}`
      return axios.post(
        '/api/public/contributions',
        {
          type_contribution: type,
          notice_id: noticeId,
          contenu,
          auteur_libelle: patron ? undefined : (auteurLibelle || undefined),
        },
        { headers }
      )
    },
    onSuccess: () => {
      setSubmitted(true)
      setShowForm(false)
      setContenu('')
      setAuteurLibelle('')
      qc.invalidateQueries({ queryKey: ['contributions', noticeId] })
    },
    onError: (err: any) => {
      setError(err?.response?.data?.detail ?? 'Échec de l\'envoi')
    },
  })

  if (!actif) return null

  const canSubmit = patron || anonymesAutorises

  return (
    <section className="mt-8 border-t border-gray-100 pt-6">
      <h2 className="text-sm font-semibold text-gray-700 mb-4 flex items-center gap-2">
        <Users size={15} className="text-primary" /> Contributions des lecteurs
      </h2>

      {contribs.length === 0 && (
        <p className="text-xs text-gray-400 italic mb-4">
          Aucune contribution publiée pour ce document. Soyez le premier !
        </p>
      )}

      {contribs.length > 0 && (
        <ul className="space-y-3 mb-6">
          {contribs.map(c => {
            const Icon = ICONS[c.type_contribution] ?? MessageSquare
            return (
              <li key={c.id} className="bg-white border border-gray-100 rounded-lg p-4">
                <div className="flex items-center gap-2 text-xs text-gray-400 mb-2">
                  <Icon size={12} className="text-primary" />
                  <span className="font-medium text-gray-600">{LABELS[c.type_contribution]}</span>
                  <span>·</span>
                  <span>{c.auteur}</span>
                  <span>·</span>
                  <span>{new Date(c.created_at).toLocaleDateString('fr-FR')}</span>
                  {c.page && <><span>·</span><span>page {c.page}</span></>}
                </div>
                <p className="text-sm text-gray-700 whitespace-pre-line">{c.contenu}</p>
              </li>
            )
          })}
        </ul>
      )}

      {submitted && (
        <p className="text-sm text-green-700 bg-green-50 border border-green-100 rounded-lg px-4 py-3 mb-4">
          Merci ! Votre contribution est en attente de modération.
        </p>
      )}

      {!canSubmit && !showForm && (
        <p className="text-xs text-gray-400">
          <ShieldAlert size={12} className="inline mr-1" />
          Connectez-vous à votre espace lecteur pour proposer une contribution.
        </p>
      )}

      {canSubmit && !showForm && (
        <button
          onClick={() => { setShowForm(true); setSubmitted(false); setError(null) }}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-primary/10 text-primary text-sm hover:bg-primary/20"
        >
          <Send size={13} /> Proposer une contribution
        </button>
      )}

      {showForm && (
        <form
          onSubmit={e => { e.preventDefault(); setError(null); submitMut.mutate() }}
          className="bg-white border border-gray-100 rounded-xl p-5 space-y-4"
        >
          <div>
            <label htmlFor={`${uid}-1`} className="block text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">
              Type de contribution
            </label>
            <select
              id={`${uid}-1`}
              value={type}
              onChange={e => setType(e.target.value as Type)}
              className="w-full px-3 py-2 border border-gray-200 rounded-lg text-sm bg-white"
            >
              {typesActifs.map(t => (
                <option key={t} value={t}>{LABELS[t]}</option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor={`${uid}-2`} className="block text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">
              Votre contribution
            </label>
            <textarea
              id={`${uid}-2`}
              value={contenu}
              onChange={e => setContenu(e.target.value)}
              required
              minLength={5}
              maxLength={50000}
              rows={6}
              placeholder={
                type === 'transcription' ? 'Transcrivez le texte du document…'
                : type === 'correction_ocr' ? 'Indiquez la correction à apporter au texte reconnu automatiquement…'
                : type === 'identification' ? 'Qui ? Où ? Quand ? Tout détail complémentaire utile…'
                : 'Partagez votre témoignage, anecdote ou commentaire…'
              }
              className="w-full px-3 py-2 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"
            />
            <p className="text-[10px] text-gray-400 mt-1">{contenu.length} / 50 000 caractères</p>
          </div>

          {!patron && anonymesAutorises && (
            <div>
              <label htmlFor={`${uid}-3`} className="block text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">
                Signature (facultatif)
              </label>
              <input
                id={`${uid}-3`}
                type="text"
                value={auteurLibelle}
                onChange={e => setAuteurLibelle(e.target.value)}
                maxLength={120}
                placeholder="ex. M. Dupont, chercheur"
                className="w-full px-3 py-2 border border-gray-200 rounded-lg text-sm"
              />
            </div>
          )}

          {error && (
            <p className="text-sm text-red-600 bg-red-50 border border-red-100 rounded-lg px-3 py-2">{error}</p>
          )}

          <p className="text-[11px] text-gray-400">
            Votre contribution sera relue par l'équipe documentaire avant d'être publiée.
          </p>

          <div className="flex items-center gap-2">
            <button
              type="submit"
              disabled={submitMut.isPending || contenu.length < 5}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-primary text-white text-sm hover:bg-primary/90 disabled:opacity-50"
            >
              <Send size={13} /> {submitMut.isPending ? 'Envoi…' : 'Envoyer'}
            </button>
            <button
              type="button"
              onClick={() => { setShowForm(false); setError(null) }}
              className="text-sm text-gray-400 hover:text-gray-700"
            >
              Annuler
            </button>
          </div>
        </form>
      )}
    </section>
  )
}
