import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'
import axios from 'axios'
import { ArrowLeft } from 'lucide-react'

import { Notice } from './PublicIndexCentral'

// Fiche d'une référence de l'index central, à son adresse pérenne.
//
// Cette adresse est le point stable auquel un enseignant renvoie ses étudiants,
// ou qu'un lecteur garde dans ses favoris : elle ne dépend ni de la recherche qui
// a mené à la référence, ni de la page de résultats où elle figurait. C'est aussi
// l'adresse que porte l'exigence d'un identifiant permanent par référence.
//
// La fiche affiche la même notice que la liste, résumé compris, et surtout les
// mêmes accès : le calcul est fait par le serveur à partir des bouquets
// souscrits, ici comme là.

export default function PublicIndexCentralReference() {
  const { id = '' } = useParams()

  const { data, isLoading, isError } = useQuery<any>({
    queryKey: ['public-index-central-reference', id],
    queryFn: () => axios.get(`/api/public/index-central/reference/${encodeURIComponent(id)}`)
      .then(r => r.data),
    retry: false,
  })

  return (
    <div className="max-w-3xl mx-auto px-4 py-10">
      <Link to="/articles" className="mb-6 inline-flex items-center gap-1.5 text-sm text-gray-500 hover:text-primary">
        <ArrowLeft size={14} /> Retour à la recherche
      </Link>

      {isLoading && <p className="text-sm text-gray-500">Chargement de la référence…</p>}

      {isError && (
        <>
          <h1 className="mb-2 text-2xl font-bold text-gray-900">Référence introuvable</h1>
          <p className="text-sm text-gray-600">
            Cette référence ne figure pas dans l'index. Elle a pu en être retirée, ou l'adresse
            est incomplète. La recherche permet de la retrouver par son titre.
          </p>
        </>
      )}

      {data && (
        <>
          <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-gray-400">
            Article ou publication
          </p>
          <Notice reference={data} lien={false} />
          <p className="mt-8 text-xs text-gray-400">
            Référence issue de l'index central de découverte. Les conditions d'accès affichées
            découlent des abonnements en cours de la bibliothèque.
          </p>
        </>
      )}
    </div>
  )
}
