import { useId, useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import axios from 'axios'
import { MessagesSquare, Send, ChevronDown, ChevronRight } from 'lucide-react'
import { usePreferencesIa } from '../hooks/usePreferencesIa'

/**
 * Agent conversationnel, côté interface professionnelle.
 *
 * Le panneau est replié par défaut : il complète la recherche, il ne la
 * remplace pas. La réponse affichée vient des seules notices et des seuls
 * articles retrouvés, et ses sources sont montrées avec elle : un agent doit
 * pouvoir vérifier d'où sort ce qu'on lui répond avant de le redire au public.
 *
 * Le panneau disparaît entièrement quand l'agent a éteint la fonction dans ses
 * préférences ; le serveur refuse alors aussi la requête, de sorte que rien ne
 * dépend de cet affichage.
 */

interface Source {
  id: number
  titre: string
  auteur?: string | null
  annee?: string | number | null
  disponibilite?: string
  lien?: string
}

interface Reponse {
  reponse: string
  sources: Source[]
  abstention?: boolean
  redaction?: string
}

export default function AssistantPanel({ questionInitiale = '' }: { questionInitiale?: string }) {
  const uid = useId()
  const [ouvert, setOuvert] = useState(false)
  const [question, setQuestion] = useState('')
  const { data: preferences } = usePreferencesIa()

  // À l'ouverture, la recherche en cours sert de point de départ : l'agent qui
  // n'a rien trouvé avec ses mots-clés reformule à partir d'eux.
  function basculer() {
    if (!ouvert && !question && questionInitiale) setQuestion(questionInitiale)
    setOuvert(o => !o)
  }

  const interroger = useMutation<Reponse, unknown, string>({
    mutationFn: (texte: string) =>
      axios.post('/api/assistant/question', { question: texte }).then(r => r.data),
  })

  if (preferences && !preferences.assistant) return null

  const reponse = interroger.data

  return (
    <section className="mt-3 max-w-2xl" aria-labelledby={`${uid}-titre`}>
      <button
        onClick={basculer}
        aria-expanded={ouvert}
        aria-controls={`${uid}-corps`}
        className="flex items-center gap-2 text-xs font-medium text-gray-500 hover:text-primary"
      >
        {ouvert ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
        <MessagesSquare size={13} className="text-primary" />
        <span id={`${uid}-titre`}>Poser une question au catalogue</span>
      </button>

      {ouvert && (
        <div id={`${uid}-corps`} className="mt-2 bg-white border border-gray-200 rounded-xl p-4">
          <label htmlFor={`${uid}-question`} className="text-xs text-gray-500 mb-1.5 block">
            Question en langage courant : la réponse ne sortira que des collections.
          </label>
          <div className="flex gap-2">
            <input
              id={`${uid}-question`}
              value={question}
              onChange={e => setQuestion(e.target.value)}
              onKeyDown={e => { if (e.key === 'Enter' && question.trim()) interroger.mutate(question.trim()) }}
              maxLength={500}
              placeholder="Avons-nous des ouvrages récents sur l'histoire de la Renaissance ?"
              className="flex-1 border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary"
            />
            <button
              onClick={() => { if (question.trim()) interroger.mutate(question.trim()) }}
              disabled={!question.trim() || interroger.isPending}
              className="flex items-center gap-1.5 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-40"
            >
              <Send size={13} /> {interroger.isPending ? 'Recherche…' : 'Demander'}
            </button>
          </div>

          {interroger.isError && (
            <p className="mt-3 text-sm text-red-600">
              {(interroger.error as { response?: { status?: number; data?: { detail?: string } } })?.response?.status === 403
                ? <>Fonction éteinte pour votre compte : <Link to="/preferences" className="underline">Préférences du compte</Link>.</>
                : ((interroger.error as { response?: { data?: { detail?: string } } })?.response?.data?.detail
                   ?? "La question n'a pas pu être traitée.")}
            </p>
          )}

          {reponse && (
            <div className="mt-4">
              <p className="text-sm text-gray-800 whitespace-pre-line leading-relaxed">{reponse.reponse}</p>
              {reponse.sources?.length > 0 && (
                <div className="mt-3 border-t border-gray-100 pt-3">
                  <p className="text-[11px] uppercase tracking-wide text-gray-400 mb-2">Sources</p>
                  <ul className="space-y-1.5">
                    {reponse.sources.map(s => (
                      <li key={s.id} className="text-sm">
                        <Link to={`/notices/${s.id}`} className="text-primary hover:underline font-medium">{s.titre}</Link>
                        {s.auteur && <span className="text-gray-500"> : {s.auteur}</span>}
                        {s.disponibilite && <span className="text-xs text-gray-400 ml-2">{s.disponibilite}</span>}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  )
}
