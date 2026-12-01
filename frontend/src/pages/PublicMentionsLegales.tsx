import { useQuery } from '@tanstack/react-query'
import axios from 'axios'

export default function PublicMentionsLegales() {
  const { data: params = {} } = useQuery({
    queryKey: ['public-params'],
    queryFn: () => axios.get('/api/public/params').then(r => r.data),
  })
  const nomBib = (params as any).nom_bibliotheque || 'La bibliothèque'

  return (
    <div className="max-w-3xl mx-auto px-4 py-10 space-y-8">
      <h1 className="text-3xl font-bold text-gray-900">Mentions légales</h1>

      <section>
        <h2 className="text-lg font-semibold text-gray-900 mb-2">Éditeur du site</h2>
        <p className="text-sm text-gray-700 leading-relaxed">
          Le présent site est édité par la collectivité gestionnaire de {nomBib}.
          Les informations relatives à l'éditeur (nom, adresse, SIRET) sont disponibles auprès de l'établissement.
        </p>
      </section>

      <section>
        <h2 className="text-lg font-semibold text-gray-900 mb-2">Directeur de la publication</h2>
        <p className="text-sm text-gray-700 leading-relaxed">
          Le directeur de la publication est le représentant légal de la collectivité gestionnaire de {nomBib},
          ou la personne à qui il délègue cette responsabilité. Son nom est affiché à l'accueil de l'établissement
          et communiqué sur demande.
        </p>
      </section>

      <section>
        <h2 className="text-lg font-semibold text-gray-900 mb-2">Hébergement</h2>
        <p className="text-sm text-gray-700 leading-relaxed">
          Ce site est hébergé au sein de l'Union européenne, conformément aux exigences du RGPD applicables aux collectivités territoriales.
        </p>
      </section>

      <section>
        <h2 className="text-lg font-semibold text-gray-900 mb-2">Éditeur du logiciel</h2>
        <p className="text-sm text-gray-700 leading-relaxed">
          <a href="https://quadrifoglio.ai" target="_blank" rel="noopener noreferrer" className="text-primary font-medium hover:underline">
            Quadrifoglio.ai
          </a>{' '}
          édite <strong>QuadriSIGB</strong>, système intégré de gestion de bibliothèque, et le met à la disposition
          de la collectivité dans le cadre d'un contrat de service.
        </p>
        <p className="text-sm text-gray-700 leading-relaxed mt-2">
          © 2026 Quadrifoglio.ai. Logiciel publié sous licence AGPL 3.
        </p>
      </section>

      <section>
        <h2 className="text-lg font-semibold text-gray-900 mb-2">Protection des données personnelles</h2>
        <p className="text-sm text-gray-700 leading-relaxed">
          Les données personnelles collectées sur ce site (nom, email via le formulaire de contact ; numéro de carte et historique de prêts pour les usagers connectés)
          sont traitées dans le cadre de la mission de service public de la bibliothèque.
        </p>
        <p className="text-sm text-gray-700 leading-relaxed mt-2">
          Conformément au RGPD et à la loi Informatique et Libertés, vous disposez d'un droit d'accès, de rectification, de suppression
          et de portabilité de vos données. Pour exercer ces droits, contactez la bibliothèque.
        </p>
        <p className="text-sm text-gray-700 leading-relaxed mt-2">
          Les statistiques de fréquentation sont collectées via <strong>Matomo</strong>, hébergé en interne (pas de transfert de données hors UE).
          Aucun cookie tiers n'est utilisé.
        </p>
      </section>

      <section>
        <h2 className="text-lg font-semibold text-gray-900 mb-2">Propriété intellectuelle</h2>
        <p className="text-sm text-gray-700 leading-relaxed">
          Les contenus éditoriaux (textes, images) publiés sur ce site sont la propriété de la collectivité éditrice,
          sauf mention contraire. Les données bibliographiques sont issues du catalogue de la bibliothèque.
        </p>
      </section>

      <section>
        <h2 className="text-lg font-semibold text-gray-900 mb-2">Cookies</h2>
        <p className="text-sm text-gray-700 leading-relaxed">
          Ce site utilise uniquement des cookies techniques nécessaires au fonctionnement (session de connexion).
          Aucun cookie publicitaire ou de profilage n'est déposé. Le suivi statistique Matomo est configuré
          pour respecter le consentement et ne nécessite pas de bandeau cookie (exemption CNIL).
        </p>
      </section>
    </div>
  )
}
