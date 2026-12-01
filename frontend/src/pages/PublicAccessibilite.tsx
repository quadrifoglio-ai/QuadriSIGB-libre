import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { Check, AlertCircle } from 'lucide-react'

export default function PublicAccessibilite() {
  const { data: params = {} } = useQuery({
    queryKey: ['public-params'],
    queryFn: () => axios.get('/api/public/params').then(r => r.data),
  })

  const nomBib = (params as any).nom_bibliotheque || 'La bibliothèque'
  const dateDeclaration = (params as any).accessibilite_declaration_date
  const contact = (params as any).accessibilite_contact

  return (
    <div className="max-w-3xl mx-auto px-4 py-10 space-y-8">

      <div>
        <h1 className="text-3xl font-bold text-gray-900">Accessibilité</h1>
        <p className="text-gray-500 mt-2">Déclaration d'accessibilité du site de {nomBib}</p>
      </div>

      {/* Statut */}
      <div className="bg-amber-50 border border-amber-200 rounded-2xl p-6">
        <div className="flex items-start gap-3">
          <AlertCircle size={20} className="text-amber-600 shrink-0 mt-0.5" />
          <div>
            <p className="font-semibold text-amber-800">Partiellement conforme</p>
            <p className="text-sm text-amber-700 mt-1">
              Ce site est partiellement conforme au <a href="https://accessibilite.numerique.gouv.fr" target="_blank" rel="noopener noreferrer" className="underline">Référentiel Général d'Amélioration de l'Accessibilité (RGAA 4.1)</a>.
              Un audit complet par un organisme certifié n'a pas encore été réalisé.
            </p>
          </div>
        </div>
      </div>

      {/* Ce qui est fait */}
      <div className="bg-white rounded-2xl border border-gray-200 p-6">
        <h2 className="text-lg font-semibold text-gray-900 mb-4">Ce que nous avons fait</h2>
        <p className="text-sm text-gray-600 mb-4">
          L'accessibilité a été intégrée dès la conception du site. Les mesures suivantes ont été mises en œuvre :
        </p>
        <div className="grid sm:grid-cols-2 gap-3">
          {[
            "Affichage adapté depuis toutes les pages : contraste renforcé, grands caractères, texte espacé, sans animation",
            'Version allégée sans script ni image pour les connexions à bas débit',
            'HTML sémantique (header, nav, main, footer)',
            'Hiérarchie des titres cohérente (h1 → h3)',
            'Labels associés à tous les champs de formulaire',
            'Textes alternatifs sur les images',
            'Contrastes de couleurs vérifiés (ratio ≥ 4.5:1)',
            'Navigation au clavier sur les composants interactifs',
            'Attributs ARIA sur les menus, modales et listes',
            'Lien d\'évitement « Aller au contenu principal »',
            'Indication des liens ouvrant un nouvel onglet',
            'Support de la touche Échap pour fermer les menus',
          ].map((item, i) => (
            <div key={i} className="flex items-start gap-2 text-sm text-gray-700">
              <Check size={14} className="text-green-500 shrink-0 mt-0.5" />
              {item}
            </div>
          ))}
        </div>
      </div>

      {/* Ce qui reste */}
      <div className="bg-white rounded-2xl border border-gray-200 p-6">
        <h2 className="text-lg font-semibold text-gray-900 mb-4">Ce qu'il reste à faire</h2>
        <p className="text-sm text-gray-600 mb-4">
          Toutes les corrections automatisables ont été appliquées. Pour aller plus loin, un <strong>audit complet par un expert accessibilité certifié</strong> est nécessaire. Cet audit couvre :
        </p>
        <ul className="space-y-2 text-sm text-gray-700">
          <li className="flex items-start gap-2">
            <AlertCircle size={14} className="text-amber-500 shrink-0 mt-0.5" />
            Tests avec lecteurs d'écran (NVDA, JAWS, VoiceOver)
          </li>
          <li className="flex items-start gap-2">
            <AlertCircle size={14} className="text-amber-500 shrink-0 mt-0.5" />
            Navigation complète au clavier et vérification des pièges de focus
          </li>
          <li className="flex items-start gap-2">
            <AlertCircle size={14} className="text-amber-500 shrink-0 mt-0.5" />
            Vérification des 106 critères RGAA sur un échantillon représentatif de pages
          </li>
          <li className="flex items-start gap-2">
            <AlertCircle size={14} className="text-amber-500 shrink-0 mt-0.5" />
            Rédaction du rapport de conformité et plan d'actions correctives
          </li>
        </ul>
      </div>

      {/* Informations légales */}
      <div className="text-sm text-gray-500 space-y-2">
        <h2 className="text-base font-semibold text-gray-700">Informations</h2>
        {dateDeclaration && <p>Cette déclaration a été établie le {dateDeclaration}.</p>}
        <p>Technologies utilisées : HTML5, CSS (Tailwind), JavaScript (React), ARIA WAI.</p>
        <p>
          Référentiel : <a href="https://accessibilite.numerique.gouv.fr" target="_blank" rel="noopener noreferrer" className="underline hover:text-primary">RGAA 4.1</a> : {' '}
          basé sur les <a href="https://www.w3.org/TR/WCAG21/" target="_blank" rel="noopener noreferrer" className="underline hover:text-primary">WCAG 2.1 niveau AA</a>.
        </p>
        <p>
          Pour signaler un problème d'accessibilité, adressez-vous à {nomBib}
          {contact ? <> : <a href={`mailto:${contact}`} className="underline text-primary hover:text-primary/80">{contact}</a></> : null}.
        </p>
      </div>
    </div>
  )
}
