import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import axios from 'axios'
import { Check } from 'lucide-react'

// Arrêt d'une veille, depuis le lien qui figure au bas de chaque message.
//
// Aucun compte n'est demandé : le jeton porté par l'adresse suffit, comme pour
// toute désinscription. L'arrêt est demandé dès l'ouverture de la page, parce
// qu'un lecteur qui clique ce lien a déjà décidé ; lui faire confirmer une
// seconde fois serait une formalité sans objet.

export default function PublicIndexCentralVeilleArret() {
  const { jeton = '' } = useParams()
  const [etat, setEtat] = useState<'en_cours' | 'arrete' | 'introuvable'>('en_cours')

  useEffect(() => {
    axios.delete(`/api/public/index-central/veille/${encodeURIComponent(jeton)}`)
      .then(() => setEtat('arrete'))
      .catch(() => setEtat('introuvable'))
  }, [jeton])

  return (
    <div className="mx-auto max-w-2xl px-4 py-16 text-center">
      {etat === 'en_cours' && <p className="text-sm text-gray-500">Arrêt de la veille en cours…</p>}

      {etat === 'arrete' && (
        <>
          <Check size={32} className="mx-auto mb-3 text-green-600" />
          <h1 className="mb-2 text-2xl font-bold text-gray-900">Veille arrêtée</h1>
          <p className="text-sm text-gray-600">
            Vous ne recevrez plus de message pour cette recherche. Vos autres veilles,
            si vous en aviez, continuent normalement.
          </p>
        </>
      )}

      {etat === 'introuvable' && (
        <>
          <h1 className="mb-2 text-2xl font-bold text-gray-900">Veille introuvable</h1>
          <p className="text-sm text-gray-600">
            Cette veille a déjà été arrêtée, ou le lien est incomplet. Dans les deux cas,
            plus aucun message ne partira pour elle.
          </p>
        </>
      )}

      <Link to="/articles" className="mt-6 inline-block text-sm text-primary hover:underline">
        Revenir à la recherche
      </Link>
    </div>
  )
}
