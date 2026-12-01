import { useState } from 'react'
import { flushSync } from 'react-dom'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'
import { ChevronRight, Shield } from 'lucide-react'
import { clsx } from 'clsx'

// ── Types ─────────────────────────────────────────────────────────────────────

type Section = { id: string; title: string; content: React.ReactNode }
type Chapter = { id: string; title: string; sections: Section[] }

// ── Composants de mise en forme ───────────────────────────────────────────────

const H2 = ({ children }: { children: React.ReactNode }) => (
  <h2 className="text-xl font-bold text-gray-900 mb-4 pb-2 border-b border-gray-100">{children}</h2>
)
const H3 = ({ children }: { children: React.ReactNode }) => (
  <h3 className="text-base font-semibold text-gray-800 mt-6 mb-2">{children}</h3>
)
const H4 = ({ children }: { children: React.ReactNode }) => (
  <h4 className="text-sm font-semibold text-gray-700 mt-4 mb-1.5">{children}</h4>
)
const P = ({ children }: { children: React.ReactNode }) => (
  <p className="text-sm text-gray-600 leading-relaxed mb-3">{children}</p>
)
const Li = ({ children }: { children: React.ReactNode }) => (
  <li className="text-sm text-gray-600 leading-relaxed flex gap-2">
    <ChevronRight size={13} className="text-primary mt-0.5 shrink-0" />
    <span>{children}</span>
  </li>
)
const Ul = ({ children }: { children: React.ReactNode }) => (
  <ul className="space-y-1.5 mb-3">{children}</ul>
)
const Ol = ({ children }: { children: React.ReactNode }) => (
  <ol className="list-decimal list-inside space-y-1.5 mb-3">{children}</ol>
)
const Code = ({ children }: { children: React.ReactNode; block?: boolean }) => (
  <code className="bg-gray-100 text-primary text-xs px-1.5 py-0.5 rounded font-mono">{children}</code>
)
const Pre = ({ children }: { children: React.ReactNode }) => (
  <pre className="bg-gray-900 text-green-300 text-xs rounded-xl p-4 overflow-x-auto mb-4 font-mono leading-relaxed">{children}</pre>
)
const Badge = ({ children, color = 'blue' }: { children: React.ReactNode; color?: string }) => (
  <span className={clsx('inline-block text-xs font-medium px-2 py-0.5 rounded-full mr-1',
    color === 'blue' ? 'bg-blue-50 text-blue-700' :
    color === 'green' ? 'bg-green-50 text-green-700' :
    color === 'amber' ? 'bg-amber-50 text-amber-700' :
    color === 'violet' ? 'bg-violet-50 text-violet-700' :
    'bg-gray-100 text-gray-600')}>{children}</span>
)
const Note = ({ children }: { children: React.ReactNode }) => (
  <div className="bg-amber-50 border border-amber-200 rounded-xl px-4 py-3 text-sm text-amber-800 mb-4">{children}</div>
)
const Tip = ({ children }: { children: React.ReactNode }) => (
  <div className="bg-blue-50 border border-blue-200 rounded-xl px-4 py-3 text-sm text-blue-800 mb-4">{children}</div>
)

// ── CONTENU FONCTIONNEL ───────────────────────────────────────────────────────

const FUNC_CHAPTERS: Chapter[] = [
  {
    id: 'intro', title: 'Présentation',
    sections: [{
      id: 'overview', title: 'Vue d\'ensemble',
      content: (
        <>
          <H2>QuadriSIGB : Vue d'ensemble</H2>
          <P>QuadriSIGB est le système intégré de gestion de bibliothèque édité par Quadrifoglio.ai pour les bibliothèques publiques françaises. Il couvre l'ensemble du cycle documentaire : catalogage, recherche, gestion des usagers, circulation et portail public.</P>
          <H3>Modules disponibles</H3>
          <Ul>
            <Li><strong>Catalogage</strong> : saisie UNIMARC avec grilles paramétrables, exemplaires, autorités, imports multi-formats</Li>
            <Li><strong>Recherche</strong> : moteur full-text Meilisearch avec facettes paramétrables (auteur, sujet, langue…)</Li>
            <Li><strong>Usagers</strong> : fichier des inscrits, abonnements, porte-monnaie, familles, amendes</Li>
            <Li><strong>Circulation</strong> : prêt, retour, prolongation, réservations, quotas par type d'abonnement</Li>
            <Li><strong>Périodiques</strong> : abonnements, bulletinage, état de collection</Li>
            <Li><strong>RFID</strong> : platine Bibliotheca staffConnect (prêt, retour, sécurisation des tags)</Li>
            <Li><strong>SIP2</strong> : serveur SIP2 intégré pour automates de prêt (avec stunnel TLS). Compatible automates Bibliotheca, Nedap, 3M : à valider par un test en conditions réelles</Li>
            <Li><strong>NCIP</strong> : serveur NCIP (Z39.83) en HTTP/XML sur <Code>/api/ncip</Code> pour automates et partage de ressources (LookupUser, LookupItem, CheckOutItem, CheckInItem, RenewItem, RequestItem, CancelRequestItem). Activable via le paramètre <Code>ncip_actif</Code></Li>
            <Li><strong>Site public</strong> : catalogue public, portail Mon compte, agenda alimenté par le module Action culturelle, CMS pages & menu, carrousels, listes de lecture, avis et commentaires, fil RSS, alertes DSI</Li>
            <Li><strong>Import / Convertisseur</strong> : import UNIMARC, MARC21, MarcXML, Intermarc, Dublin Core ; conversion entre formats</Li>
            <Li><strong>Acquisitions</strong> : fournisseurs, commandes, réception, facturation, suggestions d'achat, politique documentaire</Li>
            <Li><strong>Matériel</strong> : inventaire, réservations et prêt d'équipements (tablettes, liseuses, robots…)</Li>
            <Li><strong>Action culturelle</strong> : workflow complet : Événements, inscriptions, présence, statistiques</Li>
            <Li><strong>Évaluation</strong> : rapport mensuel, statistiques à la demande, rapport SLL, fréquentation Matomo</Li>
            <Li><strong>Amendes & suspensions</strong> : gestion des amendes de retard et suspensions d'usagers</Li>
            <Li><strong>Notifications</strong> : lettres de rappel (retard, réservation disponible, abonnement expirant) par email, SMS et papier</Li>
            <Li><strong>Administration</strong> : grilles, facettes, types d'abonnement, types de document, utilisateurs pro, horaires, site public</Li>
          </Ul>

          <H3>Tri des listes</H3>
          <P>Toutes les listes de données (catalogue, usagers, circulation, réservations, acquisitions, administration…) sont <strong>triables par colonne</strong> : un clic sur l'en-tête trie, un second inverse le sens (indicateur ▲▼). Tri alphanumérique naturel, valeurs vides en fin de liste. Comportement homogène dans toute l'application.</P>

          <H3>Raccourcis clavier : parti pris</H3>
          <P>QuadriSIGB privilégie <strong>7 raccourcis universels</strong> et une <strong>palette de commandes Ctrl+K</strong> plutôt qu'une liste de 30 raccourcis à mémoriser. L'objectif : productivité immédiate sans formation, efficacité croissante avec l'usage.</P>
          <Ul>
            <Li><strong>Ctrl+K</strong> : palette de commandes : navigation vers n'importe quelle page + accès aux raccourcis contextuels de l'écran courant. <em>À connaître en priorité, remplace 90 % du besoin de mémoriser.</em></Li>
            <Li><strong>F2</strong> : bascule Mode Accueil ↔ Mode complet</Li>
            <Li><strong>Tab / Shift+Tab</strong> : champ suivant / précédent dans les formulaires</Li>
            <Li><strong>Entrée</strong> : valider / confirmer / ouvrir l'élément sélectionné</Li>
            <Li><strong>Échap</strong> : annuler / fermer une modal / revenir en arrière</Li>
            <Li><strong>/</strong> : focus sur le champ recherche de la page courante</Li>
            <Li><strong>Ctrl+S</strong> : enregistrer la fiche en cours (usager, notice...)</Li>
          </Ul>
          <P><strong>Raccourcis spécifiques par écran</strong> : exposés automatiquement dans la palette Ctrl+K sous la section « Raccourcis de la page ». Exemples : sur l'écran Recherche, ↑/↓ parcourent les résultats ; sur Usager, Ctrl+S enregistre et Échap revient à la liste.</P>
          <Tip>L'agent qui oublie un raccourci ouvre Ctrl+K et tape ce qu'il cherche : la palette trouve l'action correspondante, sans rien avoir à mémoriser.</Tip>

          <H3>Mode Accueil (zéro formation)</H3>
          <P>Le raccourci <strong>F2</strong> bascule instantanément vers le mode Accueil : une interface simplifiée avec 4 gros boutons (Catalogue, Prêt, Retour, Réservations). Pensé pour éliminer toute friction à la prise de poste.</P>
          <P>{"Conçu pour les agents occasionnels ou les bénévoles : aucune formation nécessaire, l'interface se comprend au premier regard. Appuyer à nouveau sur F2 revient au mode complet."}</P>
          <P>{"Après un choix depuis l'écran d'accueil, la barre latérale se replie automatiquement pour maximiser l'espace de travail. Elle reste dépliable à tout moment via le bouton chevron en haut de la colonne."}</P>

          <H3>Choix du site au login</H3>
          <P>{"À la connexion, si le réseau comporte plusieurs sites, un écran propose à l'agent de choisir sa bibliothèque. Ce choix est mémorisé dans le navigateur : les connexions suivantes passent directement au tableau de bord sans redemander le site."}</P>
          <P>Pour changer de site ultérieurement, déplier la barre latérale et utiliser le sélecteur de site en bas.</P>
          <Tip>{"Sur un poste fixe de banque de prêt, la configuration se fait une seule fois : login + choix du site. Les jours suivants, l'agent se connecte et appuie sur F2 : opérationnel en 3 secondes."}</Tip>

          <H3>Barre latérale repliable</H3>
          <P>{"La barre latérale peut être repliée ou dépliée par tous les utilisateurs via le bouton chevron en haut. En mode replié, seules les icônes des modules sont affichées. L'état (replié/déplié) est mémorisé dans le navigateur."}</P>
        </>
      ),
    }],
  },
  {
    id: 'modules-optionnels', title: 'Modules optionnels',
    sections: [{
      id: 'modules-principe', title: 'Principe et activation',
      content: (
        <>
          <H2>Modules optionnels</H2>
          <P>QuadriSIGB s'adresse à des bibliothèques de natures différentes. Certaines fonctions n'ont de sens que pour une partie d'entre elles : une médiathèque de lecture publique n'a pas de notices à verser dans un catalogue collectif universitaire, et une bibliothèque d'université n'a pas besoin du portage à domicile. Plutôt que de livrer à tout le monde des écrans sans objet, ces fonctions sont regroupées en modules optionnels, éteints à l'installation.</P>
          <P>Un module éteint n'existe pas, du point de vue de l'utilisateur comme de celui d'un programme : son entrée de menu n'apparaît pas, et ses adresses répondent « ressource introuvable ». Ce point est important et distingue les modules du masquage de menu : masquer une entrée sans fermer la route laisserait la fonction accessible à qui connaît l'adresse.</P>

          <H3>Les trois modules</H3>
          <Ul>
            <Li><strong>Ressources électroniques</strong> : décrire, activer et donner accès aux abonnements numériques. Base de connaissance des bouquets alimentée par les fichiers KBART, chargement des bouquets publiés par BACON, activation avec période d'essai et dates de début et de fin, sélection de titres à l'intérieur d'un bouquet, champs locaux conservés lors des mises à jour, comparaison de bouquets, résolveur de liens conduisant le lecteur au texte intégral, listes alphabétique et thématique des ressources au catalogue public. Ce module intéresse toute bibliothèque abonnée à des revues ou distribuant du livre numérique.</Li>
            <Li><strong>Index central de découverte</strong> : chercher à l'article et au chapitre dans un index de plusieurs centaines de millions de références, à côté du catalogue local. Recherche unique avec facettes communes, adresse pérenne pour chaque référence, enrichissement par les données locales, filtre « ce à quoi nous avons accès » calculé depuis les bouquets activés, veille thématique sur les nouveautés.</Li>
            <Li><strong>Enseignement supérieur</strong> : les circuits propres aux bibliothèques universitaires : écriture vers le catalogue collectif avec exemplarisation et protection des champs locaux, corpus des licences nationales, fédération d'identité pour les personnels et les étudiants, mesure des usages des ressources électroniques et rapports normalisés, échanges avec le système financier de l'établissement, exports au modèle entités-relations pour la transition bibliographique.</Li>
          </Ul>

          <H3>Activer un module</H3>
          <P>Le chemin est <strong>Administration puis Modules optionnels</strong>. L'écran liste les trois modules, avec le détail de ce que chacun ouvre, l'état courant, et un interrupteur. La bascule est immédiate : ni redémarrage, ni intervention sur le serveur, ni fichier de configuration à modifier. Seul un administrateur général peut la faire.</P>
          <P>Chaque module affiche l'identifiant du paramètre qui le porte, par exemple <Code>module_ressources_electroniques</Code>. Cet identifiant se retrouve dans les paramètres généraux et dans le journal d'audit ; il est utile pour un diagnostic à distance.</P>

          <H3>Dépendances entre modules</H3>
          <P>L'index central de découverte et le module Enseignement supérieur s'appuient tous deux sur les Ressources électroniques : sans base de connaissance des bouquets, l'un ne saurait pas dire au lecteur à quoi il a accès, et l'autre n'aurait pas de collections à mesurer. Un module dont un prérequis est éteint ne peut donc pas être activé, et son interrupteur reste inactif avec la mention de ce qu'il faut activer d'abord.</P>
          <P>La réciproque est protégée de la même façon : on ne peut pas éteindre les Ressources électroniques tant qu'un module qui en dépend est encore actif. Le message indique lequel éteindre en premier, plutôt que de refuser sans explication.</P>

          <H3>Ce que voient les lecteurs</H3>
          <P>Deux des trois modules portent la mention <strong>visible des lecteurs</strong>. Elle signale que l'activation ne change pas seulement l'interface professionnelle mais aussi le catalogue public : nouvelles listes de ressources, liens d'accès au texte intégral, onglet de recherche à l'article. Pour ces modules, l'activation demande une confirmation, afin qu'elle ne soit jamais un effet de bord d'un clic distrait.</P>
          <P>Le module Enseignement supérieur, lui, ne touche qu'aux circuits professionnels et à l'authentification : rien n'apparaît au catalogue public.</P>

          <H3>Éteindre un module</H3>
          <P>L'extinction est immédiate et sans perte : les données saisies sous un module restent en base et réapparaissent telles quelles à la réactivation. Éteindre un module n'est donc pas une opération risquée, et c'est le bon réflexe si une fonction a été activée par erreur ou si un abonnement n'est pas reconduit.</P>
          <Note>Toute activation et toute extinction sont inscrites au journal d'audit, avec l'auteur, la date et l'indication de la visibilité publique du module concerné. Un changement d'affichage du catalogue public reste ainsi explicable après coup.</Note>
          <Tip>Pour une démonstration devant un public de lecture publique, laisser les trois modules éteints : l'application se présente alors exactement comme une solution de médiathèque, sans vocabulaire universitaire ni écran sans objet.</Tip>
        </>
      ),
    }, {
      id: 'bouquets', title: 'Charger et gérer un bouquet',
      content: (
        <>
          <H2>Charger et gérer un bouquet de ressources électroniques</H2>
          <P>Cet écran est accessible par <strong>Catalogue puis Ressources électroniques</strong>, une fois le module du même nom activé. Il rassemble cinq volets : les bouquets souscrits, le catalogue national dans lequel on va les chercher, les fournisseurs, le journal des chargements et la comparaison de deux bouquets.</P>

          <H3>Ce qu'est un bouquet</H3>
          <P>Un bouquet est un ensemble de revues ou de livres numériques acquis d'un seul mouvement auprès d'un fournisseur. Sa liste de titres change plusieurs fois par an : des revues entrent, d'autres sortent, les années couvertes s'étendent. Décrire un bouquet, c'est donc entretenir cette liste, et non la saisir une fois pour toutes.</P>

          <H3>Charger un bouquet depuis le catalogue national</H3>
          <P>Le volet <strong>Catalogue national</strong> interroge la base de connaissance de l'agence bibliographique de l'enseignement supérieur, qui publie en accès libre les listes de titres de plus de mille cinq cents bouquets, licences nationales comprises. Cherchez par nom de fournisseur ou par identifiant, puis cliquez sur <strong>Charger</strong>.</P>
          <P>La colonne <strong>État local</strong> distingue trois situations : le bouquet n'est pas chargé, il est chargé et à jour, ou bien la version publiée est plus récente que la vôtre. Dans ce dernier cas le bouton devient <strong>Rafraîchir</strong>.</P>
          <P>Un bouquet chargé naît <strong>non actif</strong>. Charger la liste des titres et rendre la ressource visible aux lecteurs sont deux décisions distinctes : la première est un travail de description, la seconde engage ce que voit le public.</P>

          <H3>Charger un bouquet absent du catalogue national</H3>
          <P>Créez d'abord un <strong>bouquet local</strong> depuis le volet des bouquets souscrits, avec un identifiant de votre choix, puis déposez la liste de titres depuis sa fiche. Le format attendu est celui de la norme d'échange KBART, que tous les fournisseurs savent produire. La tabulation, le point-virgule et la virgule sont acceptés : le séparateur est reconnu tout seul.</P>

          <H3>Ce que le rafraîchissement ne touche jamais</H3>
          <P>C'est le point le plus important de cet écran. Trois informations vous appartiennent et survivent à tous les rafraîchissements : le <strong>rattachement d'un titre à une notice</strong> de votre catalogue, l'<strong>appartenance à la sélection</strong> quand le bouquet est acheté au titre, et les <strong>champs locaux</strong>. Vous pouvez donc décrire, trier et annoter sans craindre de perdre ce travail à la prochaine mise à jour du fournisseur.</P>
          <P>En revanche, les colonnes venues du fournisseur, intitulé, identifiants, années couvertes, embargo, adresse d'accès, sont réécrites à chaque chargement, et ne sont pas modifiables dans la fiche. Pour ajouter une information à un titre, passez par un champ local.</P>

          <H3>Les titres retirés</H3>
          <P>Quand un titre quitte un bouquet, il n'est pas supprimé mais <strong>marqué retiré</strong>, avec la date. Il sort des compteurs et du catalogue public, mais reste consultable en cochant <strong>Titres retirés</strong> dans la liste. Vous conservez ainsi la trace de ce qui a été accessible et jusqu'à quand, ce qui est régulièrement demandé lors d'une réclamation de lecteur. Si le titre revient dans une version ultérieure, il est simplement dé-marqué.</P>

          <H3>Un bouquet acheté au titre</H3>
          <P>Certains bouquets s'achètent par sélection et non en totalité. Chargez la liste complète, puis cliquez sur <strong>Tout décocher</strong> et cochez les titres acquis. Si le fournisseur vous a envoyé la liste des titres retenus, déposez-la directement : le bouton <strong>Déposer les titres retenus</strong> coche ceux qui correspondent et laisse les autres intacts. Le rapprochement se fait sur l'identifiant du fournisseur, puis sur les identifiants normalisés, puis sur le titre.</P>

          <H3>Quand un même titre figure dans plusieurs bouquets</H3>
          <P>Le cas est fréquent, et la comparaison de deux bouquets Cairn suffit à le montrer. Le champ <strong>Priorité</strong> de la fiche départage : le bouquet dont la priorité est la plus élevée fournit le lien d'accès proposé au lecteur. Réglez-la en fonction de la qualité de l'accès, pas de l'ordre alphabétique.</P>

          <H3>Comparer avant de renouveler</H3>
          <P>Le volet <strong>Comparer deux bouquets</strong> répond à la question qui se pose à chaque échéance : que perdrait-on en quittant celui-ci, que gagnerait-on en prenant celui-là, et qu'y a-t-il en double. Les effectifs affichés sont toujours complets ; les listes détaillées sont bornées, et l'écran vous le dit quand c'est le cas.</P>

          <H3>Commander un bouquet depuis sa fiche</H3>
          <P>Le volet <strong>Ligne de commande</strong> de la fiche ouvre une ligne dans le module des acquisitions sans rien ressaisir : le fournisseur, l'intitulé affiché, le coût annuel, la période d'abonnement, le nombre de titres retenus et l'exercice sont repris de la fiche. L'acquéreur choisit l'exercice et la ligne de crédit d'imputation. La fiche <strong>Ouvrir une commande depuis un bouquet</strong> détaille ce circuit.</P>
          <P>La ligne va sur un <strong>bon existant ou sur un nouveau bon</strong>. Les bons proposés sont les brouillons en cours pour le même fournisseur : plusieurs bouquets d'un même éditeur se regroupent ainsi sur une seule commande. Un bon déjà envoyé n'accepte plus de ligne, et un bon adressé à un autre fournisseur est refusé, une commande n'ayant qu'un destinataire.</P>
          <P>Le rattachement se lit <strong>dans les deux sens</strong>. La ligne de commande nomme le bouquet qu'elle finance et y conduit ; la fiche du bouquet liste les commandes qui l'ont payé, avec leur exercice et leur montant. Si aucun coût annuel n'est saisi, la ligne est tout de même créée, à zéro, et le compte rendu indique qu'elle reste à compléter.</P>
          <P>Le compte fournisseur du module des acquisitions est rapproché de celui de la base de connaissance, puis le lien est retenu pour les renouvellements suivants. Quand aucun compte ne correspond, il est ouvert à partir de la fiche fournisseur ; vous pouvez aussi en désigner un autre, une ressource étant parfois diffusée par plusieurs éditeurs.</P>
          <Note>Un bouquet acquis par <strong>licence nationale</strong> ou en <strong>libre accès</strong> ne se commande pas : l'établissement y a droit sans dépense ; lui ouvrir une ligne fabriquerait une pièce comptable pour un engagement qui n'existe pas. Le volet l'explique à la place du formulaire. Les titres des licences nationales entrent au catalogue par le signalement des corpus, dans les circuits de l'enseignement supérieur.</Note>

          <H3>Vérifier ce qui s'est passé</H3>
          <P>Le <strong>journal des imports</strong> conserve chaque chargement avec ses chiffres : lignes lues, titres créés, mis à jour, retirés, et lignes rejetées. Une ligne rejetée est une ligne du fichier sans titre de publication, et son numéro est indiqué. Une colonne inconnue n'interrompt jamais un chargement : elle est signalée et ignorée, pour qu'un fournisseur qui ajoute une colonne ne bloque pas dix mille titres.</P>
          <Note>Le retrait des titres absents est <strong>désactivé par défaut</strong> lors du dépôt d'un fichier, parce qu'un envoi de fournisseur est souvent un extrait : l'appliquer viderait le bouquet. Ne cochez la case que si le fichier est bien la liste complète.</Note>
          <Tip>Un bouquet actif ne peut pas être supprimé. Passez-le d'abord en non actif : vous constatez l'effet sur le catalogue public avant de perdre définitivement la description et les champs locaux.</Tip>
        </>
      ),
    }, {
      id: 'esr-commande-bouquet', title: 'Ouvrir une commande depuis un bouquet',
      content: (
        <>
          <H2>Ouvrir une ligne de commande depuis la fiche d'un bouquet</H2>
          <P>La base de connaissance décrit ce que la bibliothèque donne à lire. Le module des acquisitions décrit ce qu'elle dépense. Les deux se rejoignent au renouvellement d'un abonnement électronique. C'est là que la ressaisie apparaissait : le fournisseur, l'intitulé, la période, le nombre de titres et le montant figuraient déjà sur la fiche du bouquet, mais il fallait les recopier dans le bon de commande. Une recopie produit des écarts. Un écart entre la description et l'engagement se paie à la clôture de l'exercice.</P>

          <H3>Chemin d'activation</H3>
          <P>Aucun réglage au-delà de l'activation du module. Ouvrir <Badge>Catalogue → Ressources électroniques</Badge>, cliquer sur un bouquet, puis utiliser le volet <strong>Ligne de commande</strong> de la colonne de gauche. Le droit de module acquisitions ouvre cette fonction : l'acquéreur prépare ainsi les bons sans détenir les droits d'administration de la base de connaissance, qui servent à décrire les bouquets.</P>

          <H3>Ce que la ligne reprend de la fiche</H3>
          <P>Le volet annonce d'emblée ce que la ligne portera : l'intitulé affiché du bouquet, la <strong>période d'abonnement</strong> telle que ses dates de début et de fin la donnent et le <strong>nombre de titres retenus</strong>, c'est-à-dire les titres sélectionnés et non retirés de la liste du fournisseur. Ces deux informations sont recopiées dans la description de la notice d'acquisition, lisible depuis le bon. Une sélection de quarante titres et une acquisition de la totalité du catalogue d'un éditeur ne se négocient pas au même prix. Le bon doit dire lequel des deux a été commandé.</P>
          <P>Le fournisseur est rapproché du répertoire des acquisitions, puis le lien est retenu pour les reconductions suivantes. Vous pouvez désigner un autre compte, une même ressource étant parfois facturée par un groupement de commandes plutôt que par le diffuseur qui la sert.</P>

          <H3>L'exercice et la ligne de crédit se choisissent avant d'engager</H3>
          <P>L'exercice proposé est celui de la date de début de l'abonnement, l'année en cours à défaut : un abonnement qui court à partir de janvier prochain s'engage sur l'exercice suivant et non sur celui du jour où l'on prépare le bon. Le montant proposé est le coût annuel de la fiche. Ces valeurs restent modifiables, parce que c'est le devis reçu qui fait foi et non la fiche.</P>
          <P>La <strong>ligne de crédit</strong> se choisit dans la liste des enveloppes de l'exercice retenu, qui suit l'année saisie. Seules les enveloppes terminales sont proposées : une enveloppe qui en regroupe d'autres tient son exécution de ses filles : un engagement porté sur elle ne serait compté nulle part. Le choix peut rester vide, l'imputation se faisant alors par les critères des enveloppes, comme pour toute commande saisie dans le module des acquisitions.</P>

          <H3>L'engagement suit le circuit de toutes les commandes</H3>
          <P>Rien n'est calculé à part pour les ressources électroniques. La ligne créée est une ligne de commande ordinaire : son montant net est calculé par la base ; le suivi budgétaire le compte comme <strong>engagé</strong> dès que le bon passe au statut envoyé, exactement comme pour un livre imprimé. Tant que le bon reste en brouillon, rien n'est engagé, ce qui laisse le temps de compléter le montant au vu du devis. L'imputation nommée sur une ligne de crédit prime alors sur les critères : la somme n'est comptée qu'une fois, sur l'enveloppe désignée.</P>

          <H3>Le rattachement se lit dans les deux sens</H3>
          <P>La ligne de commande nomme le bouquet qu'elle finance et y conduit. La fiche du bouquet liste en retour les commandes qui l'ont payé, avec leur exercice, leur montant et la ligne de crédit sur laquelle elles ont été imputées. Une seule notice d'acquisition existe par bouquet, mise à jour à chaque reconduction plutôt que dupliquée.</P>
          <Note>Un bouquet acquis par <strong>licence nationale</strong> ou en <strong>libre accès</strong> ne se commande pas : l'établissement y a droit sans dépense ; lui ouvrir une ligne fabriquerait une pièce comptable pour un engagement qui n'existe pas. Le volet l'explique à la place du formulaire et nomme le circuit de remplacement.</Note>
          <Tip>Sans coût annuel sur la fiche, la ligne est créée à zéro et le compte rendu indique qu'elle reste à compléter : le bon s'ouvre dès la décision de reconduction, sans attendre le devis.</Tip>
        </>
      ),
    }, {
      id: 'esr-licence-onixpl', title: "Charger une licence au format ONIX-PL",
      content: (
        <>
          <H2>Charger les termes d'une licence au format ONIX-PL</H2>
          <P>Le contrat d'abonnement dit ce que la liste de titres ne dit pas : ce que les lecteurs ont le droit de faire du texte. Imprimer un article, en déposer une copie dans un espace de cours, le fournir au titre du prêt entre bibliothèques, fouiller le texte à des fins de recherche, conserver l'accès aux années souscrites après la fin de l'abonnement. Ces questions arrivent tous les jours au service de documentation électronique. La réponse dormait dans un fichier bureautique posé sur un disque partagé. ONIX-PL est le format d'échange dans lequel les éditeurs et les groupements de négociation publient ces termes.</P>

          <H3>Chemin d'activation</H3>
          <P>Aucun réglage préalable. Ouvrir <Badge>Catalogue → Ressources électroniques</Badge>, cliquer sur un bouquet, puis le volet <strong>Licence et accès simultanés</strong>. Le bouton <strong>ONIX-PL</strong> ouvre le sélecteur de fichier, le bouton <strong>Saisir</strong> ouvre le formulaire de description manuelle. Le dépôt d'un fichier et la modification d'une licence relèvent de l'administration du module ; la consultation est ouverte à tout agent, parce qu'un collègue de la banque de renseignement a besoin de lire le contrat sans pouvoir le modifier.</P>

          <H3>Ce que le fichier apporte</H3>
          <P>Chaque clause devient une ligne, rangée dans sa section : usages autorisés, conditions de fourniture, accès après la fin du contrat, conditions financières, clauses générales. Chaque ligne porte son statut, la première chose que l'on cherche dans un contrat : permis, interdit, sans objet ou muet. Le silence du contrat est conservé comme tel plutôt que traduit en interdiction, parce qu'un silence se négocie alors qu'une interdiction s'applique. La condition attachée à une clause et la catégorie d'utilisateur qu'elle vise sont reprises quand le fichier les porte.</P>
          <P>Le nombre d'accès simultanés autorisé est lu au passage, qu'il soit écrit dans une condition de fourniture ou dans la quantité attachée à un usage. Il alimente la limite affichée avec les accès de la ressource, décrite dans sa propre fiche.</P>

          <H3>Un usage inconnu garde le libellé de l'éditeur</H3>
          <P>Le vocabulaire ONIX-PL compte plusieurs centaines de codes et s'enrichit à chaque révision. Un code que l'application ne sait pas traduire n'est ni écarté ni traduit au hasard : il est enregistré sous le libellé exact du fichier ; la ligne est signalée comme portant ce libellé d'origine. Une clause écrite par l'éditeur reste ainsi visible, même hors du vocabulaire courant. Le compte rendu d'import en donne le nombre, ce qui permet de juger la qualité du fichier reçu.</P>

          <H3>Un fichier incomplet produit un rapport et non une erreur</H3>
          <P>Les fichiers reçus des éditeurs sont souvent partiels. Une clause sans type d'usage ne dit rien : elle est écartée nommément, avec son rang dans le fichier ; le reste de l'import se poursuit. Un statut hors vocabulaire fait passer la clause en « à vérifier » sans la perdre. Le compte rendu reste attaché à la licence et se relit sous le détail du contrat. Un fichier qui n'est pas un XML lisible ou qui ne porte aucune clause est refusé par une phrase qui dit pourquoi : c'est l'argument à envoyer au fournisseur.</P>

          <H3>Sans fichier, le contrat se saisit à la main</H3>
          <P>Tous les éditeurs ne publient pas leurs licences dans ce format. Le formulaire décrit alors le contrat par son intitulé, sa référence, sa période et son nombre d'accès simultanés. Les deux entrées alimentent le même modèle : un bouquet décrit à la main aujourd'hui pourra recevoir demain un fichier sans rien perdre.</P>

          <H3>Un nouvel import remplace les termes et respecte vos corrections</H3>
          <P>Réimporter un fichier remplace les termes de la licence, comme un fichier de titres remplace la liste d'un bouquet : garder les anciens à côté des nouveaux produirait un contrat qui dit une chose et son contraire. En revanche, un nombre d'accès simultanés corrigé à la main après lecture du contrat signé n'est pas écrasé ; le compte rendu signale que le fichier proposait une autre valeur.</P>
          <Note>Une licence peut être laissée à l'état de <strong>projet</strong> pendant une négociation. Elle est alors visible des bibliothécaires mais ne s'applique pas : ni sa limite d'accès simultanés ni ses termes ne sont donnés pour le contrat en vigueur.</Note>
          <Tip>Demandez le fichier ONIX-PL au moment de la signature : c'est là que le fournisseur est le plus disposé à le produire.</Tip>
        </>
      ),
    }, {
      id: 'esr-acces-simultanes', title: 'Les accès simultanés autorisés',
      content: (
        <>
          <H2>Le nombre d'accès simultanés autorisé par le contrat</H2>
          <P>Un lecteur se voit refuser une connexion par la plateforme d'un éditeur en pleine période de partiels. Il se présente à la banque de renseignement, où la question posée est toujours la même : combien de personnes ont le droit d'être connectées en même temps sur cette ressource ; est-ce bien cela qui vient de se produire. La réponse est dans le contrat d'abonnement. Elle est désormais dans l'application, à côté de l'accès, sur les trois écrans où on la cherche.</P>

          <H3>Chemin d'activation</H3>
          <P>Aucun réglage préalable. Ouvrir <Badge>Catalogue → Ressources électroniques</Badge>, cliquer sur un bouquet, puis le volet <strong>Licence et accès simultanés</strong>. Saisir la valeur ou la laisser venir du fichier ONIX-PL. La correction relève de l'administration du module ; la lecture est ouverte à tout agent connecté.</P>

          <H3>La limite est portée par la licence</H3>
          <P>Le nombre d'accès simultanés vit sur la licence et non sur le bouquet, pour une raison de fait : c'est une clause du contrat, que chaque reconduction renégocie. Un abonnement reconduit trois fois produit trois licences, avec trois périodes et éventuellement trois limites différentes. Celle qui s'applique est celle dont la période couvre le jour même. Une licence échue n'impose plus rien, une licence à venir n'impose rien encore et une licence à l'état de projet ne s'applique jamais. Vous n'avez donc rien à supprimer au moment d'une reconduction : la nouvelle licence prend la main d'elle-même ; l'ancienne reste consultable pour justifier un usage passé.</P>
          <P>Un champ laissé vide signifie que le contrat ne le précise pas, ce qui n'est pas la même chose qu'un accès illimité. La valeur <Code>0</Code> dit l'accès illimité, qui s'affiche comme tel. La distinction a une conséquence pratique : un contrat muet appelle une question au fournisseur, un accès illimité est une réponse.</P>

          <H3>Où la limite s'affiche</H3>
          <P>Elle accompagne l'accès partout où l'accès est proposé. Sur la <strong>fiche de la notice côté professionnel</strong>, sous chaque bouquet qui couvre le titre, ce qui permet de répondre au lecteur sans quitter l'écran. Sur la <strong>fiche publique de la notice</strong>, sous le lien « Accéder au texte intégral », dans la même colonne d'informations que la période couverte et l'embargo. Dans les <strong>résultats de l'index central</strong>, à côté du bouquet qui donne l'accès. Elle figure aussi dans la réponse du résolveur de liens, ce qui la rend disponible pour un service extérieur qui interroge l'application.</P>
          <P>La formulation est toujours la même et nomme sa source : le contrat. Le lecteur qui lit « 25 accès simultanés autorisés par le contrat » comprend que la limite vient de l'éditeur et non d'un rationnement décidé par sa bibliothèque. C'est ce qui distingue cette information d'une restriction de service.</P>

          <H3>Ce que l'application ne fait pas</H3>
          <P>Elle ne refuse aucune connexion en son nom. Le décompte des sessions se fait sur la plateforme de l'éditeur, qui seul le connaît : l'application ne voit ni les connexions en cours ni leur durée. Compter à sa place reviendrait à fermer la porte à un lecteur que l'éditeur aurait laissé entrer ou à en laisser passer un que l'éditeur refusera. La limite est donc une information transmise, pas une règle appliquée. C'est aussi ce qui la distingue du <strong>prêt numérique</strong>, où le nombre de licences porté par l'exemplaire est décompté par l'application parce que c'est elle qui accorde le prêt.</P>

          <H3>Le rapport avec les autres conditions d'accès</H3>
          <P>Trois conditions cumulatives gouvernent déjà l'accès à un titre : le bouquet actif et dans sa période de validité, le titre sélectionné et non retiré, l'année demandée dans la couverture, embargo appliqué. Le nombre d'accès simultanés ne s'ajoute pas à cette liste. Il ne fait jamais disparaître un accès de l'écran, même quand le contrat n'autorise qu'un seul lecteur à la fois : il qualifie l'accès affiché.</P>
          <Note>Vérifiez cette valeur au moment de la reconduction. Le passage d'un accès à trois accès simultanés est l'un des points de négociation les plus faciles à obtenir sur un abonnement de revue. C'est aussi la première cause de mécontentement des lecteurs en période d'examens.</Note>
          <Tip>Le coût par usage et la limite d'accès simultanés se lisent ensemble : une ressource très consultée dont le contrat n'autorise qu'un accès à la fois est le meilleur dossier pour demander un élargissement.</Tip>
        </>
      ),
    }, {
      id: 'index-central-constituer', title: "Constituer l'index central",
      content: (
        <>
          <H2>Constituer et tenir l'index central de découverte</H2>
          <P>Le catalogue décrit ce que la bibliothèque détient : des livres, des revues, des documents. L'index central répond à une autre question, celle que pose un étudiant ou un chercheur qui cherche un article précis sans savoir dans quelle revue il a paru. Il porte donc sur des articles, des chapitres et des communications, à l'échelle de plusieurs centaines de millions de références, et il vient à côté du catalogue sans s'y substituer.</P>
          <P>L'écran est accessible par <strong>Catalogue puis Index central</strong>, une fois le module du même nom activé. Il rassemble cinq volets : l'état de l'index, les chantiers d'ingestion, une recherche d'essai, l'enrichissement local et les veilles des lecteurs.</P>

          <H3>Ce que l'index sait, et ce qu'il ne décide pas</H3>
          <P>L'index dit ce qui <em>existe</em>. Il ne dit pas ce à quoi vos lecteurs ont <em>accès</em> : cette seconde question est tranchée par le module des ressources électroniques, à partir des bouquets que vous avez décrits et activés. Les deux se rejoignent au moment de l'affichage, où chaque référence est rapprochée de vos abonnements par son identifiant de revue. C'est ce qui permet au lecteur de filtrer sur « ce à quoi nous donnons accès » sans que vous ayez rien à saisir de plus : votre base de connaissance de bouquets fait ce travail.</P>
          <P>Cette séparation explique la dépendance entre les deux modules. L'index central ne peut pas être activé si les ressources électroniques ne le sont pas : il saurait afficher des références, mais serait incapable de dire lesquelles sont ouvertes à vos lecteurs, ce qui les mettrait devant des liens qui ne mènent nulle part.</P>

          <H3>Créer l'index avant la première ingestion</H3>
          <P>Le bouton <strong>Créer ou vérifier l'index</strong> prépare l'index sur le moteur de recherche : réglages de langue, champs interrogés, champs qui portent les facettes. L'opération est sans effet si l'index existe déjà, et elle peut donc être relancée sans risque, par exemple après une mise à jour de l'application qui ajouterait une facette. Le volet d'état rappelle quel moteur est en service et combien de références sont indexées.</P>

          <H3>Ingérer par lots, avec point de reprise</H3>
          <P>La constitution de l'index ne se fait pas d'un seul traitement qui devrait aller à son terme. Elle se conduit par <strong>chantiers</strong> : chacun garde son propre point de reprise et se relance autant de fois qu'il le faut. Une coupure réseau, un redémarrage ou une simple interruption ne perdent donc rien, et l'ingestion suivante repart exactement où la précédente s'était arrêtée. C'est la seule méthode praticable à cette échelle.</P>
          <P>Un chantier se distingue par son nom et, si vous le souhaitez, par un filtre appliqué à la source : une discipline, un domaine, un type de publication. Vous pouvez ainsi constituer d'abord ce qui intéresse vos formations, puis élargir. Le nombre de lots et le nombre de références par lot règlent la durée d'un lancement : cinq lots de deux cents références font mille références, ce qui prend quelques secondes ; deux cents lots occupent plusieurs minutes. Rien n'interdit de relancer aussitôt.</P>
          <P>Le champ <strong>adresse annoncée à la source</strong> mérite d'être renseigné. Les grandes bases de métadonnées savantes ouvrent une file d'attente plus rapide aux clients qui s'identifient par une adresse de courrier électronique. Cette adresse n'est transmise qu'à la source interrogée, jamais publiée, et elle accélère sensiblement les ingestions longues.</P>
          <P>Le tableau des chantiers indique pour chacun le nombre de références ingérées et son état : <strong>reprise possible</strong> tant qu'il reste quelque chose à lire, <strong>source épuisée</strong> quand tout a été parcouru. <strong>Repartir du début</strong> efface le point de reprise sans supprimer une seule référence déjà indexée : celles qui seront revues seront mises à jour, pas dupliquées. C'est l'opération à choisir pour rafraîchir un chantier ancien.</P>

          <H3>Cinq sources ouvertes, et ce que chacune apporte</H3>
          <P>L'ingestion moissonne cinq bases de métadonnées savantes ouvertes, sans aucun accord d'éditeur à négocier. <strong>OpenAlex</strong> donne l'ossature du corpus, les disciplines et le graphe de citations. <strong>Crossref</strong> donne les dépôts des éditeurs, avec le résumé quand l'éditeur l'a déposé, et l'identifiant d'objet numérique sur la totalité de ses notices. <strong>HAL</strong> donne la production scientifique française, y compris les prépublications et les chapitres que les corpus internationaux ignorent, et le lien vers le texte intégral déposé. <strong>PubMed</strong> donne les sciences de la vie avec les résumés d'articles sous licence, que les autres sources n'ont pas le droit de redistribuer. <strong>DOAJ</strong> confirme le libre accès d'articles parus dans des revues contrôlées une à une.</P>
          <P>Le sélecteur <strong>Source moissonnée</strong> vise une source précise ou les cinq d'affilée. Chacune garde son point de reprise : « sciences » sur HAL peut être terminé quand « sciences » sur OpenAlex en est au dixième du corpus, et le tableau des chantiers montre une ligne par source. Un chantier ouvert avant l'arrivée des quatre nouvelles sources garde son avancement et poursuit sa descente sans repartir de zéro.</P>
          <P>Le filtre emploie la syntaxe de la source retenue, et le champ affiche un exemple pour chacune : un filtre de Crossref envoyé à PubMed serait refusé. C'est pourquoi le filtre reste indisponible quand l'ingestion vise les cinq sources : posez-en un en lançant une source à la fois.</P>
          <P>Une même publication arrive souvent par trois sources. L'application la reconnaît par son identifiant d'objet numérique, à défaut par son identifiant PubMed, à défaut par son titre et son année, et elle <strong>enrichit la référence existante au lieu d'en créer une seconde</strong> : le lecteur voit un résultat, pas trois. Quand deux sources renseignent le même champ, la plus riche l'emporte ; toute source peut en revanche combler un champ vide, et c'est là tout l'intérêt de croiser les corpus. Un texte intégral attesté par une source ne peut être contredit par une source qui l'ignore. Le compte rendu d'ingestion indique combien de notices ont ainsi rejoint une référence déjà connue.</P>
          <P>Si une source cesse de répondre, l'ingestion attend puis recommence : un refus momentané pour cause de file d'attente saturée est le régime ordinaire de ces interfaces. Passé quatre essais, l'application arrête proprement le chantier, conserve le point de reprise atteint et affiche le motif du refus. Rien n'est perdu et rien ne sera réingéré deux fois : relancez plus tard.</P>

          <H3>Vérifier ce que verra le lecteur</H3>
          <P>Le volet <strong>Recherche d'essai</strong> n'est pas une simulation : il interroge l'adresse publique, exactement celle qu'appelle le catalogue. Chaque résultat indique s'il est accessible par vos abonnements et par quel bouquet. C'est le moyen de contrôler, avant d'ouvrir la rubrique aux lecteurs, que le rapprochement avec votre base de connaissance fonctionne : et de comprendre pourquoi une référence attendue n'apparaît pas, l'écart venant presque toujours d'un identifiant de revue absent de la liste de titres du bouquet.</P>

          <H3>Enrichir une référence avec les données de l'établissement</H3>
          <P>Le volet <strong>Enrichissement local</strong> permet de corriger ou de compléter une référence : un titre tronqué par la source, un résumé absent, cas fréquent sur les publications sous licence, une graphie d'éditeur qui éclate la facette en trois valeurs, ou une <strong>note de la bibliothèque</strong> qui s'affiche au lecteur sous la référence et pèse lourd dans la recherche.</P>
          <P>Ces valeurs sont écrites avec la source « local », de poids maximal. Une nouvelle moisson de la source d'origine ne les écrase donc jamais, ce qui est la condition pour que le travail fait ici serve durablement. Seuls les champs que vous modifiez réellement sont enregistrés : laisser une valeur inchangée ne la fige pas, et elle continuera de se mettre à jour depuis la source.</P>

          <H3>Vider l'index</H3>
          <P>Le vidage supprime les références indexées et efface les points de reprise. Il ne touche ni aux bouquets, ni aux abonnements, ni au catalogue : rien de ce que vous avez saisi n'est perdu, et l'index se reconstitue par de nouvelles ingestions. L'écran demande une confirmation et rappelle le nombre de références concernées, parce que la reconstitution, elle, demande du temps machine.</P>
          <Note>L'index vit sur un moteur de recherche distinct de la base de l'application. Une sauvegarde de la base ne le contient pas, et c'est sans conséquence : il se reconstruit par ingestion, tandis que vos données propres, bouquets, abonnements, enrichissements locaux, sont bien dans la base sauvegardée.</Note>
          <Tip>Commencez par un chantier étroit, filtré sur une discipline enseignée chez vous, et faites une recherche d'essai dessus. Vous aurez la démonstration du circuit complet en quelques minutes, avant d'engager une ingestion de plusieurs millions de références.</Tip>
        </>
      ),
    }, {
      id: 'esr-usages', title: 'Mesurer les usages des ressources électroniques',
      content: (
        <>
          <H2>Mesurer les usages des ressources électroniques</H2>
          <P>Une bibliothèque universitaire engage l'essentiel de son budget documentaire dans des abonnements électroniques, et n'a longtemps disposé pour les évaluer que de tableaux envoyés à la main par les éditeurs, dans des formats qui ne se comparaient pas. Le protocole d'échange normalisé règle ce point : la plateforme expose ses relevés, la bibliothèque les moissonne, et les chiffres entrent dans l'application sans ressaisie.</P>
          <P>L'écran est accessible par <strong>Catalogue puis Usages électroniques</strong>, une fois le module Enseignement supérieur activé. Il rassemble trois volets : les titres consultés, le coût par usage, et les points de collecte.</P>

          <H3>Déclarer un point de collecte</H3>
          <P>Un point de collecte par plateforme. L'éditeur vous remet une adresse de service et, selon les cas, un identifiant client, un identifiant demandeur et une clé. Renseignez ce qu'il fournit et laissez le reste vide : une clé vide envoyée à une plateforme qui ne l'attend pas provoque un refus, alors que son absence est acceptée. Les jetons sont conservés dans la base et ne ressortent jamais en clair de l'application ; l'écran indique seulement qu'une clé est renseignée.</P>

          <H3>Collecter une période</H3>
          <P>Choisissez le mois de début, celui de fin, et les rapports à demander. Quatre rapports normalisés sont couverts : l'usage des revues, celui des livres, celui des bases de données et celui des plateformes. Tous les éditeurs ne les fournissent pas tous ; demander un rapport absent ne fait pas échouer les autres.</P>
          <P><strong>Remoissonner une période déjà collectée la corrige, il ne la double pas.</strong> Chaque relevé est identifié par la plateforme, le rapport, le mois, le titre et la mesure ; une seconde collecte met à jour les valeurs. Vous pouvez donc reprendre un trimestre dont vous doutez sans crainte de gonfler vos statistiques.</P>
          <P>Le compte rendu distingue ce qui a été rangé de ce que la plateforme a refusé. C'est une distinction importante : une réponse vide accompagnée d'un message d'erreur n'est pas une absence de consultation, c'est un appel rejeté : identifiants non reconnus, période pas encore disponible, rapport non pris en charge. Ces messages sont affichés tels que l'éditeur les formule et conservés sur la fiche du point de collecte.</P>

          <H3>Lire les titres consultés</H3>
          <P>La mesure retenue par défaut est celle des <strong>consultations uniques par session</strong>, et non le total des consultations. La différence n'est pas anodine : le total récompense les plateformes qui découpent un article en plusieurs fichiers, tandis que la consultation unique se compare honnêtement d'un éditeur à l'autre. Les deux sont conservées, et vous pouvez basculer de l'une à l'autre.</P>
          <P>La répartition mensuelle mérite un regard régulier. <strong>Un creux inattendu signale plus souvent un accès rompu qu'un désintérêt</strong> : authentification cassée, adresse de rebond expirée, abonnement suspendu à tort. Le relevé sert alors de détecteur de panne autant que d'outil d'évaluation.</P>
          <P>L'export au format tableur reprend la sélection en cours, pour une transmission à la tutelle ou à l'agence bibliographique.</P>

          <H3>Le coût par usage, et ce qu'il vaut</H3>
          <P>C'est la seule mesure qui aide vraiment à décider d'un renouvellement. Un bouquet à quarante mille euros consulté quatre-vingt mille fois revient à cinquante centimes la consultation ; le même à quatre mille consultations revient à dix euros, et la question se pose autrement. Le calcul croise le <strong>coût annuel saisi sur la fiche du bouquet</strong>, dans les ressources électroniques, et les consultations de ses titres, rapprochés par identifiant de revue.</P>
          <P>Le tableau affiche systématiquement le <strong>nombre de titres rapprochés</strong> sur le nombre de titres du bouquet, et le signale en couleur quand la proportion est faible. Un coût par usage calculé sur trois titres rapprochés sur deux cents n'est pas une mesure de l'ensemble : le chiffre serait net, et faux. Cette colonne existe pour que vous puissiez juger de la solidité du calcul avant de vous en servir dans un arbitrage budgétaire.</P>
          <P>Un bouquet sans coût annuel renseigné n'affiche pas un coût nul mais la mention « non calculable » : une donnée absente n'est pas une donnée à zéro.</P>
          <Note>Les identifiants de revue sont comparés dénudés, sans tiret ni espace, et les deux identifiants d'une revue, imprimé et en ligne, sont l'un et l'autre examinés. C'est ce qui permet de rapprocher un relevé qui donne l'identifiant en ligne d'une liste de titres qui donne celui de l'imprimé.</Note>
          <Tip>Commencez par une année complète sur votre plus gros abonnement, et vérifiez la colonne des titres rapprochés avant toute autre chose : si elle est faible, c'est la liste de titres du bouquet qu'il faut reprendre, pas le relevé.</Tip>
        </>
      ),
    }, {
      id: 'esr-usages-analyse', title: 'Croiser les usages électroniques dans l\'écran d\'analyse',
      content: (
        <>
          <H2>Croiser les usages électroniques dans l'écran d'analyse</H2>
          <P>Le rapport annuel réclame sur les abonnements numériques les mêmes chiffres que sur le reste de l'activité, alors que ces ressources n'ont ni exemplaire ni transaction de prêt. Les relevés moissonnés auprès des éditeurs entrent donc dans <Badge>Évaluation → Stats à la demande</Badge> au même titre que les prêts : vous choisissez une mesure, vous la regroupez par une ou deux dimensions, et vous exportez le tableau sans ouvrir le module des ressources électroniques.</P>

          <H3>Les mesures disponibles</H3>
          <Ul>
            <Li><strong>Consultations de ressources électroniques</strong> : la consultation unique par session, celle qui se compare d'un éditeur à l'autre. Une seconde mesure additionne toutes les métriques de lecture, quand le total brut est demandé.</Li>
            <Li><strong>Refus d'accès</strong> : les tentatives repoussées faute de licence ou par dépassement du nombre d'accès simultanés. Un refus dit qu'un lecteur s'est présenté et n'est pas entré : c'est l'argument le plus solide pour ouvrir un abonnement, et il se perd s'il est mêlé aux consultations.</Li>
            <Li><strong>Recherches</strong> : comptées au niveau de la plateforme ou de la base, jamais du titre. Regroupées par bouquet, elles se rangent sous la mention « hors bouquet suivi ».</Li>
            <Li><strong>Coût par consultation</strong> et <strong>dépense annuelle</strong> : la dépense rapportée aux consultations relevées, avec dans le même tableau les consultations, la dépense et les titres rapprochés sur les titres du bouquet.</Li>
          </Ul>

          <H3>Les regroupements possibles</H3>
          <P>Bouquet, plateforme, fournisseur, titre consulté, rapport normalisé, métrique, type d'accès, imputation budgétaire, statut du bouquet, ainsi que le mois, le trimestre et l'année. L'imputation vient des lignes de commande rattachées au bouquet ; quand deux lignes de crédit financent le même abonnement sur un même exercice, la ligne l'indique.</P>

          <H3>Pourquoi la somme des groupes égale le total</H3>
          <P>Un relevé arrive par titre et par mois, une liste de titres par bouquet, un engagement par exercice. Rapprocher ces trois niveaux sans précaution multiplie les lignes : une revue publiée sous deux lignes par son éditeur, ou reprise par un second bouquet, serait comptée deux ou trois fois, et le tableau afficherait un chiffre net et faux. <strong>Chaque relevé est donc rattaché à un bouquet et à un seul</strong>, le bouquet suivi passant avant celui qui ne l'est plus. Le total ne change pas selon la dimension demandée.</P>

          <H3>Le coût par consultation ne se calcule qu'à un endroit</H3>
          <P>Le chiffre lu ici et celui du volet « coût par usage » du module des ressources électroniques sortent de la même formule, appliquée aux mêmes relevés. Deux calculs voisins donneraient deux montants pour la même question, et un arbitrage de renouvellement n'y survit pas. Vérifiez la colonne des titres rapprochés : un coût établi sur trois titres sur deux cents ne mesure pas le bouquet.</P>

          <H3>Produire le tableau du rapport annuel</H3>
          <Ol>
            <Li>Choisir la mesure <strong>Coût par consultation</strong>.</Li>
            <Li>Regrouper par <strong>bouquet de ressources électroniques</strong>.</Li>
            <Li>Borner la période du 1<sup>er</sup> janvier au 31 décembre de l'exercice.</Li>
            <Li>Exécuter, puis <strong>Tableur</strong>.</Li>
          </Ol>
          <P>Le classeur porte une ligne par bouquet, avec les consultations relevées, la dépense annuelle, les titres rapprochés et le coût par consultation, en nombres sommables. Le même chemin, avec les consultations et la dimension du mois, donne la courbe mensuelle de l'enquête statistique.</P>
          <Note>Le coût est annuel et porté par le bouquet : il ne se découpe ni par titre ni par mois, et l'écran ne propose pas ces regroupements avec lui. Chaque mesure n'offre que les dimensions qu'elle sait croiser.</Note>

          <H3>Chemin d'activation</H3>
          <Ul>
            <Li>Activer le module <strong>Enseignement supérieur</strong> depuis <Badge>Administration → Modules optionnels</Badge>, le module Ressources électroniques devant l'être déjà.</Li>
            <Li>Déclarer les points de collecte et moissonner une période depuis <Badge>Catalogue → Usages électroniques</Badge>. Sans relevé, les mesures renvoient zéro.</Li>
            <Li>Saisir le <strong>coût annuel</strong> sur la fiche de chaque bouquet, dans <Badge>Catalogue → Ressources électroniques</Badge>. Sans lui, le coût par consultation reste vide au lieu d'afficher zéro.</Li>
            <Li>Pour l'imputation budgétaire, rattacher la commande au bouquet, puis renseigner l'exercice et la ligne de crédit sur la ligne de commande. Sans ce rattachement, la dimension reste proposée et range tout sous « sans imputation ».</Li>
            <Li>Les vues d'analyse se créent au démarrage de l'application. Après une reprise de données ou une évolution de schéma, les regénérer par <Code>POST /api/search/vues-analyse</Code>.</Li>
            <Li>Les mêmes colonnes sont exposées en lecture seule à un outil décisionnel externe : vues <Code>v_esr_usages_analyse</Code> et <Code>v_esr_cout_usage_analyse</Code>.</Li>
          </Ul>
          <Tip>Pour l'enquête annuelle, deux exports suffisent : les consultations par mois, et le coût par consultation par bouquet.</Tip>
        </>
      ),
    }, {
      id: 'esr-catalogue-collectif', title: 'Le circuit avec le catalogue collectif',
      content: (
        <>
          <H2>Le circuit avec le catalogue collectif</H2>
          <P>Dans une bibliothèque universitaire, le catalogue collectif national fait référence : les notices locales sont les siennes, enrichies d'une dizaine de zones propres à l'établissement. Tout le circuit tient donc en une contrainte, qui n'a rien d'accessoire : <strong>une mise à jour venue du réseau ne doit jamais emporter le travail local</strong>. Sans elle, chaque synchronisation nocturne effacerait des cotes, des provenances et des marquages de fonds, qu'il faudrait ressaisir à la main.</P>
          <P>L'écran est accessible par <strong>Catalogue puis Catalogue collectif</strong>, une fois le module Enseignement supérieur activé. Il rassemble trois volets : le rapport d'import, le contrôle des identifiants, et les réglages.</P>

          <H3>Déclarer les zones à protéger</H3>
          <P>C'est le premier réglage à faire, avant tout import. Quatre notations sont admises, parce que ce sont celles que les bibliothécaires écrivent : le code exact, <Code>391</Code> ; la dizaine, <Code>92X</Code>, qui couvre 920 à 929 ; la centaine, <Code>9XX</Code>, qui couvre 900 à 999 ; enfin le simple chiffre de tête. L'écran affiche ensuite la liste développée, pour que vous vérifiiez que le réglage couvre bien ce que vous croyez.</P>
          <P>Ce réglage est <strong>le même que celui de l'import de fichiers</strong>, et c'est délibéré. Deux réglages pour la même règle finissent toujours par diverger, et la divergence se paierait en zones locales effacées par le circuit qui n'aurait pas été mis à jour.</P>

          <H3>Intégrer un lot</H3>
          <P>Les notices sur lesquelles l'établissement est localisé arrivent en lot. Chacune met à jour la notice locale portant le même identifiant, en préservant les zones protégées ; une notice inconnue en local est créée, puisqu'on se localise aussi sur des notices nouvelles. Les formats acceptés sont ceux du réseau : l'échange normalisé et sa forme XML.</P>
          <P><strong>Ce qui ne passe pas n'est pas perdu.</strong> Chaque rejet devient une ligne du rapport du jour, avec son motif, le titre, le support, la bibliothèque concernée et l'identifiant. Un lot n'est jamais interrompu par une notice fautive : elle est mise de côté et les suivantes continuent.</P>

          <H3>Lire le rapport et reprendre</H3>
          <P>Le rapport est <strong>groupé par cause de rejet, pas par notice</strong>. Dix notices rejetées pour la même raison se corrigent d'un geste, tandis qu'une liste à plat oblige à rouvrir chaque ligne pour comprendre qu'il s'agissait dix fois de la même chose. Chaque groupe distingue les imprimés des électroniques, et chaque ligne porte deux liens : la notice locale, et la notice au catalogue collectif : ce qui évite de retaper l'identifiant pour aller voir la source.</P>
          <P>Une fois la correction faite, <strong>Reprendre au réseau</strong> va rechercher la notice par son identifiant et refusionne, avec la même protection des zones locales que lors d'un passage automatique : la reprise manuelle n'est pas une porte dérobée qui les emporterait. <strong>Classer</strong> retire la ligne du rapport quand la correction s'est faite autrement.</P>

          <H3>Contrôler les identifiants de la base</H3>
          <P>La forme de l'identifiant du réseau est stricte : le sigle entre parenthèses, huit chiffres, puis un chiffre ou la lettre X. Le contrôle cherche deux anomalies dans la base locale. Le <strong>même identifiant porté par plusieurs notices</strong> signale un doublon ou une erreur de saisie, et l'écran donne les notices concernées. Les <strong>identifiants mal formés</strong> sont ceux qui se présentent comme des identifiants du réseau sans en respecter la forme ; ils se propagent ensuite dans tous les traitements qui s'appuient dessus, et il vaut mieux les corriger que les poursuivre six mois plus tard.</P>
          <Note>Le contrôle s'arrête à cinq mille identifiants et <strong>le dit quand il a atteint ce plafond</strong> : un contrôle silencieusement tronqué ferait passer une base incomplètement vérifiée pour une base saine.</Note>
          <P>Un dernier point, invisible mais conséquent : lorsqu'une notice porte plusieurs identifiants de provenances différentes, celui du réseau est rangé en premier. L'ordre n'est pas cosmétique : plusieurs traitements prennent le premier identifiant rencontré, et un identifiant de fournisseur placé devant enverrait ces traitements au mauvais endroit.</P>
          <Tip>Faites le contrôle des identifiants avant votre première synchronisation, pas après : un doublon d'identifiant déjà présent en base fera rejeter la notice à chaque passage, et le rapport se remplira tous les jours de la même ligne.</Tip>
        </>
      ),
    }, {
      id: 'esr-circuits', title: 'Les circuits universitaires',
      content: (
        <>
          <H2>Les circuits propres à une bibliothèque d'université</H2>
          <P>Quatre chaînes que le module Enseignement supérieur ouvre, rassemblées dans l'écran <strong>Catalogue puis Circuits universitaires</strong>. Elles n'ont rien en commun sur le fond, mais toutes distinguent une bibliothèque d'université d'une médiathèque : les lecteurs y sont reçus et non saisis, les commandes passent par des messages normalisés, le catalogue doit se projeter au modèle qui vient, et une partie des collections est acquise pour tous à la fois.</P>

          <H3>Les comptes viennent de l'annuaire</H3>
          <P>Une bibliothèque universitaire ne saisit pas ses lecteurs : les comptes viennent de l'annuaire de l'établissement, par versement périodique ou à la connexion. Le rôle du système est de traduire des attributs d'annuaire en comptes exploitables sans perdre ce qui sert ensuite aux statistiques : la composante d'inscription, le niveau d'étude, la structure de recherche.</P>
          <P>L'écran permet d'<strong>essayer un compte avant de brancher quoi que ce soit</strong> : vous collez les attributs d'un compte d'essai fourni par la direction des systèmes d'information, et vous voyez le compte qui en sortirait, champ par champ. La liste des <strong>attributs attendus mais absents</strong> dit exactement ce qu'il reste à demander. C'est la conversation la plus difficile d'un projet de ce genre, et elle se tient mieux devant un résultat que devant une spécification.</P>
          <P>Deux règles méritent d'être connues. Un attribut absent laisse le champ vide : rien n'est deviné, et les statistiques comptent ce qu'elles ont. La <strong>date de fin de compte</strong> fait exception, parce que son absence a une conséquence de gestion : un compte sans terme reste ouvert après le départ de son titulaire. Quand l'annuaire ne la donne pas, la durée propre au type de lecteur prend le relais.</P>
          <P>Un versement <strong>met à jour et ne supprime jamais</strong>. Un lecteur absent du fichier du jour est peut-être un lecteur parti, mais aussi bien un export incomplet ; les comptes non revus sont comptés et signalés, la décision revient à la bibliothèque.</P>

          <H3>Commandes aux fournisseurs et pièces financières</H3>
          <P>Le fournisseur attend un message de commande normalisé, le service financier attend un engagement : les deux partent du même enregistrement et ne portent pas les mêmes informations. L'écran produit l'un et l'autre, et lit les réponses.</P>
          <P>Le message suit la structure des échanges commerciaux : enveloppe, en-tête, identification des parties, devise, une ligne par article avec sa quantité et son prix, compteurs de contrôle. Un libraire qui reçoit un message hors norme le rejette sans le lire ; il n'y a donc pas de place pour l'à-peu-près. Les annulations partent par le même canal, motif compris.</P>
          <P>À la lecture d'une réponse, <strong>un code inconnu n'est jamais rangé de force dans une case connue</strong> : il ressort tel quel avec le statut « à examiner ». Prendre un refus pour un accord coûterait une commande, et l'inverse ferait perdre un exemplaire disponible.</P>
          <P>La pièce destinée au système financier porte l'exercice, l'imputation, le fournisseur et les montants hors taxes et toutes taxes comprises. Sa création reste <strong>semi-automatique</strong> : le système la produit, un agent la valide dans son outil.</P>

          <H3>Projeter le catalogue au modèle entités-relations</H3>
          <P>Le catalogage passe d'une notice unique décrivant un livre à un ensemble d'entités reliées : l'œuvre, ses réalisations, ses éditions matérielles et les exemplaires détenus. La projection se fait <strong>à la lecture</strong>, sans rien changer à la base ni à la saisie, ce qui permet de produire dès aujourd'hui des données au nouveau modèle et de faire évoluer la projection à mesure que les règles se précisent.</P>
          <P>Deux entités portant le même texte se regroupent sous une seule œuvre, sur une clé calculée à partir du titre et de l'auteur normalisés. C'est ce regroupement qui fait toute la valeur du modèle, et l'écran le mesure sur votre catalogue : combien d'œuvres, combien d'éditions, et combien d'œuvres portent effectivement plusieurs éditions. <strong>C'est le jalon qui manque le plus souvent à une feuille de route</strong>, parce qu'il ne se déduit d'aucune règle : il dépend de ce que le catalogue contient.</P>
          <P>Ce qui n'est pas dans la notice n'est pas inventé. Une notice qui ne distingue pas la traduction de l'original ne produit qu'une réalisation, et non deux : un export qui devinerait des entités absentes serait pire qu'un export incomplet, parce qu'il se propagerait ensuite dans le web de données.</P>
          <Note>L'export d'une notice est disponible en forme d'échange et en forme objet, sur le vocabulaire de description bibliographique publié par la Bibliothèque du Congrès, complété par les termes de métadonnées communs pour la langue et les dates.</Note>

          <H3>Licences nationales et signalement sans commande</H3>
          <P>Certains corpus sont acquis une fois pour l'ensemble de l'enseignement supérieur, et l'établissement y a droit sans avoir rien commandé. Le circuit d'acquisition ordinaire n'a donc pas lieu d'être, et l'exiger reviendrait à fabriquer des pièces comptables pour des dépenses qui n'existent pas.</P>
          <P>Le signalement crée les notices qui rendent ces titres trouvables. Elles restent <strong>volontairement minimales</strong> : titre, identifiant de revue, éditeur, lien d'accès, et une note disant d'où elles viennent : parce qu'une notice de signalement doit conduire au texte, pas simuler un catalogage.</P>
          <P>Le traitement est <strong>borné et le dit</strong> : un corpus porte parfois des dizaines de milliers de titres, le reste à faire est renvoyé, et il suffit de relancer. Le retrait, lui, ne supprime <strong>que ce que le signalement a créé</strong> : une notice enrichie par un catalogueur ou porteuse d'un exemplaire est conservée et seulement détachée, parce qu'elle appartient désormais à la bibliothèque.</P>
          <Tip>Vérifiez le mode d'acquisition des bouquets avant de chercher vos corpus ici : seuls ceux marqués « licence nationale » sur leur fiche apparaissent, et c'est ce marquage qui autorise le signalement sans commande.</Tip>
        </>
      ),
    }, {
      id: 'index-central-lecteur', title: "L'index central côté lecteur",
      content: (
        <>
          <H2>Ce que le lecteur trouve dans l'index central</H2>
          <P>Côté public, l'index central se présente comme une rubrique <strong>Articles et publications</strong>, distincte du catalogue. Cette séparation est délibérée : mêler les deux dans un seul résultat laisserait croire que la bibliothèque détient tout ce qui s'affiche. La page l'explique en une phrase, au-dessus de la barre de recherche.</P>
          <P>La rubrique n'apparaît au menu public que si un bibliothécaire l'ajoute depuis <strong>Administration puis Pages et menu</strong>, avec le nom de son choix. La navigation publique reste ainsi entièrement administrable, et l'activation du module n'impose pas de bouleverser un menu réfléchi.</P>

          <H3>Chercher et affiner</H3>
          <P>La recherche porte sur le titre, les auteurs, la revue, les sujets et le texte des résumés lorsqu'ils sont disponibles. Les facettes affichées à gauche sont calculées sur l'ensemble des résultats, pas sur la page affichée : les compteurs sont donc justes. Une même facette retenue deux fois élargit au lieu de restreindre, ce qui correspond à l'intention réelle du lecteur qui coche 2024 puis 2025.</P>
          <P>Le tri se fait par pertinence, par année ou par nombre de citations. La case <strong>seulement ce à quoi nous donnons accès</strong> restreint aux références couvertes par vos abonnements ou disponibles en libre accès.</P>

          <H3>Les liens d'accès</H3>
          <P>Sous chaque référence, l'écran affiche ce qui est réellement ouvert : un lien vers le texte intégral quand un bouquet souscrit couvre la revue et l'année, avec le nom du bouquet et, s'il y a lieu, la mention de l'embargo ; un lien de libre accès quand le texte est ouvert à tous ; et, à défaut, une phrase indiquant que la référence n'est pas comprise dans les abonnements et peut être demandée par le prêt entre bibliothèques. Aucune de ces mentions n'est décorative : elles proviennent du même résolveur que les listes de ressources en ligne.</P>

          <H3>Être averti des nouveautés</H3>
          <P>Sous la barre de recherche, un bouton propose au lecteur d'être averti des nouveautés de la recherche en cours. La veille porte la requête <em>et</em> les filtres posés : c'est bien l'écran affiché qui est mis sous surveillance. Une adresse de courrier électronique suffit, sans compte, et le lecteur choisit une cadence hebdomadaire ou mensuelle.</P>
          <P>La nouveauté se compte à l'entrée de la référence dans l'index, et non à sa date de publication. Un article de 2019 moissonné cette semaine est une nouveauté pour qui veille, puisqu'il ne l'avait pas vu passer ; le message le rappelle, afin que la date ne surprenne pas. <strong>Un message vide n'est jamais expédié</strong> : une veille sans nouveauté reste en attente et son échéance se reporte, plutôt que d'envoyer chaque semaine un courriel qui ne dit rien.</P>
          <P>Chaque message porte en clair le lien qui arrête la veille, et ce lien fonctionne sans authentification. Côté professionnel, le volet <strong>Veilles des lecteurs</strong> de l'écran d'administration liste ce qui est surveillé, permet de déclencher un passage sans attendre l'échéance, utile pour vérifier un envoi devant l'écran, et de retirer une veille devenue sans objet.</P>

          <H3>Adresse pérenne et citation</H3>
          <P>Chaque référence possède une adresse stable, indépendante de la recherche qui y a mené. Elle se copie depuis la barre du navigateur et se transmet à un étudiant ou se garde en favori. Le bouton <strong>Citer</strong> produit une référence bibliographique complète, sélectionnable d'un geste, avec l'identifiant d'objet numérique lorsqu'il existe.</P>
          <Note>Si le module est éteint, la rubrique publique répond par un message neutre et non par une erreur technique, et l'adresse de recherche n'existe plus côté serveur. Une bibliothèque de lecture publique qui n'active pas ce module ne voit donc ni l'écran professionnel, ni l'entrée de menu, ni la rubrique publique.</Note>
        </>
      ),
    }],
  },
  {
    id: 'suite-quantitative', title: 'Suite quantitative',
    sections: [{
      id: 'manifeste-quantitatif', title: 'Vue d\'ensemble',
      content: (
        <>
          <H2>Suite quantitative : une approche probabiliste dans le SIGB</H2>

          <P>Les SIGB classiques présentent le monde en valeurs uniques : « 14 personnes en attente », « 18 mois sans emprunt », « 3 exemplaires ». Ces chiffres cachent une dispersion réelle que le bibliothécaire doit deviner au doigt mouillé.</P>

          <P>QuadriSIGB intègre une <strong>couche quantitative assumée</strong> qui affiche la distribution et l'incertitude en face, plutôt que des chiffres secs. C'est une signature produit, pas un gadget marketing.</P>

          <H3>Trois principes transversaux</H3>
          <Ul>
            <Li><strong>Distribution plutôt que valeur unique</strong> : on affiche médiane + intervalle (p20/p80) quand c'est pertinent, pas juste une moyenne. Un « entre 12 et 28 jours (médiane 18) » parle mieux qu'un « 18 j » qui masque la variabilité.</Li>
            <Li><strong>Probabilité explicite</strong> pour les décisions métier : « 82 % de chance que cet exemplaire soit dormant », « 15 % de chance qu'une réservation attende plus de 7 j ». Les seuils sont paramétrables par l'admin.</Li>
            <Li><strong>Confiance du modèle affichée</strong> : volumes d'historique insuffisants ? On le dit, on ne fabrique pas de certitude. Haute / moyenne / basse, avec tooltip explicatif.</Li>
          </Ul>

          <H3>Trois modules livrés en avril 2026</H3>
          <Ul>
            <Li><strong>Délai de réservation probabiliste</strong> : côté usager, dans <Badge>Mon compte</Badge>. Affiche « Disponible entre X et Y jours » avec indicateur de confiance. Estimation à partir des percentiles (p20/p50/p80) de la durée de prêt par type_doc sur 24 mois, de la position dans la file et du nombre d'exemplaires.</Li>
            <Li><strong>Scoring anti-désherbage</strong> : côté bibliothécaire, dans <Badge>Désherbage</Badge>. Colonne P(12m) avec barre colorée : probabilité que l'exemplaire soit réemprunté dans les 12 mois à venir. RandomForest entraîné sur l'historique du fonds.</Li>
            <Li><strong>Pilotage du fonds par Erlang-C</strong> : côté acquéreur, dans <Badge>Administration → Pilotage du fonds</Badge>. Simulateur et audit automatique : combien d'exemplaires acheter ou retirer pour que l'attente reste sous un seuil acceptable. Formule de théorie des files d'attente standardisée depuis 50 ans.</Li>
          </Ul>

          <H3>Fondations techniques communes</H3>
          <Ul>
            <Li><strong>scikit-learn</strong> pour les classifieurs supervisés, <strong>numpy</strong> et pure Python pour les calculs statistiques et les files d'attente</Li>
            <Li><strong>Aucune dépendance à un LLM externe</strong> (pas d'OpenAI, pas d'Anthropic). Les modèles sont entraînés sur le fonds du client, stockés dans son instance, et les prédictions ne quittent jamais le serveur</Li>
            <Li><strong>Modèles hébergés chez la collectivité</strong> : les jeux d'entraînement, les modèles produits et les prédictions restent dans l'instance, auditables sur pièces, sans appel à un service extérieur</Li>
          </Ul>

          <H3>Pourquoi ce n'est pas juste « de l'IA » en plus</H3>
          <P>La plupart des SIGB qui annoncent une couche IA le font via un LLM propriétaire appelé à distance, ou un module bolt-on déconnecté du métier. Ici l'approche est inverse : les algorithmes utilisés sont <em>explicables</em>, <em>bornés</em>, et chaque prédiction peut être justifiée par ses features contributrices.</P>

          <P>Un bibliothécaire qui voit « P(12m) = 18 % » peut cliquer sur la valeur pour voir que c'est dû à « dernier emprunt il y a 32 mois + cote 843 peu sollicitée + état 3 ». Un décideur qui voit « recommandation : 3 exemplaires » peut défendre le choix devant son conseil avec une formule mathématique documentée, pas une boîte noire.</P>

          <P>C'est la différence entre une couche statistique <em>maîtrisée</em> et une couche IA <em>performative</em>.</P>

          <H3>Feuille de route</H3>
          <P>Les trois modules livrés posent la fondation. D'autres applications probabilistes sont identifiées en interne : recommandations collaboratives opt-in (catalogue public), modélisation fine de la saisonnalité par fonds (cycles des guides de voyage, SF en hiver…), détection des titres à long cycle pour éviter leur désherbage prématuré. Pas de calendrier contractuel, mais le socle technique (services Python découplés, persistance en base standard, endpoints FastAPI) permet d'ajouter d'autres briques sans toucher au cœur du produit.</P>

          <Tip>Voir aussi les sections dédiées à chaque module : <Code>site-public/delai-resa</Code>, <Code>site-public/scoring-desherbage</Code>, <Code>site-public/pilotage-fonds</Code>.</Tip>
        </>
      ),
    }],
  },
  {
    id: 'catalogage', title: 'Catalogage',
    sections: [
      {
        id: 'notices', title: 'Notices',
        content: (
          <>
            <H2>Notices</H2>
            <P>Une notice est la description bibliographique d'un document. Elle est structurée selon la norme <strong>UNIMARC</strong> (zones, indicateurs, sous-zones).</P>
            <H3>Créer une notice</H3>
            <Ul>
              <Li>Cliquer sur <Badge>Nouvelle notice</Badge> depuis la liste</Li>
              <Li>Choisir le type de document (monographie, DVD, périodique, numérique, carte)</Li>
              <Li>La grille de saisie correspondante s'ouvre automatiquement</Li>
              <Li>Renseigner les zones obligatoires (en rouge) et facultatives</Li>
              <Li>Sauvegarder : la notice est indexée dans Meilisearch en temps réel</Li>
            </Ul>
            <H3>Dupliquer une notice</H3>
            <P>Depuis l'éditeur d'une notice, le bouton <Badge>Dupliquer</Badge> crée une <strong>nouvelle notice brouillon</strong> reprenant toutes les zones UNIMARC de l'originale (héritage), <strong>sans copier les exemplaires</strong>. Utile pour cataloguer des documents très proches (collections, séries) ou pour un modèle « presse du jour ». Le brouillon s'ouvre immédiatement pour ajustement (ne pas oublier d'adapter l'ISBN et le titre).</P>
            <H3>Zones UNIMARC principales</H3>
            <Ul>
              <Li><Code>010 $a</Code> : ISBN</Li>
              <Li><Code>200 $a</Code> : titre propre (obligatoire)</Li>
              <Li><Code>200 $f</Code> : mention de responsabilité</Li>
              <Li><Code>210 $c</Code> / <Code>$d</Code> : éditeur / Date</Li>
              <Li><Code>606 $a</Code> : sujet (répétable)</Li>
              <Li><Code>700 $a $b</Code> : auteur principal</Li>
            </Ul>
            <Note>La zone 200 $a est la seule obligatoire par défaut. Les autres zones obligatoires dépendent de la grille de saisie choisie.</Note>
            <H3>Onglet Relations (notices analytiques)</H3>
            <P>L'onglet <Badge>Relations</Badge> dans l'éditeur de notice permet de créer des liens parent-enfant entre notices :</P>
            <Ul>
              <Li><strong>Notice mère</strong> : une revue, une monographie multi-volumes, un recueil</Li>
              <Li><strong>Parties constitutives</strong> : articles, chapitres, volumes rattachés</Li>
            </Ul>
            <P>Pour ajouter une partie : cliquer sur <Badge>Ajouter une partie</Badge>, rechercher la notice à lier, puis cliquer sur le résultat. Les relations sont visibles dans les deux sens (la notice fille affiche "Fait partie de").</P>
            <Note>Une notice ne peut pas être liée à elle-même. Les relations circulaires (A parent de B et B parent de A) sont interdites.</Note>
            <H3>Images IIIF</H3>
            <Code block>{`GET    /api/notices/{id}/images           # lister les images (inclut contrat)
POST   /api/notices/{id}/images           # upload image (multipart)
PUT    /api/notices/{id}/images/{imgId}   # modifier légende/ordre
DELETE /api/notices/{id}/images/{imgId}   # supprimer
POST   /api/notices/{id}/images/batch     # import ZIP (une notice)
POST   /api/images/batch-multi            # import ZIP multi-notices
GET    /api/iiif/{imgId}/info.json        # IIIF Image Info
GET    /api/iiif/{imgId}/{region}/{size}/{rotation}/{quality}.{fmt}[?watermark=0|1]
GET    /api/iiif/{noticeId}/manifest.json # IIIF Présentation manifest`}</Code>

            <H3>Contrats images</H3>
            <Code block>{`GET    /api/images/{imgId}/contrat                  # contrat d'une image
PUT    /api/images/{imgId}/contrat                  # créer/modifier contrat
DELETE /api/images/{imgId}/contrat                  # supprimer contrat
GET    /api/notices/{id}/contrats-images             # contrats de la notice
POST   /api/notices/{id}/contrats-images/batch       # appliquer en lot
GET    /api/public/images/{imgId}/licence            # info licence (public)`}</Code>

          <H3>Couvertures</H3>
            <P>Les couvertures sont récupérées automatiquement depuis Open Library et Google Books via l'ISBN. Il est également possible d'<strong>uploader une image manuellement</strong> :</P>
            <Ul>
              <Li>Dans l'éditeur de notice, cliquer sur <Badge>Image</Badge> sous la vignette de couverture (sidebar)</Li>
              <Li>Formats acceptés : JPEG, PNG, WebP (max 5 Mo)</Li>
              <Li>L'image locale est prioritaire sur les sources externes</Li>
            </Ul>

            <H3>Modification par lot</H3>
            <P>Sélectionner plusieurs notices (cases à cocher) → barre d'actions → <strong>Modifier</strong>. Actions disponibles :</P>
            <Ul>
              <Li><strong>Changer le statut</strong> : en_cours ou validée</Li>
              <Li><strong>Changer le type de document</strong> : monographie, DVD, périodique…</Li>
              <Li><strong>Modifier une zone MARC</strong> : saisir le code zone (ex: 210), la sous-zone (ex: c) et la nouvelle valeur. La sous-zone est créée si absente.</Li>
            </Ul>

            <H3>Export en masse</H3>
            <P>Sélectionner une ou plusieurs notices → barre d'actions → <strong>Exporter</strong>. Formats disponibles :</P>
            <Ul>
              <Li><strong>CSV (champs paramétrables)</strong> : export unifié notices + exemplaires. Une ligne par exemplaire avec les données bibliographiques dénormalisées. Sélection des champs directement dans le dialog, ou via la page Exports pour plus d'options.</Li>
              <Li><strong>UNIMARC ISO 2709</strong> (.mrc) : format standard français</Li>
              <Li><strong>MARC21 ISO 2709</strong> (.mrc) : format anglo-saxon</Li>
              <Li><strong>MarcXML</strong> (.xml) : UNIMARC encodé XML</Li>
            </Ul>
            <H3>Page Exports</H3>
            <P>La page <Badge>Exports</Badge> permet un export configurable avec :</P>
            <Ul>
              <Li><strong>Champs bibliographiques</strong> : tous les champs calculés (titre, auteur...) et toutes les zones UNIMARC (001-999). Possibilité d'ajouter des zones libres.</Li>
              <Li><strong>Champs exemplaire</strong> : code-barres, cote, statut, localisation, section, site, thésaurus, prix, date d'acquisition... Si des champs exemplaire sont sélectionnés, l'export produit une ligne par exemplaire.</Li>
              <Li><strong>Filtres</strong> : recherche textuelle, type de document, statut, site, panier</Li>
              <Li><strong>Modèles</strong> : sauvegarde et chargement de configurations d'export réutilisables</Li>
              <Li><strong>Formats</strong> : CSV (séparateur ;, UTF-8 BOM), PDF (HTML imprimable), UNIMARC ISO 2709</Li>
            </Ul>
            <Tip>L'export en masse est aussi disponible depuis un panier de notices via <Badge>Catalogue → Paniers</Badge>.</Tip>

            <H3>Fusion de doublons (une ou plusieurs notices)</H3>
            <P>Sélectionner <strong>une ou plusieurs notices</strong> → barre d'actions → <strong>Fusionner</strong>, puis choisir la notice cible. <strong>Plusieurs notices peuvent être fusionnées en une seule opération.</strong> À la confirmation :</P>
            <Ul>
              <Li>Les exemplaires et les réservations des sources sont transférés vers la cible</Li>
              <Li>Les zones absentes de la cible sont complétées depuis les sources (liens d'autorité repris)</Li>
              <Li>Les codes de zone listés dans <Code>prendre_zones</Code> sont repris des sources et remplacent ceux de la cible (sélection des champs conservés)</Li>
              <Li>Les notices source passent au statut <Badge>supprimée</Badge></Li>
            </Ul>
            <P>Un <strong>aperçu comparatif</strong> des notices (endpoint <Code>/api/notices/merge-preview?ids=…</Code>) permet de comparer les zones côte à côte avant de fusionner.</P>

            <H3>Images patrimoniales (IIIF)</H3>
            <P>QuadriSIGB intègre un serveur <strong>IIIF Image API 3.0</strong> pour la numérisation et la consultation en ligne de documents patrimoniaux (manuscrits, estampes, archives).</P>
            <Ul>
              <Li>Dans l'éditeur de notice, cliquer sur le bouton <Badge>Images</Badge> dans la barre d'en-tête</Li>
              <Li><strong>Ajouter des images</strong> : sélectionner un ou plusieurs fichiers (JPEG, PNG, WebP, TIFF jusqu'à 20 Mo)</Li>
              <Li><strong>Import ZIP</strong> : uploader un ZIP contenant toutes les pages d'un document (ex. 100 pages d'un manuscrit)</Li>
              <Li>Chaque image est automatiquement redimensionnée en vignette (256px) et conservée en pleine résolution</Li>
              <Li>Un <strong>manifeste IIIF</strong> est généré automatiquement pour chaque notice (compatible Mirador, Universal Viewer…)</Li>
              <Li>Les légendes sont modifiables en cliquant sur le texte sous chaque vignette</Li>
            </Ul>
            <P>Côté site public, les images s'affichent dans un <strong>viewer OpenSeadragon</strong> avec navigation entre les pages, zoom et plein écran.</P>
            <P>Pour un import multi-notices, l'endpoint <Code>POST /api/images/batch-multi</Code> accepte un ZIP dont les dossiers sont nommés par ID de notice (ex. <Code>6089/page1.jpg</Code>, <Code>6089/page2.jpg</Code>, <Code>6090/scan.tif</Code>).</P>

            <H3>Contrats et licences sur les images</H3>
            <P>Chaque image numérisée peut être associée à un <strong>contrat de droits</strong> décrivant les conditions d'utilisation et de diffusion.</P>
            <Ul>
              <Li><strong>Types de contrat</strong> : domaine public, Creative Commons (CC-BY, CC-BY-SA, etc.), Licence Ouverte, droit d'auteur, licence commerciale, usage interne</Li>
              <Li><strong>Gestion individuelle</strong> : cliquer sur « Contrat » sous chaque vignette pour renseigner le type, le titulaire, les dates et les conditions</Li>
              <Li><strong>Application en lot</strong> : le bouton « Contrats » permet de sélectionner plusieurs images et d'appliquer le même contrat en une seule opération</Li>
              <Li><strong>Badges visuels</strong> : chaque image affiche un badge coloré selon le type de contrat + une icône si le filigrane est actif</Li>
              <Li><strong>Affichage public</strong> : sur la fiche notice publique, la licence (type + code + titulaire) s'affiche sous la légende de l'image</Li>
            </Ul>

            <H3>Filigrane (watermark) à la volée</H3>
            <P>Les images numérisées peuvent être filigranées dynamiquement lors de leur diffusion, sans altérer les fichiers originaux.</P>
            <Ul>
              <Li><strong>Par contrat</strong> : cocher « Filigrane requis » dans le contrat d'une image pour appliquer automatiquement un filigrane à chaque consultation</Li>
              <Li><strong>Texte personnalisé</strong> : chaque contrat peut définir son propre texte de filigrane, sinon le texte global (paramètres) est utilisé</Li>
              <Li><strong>Global</strong> : dans les paramètres, activer « Filigrane automatique » pour filigraner toutes les images numérisées</Li>
              <Li><strong>À la demande</strong> : ajouter <Code>?watermark=1</Code> à l'URL IIIF pour forcer le filigrane, ou <Code>?watermark=0</Code> pour le désactiver</Li>
              <Li><strong>Paramètres configurables</strong> : texte, opacité (0-100%), position (centre, bas droite, bas gauche, diagonale), taille de la police</Li>
              <Li>Les images filigranées ne sont pas mises en cache (l'original reste intact sur le disque)</Li>
            </Ul>

            <H3>Documents PDF avec surlignage</H3>
            <P>Les fichiers PDF peuvent être rattachés aux notices au même titre que les images. Dans l'éditeur de notice, le bouton <Badge>Images</Badge> accepte désormais les fichiers PDF en plus des formats image.</P>
            <Ul>
              <Li><strong>Viewer PDF intégré</strong> : les PDF s'affichent directement dans la fiche notice publique via un viewer basé sur pdf.js, avec navigation par page et zoom</Li>
              <Li><strong>Surlignage des termes de recherche</strong> : lorsqu'un usager arrive sur la fiche depuis une recherche catalogue, les termes recherchés sont automatiquement surlignés en jaune/orange dans le PDF</Li>
              <Li><strong>Navigation entre occurrences</strong> : un compteur affiche le nombre d'occurrences trouvées dans le document, avec boutons suivant/précédent pour naviguer entre elles</Li>
              <Li>Le viewer passe automatiquement à la première page contenant une occurrence</Li>
              <Li>Les images restent affichées via OpenSeadragon : seuls les fichiers PDF utilisent le viewer PDF</Li>
            </Ul>

            <H3>Recherche par pertinence</H3>
            <P>La page <strong>Catalogage</strong> utilise le moteur Meilisearch (algorithme BM25) pour classer les résultats par pertinence. Tapez un titre, un auteur, un ISBN ou un sujet : les correspondances les plus proches apparaissent en premier, avec les termes recherchés surlignés en jaune.</P>
            <P>Les en-têtes de colonnes restent cliquables pour trier manuellement par titre, auteur ou type.</P>
          </>
        ),
      },
      {
        id: 'historique-catalogue', title: 'Historique des notices et des autorités',
        content: (
          <>
            <H2>Historique des notices et des autorités</H2>
            <P>Chaque intervention sur une notice bibliographique ou sur une notice d'autorité est enregistrée : qui l'a faite, quand, sur quel champ, et quelle valeur a remplacé quelle autre. Cet historique répond à trois usages quotidiens. Comprendre une notice devenue incohérente en remontant la suite des corrections. Retrouver le travail d'une personne, par exemple pour vérifier la reprise d'un stagiaire ou pour rejouer une consigne de catalogage sur les notices déjà traitées. Justifier l'état du catalogue devant un partenaire, un réseau ou un catalogue collectif qui conteste une donnée.</P>

            <H3>Où le consulter</H3>
            <Ul>
              <Li><strong>Depuis une notice</strong> : onglet <Badge>Historique</Badge> de l'éditeur de notice, à côté de Zones, Exemplaires et Relations. La liste va de l'intervention la plus récente à la plus ancienne.</Li>
              <Li><strong>Depuis une autorité</strong> : bloc <Badge>Historique des modifications</Badge> replié en bas de la fiche d'autorité. Il s'ouvre d'un clic et n'interroge la base qu'à ce moment.</Li>
              <Li><strong>Pour interroger l'ensemble du catalogue</strong> : menu <Badge>Catalogue → Historique du catalogue</Badge>. Les filtres portent sur l'intervenant, l'action, le champ, la période et le contenu de la valeur modifiée. Chaque ligne renvoie vers la notice ou l'autorité concernée.</Li>
            </Ul>

            <H3>Activation et réglage</H3>
            <P>Il n'y a rien à activer. Les tables <Code>notice_hist</Code> et <Code>autorite_hist</Code> sont créées au démarrage de l'application, par la même migration automatique que le reste du schéma, et l'enregistrement commence immédiatement. Aucun script à lancer, aucun paramètre à cocher.</P>
            <P>L'intervenant enregistré est le compte professionnel connecté au moment de l'enregistrement. Son identifiant de connexion est recopié en clair à côté de son numéro de compte : la trace reste lisible après la fermeture du compte, ce qui est indispensable pour un historique qui doit survivre au départ d'un agent. Les traitements sans personne derrière (moissonnage nocturne, reprise de données, retrait d'un titre par le fournisseur) apparaissent sous la mention <strong>Automate</strong>, avec leur origine.</P>
            <P>La consultation demande simplement d'être authentifié dans l'interface professionnelle. Aucun écran ne permet d'effacer ou de corriger une ligne d'historique : une trace qui se retouche ne prouve rien, et c'est elle qui alimente aussi l'exposition des suppressions par l'entrepôt OAI-PMH.</P>

            <H3>Ce qui est enregistré</H3>
            <Ul>
              <Li><strong>Création</strong> : ouverture de la notice ou de l'autorité, avec son type.</Li>
              <Li><strong>Modification</strong> : une ligne par champ réellement changé, sous la forme <Code>200$a</Code>, <Code>statut</Code>, <Code>type_doc</Code>, avec l'ancienne et la nouvelle valeur. Un enregistrement qui ne change rien n'écrit rien.</Li>
              <Li><strong>Suppression</strong> et <strong>restauration</strong> : y compris la suppression définitive, dont la trace subsiste après la disparition de la notice.</Li>
              <Li><strong>Fusion</strong> : sur la notice conservée comme sur la notice absorbée.</Li>
              <Li><strong>Import</strong>, <strong>moissonnage</strong>, <strong>reprise</strong> : l'origine dit d'où vient la notice.</Li>
              <Li><strong>Exemplaire supprimé</strong> : le départ d'un exemplaire, avec sa bibliothèque et son code-barres.</Li>
            </Ul>

            <H3>Les pièges</H3>
            <Note>Les notices modifiées <strong>avant</strong> la mise en service de cette fonction n'ont pas d'historique : leur onglet reste vide jusqu'à la première correction suivante. Seules les notices déjà marquées supprimées ont reçu une trace rétroactive, datée de leur dernière modification, pour que l'entrepôt puisse les annoncer.</Note>
            <Note>Les chargements de masse (import de fichier, reprise de données) écrivent <strong>une ligne par notice</strong> et non le détail zone par zone. Le détail complet d'un chargement de plusieurs centaines de milliers de notices multiplierait le volume écrit par cent sans rien apprendre à personne, puisque tout y est nouveau. Le détail champ par champ est réservé aux corrections faites à l'écran.</Note>
            <Note>L'historique nomme des agents : il relève du registre des traitements de l'établissement au titre du suivi de l'activité professionnelle. Il ne contient en revanche aucune donnée de lecteur.</Note>
            <Tip>Pour retrouver toutes les notices qu'une personne a touchées un jour donné, choisir l'intervenant et la période dans <Badge>Catalogue → Historique du catalogue</Badge>, puis laisser les autres filtres vides. Le compteur affiche le nombre d'interventions et le nombre de notices distinctes concernées.</Tip>

            <H3>Interface de programmation</H3>
            <Code block>{`GET /api/historique/notice/{id}          # historique d'une notice
GET /api/historique/autorite/{id}        # historique d'une autorité
GET /api/historique/recherche?entite=notice&agent=&action=&champ=&du=&au=&texte=
GET /api/historique/intervenants?entite=notice`}</Code>
          </>
        ),
      },
      {
        id: 'grilles', title: 'Grilles de saisie',
        content: (
          <>
            <H2>Grilles de saisie</H2>
            <P>Les grilles définissent les zones UNIMARC affichées lors de la saisie, leur ordre et leur caractère obligatoire. Chaque type de document peut avoir une ou plusieurs grilles.</P>
            <H3>Gérer les grilles</H3>
            <P>Aller dans <Badge>Administration → Grilles de saisie</Badge>. Les grilles par défaut (Monographie, DVD, Périodique) peuvent être modifiées ou dupliquées.</P>
            <H3>Structure d'une grille</H3>
            <Ul>
              <Li>Nom et type de document associé</Li>
              <Li>Liste ordonnée de zones UNIMARC</Li>
              <Li>Pour chaque zone : sous-zones activées, indicateurs, caractère obligatoire</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'exemplaires', title: 'Exemplaires',
        content: (
          <>
            <H2>Exemplaires</H2>
            <P>Un exemplaire est une copie physique d'une notice. Depuis la fiche notice, onglet <Badge>Exemplaires</Badge>. La <strong>recherche directe par code-barres ou cote</strong> est accessible via <strong>Catalogue &gt; Exemplaires</strong>.</P>
            <H3>Champs d'un exemplaire</H3>
            <Ul>
              <Li><strong>Code-barres</strong> : identifiant unique (zone 995 $f en UNIMARC)</Li>
              <Li><strong>Cote</strong> : localisation physique dans les rayons</Li>
              <Li><strong>Type de cote</strong> : système selon lequel la cote se lit : classification décimale de Dewey, classification décimale universelle, classification de la National Library of Medicine, ou système propre à l'établissement. Le champ se règle exemplaire par exemplaire : un réseau qui réunit une bibliothèque de santé et des bibliothèques de lettres fait cohabiter deux systèmes. Laissé vide à la création, il reçoit le système réglé sur la bibliothèque (<strong>Administration → Sites</strong>, champ <em>Type de cote par défaut</em>).</Li>
              <Li><strong>Section / Localisation</strong> : sélecteurs hiérarchiques (Bibliothèque › Section › Localisation) configurables dans <strong>Admin &gt; Localisations</strong>. En l'absence de référentiel, saisie libre.</Li>
              <Li><strong>Localisation temporaire</strong> : lieu où le document séjourne provisoirement, avec sa date de retour. Voir ci-dessous.</Li>
              <Li><strong>Zones locales</strong> : trois champs que l'établissement nomme lui-même, dans l'onglet Gestion. Voir ci-dessous.</Li>
              <Li><strong>Statut</strong> : état opérationnel : disponible, prêtée, réservée, perdue, désherbée, en traitement, en_transit</Li>
              <Li><strong>Prêtable</strong> : case à cocher indiquant si l'exemplaire peut être emprunté</Li>
              <Li><strong>Réservable</strong> : case à cocher indiquant si l'exemplaire peut être réservé (indépendant du prêt)</Li>
              <Li><strong>Prix / Date d'acquisition</strong> : pour le suivi budgétaire</Li>
              <Li><strong>Mode d'acquisition</strong> : achat, <strong>don</strong>, échange, dépôt légal ou autre. Les exemplaires reçus en <strong>don</strong> se cataloguent directement (hors circuit de commande) en sélectionnant ce mode et en renseignant l'<strong>origine / donateur</strong>. Le mode d'acquisition est une <strong>dimension d'analyse</strong> : les dons sont dénombrables et filtrables dans le générateur de statistiques (Administration → Statistiques).</Li>
              <Li><strong>N° d'inventaire</strong> : numéro d'entrée du registre d'inventaire. Laissé vide à la création, il est <strong>attribué automatiquement</strong> au format <Code>AAAA-NNNNN</Code> (année + séquence). Saisie manuelle possible pour reprendre une numérotation existante.</Li>
              <Li><strong>Tomaison</strong> : numéro de tome/volume pour les monographies en plusieurs volumes rattachées à une même notice.</Li>
              <Li><strong>Code de gestion</strong> : état documentaire complémentaire au statut opérationnel : abîmé, disparu, masqué, en reliure, en restauration. Sert au suivi du document sans changer sa disponibilité.</Li>
              <Li><strong>Note publique typée</strong> : mention normalisée affichée au catalogue public (consultation sur place, communication différée, prêt aux collectivités, exclu du prêt), en complément de la note publique libre.</Li>
              <Li><strong>Code statistique</strong> : marqueur libre (centre d'intérêt, genre, segment) repris comme dimension dans le générateur de statistiques.</Li>
              <Li><strong>Nouveauté</strong> : marque l'exemplaire comme nouveauté. Si une <strong>durée de nouveauté</strong> est paramétrée (Administration → Paramètres, <Code>nouveaute_duree_jours</Code>), la marque est posée automatiquement à la création et <strong>retirée automatiquement</strong> à l'échéance par une tâche quotidienne.</Li>
              <Li><strong>Statistiques de prêt</strong> : la fiche exemplaire affiche le nombre total de prêts, le nombre sur l'année en cours et la date du dernier prêt (calculés à la volée).</Li>
            </Ul>

            <H3>Statut vs politique de prêt</H3>
            <P>QuadriSIGB sépare clairement deux concepts, conformément aux standards ILS (SIP2/NCIP) :</P>
            <Ul>
              <Li><strong>Statut</strong> : l'état physique/opérationnel de l'exemplaire (où il se trouve, ce qui lui arrive). Géré automatiquement par le système lors des prêts, retours, transits.</Li>
              <Li><strong>Politique</strong> : ce qu'on a le droit de faire avec l'exemplaire. Deux cases à cocher indépendantes : <em>Prêtable</em> et <em>Réservable</em>.</Li>
            </Ul>
            <P>Exemples concrets :</P>
            <Ul>
              <Li>Un <strong>usuel</strong> (encyclopédie, dictionnaire) : disponible + non prêtable + non réservable</Li>
              <Li>Un <strong>DVD nouveauté</strong> qu'on veut protéger des files d'attente : disponible + prêtable + non réservable</Li>
              <Li>Un <strong>périodique pour une expo</strong> : disponible + non prêtable + réservable</Li>
            </Ul>
            <Tip>Ces deux attributs sont aussi configurables par lot via les paniers (actions "Rendre prêtable/non prêtable", "Rendre réservable/non réservable") et par règle de circulation (matrice type_doc × type_usager × site).</Tip>
            <H3>Points importants</H3>
            <Ul>
              <Li><strong>Bibliothèque (site) obligatoire</strong> : la sélection d'un site est requise pour créer un exemplaire. Le bouton Enregistrer est désactivé tant qu'aucun site n'est choisi.</Li>
              <Li><strong>Date d'acquisition</strong> : pré-remplie à la date du jour à la création</Li>
              <Li><strong>Statut "Désherbé"</strong> : exemplaire retiré du fonds mais conservé en base</Li>
              <Li><strong>Cotes validées</strong> : liste de contrôle importable par CSV dans <strong>Admin &gt; Cotes validées</strong></Li>
            </Ul>
            <H3>Localisation temporaire</H3>
            <P>Un exemplaire part en exposition, en salle de lecture surveillée ou en réserve pour quelques semaines, puis regagne son rayon. Le bloc <Badge>Déplacement provisoire</Badge> de l'onglet Description porte ce séjour : le lieu où le document se trouve pendant l'absence et la date à laquelle il rentre. <strong>La localisation permanente reste inscrite au-dessus</strong> : au retour, personne n'a besoin de se rappeler d'où le document venait.</P>
            <Ul>
              <Li><strong>Le catalogue public envoie le lecteur au bon endroit</strong> : pendant le séjour, la fiche publique et les résultats de recherche annoncent la localisation temporaire. La localisation permanente reste accessible à côté, pour la gestion.</Li>
              <Li><strong>Le retour est automatique</strong> : une tâche quotidienne, à 2 h 40, ramène à leur localisation permanente les exemplaires dont la date de fin est passée. Le retour est inscrit dans l'historique de localisation de l'exemplaire, comme n'importe quelle réaffectation.</Li>
              <Li><strong>Sans date de fin</strong>, le séjour dure jusqu'à ce qu'un agent vide le champ. C'est le cas d'un chantier dont personne ne connaît le terme.</Li>
              <Li><strong>Par lot</strong> : l'action <Badge>Envoyer en localisation temporaire</Badge> déplace toute une sélection d'un coup, avec sa date de retour et son motif. Vider le champ ramène le lot au rayon.</Li>
              <Li><strong>En recherche</strong> : le filtre <Badge>Déplacement provisoire</Badge> de <strong>Catalogue → Exemplaires</strong> isole les exemplaires actuellement hors de leur rayon, ce qui permet de récupérer une vitrine sans tenir de liste à part.</Li>
            </Ul>

            <H3>Zones locales</H3>
            <P>Trois champs sont réservés d'avance sur l'exemplaire pour les besoins de gestion propres à l'établissement : le programme d'enseignement qui a justifié un achat, le legs dont un document provient, un marquage de concours. L'administrateur les nomme et fixe leurs valeurs autorisées dans <Badge>Administration → Zones locales exemplaire</Badge> ; l'agent choisit ensuite dans la liste, onglet Gestion de la fiche.</P>
            <Ul>
              <Li><strong>Liste fermée</strong> : un champ libre se remplit en quelques mois de variantes orthographiques qui rendent la facette de recherche et le tri des exports inutilisables. Une valeur hors liste est refusée, y compris par l'API et par les traitements par lot.</Li>
              <Li><strong>Une zone fermée n'apparaît nulle part</strong> : ni dans la fiche, ni dans les filtres de recherche, ni dans le choix des colonnes d'export. Les valeurs déjà saisies sont conservées et reviennent si la zone est rouverte.</Li>
              <Li><strong>Retrait d'une valeur</strong> : la suppression est refusée tant que des exemplaires la portent, et l'écran affiche leur nombre. Désactiver la valeur la retire du choix sans toucher aux exemplaires existants.</Li>
              <Li><strong>Partout où l'exemplaire va</strong> : les zones se retrouvent en recherche professionnelle (filtres et facettes, sous le nom que vous leur avez donné), dans les traitements par lot, dans les exports (colonnes nommées de même) et dans la reprise de données.</Li>
            </Ul>

            <H3>Modèles d'exemplaires</H3>
            <P>Les modèles permettent de pré-remplir le formulaire de création avec des valeurs récurrentes (cote, section, localisation, type de document, prêtable…). Dans l'onglet Exemplaires d'une notice :</P>
            <Ul>
              <Li>Sélectionner <strong>Depuis un modèle…</strong> dans le menu déroulant à gauche du bouton Ajouter</Li>
              <Li>Le formulaire s'ouvre pré-rempli avec les valeurs du modèle</Li>
              <Li>Seul le code-barres reste vide (unique par exemplaire)</Li>
            </Ul>
            <P>Les modèles sont gérés via <Code>GET/POST/PUT/DELETE /api/exemplaire-templates</Code>.</P>

            <H3>Workflow exemplaire</H3>
            <Ul>
              <Li>À la réception d'un document : statut <Badge color="amber">en_traitement</Badge></Li>
              <Li>Après catalogage complet : statut <Badge color="green">disponible</Badge></Li>
              <Li>Lors d'un prêt : statut <Badge color="blue">prêtée</Badge> (géré par le module Circulation)</Li>
              <Li>Lors d'un retour dans un site différent : statut <Badge color="amber">en_transit</Badge> (géré par le module Circulation)</Li>
            </Ul>
            <H3>Sélection et opérations par lot</H3>
            <P>Depuis <Badge>Catalogue → Exemplaires</Badge>, les résultats de recherche disposent de cases à cocher pour sélectionner des exemplaires :</P>
            <Ul>
              <Li>Cocher un ou plusieurs exemplaires → la <strong>barre flottante</strong> apparaît en bas de page</Li>
              <Li>Bouton jaune <Badge color="amber">Actions</Badge> → exécuter une action en masse directement (statut, localisation, section, désherber, supprimer)</Li>
              <Li>Bouton <strong>Panier</strong> → ajouter la sélection à un panier existant ou nouveau</Li>
              <Li>Bouton <Badge>⋮</Badge> sur chaque ligne → ajout individuel à un panier</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'localisations', title: 'Localisations hiérarchiques',
        content: (
          <>
            <H2>Localisations hiérarchiques</H2>
            <P>Les localisations décrivent <strong>où se trouve physiquement un document</strong> au sein d'une bibliothèque. QuadriSIGB les organise en <strong>arborescence propre à chaque bibliothèque</strong>, sur <strong>autant de niveaux que nécessaire</strong> : un petit site garde une simple liste à plat (un seul niveau), un grand réseau peut descendre à cinq niveaux ou plus (ex. <em>Bibliothèque centrale › Adulte › Documentaires › 900 › Histoire locale</em>). Il n'y a aucun paramètre de profondeur à régler : le modèle est récursif, on ajoute des niveaux uniquement là où c'est utile. Chaque exemplaire est rattaché au <strong>nœud le plus fin</strong> de la branche.</P>

            <H3>Accès et permissions</H3>
            <P>Écran <Badge>Catalogage → Localisations</Badge> (URL <Code>/admin/localisations</Code>). Réservé aux administrateurs du module <Code>catalogage</Code> (la consultation suffit en lecture, la modification exige l'admin du module).</P>

            <H3>Lire l'arbre</H3>
            <Ul>
              <Li>Sélectionner d'abord la <strong>bibliothèque</strong> dans la liste déroulante : son arbre s'affiche, indenté par niveau.</Li>
              <Li>Chaque nœud montre son <strong>libellé</strong> et, s'il en a un, son <strong>code</strong> entre crochets (ex. <Code>[MAG-1]</Code>). Le code est un identifiant stable, utile pour les références externes (RFID, cotation, automates) ; il reste vide tant qu'on ne le renseigne pas.</Li>
              <Li>Les actions d'un nœud apparaissent au survol de la ligne, à droite.</Li>
            </Ul>

            <H3>Créer</H3>
            <Ul>
              <Li><strong>Localisation racine</strong> : champ en bas de l'arbre + bouton <Badge>+ Racine</Badge> → crée un nœud de premier niveau (ex. <em>Adulte</em>, <em>Jeunesse</em>, <em>Magasins</em>).</Li>
              <Li><strong>Sous-localisation</strong> : bouton <strong>+</strong> sur un nœud → saisir le libellé → valider (✓). Le nouveau nœud devient enfant de celui-ci.</Li>
            </Ul>

            <H3>Renommer</H3>
            <P>Bouton <strong>crayon</strong> sur un nœud → édition du libellé en ligne → ✓ pour valider, ✗ pour annuler. Le renommage n'affecte pas les rattachements d'exemplaires.</P>

            <H3>Déplacer</H3>
            <P>Bouton <strong>déplacer</strong> → choisir la nouvelle position dans la liste : soit <strong>(racine)</strong>, soit un autre nœud comme parent. <strong>Tout le sous-arbre suit</strong> (les enfants restent attachés). La liste des cibles exclut le nœud lui-même et ses descendants : on ne peut pas déplacer une branche à l'intérieur d'elle-même (protection anti-cycle ; tentative refusée par le serveur).</P>

            <H3>Supprimer</H3>
            <P>Bouton <strong>corbeille</strong>. La suppression est <strong>refusée</strong> dans deux cas, avec message explicite :</P>
            <Ul>
              <Li>le nœud a des <strong>sous-localisations</strong> → les supprimer ou les déplacer d'abord ;</Li>
              <Li>des <strong>exemplaires sont rattachés</strong> au nœud → les réaffecter d'abord.</Li>
            </Ul>

            <H3>Interactions</H3>
            <Ul>
              <Li><strong>Affectation des exemplaires</strong> : la réaffectation de masse passe par les <strong>paniers</strong> (action « Changer la localisation / section »), et les mouvements sont tracés (voir <em>Fonds tournants &amp; bibliothèque éphémère</em>). Chaque exemplaire conserve le chemin de sa localisation.</Li>
              <Li><strong>Recherche d'exemplaires</strong> : filtrer sur une localisation remonte automatiquement <strong>tout son sous-arbre</strong> (un filtre sur <em>Adulte</em> inclut <em>Adulte › Documentaires › 900</em>). Techniquement via le paramètre <Code>localisation_path</Code>.</Li>
            </Ul>

            <H3>Rétrocompatibilité et reprise de données</H3>
            <P>Les anciens champs texte <Code>section</Code> et <Code>localisation</Code> de l'exemplaire restent <strong>maintenus en parallèle</strong> de l'arbre. Conséquence : la recherche par facettes, le catalogue public, le SIP2 et les exports continuent de fonctionner sans rien changer. À la mise en service, une migration interne crée automatiquement l'arbre à partir des couples (section, localisation) existants et rattache chaque exemplaire ; pour une reprise depuis un autre SIGB, la hiérarchie source (même profonde) est recréée à l'identique.</P>

            <H3>Aspects techniques</H3>
            <Ul>
              <Li>Table <Code>localisations_hier</Code> : arbre récursif (<Code>parent_id</Code>) + <strong>chemin matérialisé</strong> <Code>path</Code> (ex. <Code>/12/45/</Code>) permettant de filtrer un sous-arbre par préfixe.</Li>
              <Li>Exemplaire : <Code>localisation_id</Code> (nœud feuille) + <Code>localisation_path</Code> (dénormalisé pour la recherche).</Li>
              <Li>API : <Code>GET /api/localisations?site_id=</Code> (arbre), <Code>POST</Code> (créer), <Code>PUT /id</Code> (renommer ou déplacer avec <Code>move:true</Code>), <Code>DELETE /id</Code> (gardée).</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'migration', title: 'Reprise de données (migration)',
        content: (
          <>
            <H2>Reprise de données (migration)</H2>
            <P>Console <strong>générique</strong> de reprise des données d'un ancien système vers QuadriSIGB. Le moteur est <strong>piloté par configuration</strong> (table de conversion, mappings) : il n'y a aucune règle propre à un éditeur particulier dans le code. Deux formats source sont acceptés : l'<strong>ISO 2709 UNIMARC</strong> (notices bibliographiques) et le <strong>CSV tabulaire</strong> (catalogues à plat, et surtout exemplaires/usagers que les SIGB n'exportent pas en MARC). Un catalogue exportant l'un de ces formats se reprend sans développement spécifique.</P>

            <H3>Accès et permissions</H3>
            <P>Écran <Badge>Catalogage → Reprise de données</Badge> (URL <Code>/admin/migration</Code>), réservé aux administrateurs du module <Code>catalogage</Code>.</P>

            <H3>Principe : reprise par lots + alignement BnF</H3>
            <Ul>
              <Li>Chaque notice porte un <strong>n° de lot</strong> en zone <Code>990</Code> (« Lot 1 », « Lot 2 »…), défini d'un commun accord avec la bibliothèque (typiquement par typologie / localisation).</Li>
              <Li><strong>Lot 1</strong> (fonds patrimonial) = <strong>passe-plat</strong> : importé tel quel, jamais modifié.</Li>
              <Li>Autres lots : la notice est <strong>alignée sur la BnF</strong> par <strong>correspondance exacte</strong> (ISBN <strong>et</strong> titre <strong>et</strong> auteur <strong>et</strong> date), puis <strong>certaines zones sont écrasées par la version BnF</strong> selon une <strong>table de conversion zone × lot</strong> (qui décide, zone par zone, si l'on garde la version locale ou si l'on prend la BnF).</Li>
            </Ul>

            <H3>Onglet « Simulation » (dry-run)</H3>
            <P>Charger un fichier <strong>ISO 2709 UNIMARC</strong> ou <strong>CSV</strong> : le moteur route les notices par lot, interroge la BnF <strong>en direct</strong> et applique les règles, <strong>sans rien écrire en base</strong>. Le rapport affiche, par notice : le <strong>lot</strong>, le <strong>statut</strong> et le <strong>détail</strong> :</P>
            <Ul>
              <Li><strong>converti</strong> : correspondance exacte trouvée ; la liste des <strong>zones écrasées par la BnF</strong> est indiquée.</Li>
              <Li><strong>passe-plat</strong> : lot 1, repris intact.</Li>
              <Li><strong>anomalie</strong> : avec la raison : <em>sans ISBN</em>, <em>aucune notice BnF</em>, ou <em>aucune correspondance exacte</em> (titre, auteur ou date divergents). Ces notices restent locales et sont à traiter manuellement.</Li>
            </Ul>
            <Tip>La simulation est <strong>plafonnée à 40 notices</strong> par fichier (les appels au catalogue BnF sont réels) ; au-delà, le fichier est tronqué pour l'aperçu, ce qui est signalé.</Tip>

            <H3>Format CSV et mapping</H3>
            <P>Le lecteur CSV est <strong>générique</strong> : séparateur <Code>;</Code> détecté automatiquement (<Code>,</Code>/tabulation/<Code>|</Code> reconnus), encodage UTF-8 (BOM toléré, repli latin-1). Un <strong>mapping</strong> JSON facultatif <Code>{'{'} "colonne source" : "cible" {'}'}</Code> décrit l'export du client ; <strong>laissé vide, les en-têtes de colonnes sont eux-mêmes les cibles</strong> (« CSV pivot direct »).</P>
            <Ul>
              <Li>Notices, cibles possibles : <Code>200$a</Code> (zone 200 sous-zone a ; indicateurs : <Code>200$a$2$1</Code>), <Code>source_id</Code>, <Code>ean</Code>, <Code>lot</Code>, <Code>type_doc</Code>.</Li>
              <Li>Exemplaires, cibles possibles : <Code>code_barres</Code>, <Code>notice_source_id</Code> (rattachement à la notice), <Code>localisation_code</Code>, <Code>section</Code>, <Code>cote</Code>, <Code>type_exemplaire</Code>, <Code>statut</Code>, <Code>site_code</Code>.</Li>
              <Li>Les colonnes non mappées passent dans <Code>champs_locaux</Code>, que le chargeur écrit en note interne de l'exemplaire ou en note du lecteur. Une colonne ou une ligne écartée figure au rapport.</Li>
            </Ul>

            <H3>Onglet « Données de gestion »</H3>
            <P>Les catégories que le catalogue ne porte pas se reprennent chacune par son bouton, dans l'ordre des dépendances : chaque ligne se rattache à ce que l'étape précédente a écrit. Un <strong>rapport</strong> distingue les lignes <strong>chargées</strong> des <strong>déjà présentes</strong>, et énumère les <strong>lignes écartées avec leur motif</strong> : un fournisseur absent, un lecteur non repris, une ligne de commande sans prix. Rien ne disparaît en silence, et le fichier corrigé se rejoue sans doublon.</P>
            <Ul>
              <Li><strong>Fournisseurs</strong> : cibles : <Code>source_id</Code>, <Code>nom</Code>, <Code>contact</Code>, <Code>email</Code>, <Code>telephone</Code>, <Code>adresse</Code>, <Code>remise_defaut</Code>, <Code>notes</Code>. Sans code source, le nom fait la clé.</Li>
              <Li><strong>Commandes et lignes</strong> : une ligne du fichier par ligne de commande, regroupées sur <Code>commande_source_id</Code> ; cibles d'en-tête <Code>numero</Code>, <Code>fournisseur_source_id</Code>, <Code>date_commande</Code>, <Code>statut_commande</Code>, et de ligne <Code>titre</Code>, <Code>auteur</Code>, <Code>isbn</Code>, <Code>quantite</Code>, <Code>prix_unitaire</Code>, <Code>remise_pct</Code>, <Code>statut_ligne</Code>, <Code>exercice</Code>, <Code>notice_source_id</Code>. L'engagement comptable est repris ligne à ligne ; une ligne fautive n'emporte pas le bon.</Li>
              <Li><strong>Réservations en cours</strong> : cibles : <Code>usager_source_id</Code>, <Code>notice_source_id</Code> ou <Code>exemplaire_source_id</Code>, <Code>statut</Code>, <Code>priorite</Code>, <Code>date_resa</Code>, <Code>date_expiration</Code>, <Code>site_code</Code>. Le rang de la file vient de la source ; à défaut, la demande prend la fin de la file, dans l'ordre des lignes du fichier.</Li>
              <Li><strong>Historique de circulation</strong> : cibles : <Code>exemplaire_source_id</Code>, <Code>type_evenement</Code>, <Code>date_evenement</Code>, <Code>usager_source_id</Code>, <Code>site_code</Code>, <Code>details</Code>. Les natures reconnues sont le prêt, le retour, la prolongation, les deux sens du transit, la perte et le désherbage ; une nature inconnue arrête la ligne plutôt que de fausser les statistiques d'activité. Les mouvements dont le système sortant a déjà effacé le lecteur sont repris marqués anonymisés.</Li>
            </Ul>
            <Tip>Un statut ou une nature que le moteur ne reconnaît pas arrête la ligne concernée, avec le libellé reçu dans le motif. C'est ce qui permet de compléter la table de correspondance avant la bascule, au lieu de découvrir après coup une file d'attente ou un journal faussés.</Tip>

            <H3>Onglet « Chargement réel »</H3>
            <P>Écrit la reprise <strong>en base</strong>. Convertit les notices (mêmes règles que la simulation) puis les insère, et rattache un fichier <strong>CSV d'exemplaires</strong> optionnel via <Code>notice_source_id</Code>. Le chargement exige une <strong>case de confirmation</strong> explicite. Le rapport distingue les notices <strong>chargées</strong> des <strong>déjà présentes</strong> (idempotence), et signale les exemplaires <strong>orphelins</strong> (notice source introuvable).</P>
            <Tip>Chaque appel reprend jusqu'à <strong>500 notices</strong>, l'alignement BnF interrogeant l'agence notice par notice. Relancer un fichier déjà chargé ne crée aucun doublon : la table de correspondance reconnaît les notices déjà reprises. La reprise d'un catalogue complet relève de la phase projet, que Quadrifoglio.ai conduit avec l'établissement.</Tip>

            <H3>Onglet « Table de conversion »</H3>
            <P>Affiche, pour chaque zone UNIMARC, la règle « Écrasement BnF » et son libellé. C'est la transcription de la grille définie avec la bibliothèque : éditable en configuration, elle pilote la simulation comme le chargement réel.</P>

            <H3>Limites (état actuel)</H3>
            <Ul>
              <Li>Huit catégories se chargent : <strong>notices</strong> (ISO 2709 ou CSV), <strong>localisations</strong>, <strong>exemplaires</strong>, <strong>usagers</strong>, <strong>prêts en cours</strong>, <strong>périodiques</strong>, <strong>fournisseurs et commandes</strong>, <strong>réservations et historique de circulation</strong>. Chacune se rattache aux précédentes par la table de correspondance des identifiants source.</Li>
              <Li>Le rattachement des <strong>états de collection</strong> de périodiques passe par la cote, faute de lien bibliographique dans les exports courants : les états dont la notice de série n'est pas dans le périmètre chargé restent à rattacher.</Li>
              <Li>Le chargement réel est <strong>synchrone</strong> et plafonné par appel ; une reprise massive se fait par fichiers fractionnés. Un traitement en tâche de fond est une évolution ultérieure.</Li>
              <Li>L'alignement des <strong>autorités</strong> n'est fiable que par identifiant (ARK/FRBNF) ; sans identifiant, l'enregistrement part en anomalie plutôt que de produire un lien erroné.</Li>
            </Ul>

            <H3>Aspects techniques</H3>
            <Ul>
              <Li>Architecture : format <strong>pivot</strong> neutre → adaptateurs de sources (ISO 2709, CSV) → conversion (BnF + règles) → chargeurs (cible QuadriSIGB). Source-agnostique.</Li>
              <Li>Alignement : SRU publique BnF (<Code>catalogue.bnf.fr/api/SRU</Code>, CQL <Code>bib.isbn</Code>, UNIMARC/MarcXchange).</Li>
              <Li>Idempotence : table <Code>migration_map</Code> (id source → id cible) → la reprise est rejouable sans doublon (itérations de tests).</Li>
              <Li>Endpoints : <Code>GET /api/migration/rules</Code>, <Code>POST /api/migration/dry-run</Code>, <Code>POST /api/migration/run</Code>, puis une route par catégorie : <Code>run-localisations</Code>, <Code>run-usagers</Code>, <Code>run-prets</Code>, <Code>run-periodiques</Code>, <Code>run-fournisseurs</Code>, <Code>run-commandes</Code>, <Code>run-reservations</Code>, <Code>run-circulation</Code>.</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'reprise-fusion', title: 'Reprise et fusion de plusieurs bases',
        content: (
          <>
            <H2>Reprise et fusion de plusieurs bases</H2>
            <P>Un réseau qui quitte plusieurs logiciels réunit ses catalogues en un seul. Cet écran reçoit un paquet par base, charge chaque paquet dans l'ordre des dépendances, rapproche les notices communes, relève les codes-barres et les numéros de carte déjà pris, puis conserve un compte rendu. La reprise d'une seule base, décrite à la rubrique précédente, reste disponible et n'en dépend pas.</P>

            <H3>Convertir des exports à l'écran</H3>
            <P>Pour un logiciel qui livre des exports à plat, comme Syrtis ou Decalog, le bloc « Convertir des exports tabulaires et ISO 2709 » de l'onglet Bases permet de produire le paquet sans quitter la console.</P>
            <Ul>
              <Li><strong>Régler la correspondance.</strong> Choisissez le connecteur et l'export, puis indiquez pour chaque colonne sa cible : un champ du paquet, ou pour des notices à plat un code tel que <Code>001</Code> ou <Code>200$a</Code>. « Lire les colonnes d'un export » lit la seule ligne d'en-tête du fichier et signale les colonnes sans cible.</Li>
              <Li><strong>Convertir.</strong> Choisissez la base, déposez les notices en ISO 2709 ou en export tabulaire, puis les autres exports. Le connecteur produit le paquet, qui rejoint la base comme un paquet déposé. Le système détruit aussitôt les exports reçus.</Li>
              <Li><strong>Lire le résultat.</strong> Le manifeste de la base nomme les colonnes écartées. Un nom qui désigne un secret reste écarté, même avec une cible.</Li>
            </Ul>
            <Note>Aucun format d'export public de Syrtis n'a été trouvé : sa correspondance par défaut reste une hypothèse, éprouvée sur un jeu fictif. Elle doit être confrontée au premier export réel. Cette fonction exige le dépôt des connecteurs sur l'instance (variable <Code>QUADRI_MIGRATION_DIR</Code>) ; sans lui, la console reçoit seulement des paquets déjà produits.</Note>

            <H3>Accès</H3>
            <P>Écran <Badge>Administration → Reprise et fusion de bases</Badge>, URL <Code>/admin/reprise</Code>. Seul l'administrateur général l'ouvre. Le rôle de démonstration en est exclu, même en lecture, parce que la console montre des lecteurs. Aucune de ses adresses n'est servie au site public. Rien n'est à activer : les tables se créent au démarrage de l'application.</P>

            <H3>Le chemin d'une base</H3>
            <Ul>
              <Li><strong>Produire le paquet.</strong> Le connecteur du logiciel quitté lit l'export et rend une archive ZIP : manifeste, UNIMARC et fichiers tabulaires. Le dépôt <Code>quadri-migration</Code> fournit les connecteurs <Code>connecteurs/pmb</Code> (dump SQL et UNIMARC) et <Code>connecteurs/decalog</Code> (ISO 2709 et exports tabulaires, avec un fichier de correspondance modifiable).</Li>
              <Li><strong>Déclarer la base</strong> dans l'onglet <Badge>Bases et paquets</Badge> : code, nom, préfixe, logiciel, site de rattachement et ordre de chargement. Chargez la tête de réseau d'abord : en cas de doublon, la notice déjà chargée est celle que le catalogue retient.</Li>
              <Li><strong>Déposer le paquet</strong>, puis ouvrir <Badge>Manifeste</Badge> pour voir les comptages et les colonnes écartées.</Li>
              <Li><strong>Régler</strong> les correspondances et la campagne (voir plus bas).</Li>
              <Li><strong>Jouer</strong> la reprise à blanc, lire le compte rendu, décider des collisions, compléter les correspondances, puis rejouer. Un rejeu ne recrée rien : il charge seulement ce qui manquait.</Li>
              <Li><strong>Vider pour rejouer</strong> si un réglage a changé ce qui est déjà chargé, comme le recouvrement. Un rejeu sans vidage ne reprend pas les notices déjà chargées : leurs motifs de non-recouvrement restent au compte rendu de la passe qui les a chargées. Videz la base avant la reprise définitive pour obtenir un compte rendu complet.</Li>
              <Li><strong>Lancer la reprise définitive</strong>, puis <strong>clore</strong> la base. Enfin, réindexez le catalogue depuis l'onglet <Badge>Autorités et sources</Badge>.</Li>
            </Ul>

            <H3>Bases et paquets</H3>
            <Ul>
              <Li><strong>Préfixe</strong> : il précède tout identifiant d'origine dans la table de correspondance <Code>migration_map</Code>. Lettres, chiffres, tiret et trait bas. Une base chargée ne change plus de code ni de préfixe : videz-la d'abord.</Li>
              <Li><strong>Dépôt</strong> : l'application refuse une archive illisible, une version de paquet inconnue et un paquet qui porte le code d'une autre base. Elle range l'archive hors du dossier servi, dans <Code>reprise_paquets</Code>, et en garde l'empreinte.</Li>
              <Li><strong>Jouer</strong> : une seule tâche tourne à la fois. Le panneau <Badge>Dernières tâches</Badge> suit l'étape en cours. Une tâche muette depuis un quart d'heure passe à l'état interrompu, et la relance repart sans doublon.</Li>
              <Li><strong>Vider pour rejouer</strong> : retire ce que cette base seule a écrit, d'après la table de correspondance. Une ligne que cette table ne désigne pas reste, comme une notice partagée avec une autre base ou une notice qui porte un exemplaire saisi depuis. Les décisions de collision et les comptes rendus restent aussi.</Li>
              <Li><strong>Détruire le paquet</strong> : efface la copie de travail, qui contient des données personnelles.</Li>
              <Li><strong>Clore la reprise</strong> : possible une fois toutes les collisions de la base décidées. La base ne se rejoue plus et ne se vide plus. La copie de travail disparaît, ainsi que le lien entre les numéros d'origine et les lecteurs.</Li>
            </Ul>

            <H3>Ordre de chargement</H3>
            <P>Autorités locales, notices, périodiques (abonnements, états de collection, fascicules bulletinés), exemplaires, lecteurs, prêts en cours, réservations, historique, amendes, autorités dérivées, contrôle. Chaque catégorie se rattache à ce que la précédente a écrit.</P>

            <H3>Dédoublonnage des notices</H3>
            <P>Le moteur essaie les critères actifs dans l'ordre affiché : ISBN, EAN, ISSN, puis titre, auteur et année si vous l'activez. Il ramène un ISBN à dix chiffres à sa forme à treize chiffres et compare sans les tirets. Lorsqu'il rapproche deux notices, la première reste, les exemplaires de la seconde s'y rattachent et les zones listées dans le réglage s'y cumulent. Deux notices au même identifiant mais aux titres trop différents restent séparées et figurent aux <strong>doublons douteux</strong> : le seuil de ressemblance se règle entre 0 et 1.</P>

            <H3>Collisions</H3>
            <P>Un code-barres ou un numéro de carte déjà pris suspend la ligne, sauf si le réglage demande de préfixer d'office. L'onglet <Badge>Collisions</Badge> propose quatre décisions : <strong>Préfixer</strong> (le préfixe de la base précède la valeur), <strong>Attribuer</strong> une nouvelle valeur, <strong>Même compte</strong> (une carte seulement : la seconde inscription rejoint la fiche existante) et <strong>Écarter</strong> la ligne, qui reste au compte rendu. La décision s'applique au passage suivant, et les prêts et les réservations suspendus suivent. Le code d'origine reste lisible dans la note interne de l'exemplaire ou dans la note du lecteur.</P>

            <H3>Lecteurs inscrits sur plusieurs sites</H3>
            <P>La reprise garde les doublons de lecteurs : deux fiches d'une même personne restent deux fiches, sauf décision <strong>Même compte</strong>. Chaque inscription garde son site et son échéance dans la table <Code>usager_inscriptions</Code>, que la fiche du lecteur montre dans l'onglet de l'abonnement. La fusion de comptes, à l'écran <Badge>Administration → Fusion de comptes</Badge>, les réunit plus tard ; une inscription au même site reste sur le compte absorbé et compte au reliquat.</P>

            <H3>Recouvrement</H3>
            <P>Un profil dit, pour un type de document, un lot ou une collection désignée, quelle source interroger (BnF, fichier du fournisseur ou les deux dans l'ordre choisi), avec quelles clés (ISBN, ISSN, EAN), ce que la comparaison doit confirmer (titre, auteur, date) et quelles zones la source remplace. Le moteur pose la question d'un ISBN sous ses deux formes, treize et dix chiffres, car la BnF n'indexe souvent un livre ancien que sous la forme imprimée. Une zone listée que la source ne porte pas reste locale, et les zones non listées restent toujours. Une notice non recouverte reste chargée, et le compte rendu en donne le motif : sans clé, absente, discordance ou source injoignable. Une panne n'entre jamais dans le cache : le rejeu pose de nouveau la question.</P>
            <P>Le moteur garde en cache les réponses de la BnF, y compris « aucune notice » : une reprise à blanc rejouée n'interroge plus la BnF pour une question déjà posée. Le bouton <Badge>Oublier les réponses de la BnF</Badge> vide ce cache. Les notices de fournisseur se chargent à l'onglet <Badge>Autorités et sources</Badge>, en UNIMARC.</P>

            <H3>Blanc-Montmayeur et RAMEAU</H3>
            <P>Les vedettes se repèrent par un marqueur en sous-zone, réglable. Sur une notice recouverte qui reçoit une vedette RAMEAU, la vedette Blanc-Montmayeur disparaît. Elle reste sur les collections exclues : une seule valeur portée par un exemplaire (section, type, code statistique, localisation, terme) ou le type de la notice suffit. Sans vedette RAMEAU de remplacement, le réglage dit si elle reste ou part, et le compte rendu le signale dans les deux cas.</P>

            <H3>Autorités</H3>
            <P>Après le chargement, le moteur dérive les autorités des zones 600 à 608 et 700 à 716, les regroupe par identifiant BnF, puis par forme, et lie chaque zone à son autorité. La zone 606 portant le marqueur de RAMEAU, ou un identifiant BnF, donne une autorité d'origine RAMEAU. Le bouton <Badge>Actualiser</Badge> traite un lot : il lit à la BnF la notice de chaque autorité qui a un identifiant, reprend sa vedette, ses zones et ses renvois et note la date. Une vedette modifiée passe à l'historique de l'autorité. Le réglage <strong>Revérifier à la BnF tous les</strong> fait de même chaque nuit à 3 h 20 sur les autorités dont la vérification a vieilli ; à zéro, rien ne part.</P>

            <H3>Historique, dernier emprunteur et rétention</H3>
            <P>Le moteur applique à la reprise la règle de la purge du produit. Un prêt rendu garde son lecteur si celui-ci a demandé la conservation de son historique, ou tant que le prêt reste dans le délai du paramètre <Code>retention_prets_mois</Code>. Au-delà, le mouvement arrive anonyme : il compte dans l'activité sans rien dire de personne. Le lien du dernier emprunteur d'un exemplaire n'est qu'une identité : il arrive seulement dans ce délai, et ne vit pas plus longtemps qu'un prêt rendu, car la purge nocturne le traite de même. Le connecteur ne le crée pas si l'archive porte une ligne anonymisée de même date ou plus récente pour cet exemplaire : une reprise ne rend jamais nominative une trace déjà anonymisée.</P>

            <H3>Compte rendu</H3>
            <Ul>
              <Li><strong>Volumes</strong> par catégorie : dans le paquet, chargées, déjà présentes, rapprochées, rejetées, hors période, hors rétention.</Li>
              <Li><strong>Contrôle d'exhaustivité</strong> : le moteur relit la base et vérifie chaque lien (notice, exemplaire, fascicule, prêt, réservation, autorité). Il rapproche aussi chaque volume du contenu du paquet et du manifeste. Un écart donne l'état « Écart au contrôle ».</Li>
              <Li><strong>Lignes à examiner</strong> : rejets avec leur motif, notices non recouvertes, doublons, doublons douteux et avertissements, par pages. Le bouton <Badge>Exporter toutes les lignes</Badge> rend un CSV sans limite.</Li>
              <Li><strong>Campagne consolidée</strong> : le dernier compte rendu de chaque base, réunis.</Li>
            </Ul>

            <H3>Colonnes sensibles et champs locaux</H3>
            <P>Une colonne source sans cible n'entre dans le paquet que si le fichier de correspondance du connecteur la nomme. Le manifeste signale toute autre colonne par son nom, jamais par sa valeur, et l'opérateur peut ainsi ajouter une colonne utile, puis refaire le paquet. Une seconde liste refuse les noms qui désignent un secret, même autorisés par erreur. Les champs locaux admis arrivent dans la note interne de l'exemplaire ou la note du lecteur.</P>

            <H3>Clone de test</H3>
            <P>Le clonage vers la préproduction appelle <Code>services/pseudonymisation.py</Code> juste après la restauration. Le module remplace les identités, les coordonnées et les numéros de carte, retire les textes libres et les traces techniques, et garde les liens, l'année de naissance, la commune et la catégorie. La graine n'est écrite nulle part. Il refuse de tourner hors d'une instance déclarée préproduction ou test. Il échoue aussi lorsqu'il rencontre une colonne d'apparence personnelle ni traitée ni déclarée sans objet : le clonage s'arrête alors avant de redémarrer l'API.</P>

            <H3>Œuvres et expressions</H3>
            <P>Le connecteur PMB lit les titres uniformes de la base, leur nature et les liens d'œuvre. Il distingue l'œuvre de ses expressions, le texte original et sa traduction par exemple, et rattache chaque notice à l'œuvre qu'elle matérialise et à l'expression qu'elle en donne. Le paquet porte ces entités dans <Code>oeuvres.csv</Code> et <Code>notices_oeuvres.csv</Code>, et chaque notice reçoit une zone 500 au titre de l'œuvre, avec la langue et la version de l'expression.</P>
            <P>À la reprise, le moteur crée une autorité Titre uniforme par œuvre et par expression, l'expression rattachée à son œuvre avec sa langue, sa forme et sa date, puis relie chaque notice à son œuvre et à son expression. L'œuvre prend la forme « auteur -- titre » que le regroupement par œuvre emploie : au catalogue public, l'original, sa traduction et son édition de poche se rangent sous la même œuvre. Une autorité de même forme déjà présente au catalogue est réemployée, sans doublon, et le vidage à blanc ne la retire pas. Le compte rendu donne les volumes <em>oeuvres</em> et <em>notices_oeuvres</em> ; une expression dont l'œuvre manque au paquet est signalée et reprise isolée. La section « Transition bibliographique : RDA-FR et LRM » du chapitre du catalogage décrit la saisie et l'affichage de ces entités.</P>

            <H3>Type de cote PCDM4</H3>
            <P>La liste des types de cote propose les Principes de classement des documents musicaux. La famille de correspondance <strong>Type de cote</strong> permet de l'attribuer à la reprise, selon le type d'exemplaire ou la section.</P>

            <Note>Les connecteurs ont été éprouvés sur des jeux d'essai fictifs écrits d'après le schéma public de PMB et une correspondance par défaut de Decalog. Le premier export réel d'un établissement servira à vérifier les noms de colonnes et à ajuster les correspondances.</Note>

            <H3>Pour le technicien</H3>
            <Ul>
              <Li>Code : <Code>api/migration/fusion.py</Code> (moteur), <Code>recouvrement.py</Code>, <Code>autorites_lot.py</Code>, <Code>paquet.py</Code>, <Code>reglages.py</Code>, <Code>schema.py</Code> ; routes <Code>/api/migration/reprise/*</Code> dans <Code>routers/reprise_router.py</Code>.</Li>
              <Li>Tables : <Code>reprise_bases</Code>, <Code>reprise_reglages</Code>, <Code>reprise_correspondances</Code>, <Code>reprise_taches</Code>, <Code>reprise_comptes_rendus</Code>, <Code>reprise_anomalies</Code>, <Code>reprise_collisions</Code>, <Code>reprise_cles_notices</Code>, <Code>reprise_cache_sources</Code>, <Code>reprise_notices_fournisseur</Code>, <Code>usager_inscriptions</Code>. La colonne <Code>migration_map.base</Code> dit de quelle base vient chaque ligne.</Li>
              <Li>Le dossier des paquets se règle par la variable <Code>REPRISE_DIR</Code>. Il doit rester hors du dossier servi, et l'utilisateur du conteneur doit pouvoir y écrire.</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'thesaurus', title: 'Thésaurus',
        content: (
          <>
            <H2>Thésaurus</H2>
            <P>Les thésaurus sont des vocabulaires contrôlés hiérarchiques utilisés pour enrichir le catalogage des exemplaires. Chaque thésaurus peut contenir jusqu'à <strong>3 niveaux</strong> de profondeur.</P>
            <H3>Thésaurus par défaut</H3>
            <Ul>
              <Li><strong>Genres</strong> : classification par genre littéraire ou documentaire (ex. Roman &gt; Roman policier, Sciences &gt; Physique)</Li>
              <Li><strong>Public cible</strong> : tranche d'âge ou public visé (ex. Jeunesse &gt; 6-9 ans, Adultes)</Li>
            </Ul>
            <P>D'autres thésaurus peuvent être créés selon les besoins.</P>
            <H3>Administration</H3>
            <P>Aller dans <Badge>Administration &gt; Thésaurus</Badge> ou <Badge>Catalogue &gt; Thésaurus</Badge> dans le menu latéral :</P>
            <Ul>
              <Li>Créer, renommer ou supprimer un thésaurus via les onglets</Li>
              <Li>Ajouter des termes avec le bouton <Badge>+</Badge> à chaque niveau</Li>
              <Li>Modifier un terme en cliquant sur le crayon (édition inline)</Li>
              <Li>Supprimer un terme (cascade sur les sous-termes)</Li>
              <Li>Chaque terme peut avoir un <strong>code</strong> et une <strong>note</strong> optionnels</Li>
            </Ul>
            <H3>Import / Export</H3>
            <Ul>
              <Li><strong>Export CSV</strong> : colonnes : niveau, code, libellé, parent_code, note (séparateur point-virgule)</Li>
              <Li><strong>Export JSON</strong> : arborescence imbriquée avec children</Li>
              <Li><strong>Import</strong> : fichier CSV ou JSON au même format que l'export. Stratégie de fusion : les termes existants (même code ou libellé) sont ignorés, les nouveaux sont ajoutés</Li>
            </Ul>
            <H3>Association aux exemplaires</H3>
            <P>Dans la fiche d'un exemplaire (onglet Exemplaires d'une notice), un lien <strong>+ thésaurus</strong> permet d'associer des termes de thésaurus :</P>
            <Ul>
              <Li>Cliquer sur les termes pour les sélectionner/désélectionner</Li>
              <Li>Les termes assignés s'affichent comme des étiquettes sous l'exemplaire</Li>
              <Li>Un exemplaire peut être associé à des termes de plusieurs thésaurus</Li>
            </Ul>
            <H3>Lien avec la politique documentaire</H3>
            <P>Dans le module <Badge>Acquisitions &gt; Politique documentaire</Badge>, chaque enveloppe budgétaire est ciblée par des <strong>critères</strong> (section, type de document, préfixe de cote, localisation, site) qui déterminent quels exemplaires/commandes lui sont imputés. Un terme de thésaurus peut aussi être associé à titre indicatif, mais le calcul d'exécution s'appuie aujourd'hui sur les critères ci-dessus (le ciblage par thésaurus n'est pas encore pris en compte dans le calcul).</P>
            <H3>API</H3>
            <Ul>
              <Li><Code>GET /api/thesaurus</Code> : lister les thésaurus</Li>
              <Li><Code>GET /api/thesaurus/{'{'} id {'}'}/termes</Code> : arborescence des termes</Li>
              <Li><Code>POST /api/thesaurus/{'{'} id {'}'}/termes</Code> : ajouter un terme</Li>
              <Li><Code>GET /api/exemplaires/{'{'} id {'}'}/thesaurus</Code> : termes d'un exemplaire</Li>
              <Li><Code>POST /api/exemplaires/{'{'} id {'}'}/thesaurus</Code> : associer des termes</Li>
              <Li><Code>GET /api/thesaurus/{'{'} id {'}'}/export?format=csv|json</Code> : exporter</Li>
              <Li><Code>POST /api/thesaurus/{'{'} id {'}'}/import</Code> : importer (multipart)</Li>
              <Li><Code>GET /api/public/thesaurus</Code> : endpoint public (facettes de recherche)</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'paniers-usage', title: 'Paniers de sélection',
        content: (
          <>
            <H2>Paniers de sélection</H2>
            <P>Les paniers permettent de regrouper des notices, exemplaires, usagers ou autorités pour leur appliquer des <strong>actions en masse</strong>.</P>
            <H3>Créer et alimenter un panier</H3>
            <Ul>
              <Li>Via le bouton <Badge>⋮</Badge> sur chaque ligne des listes (notices, usagers, autorités)</Li>
              <Li>Via la barre de sélection flottante (cases à cocher + "Ajouter au panier")</Li>
              <Li>Choisir un panier existant ou créer un nouveau</Li>
            </Ul>
            <H3>Actions en masse directes</H3>
            <P>La barre de sélection flottante propose un bouton jaune <Badge color="amber">Actions</Badge> qui permet d'exécuter des opérations en masse <strong>sans passer par un panier</strong> :</P>
            <Ul>
              <Li><strong>Notices</strong> : changer le statut, changer le type de document, modifier une zone UNIMARC, supprimer</Li>
              <Li><strong>Usagers</strong> : changer le statut, prolonger l'abonnement, suspendre</Li>
              <Li><strong>Exemplaires</strong> : changer le statut, changer la localisation, changer la section, désherber, supprimer</Li>
              <Li><strong>Autorités</strong> : changer le statut</Li>
            </Ul>
            <Tip>Les actions directes sont idéales pour les opérations ponctuelles. Pour les opérations récurrentes ou les impressions d'étiquettes, préférez les paniers.</Tip>
            <H3>Actions via un panier</H3>
            <P>Dans la fiche d'un panier (<Badge>Catalogue → Paniers</Badge>) :</P>
            <Ul>
              <Li><strong>Notices</strong> : changer le statut, changer le type, modifier une zone UNIMARC, supprimer</Li>
              <Li><strong>Usagers</strong> : changer le statut, prolonger l'abonnement, suspendre</Li>
              <Li><strong>Exemplaires</strong> : changer le statut, changer la localisation, désherber</Li>
              <Li><strong>Autorités</strong> : changer le statut, fusionner</Li>
            </Ul>
            <H3>Aperçu avant application & annulation</H3>
            <P>Avant d'exécuter une action en masse, QuadriSIGB affiche un <strong>aperçu</strong> : pour les corrections « scalaires » (changement de statut, site, localisation, section, type de document, prêtable/réservable, fonds flottant), la fenêtre de confirmation liste, élément par élément, la <strong>valeur avant → valeur après</strong> et indique combien d'éléments seront réellement modifiés (les éléments déjà à la bonne valeur sont signalés sans changement).</P>
            <Ul>
              <Li><strong>Aperçu</strong> : calculé sans rien écrire en base ; permet de vérifier le périmètre exact avant d'appliquer.</Li>
              <Li><strong>Annulation</strong> : après application d'une correction scalaire, un bouton <em>Annuler</em> restaure l'état antérieur (l'état avant action est journalisé dans <Code>batch_operations</Code>). L'historique des opérations est consultable via <Code>GET /api/paniers/batch-operations</Code>, et chaque opération annulable via <Code>POST /api/paniers/batch-operations/&#123;id&#125;/undo</Code>.</Li>
            </Ul>
            <Note>L'aperçu et l'annulation couvrent les corrections scalaires. Les actions <strong>destructives ou structurelles</strong> (suppression, désherbage, fusion d'autorités, modification de zone UNIMARC) affichent une confirmation mais ne sont <strong>pas annulables</strong> (signalé dans la fenêtre d'aperçu).</Note>
            <H3>Rapport de fin de traitement</H3>
            <P>Chaque correction en masse renvoie un <strong>rapport de fin</strong> : action, type d'entité, <strong>nombre total</strong> d'éléments traités, <strong>nombre modifié</strong> et nombre non modifié. Ce rapport s'affiche à l'issue de l'opération.</P>
            <H3>Exécution différée (gros volumes)</H3>
            <P>Une correction scalaire peut être <strong>planifiée</strong> à une date et une heure données (<Code>POST /api/paniers/&#123;id&#125;/actions/planifier</Code>), pour traiter les gros volumes hors heures de service. Les tâches planifiées sont exécutées automatiquement par l'ordonnanceur et consultables (avec leur rapport) via <Code>GET /api/paniers/batch-jobs</Code> ; une tâche en attente est annulable.</P>

            <H3>Import par fichier .txt</H3>
            <P>Dans la fiche d'un panier d'exemplaires ou de notices, la section <strong>Importer</strong> permet de peupler le panier rapidement :</P>
            <Ul>
              <Li><strong>Upload .txt</strong> : un fichier texte avec un code-barres par ligne (généré par une douchette portable ou un export)</Li>
              <Li><strong>Coller des codes-barres</strong> : textarea pour coller directement une liste de codes-barres</Li>
            </Ul>
            <P>Les codes-barres sont résolus automatiquement en exemplaires (ou notices). Le système indique combien d'items ont été ajoutés, combien étaient déjà présents, et liste les codes-barres non trouvés.</P>

            <H3>Pointage</H3>
            <P>Le pointage permet de vérifier physiquement les exemplaires d'un panier : par exemple pour contrôler une navette BDP, un récolement partiel, ou une expédition.</P>
            <Ul>
              <Li><strong>Scan individuel</strong> : scanner un code-barres dans le champ de pointage. Retour visuel immédiat : vert si pointé, rouge si absent du panier</Li>
              <Li><strong>Lot .txt</strong> : importer un fichier de codes-barres pour pointer en masse</Li>
              <Li><strong>Barre de progression</strong> : X/Y pointes (Z%)</Li>
              <Li><strong>Export manquants</strong> : télécharger en CSV la liste des items non pointés</Li>
              <Li><strong>RAZ</strong> : réinitialiser le pointage pour recommencer</Li>
            </Ul>
            <P>Dans le tableau, les items pointés apparaissent avec un symbole vert. Un tri "non-pointés en premier" permet de voir rapidement ce qui manque.</P>

            <H3>Paniers sur le site public (carrousels)</H3>
            <P>Un panier de <strong>notices</strong> peut être affiché comme carrousel sur le site public.</P>
            <Ul>
              <Li>Dans la liste des paniers, cliquer sur l'icône <strong>globe</strong> à droite d'un panier de notices</Li>
              <Li>Saisir un titre public (ex : "Nos coups de cœur", "Nouveautés de mars")</Li>
              <Li>Dans <Badge>Administration → Pages & menu</Badge>, ouvrir une page, ajouter un bloc, choisir le type <strong>Carrousel</strong> et sélectionner le panier</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'recolement-usage', title: 'Récolement des collections',
        content: (
          <>
            <H2>Récolement</H2>
            <P>Le récolement est l'opération d'inventaire physique des collections : on compare les exemplaires présents sur les rayons aux données du système pour détecter les manquants, les mal rangés et les anomalies.</P>
            <P>Accessible via <Badge>Catalogue → Récolement</Badge>. Le processus se déroule en trois étapes.</P>

            <H3>Étape 1 : Définir le périmètre</H3>
            <P>Avant de commencer, filtrez la liste de rayon pour limiter le périmètre du récolement :</P>
            <Ul>
              <Li><strong>Section</strong> et <strong>Localisation</strong> : pour cibler un rayon précis</Li>
              <Li><strong>Cote de / à</strong> : plage de cotes (comparaison alphabétique)</Li>
              <Li><strong>Statuts à inclure</strong> : par défaut "Disponible" ; on peut inclure les perdus, en traitement, etc.</Li>
              <Li><strong>Ignorer les exemplaires vus après le…</strong> : pour exclure les documents déjà contrôlés récemment</Li>
              <Li><strong>Date du récolement</strong> : inscrite sur chaque exemplaire trouvé (champ "Vu le")</Li>
              <Li><strong>Ne pas inclure les prêts en cours</strong> : coché par défaut ; les documents sortis ne sont pas attendus sur le rayon</Li>
            </Ul>
            <P>Cliquez sur <Badge>Générer la liste de rayon</Badge> pour passer à l'étape suivante.</P>

            <H3>Étape 2 : Scanner les exemplaires</H3>
            <P>Trois modes de saisie disponibles, combinables :</P>
            <Ul>
              <Li><strong>Douchette connectée</strong> : scanner dans le champ de saisie rapide, valider avec Entrée</Li>
              <Li><strong>Import fichier</strong> : upload d'un fichier .txt (un code-barres par ligne) généré par une douchette portable</Li>
              <Li><strong>Saisie manuelle multiple</strong> : coller une liste de codes-barres séparés par des retours à la ligne ou des virgules</Li>
            </Ul>
            <Note>Il n'y a pas de limite de taille sur le fichier importé, mais pour de très grands fonds il est conseillé de travailler section par section.</Note>

            <H3>Étape 3 : Rapport</H3>
            <P>Cliquez sur <Badge>Produire le rapport</Badge>. Le système compare les codes scannés à la liste de rayon et produit quatre catégories :</P>
            <Ul>
              <Li><strong>Trouvés</strong> : présents dans la liste de rayon et scannés : la date du récolement est automatiquement inscrite sur ces exemplaires</Li>
              <Li><strong>Manquants</strong> : attendus sur le rayon mais non scannés (à vérifier physiquement)</Li>
              <Li><strong>Inattendus</strong> : scannés mais hors périmètre (mauvaise localisation, statut exclu…)</Li>
              <Li><strong>Inconnus</strong> : code-barres non présent en base (étiquette illisible, document non catalogué…)</Li>
            </Ul>
            <P>Le rapport est consultable par onglet dans l'interface. Utilisez <Badge>Exporter CSV</Badge> pour récupérer l'ensemble des résultats dans un tableur.</P>

            <H3>Champ "Vu le"</H3>
            <P>Chaque exemplaire trouvé lors du récolement reçoit la date du récolement dans son champ <strong>Vu le</strong> (<code>date_dernier_vu</code>). Ce champ permet ensuite de filtrer les exemplaires non vus depuis une date donnée lors du prochain récolement.</P>
          </>
        ),
      },
    ],
  },
  {
    id: 'paniers', title: 'Paniers',
    sections: [{
      id: 'paniers-usage', title: 'Paniers de sélection',
      content: (
        <>
          <H2>Paniers de sélection</H2>
          <P>Les paniers permettent de regrouper des notices, exemplaires, usagers ou autorités pour leur appliquer des <strong>actions en masse</strong>.</P>
          <H3>Créer et alimenter un panier</H3>
          <Ul>
            <Li>Via le bouton <Badge>⋮</Badge> sur chaque ligne des listes (notices, exemplaires, usagers, autorités)</Li>
            <Li>Via la barre de sélection flottante (cases à cocher + "Ajouter au panier")</Li>
            <Li>Choisir un panier existant ou créer un nouveau</Li>
          </Ul>
          <H3>Actions en masse directes (sans panier)</H3>
          <P>La barre de sélection propose un bouton jaune <Badge color="amber">Actions</Badge> pour exécuter immédiatement :</P>
          <Ul>
            <Li><strong>Notices</strong> : changer le statut, changer le type, modifier une zone UNIMARC, supprimer</Li>
            <Li><strong>Usagers</strong> : changer le statut, prolonger l'abonnement, suspendre</Li>
            <Li><strong>Exemplaires</strong> : changer le statut, localisation, section, désherber, supprimer</Li>
            <Li><strong>Autorités</strong> : changer le statut</Li>
          </Ul>
          <H3>Actions via un panier</H3>
          <P>Dans la fiche d'un panier (<Badge>Catalogue → Paniers</Badge>) :</P>
          <Ul>
            <Li><strong>Notices</strong> : changer le statut, changer le type, modifier une zone UNIMARC, supprimer</Li>
            <Li><strong>Usagers</strong> : changer le statut, prolonger l'abonnement, suspendre</Li>
            <Li><strong>Exemplaires</strong> : changer le statut, changer la localisation, changer la section, changer le type de document, désherber, supprimer</Li>
            <Li><strong>Autorités</strong> : changer le statut, fusionner</Li>
          </Ul>
          <Note>Chaque action en masse affiche une confirmation avant exécution. La suppression d'exemplaires est refusée si des exemplaires sont actuellement en prêt.</Note>
          <H3>Étiquettes et codes-barres</H3>
          <P>Pour les paniers d'<strong>exemplaires</strong>, la sidebar affiche des boutons d'impression de planches PDF :</P>
          <Ul>
            <Li><strong>Codes-barres + cotes</strong> : format standard (3 colonnes × 13 lignes, Code128)</Li>
            <Li><strong>Codes-barres seuls</strong> : idem sans la cote</Li>
            <Li><strong>Étiquettes de dos</strong> : format réduit (4 colonnes × 27 lignes, cote seule en gros)</Li>
          </Ul>
          <P>Les PDF sont générés côté serveur et s'ouvrent dans un nouvel onglet, prêts à imprimer.</P>
          <H3>Éditeur de cotes</H3>
          <P>Pour les paniers d'exemplaires, le bouton <Badge>Éditer les cotes</Badge> ouvre une page dédiée permettant de :</P>
          <Ul>
            <Li>Voir et modifier les cotes de tous les exemplaires du panier dans un tableau éditable</Li>
            <Li>Enregistrer les modifications</Li>
            <Li>Imprimer les étiquettes de dos directement</Li>
          </Ul>
          <H3>Paniers sur le site public (carrousels)</H3>
          <P>Un panier de <strong>notices</strong> peut être affiché comme carrousel sur le site public.</P>
          <Ul>
            <Li>Dans la liste des paniers, cliquer sur l'icône <strong>globe</strong> à droite d'un panier de notices</Li>
            <Li>Saisir un titre public (ex : "Nos coups de cœur", "Nouveautés de mars")</Li>
            <Li>Dans <Badge>Administration → Pages & menu</Badge>, ouvrir une page, ajouter un bloc, choisir le type <strong>Carrousel</strong> et sélectionner le panier</Li>
          </Ul>
        </>
      ),
    },
    {
      id: 'paniers-combinaison', title: 'Combiner deux paniers',
      content: (
        <>
          <H2>Combiner deux paniers par ET, OU et SAUF</H2>
          <P>Un panier rassemble une sélection d'objets de même nature : notices, exemplaires, autorités ou comptes de lecteurs. La combinaison prend deux paniers déjà constitués et en produit un troisième, selon l'un des trois opérateurs ensemblistes. Les deux paniers d'origine ne sont jamais modifiés : ils restent disponibles pour une autre combinaison, avec un autre opérateur ou avec un autre voisin.</P>

          <H3>Chemin d'activation</H3>
          <P>Aucun réglage préalable : la fonction est ouverte à tout agent qui a accès aux paniers. Ouvrir <Badge>Catalogue → Paniers</Badge>, puis le bloc <strong>Combiner deux paniers</strong> situé sous la grille des quatre natures. Choisir le premier panier, l'opérateur, le second panier, éventuellement un nom, puis <strong>Créer le panier</strong>. Le panier produit apparaît aussitôt dans la colonne de sa nature et s'ouvre depuis le message de confirmation.</P>

          <H3>Ce que fait chaque opérateur</H3>
          <Ul>
            <Li><strong>ET</strong> : le panier produit ne garde que les éléments présents dans les deux paniers. C'est l'opérateur du croisement de critères : le panier des exemplaires de la salle de lecture combiné par ET avec celui des documents empruntés moins de deux fois en cinq ans donne les candidats au désherbage de cette seule salle.</Li>
            <Li><strong>OU</strong> : le panier produit réunit les deux, sans doublon. C'est l'opérateur du rassemblement : trois services constituent chacun leur liste de propositions, un panier unique les rassemble pour la commission d'acquisition.</Li>
            <Li><strong>SAUF</strong> : le panier produit garde ce que porte le premier panier et que le second ne porte pas. C'est l'opérateur du reste à faire : l'inventaire complet d'un magasin combiné par SAUF avec la liste des exemplaires déjà pointés donne exactement ce qu'il reste à chercher sur les rayons.</Li>
          </Ul>

          <H3>Le décompte s'affiche avant que rien ne soit créé</H3>
          <P>Dès que les deux paniers et l'opérateur sont choisis, le nombre d'éléments du résultat s'affiche à côté du bouton de création. Ce décompte est calculé par le serveur sans écrire une seule ligne : il permet de vérifier que l'opérateur retenu est bien celui qu'on croit avant de créer un panier. Un ET qui rend zéro élément, un SAUF qui rend le panier de départ tout entier, se voient à ce moment-là plutôt qu'après coup.</P>

          <H3>Deux paniers de natures différentes ne se combinent pas</H3>
          <P>Le second panier n'est proposé que parmi ceux qui portent la même nature d'objet que le premier. La règle n'est pas une commodité d'affichage : un panier mélangeant des identifiants de notices et des identifiants de comptes de lecteurs ne désignerait plus rien, et les actions en masse s'appliqueraient à des objets pris au hasard. Le serveur applique la même vérification et refuse la demande avec un message explicite si elle lui parvient autrement.</P>

          <H3>Le volume n'est pas plafonné</H3>
          <P>La combinaison est calculée par une requête ensembliste et le panier produit est rempli dans la foulée, sans que les listes remontent en mémoire. Combiner deux inventaires complets coûte donc le même travail que combiner deux petites sélections. Le panier produit hérite de la clé d'unicité des paniers : un élément ne peut y figurer qu'une fois, même si les deux paniers d'origine le portaient tous les deux.</P>

          <H3>Ce qu'on peut faire du panier produit</H3>
          <P>Le panier issu d'une combinaison est un panier ordinaire. Il accepte toutes les actions en masse de sa nature, l'aperçu avant application, l'annulation des corrections scalaires, l'exécution différée, le pointage, l'impression d'étiquettes et l'export. Un panier de notices issu d'une combinaison peut être publié en carrousel sur le catalogue public comme n'importe quel autre. Il peut lui-même servir d'entrée à une nouvelle combinaison, ce qui permet d'enchaîner les opérateurs pour construire une sélection en plusieurs étapes.</P>

          <H3>Interface applicative</H3>
          <P><Code>POST /api/paniers/combiner</Code> avec <Code>panier_a_id</Code>, <Code>panier_b_id</Code>, <Code>operateur</Code> parmi <Code>et</Code>, <Code>ou</Code> et <Code>sauf</Code>, et facultativement <Code>nom</Code>. Le paramètre <Code>dry_run</Code> à vrai renvoie le décompte sans rien créer. Les deux paniers doivent appartenir au compte connecté : un panier d'un autre agent répond introuvable plutôt que refusé.</P>

          <Tip>Sans nom fourni, le panier produit reprend les deux noms d'origine séparés par l'opérateur, par exemple « Magasin B ET Faible rotation ». On retrouve ainsi d'où il vient plusieurs semaines après.</Tip>
        </>
      ),
    }],
  },
  {
    id: 'recolement', title: 'Récolement',
    sections: [{
      id: 'recolement-usage', title: 'Récolement des collections',
      content: (
        <>
          <H2>Récolement</H2>
          <P>Le récolement est l'opération d'inventaire physique des collections : on compare les exemplaires présents sur les rayons aux données du système pour détecter les manquants, les mal rangés et les anomalies.</P>
          <P>Accessible via <Badge>Catalogue → Récolement</Badge>. Le processus se déroule en trois étapes.</P>

          <H3>Étape 1 : Définir le périmètre</H3>
          <P>Avant de commencer, filtrez la liste de rayon pour limiter le périmètre du récolement :</P>
          <Ul>
            <Li><strong>Section</strong> et <strong>Localisation</strong> : pour cibler un rayon précis</Li>
            <Li><strong>Cote de / à</strong> : plage de cotes (comparaison alphabétique)</Li>
            <Li><strong>Statuts à inclure</strong> : par défaut "Disponible" ; on peut inclure les perdus, en traitement, etc.</Li>
            <Li><strong>Ignorer les exemplaires vus après le…</strong> : pour exclure les documents déjà contrôlés récemment</Li>
            <Li><strong>Date du récolement</strong> : inscrite sur chaque exemplaire trouvé (champ "Vu le")</Li>
            <Li><strong>Ne pas inclure les prêts en cours</strong> : coché par défaut ; les documents sortis ne sont pas attendus sur le rayon</Li>
          </Ul>
          <P>Cliquez sur <Badge>Générer la liste de rayon</Badge> pour passer à l'étape suivante.</P>

          <H3>Étape 2 : Scanner les exemplaires</H3>
          <P>Trois modes de saisie disponibles, combinables :</P>
          <Ul>
            <Li><strong>Douchette connectée</strong> : scanner dans le champ de saisie rapide, valider avec Entrée</Li>
            <Li><strong>Import fichier</strong> : upload d'un fichier .txt (un code-barres par ligne) généré par une douchette portable</Li>
            <Li><strong>Saisie manuelle multiple</strong> : coller une liste de codes-barres séparés par des retours à la ligne ou des virgules</Li>
          </Ul>
          <Note>Il n'y a pas de limite de taille sur le fichier importé, mais pour de très grands fonds il est conseillé de travailler section par section.</Note>

          <H3>Étape 3 : Rapport</H3>
          <P>Cliquez sur <Badge>Produire le rapport</Badge>. Le système compare les codes scannés à la liste de rayon et produit quatre catégories :</P>
          <Ul>
            <Li><strong>Trouvés</strong> : présents dans la liste de rayon et scannés : la date du récolement est automatiquement inscrite sur ces exemplaires</Li>
            <Li><strong>Manquants</strong> : attendus sur le rayon mais non scannés (à vérifier physiquement)</Li>
            <Li><strong>Inattendus</strong> : scannés mais hors périmètre (mauvaise localisation, statut exclu…)</Li>
            <Li><strong>Inconnus</strong> : code-barres non présent en base (étiquette illisible, document non catalogué…)</Li>
          </Ul>
          <P>Le rapport est consultable par onglet dans l'interface. Utilisez <Badge>Exporter CSV</Badge> pour récupérer l'ensemble des résultats dans un tableur.</P>

          <H3>Champ "Vu le"</H3>
          <P>Chaque exemplaire trouvé lors du récolement reçoit la date du récolement dans son champ <strong>Vu le</strong> (<code>date_dernier_vu</code>). Ce champ permet ensuite de filtrer les exemplaires non vus depuis une date donnée lors du prochain récolement.</P>
        </>
      ),
    }],
  },
  {
    id: 'recherche', title: 'Recherche',
    sections: [{
      id: 'recherche-facettes', title: 'Recherche & facettes',
      content: (
        <>
          <H2>Recherche avec facettes</H2>
          <P>Le moteur de recherche utilise <strong>Meilisearch</strong> pour une recherche full-text rapide avec tolérance aux fautes de frappe.</P>
          <H3>Utilisation</H3>
          <Ul>
            <Li>Saisir un ou plusieurs termes dans la barre de recherche (debounce 300ms)</Li>
            <Li>Affiner avec les facettes dans le panneau gauche (auteur, sujet, lieu, langue…)</Li>
            <Li>Les filtres actifs apparaissent en chips supprimables</Li>
            <Li>Filtrer par type de document avec le sélecteur en haut</Li>
          </Ul>
          <H3>Configurer les facettes</H3>
          <P>Dans <Badge>Administration → Facettes recherche</Badge> : activer/désactiver chaque facette, réordonner. Après modification, cliquer sur <Badge>Réindexer tout</Badge> pour synchroniser Meilisearch.</P>
          <H3>Facettes disponibles</H3>
          <Ul>
            <Li>Auteur (700 $a), Sujet (606 $a), Lieu (607 $a)</Li>
            <Li>Langue (101 $a), Pays (102 $a), Date (210 $d)</Li>
            <Li>Éditeur (210 $c), Collection (225 $a)</Li>
          </Ul>
          <Note>La facette <strong>Auteur</strong> est calculée sur la forme retenue de l'autorité liée (si existante), garantissant l'uniformisation des entrées.</Note>
            <H3>Nettoyage des facettes</H3>
            <Ul>
              <Li><strong>Pays</strong> : les codes ISO (FR, US, DE) sont automatiquement convertis en noms français (France, États-Unis, Allemagne)</Li>
              <Li><strong>Date de publication</strong> : les mentions UNIMARC (DL 2007, impr. 1977, cop. 2015) sont nettoyées en année 4 chiffres</Li>
            </Ul>
            <H3>Tri des résultats</H3>
            <P>Sélecteur de tri à droite du compteur de résultats : pertinence (défaut Meilisearch), date récente/ancienne, titre A→Z/Z→A, auteur A→Z.</P>
            <H3>Images IIIF</H3>
            <Code block>{`GET    /api/notices/{id}/images           # lister les images (inclut contrat)
POST   /api/notices/{id}/images           # upload image (multipart)
PUT    /api/notices/{id}/images/{imgId}   # modifier légende/ordre
DELETE /api/notices/{id}/images/{imgId}   # supprimer
POST   /api/notices/{id}/images/batch     # import ZIP (une notice)
POST   /api/images/batch-multi            # import ZIP multi-notices
GET    /api/iiif/{imgId}/info.json        # IIIF Image Info
GET    /api/iiif/{imgId}/{region}/{size}/{rotation}/{quality}.{fmt}[?watermark=0|1]
GET    /api/iiif/{noticeId}/manifest.json # IIIF Présentation manifest`}</Code>

            <H3>Contrats images</H3>
            <Code block>{`GET    /api/images/{imgId}/contrat                  # contrat d'une image
PUT    /api/images/{imgId}/contrat                  # créer/modifier contrat
DELETE /api/images/{imgId}/contrat                  # supprimer contrat
GET    /api/notices/{id}/contrats-images             # contrats de la notice
POST   /api/notices/{id}/contrats-images/batch       # appliquer en lot
GET    /api/public/images/{imgId}/licence            # info licence (public)`}</Code>

          <H3>Couvertures</H3>
            <P>Les couvertures sont recherchées dans l'ordre : image locale uploadée → Electre (si abonnement configuré) → Open Library → Google Books. Les résultats sont mis en cache 24h. Les paramètres <Code>electre_url</Code> et <Code>electre_key</Code> permettent de brancher un abonnement Electre.</P>

          <H3>Synonymes de recherche</H3>
            <P>Via <Badge>Administration → Synonymes recherche</Badge> (module catalogage), on définit des <strong>groupes de termes équivalents</strong> (ex. « BU, bibliothèque universitaire » ou « roman, fiction »). Une recherche sur l'un des termes ramène alors aussi les documents contenant les autres. Les synonymes sont poussés dans le moteur Meilisearch (relation symétrique : chaque terme du groupe est synonyme des autres) et appliqués immédiatement à chaque modification.</P>

          <H3>Historique des recherches</H3>
            <P>Chaque recherche aboutie est <strong>mémorisée automatiquement</strong> pour l'utilisateur. L'icône horloge dans la barre de recherche ouvre la liste des <strong>recherches récentes</strong> (dédoublonnées, avec le nombre de résultats) : un clic relance la recherche. La liste se vide d'un clic sur <em>Effacer</em>. C'est distinct des <strong>recherches enregistrées</strong> (nommées et persistantes). Endpoints : <Code>GET/POST/DELETE /api/historique-recherches</Code>.</P>

          <H3>Invitation à reformuler</H3>
            <P>Au-delà d'un <strong>volume de résultats élevé</strong>, l'interface affiche un bandeau invitant à préciser la recherche (ajout de critères, facettes, type de document). Le seuil est paramétrable (<Code>recherche_seuil_reformulation</Code>, 500 par défaut) et le comportement vaut aussi au catalogue public. La réponse de recherche expose <Code>seuil_reformulation</Code> et <Code>invite_reformulation</Code>.</P>

          <H3>Envoi de notices par courriel</H3>
            <P>Depuis la barre de sélection des résultats (cases à cocher), le bouton <Badge>Envoyer par courriel</Badge> adresse les notices sélectionnées (titre, auteur, ISBD, lien) à une adresse, avec message libre facultatif. Endpoints : <Code>POST /api/notices/{'{'}id{'}'}/envoyer-mail</Code> (une notice) et <Code>POST /api/notices/envoyer-mail</Code> (liste). L'expédition utilise le SMTP configuré au déploiement.</P>
        </>
      ),
    }, {
      id: 'recherche-exemplaire', title: 'Recherche exemplaire',
      content: (
        <>
          <H2>Recherche exemplaire directe</H2>
          <P>Accessible via <Badge>Catalogue → Exemplaires</Badge>. Permet de retrouver un exemplaire sans passer par la notice.</P>
          <H3>Critères de recherche</H3>
          <Ul>
            <Li><strong>Code-barres</strong> : recherche exacte ou partielle (utile au scan RFID)</Li>
            <Li><strong>Cote</strong> : recherche partielle</Li>
            <Li><strong>Section / Localisation</strong> : texte libre</Li>
            <Li><strong>Statut</strong> : filtre par état (disponible, prêtée, désherbée…)</Li>
          </Ul>
          <P>Les résultats affichent le titre de la notice associée avec un lien direct vers la fiche. Chaque ligne dispose d'une <strong>case à cocher</strong> pour sélectionner des exemplaires et les ajouter à un panier via la barre flottante, ainsi qu'un <strong>menu ⋮</strong> pour un ajout individuel.</P>
        </>
      ),
    }, {
      id: 'recherche-avancee', title: 'Recherche avancée UNIMARC',
      content: (
        <>
          <H2>Recherche avancée UNIMARC</H2>
          <P>Accessible via <Badge>Catalogue → Recherche avancée</Badge>. Permet de combiner des critères sur les zones et sous-zones UNIMARC avec des filtres sur les exemplaires.</P>

          <H3>Deux modes de saisie</H3>
          <Ul>
            <Li><strong>Mode syntaxe</strong> : saisie directe d'une requête textuelle dans la barre (ex: <Code>700a=Godard ET type_doc=DVD</Code>)</Li>
            <Li><strong>Mode formulaire</strong> : ajout visuel de critères avec sélection de zone/sous-zone, opérateur (contient, exact, commence par) et valeur</Li>
          </Ul>

          <H3>Syntaxe de recherche</H3>
          <Ul>
            <Li><Code>700a=Godard</Code> : zone 700, sous-zone $a contient "Godard" (auteur principal)</Li>
            <Li><Code>200a=souffle</Code> : zone 200, sous-zone $a contient "souffle" (titre)</Li>
            <Li><Code>606a=cinema</Code> : sujet contient "cinema"</Li>
            <Li><Code>010a=978...</Code> : recherche par ISBN</Li>
            <Li><Code>type_doc=DVD</Code> : filtre sur le type de document des exemplaires</Li>
            <Li><Code>statut=disponible</Code> : filtre sur le statut des exemplaires</Li>
            <Li><Code>flottant=oui</Code> : exemplaires flottants uniquement</Li>
          </Ul>

          <H3>Raccourcis</H3>
          <Ul>
            <Li><Code>titre=...</Code> équivaut à <Code>200a=...</Code></Li>
            <Li><Code>auteur=...</Code> interroge 700$a, 701$a et 702$a ensemble : la notice répond dès que l'une des trois zones porte le nom, qu'il désigne l'auteur principal, un coauteur ou un contributeur secondaire</Li>
            <Li><Code>sujet=...</Code> équivaut à <Code>606a=...</Code></Li>
            <Li><Code>isbn=...</Code> équivaut à <Code>010a=...</Code></Li>
            <Li><Code>editeur=...</Code> équivaut à <Code>210c=...</Code></Li>
          </Ul>

          <H3>Opérateurs booléens</H3>
          <P><Code>ET</Code> / <Code>AND</Code> : tous les critères doivent correspondre. <Code>OU</Code> / <Code>OR</Code> : au moins un critère doit correspondre. <Code>SAUF</Code> / <Code>NOT</Code> : le critère qui suit écarte du résultat. Les trois opérateurs valent aussi bien sur une zone de notice que sur une donnée d'exemplaire : <Code>sujet=cinema SAUF type_doc=periodique</Code> et <Code>700a=Godard ET type_doc=DVD SAUF statut=perdue</Code> obéissent à la même règle.</P>

          <H3>Ce que SAUF écarte au juste</H3>
          <P>Sur une zone de notice, l'exclusion écarte la notice entière : <Code>sujet=cinema SAUF 700a=Godard</Code> retire du résultat tous les titres dont la zone 700$a porte ce nom.</P>
          <P>Sur une donnée d'exemplaire, l'exclusion vise l'exemplaire et non le titre. Une notice qui porte trois exemplaires dont un seul est désherbé reste au résultat de <Code>sujet=sociologie SAUF statut=desherbee</Code>, puisque deux exemplaires restent en rayon ; sa ligne n'affiche alors que ces deux-là. La notice ne disparaît que si l'exclusion emporte tous ses exemplaires. Une notice sans exemplaire reste elle aussi : elle ne porte pas la valeur écartée.</P>
          <P>La requête accepte plusieurs exclusions à la suite : <Code>SAUF statut=desherbee SAUF statut=perdue</Code> retire les deux familles d'exemplaires d'un coup.</P>

          <H3>Troncature et comparaisons sur les données d'exemplaire</H3>
          <P>L'astérisque et les comparaisons ordonnées valent sur l'exemplaire comme sur la notice : <Code>cote=840*</Code>, <Code>code_barres=EX0012*</Code>, <Code>date_acquisition&gt;=2024-01-01</Code>, <Code>prix&lt;=15</Code>. Deux critères d'exemplaire combinés par <Code>ET</Code> portent sur un même exemplaire : <Code>type_doc=DVD ET statut=disponible</Code> cherche un DVD disponible, non une notice qui possède un DVD d'un côté et un exemplaire disponible de l'autre. Combinés par <Code>OU</Code>, ils réunissent les deux ensembles.</P>
          <P>Les filtres de la colonne de gauche ne sont pas des critères : ils restreignent le résultat, et la requête les cumule toujours par ET, même quand elle combine ses critères par OU.</P>

          <H3>Rebond notice → exemplaires</H3>
          <P>Chaque résultat affiche le nombre d'exemplaires. Cliquez sur <strong>Voir les exemplaires</strong> pour déplier la liste complète. Les exemplaires individuels disposent de cases à cocher pour les sélectionner et les ajouter à un panier ou exécuter des actions en masse (changement de statut, fonds flottant, etc.).</P>

          <H3>API</H3>
          <Pre>{`GET  /api/search/advanced?q=700a%3DGodard%20ET%20type_doc%3DDVD&limit=50&offset=0
POST /api/search/advanced
     Body: { "criteria": [...], "logic": "ET", "exemplaire_filters": {...} }`}</Pre>

          <H3>Réservoirs externes standardisés (BnF, SUDOC, CCFr)</H3>
          <P>La recherche et la dérivation peuvent être étendues à des <strong>catalogues externes</strong> via leurs accès standardisés. Dans <Badge>Administration → Sources Z39.50 / SRU</Badge>, le menu <strong>Réservoir standard…</strong> ajoute en un clic une source pré-configurée :</P>
          <Ul>
            <Li><strong>BnF</strong> : accès <strong>SRU public</strong> (<Code>catalogue.bnf.fr/api/SRU</Code>, UNIMARC/MarcXchange), opérationnel sans inscription.</Li>
            <Li><strong>SUDOC (Abes)</strong> : accès <strong>SRU</strong> ; indices CQL ajustables selon la configuration retenue.</Li>
            <Li><strong>CCFr : Catalogue collectif de France</strong> : accès <strong>Z39.50</strong> standardisé. L'hôte, le port et les identifiants se confirment au raccordement (inscription CCFr).</Li>
          </Ul>
          <P>La dérivation fonctionne aussi bien en <strong>SRU</strong> (HTTP/XML) qu'en <strong>Z39.50</strong> binaire : le client Z39.50 s'appuie sur le toolkit <strong>YAZ</strong> (Index Data), la référence du domaine. Pour chaque source on choisit le protocole, l'hôte, le port, la base et la syntaxe (UNIMARC par défaut).</P>
          <P>Une fois la source ajoutée, la recherche et l'import de notices passent par <Code>POST /api/admin/catalog-sources/search</Code> puis <Code>/derive</Code>. Presets exposés par <Code>GET /api/admin/catalog-sources/presets</Code>.</P>
          <P><strong>Exposition réciproque (serveur Z39.50).</strong> En miroir du serveur SRU 1.2, QuadriSIGB peut exposer son catalogue en <strong>serveur Z39.50</strong> pour interrogation par des tiers (CCFr, autres établissements, outils de dérivation). C'est un composant optionnel isolé (conteneur dédié, lecture seule, activé à la demande) : il n'affecte pas le fonctionnement du SIGB.</P>
          <P><strong>Recherche fédérée publique.</strong> Les sources cochées « fédérée publique » sont interrogées en parallèle depuis le catalogue du portail : quand une recherche donne peu de résultats locaux, l'usager voit aussi les notices des bibliothèques partenaires (BnF, CCFr…), en lecture seule. Activable par le paramètre <Code>recherche_federee_active</Code> ; résultats mis en cache, interrogation bornée en temps.</P>
        </>
      ),
    }],
  },
  {
    id: 'usagers', title: 'Usagers',
    sections: [
      {
        id: 'inscription', title: 'Inscription',
        content: (
          <>
            <H2>Inscription des usagers</H2>
            <P>Le fichier des usagers gère les inscrits de la bibliothèque. Deux types : <strong>individuel</strong> (personne physique) et <strong>collectivité</strong> (organisme, école…).</P>
            <H3>Créer un usager</H3>
            <Ul>
              <Li>Cliquer sur <Badge>Nouvel usager</Badge> depuis la liste</Li>
              <Li>Choisir le type : individuel ou collectivité</Li>
              <Li>Le <strong>numéro d'usager</strong> peut être saisi manuellement ou généré automatiquement (incrémental, format 000001)</Li>
              <Li>L'adresse bénéficie de <strong>propositions normalisées</strong> : le code postal et la commune se remplissent tout seuls dès qu'une proposition est retenue. Si l'adresse n'est pas trouvée, la saisie reste libre. La recherche est faite par le serveur de la bibliothèque, jamais par le poste de l'agent ; elle se coupe et se redirige vers un autre service depuis <em>Personnalisation</em>, section <em>Cartes et adresses</em>.</Li>
            </Ul>
            <H3>Champs propres au réseau</H3>
            <P>En complément de l'état civil, la fiche porte des <strong>champs réseau</strong> exploitables pour les statistiques et le filtrage :</P>
            <Ul>
              <Li><strong>Individuels</strong> : <strong>sexe</strong>, <strong>catégorie socioprofessionnelle</strong>, <strong>code quartier</strong> (découpage local / inscrits extérieurs).</Li>
              <Li><strong>Collectivités</strong> : <strong>établissement</strong> (école, organisme) et <strong>classe / niveau</strong>.</Li>
              <Li><strong>Tranche d'âge automatique</strong> : calculée à la volée depuis la date de naissance, donc toujours à jour (pas de recalcul à lancer). Les <strong>bornes sont paramétrables</strong> via <Code>usager_tranches_age</Code> (âges de bascule séparés par des virgules, par défaut <Code>3,6,11,15,18,26,45,65</Code>). Exposée par le champ <Code>tranche_age</Code> de la fiche.</Li>
            </Ul>
            <H3>Abonnement</H3>
            <Ul>
              <Li>Sélectionner un type d'abonnement dans l'onglet <Badge>Abonnement</Badge></Li>
              <Li>La <strong>date d'expiration se calcule automatiquement</strong> : inscription + durée de l'abonnement (ou + 1 an si aucun abonnement)</Li>
              <Li>La date d'expiration peut être saisie manuellement pour la forcer</Li>
            </Ul>
            <H3>Famille</H3>
            <P>Un usager peut être rattaché à un <strong>compte maître</strong> (parent, tuteur) via l'onglet Famille. Les comptes fils apparaissent dans la fiche du compte maître.</P>
          </>
        ),
      },
      {
        id: 'rapprochement', title: 'Contrôle de doublon à l\'inscription',
        content: (
          <>
            <H2>Contrôle de rapprochement à la création d'un compte</H2>
            <P>Un lecteur se réinscrit souvent sans se souvenir qu'il possède déjà une carte : il a changé de nom, son premier compte avait été créé par un parent, ou il s'était inscrit dans une autre bibliothèque du réseau. Sans contrôle, l'établissement se retrouve avec deux fiches qui portent chacune une partie des prêts, des amendes et des marqueurs, et la statistique d'inscrits devient fausse. Le contrôle de rapprochement compare l'identité saisie au fichier des lecteurs et signale les comptes proches <strong>avant</strong> que le nouveau compte ne soit créé.</P>
            <H3>Où le contrôle s'affiche</H3>
            <Ul>
              <Li>Dans le formulaire d'inscription, dès que le nom comporte deux caractères ou qu'une adresse électronique est saisie. Un encart ambré apparaît en tête de l'onglet <Badge>Identité</Badge> et le bouton <Badge>Voir les comptes</Badge> ouvre la liste détaillée.</Li>
              <Li>Au moment d'enregistrer : si des comptes proches subsistent, une fenêtre les récapitule et demande une confirmation explicite.</Li>
              <Li>Dans <Badge>Administration</Badge> {">"} <Badge>Demandes d'inscription</Badge>, sous chaque demande en attente : l'agent voit les comptes déjà inscrits avant de valider la demande.</Li>
            </Ul>
            <H3>Ce qui est comparé</H3>
            <P>Le rapprochement porte sur les deux signatures qui identifient un lecteur : la combinaison <strong>nom, prénom et date de naissance</strong> d'une part, l'<strong>adresse électronique</strong> d'autre part. La comparaison ignore la casse, les accents, les traits d'union, les apostrophes et les espaces internes : <Code>Le Fèvre</Code>, <Code>LEFEVRE</Code> et <Code>Le-Fevre</Code> se rapprochent, de même que <Code>E.Lefevre@Example.org</Code> et <Code>e.lefevre@example.org</Code>.</P>
            <H3>Les trois niveaux</H3>
            <Ul>
              <Li><strong>Doublon très probable</strong> : le nom, le prénom et la date de naissance coïncident, ou bien l'adresse électronique est la même. C'est le cas où la fusion s'impose presque toujours.</Li>
              <Li><strong>À vérifier</strong> : le nom et le prénom coïncident mais la date de naissance manque d'un côté. Impossible de trancher automatiquement, il faut regarder l'adresse ou le téléphone.</Li>
              <Li><strong>Homonyme possible</strong> : le nom et le prénom coïncident avec deux dates de naissance différentes, ou seul le nom coïncide. Le plus souvent, deux personnes distinctes, dont les membres d'une même famille.</Li>
            </Ul>
            <P>Chaque compte proche est affiché avec son numéro de carte, sa date de naissance, son adresse électronique, sa ville et son état, actif ou non. Le motif du rapprochement est indiqué à côté. Un bouton <Badge>Ouvrir</Badge> conduit directement à la fiche existante, ce qui permet de vérifier l'historique de prêt avant de décider.</P>
            <H3>Le contrôle avertit, il ne bloque pas</H3>
            <P>L'agent d'accueil reste maître de la décision. S'il s'agit du même lecteur, il abandonne la saisie et travaille sur le compte existant, qu'il renouvelle au besoin. S'il s'agit d'un homonyme, il poursuit avec <Badge>Créer quand même le compte</Badge> et l'inscription se déroule normalement. Un contrôle bloquant serait ingérable au guichet : dans une ville de taille moyenne, les vrais homonymes se comptent par dizaines et l'agent perdrait la main sur une file d'attente.</P>
            <H3>Points de vigilance</H3>
            <Ul>
              <Li>Les comptes déjà absorbés par une fusion ne sont plus proposés : ils resteraient sinon éternellement signalés comme doublons.</Li>
              <Li>Les collectivités ne sont pas rapprochées sur l'état civil : elles portent une raison sociale et non un couple nom et prénom.</Li>
              <Li>La liste est bornée à vingt comptes, avec les rapprochements les plus probants en tête. Sur un patronyme très porté, la troncature est signalée dans la réponse de l'interface de programmation.</Li>
              <Li>Un client qui appelle directement l'interface de programmation reçoit lui aussi la liste des comptes proches dans la réponse de création, sous la clé <Code>doublons_signales</Code> : le compte est bien créé, l'avertissement suit.</Li>
            </Ul>
            <Note>Une date de naissance renseignée systématiquement à l'inscription rend le contrôle beaucoup plus sûr : c'est elle qui sépare le doublon de l'homonyme.</Note>
          </>
        ),
      },
      {
        id: 'fusion-comptes', title: 'Fusion de deux comptes',
        content: (
          <>
            <H2>Fusion de deux comptes de lecteurs</H2>
            <P>Quand le contrôle de rapprochement révèle qu'un lecteur possède deux comptes, la fusion ramène tout sur un seul. Elle répond à une situation courante après une reprise de données ou après plusieurs années d'exploitation : des prêts d'un côté, une amende impayée de l'autre, et un lecteur qui ne comprend pas pourquoi son quota est atteint alors que sa carte semble vide.</P>
            <H3>Accès</H3>
            <P>L'écran se trouve dans <Badge>Administration</Badge> {">"} <Badge>Fusion de comptes</Badge>. L'opération est <strong>réservée à l'administration générale</strong> : elle touche à des prêts en cours et à de l'argent encaissé. Un agent disposant seulement des droits sur le module Usagers voit l'écran refuser l'accès et doit passer par un administrateur.</P>
            <H3>Désigner les deux comptes</H3>
            <P>Le compte de gauche est celui qui sera <strong>conservé</strong> : c'est en général le plus récent, celui dont l'adresse et l'abonnement sont à jour. Celui de droite sera <strong>absorbé</strong>. Chacun se cherche par nom, prénom, numéro de carte ou adresse électronique. Une fois le compte conservé désigné, l'écran propose directement les comptes proches repérés par le rapprochement, avec le motif : un clic suffit pour désigner le compte à absorber.</P>
            <H3>Ce que la fusion transfère</H3>
            <Ul>
              <Li>Les <strong>prêts</strong>, en cours comme rendus, avec l'intégralité de l'historique.</Li>
              <Li>Les <strong>réservations</strong>, quel que soit leur statut, y compris les documents mis de côté.</Li>
              <Li>Les <strong>amendes</strong> et les <strong>suspensions</strong>, réglées ou non.</Li>
              <Li>Les <strong>marqueurs</strong> et les <strong>messages de circulation</strong>, dont les marqueurs bloquants.</Li>
              <Li>Le <strong>journal de circulation</strong>, les avis, les listes de lecture, les alertes, les préférences et les suggestions d'acquisition.</Li>
              <Li>Le <strong>solde du porte-monnaie</strong>, avec un mouvement de crédit qui explique son origine sur le compte conservé.</Li>
              <Li>Les <strong>comptes fils</strong> rattachés au compte absorbé, raccrochés au compte conservé.</Li>
            </Ul>
            <P>La liste des tables déplacées est établie à partir du schéma de la base et non d'une énumération figée : une fonction ajoutée plus tard au produit suit la fusion sans qu'il faille y penser. L'écran affiche le décompte exact avant de lancer l'opération, puis le décompte réellement transféré une fois qu'elle est faite.</P>
            <H3>Ce qu'il advient du compte absorbé</H3>
            <P>Il est <strong>désactivé, jamais supprimé</strong>. Son numéro de carte reste réservé, sa fiche reste consultable et une mention datée est ajoutée à ses notes, avec le numéro du compte conservé et le nom de l'agent. La fiche conservée affiche de son côté la liste des comptes qu'elle a absorbés. Rien ne disparaît des statistiques et un contrôle a posteriori reste possible.</P>
            <H3>Ce qu'il faut vérifier avant de lancer</H3>
            <Ul>
              <Li>Que les deux fiches désignent bien la <strong>même personne</strong> : date de naissance, adresse et téléphone se comparent côte à côte dans l'écran.</Li>
              <Li>Que le compte conservé est le bon : c'est lui qui gardera son numéro de carte, son abonnement et sa date d'expiration.</Li>
              <Li>Que le lecteur n'a pas de prêt en cours à rendre dans la journée, pour éviter de fusionner pendant une transaction de circulation.</Li>
            </Ul>
            <P>Une case à cocher demande de confirmer cette vérification avant que le bouton ne s'active.</P>
            <H3>Trace et cas particuliers</H3>
            <P>Chaque fusion est inscrite au <strong>journal d'audit de sécurité</strong> sous le code <Code>usager.fusion</Code>, avec l'auteur, son adresse réseau, les deux numéros de carte et le détail chiffré de ce qui a été transféré. Le journal se consulte dans <Badge>Administration</Badge> {">"} <Badge>Supervision sécurité</Badge>.</P>
            <P>Certaines données ne supportent pas le doublon : un seul avis par notice et par lecteur, une seule préférence par clé. Si le compte conservé possède déjà l'équivalent, la ligne reste sur le compte absorbé plutôt que de faire échouer la fusion. Le compte rendu l'indique explicitement, ligne par ligne.</P>
            <Note>La fusion ne s'annule pas d'un clic : revenir en arrière demanderait de reprendre les rattachements un à un. Un compte déjà absorbé ne peut pas être fusionné une seconde fois, et un compte absorbé ne peut pas devenir le compte conservé d'une autre fusion.</Note>
          </>
        ),
      },
      {
        id: 'abonnements', title: 'Types d\'abonnement',
        content: (
          <>
            <H2>Types d'abonnement</H2>
            <P>Les types d'abonnement sont paramétrables dans <Badge>Administration → Types d'abonnement</Badge>.</P>
            <H3>Paramètres</H3>
            <Ul>
              <Li><strong>Durée</strong> : en mois (utilisée pour calculer la date d'expiration)</Li>
              <Li><strong>Quota prêts</strong> : nombre maximum de documents empruntés simultanément</Li>
              <Li><strong>Quota réservations</strong> : nombre maximum de réservations simultanées</Li>
              <Li><strong>Tarif</strong> : montant en euros (informatif)</Li>
              <Li><strong>Public cible</strong> : individuel, collectivité, ou tous</Li>
            </Ul>
            <H3>Types par défaut</H3>
            <Ul>
              <Li>Adulte, Enfant, Famille : 12 mois, 10 prêts</Li>
              <Li>Collectivité : 12 mois, 50 prêts</Li>
              <Li>Gratuit : 12 mois, 5 prêts</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'portefeuille', title: 'Porte-monnaie',
        content: (
          <>
            <H2>Porte-monnaie</H2>
            <P>Chaque usager dispose d'un porte-monnaie permettant de gérer les amendes, frais d'inscription ou crédits. Il est visible dans l'onglet <Badge>Abonnement</Badge> de la fiche usager.</P>
            <H3>Activation</H3>
            <P>Le porte-monnaie est désactivable globalement via <Badge>Paramètres généraux</Badge> {">"} <Badge>Porte-monnaie usager</Badge>. Quand l'interrupteur est désactivé, la section est masquée dans la fiche usager et dans l'espace Mon Compte public.</P>
            <H3>Opérations</H3>
            <Ul>
              <Li><Badge color="green">Encaisser</Badge> : ajouter un montant au solde (encaissement, crédit offert). Un motif prédéfini ou libre est requis.</Li>
              <Li><Badge color="amber">Débiter</Badge> : déduire un montant (amende manuelle, frais divers). Motifs prédéfinis : Encaissement, Inscription, Photocopie, Impression, Amende, Autre.</Li>
            </Ul>
            <H3>Historique des mouvements</H3>
            <P>Chaque opération (crédit ou débit) est enregistrée avec le montant, le motif, l'agent et la date. Les 50 derniers mouvements sont affichés sous le solde. Les amendes de retard créent automatiquement un mouvement de débit.</P>
            <H3>Espace usager (Mon Compte)</H3>
            <P>Les usagers connectés voient leur solde et les 20 derniers mouvements en lecture seule dans la section <Badge>Mon solde</Badge> de leur espace Mon Compte.</P>
            <Note>Le solde peut être négatif. Aucune limite n'est imposée par défaut. Les amendes de retard sont gérées automatiquement dans le module Circulation.</Note>
            <H3>Renouvellement d'abonnement</H3>
            <P>Le bouton <Badge>Renouveler</Badge> dans l'en-tête de la fiche usager prolonge l'abonnement :</P>
            <Ul>
              <Li>Si l'abonnement est encore valide : la nouvelle expiration est calculée depuis l'ancienne date d'expiration</Li>
              <Li>Si l'abonnement est expiré : la nouvelle expiration est calculée depuis la date du jour</Li>
              <Li>La durée ajoutée correspond à celle du type d'abonnement (en mois)</Li>
            </Ul>
            <H3>Carte de lecteur</H3>
            <P>Le bouton <Badge>Carte</Badge> génère un PDF au format carte de crédit (86 × 54 mm) contenant :</P>
            <Ul>
              <Li>Nom de l'usager</Li>
              <Li>Type d'abonnement</Li>
              <Li>Code-barres Code128 avec le numéro d'usager</Li>
              <Li>Date de validité</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'historique', title: 'Historique',
        content: (
          <>
            <H2>Historique prêts & réservations</H2>
            <P>L'onglet <Badge>Historique</Badge> sur la fiche usager affiche l'intégralité des prêts et réservations passés, tous statuts confondus.</P>
            <Ul>
              <Li><strong>Prêts</strong> : titre, date de prêt, date de retour prévue/effective, statut (en cours, rendu, retard, perdu)</Li>
              <Li><strong>Réservations</strong> : titre, date de réservation, date de disponibilité, statut</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'marqueurs', title: 'Marqueurs',
        content: (
          <>
            <H2>Marqueurs & alertes</H2>
            <P>L'onglet <Badge>Marqueurs</Badge> permet d'ajouter des signalements à un usager. Quatre types prédéfinis :</P>
            <Ul>
              <Li><strong>Carte perdue</strong></Li>
              <Li><strong>Adresse douteuse</strong></Li>
              <Li><strong>Dette impayée</strong></Li>
              <Li><strong>Autre</strong> (message libre)</Li>
            </Ul>
            <P>Un marqueur peut être déclaré <strong>bloquant</strong> : il empêchera alors tout nouveau prêt pour cet usager.</P>
            <Note>Les marqueurs sont affichés dans l'écran de circulation dès qu'on sélectionne l'usager. Les marqueurs bloquants s'affichent en rouge et désactivent le bouton de prêt.</Note>
          </>
        ),
      },
      {
        id: 'messages-circ', title: 'Messages circulation',
        content: (
          <>
            <H2>Messages de circulation</H2>
            <P>L'onglet <Badge>Messages</Badge> permet d'ajouter des messages libres qui s'affichent <strong>en alerte rouge</strong> dans l'écran de prêt lorsque l'usager est sélectionné.</P>
            <Ul>
              <Li>Messages visibles uniquement par le personnel (pas par l'usager)</Li>
              <Li>Chaque message indique son auteur et sa date de création</Li>
              <Li>Les messages peuvent être supprimés à tout moment</Li>
            </Ul>
            <P>Usage typique : signaler un problème à communiquer au prochain bibliothécaire qui recevra l'usager (document abîmé à vérifier, courrier à remettre…).</P>
          </>
        ),
      },
    ],
  },
  {
    id: 'circulation', title: 'Circulation',
    sections: [
      {
        id: 'circ-navette', title: 'Navette : transits, retour imposé, arrivée automatique',
        content: (<>
          <P>La navette transporte les documents d'une bibliothèque du réseau à une autre. Le système peut attribuer directement chaque document rendu à sa destination : le site de retrait d'une réservation, son lieu de dépôt, le lieu de retour imposé à son type, ou sa bibliothèque d'appartenance. Un document réservé à la bibliothèque B et rendu à la bibliothèque C part directement de C vers B, sans repasser par la bibliothèque qui le possède.</P>
          <H3>Réglages et droits</H3>
          <P>Ouvrez Administration, Règles de circulation, section Navette. Le droit de module circulation ouvre cet écran. Le lieu de retour et l'arrivée automatique valent pour tout le réseau : seul un compte sans limite de bibliothèque peut les modifier. Un agent limité à une bibliothèque peut les lire.</P>
          <H3>Lieu de retour imposé selon le type de document</H3>
          <P>Choisissez un type de document, puis la bibliothèque où il doit revenir, et cochez au besoin « Ne circule pas par la navette ». Un type de document porte une seule règle. Décochez « Active » pour suspendre la règle sans la perdre.</P>
          <Ul>
            <Li><strong>Règle avec navette</strong> : toute bibliothèque peut reprendre le document, qui part ensuite vers le lieu imposé. Une réservation en attente garde la priorité, et le document rejoint alors le site de retrait.</Li>
            <Li><strong>Règle hors navette</strong> : une autre bibliothèque voit le retour refusé, avec le nom du lieu à indiquer au lecteur, et le prêt reste ouvert. Au lieu imposé, le document reste sur place. Une réservation qui nommait un autre site se retire à ce lieu, et l'écran de retour le signale.</Li>
            <Li><strong>Au prêt</strong> : le guichet affiche le lieu où le document devra revenir, pour que l'agent l'annonce au lecteur.</Li>
          </Ul>
          <H3>Mettre un document à la navette sans réservation</H3>
          <P>Ouvrez Circulation, Transits, puis le formulaire « Mettre à la navette, sans réservation ». Lisez le code-barres, ou choisissez un panier d'exemplaires, puis la bibliothèque de destination.</P>
          <Ul>
            <Li>Seul un document disponible peut partir. Le système refuse un document prêté, réservé, déjà en route ou perdu.</Li>
            <Li>Le système refuse aussi un document hors navette et une destination où le document se trouve déjà.</Li>
            <Li>Un agent limité ne peut expédier que les documents présents dans sa bibliothèque.</Li>
            <Li>Depuis un panier, chaque document suit les mêmes règles : l'écran dénombre les départs et donne le motif de chaque refus.</Li>
          </Ul>
          <H3>Arrivée sans validation manuelle</H3>
          <P>Cochez « Clore l'arrivée sans validation manuelle » et indiquez la durée de route en heures. Le planificateur contrôle les transits tous les quarts d'heure : passé ce délai, il clôt le transit et le document devient disponible à la bibliothèque attendue, ou réservé si un lecteur l'attend, et ce lecteur reçoit son avis. Avec une durée de 0, l'arrivée intervient à l'instant du départ. Quand le réglage reste coupé, la bibliothèque d'arrivée réceptionne le document par le bouton « Réceptionner » ou en lisant son code-barres à l'écran de retour.</P>
          <H3>État visible pendant le transfert</H3>
          <P>La fiche de la notice indique « vers » suivi de la destination pendant le trajet. Le portail affiche « En cours de transfert vers » et le nom de la bibliothèque. Après l'arrivée hors de sa bibliothèque, le document porte la mention « actuellement à », au guichet comme au portail. Au retour d'un prêt, il regagne sa destination habituelle.</P>
          <H3>Document déclaré perdu</H3>
          <P>Lisez le code-barres à l'écran de retour : le système retire la mention « perdue », clôt le prêt et remet le document en circulation. L'amende de remplacement éventuelle reste à l'appréciation de l'agent.</P>
          <H3>Annuler un transit</H3>
          <P>L'annulation laisse le document disponible à son point de départ. Une réservation qui l'attendait retrouve l'état « en attente ».</P>
        </>),
      },
      {
        id: 'circ-guichet', title: 'Guichet : bascule, alertes, liens',
        content: (<>
          <P>La barre placée en tête des écrans Prêt, Retour et Transits ouvre en un clic, ou par Alt et un chiffre, les huit fonctions du guichet : Alt+1 prêt, Alt+2 retour, Alt+3 renouvellement, Alt+4 réservation, Alt+5 inscription, Alt+6 compte du lecteur, Alt+7 amendes, Alt+8 catalogage. Le lecteur en cours suit l'agent d'une fonction à l'autre.</P>
          <P>Sur l'écran de prêt, « Fiche complète » ouvre le dossier du lecteur ; le titre d'un document ouvre sa notice, pour la corriger sans repasser par le menu. L'écran de retour offre les mêmes liens.</P>
          <H3>Alertes et signal sonore</H3>
          <P>À l'ouverture d'un dossier, au guichet comme sur la fiche, un bandeau réunit la carte bloquée, les marqueurs, les messages, les retards, les réservations à retirer et l'inscription à renouveler. Il reste affiché pendant toute l'opération. Un son accompagne l'alerte. Le réglage général se trouve dans Administration, Paramètres, Guichet ; chaque poste peut couper le son depuis le bandeau.</P>
          <Ul>
            <Li><strong>Code-barres inconnu ou prêt refusé</strong> : message rouge et son grave.</Li>
            <Li><strong>Message du document</strong> (contenu d'un jeu, disque joint) : affiché au prêt et au retour. Il se saisit dans Circulation, Outils du guichet, Messages de document.</Li>
            <Li><strong>Document hors de sa bibliothèque</strong> : le guichet nomme la bibliothèque d'appartenance. Au retour, le document passe au statut « En transit », dont le libellé se règle dans les statuts d'exemplaire. Au prêt, il garde le statut « Prêté » et la fiche du prêt porte les deux bibliothèques.</Li>
            <Li><strong>Document déjà emprunté</strong> : signalé si le réglage est ouvert et si le lecteur a choisi de conserver son historique. Sans ce choix, rien ne ressort.</Li>
          </Ul>
          <H3>Carte bloquée</H3>
          <P>Un marqueur bloquant interdit le prêt, la réservation et la prolongation en ligne, au guichet comme par l'API. Le retour reste permis et l'écran de retour rappelle le blocage.</P>
        </>),
      },
      {
        id: 'circ-secours', title: 'Mode de secours',
        content: (<>
          <P>Quand le poste perd le réseau, l'écran de circulation passe seul en mode de secours. Quand c'est le serveur qui tombe, le réseau du poste reste intact : l'agent clique sur « Passer en mode de secours ». Le poste enregistre alors les prêts et les retours dans le navigateur.</P>
          <P>Au retour du service, le logiciel restitue les opérations dans l'ordre chronologique et à leur date d'origine. La durée d'un prêt suit la règle de circulation applicable, sinon la durée réglée dans les paramètres. Chaque restitution laisse un rapport, à lire ou à imprimer en PDF dans Outils du guichet, Rapports du mode de secours : opération par opération, ce qui a réussi et le motif de chaque conflit.</P>
          <Tip>Un prêt de secours passe outre les contrôles de quota et de suspension : le document est déjà parti. Les conflits restent sur l'écran de circulation tant que l'agent ne les a pas traités.</Tip>
        </>),
      },
      {
        id: 'circ-outils', title: 'Dépôts, dates de retour, liste des emprunts',
        content: (<>
          <H3>Dépôts temporaires</H3>
          <P>Outils du guichet, Dépôts temporaires. Le document garde sa bibliothèque d'appartenance et prend le statut « En dépôt », avec son lieu, sa localisation, sa fin et une durée de prêt propre. Rendu au lieu de dépôt, il y reste ; rendu ailleurs, il y retourne. « Clore » le renvoie chez lui en transit.</P>
          <H3>Date de retour</H3>
          <P>Sur la fiche du lecteur, onglet Prêts : un document, tous ses documents, ou toute la famille (compte maître, comptes rattachés, responsables). Chaque prêt relève de la bibliothèque qui l'a consenti : un agent limité ne change que les siens, et l'écran dit combien restent hors de sa portée. Une carte bloquée ou un compte suspendu refuse ce changement, comme la prolongation ; pour une famille, l'écran traite les autres cartes et dit combien sont restées telles quelles. Seul le report général d'une fermeture touche aussi ces cartes. Pour une fermeture imprévue, Outils du guichet, Report des retours traite une période entière, simulation d'abord.</P>
          <H3>Liste des emprunts</H3>
          <P>Même onglet : impression et PDF, fichier texte, courriel, SMS. Les envois passent par le connecteur des notifications et figurent dans l'onglet Envois de la fiche.</P>
        </>),
      },
      {
        id: 'circ-reservation-reseau', title: 'Réservations en réseau',
        content: (<>
          <P>Un document rendu va là où on l'attend : le site de retrait du premier réservataire, sans repasser par sa bibliothèque d'appartenance. À l'arrivée, le scan de retour active la réservation. L'écran nomme le lieu de retrait.</P>
          <P>On réserve depuis la recherche, l'écran de prêt, la notice ou l'écran Réservations, sur le titre ou sur un exemplaire précis.</P>
          <H3>Priorités</H3>
          <P>Administration, Paramètres, Réservations. Sans règle, la file reste chronologique. Une règle ajoute un poids selon le type du document, le statut de l'exemplaire rendu, la bibliothèque du lecteur, son abonnement ou le retrait sur place. Le poids le plus fort passe devant ; à poids égal, la date départage. Une réservation déplacée à la main garde sa place.</P>
          <H3>Annulation</H3>
          <P>Quand une réservation tombe alors que le document est mis de côté, il reste sur l'étagère et une alerte paraît en tête de l'écran Réservations : « Remettre en rayon » ou « Attribuer au suivant ». Le lecteur peut annuler depuis son compte.</P>
          <H3>Dès la suggestion d'achat</H3>
          <P>Le réglage ouvert, le lecteur qui dépose une suggestion peut demander à réserver. À la réception, il prend place dans la file à la date de sa demande.</P>
        </>),
      },
      {
        id: 'circ-rappels', title: 'Rappels et avis',
        content: (<>
          <P>Administration, Notifications. Droit requis : paramètres. L'onglet Configuration règle chaque type d'avis : retards, réservations disponibles, abonnements, rappel avant la date de retour.</P>
          <H3>Qui reçoit quoi</H3>
          <Ul>
            <Li><strong>Préférences</strong> : la fiche et le compte du lecteur portent l'accord pour le courriel, le SMS et le courrier. Le logiciel les respecte à chaque envoi.</Li>
            <Li><strong>Courrier de relais</strong> : sans adresse de courriel valable, la lettre remplace le courriel.</Li>
            <Li><strong>Responsables</strong> : les avis d'un mineur ou d'une personne protégée vont à ses responsables, tous s'il y en a plusieurs (fiche, onglet Famille). À défaut, au compte maître.</Li>
            <Li><strong>Famille</strong> : le regroupement, à activer dans l'onglet Organisation, réunit les retards d'une famille en un seul message.</Li>
          </Ul>
          <H3>Niveaux et dernier rappel</H3>
          <P>Chaque niveau fixe son délai et ses canaux. Le niveau coché « Dernier rappel » fait entrer ses documents dans l'onglet Derniers rappels, avec export ; ils deviennent non réservables et, passé le délai réglé, le logiciel les propose en suggestion d'achat. Le retour du document annule tout cela.</P>
          <H3>Sélection des relances</H3>
          <P>Dans l'onglet Organisation, « Faire valider les relances » change la procédure de 8 h : elle prépare la tournée sans rien envoyer. L'agent coche ce qui part dans l'onglet Sélection des relances. Ce qu'il décoche revient à la tournée suivante.</P>
          <H3>Par bibliothèque</H3>
          <P>En gestion par bibliothèque, chaque site règle ses délais, ses canaux et son expéditeur, pour les lecteurs qui lui sont rattachés. Un agent limité lance et valide seulement les rappels de ses bibliothèques.</P>
          <H3>Courriers et retours</H3>
          <P>Les lettres attendent dans l'onglet Courriers à imprimer : un PDF, une lettre par page. La police, la taille et l'en-tête se règlent dans Organisation. L'onglet Non distribués réunit les refus du serveur et les retours de la boîte réglée dans Canaux ; le courrier prend alors le relais jusqu'à la correction de l'adresse.</P>
          <H3>Connecteurs</H3>
          <P>Le courriel part par le serveur défini à l'installation ou réglé dans Canaux ; le SMS par l'API OVH ou une passerelle HTTP. Ces services demandent un compte auprès du fournisseur. Le connecteur « journal » n'envoie rien : les messages s'arrêtent dans la boîte d'essai, utile en recette et en formation.</P>
        </>),
      },
      {
        id: 'circ-mailing', title: "Mailing et lettre d'information",
        content: (<>
          <P>Lecteurs, Mailing. Droit requis : usagers. Un agent limité ne vise que les lecteurs de ses bibliothèques.</P>
          <H3>Public</H3>
          <P>Les critères se combinent : public, âge, catégorie socioprofessionnelle, secteur, bibliothèque, lieu d'habitation, abonnement, centres d'intérêt, emprunt récent, champ personnalisé. Le décompte se met à jour à chaque choix. Une requête enregistrée se réemploie pour les envois suivants.</P>
          <P>Le publipostage produit un fichier des coordonnées, au séparateur choisi, pour la fusion dans un traitement de texte.</P>
          <H3>Campagnes</H3>
          <Ul>
            <Li>Le message accepte mise en forme, liens, images et pièces jointes (10 Mo par fichier).</Li>
            <Li>« Masquer les destinataires » envoie un message par personne, personnalisé. Décochée, l'option groupe les adresses visibles par lot.</Li>
            <Li>« Lettre d'information » respecte le refus du lecteur et ajoute un lien de désinscription qui ne demande aucun compte.</Li>
            <Li>Le logiciel n'impose aucune limite d'envoi. La taille des lots et la pause entre eux, dans Paramètres, s'ajustent à la limite du serveur de messagerie.</Li>
            <Li>L'envoi tient malgré un redémarrage. Le détail donne l'état de chaque adresse, et « Destinataires » en exporte la liste.</Li>
          </Ul>
          <P>Le serveur ne garde du message que les balises, attributs et adresses permis : un script ou une adresse <Code>javascript:</Code> ne part jamais.</P>
          <H3>Modèles et courriel depuis la fiche</H3>
          <P>L'onglet Modèles tient les textes prédéfinis. Sur la fiche, « Écrire » en choisit un, le laisse modifier et l'envoie ; l'onglet Envois de la fiche garde la trace de tout message adressé au lecteur.</P>
          <H3>Rapports d'échange</H3>
          <P>Chaque import de notices et chaque export laissent un rapport : qui, quoi, combien de lignes, et le motif de chaque refus.</P>
        </>),
      },
      {
        id: 'circ-fiche', title: 'Fiche lecteur et inscriptions par site',
        content: (<>
          <H3>Fiche paramétrable</H3>
          <P>Administration, Fiche lecteur. Chaque champ du socle peut être rendu obligatoire ou masqué. On ajoute ses champs : texte, nombre, date, liste fermée, case, avec leur onglet et leur ordre. Le serveur applique ces règles à toute saisie. La liste des catégories socioprofessionnelles part des groupes de l'INSEE et se complète à l'écran.</P>
          <H3>Inscriptions par site</H3>
          <P>Fiche, onglet Abonnement. Chaque bibliothèque garde son abonnement et son échéance. Au guichet, l'échéance du site du prêt prime, puis celle de la carte du site, puis celle de la fiche.</P>
          <H3>Passage à la carte unique</H3>
          <P>La fusion de deux fiches (Administration, Fusion de comptes) garde les échéances lieu par lieu : la date portée par chaque fiche devient l'inscription de son site, et un site commun garde la date la plus tardive. L'aperçu montre le résultat avant de valider. Les anciens numéros continuent d'identifier le lecteur conservé.</P>
          <H3>Responsables et familles recomposées</H3>
          <P>Fiche, onglet Famille : un enfant peut avoir plusieurs responsables, chacun recevant les avis. L'agent ne voit et ne lie que les lecteurs que son périmètre lui montre.</P>
          <H3>Comptes inactifs</H3>
          <P>Administration, Fiche lecteur, réservé à l'administration générale. Un compte devient inactif quand ni inscription, ni carte, ni prêt ne l'ont fait vivre pendant le délai choisi. Un prêt en cours, une réservation, une dette ou un compte rattaché le protègent. L'anonymisation efface l'identité et garde les statistiques ; elle ne se défait pas. La tâche de nuit reste arrêtée tant qu'aucun délai n'est activé.</P>
        </>),
      },
      {
        id: 'circ-pret', title: 'Prêt & retour',
        content: (
          <>
            <H3>Action attribuée au retour</H3>
            <P>À chaque retour, le logiciel décide seul de ce que devient le document, et l'écran du retour l'annonce en tête : <em>Transfert vers le lieu de retrait de la réservation</em> quand un lecteur l'attend dans une autre bibliothèque, qu'il rejoint directement sans repasser par sa bibliothèque d'origine ; <em>Transfert vers sa bibliothèque</em> quand il a été rendu ailleurs ; <em>Réservation à mettre de côté ici</em> quand le réservataire le retire sur place ; <em>Rattaché à cette bibliothèque</em> pour un document du fonds flottant ; <em>Retour au rayon du dépôt</em> ou <em>Réintégration au rayon</em> sinon. L'agent n'a rien à choisir ni à valider. La réponse de l'API porte la même information dans les champs <Code>action</Code> et <Code>action_libelle</Code>.</P>
            <H2>Prêt & retour</H2>
            <P>Accessible via <Badge>Circulation → Prêt / Retour</Badge>. L'interface propose trois onglets : <strong>Prêter</strong>, <strong>Retourner</strong> et <strong>Transits</strong>.</P>

            <H3>Prêter</H3>
            <P>Sélectionner un usager (recherche par nom ou numéro d'usager), puis scanner le code-barres du document. Le prêt est enregistré immédiatement. Les vérifications suivantes sont effectuées automatiquement :</P>
            <Ul>
              <Li>Abonnement actif et non expiré</Li>
              <Li>Absence de suspension active</Li>
              <Li>Quota de prêts non atteint</Li>
              <Li>Exemplaire disponible</Li>
              <Li>Règle de circulation applicable</Li>
            </Ul>

            <H3>Consultation sur place</H3>
            <P>Cocher <strong>Consultation sur place</strong> avant de scanner pour enregistrer une consultation en bibliothèque (document non sorti). Différences par rapport au prêt normal :</P>
            <Ul>
              <Li>Pas de vérification de quota</Li>
              <Li>Durée = 1 jour (retour le jour même)</Li>
              <Li>Le bouton devient ambré : "Enregistrer la consultation"</Li>
              <Li>Statistique séparée en base (<Code>sur_place = 1</Code>)</Li>
            </Ul>

            <H3>Retourner</H3>
            <P>Scanner le code-barres de l'exemplaire → le retour est enregistré. Le système effectue automatiquement :</P>
            <Ul>
              <Li>Calcul du retard éventuel</Li>
              <Li>Application des sanctions (amende ou suspension selon le type d'abonnement)</Li>
              <Li>Si l'exemplaire est retourné dans un site différent de son site d'appartenance : mise en transit automatique (statut <Badge color="amber">en_transit</Badge>)</Li>
              <Li>Exception : si l'exemplaire est marqué <Badge color="cyan">Fonds flottant</Badge>, il reste sur place (voir ci-dessous)</Li>
            </Ul>

            <H3>Fonds flottants</H3>
            <P>Un exemplaire peut être marqué <strong>Fonds flottant</strong> : il reste dans le site où il est retourné au lieu d'être mis en transit vers son site d'origine. Ce mécanisme est particulièrement adapté aux collections à forte rotation (DVD, BD, romans grand public) dans un réseau multi-sites.</P>
            <Ul>
              <Li><strong>Activer/désactiver</strong> : sur la fiche exemplaire (case à cocher "Fonds flottant"), ou en masse via un panier d'exemplaires (actions "Activer le fonds flottant" / "Désactiver le fonds flottant")</Li>
              <Li><strong>Au retour</strong> : si l'exemplaire est retourné dans un site différent, son site d'appartenance est automatiquement mis à jour vers le site de retour et il passe en statut <Badge>disponible</Badge> (pas de transit créé)</Li>
              <Li><strong>Recherche</strong> : <Badge>Catalogue &rarr; Exemplaires</Badge> : filtre "Fonds flottant" dans la barre latérale pour afficher uniquement les exemplaires flottants ou non flottants</Li>
              <Li><strong>Affichage</strong> : un badge <Badge color="cyan">Flottant</Badge> apparaît sur les exemplaires concernés dans les listes et fiches</Li>
            </Ul>
            <Tip>Workflow typique : rechercher tous les DVD &rarr; sélectionner &rarr; ajouter au panier &rarr; action "Activer le fonds flottant". Les DVD circuleront librement entre les sites du réseau.</Tip>

            <H3>Date de retour forcée</H3>
            <P>Champ <strong>Date de retour</strong> optionnel dans le panneau Retour. Laisser vide = date du jour. Utile pour les retours antidatés (document rendu la veille, retour en boîte de nuit, correction d'erreur). Le bouton affiche la date choisie pour confirmation visuelle.</P>

            <H3>Prolonger</H3>
            <Ul>
              <Li><strong>Depuis le panneau Prêter</strong> : bouton "Prolonger" sur chaque prêt de l'usager sélectionné</Li>
              <Li><strong>Depuis la fiche usager</strong> : onglet <Badge>Prêts</Badge> : liste de tous les prêts en cours avec bouton "Prolonger" individuel et bouton <strong>Prolonger tout</strong> en masse</Li>
            </Ul>
            <P>La durée de prolongation et le nombre maximum sont définis par les règles de circulation.</P>

            <H3>Rapport retards</H3>
            <P>La liste des exemplaires en retard s'affiche en bas de page, toutes opérations confondues. Bouton <strong>Exporter CSV</strong> pour télécharger la liste complète (usager, titre, cote, date retour prévue, jours de retard). Encodage UTF-8 avec BOM pour ouverture directe dans Excel.</P>

            <H3>Notes de prêt</H3>
            <P>Un champ note peut être associé à chaque prêt en cours. Dans la liste des prêts de l'usager sélectionné :</P>
            <Ul>
              <Li>Cliquer sur <strong>Ajouter une note</strong> (icône bulle) pour ouvrir une zone de saisie inline</Li>
              <Li>Si une note existe déjà, elle s'affiche en bleu avec le bouton <strong>Modifier la note</strong></Li>
              <Li>La note est enregistrée via <Code>PATCH /api/circulation/prets/{"{id}"}/note</Code></Li>
            </Ul>
            <Tip>Utilisable pour indiquer un accord particulier, une réservation de durée, ou une remarque bibliothécaire.</Tip>

            <H3>Prêt par lot (fichier de codes-barres)</H3>
            <P>Le bouton <strong>Importer un fichier de codes-barres</strong> (icône upload) permet d'enregistrer plusieurs prêts d'un coup pour un usager :</P>
            <Ul>
              <Li>Format : fichier texte ou CSV, un code-barres par ligne</Li>
              <Li>Chaque code-barres est traité séquentiellement avec les mêmes vérifications qu'un prêt unitaire</Li>
              <Li>Un tableau de résultats affiche le statut de chaque ligne : titre emprunté (vert) ou message d'erreur (rouge)</Li>
            </Ul>
            <Note>L'usager doit être sélectionné avant d'importer le fichier. Le bouton n'est visible que si un usager actif est chargé.</Note>

            <H3>Prêt / retour en masse</H3>
            <P>La section dépliable <strong>Prêt en masse</strong> (panneau Prêter) et <strong>Retour en masse</strong> (panneau Retourner) permettent de traiter un lot d'exemplaires en une seule opération. Cas d'usage typiques : échanges BDP, dépôts écoles, prêts collectivités.</P>
            <Ul>
              <Li><strong>Depuis un panier</strong> : sélectionner un panier d'exemplaires dans la liste déroulante, puis lancer l'opération. Tous les exemplaires du panier sont traités</Li>
              <Li><strong>Coller des codes-barres</strong> : coller une liste de codes-barres (un par ligne) dans la zone de texte</Li>
              <Li><strong>Fichier .txt</strong> (retour uniquement) : importer un fichier de codes-barres</Li>
            </Ul>
            <P>Après exécution, un récapitulatif affiche les résultats : lignes vertes (succès avec titre), lignes rouges (erreurs). Le compteur en haut résume : "15 prêtés, 2 erreurs" ou "12 retournés, 3 en retard".</P>
            <Note>Un échec sur un exemplaire ne bloque pas le traitement des suivants. Chaque exemplaire est traité individuellement avec les mêmes vérifications qu'une opération unitaire.</Note>

            <H3>Prêt / retour depuis un panier</H3>
            <P>Depuis la page de détail d'un panier d'exemplaires (<Badge>Catalogue → Paniers → [panier]</Badge>), la section <strong>Circulation</strong> dans la barre latérale propose deux boutons :</P>
            <Ul>
              <Li><strong>Prêter tout à un usager</strong> : ouvre un champ de recherche usager, puis prête tous les exemplaires du panier à l'usager sélectionné (<Code>POST /api/circulation/pret/panier</Code>)</Li>
              <Li><strong>Retourner tout</strong> : retourne tous les exemplaires du panier en un clic, avec confirmation (<Code>POST /api/circulation/retour/panier</Code>)</Li>
            </Ul>
            <Tip>C'est le point d'entrée le plus naturel pour les échanges collectivités : le bibliothécaire prépare un panier, l'ouvre et clique "Prêter tout".</Tip>

            <H3>Impression de tickets</H3>
            <Ul>
              <Li><strong>Après un prêt</strong> : bouton "Imprimer le ticket (N doc.)" : bordereau complet des prêts en cours de l'usager</Li>
              <Li><strong>Après un retour</strong> : bouton "Imprimer le reçu de retour" : récapitulatif avec retards et sanctions éventuels</Li>
            </Ul>
            <P>L'impression s'ouvre dans une fenêtre dédiée (format ticket, police monospace).</P>

            <H3>Mode boîte de retour</H3>
            <P>Cocher <strong>Mode boîte de retour</strong> dans le panneau Retour pour ajuster automatiquement la date de retour au dernier jour d'ouverture. Utile pour les documents déposés dans la boîte de retour pendant les jours de fermeture.</P>
            <Ul>
              <Li>Le système recule jour par jour en vérifiant les horaires configurés dans <Badge>Administration → Horaires</Badge> et les fermetures exceptionnelles</Li>
              <Li>Si aucun horaire n'est configuré pour le site, la date du jour est conservée</Li>
              <Li>Le mode est désactivé quand une date de retour manuelle est spécifiée</Li>
            </Ul>

            <H3>Catalogage rapide</H3>
            <P>Si un code-barres scanné n'est pas reconnu (exemplaire inexistant), un dialog <strong>Catalogage rapide</strong> apparaît automatiquement. Il permet de créer en une action :</P>
            <Ul>
              <Li>Une notice minimale (titre obligatoire, type "monographie" par défaut)</Li>
              <Li>Un exemplaire avec le code-barres scanné et une cote optionnelle</Li>
            </Ul>
            <P>Après création, le code-barres est réinjecté dans le champ pour enregistrer le prêt immédiatement.</P>
            <Note>La notice créée est au statut "en cours" : elle devra être complétée ultérieurement par le catalogueur.</Note>

            <H3>Prêt de secours (mode hors-ligne)</H3>
            <P>En cas de <strong>coupure réseau</strong>, l'écran de circulation bascule automatiquement en <strong>mode secours</strong> : l'agent continue de prêter en scannant la carte de l'usager puis l'exemplaire. Aucune installation n'est requise : la solution étant une application web installable (PWA), le navigateur fonctionne hors ligne et les transactions sont mises en file dans un <strong>stockage local du navigateur (IndexedDB)</strong>.</P>
            <P>Cette file est <strong>persistante</strong> : elle survit à la fermeture du navigateur et au redémarrage du poste (le stockage persistant est demandé au navigateur). La <strong>synchronisation</strong> est ensuite déclenchée de trois manières :</P>
            <Ul>
              <Li><strong>Automatiquement au retour du réseau</strong> (transition hors-ligne → en-ligne) ;</Li>
              <Li><strong>Automatiquement au démarrage</strong> de l'application si des prêts sont en attente et que le réseau est présent (cas d'un poste redémarré alors que le réseau est déjà revenu) ;</Li>
              <Li><strong>Manuellement</strong>, via le bouton <Badge>Synchroniser maintenant</Badge> du bandeau « prêts de secours en attente » affiché en haut de l'écran de circulation.</Li>
            </Ul>
            <P>Chaque prêt en attente est rejoué via <Code>POST /api/circulation/pret-secours</Code> ; les éventuels conflits sont signalés pour traitement. La file n'est propre qu'au <strong>navigateur et au poste</strong> utilisés (le stockage local n'est pas partagé entre postes) ; la resynchronisation nécessite d'être authentifié.</P>
          </>
        ),
      },
      {
        id: 'circ-regles', title: 'Règles de circulation',
        content: (
          <>
            <H2>Règles de circulation</H2>
            <P>Accessible via <Badge>Administration → Règles de circulation</Badge>.</P>

            <H3>Principe</H3>
            <P>Une règle croise <strong>le site, le type d'abonnement, le type d'usager, le type de document, la section et le fonds</strong>. Un axe laissé vide vaut « tous ».</P>

            <H3>Paramètres</H3>
            <Ul>
              <Li><strong>Durée de prêt</strong> : en jours</Li>
              <Li><strong>Durée de prolongation</strong> : en jours</Li>
              <Li><strong>Nb max de prolongations</strong> : null = illimité</Li>
              <Li><strong>Quota</strong> : vide = selon l'abonnement. Il se compte sur les prêts qui répondent aux critères de la règle.</Li>
              <Li><strong>Quota du réseau</strong> : vide = valeur de l'abonnement ou du réglage général. Il se compte sur tous les prêts du lecteur.</Li>
              <Li><strong>Prêt possible</strong> : oui / non (permet d'interdire certains types de documents à certains profils)</Li>
            </Ul>

            <H3>Résolution</H3>
            <P>La règle la plus spécifique l'emporte. Ordre de priorité :</P>
            <Ul>
              <Li>le site d'abord : une règle propre à la bibliothèque passe avant toute règle du réseau ;</Li>
              <Li>puis, à égalité, le fonds, la section, le type de document, l'abonnement et le type d'usager ;</Li>
              <Li>la règle sans aucun critère sert de valeur par défaut.</Li>
            </Ul>

            <H3>Exemples</H3>
            <div className="overflow-x-auto mb-4">
              <table className="text-xs text-gray-600 border-collapse w-full">
                <thead>
                  <tr className="bg-gray-50 text-gray-700 font-semibold">
                    <th className="border border-gray-200 px-3 py-2 text-left">Site</th>
                    <th className="border border-gray-200 px-3 py-2 text-left">Type doc</th>
                    <th className="border border-gray-200 px-3 py-2 text-left">Type usager</th>
                    <th className="border border-gray-200 px-3 py-2 text-left">Durée</th>
                    <th className="border border-gray-200 px-3 py-2 text-left">Note</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td className="border border-gray-200 px-3 py-1.5">Tous</td>
                    <td className="border border-gray-200 px-3 py-1.5">DVD</td>
                    <td className="border border-gray-200 px-3 py-1.5">individuel</td>
                    <td className="border border-gray-200 px-3 py-1.5">7 j</td>
                    <td className="border border-gray-200 px-3 py-1.5">DVD plus courts</td>
                  </tr>
                  <tr className="bg-gray-50">
                    <td className="border border-gray-200 px-3 py-1.5">Tous</td>
                    <td className="border border-gray-200 px-3 py-1.5">numérique</td>
                    <td className="border border-gray-200 px-3 py-1.5">tous</td>
                    <td className="border border-gray-200 px-3 py-1.5">14 j</td>
                    <td className="border border-gray-200 px-3 py-1.5">Numérique</td>
                  </tr>
                  <tr>
                    <td className="border border-gray-200 px-3 py-1.5">BDP</td>
                    <td className="border border-gray-200 px-3 py-1.5">-</td>
                    <td className="border border-gray-200 px-3 py-1.5">collectivité</td>
                    <td className="border border-gray-200 px-3 py-1.5">60 j</td>
                    <td className="border border-gray-200 px-3 py-1.5">Dépôts longue durée</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </>
        ),
      },
      {
        id: 'circ-reservations', title: 'Réservations',
        content: (
          <>
            <H2>Réservations</H2>
            <P>Une réservation peut être créée depuis la fiche notice (bouton <strong>Réserver</strong>) ou depuis la fiche usager.</P>

            <H3>File de priorité</H3>
            <P>Les réservations sont honorées dans l'ordre d'arrivée (priorité 1 = premier). Lors d'un retour, si une réservation active existe sur la notice, l'usager concerné est notifié (email ou SMS selon la configuration des notifications) et l'exemplaire passe au statut <Badge color="blue">réservée</Badge>.</P>

            <H3>Statuts d'une réservation</H3>
            <Ul>
              <Li><Badge color="amber">en_attente</Badge> : en attente d'un exemplaire disponible</Li>
              <Li><Badge color="green">disponible</Badge> : usager notifié, exemplaire mis de côté</Li>
              <Li><Badge color="blue">en_transit</Badge> : exemplaire en cours d'acheminement vers le site de retrait</Li>
              <Li><Badge>expirée</Badge> : date limite dépassée, annulée automatiquement</Li>
              <Li><Badge>annulée</Badge> : annulée manuellement</Li>
              <Li><Badge>suspendue</Badge> : temporairement suspendue</Li>
            </Ul>

            <H3>Transit des réservations</H3>
            <P>Lorsque le paramètre <Code>reservation_transit</Code> est activé (<Badge>Administration → Paramètres généraux → Réservations</Badge>), l'usager peut choisir son <strong>site de retrait</strong> lors d'une réservation en ligne depuis le catalogue public. Le sélecteur de site apparaît automatiquement si plusieurs sites existent dans le réseau.</P>
            <P>Côté professionnel, le site de retrait est également sélectionnable dans le formulaire de création d'une réservation.</P>

            <H3>Réservation sur documents disponibles</H3>
            <P>Par défaut, les usagers ne peuvent pas réserver un document dont un exemplaire est disponible en rayon. Ce comportement peut être modifié en activant le paramètre <Code>reservation_sur_disponible</Code> dans <Badge>Administration → Paramètres généraux → Réservations</Badge>.</P>

            <H3>Suspension</H3>
            <P>Il est possible de suspendre temporairement une réservation (avec date de reprise). La réservation reste dans la file mais ne sera pas honorée pendant la période de suspension.</P>

            <H3>Expiration</H3>
            <P>Une date limite peut être définie sur chaque réservation. Les réservations dont la date limite est dépassée sont annulées automatiquement.</P>

            <H3>Ticket de réservation (impression thermique)</H3>
            <P>Un ticket imprimable est disponible pour chaque réservation en transit ou disponible. Le ticket contient :</P>
            <Ul>
              <Li><strong>En gros caractères</strong> : le nom de la bibliothèque de destination</Li>
              <Li>La date d'expiration de la réservation (juste sous la destination)</Li>
              <Li>Le nom et le numéro de carte du réservataire</Li>
              <Li>Le titre du document, la cote et le code-barres</Li>
              <Li>La date du jour</Li>
            </Ul>
            <P>Le ticket est formaté pour imprimante thermique (largeur 80 mm). L'impression se déclenche via le bouton <Badge>Ticket</Badge> sur chaque réservation.</P>
            <Tip>Si l'agent <strong>QZ Tray</strong> est installé sur le poste, l'impression est automatique (pas de dialogue navigateur). Un badge vert <em>Impression directe</em> apparaît dans l'en-tête de la page. Sans QZ Tray, le dialogue d'impression standard du navigateur s'ouvre.</Tip>

            <H3>Identifiant de retrait (anonymat sur étagère)</H3>
            <P>Le sélecteur <Badge>Étiquette de retrait</Badge> (en-tête de la page Réservations) règle l'identifiant imprimé sur le ticket déposé avec le document sur l'étagère de retrait, pour respecter la confidentialité quand l'étagère est en accès libre :</P>
            <Ul>
              <Li><strong>Nom complet</strong> : comportement par défaut (nom, prénom et n° de carte).</Li>
              <Li><strong>Initiales + n° carte</strong> : par exemple « D.M. 42 ».</Li>
              <Li><strong>Code anonyme (RGPD)</strong> : un identifiant stable adossé à la réservation (format <Code>R-00042</Code>), sans aucune donnée nominative visible. Le code est communiqué à l'usager (notification, compte lecteur).</Li>
            </Ul>
            <P>Le réglage est global (paramètre <Code>reservation_etiquette_mode</Code>) et s'applique immédiatement aux tickets.</P>

            <H3>Ticket au retour et au détransitage</H3>
            <P>Lorsqu'un retour ou un détransitage active une réservation, un bouton <Badge>Imprimer ticket réservation</Badge> apparaît dans le panneau de retour de la circulation. Le ticket est identique à celui décrit ci-dessus.</P>

            <H3>{"Durée de mise à disposition"}</H3>
            <P>{"La durée pendant laquelle un document réservé est conservé pour l'usager est paramétrable dans Administration > Paramètres généraux > Réservations (7 jours par défaut). Passé ce délai, la réservation expire."}</P>

            <H3>{"Notification immédiate ou différée"}</H3>
            <P>{"Deux modèles sont supportés :"}</P>
            <Ul>
              <Li>{"Notification immédiate (par défaut) : l'usager est notifié dès qu'un retour active sa réservation"}</Li>
              <Li>{"Notification à la mise à disposition : l'agent met physiquement le document de côté, puis clique Disponible. La notification part à ce moment."}</Li>
            </Ul>
            <P>{"Le choix se fait via le paramètre Notification immédiate au retour dans Administration > Paramètres généraux > Réservations."}</P>

            <H3>{"Expiration et passage au suivant"}</H3>
            <P>{"Les réservations expirées sont traitées automatiquement (cron quotidien 7h45) ou manuellement via l'onglet Expirées à traiter dans la page Réservations."}</P>
            <P>{"Le traitement produit deux listes par site :"}</P>
            <Ul>
              <Li><strong>{"À ranger"}</strong>{" : plus personne dans la file d'attente, le document retourne en rayon"}</Li>
              <Li><strong>{"Ticket à changer"}</strong>{" : un nouveau réservataire a été activé, il faut remplacer le ticket dans le document (bouton d'impression disponible)"}</Li>
            </Ul>
            <H3>Plafond et alerte de forte demande</H3>
            <P>Deux garde-fous paramétrables encadrent la file d'attente d'un document :</P>
            <Ul>
              <Li><strong>Plafond par document</strong> (<Code>reservation_max_par_document</Code>, 0 = illimité) : au-delà du nombre fixé de réservations en attente sur un même titre, une nouvelle réservation est refusée.</Li>
              <Li><strong>Seuil de forte demande</strong> (<Code>reservation_seuil_demande</Code>, 0 = désactivé) : quand la file atteint ce seuil, un <strong>courriel d'alerte est envoyé par défaut</strong> à l'adresse renseignée dans <Code>reservation_alerte_email</Code> (signalant qu'un achat d'exemplaires supplémentaires est opportun). L'événement <Code>reservation_forte_demande</Code> est en outre émis pour un routage avancé (webhook, ticket) via le moteur de règles.</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'circ-recherche-prets', title: 'Recherche des prets',
        content: (
          <>
            <H2>Recherche des prêts</H2>
            <P>Accessible via <Badge>Circulation &rarr; Recherche prêts</Badge>. Permet de rechercher, filtrer et agir en masse sur les prêts.</P>

            <H3>Filtres disponibles</H3>
            <Ul>
              <Li><strong>Recherche textuelle</strong> : par nom/prenom/numero d'usager, titre ou code-barres</Li>
              <Li><strong>Statut</strong> : en_cours, rendu, en retard, perdu</Li>
              <Li><strong>Site</strong> : filtre par site de prêt ou d'exemplaire</Li>
              <Li><strong>Plages de dates</strong> : date de prêt et date de retour prévu</Li>
            </Ul>

            <H3>Prolongation en lot</H3>
            <P>Sélectionner un ou plusieurs prêts en cours via les cases à cocher, choisir une date cible dans le sélecteur de date, puis cliquer sur <Badge>Prolonger</Badge>. La date est automatiquement ajustée au prochain jour d'ouverture du site si elle tombe un jour fermé.</P>

            <H3>Tri et pagination</H3>
            <P>Les colonnes Usager, Titre, Date prêt et Retour prévu sont cliquables pour modifier le tri. La pagination affiche 50 résultats par page.</P>
          </>
        ),
      },
      {
        id: 'circ-recherche-reservations', title: 'Recherche des réservations',
        content: (
          <>
            <H2>Recherche des réservations</H2>
            <P>Accessible via <Badge>Circulation → Recherche réservations</Badge>. Interface de recherche et gestion avancée des réservations. Deux vues disponibles :</P>

            <H3>Vue Réservations (par défaut)</H3>
            <P>Affiche toutes les réservations avec filtrage par statut et recherche textuelle.</P>
            <Ul>
              <Li><strong>Recherche textuelle</strong> : par nom/prénom/numéro d'usager ou titre</Li>
              <Li><strong>Statut</strong> : actives (par défaut), toutes, expirées, annulées ; ou cliquer sur les compteurs (en attente, disponible, en transit, suspendue)</Li>
            </Ul>
            <P>Actions disponibles selon le statut :</P>
            <Ul>
              <Li><Badge color="green">Disponible</Badge> : confirme la disponibilité de l'exemplaire et notifie l'usager</Li>
              <Li><Badge color="blue">En transit</Badge> : met en transit avec impression automatique du ticket</Li>
              <Li><Badge>Suspendre / Réactiver</Badge> : gestion de la suspension</Li>
              <Li><Badge>Ticket</Badge> : impression du ticket de réservation (sur les résas en transit ou disponible)</Li>
              <Li><Badge color="red">Annuler</Badge> : annulation avec confirmation</Li>
            </Ul>

            <H3>Vue À chercher en rayon</H3>
            <P>Accessible via l'onglet <Badge>À chercher en rayon</Badge>. Affiche les réservations en attente dont un exemplaire est disponible en rayon, c'est-à-dire les documents à aller physiquement chercher pour honorer une réservation.</P>
            <P>Pour chaque réservation, la vue affiche :</P>
            <Ul>
              <Li>Titre et auteur du document</Li>
              <Li>Cote, localisation et section de l'exemplaire suggéré</Li>
              <Li>Nom et numéro de carte du réservataire</Li>
              <Li>Site de retrait</Li>
            </Ul>
            <P>Filtrable par site (utile en réseau multi-sites). Un bouton <Badge color="blue">Expédier</Badge> passe la réservation en transit et imprime le ticket automatiquement.</P>

            <H3>Export et impression de la liste</H3>
            <P>La vue À chercher en rayon dispose de deux boutons :</P>
            <Ul>
              <Li><Badge>CSV</Badge> : exporte la liste filtrée en CSV (titre, cote, localisation, section, code-barres, réservataire, numéro carte, site retrait, date réservation)</Li>
              <Li><Badge>Imprimer</Badge> : ouvre une version imprimable de la liste (format A4, tableau propre)</Li>
            </Ul>
            <Tip>Imprimez la liste le matin, faites le tour des rayons, puis revenez au poste pour passer les réservations en transit une par une avec le bouton Expédier.</Tip>

            <H3>File d'attente</H3>
            <P>Cliquer sur le titre d'un document pour voir la file d'attente complète de cette notice (toutes les réservations actives ordonnées par priorité).</P>
          </>
        ),
      },
      {
        id: 'circ-transits', title: 'Transits intersite',
        content: (
          <>
            <H2>Transits intersite</H2>
            <P>Le transit est déclenché automatiquement lors du retour d'un exemplaire dans un site différent de son site d'appartenance. L'exemplaire passe au statut <Badge color="amber">en_transit</Badge> et un bordereau de transit est créé.</P>

            <H3>Onglet Transits</H3>
            <P>Dans <Badge>Circulation → Transits</Badge>, deux sous-onglets sont disponibles :</P>
            <Ul>
              <Li><strong>À réceptionner</strong> : documents attendus dans ce site. Cliquer sur <strong>Réceptionner</strong> remet l'exemplaire au statut <Badge color="green">disponible</Badge></Li>
              <Li><strong>À expédier</strong> : documents à envoyer physiquement vers leur site d'appartenance</Li>
            </Ul>
            <Tip>Le badge orange sur l'onglet Transits indique le nombre de transits en attente de réception dans le site courant.</Tip>
          </>
        ),
      },
      {
        id: 'circ-fonds-tournants', title: 'Fonds tournants & bibliothèque éphémère',
        content: (
          <>
            <H2>Fonds tournants & bibliothèque éphémère</H2>
            <P>Deux besoins proches, traités par le même mécanisme :</P>
            <Ul>
              <Li><strong>Fonds tournant</strong> : faire circuler un lot de documents d'une bibliothèque (ou localisation) à une autre, en conservant la <strong>trace de chaque mouvement</strong> (ex. rotation trimestrielle d'un fonds entre annexes).</Li>
              <Li><strong>Bibliothèque éphémère</strong> : affecter <strong>temporairement</strong> une sélection de documents à un lieu (action hors-les-murs, salon, animation), puis les <strong>restaurer</strong> à leur localisation d'origine en fin d'opération.</Li>
            </Ul>
            <P>À ne pas confondre avec le <strong>fonds flottant</strong> (cf. Circulation → Prêt &amp; retour) : un exemplaire flottant change de localisation <em>automatiquement</em> au retour (il reste là où il est rendu) ; le fonds tournant est une réaffectation <strong>volontaire et par lot</strong>, décidée par l'équipe.</P>

            <H3>Accès et permissions</H3>
            <P>Tout passe par les <strong>paniers d'exemplaires</strong> : <Badge>Catalogage → Paniers</Badge>. Les actions en masse et la restauration exigent un compte autorisé sur la circulation/le catalogage ; la consultation de l'historique est ouverte aux agents connectés.</P>

            <H3>1. Constituer le lot (panier)</H3>
            <P>Créer un panier de type <em>exemplaire</em> et le garnir par : sélection depuis une recherche, <strong>import d'un fichier</strong> de codes-barres, <strong>collage</strong> d'une liste, ou <strong>douchette</strong> (pointage). Un panier dédié par opération est recommandé (il sert ensuite de référence pour la restauration).</P>

            <H3>2. Réaffecter en masse</H3>
            <P>Dans la barre <strong>Action en masse</strong>, choisir :</P>
            <Ul>
              <Li><strong>Changer la bibliothèque (site)</strong> : déplace tous les exemplaires du panier vers une autre bibliothèque du réseau (sélecteur de site).</Li>
              <Li><strong>Changer la localisation</strong> / <strong>Changer la section</strong> : réaffectation fine au sein d'un même site.</Li>
            </Ul>
            <P>Le champ <strong>Motif</strong> (optionnel) qualifie le mouvement (ex. « rotation T1 », « salon du livre 2026 ») et se retrouve dans l'historique. L'action s'applique d'un coup à tout le panier.</P>

            <H3>3. Suivre l'historique</H3>
            <P>Chaque changement de site / localisation / section est tracé. Sur chaque ligne d'exemplaire du panier, l'icône <Badge>horloge</Badge> ouvre l'<strong>historique de localisation</strong> : date, ancienne → nouvelle localisation, panier d'origine, agent et motif. La traçabilité couvre aussi les modifications unitaires (fiche exemplaire) et le rebind d'un fonds flottant au retour.</P>

            <H3>4. Restaurer (bibliothèque éphémère)</H3>
            <P>Section <Badge>Bibliothèque éphémère</Badge> de la barre d'actions, bouton <strong>Restaurer la localisation</strong> : annule la <strong>dernière</strong> réaffectation effectuée via <em>ce</em> panier : chaque exemplaire retrouve son site / localisation / section d'avant le dernier mouvement. La restauration est elle-même journalisée (on garde donc la trace de l'aller comme du retour).</P>
            <Tip>Cycle type d'une bibliothèque éphémère : panier dédié → « Changer la bibliothèque » vers le lieu de l'animation → (l'animation a lieu, les prêts/retours s'y font) → « Restaurer la localisation » pour tout remettre en place d'un geste.</Tip>

            <H3>Interactions</H3>
            <Ul>
              <Li><strong>Localisations hiérarchiques</strong> : la cible d'une réaffectation est une localisation de l'arbre du site (cf. Catalogage → Localisations).</Li>
              <Li><strong>Circulation</strong> : pendant qu'un fonds est déplacé, les prêts/retours et le transit (navette) suivent la localisation courante de l'exemplaire.</Li>
              <Li><strong>RGPD</strong> : l'agent auteur d'un mouvement est consigné (<Code>agent_id</Code>) et soumis à l'anonymisation des agents, comme le journal de circulation.</Li>
            </Ul>

            <H3>Limites</H3>
            <P>La réaffectation est <strong>manuelle, par lot</strong> : il n'y a ni calendrier de rotation automatique, ni notion de bibliothèque « propriétaire » distincte de la localisation courante. La mémoire de l'emplacement d'origine est portée par l'<strong>historique</strong> (et par le panier, pour la restauration), pas par un champ propriétaire dédié.</P>

            <H3>Aspects techniques</H3>
            <Ul>
              <Li>Table <Code>exemplaire_localisation_hist</Code> : ancien/nouveau (site, localisation, section), origine (panier / unitaire / flottant), panier, agent, motif, horodatage.</Li>
              <Li>Réaffectation : <Code>POST /api/paniers/&#123;id&#125;/actions</Code> avec <Code>set_site</Code> / <Code>set_localisation</Code> / <Code>set_section</Code> (journalisation automatique avant/après).</Li>
              <Li>Historique : <Code>GET /api/exemplaires/&#123;id&#125;/historique-localisation</Code>. Restauration : <Code>POST /api/paniers/&#123;id&#125;/restaurer-localisation</Code>.</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'circ-reclame', title: 'Retour réclamé & exemplaire perdu',
        content: (
          <>
            <H2>Retour réclamé & exemplaire perdu</H2>

            <H3>Retour réclamé (claim returned)</H3>
            <P>L'usager prétend avoir rendu un document qui apparaît toujours en prêt. Dans la liste des prêts de l'usager (panneau Prêter), le bouton <strong>Retour réclamé</strong> place le prêt en statut <Badge color="violet">Réclamé</Badge> et affiche deux boutons de résolution :</P>
            <Ul>
              <Li><strong>Retrouvé</strong> : un retour normal est enregistré et l'exemplaire est remis disponible</Li>
              <Li><strong>Perdu</strong> : l'exemplaire est marqué perdu (voir ci-dessous)</Li>
            </Ul>

            <H3>Signaler un exemplaire perdu</H3>
            <P>Le bouton <strong>Signaler perdu</strong> est disponible sur tout prêt actif. Un formulaire inline permet de saisir un montant de remplacement (optionnel). À la confirmation :</P>
            <Ul>
              <Li>Le prêt est clôturé avec le statut <Badge>perdu</Badge></Li>
              <Li>L'exemplaire passe au statut <Badge>perdue</Badge></Li>
              <Li>Si un montant de remplacement est saisi, une amende de remplacement est créée et visible dans la fiche usager</Li>
            </Ul>
            <Note>Un exemplaire marqué <strong>perdue</strong> reste en base de données : il n'est pas supprimé. Il peut être désherbé depuis la fiche exemplaire si nécessaire.</Note>
          </>
        ),
      },
      {
        id: 'circ-journal', title: 'Journal de circulation & anonymisation',
        content: (
          <>
            <H2>Journal de circulation</H2>
            <P>Chaque opération de circulation (prêt, retour, prolongation, transit, perte) est automatiquement enregistrée dans un journal en <strong>append-only</strong>. Ce journal est consultable depuis la fiche d'un exemplaire, dans la section repliable <strong>Historique de circulation</strong>.</P>

            <H3>Événements enregistrés</H3>
            <Ul>
              <Li><Badge color="blue">prêt</Badge> : prêt à un usager, avec date de retour prévue</Li>
              <Li><Badge color="green">retour</Badge> : retour d'un exemplaire, avec éventuels jours de retard</Li>
              <Li><Badge color="amber">prolongation</Badge> : prolongation avec l'ancienne et la nouvelle date de retour</Li>
              <Li><Badge color="violet">transit_depart</Badge> : départ en transit vers un autre site</Li>
              <Li><Badge>transit_reception</Badge> : réception d'un exemplaire en transit</Li>
              <Li><Badge color="amber">perte</Badge> : signalement de perte</Li>
            </Ul>

            <H3>Anonymisation RGPD</H3>
            <P>Conformément au RGPD, les données nominatives du journal de circulation peuvent être anonymisées. L'opération est accessible depuis <Badge>Administration → Diagnostic → Anonymisation RGPD</Badge>.</P>
            <Ul>
              <Li>Toutes les entrées de plus de <strong>3 mois</strong> sont anonymisées</Li>
              <Li>L'identifiant et le nom de l'usager sont irrémédiablement supprimés</Li>
              <Li>Les entrées anonymisées affichent <Code>[anonymise]</Code> à la place du nom</Li>
              <Li>L'opération est <strong>irréversible</strong> : aucune récupération de l'identité n'est possible après anonymisation</Li>
            </Ul>
            <Note>L'anonymisation ne supprime pas les entrées du journal : seules les données personnelles sont effacées. Les statistiques de circulation restent exploitables.</Note>

            <H3>API</H3>
            <Pre>{`GET  /api/exemplaires/{id}/historique?limit=50   # journal d'un exemplaire
POST /api/admin/anonymiser-circulation            # anonymisation RGPD (admin)`}</Pre>
          </>
        ),
      },
      {
        id: 'circ-peb', title: 'Prêt entre bibliothèques (PEB)',
        content: (
          <>
            <H2>Prêt entre bibliothèques</H2>
            <P>Le module PEB tient le fichier des demandes de prêt entre établissements. Il distingue deux sens :</P>
            <Ul>
              <Li><strong>Demandes sortantes</strong> : la bibliothèque emprunte, pour le compte d'un de ses usagers, un document qu'elle ne détient pas. La demande est rattachée à l'usager demandeur et, le cas échéant, à la notice du catalogue.</Li>
              <Li><strong>Demandes entrantes</strong> : une bibliothèque partenaire emprunte l'un de nos documents. La demande enregistre la bibliothèque demandeuse et le document concerné.</Li>
            </Ul>

            <H3>Workflow et statuts</H3>
            <P>Chaque demande suit un cycle de vie. Les boutons d'action proposent l'étape suivante la plus probable selon le sens, mais tout statut reste accessible :</P>
            <Ul>
              <Li><Badge color="amber">Nouvelle</Badge> : demande créée, pas encore transmise</Li>
              <Li><Badge color="blue">Transmise</Badge> : adressée au partenaire (ou au réseau Sudoc-PEB)</Li>
              <Li><Badge color="green">Acceptée</Badge> / <Badge color="amber">Refusée</Badge> : réponse du partenaire</Li>
              <Li><Badge color="violet">Expédiée</Badge> : document envoyé (la date d'expédition est renseignée automatiquement)</Li>
              <Li><Badge>Reçue (en prêt)</Badge> : document en cours de prêt</Li>
              <Li><Badge>Retour envoyé</Badge> : document renvoyé au prêteur (date de retour effective automatique)</Li>
              <Li><Badge>Clôturée</Badge> : opération terminée</Li>
            </Ul>
            <P>Pour chaque demande : document (lié au catalogue ou décrit librement), partenaire et contact, référence externe (n° Sudoc-PEB par exemple), date de retour prévue, frais éventuels et notes. Les compteurs par sens et par statut alimentent le tableau de bord et les rapports d'activité.</P>

            <H3>Côté portail (compte lecteur)</H3>
            <P>Depuis la fiche d'un document indisponible localement, l'usager authentifié peut déposer une demande de PEB. Elle arrive dans les demandes sortantes au statut <Badge color="amber">Nouvelle</Badge>, et l'usager suit son avancement dans son compte lecteur.</P>

            <Note><strong>Activation.</strong> Le module professionnel est accessible dans le menu <Badge>Circulation → Prêt entre bibliothèques</Badge> (permission de module <Code>circulation</Code>), sans paramétrage. La <strong>demande côté portail</strong> (bouton sur la fiche d'un document indisponible + rubrique « Mes demandes PEB » du compte lecteur) est gouvernée par un interrupteur : <Badge>Administration → Paramètres → Prêt entre bibliothèques</Badge> → « Demande de PEB depuis le portail public » (paramètre <Code>peb_portail_actif</Code>, désactivé par défaut). Tant qu'il est sur OFF, le portail n'affiche aucune entrée PEB et l'endpoint public refuse les demandes.</Note>

            <H3>API</H3>
            <Pre>{`GET    /api/peb?sens=sortant&statut=recue        # liste filtrable (pro)
GET    /api/peb/stats                            # compteurs par sens/statut
POST   /api/peb                                  # créer une demande (pro)
POST   /api/peb/{id}/statut                      # faire avancer le workflow
PATCH  /api/peb/{id}                             # modifier une demande
DELETE /api/peb/{id}                             # supprimer
POST   /api/peb/portail/demande                  # demande depuis le compte lecteur
GET    /api/peb/portail/mes-demandes             # demandes de l'usager connecté`}</Pre>
          </>
        ),
      },
    ],
  },
  {
    id: 'periodiques', title: 'Périodiques',
    sections: [
      {
        id: 'periodiques-abonnements', title: 'Abonnements',
        content: (
          <>
            <H2>Abonnements périodiques</H2>
            <P>Le module <Badge>Périodiques</Badge> gère les abonnements aux revues, journaux et magazines. Chaque abonnement est rattaché à une notice bibliographique de type « périodique ».</P>
            <H3>Créer un abonnement</H3>
            <Ol>
              <Li>Aller dans <Badge>Périodiques → Nouvel abonnement</Badge></Li>
              <Li>Rechercher ou dériver la notice du titre périodique</Li>
              <Li>Paramétrer : <strong>fréquence</strong> (quotidien, hebdomadaire, mensuel…), <strong>modèle de numérotation</strong> (numérotation continue, volume/numéro…), <strong>numéro de départ</strong></Li>
              <Li>Renseigner : dates de début/fin, cote, localisation, fournisseur, période de grâce</Li>
            </Ol>
            <H3>Modèles de numérotation</H3>
            <P>Quatre modèles sont disponibles par défaut :</P>
            <Ul>
              <Li><strong>Numéro simple</strong> : <Code>N°1, N°2, N°3…</Code> Incrémentation linéaire, adapté à la majorité des revues</Li>
              <Li><strong>Volume / Numéro</strong> : <Code>Vol.1 N°1, Vol.1 N°2… Vol.2 N°1…</Code> Le numéro se réinitialise à chaque volume (12 par défaut)</Li>
              <Li><strong>Année / Numéro</strong> : <Code>2026/1, 2026/2…</Code> L'année s'incrémente quand le numéro dépasse le seuil</Li>
              <Li><strong>Trimestriel</strong> : <Code>N°1, N°2…</Code> Numérotation continue avec fréquence trimestrielle</Li>
            </Ul>
            <P>Les paramètres avancés (incrément, seuil de réinitialisation, valeurs initiales) sont configurables pour chaque modèle.</P>
            <H3>Période de grâce</H3>
            <P>Le nombre de jours de tolérance avant qu'un numéro attendu passe automatiquement en statut « retard ». Par défaut : 7 jours. Augmenter cette valeur pour les titres à livraison irrégulière.</P>
            <H3>Modifier un abonnement</H3>
            <P>Depuis la fiche de bulletinage, cliquer sur l'icône <Badge>⚙ Paramètres</Badge> (roue crantée) pour modifier les paramètres de l'abonnement : fréquence, numérotation, dates, cote, localisation, etc.</P>
            <H3>Abonnements multiples</H3>
            <P>Un même titre périodique peut avoir plusieurs abonnements (par site, par période). L'état de collection agrège automatiquement les numéros de tous les abonnements d'un même titre sur un site donné.</P>

            <H3>Politique de conservation</H3>
            <P>{"Chaque abonnement dispose d'une politique de conservation qui détermine la durée de garde des numéros reçus. Cette politique est définie par abonnement, donc par titre × par site : un même périodique peut avoir des durées de conservation différentes selon les bibliothèques du réseau."}</P>
            <Ul>
              <Li><strong>Indéfinie</strong> (par défaut) : tous les numéros sont conservés sans limite de durée.</Li>
              <Li><strong>N mois</strong> : les numéros reçus depuis plus de N mois sont proposés au désherbage.</Li>
              <Li><strong>N années</strong> : les numéros reçus depuis plus de N années sont proposés au désherbage.</Li>
            </Ul>
            <P>{"Pour configurer : éditer l'abonnement → section « Politique de conservation » → choisir la durée."}</P>
            <P>{"Exemple concret : L'Union est reçu dans trois sites. Carnegie conserve indéfiniment (archivage), Falala conserve 1 an (consultation courante), Chemin Vert conserve 3 mois (information récente uniquement)."}</P>
            <H3>Impact sur le catalogue public</H3>
            <P>{"La politique de conservation est affichée dans la fiche notice du catalogue public, au niveau de l'état de collection par site. L'usager voit immédiatement quelle bibliothèque conserve quels numéros et sur quelle durée."}</P>
            <H3>Impact sur le désherbage</H3>
            <P>{"Les numéros dont la date de réception dépasse la durée de conservation apparaissent dans le module Désherbage > Périodiques. Ils peuvent être sélectionnés pour pilon. Les numéros sans politique de conservation (indéfinie) ne sont jamais proposés au désherbage automatique."}</P>

            <H3>Réabonnement en lot</H3>
            <P>Le bouton <Badge>Réabonner</Badge> (en-tête de la liste des périodiques) ouvre la liste des abonnements <strong>arrivant à échéance</strong> (date de fin dépassée ou à moins de 60 jours). On sélectionne ceux à reconduire (ou tout sélectionner), on choisit une <strong>durée de reconduction</strong> (6, 12 ou 24 mois) et l'opération <strong>repousse la date de fin</strong> et réactive les abonnements en une fois. La nouvelle date part de l'échéance existante si elle est future, sinon de la date du jour. Endpoints : <Code>GET /api/periodiques/echeances</Code>, <Code>POST /api/periodiques/reabonnement-lot</Code>.</P>
          </>
        ),
      },
      {
        id: 'periodiques-bulletinage', title: 'Bulletinage',
        content: (
          <>
            <H2>Bulletinage</H2>
            <P>Le bulletinage est la grille de suivi des numéros d'un abonnement. Chaque numéro a un statut visuel distinct :</P>
            <Ul>
              <Li><strong>Attendu</strong> (bleu) : numéro prévu, pas encore arrivé</Li>
              <Li><strong>Reçu</strong> (vert) : numéro réceptionné, exemplaire créé</Li>
              <Li><strong>En retard</strong> (rouge) : date prévue + période de grâce dépassées</Li>
              <Li><strong>Manquant</strong> (orange) : numéro non reçu malgré la réclamation auprès du fournisseur</Li>
              <Li><strong>Lacune</strong> (gris) : numéro définitivement absent de la collection</Li>
            </Ul>
            <H3>Cycle de vie d'un numéro</H3>
            <P>Un numéro suit normalement le parcours : <strong>Attendu → Reçu</strong> (réception). Les transitions alternatives sont :</P>
            <Ul>
              <Li><strong>Attendu → Retard</strong> : automatique si date prévue + grâce dépassée (vérifié à chaque ouverture de la fiche)</Li>
              <Li><strong>Retard → Manquant</strong> : action manuelle (numéro réclamé mais non reçu)</Li>
              <Li><strong>Manquant → Lacune</strong> : action manuelle (abandon définitif)</Li>
              <Li><strong>Reçu → Attendu</strong> : annulation de réception (l'exemplaire créé reste en base)</Li>
            </Ul>
            <Note>Les statuts « Manquant » et « Lacune » alimentent automatiquement la liste des lacunes dans le cardex (état de collection).</Note>
            <H3>Générer le calendrier</H3>
            <P>Le bouton <Badge>Générer 1 an</Badge> pré-génère 52 numéros à partir du dernier existant, en utilisant la fréquence et le modèle de numérotation de l'abonnement. Les dates prévues sont calculées automatiquement. Adaptez le nombre selon la fréquence : 52 = hebdomadaire, 12 = mensuel, 4 = trimestriel.</P>
            <H3>Génération automatique à la réception</H3>
            <P>Chaque fois qu'un numéro est réceptionné, le système génère automatiquement le numéro suivant avec sa date prévue calculée. Il n'est donc pas nécessaire de générer manuellement le calendrier complet si vous réceptionnez les numéros au fil de l'eau.</P>
            <H3>Renuméroter</H3>
            <P>Si le modèle de numérotation est modifié après génération, le bouton <Badge>Renuméroter</Badge> recalcule séquentiellement les labels de tous les numéros existants selon le nouveau modèle, en partant du numéro de départ configuré dans l'abonnement. Les statuts et dates ne sont pas affectés.</P>
            <H3>Ajouter / supprimer / renommer un numéro</H3>
            <Ul>
              <Li><strong>Ajouter</strong> : le bouton <Badge>+ Ajouter</Badge> permet de créer un numéro manuellement (numéros spéciaux, hors-série, numéros doubles type « N°81-82 »)</Li>
              <Li><strong>Renommer</strong> : icône crayon dans la colonne actions (utile pour les numéros doubles ou spéciaux)</Li>
              <Li><strong>Supprimer</strong> : icône poubelle dans la colonne actions (les numéros supprimés ne sont pas affichés mais restent en base avec le statut « supprimé »)</Li>
            </Ul>
            <H3>Tri et filtrage</H3>
            <P>Par défaut, les numéros en retard et attendus apparaissent en haut de la grille pour faciliter le travail quotidien. Chaque colonne (numéro, statut, date prévue, réception) est triable via les flèches de tri dans l'en-tête.</P>

            <H3>Relance fournisseur</H3>
            <P>Le bouton <Badge>Relances fournisseur</Badge> (en-tête de la liste des périodiques) regroupe <strong>tous les numéros en retard par fournisseur</strong> et, pour chacun, par titre. On choisit un fournisseur : la solution génère un <strong>courrier de relance</strong> listant chaque titre avec la liste distincte des numéros réclamés. Le courrier est <strong>envoyé par courriel</strong> au fournisseur (texte dans le corps du message) si une adresse est saisie, ou <strong>généré pour impression</strong> sinon. Les numéros concernés sont marqués comme réclamés (date et compteur de relances). Endpoints : <Code>GET /api/periodiques/relances/apercu</Code>, <Code>POST /api/periodiques/relances/envoyer</Code>.</P>
          </>
        ),
      },
      {
        id: 'periodiques-reception', title: 'Réception',
        content: (
          <>
            <H2>Réception d'un numéro</H2>
            <P>Cliquer sur un numéro dans la grille de bulletinage ouvre la modale de réception. C'est l'opération quotidienne principale du module périodiques.</P>
            <H3>Workflow standard</H3>
            <Ol>
              <Li>Scanner ou saisir le <strong>code-barres</strong> de l'exemplaire physique (le curseur est automatiquement placé dans le champ)</Li>
              <Li>Cliquer <Badge>Réceptionner + créer exemplaire</Badge> ou appuyer sur <strong>Entrée</strong></Li>
              <Li>Un exemplaire est automatiquement créé dans le catalogue, rattaché à la notice du périodique, avec le code-barres saisi, la cote et la localisation pré-remplies depuis l'abonnement</Li>
              <Li>Si une <strong>platine RFID</strong> (Bibliotheca staffConnect) est connectée, la puce est encodée automatiquement dans la foulée</Li>
              <Li>Le numéro suivant est généré automatiquement avec sa date prévue calculée</Li>
              <Li>L'<strong>état de collection</strong> (cardex) est mis à jour automatiquement</Li>
            </Ol>
            <H3>Exemplaire créé automatiquement</H3>
            <P>L'exemplaire créé lors de la réception hérite des propriétés de l'abonnement :</P>
            <Ul>
              <Li><strong>Notice</strong> : rattaché à la notice bibliographique du titre périodique</Li>
              <Li><strong>Site</strong> : celui de l'abonnement</Li>
              <Li><strong>Cote / Localisation</strong> : reprises de l'abonnement</Li>
              <Li><strong>Note</strong> : pré-remplie avec le label du numéro (ex : « Réception N°247 »)</Li>
              <Li><strong>Statut</strong> : « disponible » par défaut. Prêtable et réservable par défaut (modifiable via les cases à cocher)</Li>
            </Ul>
            <H3>Vérification du code-barres</H3>
            <P>Le système vérifie l'unicité du code-barres avant de créer l'exemplaire. Si le code-barres est déjà utilisé, la réception est refusée avec un message d'erreur explicite.</P>
            <H3>Autres actions</H3>
            <Ul>
              <Li><strong>Réceptionner sans code-barres</strong> : le numéro passe en « reçu », un exemplaire est créé sans CB (équipement différé)</Li>
              <Li><strong>Marquer manquant</strong> : numéro non reçu malgré la réclamation auprès du fournisseur. Comptabilisé dans les lacunes du cardex</Li>
              <Li><strong>Déclarer lacune</strong> : numéro définitivement absent de la collection. Contrairement à « manquant », une lacune signifie que le numéro ne sera plus recherché</Li>
              <Li><strong>Annuler réception</strong> : repasse un numéro reçu en « attendu ». L'exemplaire déjà créé n'est pas supprimé automatiquement</Li>
            </Ul>
            <Note>Chaque changement de statut (réception, lacune, manquant) met automatiquement à jour le cardex du titre.</Note>
          </>
        ),
      },
      {
        id: 'periodiques-cardex', title: 'Cardex / État de collection',
        content: (
          <>
            <H2>Cardex : État de collection</H2>
            <P>Le <strong>cardex</strong> (état de collection) offre une vue synthétique de ce que la bibliothèque possède réellement pour chaque titre périodique. Le terme « cardex » fait référence aux fiches cartonnées historiquement utilisées pour suivre les collections de périodiques.</P>
            <H3>Principe</H3>
            <P>L'état de collection est stocké par <strong>titre × site</strong> (pas par abonnement). Un même titre peut avoir eu plusieurs abonnements successifs sur un même site (changement de fournisseur, interruption temporaire…). Le cardex agrège tous les numéros de tous les abonnements pour donner une vue globale de la collection.</P>
            <H3>Données du cardex</H3>
            <Ul>
              <Li><strong>Bornes chronologiques</strong> : années de début et de fin de la collection</Li>
              <Li><strong>Volumes</strong> : premier et dernier volume (si le modèle de numérotation utilise des volumes)</Li>
              <Li><strong>Numéros</strong> : premier et dernier numéro reçus</Li>
              <Li><strong>Lacunes</strong> : liste structurée des numéros manquants ou déclarés en lacune, avec année et statut</Li>
              <Li><strong>Compteurs</strong> : nombre de numéros reçus, nombre de lacunes</Li>
              <Li><strong>Complétude</strong> : <strong>Complet</strong> (aucune lacune, aucun attendu), <strong>Lacunaire</strong> (des lacunes identifiées), <strong>En cours</strong> (des numéros encore attendus)</Li>
              <Li><strong>Support</strong> : papier, numérique, microfilm, ou mixte</Li>
              <Li><strong>Notes</strong> : note publique (visible au catalogue) et note interne (réservée au personnel)</Li>
            </Ul>
            <H3>Affichage</H3>
            <P>Le bandeau cardex apparaît sur la fiche de bulletinage, entre l'en-tête et la grille des numéros. Il affiche en une ligne le résumé de la collection (ex : <Code>Vol. 1 – 22, N°1 – 247 (2003 – 2025) [lac. N°45, N°78]</Code>) avec le badge de complétude et les compteurs.</P>
            <P>Cliquer sur la flèche déplie le détail complet :</P>
            <Ul>
              <Li>Grille récapitulative : volumes, numéros, années, support</Li>
              <Li>Liste des lacunes sous forme de badges colorés (orange = manquant, gris = lacune déclarée)</Li>
              <Li>Texte brut importé de l'ancien SIGB (si migration)</Li>
              <Li>Notes publique et interne, éditables en place</Li>
            </Ul>
            <H3>Mise à jour automatique</H3>
            <P>L'état de collection est <strong>recalculé automatiquement</strong> à chaque :</P>
            <Ul>
              <Li>Réception d'un numéro : les bornes (année fin, numéro fin, volume fin) sont étendues</Li>
              <Li>Déclaration de lacune ou manquant : ajout dans la liste des lacunes structurées</Li>
              <Li>Annulation de réception : recalcul des bornes et de la complétude</Li>
            </Ul>
            <P>Les champs manuels (notes, support, texte brut import) ne sont jamais écrasés par le recalcul automatique.</P>
            <H3>Recalcul manuel</H3>
            <P>Le bouton <Badge>↻ Recalculer</Badge> dans le bandeau cardex permet de forcer un recalcul complet depuis l'ensemble des numéros de tous les abonnements du titre pour ce site. Cas d'usage :</P>
            <Ul>
              <Li>Après un import massif de numéros</Li>
              <Li>Après une migration depuis un autre SIGB</Li>
              <Li>Si le cardex semble désynchronisé (cas rare)</Li>
            </Ul>
            <H3>Notes éditables</H3>
            <P>Cliquer sur l'icône crayon dans le bandeau déplié permet de modifier :</P>
            <Ul>
              <Li><strong>Note publique</strong> : visible sur le catalogue public. Exemples : « Reliés par année », « Consultable sur place uniquement », « Dernier numéro en salle de lecture »</Li>
              <Li><strong>Note interne</strong> : visible uniquement par le personnel. Exemples : « Don de la médiathèque de Villebourg, 2019 », « Collection incomplète, ne pas désherber »</Li>
            </Ul>
            <H3>Reprise rétrospective (migration)</H3>
            <P>Lors d'une migration depuis un autre SIGB (Syracuse, Koha, PMB…), le texte libre de l'ancien état de collection est conservé dans le champ <strong>Import brut</strong>. Ce champ est affiché dans le bandeau déplié pour permettre la comparaison avec l'état calculé automatiquement.</P>
            <P>Stratégie recommandée pour la reprise :</P>
            <Ol>
              <Li>L'import injecte le texte brut de l'ancien SIGB dans <Code>texte_brut_import</Code></Li>
              <Li>Le recalcul automatique construit un état structuré à partir des exemplaires/numéros importés</Li>
              <Li>Le bibliothécaire compare visuellement les deux et complète manuellement si nécessaire</Li>
              <Li>Les lacunes non détectables automatiquement (numéros anciens jamais saisis) peuvent être ajoutées via le bulletinage (numéro manuel + statut lacune)</Li>
            </Ol>
          </>
        ),
      },
      {
        id: 'autorites-reindexation', title: 'Ce qui se passe après la modification d\'une autorité',
        content: (
          <>
            <H2>La réindexation des notices reliées à une autorité modifiée</H2>
            <P>La forme retenue d'une autorité est recopiée dans l'index de recherche de chaque notice qui s'y rattache. Corriger « Hugo, Victor-Marie » en « Hugo, Victor » ne suffit donc pas à changer ce que le lecteur voit : tant que les notices n'ont pas été reprises, l'index continue de servir l'ancienne vedette, la facette « auteur » affiche deux entrées pour une seule personne et une recherche sur la forme corrigée ne trouve rien. C'est le décalage classique entre le fichier d'autorité et le catalogue. Il ne se règle pas en demandant au catalogueur de penser à relancer une réindexation générale.</P>

            <H3>La demande part toute seule</H3>
            <P>Quatre gestes déposent une demande de réindexation sans que personne ait à la réclamer : l'enregistrement d'une autorité depuis l'écran de catalogage, sa suppression logique, la fusion de deux autorités, et l'enrichissement venu du réservoir national par aspiration des notices d'autorité. Dans les quatre cas, la réponse de l'écran porte le numéro de la demande déposée.</P>
            <P>Le dépôt est <strong>idempotent</strong> : dix corrections successives sur la même autorité ne laissent qu'une demande en attente. Un catalogueur qui reprend une vedette en plusieurs passes ne fabrique pas dix réindexations du même millier de notices.</P>

            <H3>Pourquoi la réindexation n'a pas lieu pendant l'enregistrement</H3>
            <P>Une autorité très employée porte des milliers de notices. Réindexer pendant l'enregistrement ferait attendre le catalogueur plusieurs minutes devant un écran figé, occuperait un processus du serveur pour rien, quand la moindre coupure réseau laisserait le travail à moitié fait. La demande est donc déposée dans une file dont un traitement de fond la reprend à la minute suivante, par lots de deux cents notices, en tenant à jour le nombre de notices déjà traitées. L'enregistrement, lui, rend la main immédiatement.</P>
            <P>Le même mécanisme sert au changement des règles de regroupement par œuvre, qui touche l'ensemble du catalogue. Une seule exécution court à la fois : deux réindexations complètes menées de front se disputeraient la base et l'index sans rien accélérer.</P>

            <H3>Suivre et relancer</H3>
            <P>La file est visible depuis <Badge>Administration → Regroupement par œuvre</Badge>, section <strong>Réindexations en attente</strong>. Chaque ligne indique le motif, autorité modifiée, changement des règles, demande manuelle, l'autorité concernée, l'état, l'avancement sous la forme « traitées sur prévues » et l'heure de dépôt. Le tableau se rafraîchit tout seul.</P>
            <Ul>
              <Li><strong>Traiter maintenant</strong> lance le traitement sans attendre le passage suivant, dans un fil séparé ; le bouton reste sans effet si un traitement court déjà.</Li>
              <Li>Une tâche en <strong>erreur</strong> conserve le message qui l'explique : la cause est lisible sans ouvrir un journal de serveur.</Li>
              <Li>La route <Code>POST /api/regroupement/reindexer-autorite/&#123;id&#125;</Code> redépose une demande pour une autorité donnée, ce qui permet de rejouer un traitement après correction d'un incident.</Li>
            </Ul>

            <H3>Quelles notices sont reprises</H3>
            <P>Ce sont exactement les notices dont une zone est reliée à l'autorité par le lien <Code>zone_autorite_links</Code>, hors notices supprimées. Une autorité fusionnée entraîne la reprise des notices de l'autorité absorbée, puisque leurs liens ont été transférés vers l'autorité retenue et qu'elles portent désormais une autre vedette. Les notices qui citent la forme sans lien d'autorité ne sont pas concernées : elles ne tiennent leur valeur d'aucune autorité, le contrôle d'intégrité du catalogue étant l'écran qui les signale.</P>
            <Tip>Après une reprise de catalogue ou un import massif, lancez d'abord le rattachement des autorités, puis laissez la file faire son travail : réindexer avant que les liens existent ne reprendrait rien.</Tip>
          </>
        ),
      },
      {
        id: 'autorites-idref', title: 'Autorités : import IdRef (Rameau)',
        content: (
          <>
            <H2>Import d'autorités (Rameau & autres) : recherche par mot ou par identifiant</H2>
            <P>Depuis <Badge>Catalogage → Autorités</Badge>, le bouton <Badge>Importer une autorité</Badge> propose deux modes :</P>
            <Ul>
              <Li><strong>Recherche par mot (BnF)</strong> : saisir un terme (sujet Rameau, personne, lieu…) ; le système interroge le <strong>référentiel BnF</strong> (web service SRU, le même que pour l'alignement bibliographique) et affiche les autorités correspondantes avec leur type. Un clic importe le résultat choisi (libellé + identifiant BnF/ARK conservés, <Code>source_agence = BnF</Code>).</Li>
              <Li><strong>Par identifiant (IdRef)</strong> : saisir le <strong>PPN IdRef</strong> ; le libellé est récupéré via le service IdRef et l'identifiant conservé dans <Code>idref</Code>.</Li>
            </Ul>
            <P>Le type d'autorité est <strong>détecté automatiquement</strong> d'après la zone UNIMARC de vedette (250 → sujet/Rameau, 200 → personne, 210 → collectivité, 215 → lieu…). L'autorité créée s'ouvre dans l'éditeur pour complément. Anti-doublon par identifiant (BnF ou IdRef).</P>
            <Ul>
              <Li><strong>API</strong> : <Code>GET /api/autorites/recherche-bnf?q=…</Code> (candidats), <Code>POST /api/autorites/import-bnf</Code> (import d'un résultat), <Code>POST /api/autorites/import-idref</Code> (par PPN).</Li>
            </Ul>
            <Note>La recherche par terme s'appuie sur le SRU public de la BnF (<Code>catalogue.bnf.fr/api/SRU</Code>, index <Code>aut.accesspoint</Code>).</Note>

            <H3>Mise à jour des autorités depuis IdRef/BnF (aspiration en masse)</H3>
            <P>Le bouton <Badge>MAJ depuis IdRef/BnF</Badge> (<Badge>Catalogage → Autorités</Badge>) aspire, pour toutes les autorités <strong>identifiées</strong> (PPN/identifiant présent issu du <Code>$3</Code> des zones 6XX/7XX), leur notice d'autorité IdRef : <strong>forme retenue</strong> alignée, <strong>formes rejetées et variantes</strong> (renvois), <strong>ARK BnF</strong> et <strong>ISNI</strong>. C'est l'opération à lancer <strong>après une reprise ou un import massif</strong> pour aligner le référentiel sur les agences nationales. Traitement <strong>par lots</strong> ; relancer le bouton enchaîne le lot suivant (idempotent : les autorités déjà aspirées sont ignorées).</P>
            <Ul>
              <Li><strong>API</strong> : <Code>POST /api/autorites/aspirer-idref?limit=…</Code> (enrichit un lot), <Code>POST /api/autorites/backfill</Code> (génère les autorités depuis les zones 6XX/7XX des notices reprises).</Li>
            </Ul>

            <H3>Chargement en masse du référentiel Rameau complet</H3>
            <P>Pour disposer de <strong>tout Rameau en local</strong> (et non plus seulement à la demande), <Badge>Administration → Référentiel Rameau</Badge> permet d'importer le <strong>dump complet des concepts</strong> publié par la BnF en open data (data.bnf.fr, dataset <strong>« rameau »</strong> en RDF <strong>N-Triples</strong>, fichier <Code>databnf_rameau_nt.tar.gz</Code>). Le chargeur lit le <Code>.tar.gz</Code> directement (skos:prefLabel → vedette, ARK → identifiant), en <strong>tâche de fond avec progression</strong>, et insère les concepts comme autorités sujet (<Code>source_agence = Rameau</Code>).</P>
            <Ul>
              <Li><strong>Opt-in strict</strong> : désactivé par défaut, jamais exécuté automatiquement, jamais sur la démo (plusieurs centaines de milliers de concepts → base alourdie).</Li>
              <Li><strong>Purge</strong> en un clic pour retirer le référentiel importé.</Li>
              <Li><strong>Attention au bon jeu</strong> : prendre <Code>databnf_rameau</Code> (les concepts, avec libellés) et <strong>non</strong> <Code>databnf_docrameau</Code> (qui ne contient que les liens documents↔sujets, sans libellés).</Li>
              <Li><strong>API</strong> : <Code>POST /api/autorites/rameau/import</Code> (upload ou URL), <Code>GET /api/autorites/rameau/status</Code>, <Code>POST /api/autorites/rameau/purge</Code>.</Li>
            </Ul>
            <Note>Au quotidien, l'import à la demande (recherche BnF ci-dessus) suffit ; le chargement complet ne se justifie que si la bibliothèque veut l'intégralité du référentiel hors-ligne.</Note>

            <H3>Conformité aux recommandations BnF (exploitation RAMEAU)</H3>
            <Ul>
              <Li><strong>1. Gestion par identifiant</strong> : autorités identifiées par leur ARK/FRBNF (<Code>bnf_id</Code>) et IdRef (<Code>idref</Code>), liaison aux notices par identifiant (pas par reconnaissance de caractères).</Li>
              <Li><strong>2. Renvois (formes rejetées)</strong> : les <Code>skos:altLabel</Code> sont importés comme <strong>renvois</strong> et <strong>pris en compte dans la recherche d'autorité</strong> (une recherche sur une forme rejetée trouve la vedette). Affichés sur la fiche.</Li>
              <Li><strong>3. Liens sémantiques</strong> : <Code>skos:broader/narrower/related</Code> importés comme <strong>termes génériques / spécifiques / associés</strong>, affichés et <strong>navigables</strong> sur la fiche autorité.</Li>
              <Li><strong>4. Index alphabétique</strong> : <Badge>Administration → Index des matières</Badge> parcourt les vedettes-matière par lettre.</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'controle-integrite', title: 'Contrôle d\'intégrité UNIMARC',
        content: (
          <>
            <H2>Contrôle d'intégrité UNIMARC</H2>
            <P>Accessible via <Badge>Administration → Contrôle d'intégrité</Badge> (permission module <strong>catalogage</strong>). L'outil analyse les notices et signale les anomalies, <strong>sans rien modifier</strong> : la correction se fait ensuite via l'éditeur de notice ou la correction en masse (paniers).</P>
            <H3>Règles appliquées</H3>
            <Ul>
              <Li><strong>Conformité à la grille</strong> : pour chaque notice, la <strong>grille de catalogage par défaut de son type de document</strong> sert de référence : zones obligatoires manquantes, sous-zones obligatoires manquantes ou présentes mais vides.</Li>
              <Li><strong>Titre</strong> : zone <Code>200$a</Code> absente ou vide (erreur).</Li>
              <Li><strong>ISBN</strong> : <Code>010$a</Code> dont la clé de contrôle est invalide (ISBN-10 ou ISBN-13).</Li>
              <Li><strong>Zones non répétables</strong> : zones UNIMARC usuellement uniques (100, 101, 200, 210, 215, 010…) présentes plusieurs fois (avertissement).</Li>
              <Li><strong>Doublons d'ISBN</strong> : notices différentes partageant le même ISBN.</Li>
            </Ul>
            <P>Chaque anomalie a une <strong>gravité</strong> : <em>erreur</em> (zone obligatoire manquante, ISBN faux, titre absent) ou <em>avertissement</em> (sous-zone vide, doublon potentiel, zone répétée).</P>
            <H3>Utilisation</H3>
            <Ul>
              <Li>Filtrer par <strong>type de document</strong> et fixer une <strong>limite</strong> (le contrôle est plafonné ; un contrôle exhaustif de très gros volumes relève d'un rapport programmé).</Li>
              <Li>Le rapport donne une synthèse (notices avec problème, répartition par type d'anomalie, doublons) puis le détail, chaque notice étant cliquable vers son éditeur.</Li>
              <Li><strong>API</strong> : <Code>GET /api/notices/integrity</Code> (rapport, filtres <Code>type_doc</Code>/<Code>statut</Code>/<Code>limit</Code>) et <Code>GET /api/notices/&#123;id&#125;/integrity</Code> (contrôle d'une notice).</Li>
            </Ul>
            <Note>Le référentiel des règles obligatoires est la grille de catalogage : pour durcir ou assouplir le contrôle, ajuster les zones/sous-zones <em>obligatoires</em> dans <Badge>Administration → Grilles de saisie</Badge>.</Note>
          </>
        ),
      },
    ],
  },
  {
    id: 'import', title: 'Import & Conversion',
    sections: [
      {
        id: 'import-notices', title: 'Import de notices',
        content: (
          <>
            <H2>Import de notices</H2>
            <P>L'import permet d'injecter des notices en masse depuis un fichier, en 3 étapes.</P>
            <H3>Formats supportés</H3>
            <Ul>
              <Li><strong>UNIMARC ISO 2709</strong> (.mrc, .iso) : format standard français (PMB, Koha-FR…)</Li>
              <Li><strong>Intermarc</strong> (.mrc, .iso) : format BnF, parsé comme UNIMARC</Li>
              <Li><strong>MARC 21 ISO 2709</strong> (.mrc, .iso) : format anglo-saxon (WorldCat, OCLC…)</Li>
              <Li><strong>MarcXML</strong> (.xml) : UNIMARC ou MARC21 en XML (auto-détection)</Li>
              <Li><strong>Dublin Core XML</strong> (.xml) : format simplifié 15 éléments</Li>
            </Ul>
            <H3>Procédure</H3>
            <Ul>
              <Li>Étape 1 : Choisir le format source et déposer le fichier</Li>
              <Li>Étape 2 : Vérifier l'aperçu et choisir la <strong>stratégie doublon</strong></Li>
              <Li>Étape 3 : Confirmer → notices injectées en base et indexées dans Meilisearch</Li>
            </Ul>
            <H3>Dédoublonnage multi-critères</H3>
            <P>Le doublon est recherché par critères successifs : <strong>ISBN</strong> (zone 010 $a), puis <strong>titre + auteur</strong> (200 $a + 700 $a, comparaison insensible à la casse et aux accents). L'écran d'aperçu affiche le <strong>nombre de doublons détectés</strong> avant confirmation. Trois stratégies : ajouter, <strong>ignorer</strong> les doublons, ou <strong>remplacer</strong>.</P>
            <H3>Protection des champs locaux au remplacement</H3>
            <P>Lors d'un remplacement, les <strong>zones locales sont préservées</strong> : seules les zones bibliographiques sont écrasées par celles du fichier, tandis que les zones locales définies par le paramètre <Code>import_zones_protegees</Code> (par défaut toutes les zones <strong>9XX</strong>) sont conservées telles quelles. Le paramètre accepte des préfixes (<Code>9XX</Code>) ou des codes exacts (<Code>316,317</Code>).</P>
            <H3>Stratégies de gestion des doublons</H3>
            <P>Sur la base de l'ISBN (zone 010 $a) :</P>
            <Ul>
              <Li><strong>Toujours ajouter</strong> : comportement par défaut, aucune vérification</Li>
              <Li><strong>Ignorer si ISBN existe</strong> : les notices dont l'ISBN est déjà en base sont sautées</Li>
              <Li><strong>Remplacer si ISBN existe</strong> : les zones de la notice existante sont remplacées par celles du fichier importé</Li>
            </Ul>
            <P>Le résultat de l'import affiche le nombre de notices importées, remplacées, ignorées et les erreurs éventuelles.</P>
          </>
        ),
      },
      {
        id: 'convertisseur', title: 'Convertisseur',
        content: (
          <>
            <H2>Convertisseur de formats</H2>
            <P>Conversion d'un fichier de notices entre formats, sans import en base.</P>
            <H3>Combinaisons possibles</H3>
            <Ul>
              <Li>UNIMARC / Intermarc / MARC21 / MarcXML / Dublin Core → en entrée</Li>
              <Li>UNIMARC ISO 2709 / MARC21 ISO 2709 / MarcXML (UNIMARC) / MarcXML (MARC21) / Dublin Core XML → en sortie</Li>
            </Ul>
            <Note>La conversion MARC21 ↔ UNIMARC est basée sur une table de correspondance. Certains champs spécifiques à un format peuvent être perdus ou approximés.</Note>
            <P>Le fichier converti est téléchargé directement, sans passer par la base de données.</P>
          </>
        ),
      },
    ],
  },
  {
    id: 'site-public', title: 'Site public',
    sections: [
      {
        id: 'opac', title: 'Catalogue public',
        content: (
          <>
            <H2>Catalogue public</H2>
            <P>Le catalogue public est accessible sur <Code>/catalogue</Code>. Il permet aux usagers de rechercher dans le fonds sans connexion.</P>
            <H3>Recherche</H3>
            <Ul>
              <Li>Barre de recherche full-text (titre, auteur, ISBN, sujet…)</Li>
              <Li>Résultats avec couverture, auteur, année, disponibilité en temps réel</Li>
              <Li>Fiche notice détaillée avec liste des exemplaires et leur statut par site</Li>
            </Ul>
            <H3>Facettes</H3>
            <P>Sur <strong>grand écran</strong> : panneau latéral gauche avec les facettes actives. Sur <strong>mobile</strong> : bouton "Filtrer" qui ouvre un drawer.</P>
            <Ul>
              <Li>Les facettes affichées sont celles configurées dans <Badge>Administration → Facettes recherche</Badge></Li>
              <Li>Chaque facette affiche ses valeurs triées par fréquence avec le nombre de résultats</Li>
              <Li>Filtre disponible : "Disponibles uniquement"</Li>
            </Ul>
            <Tip>Les facettes reflètent l'index Meilisearch. Après une réindexation, les nouvelles valeurs apparaissent automatiquement.</Tip>
            <H3>Export CSV</H3>
            <P>Bouton <strong>CSV</strong> en haut des résultats. Exporte jusqu'à 500 résultats avec les filtres actifs (recherche, facettes, disponibilité). Colonnes : Titre, Auteur, Type, Année, Exemplaires, Disponibles. Format CSV avec séparateur <Code>;</Code> et BOM UTF-8 (compatible Excel).</P>

            <H3>Vidéos, bandes-annonces et extraits d'une notice</H3>
            <P>Le catalogueur peut joindre à une notice des vidéos, des bandes-annonces et des extraits. Le portail les affiche sur la fiche, en plus des liens de recherche vers les sites tiers. Ouvrez la notice, onglet Mise en valeur, bloc « Vidéos, bandes-annonces et extraits ». Le droit de module catalogage ouvre la saisie.</P>
            <Ul>
              <Li><strong>Saisie</strong> : choisissez la nature, collez l'adresse, ajoutez un titre si vous le souhaitez. La même adresse ne figure qu'une fois par notice.</Li>
              <Li><strong>Affichage</strong> : une adresse YouTube, Dailymotion ou Vimeo donne un lecteur intégré ; un fichier mp4, webm, ogv, mp3, ogg, m4a ou wav donne le lecteur du navigateur ; toute autre adresse donne un lien.</Li>
              <Li><strong>Masquer</strong> : l'œil retire le média du portail sans le supprimer.</Li>
              <Li><strong>Rapatrier des sources</strong> : le bouton interroge chaque source active et ajoute ce qu'elle propose. Un média déjà présent reste tel quel, et le bilan nomme la source qui n'a pas répondu.</Li>
            </Ul>
            <H4>Déclarer une source</H4>
            <P>Ouvrez Réglages du portail, onglet Raccordements, bloc « Sources de vidéos et d'extraits ». Le droit de module site public ouvre cet écran ; seul un compte sans limite de bibliothèque peut ajouter une source. Une source correspond à un service en https qui répond en JSON. Le produit ne contient aucune adresse ni aucune clé : le compte et la documentation du service viennent du fournisseur choisi par la bibliothèque.</P>
            <Ul>
              <Li><strong>Modèle d'adresse</strong> : il porte au moins une variable parmi <Code>{'{isbn}'}</Code>, <Code>{'{ean}'}</Code>, <Code>{'{titre}'}</Code>, <Code>{'{auteur}'}</Code>, et au besoin <Code>{'{cle}'}</Code> si le service n'accepte pas la clé par un en-tête.</Li>
              <Li><strong>Clé d'accès</strong> : le système la garde chiffrée et ne la réaffiche jamais. Si le service l'accepte, indiquez le nom de l'en-tête qui doit la porter, par exemple <Code>X-Api-Key</Code> : la clé reste alors hors de l'adresse. La variable <Code>{'{cle}'}</Code> n'est plus admise dans ce cas.</Li>
              <Li><strong>Erreur d'une source</strong> : le bilan donne un message fixe (délai dépassé, code d'erreur, réponse illisible, adresse refusée). Le journal du serveur garde le détail, clé et paramètres de l'adresse masqués.</Li>
              <Li><strong>Chemin de la liste</strong> : le chemin de la liste dans la réponse, par exemple <Code>data.videos</Code>. Vide, la réponse elle-même sert de liste.</Li>
              <Li><strong>Champs</strong> : le nom du champ qui porte l'adresse, le titre et la nature de chaque média. Une adresse qui ne commence pas par http ou https est écartée.</Li>
              <Li><strong>Nature par défaut</strong> : elle s'applique quand la source n'en donne pas, ou en donne une inconnue du référentiel « Natures de média » (onglet Listes).</Li>
            </Ul>
            <Tip>Ce connecteur reste à régler pour chaque fournisseur : aucune plateforme précise n'est livrée avec le produit. Les avis et fiches de sites tiers restent des liens de recherche, réglés dans la liste « Liens vers des sites tiers ».</Tip>
            <P>Le réglage <Code>notice_medias_actif</Code> coupe l'affichage au portail sans toucher aux données.</P>

            <H3>Enrichissement externe de la fiche notice</H3>
            <P>La fiche notice publique peut afficher des <strong>contenus externes</strong> en complément des données du catalogue :</P>
            <Ul>
              <Li><strong>Biographie de l'auteur</strong> : extrait Wikipédia (recherché à partir de l'auteur en zone 700/200$f), avec vignette et lien vers la source.</Li>
              <Li><strong>Quatrième de couverture / résumé</strong> : via Google Books (par ISBN, zone 010$a). Affiché uniquement si la notice n'a pas déjà un résumé local (330/520).</Li>
              <Li><strong>Bande-annonce</strong> : lecteur vidéo embarqué (oEmbed) pour toute URL <Code>YouTube</Code>, <Code>Dailymotion</Code> ou <Code>Vimeo</Code> présente dans une zone <Code>856$u</Code> de la notice.</Li>
            </Ul>
            <H4>Activation</H4>
            <Ul>
              <Li><Badge>Administration → Paramètres</Badge> : passer <Code>enrichissement_actif</Code> à <Code>1</Code> (administrateur général). Désactivé par défaut.</Li>
              <Li>Chaque source est désactivable indépendamment : <Code>enrich_wikipedia</Code>, <Code>enrich_google_books</Code>, <Code>enrich_oembed</Code>.</Li>
              <Li>Pour proposer une bande-annonce : ajouter l'URL de la vidéo dans une zone <Code>856$u</Code> de la notice (catalogage).</Li>
            </Ul>
            <Note>Les contenus externes sont mis en cache côté serveur (table <Code>enrichissement_cache</Code>) : les services tiers ne sont pas sollicités à chaque consultation. Si une source ne répond pas ou n'a rien, le bloc correspondant est simplement masqué.</Note>

            <H3>Documents « en commande »</H3>
            <P>Le catalogue public peut signaler qu'un document est <strong>en cours d'acquisition</strong> : un badge <strong>« En commande »</strong> apparaît sur la fiche notice et dans les résultats de recherche dès qu'une ligne de commande <em>en attente</em> existe pour la notice (commande au statut <em>envoyée</em> ou <em>partielle</em>). Cela permet à l'usager de repérer les nouveautés à venir et de les réserver en amont.</P>
            <P>Activation : <Badge>Administration → Acquisitions</Badge>, cocher <strong>Signaler les titres en commande au portail</strong> (désactivé par défaut). Le statut bascule automatiquement à la réception (la ligne passe <em>reçue</em>, l'exemplaire est créé).</P>

            <H3>Invitation à reformuler</H3>
            <P>Lorsqu'une recherche publique ramène un volume de résultats élevé, un bandeau invite l'usager à affiner (filtres, type de document, mots supplémentaires). Le seuil est commun à l'interface professionnelle (<Code>recherche_seuil_reformulation</Code>).</P>

            <H3>Vue UNIMARC de la notice</H3>
            <P>La fiche notice publique propose un bouton <Badge>Voir la notice UNIMARC</Badge> qui déplie la notice au <strong>format UNIMARC</strong> (zones, indicateurs, sous-zones), utile aux usagers avertis et aux professionnels d'autres établissements. Activable par <Code>catalogue_public_vue_unimarc</Code> (activé par défaut).</P>

            <H3>Envoi d'une notice par courriel</H3>
            <P>Depuis la fiche notice publique, le bouton <Badge>Envoyer par courriel</Badge> permet à un visiteur de s'adresser ou d'adresser à un tiers la notice (titre, auteur, ISBD, lien), avec message libre. La fonction est limitée en débit (anti-abus) et activable par <Code>catalogue_public_envoi_mail</Code> (activé par défaut). Côté professionnel, l'envoi est disponible sur la sélection de résultats du catalogue.</P>

            <H3>Regroupement par œuvre (FRBRisation à l'affichage)</H3>
            <P>Le catalogue public regroupe les différentes <strong>manifestations d'une même œuvre</strong> (éditions, rééditions, supports, traductions) sous une seule entrée dans les résultats. La liste affiche alors un badge <Badge>N éditions</Badge> et la fiche notice propose un bloc <strong>« Autres éditions de cette œuvre »</strong> renvoyant vers chacune. Cela répond à l'esprit de la transition bibliographique sans modifier le modèle de données : le stockage reste <strong>UNIMARC</strong>.</P>
            <Ul>
              <Li>Le regroupement s'appuie sur une <strong>clé d'œuvre</strong> calculée à l'indexation, dérivée de l'<strong>auteur</strong> (forme retenue de l'autorité de préférence) et du <strong>titre uniforme</strong> (zone UNIMARC <Code>500</Code>) ou, à défaut, du <strong>titre propre</strong> (zone <Code>200</Code>), normalisés (sans accents, articles initiaux retirés).</Li>
              <Li>Quand un <strong>titre uniforme commun</strong> est présent, les <strong>traductions</strong> d'une même œuvre se regroupent (ex. une VF et sa traduction se retrouvent sous la même œuvre).</Li>
              <Li><strong>Prudence intégrée</strong> : sans auteur ET titre exploitables, la notice n'est pas regroupée (elle reste affichée seule). Mieux vaut sous-regrouper que rapprocher à tort deux œuvres distinctes.</Li>
            </Ul>
            <Tip>La qualité du regroupement dépend de la richesse des données (titres uniformes, autorités liées) : elle est optimale sur un catalogue dérivé de la BnF. Les clés d'œuvre se recalculent à chaque <strong>réindexation</strong>.</Tip>
            <P>Techniquement : la clé est portée par le champ <Code>work_key</Code> de l'index Meilisearch ; le regroupement est appliqué à la recherche publique (paramètre <Code>regrouper</Code>, activé par défaut) et l'endpoint <Code>/api/public/catalogue/oeuvre/&#123;work_key&#125;</Code> liste toutes les éditions d'une œuvre.</P>
          </>
        ),
      },
      {
        id: 'transition-bibliographique', title: 'Transition bibliographique : RDA-FR et LRM',
        content: (
          <>
            <H2>Cataloguer selon RDA-FR et le modèle LRM</H2>
            <P>Le modèle LRM distingue quatre niveaux. L'<strong>œuvre</strong> est la création intellectuelle, un roman par exemple. L'<strong>expression</strong> en est une réalisation : le texte original en français, sa traduction anglaise, une version abrégée. La <strong>manifestation</strong> est l'édition publiée, que décrit la notice. L'<strong>item</strong> est l'exemplaire. Le catalogue reste en UNIMARC : la notice garde sa description, et l'œuvre et l'expression deviennent des autorités Titre uniforme reliées à elle.</P>

            <H3>Accès</H3>
            <P>Onglet <Badge>Œuvre</Badge> de l'éditeur de notice. Relier une notice demande le droit de catalogage ; consulter l'onglet est ouvert à tout agent.</P>

            <H3>Relier une notice à son œuvre et à son expression</H3>
            <Ol>
              <Li>Cherchez l'œuvre par son titre ou son auteur. La liste donne, pour chaque œuvre, le nombre de notices qui la matérialisent et d'expressions déjà décrites.</Li>
              <Li>À défaut, décrivez l'œuvre : titre, auteur sous la forme « Nom, Prénom », date et forme. Laissez l'auteur vide pour une œuvre anonyme. Une œuvre de même forme déjà présente est réemployée, sans doublon.</Li>
              <Li>Choisissez une expression existante de l'œuvre, ou décrivez-en une : langue en code ISO 639-2 (<Code>fre</Code>, <Code>eng</Code>), type de contenu, version, date. Une expression se distingue au moins par l'un de ces éléments.</Li>
              <Li>Cliquez sur <strong>Relier la notice</strong>. Le SIGB enregistre le lien et écrit les points d'accès dans la notice.</Li>
            </Ol>

            <H3>Points d'accès écrits dans la notice</H3>
            <Ul>
              <Li>Œuvre à auteur : zone <Code>576</Code> (nom-titre de l'œuvre) et, si l'expression est précisée, <Code>577</Code> (nom-titre de l'expression, langue en <Code>$m</Code>, version en <Code>$q</Code>).</Li>
              <Li>Œuvre anonyme : zones <Code>506</Code> et <Code>507</Code>, de même contenu sans le nom.</Li>
              <Li>Chaque zone porte le numéro de l'autorité en <Code>$3</Code> et le code <Code>lrm</Code> en <Code>$2</Code>. Relier de nouveau la notice remplace ces zones sans les doubler ; les autres zones 5xx, saisies à la main, restent intactes.</Li>
            </Ul>

            <H3>Les autres éléments RDA-FR en UNIMARC</H3>
            <Ul>
              <Li><Code>181</Code>, <Code>182</Code>, <Code>183</Code> : type de contenu, de médiation et de support. Le bouton <Badge>RDA</Badge> de l'éditeur les déduit du type de notice, d'après la correspondance réglée à l'écran des réglages du catalogue et les listes <Code>rdacontent</Code>, <Code>rdamedia</Code> et <Code>RDAfrCarrier</Code>.</Li>
              <Li><Code>214</Code> : mention de production, de publication, de distribution, de fabrication ou de copyright, la fonction en second indicateur. Elle remplace la 210 dans une notice RDA-FR.</Li>
              <Li><Code>500</Code> : titre uniforme, langue de l'expression en <Code>$m</Code> et version en <Code>$q</Code>, comme l'UNIMARC le prévoit.</Li>
              <Li>Autorités : zones <Code>231</Code> (titre d'une œuvre) et <Code>232</Code> (titre d'une expression) proposées dans l'éditeur des autorités Titre uniforme.</Li>
            </Ul>

            <H3>Ce que l'on voit</H3>
            <P>L'onglet affiche l'arbre de l'œuvre : ses expressions et, sous chacune, les notices qui la matérialisent avec leur nombre d'exemplaires. Au catalogue public, le regroupement par œuvre range ces notices ensemble, la traduction avec l'original. Une notice reliée ici garde son rattachement quand le regroupement est recalculé : seul le lien déduit du titre et de l'auteur suit les règles de regroupement.</P>

            <H3>Reprise</H3>
            <P>Les œuvres et expressions d'une base PMB arrivent par la reprise avec les mêmes entités et les mêmes liens : voir le chapitre de la reprise des données, section « Œuvres et expressions ».</P>

            <H3>Limites</H3>
            <P>Le SIGB ne déduit pas une expression que la notice ne décrit pas : une notice sans indication de langue ou de version reste rattachée à l'œuvre seule, avec la mention « expression non précisée ». Les autorités d'œuvre de la BnF et d'IdRef se récupèrent comme les autres autorités, et l'onglet les réemploie dès qu'elles portent la même forme.</P>

            <H3>Référence technique</H3>
            <Ul>
              <Li><Code>GET/PUT/DELETE /api/catalogue/notices/{'{id}'}/lrm</Code>, <Code>GET /api/catalogue/oeuvres?q=</Code>, <Code>GET /api/catalogue/oeuvres/{'{id}'}</Code>.</Li>
              <Li>Colonnes <Code>autorites.entite_lrm</Code> (<Code>oeuvre</Code> ou <Code>expression</Code>), <Code>oeuvre_id</Code>, <Code>langue_expression</Code>, <Code>forme_oeuvre</Code>, <Code>version_expression</Code>, <Code>date_oeuvre</Code> ; <Code>notice_oeuvre.expression_id</Code>.</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'regroupement-oeuvres', title: 'Régler le regroupement par œuvre',
        content: (
          <>
            <H2>Régler le regroupement des éditions sous une œuvre</H2>
            <P>Le catalogue public rassemble sous une seule entrée les différentes éditions d'un même texte. Une bibliothèque qui possède quatre tirages des <em>Misérables</em> montre au lecteur une ligne portant le badge <Badge>4 éditions</Badge> plutôt que quatre lignes presque identiques qui occupent tout l'écran de résultats. Ce rapprochement repose sur une clé calculée à l'indexation, dérivée de l'auteur et du titre. La question n'est pas de savoir s'il faut regrouper, mais jusqu'où : deux catalogues n'ont ni la même richesse de titres uniformes, ni les mêmes habitudes de catalogage, ni les mêmes provenances de notices. C'est pourquoi les règles se règlent depuis <Badge>Administration → Regroupement par œuvre</Badge> au lieu d'être fixées dans le programme.</P>

            <H3>Ce que fait chaque règle</H3>
            <Ul>
              <Li><strong>Regrouper les éditions au catalogue public</strong> : l'interrupteur général. Décoché, chaque notice s'affiche seule dans les résultats, comme dans un catalogue qui ignore le modèle. C'est le réglage d'une bibliothèque dont le catalogue vient d'une reprise et dont les données ne sont pas encore assez sûres pour supporter un rapprochement.</Li>
              <Li><strong>Faire primer le titre uniforme sur le titre propre</strong> : le titre uniforme de la zone <Code>500</Code> est le point d'accès qui rapproche une traduction de son original : <em>Le Seigneur des Anneaux</em> et <em>The Lord of the Rings</em> se retrouvent sous la même œuvre quand les deux notices portent le même titre uniforme. Sans lui, c'est le titre propre de la zone <Code>200</Code> qui sert : les deux versions restent alors séparées.</Li>
              <Li><strong>Exiger un auteur pour regrouper</strong> : règle de prudence. Une notice sans point d'accès auteur reste seule plutôt que de rejoindre un groupe hasardeux : deux <em>Anthologie</em> sans auteur n'ont aucune raison de décrire le même texte. Les fonds de littérature ancienne, où l'œuvre se cite par son titre, sont le cas où l'on décoche.</Li>
              <Li><strong>Retirer les articles initiaux avant comparaison</strong> : « Le Petit Prince » et « Petit Prince » deviennent alors le même titre. Les articles français, anglais, allemands, espagnols et italiens sont couverts. La règle sert surtout aux catalogues où l'article a été traité de façon inégale d'un import à l'autre.</Li>
            </Ul>

            <H3>La provenance des notices</H3>
            <P>La provenance est l'agence de catalogage inscrite en zone <Code>801$b</Code>. Trois traitements sont possibles. <strong>La provenance ne compte pas</strong> : deux notices décrivant le même texte se regroupent quelle que soit leur origine, ce qui donne le regroupement le plus large et convient à un catalogue homogène. <strong>Regrouper seulement à provenance identique</strong> : chaque réservoir garde ses propres œuvres, réglage d'un réseau qui verse plusieurs catalogues dans une même base et veut d'abord voir ce que chacun contient. <strong>Tenir certaines agences à l'écart</strong> : les agences cochées ne se regroupent qu'avec elles-mêmes, les autres se regroupent entre elles, ce qui isole un lot d'origine douteuse sans pénaliser le reste du catalogue.</P>
            <P>Les agences proposées à la case à cocher ne sont pas saisies à la main : l'écran les lit dans le catalogue et affiche pour chacune le nombre de notices concernées. Demander à un bibliothécaire de deviner l'orthographe exacte que ses imports ont écrite serait la meilleure façon de produire un réglage sans effet.</P>

            <H3>Les types de document écartés</H3>
            <P>Un état de collection ne se regroupe pas. Rassembler des périodiques sous une même œuvre produirait une entrée unique pour des collections distinctes, faisant disparaître des résultats la moitié de ce que la bibliothèque conserve. Le type <Code>periodique</Code> est donc écarté d'origine. Les autres types disponibles se cochent librement selon les habitudes de l'établissement. Un type écarté reste affiché notice par notice, exactement comme avant.</P>

            <H3>Éprouver les règles avant de les enregistrer</H3>
            <P>Sous les réglages, un banc d'essai calcule le regroupement de trois notices d'exemple avec les règles affichées à l'écran, sans rien changer au catalogue. Les lignes qui portent la même pastille se regrouperaient. Les champs sont modifiables : on y colle deux notices réelles dont on se demande si elles devraient se rejoindre, puis la réponse arrive avant d'engager quoi que ce soit.</P>

            <H3>Ce que l'enregistrement déclenche</H3>
            <P>Changer une règle change la clé d'œuvre de tout le catalogue. L'enregistrement dépose donc une demande de réindexation complète dans la file visible sur le même écran ; elle démarre dans la minute et progresse par lots, notice après notice. Le même traitement reconstruit les entités Œuvre du fichier d'autorité, de sorte que l'index de recherche et le fichier d'autorité ne racontent jamais deux histoires différentes. Une notice qu'une nouvelle règle écarte perd son rattachement à une œuvre au lieu de conserver un lien que le catalogue public ne montre plus.</P>
            <Tip>Sur un catalogue de plusieurs centaines de milliers de notices, la réindexation complète se compte en minutes. Elle se déroule en tâche de fond : la recherche continue de répondre pendant ce temps, sur les clés précédentes, puis bascule au fur et à mesure.</Tip>
            <Note>Les réglages sont conservés dans le paramètre <Code>regroupement_oeuvres</Code>, sous forme d'un objet JSON. Une valeur illisible ou hors domaine ne bloque rien : les règles livrées reprennent la main et l'événement est journalisé.</Note>
          </>
        ),
      },
      {
        id: 'opac-recherche-avancee', title: 'Recherche avancée du catalogue public',
        content: (
          <>
            <H2>Recherche avancée du catalogue public</H2>
            <P>La page <Code>/catalogue/recherche-avancee</Code> s'adresse au lecteur qui sait ce qu'il cherche et que la barre de recherche unique ne suffit plus à servir : retrouver les romans d'un auteur parus chez un éditeur précis, isoler un sujet dans une classe de la classification, lister ce qui est empruntable aujourd'hui dans une annexe. Elle reprend, en vocabulaire de lecteur, l'écran professionnel du même nom. Un lien <Badge>Recherche avancée</Badge> la propose sous le formulaire du catalogue public.</P>

            <H3>Composer les critères</H3>
            <P>Chaque ligne associe un index, un opérateur et une valeur. Les index proposés sont : tous les index, titre, auteur, sujet, éditeur, collection, année de publication, ISBN, langue, résumé, indice de classification. Ils nomment des zones UNIMARC que le lecteur n'a pas à connaître : « auteur » interroge ensemble les zones <Code>700</Code>, <Code>701</Code> et <Code>702</Code>, « indice de classification » les zones <Code>676</Code> et <Code>686</Code>.</P>
            <Ul>
              <Li><strong>Opérateurs</strong> : contient, est exactement, commence par, finit par, ne contient pas.</Li>
              <Li><strong>Ajouter un critère</strong> répète la ligne autant de fois que nécessaire ; la corbeille en fin de ligne la retire, le dernier critère restant toujours en place.</Li>
              <Li><strong>Combinaison</strong> : « tous les critères (ET) » ou « au moins un critère (OU) ». Le mot ET ou OU s'affiche devant chaque ligne à partir de la deuxième, pour que la lecture du formulaire dise ce que fera la recherche.</Li>
            </Ul>

            <H3>Les guillemets et l'astérisque priment sur la liste déroulante</H3>
            <P>Une valeur encadrée de guillemets est cherchée telle quelle, quel que soit l'opérateur choisi. Un astérisque en fin de mot tronque à droite (<Code>litté*</Code>), en début de mot tronque à gauche, aux deux bouts revient à « contient », au milieu d'un mot devient un motif. Ces conventions viennent des moteurs grand public et le lecteur les emploie sans y penser : la liste déroulante s'efface devant elles plutôt que de produire un résultat contraire à ce qui a été tapé.</P>

            <H3>Où chercher</H3>
            <Ul>
              <Li><strong>Bibliothèque</strong>, <strong>localisation</strong> et <strong>type de document</strong> : listes alimentées par <Code>/api/public/catalogue/avance/referentiels</Code>, qui ne propose que les valeurs réellement présentes sur des exemplaires non désherbés.</Li>
              <Li><strong>Indice de classification</strong> : champ libre appliqué en « commence par » : <Code>84</Code> ramène 840, 843 et leurs subdivisions.</Li>
              <Li><strong>Documents empruntables et disponibles seulement</strong> : case à cocher qui exige à la fois le statut disponible et le prêt autorisé sur l'exemplaire.</Li>
            </Ul>

            <H4>Activation</H4>
            <P>Aucun paramètre n'est à basculer : la page est ouverte dès que le catalogue public l'est et la route <Code>GET /api/public/catalogue/avance</Code> répond sans authentification. Ce que l'administrateur règle, ce sont les listes déroulantes : <Badge>Administration → Sites</Badge> pour les bibliothèques, seuls les sites actifs étant proposés ; la localisation et le type de document saisis sur les exemplaires en <Badge>Catalogage → Exemplaires</Badge> ; <Badge>Administration → Types de document</Badge> pour les intitulés affichés. Une localisation jamais saisie n'apparaît dans aucune liste.</P>

            <H3>Ce que la page produit</H3>
            <P>Toute la requête est portée par l'adresse de la page : chaque critère y figure sous la forme <Code>c=index~operateur~valeur</Code>, à côté de la combinaison, des filtres et du numéro de page. Le lecteur met la page en favori, l'envoie par courriel, revient en arrière : le formulaire se repose sur ses critères à chaque fois. Un agent de renseignement peut ainsi préparer une recherche et en transmettre l'adresse. Les résultats s'affichent par vingt, avec couverture, type de document, disponibilité et les trois premières localisations d'exemplaires, sous un rappel des critères effectivement retenus par le serveur.</P>

            <H3>Pièges et cas limites</H3>
            <Ul>
              <Li>« Ne contient pas » s'applique en dernier, comme un retrait sur le résultat des autres critères : choisir OU ne le transforme pas en alternative.</Li>
              <Li>Une recherche faite uniquement d'exclusions part de tout le catalogue validé, elle est donc large et lente.</Li>
              <Li>L'index « tous les index » cherche dans toutes les sous-zones, mais toujours en « contient » : un autre opérateur reste sans effet sur lui.</Li>
              <Li>Dès qu'un filtre porte sur les exemplaires, une notice sans exemplaire ne remonte plus.</Li>
              <Li>Un critère laissé vide est ignoré et, sans aucun critère ni filtre, la page attend sans interroger le serveur.</Li>
            </Ul>
            <Note>Seules les notices au statut <em>validé</em> sont renvoyées : un brouillon de catalogage ne remonte jamais au public. La route est par ailleurs limitée à soixante appels par minute et par adresse ; une classe entière derrière la même sortie réseau peut l'atteindre, le message « la recherche n'a pas abouti » invitant alors à relancer.</Note>
          </>
        ),
      },
      {
        id: 'partage-notice', title: 'Partage d\'une notice',
        content: (
          <>
            <H2>Partage d'une notice du catalogue public</H2>
            <P>En bas de chaque fiche notice publique, un bloc permet au lecteur d'emporter la référence : afficher un code QR, copier l'adresse de la notice, la publier sur les réseaux de la bibliothèque, enregistrer le code en image. Il sert d'abord au lecteur en salle qui veut passer de l'écran du catalogue à son téléphone sans recopier une adresse, ensuite au bibliothécaire qui prépare un signet, une affichette de rayon ou une table thématique où chaque document renvoie à sa notice.</P>

            <H3>Où le trouver</H3>
            <P>Sur la fiche notice du catalogue public, <Code>/catalogue/123</Code>, sous les autres outils de la notice (envoi par courriel, vue UNIMARC). Le bloc est toujours présent : il ne dépend d'aucune donnée de la notice.</P>

            <H3>Le code QR</H3>
            <Ul>
              <Li>Un bouton affiche et masque le code, avec <Code>aria-expanded</Code> pour les technologies d'assistance.</Li>
              <Li>Le code est dessiné dans un canevas de 160 pixels, correction d'erreur de niveau M, marge de deux modules : les proportions qui se lisent depuis un signet imprimé comme depuis un écran.</Li>
              <Li>L'adresse encodée est écrite en toutes lettres sous le code : elle reste lisible et sélectionnable.</Li>
              <Li><strong>Enregistrer le code QR en image</strong> télécharge un PNG nommé <Code>notice-123-code-qr.png</Code>, prêt à coller dans une affichette.</Li>
            </Ul>

            <H3>Aucune requête ne part vers un domaine tiers</H3>
            <P>Le code est calculé dans le navigateur par une bibliothèque livrée avec l'application, jamais demandé à un service de génération d'images en ligne. À l'affichage de la fiche, rien n'est adressé à Facebook, à X ni à aucun autre réseau : les boutons sont de simples liens et le navigateur du lecteur ne joint la plateforme qu'au moment où il clique. L'adresse du lecteur n'est donc communiquée à personne tant qu'il ne partage rien.</P>

            <H3>Les boutons de réseaux sociaux</H3>
            <P>Un bouton n'apparaît que si l'établissement a déclaré le compte correspondant : la bibliothèque ne propose pas de partager sur un réseau où elle n'est pas présente. Six plateformes produisent un bouton : Facebook, X, LinkedIn, Pinterest, Bluesky et Mastodon. Pour Mastodon, l'instance de partage est déduite de l'adresse du compte déclaré, puisque le réseau est fait d'instances indépendantes.</P>
            <Note>Instagram et YouTube ne produisent aucun bouton, même lorsque les comptes sont renseignés : ces deux plateformes n'offrent pas de partage d'un lien depuis une page web. Mieux vaut ne rien afficher qu'un bouton qui ne ferait rien. Les comptes restent utiles : ils alimentent le pied de page du site public.</Note>

            <H4>Activation</H4>
            <P><Badge>Administration → Personnalisation</Badge> (<Code>/admin/personnalisation</Code>), section <strong>Réseaux sociaux</strong> : renseigner l'URL de chaque compte. Les valeurs sont stockées dans <Code>parametres_globaux</Code> sous les clés <Code>social_facebook</Code>, <Code>social_x</Code>, <Code>social_linkedin</Code>, <Code>social_pinterest</Code>, <Code>social_mastodon</Code>, <Code>social_bluesky</Code> et exposées par <Code>GET /api/public/params</Code>. Le même réglage alimente le pied de page et les boutons de partage : rien à tenir à jour deux fois. Vider un champ retire le bouton. Le code QR et la copie de l'adresse ne se règlent pas et restent disponibles en toutes circonstances.</P>

            <H3>Pièges et cas limites</H3>
            <Ul>
              <Li><strong>Mastodon</strong> : déclarer l'adresse complète du compte, par exemple <Code>https://mastodon.social/@bibliotheque</Code>. Une valeur qui n'est pas une URL analysable ne permet pas de deviner l'instance et le bouton disparaît.</Li>
              <Li><strong>L'adresse partagée est stable</strong> : elle repart de la route de la notice et non de l'adresse courante, qui porte les critères de recherche. Le destinataire reçoit la notice, pas la recherche qui y menait.</Li>
              <Li><strong>Le nom de domaine est celui que voit le navigateur</strong> : un lecteur qui consulte le catalogue par une adresse interne obtient un code QR portant cette adresse, inutilisable depuis l'extérieur. À vérifier lors des recettes faites sur un poste du réseau.</Li>
              <Li><strong>La copie exige une connexion sécurisée</strong> : hors HTTPS, le navigateur refuse le presse-papiers. Le panneau du code s'ouvre alors de lui-même et l'adresse écrite sous le code reste sélectionnable à la main.</Li>
              <Li><strong>Le partage suppose un compte</strong> : le lecteur arrive sur la page de publication de la plateforme, qui lui demande de se connecter s'il ne l'est pas.</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'preinscription', title: 'Inscription en ligne',
        content: (
          <>
            <H2>(Pré)inscription en ligne d'un nouvel usager</H2>
            <P>Un visiteur peut demander son inscription depuis le portail public (page <Code>/preinscription</Code>, accessible aussi via « Pas encore inscrit ? » sur l'écran de connexion). La demande n'est <strong>pas</strong> une inscription immédiate : elle crée une <strong>demande à valider</strong> par un agent, qui garde la main sur l'attribution de la carte.</P>
            <H3>Parcours</H3>
            <Ul>
              <Li><strong>Usager</strong> : remplit le formulaire (identité, coordonnées, bibliothèque de rattachement souhaitée, message). Un anti-spam (honeypot) protège le formulaire.</Li>
              <Li><strong>Agent</strong> : <Badge>Administration → Demandes d'inscription</Badge> liste les demandes <em>en attente</em>. « Valider » crée le véritable usager (numéro de carte attribué automatiquement) et bascule la demande en <em>validée</em> ; « Rejeter » consigne un motif.</Li>
              <Li>La validation réutilise exactement le circuit d'inscription standard (types d'abonnement, etc.) : l'usager créé est immédiatement opérationnel.</Li>
            </Ul>
            <H4>Activation</H4>
            <P><Badge>Administration → Paramètres</Badge> : passer <Code>preinscription_active</Code> à <Code>1</Code>. Désactivé par défaut ; tant qu'il vaut <Code>0</Code>, la page publique affiche « inscription en ligne non disponible ». Les écrans back-office exigent la permission module <strong>usagers</strong>.</P>
            <Note>Aucune carte n'est délivrée sans action humaine : l'agent valide chaque demande. Le numéro de carte attribué est affiché à la validation (à communiquer à l'usager).</Note>
          </>
        ),
      },
      {
        id: 'clique-collecte', title: 'Clique & Collecte (créneau de retrait)',
        content: (
          <>
            <H2>Clique &amp; Collecte : créneau de retrait</H2>
            <P>Lorsqu'une réservation devient <strong>disponible</strong> sur son site de retrait, l'usager peut choisir un <strong>créneau horaire</strong> pour venir la chercher, depuis son espace <Badge>Mon compte → Réservations</Badge>. Les créneaux proposés sont calculés automatiquement à partir des <strong>horaires d'ouverture du site</strong> (plages matin/après-midi gérées), en excluant les <strong>fermetures exceptionnelles</strong>, jusqu'à la date d'expiration de la mise à disposition.</P>
            <H3>Fonctionnement</H3>
            <Ul>
              <Li>Créneaux de 30 minutes générés sur les jours d'ouverture à venir (les créneaux déjà passés dans la journée sont masqués).</Li>
              <Li>Le créneau choisi est enregistré sur la réservation et visible par l'usager (« Retrait prévu le… ») comme par les agents.</Li>
              <Li>L'usager peut modifier son créneau tant que la réservation est disponible.</Li>
            </Ul>
            <H4>Activation</H4>
            <P><Badge>Administration → Paramètres</Badge> : passer <Code>cc_creneau_actif</Code> à <Code>1</Code>. Désactivé par défaut. Les créneaux dépendent des <strong>horaires des sites</strong> (<Badge>Administration → Horaires</Badge>) : sans horaires saisis pour un site, aucun créneau n'est proposé.</P>
          </>
        ),
      },
      {
        id: 'seo', title: 'Référencement (SEO)',
        content: (
          <>
            <H2>Référencement du catalogue public (SEO)</H2>
            <P>Le portail est une application monopage (SPA). Pour le rendre indexable par les moteurs de recherche et afficher des aperçus corrects sur les réseaux sociaux, QuadriSIGB applique du <strong>« dynamic rendering »</strong> : les visiteurs reçoivent l'application interactive, les <strong>robots d'indexation reçoivent une version pré-rendue côté serveur</strong> (titre, description, OpenGraph, données structurées). Pas de réécriture en SSR complet.</P>
            <H3>Ce qui est fourni</H3>
            <Ul>
              <Li><strong>sitemap.xml</strong> : <Code>/sitemap.xml</Code> est un index qui référence un sitemap statique (accueil, pages CMS publiées, expositions, agenda) et des sous-sitemaps de notices paginés (45 000 URL max chacun, pour passer à l'échelle d'un gros catalogue).</Li>
              <Li><strong>robots.txt</strong> : <Code>/robots.txt</Code> autorise l'indexation du public, interdit <Code>/admin</Code> et <Code>/mon-compte</Code>, et pointe vers le sitemap.</Li>
              <Li><strong>Prérendu pour robots</strong> : pour une notice, une page CMS, une exposition ou l'accueil, le serveur renvoie un HTML avec <Code>&lt;title&gt;</Code>, meta description, balises <strong>OpenGraph/Twitter</strong> et <strong>JSON-LD schéma.org</strong> (<Code>Book</Code> pour une notice, <Code>Library</Code> pour l'accueil), plus le contenu clé (titre, auteur, résumé) : donc indexable et partageable.</Li>
            </Ul>
            <H3>Fonctionnement &amp; déploiement</H3>
            <Ul>
              <Li>nginx détecte les user-agents de robots (Googlebot, Bingbot, facebookexternalhit, Twitterbot…) et les route vers <Code>/api/seo/render?path=…</Code> ; les humains reçoivent la SPA inchangée.</Li>
              <Li>Les URL absolues (sitemap, canonical, OpenGraph) utilisent la variable d'environnement <Code>PUBLIC_BASE_URL</Code> (ou, à défaut, l'en-tête <Code>Host</Code> transmis par le proxy). <strong>La renseigner au déploiement</strong> pour des URL correctes.</Li>
            </Ul>
            <Note>À la mise en service : déclarer le sitemap dans la Search Console du moteur, et vérifier <Code>/robots.txt</Code> + <Code>/sitemap.xml</Code>. Le prérendu se teste en simulant un user-agent de robot (ex. <Code>curl -A googlebot https://…/catalogue/123</Code>).</Note>
          </>
        ),
      },
      {
        id: 'comptage-entrees', title: 'Comptage des entrées',
        content: (
          <>
            <H2>Comptage des entrées : saisie manuelle</H2>
            <P>Accessible via <Badge>Administration → Comptage des entrées</Badge> (<Code>/admin/comptage-entrees</Code>). L'admin saisit, par site et par jour, le nombre d'entrées physiques observées en bibliothèque. Alimente le rapport mensuel (KPI « Entrées ») et prépare les analyses de fréquentation × météo à venir.</P>
            <Tip>À ne pas confondre avec <Code>/frequentation</Code> qui désigne la fréquentation du <strong>site web</strong> (Matomo). Ici on parle des passages physiques en bibliothèque.</Tip>

            <H3>Pourquoi la saisie manuelle d'abord</H3>
            <Ul>
              <Li>Couvre 100 % des bibliothèques immédiatement, y compris celles qui comptent encore au clicker</Li>
              <Li>Zéro dépendance à un fournisseur de portique (Nedap, Bibliotheca, Envisionware…) dont les formats d'export sont hétérogènes et rarement documentés</Li>
              <Li>Les futurs connecteurs natifs (API Bibliotheca, import CSV d'un fournisseur spécifique) écriront dans la même table : la saisie manuelle reste le fallback de tous les cas</Li>
            </Ul>

            <H3>UX</H3>
            <Ul>
              <Li><strong>Calendrier mensuel</strong> : une case par jour, navigation mois précédent / suivant</Li>
              <Li><strong>Scope par site obligatoire</strong> : les compteurs sont physiquement localisés. Sélecteur en haut, un site à la fois</Li>
              <Li><strong>Cases modifiées</strong> mises en évidence jusqu'à l'enregistrement (bordure primaire)</Li>
              <Li><strong>Total mensuel et couverture</strong> (nombre de jours saisis) affichés en haut</Li>
              <Li><strong>Import CSV minimaliste</strong> : format <Code>date;nb_entrees</Code> (ou virgule), dates ISO ou JJ/MM/AAAA, en-tête optionnelle. Les lignes illisibles sont signalées mais n'arrêtent pas l'import</Li>
            </Ul>

            <H3>Intégration dans le rapport mensuel</H3>
            <P>Le rapport mensuel PDF (voir section dédiée) détecte automatiquement si des entrées ont été saisies sur le mois et les affiche comme KPI « Entrées » avec la comparaison pluriannuelle standard. Le KPI n'apparaît que si des données existent : rien à configurer.</P>

            <H3>Technique</H3>
            <Ul>
              <Li>Table <Code>entrees_quotidiennes (site_id, date, nb, saisie_par, saisie_le, notes)</Code>, PK composite (site_id, date)</Li>
              <Li>Endpoints <Code>GET/PUT /api/frequentation</Code>, <Code>POST /api/frequentation/import-csv</Code>, <Code>GET /api/frequentation/recap</Code></Li>
              <Li>Upsert atomique : refaire une saisie écrase la précédente, aucun doublon possible</Li>
              <Li>Suppression possible via <Code>DELETE /api/frequentation/:site_id/:date</Code></Li>
            </Ul>

            <H3>V2 à venir</H3>
            <Ul>
              <Li>Connecteur natif Bibliotheca quand l'API sera disponible (intégration écosystème)</Li>
              <Li>Analyse fréquentation × météo (Open-Meteo) dès que 24 mois de données cumulés</Li>
              <Li>Ratio prêts / entrées (taux de conversion) comme nouveau KPI dans le rapport</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'rapports-mensuels', title: 'Rapports statistiques mensuels',
        content: (
          <>
            <H2>Rapports statistiques mensuels (PDF auto)</H2>
            <P>Accessible via <Badge>Administration → Rapports mensuels</Badge> (<Code>/admin/rapports</Code>). L'admin choisit un mois et une année, clique sur <Badge>Télécharger le rapport</Badge>, et récupère un PDF prêt à circuler (conseil municipal, DAC, direction).</P>

            <H3>Contenu du PDF</H3>
            <Ul>
              <Li><strong>Chiffres-clés</strong> : prêts, retours, inscriptions, réservations, avec comparaison au même mois de l'année précédente</Li>
              <Li><strong>Chiffre du mois</strong> détecté automatiquement (indicateur avec le plus gros écart à N-1)</Li>
              <Li><strong>Ventilation par section</strong> physique de la bibliothèque</Li>
              <Li><strong>Ventilation par type de document</strong> (romans, BD, DVD, jeunesse, etc.)</Li>
              <Li><strong>Ventilation par site</strong> si le réseau en compte plusieurs (rapport réseau uniquement)</Li>
              <Li><strong>Entrées physiques</strong> si la fréquentation est saisie (voir module dédié)</Li>
              <Li><strong>Graphique d'évolution</strong> sur 12 mois glissants (prêts et retours)</Li>
              <Li><strong>Comparaison sur 3 années précédentes</strong> (N, N-1, N-2, N-3) dans les cartes KPI et les tableaux</Li>
              <Li><strong>Scope réseau ou par site</strong> : un sélecteur « Périmètre » en haut de la page permet soit le rapport consolidé du réseau complet, soit un rapport dédié à une bibliothèque du réseau</Li>
              <Li><strong>Couleurs du client</strong> : le PDF reprend la couleur primaire définie dans la personnalisation graphique du catalogue public</Li>
            </Ul>

            <H3>Parti pris produit</H3>
            <P>Le rapport est un <strong>document</strong>, pas un tableau de bord interactif. Il est fait pour être imprimé, annoté, envoyé par mail, déposé sur une table. Les bibliothécaires aiment tenir les chiffres bruts dans les mains, combien de livres ont été charriés ce mois, et c'est une demande légitime que les SIGB modernes négligent à tort au profit de dashboards que personne ne consulte.</P>

            <H3>Technique</H3>
            <Ul>
              <Li>Service <Code>services/rapport_mensuel.py</Code> : calculs KPIs, ventilations, série 12 mois, détection chiffre du mois</Li>
              <Li>Service <Code>services/rapport_mensuel_pdf.py</Code> : génération du PDF avec fpdf2 + matplotlib pour les graphiques (rendus en PNG puis embeddés)</Li>
              <Li>Endpoint <Code>GET /api/rapports/mensuel?annee=X&mois=Y</Code> retourne le PDF directement en téléchargement</Li>
              <Li>Aucun stockage en base : chaque rapport est régénéré à la demande. Avantages : toujours à jour, pas de migration, rejouable après correction de données</Li>
            </Ul>

            <H3>Roadmap V1</H3>
            <Ul>
              <Li>Décomposition STL / MSTL pour désaisonnaliser et séparer saisonnalité hebdo + annuelle du vrai mouvement</Li>
              <Li>Détection d'anomalies par z-score sur résidu STL, avec contextualisation</Li>
              <Li>Commentaires narratifs automatiques par templates paramétrés</Li>
              <Li>Focus thématique tournant (désherbage / acquisitions / usagers sur rotation)</Li>
              <Li>Programmation automatique (envoi par mail le 1er du mois à une liste configurable)</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'pilotage-fonds', title: 'Pilotage du fonds (Erlang-C)',
        content: (
          <>
            <H2>Pilotage du fonds par théorie des files d'attente</H2>
            <P>Troisième brique de la suite quantitative, accessible via <Badge>Administration → Pilotage du fonds</Badge> (<Code>/admin/pilotage-fonds</Code>). Répond à une question simple que les SIGB classiques traitent à l'estime : <em>combien d'exemplaires acheter pour qu'au plus X % des demandes attendent plus de Y jours ?</em></P>

            <H3>Simulateur libre</H3>
            <P>L'acheteur saisit une estimation de la demande anticipée (emprunts par mois) et obtient immédiatement la courbe de la file d'attente pour c = 1 à 10+ exemplaires, avec :</P>
            <Ul>
              <Li>Taux d'utilisation ρ de chaque exemplaire (attention si &gt; 85 %)</Li>
              <Li>Probabilité qu'une demande attende</Li>
              <Li>Probabilité qu'elle attende plus que le seuil</Li>
              <Li>Attente moyenne en jours</Li>
            </Ul>
            <P>La recommandation se met en évidence : plus petit c qui satisfait la contrainte.</P>

            <H3>Audit du fonds</H3>
            <P>Parcours automatique des notices actives : comparaison entre leur dotation actuelle et la dotation Erlang-C recommandée, basée sur la demande observée sur les 6 derniers mois. Trois verdicts :</P>
            <Ul>
              <Li><strong>Sous-doté</strong> : dotation insuffisante → queue de résa chronique. Titres à compléter en priorité.</Li>
              <Li><strong>Sur-doté</strong> : plus d'exemplaires que nécessaire → exemplaires dormants. Candidats à la rotation inter-sites ou au désherbage.</Li>
              <Li><strong>Saturé</strong> : λ ≥ cμ, la file diverge. Situation à corriger d'urgence.</Li>
            </Ul>

            <H3>Technique</H3>
            <Ul>
              <Li>Service <Code>services/erlang_c.py</Code> : formule Erlang-C standard (file M/M/c), pure Python</Li>
              <Li>Estimation de λ à partir des prêts observés sur une fenêtre glissante</Li>
              <Li>Estimation de μ dérivée des percentiles de durée de prêt par type_doc (réutilise le service <Code>reservation_delay</Code>)</Li>
              <Li>Endpoints : <Code>POST /simuler</Code>, <Code>GET /notice/:id</Code>, <Code>GET /audit</Code></Li>
            </Ul>

            <H3>Hypothèses du modèle</H3>
            <P>La formule Erlang-C suppose des arrivées poissoniennes indépendantes et des durées de service exponentielles. Approximation réaliste pour un comportement agrégé sur plusieurs semaines, mais sous-estime les pics saisonniers ou les effets de mode (nouveautés). Le modèle est donc un <em>guide décisionnel</em>, pas un oracle.</P>
            <Tip>Argument commercial fort : les SIGB classiques arbitrent « on double si ça marche ». Ici l'acquéreur peut défendre sa décision au conseil d'administration avec une formule de file d'attente standardisée, documentée depuis 50 ans dans les centres d'appels et la logistique.</Tip>
            <H3>Documents sous forte pression de réservations</H3>
            <P>Sous le simulateur et l'audit, une <strong>liste de travail en temps réel</strong> classe les titres dont la file de réservations est la plus tendue, par <strong>pression</strong> (réservations actives ÷ exemplaires réservables). Elle répond à un besoin distinct de l'audit Erlang-C : celui-ci raisonne sur la demande de <em>prêt</em> (tendance sur 6 mois), tandis que cette liste reflète la pression de <em>réservation immédiate</em>.</P>
            <Ul>
              <Li>Filtre « au moins N réservations » ; tri par pression décroissante par défaut, et <strong>colonnes triables</strong> (titre, type, réservations, exemplaires, pression).</Li>
              <Li>Les titres <strong>sans exemplaire réservable</strong> (demande sans offre) remontent en tête.</Li>
              <Li>Chaque ligne renvoie à la notice ; le simulateur ci-dessus chiffre alors le nombre d'exemplaires à acquérir.</Li>
              <Li>Calcul <strong>en direct</strong> (sans index) : la liste reflète immédiatement les réservations satisfaites, annulées ou expirées, sans donnée périmée.</Li>
            </Ul>
            <P>Endpoint <Code>GET /api/pilotage-fonds/pression-reservations</Code>.</P>
          </>
        ),
      },
      {
        id: 'scoring-desherbage', title: 'Scoring probabiliste du désherbage',
        content: (
          <>
            <H2>Scoring probabiliste du désherbage</H2>
            <P>Dans <Badge>Désherbage</Badge>, un second bouton <Badge>Calculer probabilités</Badge> complète le scoring heuristique existant. Il entraîne un modèle RandomForest sur l'historique du fonds et produit, pour chaque exemplaire, une <strong>probabilité de réemprunt à 12 mois</strong>.</P>

            <H3>À quoi ça sert</H3>
            <P>Le scoring heuristique classe sur des règles fixes (âge × nb prêts × dernier emprunt, etc.). Le scoring probabiliste <em>apprend</em> les vrais patterns de réemprunt du fonds : saisonnalité, cycles par cote, comportements par type de document. Certains titres affichent un score heuristique « à désherber » mais une probabilité élevée de revenir (guides de voyage, BD à cycle long), et inversement. Les deux s'utilisent en complément, pas en concurrence.</P>

            <H3>Colonne ajoutée au tableau</H3>
            <Ul>
              <Li>Nouvelle colonne <Badge>P(12m)</Badge> avec barre de progression colorée : vert si le réemprunt est probable (≥ 70 %), rouge si improbable (&lt; 20 %)</Li>
              <Li>Triable : on peut lister les exemplaires par probabilité croissante pour cibler les « vrais morts »</Li>
              <Li>Tooltip explicatif au survol</Li>
            </Ul>

            <H3>Technique</H3>
            <Ul>
              <Li>Service <Code>services/desherbage_predictor.py</Code> : randomForestClassifier de scikit-learn, 150 arbres, max_depth 12, class_weight="balanced"</Li>
              <Li>Features numériques : âge depuis acquisition, nb de prêts cumulés, mois depuis le dernier emprunt, état physique</Li>
              <Li>Features catégorielles : type_doc, premier caractère de la cote, section, site</Li>
              <Li>Entraînement sur une date T = aujourd'hui − 12 mois, label = "au moins un emprunt entre T et aujourd'hui"</Li>
              <Li>AUC évaluée sur un split 80/20, remontée à l'utilisateur lors du calcul</Li>
              <Li>Endpoint <Code>POST /api/desherbage/proba/calculer</Code> réservé aux admins généraux (calcul coûteux)</Li>
              <Li>Résultat persisté dans <Code>desherbage_scores.proba_reemprunt</Code>, restitué dans <Code>GET /api/desherbage/scores</Code></Li>
            </Ul>

            <H3>Prérequis</H3>
            <P>Historique minimal : 200 exemplaires avec au moins 12 mois d'historique et 20 emprunts récents. En dessous, le modèle refuse de s'entraîner plutôt que de produire du bruit.</P>
            <Tip>Zéro dépendance LLM. scikit-learn + numpy suffisent. Les données ne quittent jamais l'instance client.</Tip>
          </>
        ),
      },
      {
        id: 'delai-resa', title: 'Délai de réservation probabiliste',
        content: (
          <>
            <H2>Délai de réservation probabiliste</H2>
            <P>Sur l'espace <Badge>Mon compte → Mes réservations</Badge>, chaque réservation en attente affiche une estimation de délai avant disponibilité, sous la forme d'un intervalle (ex : « Disponible entre 12 et 28 jours, médiane 18 »).</P>

            <H3>Principe</H3>
            <Ul>
              <Li>L'historique des prêts rendus sur les 24 derniers mois est analysé pour calculer la distribution de durée effective par <strong>type de document</strong> (les BD reviennent en 3-5 jours, les romans en 14-18 jours, etc.)</Li>
              <Li>Le délai est estimé à partir de la <strong>position dans la file de réservation</strong>, du nombre d'exemplaires en circulation, et des percentiles p20 / p50 / p80 de la durée de prêt pour ce type</Li>
              <Li>Un indicateur de <strong>confiance</strong> accompagne l'estimation (haute / moyenne / basse selon le volume d'observations)</Li>
            </Ul>

            <H3>Philosophie produit : fibre probabiliste</H3>
            <P>Contrairement aux SIGB classiques qui affichent un rang sec (« 4e sur la liste »), QuadriSIGB montre la distribution réelle : un intervalle plausible avec sa médiane, et signale explicitement la confiance de l'estimation. C'est la première brique d'une <strong>suite quantitative</strong> qui pense en distributions plutôt qu'en valeurs uniques.</P>

            <H3>Technique</H3>
            <Ul>
              <Li>Service <Code>services/reservation_delay.py</Code> : calcul des stats par type_doc (numpy percentiles), fonction <Code>estimate_delay</Code> analytique</Li>
              <Li>Fenêtre d'observation 24 mois, filtre durées aberrantes (&lt; 1 j ou &gt; 180 j)</Li>
              <Li>Minimum 30 observations pour utiliser les stats type_doc-spécifiques, sinon fallback sur la moyenne globale</Li>
              <Li>Endpoint <Code>GET /api/public/mon-compte/reservations</Code> étendu : champs <Code>position_queue</Code> et <Code>delai</Code> ajoutés à chaque réservation</Li>
            </Ul>
            <Tip>Aucune dépendance à un modèle de langue ni à un service externe. scikit-learn et numpy suffisent. Les calculs restent dans l'instance de la collectivité, ce qui fonde l'argument de souveraineté.</Tip>
          </>
        ),
      },
      {
        id: 'personnalisation', title: 'Personnalisation graphique',
        content: (
          <>
            <H2>Personnalisation du site public</H2>
            <P>L'écran <Badge>Administration → Personnalisation</Badge> (<Code>/admin/personnalisation</Code>) permet de paramétrer l'identité visuelle du catalogue public sans toucher au code.</P>

            <H3>Palette de couleurs</H3>
            <Ul>
              <Li><strong>Couleur principale</strong> : appliquée au header, boutons, liens actifs, accents. Color picker + champ hex.</Li>
              <Li><strong>Couleur d'accent</strong> : optionnelle. Si vide, la couleur principale est utilisée.</Li>
              <Li>Les nuances claires et foncées (hover, survols) sont dérivées automatiquement de la couleur principale.</Li>
            </Ul>
            <Tip>Les couleurs sont pilotées par des CSS custom properties injectées au runtime sur <Code>document.documentElement</Code>. Aucun rebuild nécessaire après modification.</Tip>

            <H3>Typographie</H3>
            <Ul>
              <Li>Choix parmi quatre familles installées avec l'application : Inter, Source Sans 3, Lato, Open Sans</Li>
              <Li>Les fichiers de police sont servis par le serveur de l'application : aucune requête ne part vers un domaine tiers, et l'adresse du lecteur n'est communiquée à personne</Li>
              <Li>La famille retenue est appliquée par la variable <Code>--font-sans</Code> ; ajouter une famille suppose d'installer le paquet correspondant</Li>
            </Ul>

            <H3>Identité visuelle</H3>
            <Ul>
              <Li><strong>Logo</strong> : URL d'une image PNG/SVG affichée dans le header</Li>
              <Li><strong>Favicon</strong> : URL d'une icône 32×32 (ou SVG), remplace le favicon par défaut</Li>
              <Li><strong>Bannière d'accueil</strong> : image large affichée en haut de la page d'accueil (optionnel)</Li>
            </Ul>

            <H3>Apparence globale (presets)</H3>
            <P>Trois familles de réglages cohérents entre elles, appliquées immédiatement sur tout le site :</P>
            <Ul>
              <Li><strong>Style des arrondis</strong> : arrondi (12/16/20 px, défaut), Équilibré (8/12/16 px), Net (4/6/8 px)</Li>
              <Li><strong>Intensité des ombres</strong> : douces (défaut, teinte primaire), Marquées (ombres neutres), Aucune (interface plate)</Li>
              <Li><strong>Densité de l'interface</strong> : confortable (16 px, défaut), Compacte (14 px, réduction globale de ~12 %)</Li>
            </Ul>
            <Tip>Les presets sont pilotés par des <Code>data-*</Code> attributes sur <Code>&lt;html&gt;</Code>. Aucun rebuild, aucune duplication CSS : quatre CSS variables suffisent à redéfinir le langage visuel du site.</Tip>

            <H3>Réglages d'origine</H3>
            <P>Bouton <Badge>Réglages d'origine</Badge> en haut de la page : remet tous les paramètres de personnalisation (couleurs, police, logo, favicon, bannière, HTML libres, presets) à leurs valeurs par défaut après confirmation. Utile pour revenir à une base propre avant un export ou un changement de client.</P>

            <H3>Réseaux sociaux</H3>
            <P>Section dédiée dans <Badge>Administration → Personnalisation</Badge> pour renseigner l'URL de la présence en ligne de l'établissement sur les principales plateformes :</P>
            <Ul>
              <Li>Facebook, X (Twitter), Instagram, LinkedIn, YouTube, Pinterest, Mastodon, Bluesky</Li>
              <Li>Un bouton ne s'affiche dans le pied de page du site public <strong>que si</strong> son URL est renseignée : laisser un champ vide masque la plateforme correspondante</Li>
              <Li>Validation simple côté formulaire : l'URL doit commencer par <Code>http://</Code> ou <Code>https://</Code> (un avertissement orange s'affiche sinon)</Li>
              <Li>Pour Mastodon : inclure le nom de l'instance dans l'URL (ex : <Code>https://mastodon.social/@compte</Code>)</Li>
            </Ul>

            <H3>Contenus HTML additionnels</H3>
            <P>Permettent d'injecter du contenu libre dans le header et le footer sans toucher au code :</P>
            <Ul>
              <Li><strong>Header additionnel</strong> : bandeau supérieur (ex : liens mairie, partenaires, message d'information)</Li>
              <Li><strong>Footer additionnel</strong> : section complémentaire (ex : mentions, logos partenaires, coordonnées complètes)</Li>
            </Ul>
            <P>Le HTML saisi est injecté tel quel (<Code>dangerouslySetInnerHTML</Code>) : ne coller que du contenu maîtrisé, jamais de saisie utilisateur.</P>

            <H3>Architecture technique</H3>
            <Ul>
              <Li>Les paramètres sont stockés dans <Code>parametres_globaux</Code> (clés <Code>couleur_primaire</Code>, <Code>police_sans</Code>, <Code>logo_url</Code>, <Code>favicon_url</Code>, <Code>banniere_url</Code>, <Code>header_html</Code>, <Code>footer_html</Code>, <Code>style_preset</Code>, <Code>shadow_preset</Code>, <Code>density_preset</Code>, <Code>social_facebook</Code>, <Code>social_x</Code>, <Code>social_instagram</Code>, <Code>social_linkedin</Code>, <Code>social_youtube</Code>, <Code>social_pinterest</Code>, <Code>social_mastodon</Code>, <Code>social_bluesky</Code>)</Li>
              <Li>Exposés via <Code>GET /api/public/params</Code>, consommés par le hook <Code>useSiteConfig()</Code></Li>
              <Li>Le composant <Code>ThemeInjector</Code> convertit la couleur hex en triplet RGB et applique les CSS variables sur <Code>:root</Code></Li>
              <Li>Le layout public est éclaté en <Code>PublicHeader</Code> / <Code>PublicFooter</Code> config-driven, plus de contenu hardcodé</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'pnb', title: 'Prêt numérique (PNB)',
        content: (
          <>
            <H2>Prêt numérique en bibliothèque</H2>
            <P>Le SIGB se raccorde au hub numérique de Dilicom, qui distribue aux bibliothèques les licences de prêt des livres numériques et des livres audio. Le raccordement couvre tout le circuit : le catalogue des titres acquis arrive par le flux ONIX, le lecteur emprunte depuis la fiche du portail et reçoit le lien de téléchargement, il rend le livre avant l'échéance depuis son compte, et le SIGB compte les licences, applique les quotas et clôt les prêts échus.</P>

            <H3>Accès</H3>
            <P><Badge>Administration → Prêt numérique (PNB)</Badge>, adresse <Code>/admin/pnb</Code>. Les réglages demandent le droit du module Paramètres ; la liste des prêts et le retour au guichet, celui de la circulation.</P>

            <H3>Connexion au hub</H3>
            <Ul>
              <Li><strong>Prêt ouvert aux lecteurs</strong> : tant que la case n'est pas cochée, le portail affiche les titres sans proposer l'emprunt.</Li>
              <Li><strong>Hub</strong> : <em>Dilicom</em> pour les prêts réels, <em>Démonstration</em> pour un hub fictif qui délivre des liens sans valeur, en <Code>example.org</Code>, sans aucun échange avec Dilicom. Le mode de démonstration sert à la formation et à la présentation du service ; le compte du lecteur l'indique.</Li>
              <Li><strong>Adresse du hub</strong> : vide pour le serveur de production, renseignée pour l'environnement de test que Dilicom ouvre au contractant.</Li>
              <Li><strong>GLN</strong> et <strong>mot de passe</strong> : identifiants que Dilicom remet à la collectivité. Le mot de passe ne se réaffiche jamais ; laisser le masque en place le conserve.</Li>
            </Ul>

            <H3>Règles de prêt</H3>
            <Ul>
              <Li><strong>Bibliothèque qui prête</strong> : seule cette bibliothèque porte les licences. Les titres synchronisés lui sont rattachés, et un titre d'une autre bibliothèque ne peut pas s'emprunter par ce service.</Li>
              <Li><strong>Lecteurs inscrits dans cette bibliothèque</strong> : coché, le prêt est réservé aux lecteurs qui y sont rattachés, qui y détiennent une carte active ou une inscription en cours.</Li>
              <Li><strong>Quotas</strong> : nombre de prêts en cours au plus, et nombre de prêts sur trente jours glissants.</Li>
              <Li><strong>Durée</strong> : en jours ; elle ne dépasse jamais la fin des droits de la licence.</Li>
              <Li><strong>Types d'abonnement admis</strong> : vide, tous les abonnements donnent accès au service.</Li>
              <Li><strong>Mode d'accès</strong> (téléchargement ou lecture en ligne) et <strong>lieu de lecture</strong> : déclarés au hub avec chaque prêt.</Li>
            </Ul>
            <P>Le SIGB refuse aussi l'emprunt à un compte inactif, à une inscription expirée, à un compte suspendu ou bloqué, et quand toutes les licences du titre sont en prêt, que son crédit de prêts est épuisé ou que ses droits ont expiré. Le lecteur lit le motif à l'écran.</P>

            <H3>Spécification du hub</H3>
            <P>Dilicom remet sa spécification technique à chaque collectivité contractante. Les champs de ce bloc portent les valeurs usuelles du hub : opération de prêt <Code>json/loanBook</Code>, de retour <Code>json/endLoan</Code>, de lecture des offres <Code>json/getOffers</Code>, lien de téléchargement dans le champ <Code>link</Code> de la réponse. Si la spécification reçue en diffère, on ajuste ces champs sans attendre de nouvelle version du logiciel ; un chemin pointé comme <Code>loanResponse.link</Code> désigne un champ imbriqué.</P>

            <H3>Catalogue et licences</H3>
            <Ul>
              <Li><strong>Tester la connexion</strong> : vérifie le GLN et le mot de passe auprès du hub.</Li>
              <Li><strong>Synchroniser le catalogue</strong> : rapatrie le flux ONIX des titres acquis et crée ou met à jour une notice et un exemplaire numérique par titre, avec l'EAN, le nombre de lecteurs simultanés, le type de protection et les genres.</Li>
              <Li><strong>Actualiser les licences</strong> : recopie sur chaque exemplaire la ligne de commande, le nombre de lecteurs simultanés, le crédit de prêts restant et la fin des droits. En démonstration, le bouton pose des licences fictives : deux lecteurs simultanés, trente prêts, deux ans de droits.</Li>
            </Ul>
            <H3>Rattacher un livre numérique à une notice du catalogue</H3>
            <P>Le bibliothécaire peut rattacher un titre acquis chez Dilicom à une notice déjà présente au catalogue, par exemple une notice dérivée de la BnF, qu'il modifie ensuite comme toute autre notice. Ouvrez la notice, puis l'onglet <Badge>Livre numérique</Badge> : l'écran propose l'EAN lu dans la zone 073, à défaut dans la zone 010, et le bouton <strong>Rattacher</strong> crée l'exemplaire numérique dans la bibliothèque qui prête. Le SIGB refuse un EAN qui n'a pas treize chiffres, un EAN dont la clé est fausse ou un EAN déjà rattaché à une autre notice. À la synchronisation suivante, le titre ONIX retrouve cet exemplaire par son EAN et le met à jour, sans créer de seconde notice. Le bouton <strong>Détacher</strong> retire l'exemplaire tant qu'aucun prêt n'est en cours ; la notice et l'historique des prêts restent. Les deux opérations demandent le droit du module Paramètres et un périmètre qui comprend la bibliothèque qui prête ; le SIGB les inscrit au journal d'audit sous les codes <Code>pnb.rattachement</Code> et <Code>pnb.detachement</Code>.</P>

            <P>Les deux opérations tournent aussi chaque nuit. Toutes les quinze minutes, le SIGB clôt les prêts échus et libère leurs licences : la licence s'éteint d'elle-même dans l'application de lecture du lecteur.</P>

            <H3>Côté lecteur</H3>
            <Ol>
              <Li>Sur la fiche d'un titre numérique, le bloc <em>Version numérique</em> affiche les licences disponibles et le bouton <strong>Emprunter</strong>, ou invite à se connecter.</Li>
              <Li>L'emprunt rend le lien <strong>Télécharger le livre</strong> et la date de fin du prêt. Le fichier s'ouvre dans l'application qui lit sa protection : LCP (Thorium Reader, Baobab) ou Adobe Digital Editions.</Li>
              <Li>La rubrique <strong>Mes livres numériques</strong> du compte reprend les prêts en cours, leur lien et leur échéance, et le bouton <strong>Rendre</strong>, qui libère la licence avant l'échéance.</Li>
            </Ol>

            <H3>Côté agent</H3>
            <P>Le tableau des prêts en cours nomme le titre, le lecteur et les dates. Le bouton <strong>Rendre</strong> sert quand un lecteur le demande au guichet. L'en-tête de l'écran donne le mode, la bibliothèque qui prête, les prêts en cours et ceux des trente derniers jours.</P>

            <H3>Garde-fous</H3>
            <Ul>
              <Li>Deux emprunts simultanés du dernier exemplaire libre ne peuvent pas réussir tous les deux : la ligne de l'exemplaire est verrouillée le temps de la demande.</Li>
              <Li>Un refus du hub ne consomme aucune licence ; la demande est gardée en échec, avec son motif, pour l'assistance.</Li>
              <Li>Le lien de téléchargement disparaît du compte dès le retour ou l'échéance.</Li>
              <Li>Un lecteur ne peut rendre que ses propres prêts.</Li>
            </Ul>

            <H3>Référence technique</H3>
            <Ul>
              <Li>Hub Dilicom sous <Code>/v1/hub-numerique-api/</Code>, authentification HTTP Basic (GLN et mot de passe). Paramètres du prêt : <Code>glnContractor</Code>, <Code>orderLineId</Code>, <Code>ean13</Code>, <Code>accessMedium</Code>, <Code>localization</Code>, <Code>loanEndDate</Code>, <Code>loanId</Code>.</Li>
              <Li>Table <Code>prets_numeriques</Code> ; colonnes de licence sur <Code>exemplaires</Code> : <Code>pnb_order_line_id</Code>, <Code>pnb_prets_restants</Code>, <Code>pnb_fin_droits</Code>, <Code>pnb_gln_distributeur</Code>, avec <Code>nb_licences</Code> et <Code>licences_utilisees</Code>.</Li>
              <Li>Agents : <Code>GET/PUT /api/pnb/reglages</Code>, <Code>GET /api/pnb/status</Code>, <Code>POST /api/pnb/test-connexion</Code>, <Code>POST /api/pnb/sync</Code>, <Code>POST /api/pnb/offres/actualiser</Code>, <Code>GET/POST /api/pnb/notices/{'{id}'}/livre-numerique</Code>, <Code>DELETE /api/pnb/exemplaires/{'{id}'}/livre-numerique</Code>, <Code>GET /api/pnb/prets</Code>, <Code>POST /api/pnb/prets/{'{id}'}/rendre</Code>.</Li>
              <Li>Portail, jeton du lecteur : <Code>GET /api/public/pnb/droits</Code>, <Code>POST /api/public/pnb/emprunter</Code>, <Code>GET /api/public/pnb/prets</Code>, <Code>POST /api/public/pnb/prets/{'{id}'}/rendre</Code>.</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'nouveautes', title: 'Nouveautés',
        content: (
          <>
            <H2>Carrousel Nouveautés</H2>
            <P>La page d'accueil affiche automatiquement un carrousel des <strong>nouveautés</strong> : les documents récemment acquis par la bibliothèque.</P>
            <H3>Logique métier</H3>
            <Ul>
              <Li>Une nouveauté = une notice dont la <strong>première date d'acquisition</strong> d'un exemplaire est inférieure à 3 mois</Li>
              <Li>Les <strong>réassorts</strong> (rachat d'un exemplaire sur une notice ancienne) sont exclus : seule la première acquisition compte</Li>
              <Li>La durée est paramétrable via le paramètre <Code>mois</Code> de l'API (défaut : 3)</Li>
            </Ul>
            <H3>Filtres par support</H3>
            <P>L'usager peut filtrer les nouveautés par type de document via des boutons : Tous, Livres, DVD, Périodiques, Numérique.</P>
            <H3>Sélections manuelles</H3>
            <P>En complément des nouveautés automatiques, les bibliothécaires peuvent créer des <strong>carrousels manuels</strong> via les paniers de notices (voir la section Paniers). Activer l'option "Afficher sur le site" sur un panier, puis l'ajouter comme bloc carrousel dans l'éditeur de pages.</P>
          </>
        ),
      },
      {
        id: 'portail-usager', title: 'Portail Mon compte',
        content: (
          <>
            <H2>Portail Mon compte</H2>
            <P>Accessible sur <Code>/mon-compte</Code>. Les usagers s'y connectent avec leur numéro d'usager et leur mot de passe.</P>
            <H3>Fonctionnalités</H3>
            <Ul>
              <Li><strong>Prêts en cours</strong> : liste avec date de retour prévue</Li>
              <Li><strong>Réservations</strong> : liste et possibilité d'annuler</Li>
              <Li><strong>Réserver un document</strong> : bouton "Réserver" sur la fiche notice du catalogue (si connecté). Si le transit est activé et que le réseau comporte plusieurs sites, un sélecteur de <strong>site de retrait</strong> apparaît avant la validation</Li>
              <Li><strong>Mes listes</strong> : listes de lecture personnelles avec ajout/suppression de documents</Li>
              <Li><strong>Mes alertes</strong> : alertes DSI par sujet, auteur ou type de document</Li>
              <Li><strong>Changer de mot de passe</strong> : dans les paramètres du compte</Li>
              <Li><strong>Suggérer un achat</strong> : proposer l'acquisition d'un document ; accusé de réception par courriel et notification à la décision (cf. Acquisitions)</Li>
              <Li><strong>Mes coordonnées</strong> : consulter et, si la bibliothèque l'autorise, mettre à jour e-mail, téléphone et adresse</Li>
              <Li><strong>Réinscription</strong> : déclencher une demande de renouvellement de l'abonnement (si activée)</Li>
              <Li><strong>Ma famille</strong> : pour un compte maître, suivre les prêts et réservations des comptes rattachés</Li>
              <Li><strong>Pour vous</strong> : recommandations à partir de vos emprunts (co-emprunt des lecteurs)</Li>
            </Ul>
            <H3>Identifiant de connexion</H3>
            <P>L'usager se connecte avec son <strong>numéro de carte</strong> ou, au choix, son <strong>adresse e-mail</strong>, et son mot de passe.</P>
            <H3>Mise à jour des coordonnées</H3>
            <P>La modification des coordonnées par l'usager est pilotée par le paramètre <Code>compte_modif_coordonnees_active</Code> (défaut : autorisé). Une bibliothèque qui ne souhaite pas que les usagers touchent eux-mêmes à leurs coordonnées le passe à <Code>0</Code> : la section « Mes coordonnées » devient alors en lecture seule. La saisie de l'adresse s'appuie sur des <strong>propositions normalisées</strong> pour remplir rue, code postal et commune. C'est le serveur de la bibliothèque qui interroge le service de normalisation : le navigateur du lecteur ne joint aucun domaine extérieur, et le service n'apprend rien de lui.</P>
            <H3>Réinscription en ligne</H3>
            <P>Pilotée par le paramètre <Code>reinscription_en_ligne_active</Code> (défaut : activé). L'usager voit sa <strong>date d'expiration</strong> et peut <strong>déclencher une demande de réinscription</strong> ; un agent la valide en back-office (<Badge>Administration → Réinscriptions</Badge>, module « usagers »), ce qui <strong>prolonge l'abonnement</strong> de la durée de son type d'abonnement (sans perdre le temps restant). Rejet possible avec motif.</P>
            <H3>Comptes famille</H3>
            <P>Les comptes rattachés via le <strong>compte maître</strong> (onglet « Famille » de la fiche usager, back-office) apparaissent côté portail : le compte maître voit dans <Badge>Mon compte → Ma famille</Badge> les <strong>prêts et réservations</strong> de chaque membre rattaché, avec dates de retour et retards. Lecture seule, strictement limité aux comptes effectivement rattachés au compte connecté.</P>
            <H3>Recommandations par co-emprunt</H3>
            <P>« Les lecteurs ont aussi emprunté » : sur chaque <strong>fiche notice</strong> et dans <Badge>Mon compte → Pour vous</Badge>, des recommandations issues des <strong>co-emprunts</strong> (titres souvent empruntés par les mêmes lecteurs). Comportemental, complémentaire de la recherche sémantique.</P>
            <Ul>
              <Li><strong>Précalcul nocturne</strong> (table dédiée), pas de calcul à la volée ; relançable par <Code>POST /api/admin/reco/rebuild</Code>.</Li>
              <Li><strong>RGPD</strong> : agrégat seul, <strong>seuil de 3 co-lecteurs</strong> minimum (anti-réidentification), et uniquement sur l'historique conservé : les prêts anonymisés sortent du calcul.</Li>
              <Li>« Pour vous » agrège les co-emprunts de vos titres déjà empruntés, en excluant ceux que vous avez déjà eus.</Li>
            </Ul>
            <H3>Mot de passe oublié</H3>
            <P>Lien "Mot de passe oublié" sur la page de connexion. L'usager reçoit un email avec un lien valable 1 heure. Nécessite la configuration SMTP dans les paramètres généraux.</P>
            <H3>Initialisation du mot de passe</H3>
            <P>Le mot de passe est défini dans la fiche usager côté SIGB (champ <strong>Mot de passe</strong>). Il est stocké hashé (bcrypt). Les usagers importés sans mot de passe ne peuvent pas se connecter tant qu'un mot de passe n'est pas défini.</P>
          </>
        ),
      },
      {
        id: 'contact-public', title: 'Contact',
        content: (
          <>
            <H2>Formulaire de contact</H2>
            <P>Accessible sur <Code>/contact</Code> depuis le menu public. Permet aux usagers de soumettre une demande sans avoir besoin de se connecter.</P>
            <Ul>
              <Li>Champs : nom, email, catégorie (prêt/retour, inscription, catalogue, suggestion…), titre, description</Li>
              <Li>Crée un <strong>ticket support</strong> dans le module Support côté professionnel</Li>
              <Li>Si le triage IA est activé, le ticket est automatiquement analysé et une réponse est proposée</Li>
            </Ul>
            <Note>Aucune authentification requise. Les coordonnées de l'usager (nom, email) sont conservées dans la description du ticket pour permettre le suivi.</Note>
          </>
        ),
      },
      {
        id: 'agenda', title: 'Agenda',
        content: (
          <>
            <H2>Agenda public</H2>
            <P>L'agenda public (<Code>/agenda</Code>) affiche en priorité les <strong>événements publiés du module Action culturelle</strong> intégré (statut <em>publié</em> et option « publier sur le site », dates à venir). C'est le circuit éditorial interne (rédacteur → valideur → publication) qui alimente directement l'agenda du site. <strong>OpenAgenda</strong> n'est utilisé qu'en <strong>repli</strong>, lorsqu'aucun événement local n'est publié.</P>
            <H3>Configuration (repli OpenAgenda, optionnel)</H3>
            <Ul>
              <Li>Sans configuration, l'agenda affiche les événements du module Action culturelle.</Li>
              <Li>Pour activer le repli OpenAgenda : dans <Badge>Administration → Paramètres généraux</Badge>, renseigner le <strong>slug OpenAgenda</strong> et la <strong>clé publique</strong> (visible sur openagenda.com).</Li>
            </Ul>
            <H3>Affichage</H3>
            <Ul>
              <Li>Grille d'événements avec image, dates et lieu</Li>
              <Li>Pagination (12 événements par page), triés par date croissante</Li>
            </Ul>
            <H3>Filtres temporels</H3>
            <P>Boutons de raccourci en haut de page : <strong>Tous</strong>, <strong>Aujourd'hui</strong>, <strong>Cette semaine</strong>, <strong>Ce week-end</strong>. Filtre transmis à l'API OpenAgenda via les paramètres <Code>timings[gte]</Code> et <Code>timings[lte]</Code>.</P>
            <H3>Inscriptions aux événements et notifications</H3>
            <P>Les événements à capacité limitée acceptent l'inscription en ligne. Le module gère le cycle complet :</P>
            <Ul>
              <Li><strong>Confirmation par courriel</strong> dès l'inscription : avec un message spécifique de mise en liste d'attente si l'événement est déjà complet.</Li>
              <Li><strong>Liste d'attente automatique</strong> : au-delà de la capacité, l'inscription bascule en liste d'attente ; <strong>quand une place se libère</strong> (désistement, suppression d'une inscription), la plus ancienne inscription en attente qui tient dans les places libérées est <strong>promue automatiquement</strong> au statut « inscrit » et prévenue par courriel.</Li>
              <Li><strong>Alerte d'annulation</strong> : si un événement passe au statut « annulé », tous les inscrits et la liste d'attente sont prévenus par courriel.</Li>
              <Li><strong>Rappel avant l'événement</strong> : relance automatique des inscrits quelques jours avant (paramètre <Code>ac_rappel_jours_avant</Code>, tâche planifiée).</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'site-features', title: 'Fonctionnalités du portail',
        content: (
          <>
            <H2>Fonctionnalités du portail public</H2>
            <H3>Autocomplétion</H3>
            <P>La barre de recherche (accueil et catalogue) propose des suggestions au fur et à mesure de la saisie (à partir de 2 caractères). L'endpoint <Code>GET /api/public/suggest?q=&limit=5</Code> interroge Meilisearch et retourne titre, auteur et type de document. Cliquer sur une suggestion mène directement à la fiche notice.</P>

            <H3>Widget « Ma bibliothèque est-elle ouverte ? »</H3>
            <P>Sur la page d'accueil, chaque site affiche un badge temps réel : <strong>vert</strong> si la bibliothèque est actuellement ouverte (avec l'heure de fermeture), <strong>rouge</strong> si elle est fermée (avec l'heure de prochaine ouverture le cas échéant). Le calcul se fait côté client à partir des horaires renseignés en base.</P>

            <H3>Carte du réseau</H3>
            <P>Sur la page <Code>/bibliotheque</Code>, une carte interactive <strong>Leaflet / OpenStreetMap</strong> affiche tous les sites géolocalisés avec un marqueur. Cliquer sur un marqueur affiche le nom et l'adresse. Les coordonnées GPS (latitude / longitude) se renseignent dans la fiche de chaque site via <Badge>Administration → Sites</Badge>.</P>

            <H3>Schéma.org SearchAction</H3>
            <P>Un balisage JSON-LD <Code>SearchAction</Code> est injecté dans le <Code>&lt;head&gt;</Code> de chaque page publique, permettant la recherche directe depuis Google (sitelinks search box).</P>

            <H3>Analytics (Matomo)</H3>
            <P>Le tracker Matomo est injecté automatiquement sur toutes les pages publiques si les paramètres <Code>matomo_url</Code> et <Code>matomo_site_id</Code> sont renseignés dans les paramètres généraux. Matomo est hébergé en self-hosted (RGPD natif, pas de transfert de données hors UE).</P>

            <H3>Footer</H3>
            <P>Footer 4 colonnes : accès rapides (catalogue, agenda, compte, contact), pages de la bibliothèque, description du réseau, et mention "Propulsé par QuadriSIGB". Un lien Administration est visible uniquement pour les utilisateurs staff connectés.</P>
            <P>Un lien <strong>RSS Nouveautés</strong> est affiché dans le footer, pointant vers le fil RSS des dernières acquisitions.</P>
          </>
        ),
      },
      {
        id: 'listes-lecture', title: 'Listes de lecture',
        content: (
          <>
            <H2>Listes de lecture</H2>
            <P>Les usagers connectés peuvent créer des <strong>listes de lecture</strong> personnelles pour organiser leurs documents (ex : "À lire", "Pour l'été"). Jusqu'à 20 listes par usager.</P>
            <H3>Fonctionnalités</H3>
            <Ul>
              <Li><strong>Créer / supprimer</strong> une liste depuis l'espace <Code>/mon-compte</Code></Li>
              <Li><strong>Ajouter un document</strong> depuis la fiche notice publique via le bouton "Ajouter à une liste"</Li>
              <Li><strong>Consulter les listes</strong> dans Mon compte : chaque liste est dépliable avec titre, auteur, lien vers la fiche</Li>
              <Li><strong>Retirer un document</strong> d'une liste en un clic</Li>
            </Ul>
            <Note>Les listes ne sont pas des réservations et n'ont aucun effet sur la circulation des documents.</Note>
          </>
        ),
      },
      {
        id: 'avis', title: 'Avis et commentaires',
        content: (
          <>
            <H2>Avis et commentaires</H2>
            <P>Les usagers connectés peuvent laisser un <strong>avis</strong> (note sur 5 + commentaire facultatif) sur chaque document du catalogue.</P>
            <H3>Circuit de modération</H3>
            <Ul>
              <Li>L'avis est soumis en statut <strong>En attente</strong></Li>
              <Li>Un bibliothécaire l'approuve ou le rejette depuis <Code>/avis-moderation</Code></Li>
              <Li>Seuls les avis approuvés sont visibles sur la fiche notice publique</Li>
            </Ul>
            <H3>Affichage</H3>
            <Ul>
              <Li>Note moyenne et nombre d'avis en haut de la section</Li>
              <Li>Prénom de l'usager, date, étoiles et commentaire pour chaque avis</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'rss', title: 'Fil RSS',
        content: (
          <>
            <H2>Fil RSS : nouveautés, thématiques et sur requête</H2>
            <P>Un flux RSS 2.0 est disponible sur <Code>/api/public/rss</Code>. Sans paramètre, il retourne les nouveautés (50 dernières notices des 30 derniers jours). Avec des paramètres de recherche, il devient un <strong>flux thématique ou sur requête</strong> portant sur l'ensemble du fonds.</P>
            <H3>Paramètres</H3>
            <Ul>
              <Li><Code>q</Code> : recherche libre (titre, auteur, sujet). Ex : <Code>/api/public/rss?q=napoléon</Code></Li>
              <Li><Code>sujet</Code> : flux thématique par vedette-matière (RAMEAU). Ex : <Code>/api/public/rss?sujet=prison</Code></Li>
              <Li><Code>auteur</Code> : flux par auteur. Ex : <Code>/api/public/rss?auteur=hugo</Code></Li>
              <Li><Code>type_doc</Code> : filtre par type (combinable). Ex : <Code>/api/public/rss?type_doc=dvd</Code></Li>
            </Ul>
            <P>Dès qu'un critère de recherche est fourni, le flux porte sur tout le catalogue (pas seulement les 30 derniers jours), trié par date d'ajout décroissante. Chaque item contient titre, auteur, résumé, lien vers la fiche et date.</P>
            <H3>Activation</H3>
            <Note>Aucune configuration : le flux est public et toujours actif. Sur le <strong>catalogue public</strong>, le lien <Badge>Flux RSS</Badge> apparaît à côté de l'export CSV dès qu'une recherche ou un filtre de type est appliqué : il génère automatiquement l'URL du flux correspondant à la recherche en cours. Un lien <strong>RSS Nouveautés</strong> figure aussi dans le pied de page.</Note>
            <Tip>Toute recherche du catalogue peut ainsi être suivie comme un flux depuis n'importe quel lecteur RSS (Feedly, Thunderbird, etc.).</Tip>

            <H3>Autres flux internes</H3>
            <Ul>
              <Li><strong>Expositions virtuelles</strong> : <Code>/api/public/rss/expositions</Code> (lien « Flux RSS » en tête de la page Expositions du portail).</Li>
              <Li><strong>Depuis une alerte du compte lecteur</strong> : chaque alerte DSI (sujet/auteur/type) porte un lien <Badge>RSS</Badge> qui la transforme en flux, réutilisant l'endpoint catalogue avec les critères de l'alerte. C'est la « recherche enregistrée transformable en flux RSS ».</Li>
            </Ul>

            <H3>Flux RSS externes (entrants)</H3>
            <P>Le portail peut aussi <strong>afficher des actualités provenant de flux RSS/Atom externes</strong> (site de la collectivité, partenaires culturels, réseaux documentaires). Les sources se déclarent dans <Badge>Administration → Flux RSS externes</Badge> (permission <Code>site_public</Code>) ; les derniers items des sources actives sont agrégés (cache 15 min) et affichés dans l'encart <strong>Actualités</strong> de la page d'accueil. Endpoint d'agrégation : <Code>GET /api/public/actualites-externes</Code>.</P>
          </>
        ),
      },
      {
        id: 'alertes-dsi', title: 'Alertes (DSI)',
        content: (
          <>
            <H2>Diffusion sélective de l'information (DSI)</H2>
            <P>Les usagers peuvent créer des <strong>alertes</strong> pour être notifiés par email lorsque de nouveaux documents correspondent à leurs centres d'intérêt.</P>
            <H3>Types d'alertes</H3>
            <Ul>
              <Li><strong>Sujet</strong> : correspond aux vedettes matière (zone 606$a)</Li>
              <Li><strong>Auteur</strong> : correspond au champ auteur (zone 200$f)</Li>
              <Li><strong>Type de document</strong> : filtre par type (monographie, DVD, etc.)</Li>
            </Ul>
            <H3>Gestion</H3>
            <Ul>
              <Li>Créer / supprimer depuis <Code>/mon-compte</Code> (section "Mes alertes")</Li>
              <Li>Création rapide depuis la fiche notice (liens "Créer une alerte sur ce sujet/auteur")</Li>
              <Li>Jusqu'à 30 alertes par usager</Li>
            </Ul>
            <H3>Envoi</H3>
            <P>L'endpoint <Code>POST /api/alertes/envoyer</Code> (staff/cron) parcourt les alertes actives, recherche les nouvelles notices depuis le dernier envoi et envoie un email récapitulatif. Nécessite la configuration SMTP.</P>
          </>
        ),
      },
      {
        id: 'suggestions-series', title: 'Suggestions de séries',
        content: (
          <>
            <H2>Suggestions de séries</H2>
            <P>{"Quand un nouveau tome d'une série (zone UNIMARC 225) arrive au catalogue, les usagers qui ont emprunté d'autres tomes de la même série reçoivent une notification."}</P>
            <H3>Fonctionnement</H3>
            <Ul>
              <Li><strong>Consentement explicite</strong> : l'usager active l'option « Suggestions de lecture » dans son espace Mon compte. Un dialogue de consentement RGPD s'affiche : « En activant ce service, je consens à ce que l'historique de mes prêts soit conservé afin de recevoir des suggestions personnalisées. » L'activation ne se fait qu'après clic sur « J'accepte ». Sans activation, aucune suggestion n'est générée et l'historique des prêts est anonymisé après 2 mois.</Li>
              <Li><strong>Détection en temps réel</strong> : à chaque création ou modification de notice contenant une zone 225, le système recherche les usagers opt-in qui ont emprunté d'autres tomes.</Li>
              <Li><strong>Détection batch</strong> : un cron quotidien (6h00) analyse les notices créées dans les 24 dernières heures en complément.</Li>
              <Li><strong>Pas de doublon</strong> : un usager ne reçoit qu'une seule suggestion par notice (clé unique usager + notice).</Li>
              <Li><strong>Exclusion</strong> : les usagers ayant déjà emprunté le nouveau tome ne sont pas notifiés.</Li>
            </Ul>
            <H3>RGPD</H3>
            <Ul>
              <Li>L'historique des prêts est anonymisé après 2 mois (paramétrable via <Code>retention_prets_mois</Code>) pour tous les usagers n'ayant pas activé l'opt-in.</Li>
              <Li>L'opt-in est un consentement explicite avec dialogue d'acceptation (base légale RGPD : consentement, article 6.1.a).</Li>
              <Li>La révocation de l'opt-in déclenche l'anonymisation immédiate des prêts de plus de 2 mois.</Li>
              <Li>L'anonymisation met <Code>usager_id = NULL</Code> sur les prêts rendus : les statistiques agrégées restent exploitables.</Li>
            </Ul>
            <H3>Configuration</H3>
            <Ul>
              <Li><Code>retention_prets_mois</Code> : durée de conservation avant anonymisation (défaut : 2 mois). Configurable dans Administration &gt; Paramètres.</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'cms', title: 'Pages & menu',
        content: (
          <>
            <H2>Pages & menu</H2>
            <P>Deux entrées : <Badge>Administration → Pages & menu</Badge> (vue plan du site, gestion globale) et le <strong>mode édition WYSIWYG</strong> directement sur les pages publiques (bouton flottant « Mode édition » en bas à droite, visible aux administrateurs du module).</P>
            <H3>Mode édition sur la page (WYSIWYG)</H3>
            <P>Sur n'importe quelle page publique (accueil, page custom), un bouton <Badge>Mode édition</Badge> apparaît en bas à droite si vous avez le droit <Code>site_public</Code>. En cliquant :</P>
            <Ul>
              <Li>Chaque bloc est encadré et expose un bouton <strong>Éditer</strong> (panneau latéral avec mise en forme), un bouton <strong>œil</strong> (afficher/masquer), un bouton <strong>poubelle</strong> et une poignée <strong>Déplacer</strong> à glisser pour réordonner</Li>
              <Li>Bouton <strong>Ajouter un bloc</strong> en bas de la page</Li>
              <Li>Bouton <strong>Réglages page</strong> (toolbar centrale) : titre, statut <Badge>En ligne / Hors ligne</Badge>, visibilité dans le menu</Li>
              <Li>Une page <strong>hors ligne</strong> reste accessible aux administrateurs (avec un bandeau orange) mais renvoie un 404 aux visiteurs publics</Li>
              <Li>Bouton <strong>Terminer</strong> pour quitter le mode édition</Li>
            </Ul>
            <H3>Mise en forme du contenu (WYSIWYG)</H3>
            <P>L'éditeur d'un bloc texte propose une barre d'outils complète :</P>
            <Ul>
              <Li>Titres <Badge>H2</Badge> et <Badge>H3</Badge>, gras, italique, listes à puces et numérotées, citation</Li>
              <Li>Liens externes (ouverture dans un nouvel onglet et attributs <Code>rel="noopener noreferrer"</Code> automatiques)</Li>
              <Li><strong>Images dans le corps du texte</strong> : upload depuis l'ordinateur (endpoint <Code>POST /api/admin/site-public/upload-image</Code>) ou par URL ; chargement paresseux et lazy decoding automatiques sur le rendu public</Li>
              <Li><strong>Séparateurs horizontaux</strong> pour structurer une page longue en sections visuelles</Li>
              <Li><strong>Tableaux</strong> : insertion d'une grille 3×3 par défaut, ajout de colonne / ligne, suppression du tableau ; en-tête de première ligne, hover sur les lignes ; sur mobile le tableau scrolle horizontalement (pas de troncature)</Li>
              <Li>Annulation et rétablissement (<Code>Ctrl+Z</Code> / <Code>Ctrl+Maj+Z</Code>)</Li>
            </Ul>
            <P>Le rendu sur la page publique est identique à l'aperçu d'édition. Les contenus en texte simple créés avant le WYSIWYG sont automatiquement convertis en HTML lors du déploiement (les retours à la ligne deviennent des paragraphes).</P>

            <H3>Sécurité du contenu</H3>
            <P>Le HTML produit par l'éditeur est filtré côté frontend par <em>DOMPurify</em> avant rendu, avec une liste blanche stricte de balises (paragraphes, titres, listes, gras, italique, citation, liens, images, séparateurs, tableaux). Les images doivent provenir d'un upload local (<Code>/uploads/...</Code>), d'une URL <Code>https://</Code> ou d'un <Code>data:image/...</Code>. Les liens externes sont automatiquement durcis (<Code>target="_blank"</Code> + <Code>rel="noopener noreferrer"</Code>) pour parer aux attaques de fenêtre parent.</P>

            <H3>Bloc « widget » (vidéo, carte, audio…)</H3>
            <P>Le type de bloc <Badge>Widget</Badge> intègre un contenu externe par <strong>oEmbed / iframe encadré</strong> : on saisit une URL (vidéo YouTube/Vimeo/Dailymotion, carte uMap/OpenStreetMap, audio SoundCloud/Spotify, liseuse Calaméo…). Les URL « page » des fournisseurs courants sont <strong>converties automatiquement</strong> en lecteur intégrable, et le rendu se fait dans un <Code>iframe</Code> en bac à sable (<Code>sandbox</Code>, <Code>referrerPolicy</Code>) au format 16/9.</P>
            <P><strong>Liste blanche de domaines :</strong> seuls les domaines de confiance sont acceptés ; une URL hors liste est <strong>refusée à l'enregistrement</strong> (contrôle côté serveur). La liste est éditable via le paramètre <Code>cms_widget_domaines</Code> (domaines séparés par des virgules ; les sous-domaines d'un domaine listé sont autorisés). Valeurs par défaut : YouTube, Vimeo, Dailymotion, OpenStreetMap/uMap, SoundCloud, Spotify, Bandcamp, Calaméo, Gallica.</P>

            <H3>Multilangue</H3>
            <P>QuadriSIGB couvre les besoins de traduction du site public selon deux mécanismes complémentaires :</P>
            <Ul>
              <Li><strong>Traductions manuelles par page</strong> : chaque page porte une langue (champ <Code>lang</Code> sur <Code>pages_nav</Code>, ISO 639-1, FR par défaut). Dans la modale <em>Réglages page → Langue</em>, l'admin choisit la langue de la page et peut cliquer sur <Badge>English</Badge>, <Badge>Español</Badge>, etc. pour <strong>dupliquer la page et tous ses blocs</strong> dans la langue cible. La nouvelle page est créée hors ligne (à compléter avant publication) et liée à l'originale via <Code>translation_of</Code></Li>
              <Li><strong>Sélecteur de langue côté public</strong> : composant <Code>LangSwitcher</Code> dans le header, persistance dans <Code>localStorage</Code>. Le filtrage côté API (<Code>/api/public/nav?lang=X</Code> et <Code>/api/public/blocs?lang=X</Code>) ne renvoie que les pages et blocs marqués dans cette langue. Les utilisateurs visitant une page non traduite voient la rubrique principale en français par défaut</Li>
              <Li><strong>Widget Google Translate</strong> activable optionnellement dans <Badge>Personnalisation → Traduction automatique</Badge> pour couvrir les contenus non traduits manuellement (~130 langues). <strong>Réservé aux organismes non-commerciaux</strong> selon les CGU Google depuis 2020 (universités, BU, collectivités, ONG, sites éducatifs ou de recherche). Liste des langues affichées paramétrable</Li>
              <Li><strong>Traduction native du navigateur</strong> (Chrome, Safari, Firefox proposent automatiquement de traduire toute page web) : couvre déjà silencieusement les visiteurs étrangers, sans action côté site. Mentionné pour information : ne nécessite aucune configuration</Li>
            </Ul>
            <P><strong>Recommandation pratique</strong> : traductions manuelles soignées sur les pages structurantes (mentions légales, présentation, charte d'accueil), widget Google Translate pour les pages éditoriales longues, traduction navigateur en filet de sécurité sur le reste.</P>

            <H4>Garde-fous contre la dérive des traductions</H4>
            <P>L'expérience montre qu'une partie des sites institutionnels qui démarrent avec deux versions en parallèle laissent la version traduite se désynchroniser au fil du temps (modif FR oubliée côté EN, page neuve non répliquée). Pour outiller l'établissement face à ce risque :</P>
            <Ul>
              <Li><strong>Indicateur de fraîcheur côté admin</strong> : un badge orange <Badge>désynchronisée : N j</Badge> apparaît dans le plan du site et dans la modale Réglages page dès que la page source a été modifiée plus récemment que la traduction. Le compteur indique le nombre de jours de retard. Calcul fait côté serveur via la jointure <Code>pages_nav LEFT JOIN pages_nav ON translation_of</Code>, sans intervention de l'admin</Li>
              <Li><strong>Fallback automatique côté public</strong> : quand un visiteur a sélectionné EN dans le sélecteur de langue mais consulte une page qui n'a pas de version EN, un bandeau bleu discret indique « Cette page n'est pas encore traduite dans la langue choisie. Version FR affichée. » Si une version EN existe sur cette même page (via l'historique <Code>translation_of</Code>), le bandeau propose un lien direct vers la traduction</Li>
              <Li>Endpoint <Code>GET /api/public/page-meta?slug</Code> expose <Code>translations: [{`{ lang, slug, titre }`}]</Code> pour permettre au LangSwitcher de rediriger correctement entre versions</Li>
            </Ul>

            <H3>Banque d'images centrale</H3>
            <P>Page <Badge>Site public → Banque d'images</Badge> (<Code>/admin/media</Code>) : banque centrale de toutes les images uploadées via le CMS (blocs, contenus inline, galeries). Pour chaque image : aperçu, nom de fichier, taille, date d'upload, auteur, texte alternatif modifiable, bouton « Copier l'URL » (à coller dans un bloc texte) et suppression.</P>
            <Ul>
              <Li>Recherche par nom de fichier ou texte alternatif (debounce 250 ms)</Li>
              <Li>Upload multi-fichiers en un clic depuis cette page</Li>
              <Li>Tout upload via l'éditeur WYSIWYG ou un bloc image alimente automatiquement la banque</Li>
              <Li>Endpoints : <Code>GET /api/admin/site-public/media</Code>, <Code>PUT /media/{'{id}'}</Code>, <Code>DELETE /media/{'{id}'}</Code></Li>
            </Ul>

            <H3>Aperçu avant publication</H3>
            <P>Bouton <Badge>Aperçu</Badge> dans la toolbar centrale du mode édition : masque temporairement les contrôles d'édition (overlay des blocs, drag handles, boutons d'action) pour afficher la page exactement comme la verra un visiteur public. Bouton <Badge>Reprendre l'édition</Badge> pour revenir.</P>

            <H3>Brouillon / publication</H3>
            <P>Pour les bibliothécaires qui souhaitent préparer un contenu sans qu'il soit visible immédiatement, l'éditeur d'un bloc propose deux boutons distincts :</P>
            <Ul>
              <Li><Badge>Brouillon</Badge> : enregistre la version sous forme d'entrée d'historique <Code>action='draft'</Code> sans toucher à la version publiée. Le bloc continue d'afficher son contenu antérieur sur le site public</Li>
              <Li><Badge>Publier</Badge> : applique immédiatement la version éditée sur le site public et invalide les brouillons en cours</Li>
              <Li>Un badge orange <Badge>Brouillon</Badge> apparaît sur les blocs ayant un brouillon non publié, en mode édition</Li>
              <Li>L'onglet <em>Historique</em> permet de retrouver les brouillons, de les <strong>publier</strong> ou de les <strong>ignorer</strong> (suppression)</Li>
              <Li>Un seul brouillon actif par bloc à la fois : tout enregistrement d'un nouveau brouillon écrase le précédent</Li>
              <Li>Endpoints : <Code>POST /api/admin/site-public/blocs/{'{id}'}/draft</Code>, <Code>POST /api/admin/site-public/blocs/{'{id}'}/publish-draft/{'{history_id}'}</Code>, <Code>DELETE /api/admin/site-public/blocs/{'{id}'}/draft</Code></Li>
            </Ul>

            <H3>Mode source HTML</H3>
            <P>L'éditeur WYSIWYG expose un bouton <Badge>&lt;/&gt;</Badge> qui bascule entre la vue visuelle et la vue source HTML brute. Utile pour les bibliothécaires qui souhaitent contrôler le rendu au caractère près (ex. coller un fragment HTML pré-formaté, insérer une balise non couverte par la toolbar, vérifier la structure produite). Le contenu reste sécurisé par DOMPurify au rendu public quel que soit le mode utilisé pour la saisie.</P>

            <H3>Versions et restauration</H3>
            <P>Chaque modification ou suppression d'un bloc ou d'une page archive automatiquement l'état antérieur dans une table d'historique (<Code>blocs_contenu_history</Code>, <Code>pages_nav_history</Code>) avec la date, l'utilisateur (id et login), l'action (<Code>create / update / delete</Code>) et le snapshot complet des champs.</P>
            <Ul>
              <Li>Onglet <Badge>Historique</Badge> dans le drawer d'édition d'un bloc et dans la modale <em>Réglages</em> d'une page</Li>
              <Li>Liste des versions classées de la plus récente à la plus ancienne, avec aperçu compact (titre + extrait du contenu pour les blocs ; statut publié/menu pour les pages)</Li>
              <Li>Bouton <Badge>Restaurer</Badge> qui remet l'élément dans l'état de la version choisie. Le snapshot de l'état courant est ré-archivé avant la restauration : aucune perte d'information, on peut « annuler la restauration »</Li>
              <Li>La restauration d'un bloc supprimé recrée le bloc avec son ID original</Li>
              <Li>La restauration d'une page supprimée n'est pas supportée : il faut recréer la page et y restaurer les blocs un à un</Li>
              <Li>Endpoints : <Code>GET /api/admin/site-public/blocs/{'{id}'}/history</Code>, <Code>POST /api/admin/site-public/blocs/{'{id}'}/restore/{'{history_id}'}</Code> (et leur équivalent pour pages)</Li>
            </Ul>

            <H3>Programmation temporelle des blocs</H3>
            <P>Chaque bloc peut être borné dans le temps via deux champs <Code>du</Code> et <Code>au</Code> (dates au format <Code>YYYY-MM-DD</Code>) :</P>
            <Ul>
              <Li>Les deux champs vides : le bloc est visible en permanence (comportement par défaut)</Li>
              <Li>Seulement <Code>du</Code> renseigné : le bloc devient visible à partir de cette date</Li>
              <Li>Seulement <Code>au</Code> renseigné : le bloc reste visible jusqu'à cette date incluse</Li>
              <Li>Les deux : le bloc est visible uniquement dans l'intervalle</Li>
            </Ul>
            <P>Filtrage côté API : <Code>(date_debut IS NULL OR date_debut &lt;= CURDATE()) AND (date_fin IS NULL OR date_fin &gt;= CURDATE())</Code> sur l'endpoint public <Code>/api/public/blocs</Code>. L'admin voit en revanche tous les blocs y compris ceux hors fenêtre, avec un badge visuel <Badge>À partir du …</Badge>, <Badge>Programmé</Badge> ou <Badge>Terminé le …</Badge> en mode édition.</P>

            <H3>Fil d'Ariane et sommaire de page</H3>
            <Ul>
              <Li><strong>Fil d'Ariane</strong> auto-généré sur les pages éditoriales : remonte la hiérarchie via <Code>parent_id</Code> et affiche <em>Accueil &gt; Rubrique &gt; Catégorie &gt; Page courante</em></Li>
              <Li><strong>Sommaire de page</strong> (« Dans cette page ») affiché automatiquement dès qu'une page contient au moins 3 titres H2 ou H3, avec ancres cliquables. Les <Code>id</Code> sont calculés automatiquement à partir du texte des titres (slugifiés, accents retirés, doublons numérotés)</Li>
            </Ul>
            <H3>Pages système</H3>
            <P>Les pages Accueil, Catalogue, La bibliothèque, Agenda et Mon compte sont des pages <strong>système</strong> (badge "système"). Elles ne peuvent pas être supprimées mais peuvent être réordonnées, masquées du menu ou mises hors ligne.</P>
            <H3>Créer une page</H3>
            <Ul>
              <Li>Cliquer sur <Badge>Nouvelle page</Badge> dans <Code>/admin/cms</Code></Li>
              <Li>Saisir un titre : l'adresse de la page est générée automatiquement (ex : "Nos services" → <Code>/page/nos-services</Code>)</Li>
              <Li>Optionnel : rattacher comme sous-page d'une page existante. Profondeur maximum : <strong>3 niveaux</strong> (rubrique principale → catégorie → entrée), suffisante pour reproduire l'arborescence d'un portail de SCD universitaire ou d'un réseau de lecture publique avec sous-rubriques (ex. <em>Vos BU → BU → BU Droit et Sciences économiques</em>)</Li>
            </Ul>
            <H3>Gérer le menu et l'ordre</H3>
            <Ul>
              <Li>Poignée <Code>⋮⋮</Code> pour glisser les pages et les blocs (drag & drop) : l'ordre est sauvegardé immédiatement</Li>
              <Li>Icône œil pour afficher/masquer une page du menu sans la supprimer</Li>
              <Li>Pastille <Badge>En ligne / Hors ligne</Badge> pour publier ou dépublier la page sans la supprimer</Li>
              <Li>Plan du site coloré : vert = visible, gris = masqué du menu, rouge = hors ligne</Li>
            </Ul>
            <H3>Types de blocs</H3>
            <Ul>
              <Li><strong>Bloc texte</strong> : titre optionnel, contenu mis en forme (gras, listes, liens, etc.), image uploadée</Li>
              <Li><strong>Bloc carrousel</strong> : sélection d'un panier de notices taggé "site public"</Li>
              <Li>Cocher/décocher <strong>Actif</strong> pour masquer un bloc sans le supprimer</Li>
            </Ul>
            <H3>Horaires</H3>
            <P>Dans <Badge>Administration → Horaires d'ouverture</Badge> : saisir les horaires lundi–dimanche pour chaque site. Plusieurs plages par jour sont supportées (pause méridienne). Affiché sur la page d'accueil (widget "Ouvert maintenant ?") et sur la page La bibliothèque (grille complète avec plages séparées par "|").</P>
            <H3>Fermetures exceptionnelles</H3>
            <P>Sous la grille des horaires hebdomadaires, une section <strong>Fermetures exceptionnelles</strong> permet de saisir des périodes de fermeture ponctuelles (vacances, jours fériés, travaux, etc.). Chaque fermeture a une date de début, une date de fin et un motif optionnel.</P>
            <Ul>
              <Li>Les fermetures sont prises en compte dans le calcul des dates de retour de prêt : si la date de retour prévue tombe pendant une fermeture exceptionnelle, elle est automatiquement reportée au prochain jour d'ouverture</Li>
              <Li>Le mode boîte de retour recule également au-delà des fermetures exceptionnelles pour trouver le dernier jour d'ouverture effectif</Li>
              <Li>Les fermetures futures sont affichées sur le portail public (page La bibliothèque) pour informer les usagers</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'notice-fields', title: 'Affichage notices',
        content: (
          <>
            <H2>Configuration de l'affichage des notices</H2>
            <P>Accessible via <Badge>Site public → Affichage notices</Badge> (ou <Code>/admin/notice-fields</Code>). Permet de configurer quels champs UNIMARC sont affichés sur la fiche notice publique (<Code>/catalogue/:id</Code>), sans toucher au code.</P>

            <H3>Sections</H3>
            <Ul>
              <Li><strong>En-tête</strong> : champs affichés dans la partie haute de la fiche (titre, auteur, éditeur, date…). Le premier champ 200$a est toujours utilisé comme titre principal (h1).</Li>
              <Li><strong>Détail</strong> : champs affichés dans la section "Informations" sous forme de tableau clé/valeur (ISBN, collection, résumé, sujets, description…). Le résumé (330$a ou 520$a) est affiché séparément en paragraphe.</Li>
            </Ul>

            <H3>Actions</H3>
            <Ul>
              <Li><strong>Ajouter</strong> : zone UNIMARC (ex : 606), sous-zone (ex : a), libellé (ex : Sujet), section (en-tête ou détail)</Li>
              <Li><strong>Réordonner</strong> : flèches ↑ ↓ pour changer l'ordre d'affichage</Li>
              <Li><strong>Activer/désactiver</strong> : icône œil, le champ reste configuré mais n'apparaît plus côté public</Li>
              <Li><strong>Modifier le libellé</strong> : cliquer sur le texte, modifier, puis icône disquette pour enregistrer</Li>
              <Li><strong>Supprimer</strong> : suppression définitive</Li>
            </Ul>

            <H3>Champs par défaut</H3>
            <P>12 champs sont pré-configurés à l'installation : 200$a (Titre), 200$e (Sous-titre), 700$a (Auteur), 210$c (Éditeur), 210$d (Date), 010$a (ISBN), 225$a (Collection), 330$a (Résumé), 606$a (Sujet), 686$a (Indice), 215$a (Description), 215$d (Format).</P>

            <Tip>Si un champ configuré n'a pas de valeur dans une notice, il n'est pas affiché : pas de ligne vide.</Tip>
          </>
        ),
      },
      {
        id: 'accessibilite-mentions', title: 'Accessibilité & mentions légales',
        content: (
          <>
            <H2>Accessibilité & mentions légales</H2>
            <P>Le site public inclut deux pages réglementaires, accessibles depuis le footer :</P>
            <Ul>
              <Li><strong>Accessibilité</strong> (<Code>/accessibilite</Code>) : déclaration de conformité RGAA 4.1, liste des mesures mises en œuvre (HTML sémantique, contrastes, navigation clavier, ARIA) et contact pour signalement</Li>
              <Li><strong>Mentions légales</strong> (<Code>/mentions-legales</Code>) : éditeur, hébergeur, RGPD, cookies</Li>
            </Ul>
          </>
        ),
      },
    ],
  },
  {
    id: 'bibliotheque-numerique', title: 'Bibliothèque numérique',
    sections: [
      {
        id: 'dam-ocr', title: 'OCR & recherche plein texte',
        content: (
          <>
            <H2>OCR + ALTO + recherche plein texte</H2>
            <P>Le module OCR permet d'extraire le texte des documents numérisés (PDF, JPG, PNG, TIFF) attachés aux notices, de l'indexer pour la recherche plein texte côté portail public, et de produire un fichier <Code>ALTO XML</Code> (standard de fait pour les bibliothèques numériques) exploitable par des outils tiers.</P>

            <H3>Quand l'utiliser</H3>
            <Ul>
              <Li>Fonds patrimonial numérisé (gravures, photographies, manuscrits, périodiques anciens) dont on veut rendre le contenu cherchable.</Li>
              <Li>Périodiques scannés où l'on souhaite naviguer par mot-clé à l'intérieur des numéros.</Li>
              <Li>Documents iconographiques contenant du texte (affiches, cartes, plans annotés).</Li>
            </Ul>

            <H3>Workflow (administrateur fonds)</H3>
            <Ul>
              <Li>Ouvrir la notice → onglet « Documents numérisés » → sélectionner l'image ou le PDF concerné.</Li>
              <Li>Cliquer <strong>Lancer l'OCR</strong>. Le traitement est asynchrone : la page se met à jour quand le statut passe de <Code>processing</Code> à <Code>done</Code>.</Li>
              <Li>Pour traiter un lot, utiliser un panier de notices et <strong>Lancer l'OCR du panier</strong> (bulk).</Li>
              <Li>Pour exporter le rendu brut (intégration tiers, contrôle qualité, conservation), utiliser <strong>Exporter ALTO XML</strong> depuis la fiche document.</Li>
            </Ul>

            <H3>Langues prises en charge</H3>
            <P>Par défaut : <Code>fra+frk</Code> (français moderne + fraktur). Le second est utile sur les fonds patrimoniaux où certaines typographies anciennes peuvent dégrader Tesseract sans modèle dédié. L'anglais (<Code>eng</Code>) est également présent dans l'image Docker. D'autres langues peuvent être installées au déploiement (<Code>apt: tesseract-ocr-XXX</Code>) puis appelées via le paramètre <Code>lang</Code>.</P>

            <H3>Détection automatique « déjà OCRisé »</H3>
            <P>Les PDF qui possèdent déjà une couche texte (extractible par <Code>pdftotext</Code> à plus de 50 caractères par page en moyenne) ne sont pas repassés en OCR. Le module produit alors un ALTO « léger » à partir des coordonnées <Code>bbox-layout</Code> existantes : on évite un coûteux ré-OCR tout en alimentant la recherche plein texte et l'overlay highlight. Le statut renvoyé contient <Code>skipped_existing_text: true</Code>.</P>

            <H3>Recherche plein texte côté portail public</H3>
            <P>Une fois OCRisés, les documents sont interrogeables depuis le portail. La recherche retourne des extraits avec mise en surbrillance et permet de rebondir directement sur la page concernée de la visionneuse. Filtres disponibles : notice, type de document, langue OCR, page.</P>

            <H3>Surlignage dans la visionneuse</H3>
            <P>Chaque mot reconnu est indexé avec ses coordonnées (page, x, y, largeur, hauteur). La visionneuse OpenSeadragon peut donc surligner précisément les occurrences d'une requête dans l'image affichée (overlay). Endpoint consommé : <Code>GET /api/public/notices/&#123;id&#125;/ocr-hits?q=&hellip;</Code>.</P>

            <H3>Conformité et conservation</H3>
            <Ul>
              <Li>Format de sortie : <strong>ALTO XML v4</strong> (standard Library of Congress), format d'échange attendu pour la conservation et la diffusion des fonds numérisés.</Li>
              <Li>Stockage : un fichier ALTO XML par document numérisé, à côté du fichier source, conservé jusqu'à suppression de la notice (cascade).</Li>
              <Li>Réindexation idempotente : relancer l'OCR remplace proprement l'index Meilisearch et l'ALTO existant.</Li>
            </Ul>

            <H3>Limites connues</H3>
            <Ul>
              <Li>Les pages très dégradées, à très faible contraste, ou avec une typographie atypique non couverte par les modèles installés produisent du texte fragmentaire. Privilégier alors une numérisation 300+ dpi et un prétraitement (déskew, contraste) avant relance.</Li>
              <Li>L'OCR d'un PDF de plusieurs centaines de pages peut prendre plusieurs minutes ; suivre le statut via <Code>GET /api/ocr/status/&#123;id&#125;</Code>.</Li>
              <Li>La reconnaissance manuscrite n'est pas couverte (HTR) ; pour les manuscrits, prévoir un workflow de transcription collaborative (à venir).</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'dam-visionneuse', title: 'Visionneuse haute définition',
        content: (
          <>
            <H2>Visionneuse haute définition</H2>
            <P>Chaque document numérisé (image ou PDF) attaché à une notice est consultable depuis le portail public via une visionneuse <strong>OpenSeadragon</strong> avec tuilage haute définition, zoom continu, et navigation au pixel.</P>

            <H3>Fonctions disponibles</H3>
            <Ul>
              <Li><strong>Zoom et navigation</strong> : molette, double-clic, mini-navigateur en bas à droite, déplacement à la souris.</Li>
              <Li><strong>Rotation</strong> à gauche / droite par incréments de 90°, utile pour les photographies pivotées ou les plans.</Li>
              <Li><strong>Luminosité / contraste</strong> réglables via sliders, sans modifier le fichier source. Utile pour les documents anciens ou mal numérisés.</Li>
              <Li><strong>Plein écran</strong> pour la lecture immersive (fonctions Web standard).</Li>
              <Li><strong>Téléchargement</strong> de l'image en haute résolution lorsque la licence le permet (badge de licence affiché sous la visionneuse).</Li>
              <Li><strong>Recherche plein texte avec surlignage</strong> : quand le document est OCRisé, taper un terme dans la recherche surligne automatiquement chaque occurrence sur l'image (overlay jaune sur les zones reconnues).</Li>
              <Li><strong>Navigation entre pages</strong> : pour les documents multipages, boutons précédent/suivant avec compteur, la rotation est remise à zéro à chaque changement de page.</Li>
            </Ul>

            <H3>Documents PDF</H3>
            <P>Les PDF sont rendus par <Code>pdf.js</Code> (composant <Code>PdfViewer</Code>) avec recherche plein texte intégrée et navigation par page. Le PDF reste un fichier autonome consultable et téléchargeable.</P>

            <H3>Standards et interopérabilité</H3>
            <Ul>
              <Li>Les images sont servies via <strong>IIIF Image API 3.0</strong> (endpoint <Code>/api/iiif/&#123;id&#125;</Code>). Compatible avec tout viewer IIIF tiers (Mirador, Universal Viewer, Goobi-Viewer).</Li>
              <Li>La visionneuse intégrée consomme les bbox OCR au format ALTO (via l'endpoint <Code>/api/public/notices/&#123;id&#125;/ocr-hits</Code>) : voir section <strong>OCR &amp; recherche plein texte</strong>.</Li>
              <Li>Les images sont également exposables en sortie EAD3 (<Code>&lt;dao xlink:href&gt;</Code>) pour intégration dans un SI archives : voir section <strong>Export EAD3</strong>.</Li>
            </Ul>

            <Tip>Le contraste est particulièrement utile sur les gravures ou manuscrits aux contrastes faibles (encre passée, papier jauni) : monter à 1.3-1.5 fait ressortir les traits sans perdre les nuances.</Tip>
          </>
        ),
      },
      {
        id: 'dam-ead-export', title: 'Export EAD3',
        content: (
          <>
            <H2>Export EAD3 (Encoded Archival Description v3)</H2>
            <P>QuadriSIGB sait exporter ses notices au format <strong>EAD3</strong>, standard international de description archivistique géré par la Society of American Archivists (2015). Cet export rend le fonds patrimonial réutilisable dans les outils archivistiques : Mnesys, ATOM, Goobi-Viewer, FranceArchives, PIAAF, etc.</P>

            <H3>Quand l'utiliser</H3>
            <Ul>
              <Li>Versement d'un fonds patrimonial vers un outil archivistique tiers (cohabitation SIGB / SI archives).</Li>
              <Li>Alimentation de FranceArchives ou d'un portail régional (catalogue collectif des archives).</Li>
              <Li>Sauvegarde standardisée d'un fonds (réversibilité contractuelle, conformité marché public).</Li>
              <Li>Échanges interservices au sein d'un établissement (médiathèque / archives).</Li>
            </Ul>

            <H3>Comment exporter</H3>
            <Ul>
              <Li><strong>Par panier</strong> : créer un panier de notices à exporter → action « Exporter en EAD3 » → fichier <Code>.ead.xml</Code> téléchargé.</Li>
              <Li><strong>Par type de document</strong> : depuis l'admin « Bibliothèque numérique », filtrer par <Code>manuscrit</Code>, <Code>carte</Code>, etc. et exporter le sous-ensemble.</Li>
              <Li><strong>Par site</strong> : exporter toutes les notices ayant au moins un exemplaire sur un site donné.</Li>
              <Li><strong>Sans filtre</strong> (export global) : possible mais lourd, à utiliser pour des versements de masse uniquement.</Li>
            </Ul>

            <H3>Métadonnées exportées</H3>
            <P>Chaque notice produit un élément <Code>&lt;c&gt;</Code> (composant) avec :</P>
            <Ul>
              <Li>Cote / identifiant unique → <Code>&lt;unitid&gt;</Code></Li>
              <Li>Titre + complément de titre → <Code>&lt;unittitle&gt;</Code></Li>
              <Li>Dates de publication → <Code>&lt;unitdate&gt;</Code></Li>
              <Li>Auteurs personnes physiques et collectivités → <Code>&lt;origination&gt;</Code></Li>
              <Li>Description matérielle (dimensions, format, support) → <Code>&lt;physdesc&gt;</Code></Li>
              <Li>Langue principale → <Code>&lt;langmaterial&gt;</Code> (codes ISO 639-2/B : fre, eng, ger, lat&hellip;)</Li>
              <Li>Liens vers documents numériques (UNIMARC 856$u) → <Code>&lt;dao&gt;</Code> avec attribut <Code>xlink:href</Code></Li>
              <Li>Résumé / note de contenu (330$a) → <Code>&lt;scopecontent&gt;</Code></Li>
              <Li>Vedettes matières, personnes, lieux → <Code>&lt;controlaccess&gt;</Code></Li>
            </Ul>

            <H3>Identification de l'inventaire</H3>
            <P>Au moment de l'export, l'utilisateur précise :</P>
            <Ul>
              <Li><strong>Titre de l'inventaire</strong> (apparaît dans <Code>&lt;titleproper&gt;</Code>)</Li>
              <Li><strong>Identifiant de l'agence productrice</strong> (code normalisé, ex. <Code>FR-XXXX</Code>)</Li>
              <Li><strong>Nom de l'agence</strong> en clair</Li>
              <Li><strong>Identifiant du fonds</strong> (ex. <Code>XXXX-FONDS-2026-01</Code>)</Li>
              <Li><strong>Niveau archivistique</strong> : fonds, sous-fonds, série, etc.</Li>
            </Ul>

            <Tip>L'export est idempotent : exporter deux fois le même panier produit le même XML (à l'horodatage <Code>&lt;eventdatetime&gt;</Code> près). Il peut être conservé sous contrôle de version pour suivre l'évolution d'un fonds.</Tip>
          </>
        ),
      },
      {
        id: 'dam-clip-search', title: 'Recherche visuelle (image inversée)',
        content: (
          <>
            <H2>Recherche visuelle CLIP</H2>
            <P>QuadriSIGB embarque un moteur de recherche visuelle basé sur le modèle <strong>CLIP</strong> (Contrastive Language-Image Pre-training). Il permet de retrouver des images dans le fonds numérisé selon deux modes :</P>
            <Ul>
              <Li><strong>Image inversée</strong> : l'utilisateur fournit une image (téléversée), le système retourne les images du fonds qui lui ressemblent visuellement.</Li>
              <Li><strong>Recherche par description textuelle</strong> : l'utilisateur saisit un texte libre (« photographie d'une cour de prison », « gravure ancienne du XIXe »), le système retourne les images qui correspondent au sens de cette description, même si elles n'ont aucune métadonnée textuelle.</Li>
            </Ul>

            <H3>Quand l'utiliser</H3>
            <Ul>
              <Li>Retrouver une image dont on a une copie mais dont on a oublié les références.</Li>
              <Li>Identifier des doublons visuels sur un fonds iconographique.</Li>
              <Li>Permettre au public d'explorer un fonds patrimonial sans devoir saisir des mots-clés exacts.</Li>
              <Li>Compléter le catalogage : retrouver des images similaires non encore décrites pour les regrouper.</Li>
            </Ul>

            <H3>IA souveraine et confidentielle</H3>
            <P>Le modèle CLIP utilisé est <Code>clip-ViT-B-32-multilingual-v1</Code>, open source, exécuté <strong>100 % sur l'infrastructure du SIGB</strong>. Aucune image, aucune requête n'est transmise à un service tiers. Pas de GPU requis. Multilingue (50+ langues, dont le français).</P>

            <H3>Comment ça marche au quotidien</H3>
            <Ul>
              <Li>À l'upload d'une image dans une notice, son empreinte visuelle (vecteur 512D) est calculée automatiquement en tâche de fond et ajoutée à l'index.</Li>
              <Li>L'index est persisté sur disque (FAISS) et rechargé au démarrage de l'API ; la recherche reste instantanée même sur des dizaines de milliers d'images.</Li>
              <Li>Pour un fonds existant : depuis l'admin Bibliothèque numérique, lancer <strong>Réindexer le fonds</strong> (long, à exécuter pendant les heures creuses ; possibilité de limiter le lot pour tester).</Li>
            </Ul>

            <H3>Côté public (portail)</H3>
            <Ul>
              <Li>Page « Recherche visuelle » sur le portail : zone de glisser-déposer pour téléverser une image, ou barre de recherche pour décrire visuellement.</Li>
              <Li>Résultats affichés en mosaïque avec score de similarité (de 0 à 1) ; chaque vignette renvoie à la notice catalographique.</Li>
              <Li>Compatible avec les droits d'accès : les images en accès restreint ne remontent que pour les profils autorisés.</Li>
            </Ul>

            <H3>Limites connues</H3>
            <Ul>
              <Li>Les images très différentes du corpus d'entraînement de CLIP (typographies anciennes très spécifiques, plans techniques très abstraits) peuvent donner des résultats moins pertinents : combiner alors avec la recherche plein texte OCR.</Li>
              <Li>La recherche est sémantique, pas exacte : « gravure du XIXe » remontera des images qui ressemblent à des gravures anciennes en général, pas un classement chronologique strict.</Li>
              <Li>L'indexation initiale d'un fonds existant prend ~50 ms par image sur CPU récent ; 10 000 images ≈ 8 minutes.</Li>
            </Ul>

            <Tip>Utilisable comme outil d'aide au catalogage : sur une nouvelle image, lancer la recherche visuelle pour vérifier qu'elle n'est pas déjà dans le fonds (anti-doublon iconographique).</Tip>
          </>
        ),
      },
      {
        id: 'dam-av-player', title: 'Lecteur audio / vidéo',
        content: (
          <>
            <H2>Lecteur audio / vidéo natif</H2>
            <P>Les notices peuvent recevoir des fichiers audio et vidéo en plus des images et PDF. Le portail public les rend avec le lecteur HTML5 natif du navigateur : pas de plugin tiers, accessibilité conforme RGAA, support natif du seek (avance/recul instantané grâce aux requêtes Range HTTP).</P>

            <H3>Formats supportés</H3>
            <Ul>
              <Li><strong>Vidéo</strong> : MP4 (H.264 / HEVC), WebM (VP9, AV1), OGG, MOV</Li>
              <Li><strong>Audio</strong> : MP3, WAV, FLAC, M4A, OGG, Opus</Li>
              <Li>Le navigateur de l'usager doit pouvoir décoder le codec : préférer MP4/H.264 pour la vidéo (compatibilité universelle) et MP3 pour l'audio.</Li>
            </Ul>

            <H3>Métadonnées extraites automatiquement</H3>
            <P>À l'upload, QuadriSIGB lit le fichier avec <Code>libmediainfo</Code> et enregistre :</P>
            <Ul>
              <Li><strong>Durée</strong> totale (et version formatée « 1h 23min 04s »)</Li>
              <Li><strong>Codec vidéo</strong> et dimensions (largeur × hauteur)</Li>
              <Li><strong>Codec audio</strong> et nombre de canaux</Li>
              <Li><strong>Débit binaire</strong> global</Li>
            </Ul>
            <P>Ces informations s'affichent automatiquement sous le lecteur et alimentent les statistiques du fonds (durée totale par typologie, débit moyen, etc.).</P>

            <H3>Génération automatique de notices</H3>
            <P>Plutôt que de créer une fiche à la main puis d'y joindre le fichier, le bouton <Badge>Catalogage → Importer un média</Badge> crée la notice <strong>automatiquement</strong> à partir d'un fichier audio ou vidéo :</P>
            <Ul>
              <Li>Titre déduit du nom de fichier (nettoyé).</Li>
              <Li>Type de document <Code>numérique</Code>, zone <Code>200$b</Code> « Vidéo » ou « Document sonore ».</Li>
              <Li>Description matérielle (zone <Code>215</Code>) renseignée depuis les métadonnées : durée formatée + codecs.</Li>
              <Li>Le fichier est attaché à la notice et la fiche est ouverte directement pour compléter/valider.</Li>
            </Ul>
            <P>Endpoint : <Code>POST /api/notices/import-media</Code>. La notice est créée au statut <Code>valide</Code> et indexée immédiatement.</P>

            <H3>Limites de taille</H3>
            <Ul>
              <Li>Upload max : <strong>500 Mo</strong> par fichier (vs 20 Mo pour les images).</Li>
              <Li>Pour des fichiers plus lourds (longs-métrages, captations brutes), prévoir une étape de conversion / sous-échantillonnage avant import.</Li>
            </Ul>

            <H3>Accessibilité</H3>
            <Ul>
              <Li>Contrôles clavier (Espace = play/pause, flèches = seek, etc.) gérés nativement par les balises <Code>&lt;video&gt;</Code> et <Code>&lt;audio&gt;</Code>.</Li>
              <Li>Lisible par les lecteurs d'écran sans configuration supplémentaire.</Li>
              <Li>Pour ajouter des sous-titres : utiliser le format WebVTT (<Code>.vtt</Code>) : fonctionnalité à compléter dans une prochaine itération.</Li>
            </Ul>

            <Tip>Pour les podcasts ou captations longues, conserver un débit audio raisonnable (128 kbit/s suffit pour de la voix) : la bande passante côté usager est plus précieuse que la qualité maximale.</Tip>
          </>
        ),
      },
      {
        id: 'dam-geoloc', title: 'Géolocalisation des documents',
        content: (
          <>
            <H2>Géolocalisation des documents</H2>
            <P>Les documents numérisés dont l'image porte des coordonnées GPS (tag EXIF, fréquent sur les photographies) sont <strong>géolocalisés automatiquement à l'upload</strong> : quadriSIGB lit l'EXIF et enregistre latitude/longitude sur l'image.</P>
            <H3>Affichage cartographique</H3>
            <Ul>
              <Li><strong>Carte du portail</strong> : page <Code>/carte</Code> : tous les documents géolocalisés sont affichés sur une carte Leaflet / OpenStreetMap ; chaque repère ouvre la notice. Endpoint <Code>GET /api/public/carte</Code>.</Li>
              <Li><strong>Sur la fiche</strong> : une mini-carte « Localisation du document » apparaît automatiquement lorsque le document porte des coordonnées.</Li>
            </Ul>
            <Note><strong>Activation.</strong> Aucune : l'extraction GPS est automatique à chaque upload d'image, en best-effort (les images sans tag GPS sont simplement ignorées). La carte du portail se peuple au fur et à mesure des imports d'images géolocalisées.</Note>
          </>
        ),
      },
      {
        id: 'dam-liens-856', title: 'Liens de ressource (856) & liens cassés',
        content: (
          <>
            <H2>Liens de ressource électronique (856) et vérification</H2>
            <P>À chaque dépôt de fichier sur une notice, QuadriSIGB renseigne automatiquement la zone UNIMARC <Code>856$u</Code> (URL de la ressource électronique). Cela assure la portabilité du lien vers les exports normalisés (OAI Dublin Core, EAD3, MARC).</P>
            <H3>Vérification des liens cassés</H3>
            <P>Une tâche planifiée <strong>hebdomadaire</strong> contrôle l'intégrité de tous les liens 856 : présence des fichiers internes sur le stockage, et joignabilité des URL externes (requête HTTP). Les liens cassés sont listés dans <Badge>Administration → Liens cassés (DAM)</Badge> (permission <Code>catalogage</Code>), avec lien direct vers la notice concernée et code d'erreur.</P>
            <Note><strong>Activation.</strong> Automatique, aucune configuration. Le bouton « Vérifier maintenant » relance le contrôle à la demande ; la vérification programmée tourne chaque dimanche.</Note>
            <H3>API</H3>
            <Pre>{`GET  /api/dam/liens-casses   # liste des liens 856 cassés
POST /api/dam/verif-liens    # relancer la vérification`}</Pre>
          </>
        ),
      },
      {
        id: 'dam-droits', title: 'Droits d\'accès aux documents (contrats)',
        content: (
          <>
            <H2>Contrats d'accès au DAM</H2>
            <P>Les droits sur les documents numérisés se définissent par <strong>contrats nommés</strong> (page <Badge>Administration → Droits d'accès DAM</Badge>, permission <Code>catalogage</Code>). Chaque contrat combine six droits :</P>
            <Ul>
              <Li><strong>Consultation</strong> de la notice ; <strong>Accès image (BR)</strong> : affichage dans la visionneuse.</Li>
              <Li><strong>Téléchargement BR</strong> (basse résolution) et <strong>Téléchargement HD</strong> (haute résolution / original).</Li>
              <Li><strong>Impression</strong> ; <strong>Sans filigrane</strong> (sert l'image sans watermark).</Li>
            </Ul>
            <H3>Affectation</H3>
            <P>Un contrat est marqué <strong>défaut anonyme</strong> (visiteurs non connectés) et un autre <strong>défaut authentifié</strong> (usagers connectés). Un usager peut recevoir un contrat spécifique (champ <Code>dam_contrat_id</Code>). À l'installation, deux contrats sont créés : « Public anonyme » (consultation + BR filigranée) et « Usager authentifié » (+ téléchargement BR + impression).</P>
            <H3>Application</H3>
            <P>Sur le portail, les boutons de téléchargement (BR / HD) et d'impression de la visionneuse n'apparaissent que si le contrat du visiteur l'autorise. Le téléchargement passe par un endpoint bridé qui sert la basse ou la haute résolution selon le droit, et applique le filigrane sauf droit « sans filigrane ».</P>
            <Note><strong>Activation.</strong> Le modèle est actif d'emblée avec les deux contrats par défaut. Adapter les droits ou créer des contrats nommés (« Chercheur accrédité », « Étudiant en master »…) dans <Badge>Administration → Droits d'accès DAM</Badge>.</Note>
            <Pre>{`GET /api/public/dam/droits           # droits effectifs du demandeur
GET .../images/{id}/download?res=hd  # téléchargement bridé (br|hd)
CRUD /api/admin/dam-contrats         # gestion des contrats`}</Pre>
          </>
        ),
      },
      {
        id: 'dam-expositions', title: 'Expositions virtuelles',
        content: (
          <>
            <H2>Expositions virtuelles / dossiers numériques multimédias</H2>
            <P>QuadriSIGB permet de composer des <strong>parcours éditoriaux</strong> publiés sur le portail public à partir des fonds de la bibliothèque. Une exposition est une succession d'étapes typées (texte, galerie de notices, document, vidéo externe) dans lesquelles l'auteur peut citer des notices du catalogue, intégrer des contenus externes et raconter une histoire.</P>

            <H3>Cas d'usage</H3>
            <Ul>
              <Li>Valorisation d'un fonds patrimonial : parcours thématique sur un auteur, une époque, un genre.</Li>
              <Li>Dossier documentaire en marge d'une animation culturelle ou d'une exposition physique.</Li>
              <Li>Présentation d'une acquisition récente (« coup de projecteur »).</Li>
              <Li>Médiation autour d'un événement (mois du patrimoine, anniversaire, commémoration).</Li>
            </Ul>

            <H3>Côté administrateur</H3>
            <Ul>
              <Li><strong>Administration → Expositions</strong> : liste avec filtres (toutes / publiées / brouillons), création en un clic.</Li>
              <Li>Chaque exposition possède : titre, sous-titre, introduction (éditeur riche), couverture (image rattachée à une notice), statut (brouillon, publié, archivé).</Li>
              <Li>Les <strong>étapes</strong> du parcours sont ajoutées une à une. Chaque étape a un type : <Code>texte</Code> (contenu rédigé), <Code>galerie</Code> (mise en avant de notices), <Code>document</Code> (lien externe vers un PDF), <Code>video_externe</Code> (YouTube ou Vimeo embed automatique).</Li>
              <Li>Une étape peut référencer des notices du catalogue par leur identifiant : la première image de chaque notice est affichée en vignette, et le visiteur peut rebondir sur la fiche complète.</Li>
              <Li>Le statut <Code>publie</Code> rend l'exposition visible sur le portail, <Code>archive</Code> la retire des listes publiques tout en la conservant.</Li>
            </Ul>

            <H3>Côté visiteur</H3>
            <Ul>
              <Li>Page liste : <Code>/expositions</Code> : grille responsive avec couverture, titre, sous-titre et date de publication.</Li>
              <Li>Page détail : <Code>/expositions/&#123;slug&#125;</Code> : bannière, introduction, sommaire des étapes en chips, contenu de l'étape courante, galerie de notices liées et embeds vidéo.</Li>
              <Li>Navigation linéaire : boutons précédent / suivant + sommaire cliquable pour aller directement à une étape.</Li>
              <Li>Lien direct depuis chaque notice de la galerie vers la fiche bibliographique.</Li>
            </Ul>

            <H3>Slugs et URLs</H3>
            <P>Chaque exposition reçoit un <Code>slug</Code> dérivé automatiquement du titre (ASCII, tirets, minuscules). L'unicité est garantie en suffixant <Code>-2</Code>, <Code>-3</Code>, etc. en cas de collision. L'URL publique reste stable même si le titre change ultérieurement (le slug, lui, ne change que si l'administrateur le réécrit manuellement).</P>

            <H3>Activation (accès admin + exposition dans le menu public)</H3>
            <Ul>
              <Li><strong>Accès gestionnaire</strong> : le module est visible dans la sidebar admin sous « <strong>Expositions virtuelles</strong> » (icône étincelles). Permission requise : <Code>catalogage</Code> ou admin général.</Li>
              <Li><strong>Exposer la liste publique</strong> : aller dans <strong>Administration → Menu</strong>, cliquer <strong>Ajouter une entrée</strong>, libellé <Code>Expositions</Code>, URL <Code>/expositions</Code>, position selon le menu (souvent en tête de la rubrique « Découvrir »). Enregistrer.</Li>
              <Li><strong>Lien direct depuis l'accueil</strong> : possible via un bloc CMS (<strong>Administration → Blocs CMS</strong>) en y mettant une vignette qui pointe sur <Code>/expositions</Code>.</Li>
              <Li>Une exposition au statut <Code>publie</Code> est immédiatement visible sur <Code>/expositions</Code> sans manipulation supplémentaire.</Li>
            </Ul>

            <Tip>Pour préparer une exposition longue : commencer par créer l'ossature en mode brouillon (toutes les étapes vides avec leurs titres), puis revenir étape par étape pour rédiger le contenu. Le statut <Code>brouillon</Code> n'expose rien au public : sécurisé pour itérer tranquillement.</Tip>
          </>
        ),
      },
      {
        id: 'dam-participatif', title: 'Contributions participatives',
        content: (
          <>
            <H2>Contributions participatives portail public</H2>
            <P>Le portail public peut accueillir des contributions des lecteurs sur les notices et les documents numérisés : <strong>transcriptions</strong> (documents manuscrits), <strong>corrections d'OCR</strong> (texte reconnu automatiquement à amender), <strong>identifications</strong> (qui, où, quand pour une photographie), <strong>témoignages</strong> et <strong>annotations</strong>. Toutes les contributions passent en modération avant publication.</P>

            <H3>Activation (paramètres globaux)</H3>
            <P>Le module est <strong>désactivé par défaut</strong>. Pour l'activer, aller dans <strong>Administration → Paramètres généraux</strong> et modifier trois paramètres :</P>
            <Ul>
              <Li><Code>contributions_actif</Code> = <Code>1</Code> : active le module sur le portail public et l'onglet modération.</Li>
              <Li><Code>contributions_types_actifs</Code> = <Code>transcription,correction_ocr,identification,temoignage,annotation</Code> (csv ; retirer les types non souhaités).</Li>
              <Li><Code>contributions_anonymes</Code> = <Code>0</Code> (par défaut) pour exiger la connexion patron, <Code>1</Code> pour autoriser les anonymes (déconseillé en démarrage).</Li>
            </Ul>
            <P>Permission requise pour modifier ces paramètres : <Code>parametres</Code> ou admin général. Une fois <Code>contributions_actif=1</Code>, le bloc « Contributions des lecteurs » apparaît automatiquement sur toutes les fiches notices publiques, et l'entrée <strong>Contributions lecteurs</strong> est visible dans la sidebar admin pour les modérateurs (permission <Code>catalogage</Code>).</P>

            <H3>Côté lecteur</H3>
            <Ul>
              <Li>Bloc « Contributions des lecteurs » sur chaque fiche de notice publique, sous le document numérisé.</Li>
              <Li>Affichage des contributions déjà validées (date, prénom ou pseudonyme, type, contenu).</Li>
              <Li>Bouton « Proposer une contribution » → formulaire avec choix du type, zone de texte (5 à 50 000 caractères), signature facultative pour les anonymes.</Li>
              <Li>Anti-spam : 5 contributions en attente max par usager / heure (429 sinon).</Li>
              <Li>Message clair après soumission : « Votre contribution est en attente de modération ».</Li>
            </Ul>

            <H3>Côté modération</H3>
            <Ul>
              <Li>Page <strong>Administration → Contributions</strong> (<Code>/admin/contributions</Code>) avec filtres par statut (en attente / validées / rejetées) et par type.</Li>
              <Li>Chaque contribution affiche : type, lien vers la notice, auteur identifié (patron numéro + nom) ou signature anonyme, contenu complet, date.</Li>
              <Li>Actions : <strong>Valider</strong> (publication immédiate), <strong>Rejeter</strong> avec motif optionnel (visible en interne), <strong>Supprimer</strong> définitif.</Li>
              <Li>Validation et rejet horodatent l'événement et enregistrent l'identifiant du modérateur (auditabilité).</Li>
            </Ul>

            <H3>Vie privée / RGPD</H3>
            <Ul>
              <Li>Côté public, seul le <strong>prénom</strong> du contributeur (ou son libellé auto-déclaré, ou « Anonyme ») est affiché : jamais le nom complet ni le numéro de carte.</Li>
              <Li>Côté modération, l'identité complète est visible pour permettre la traçabilité.</Li>
              <Li>La suppression d'une contribution est définitive (DELETE physique) : pas d'archivage caché.</Li>
            </Ul>

            <Tip>Pour démarrer en douceur : laisser <Code>contributions_anonymes</Code> à 0 (oblige les patrons à se connecter), n'activer initialement que la <strong>transcription</strong> sur un fonds patrimonial pilote, et publier une charte de contribution sur une page CMS pour cadrer le ton attendu.</Tip>
          </>
        ),
      },
      {
        id: 'dam-recherche-visuelle-page', title: 'Page « Recherche visuelle »',
        content: (
          <>
            <H2>Page « Recherche visuelle » du portail</H2>
            <P>Le portail expose une page dédiée à la recherche visuelle, accessible via <Code>/recherche-visuelle</Code>. Elle propose deux modes alternatifs en un seul écran :</P>
            <Ul>
              <Li><strong>Par image</strong> : l'usager glisse-dépose ou sélectionne une image, le système retourne les images du fonds les plus proches visuellement, triées par score de similarité.</Li>
              <Li><strong>Par description</strong> : l'usager tape une description en français, le système retourne les images correspondantes (recherche sémantique CLIP).</Li>
            </Ul>

            <H3>Ergonomie</H3>
            <Ul>
              <Li>Zone de glisser-déposer avec changement visuel d'état (bordure animée).</Li>
              <Li>Aperçu immédiat de l'image téléversée + bouton « Effacer » pour repartir.</Li>
              <Li>Mosaïque responsive 2 → 4 colonnes selon la taille d'écran ; score de similarité (0-100 %) affiché sous chaque vignette.</Li>
              <Li>Chaque résultat est un lien direct vers la notice catalographique.</Li>
            </Ul>

            <H3>Cas d'indisponibilité</H3>
            <P>Si le module CLIP n'est pas activé sur l'installation (déploiement antérieur, hébergement ne permettant pas le modèle), la page reste accessible et affiche un message clair : « Le module de recherche visuelle n'est pas encore activé sur cette installation ». Aucune erreur technique exposée à l'usager final.</P>

            <H3>Activation (exposer la page dans le menu public)</H3>
            <P>La page existe à l'URL <Code>/recherche-visuelle</Code> dès le déploiement, mais elle n'apparaît dans le menu du portail que si on l'y ajoute :</P>
            <Ul>
              <Li>Aller dans <strong>Administration → Menu</strong> (sidebar gauche, section « Site public »).</Li>
              <Li>Cliquer <strong>Ajouter une entrée</strong>.</Li>
              <Li>Libellé : <Code>Recherche visuelle</Code> (ou un autre libellé, selon le vocabulaire de l'établissement).</Li>
              <Li>URL : <Code>/recherche-visuelle</Code>.</Li>
              <Li>Position : généralement après « Catalogue » ou dans un sous-menu « Découvrir le fonds ».</Li>
              <Li>Enregistrer. Le lien apparaît immédiatement sur le portail.</Li>
            </Ul>
            <P>Permission requise : <Code>parametres</Code> ou admin général (gestionnaire du menu CMS).</P>

            <H3>Pré-requis backend</H3>
            <Ul>
              <Li>L'API doit avoir le module CLIP chargé (image Docker construite avec <Code>clip-ViT-B-32-multilingual-v1</Code> pré-téléchargé : voir Dockerfile).</Li>
              <Li>Au moins une image doit avoir été indexée : sinon les recherches renvoient zéro résultat. Faire un premier <strong>Réindexer le fonds</strong> depuis l'admin Bibliothèque numérique.</Li>
            </Ul>
          </>
        ),
      },
    ],
  },
  {
    id: 'materiel', title: 'Matériel',
    sections: [
      {
        id: 'materiel-inventaire', title: 'Inventaire',
        content: (
          <>
            <H2>Gestion du matériel</H2>
            <P>Le module Matériel permet de gérer l'inventaire et le prêt d'équipements (tablettes, liseuses, robots, jeux vidéo, matériel d'animation…). Il est indépendant du module Circulation des documents.</P>

            <H3>Catégories</H3>
            <P>Configurer les catégories de matériel dans <Badge>Administration → Catégories matériel</Badge>. Chaque catégorie définit une durée de prêt par défaut.</P>
            <Ul>
              <Li>Exemples : Tablettes, Liseuses, Robots éducatifs, Jeux vidéo, Matériel d'animation</Li>
            </Ul>

            <H3>Inventaire</H3>
            <P>Accessible via <Badge>Matériel → Inventaire</Badge>. Liste tous les équipements avec filtres par catégorie, état et recherche texte.</P>
            <Ul>
              <Li><strong>Nom</strong> : identifiant de l'équipement</Li>
              <Li><strong>Marque / Modèle</strong> : pour le suivi technique</Li>
              <Li><strong>N° série / Code-barres</strong> : identification unique</Li>
              <Li><strong>État</strong> : fonctionnel (vert), en panne (rouge), en réparation (ambre), réformé (gris)</Li>
              <Li><strong>Date d'achat / Fin de garantie</strong> : suivi patrimonial, alerte si garantie expirée</Li>
              <Li><strong>Prix</strong> : pour le suivi budgétaire</Li>
            </Ul>
            <Note>Un équipement ne peut être supprimé s'il a des réservations actives.</Note>
            <H3>Export CSV</H3>
            <P>Bouton <Badge>Export CSV</Badge> en haut de l'inventaire. Exporte la liste filtrée (catégorie, état) au format CSV avec séparateur point-virgule, encodage UTF-8 BOM pour ouverture directe dans Excel.</P>
            <H3>Historique de maintenance</H3>
            <P>Bouton <strong>horloge</strong> sur chaque item pour ouvrir le log de maintenance :</P>
            <Ul>
              <Li>4 types d'intervention : panne, réparation, maintenance préventive, autre</Li>
              <Li>Champs : description, coût, prestataire</Li>
              <Li>Historique chronologique avec auteur et date</Li>
            </Ul>
            <H3>Scan code-barres</H3>
            <P>L'API <Code>POST /api/materiel/scan?code_barres=...</Code> permet de scanner un code-barres matériel et retourne l'item avec sa réservation en cours le cas échéant.</P>
          </>
        ),
      },
      {
        id: 'materiel-reservations', title: 'Réservations',
        content: (
          <>
            <H2>Réservations de matériel</H2>
            <P>Accessible via <Badge>Matériel → Réservations</Badge>. Vue calendrier par semaine, avec une ligne par équipement fonctionnel.</P>

            <H3>Créer une réservation</H3>
            <Ul>
              <Li>Cliquer sur une case vide dans la grille, ou sur le bouton <Badge>Réserver</Badge></Li>
              <Li>Choisir l'équipement, les dates de début et fin, et un motif (animation, classe, formation…)</Li>
              <Li>Le système vérifie automatiquement les <strong>conflits de dates</strong> : impossible de réserver un créneau déjà pris</Li>
            </Ul>

            <H3>Cycle de vie d'une réservation</H3>
            <Ul>
              <Li><strong>Réservée</strong> : créneau bloqué, en attente du jour J</Li>
              <Li><strong>En cours</strong> : l'équipement est sorti (cliquer sur la réservation pour passer en cours)</Li>
              <Li><strong>Rendue</strong> : l'équipement est revenu (cliquer à nouveau pour marquer rendu)</Li>
              <Li><strong>Annulée</strong> : réservation supprimée</Li>
            </Ul>
            <P>Les couleurs dans le calendrier sont attribuées par catégorie de matériel.</P>
          </>
        ),
      },
      {
        id: 'materiel-dashboard', title: 'Tableau de bord',
        content: (
          <>
            <H2>Tableau de bord matériel</H2>
            <P>Accessible via <Badge>Matériel → Tableau de bord</Badge>. Vue synthétique de l'état du parc :</P>
            <Ul>
              <Li>8 indicateurs : total, fonctionnels, en panne, en réparation, réservations en cours/à venir, retards, garanties expirées</Li>
              <Li><strong>Alertes retards</strong> : liste des équipements non rendus à la date prévue avec nombre de jours de retard</Li>
              <Li><strong>Garanties expirantes</strong> : équipements dont la garantie expire sous 30 jours</Li>
              <Li><strong>Équipements en panne</strong> : liste pour suivi de réparation</Li>
            </Ul>
          </>
        ),
      },
    ],
  },
  {
    id: 'admin', title: 'Administration',
    sections: [
    {
      id: 'admin-overview', title: 'Gestion des utilisateurs pro',
      content: (
        <>
          <H2>Utilisateurs pro</H2>
          <P>Les utilisateurs pro sont les bibliothécaires et administrateurs qui utilisent le SIGB. Accessible via <Badge>Administration → Utilisateurs</Badge> (réservé à l'administrateur général).</P>
          <H3>Niveaux de droits</H3>
          <Ul>
            <Li><strong>Administrateur général</strong> : accès total à toutes les fonctionnalités, voit tous les menus d'administration</Li>
            <Li><strong>Utilisateur</strong> : accès standard (circulation, catalogage, usagers). Peut recevoir des permissions supplémentaires sur des modules spécifiques via les toggles ci-dessous</Li>
            <Li><strong>Démonstration</strong> : voit tout (tous les menus, toutes les pages, comme un administrateur général) mais ne peut rien modifier. Toute tentative de création, modification ou suppression est bloquée. Idéal pour les démonstrations et les accès visiteurs</Li>
          </Ul>

          <H3>Expiration de l'accès dans le temps</H3>
          <P>Chaque compte agent peut recevoir une <strong>date d'expiration d'accès</strong> (champ <em>Expiration de l'accès</em> du formulaire). Vide = accès sans limite. Au-delà de cette date, la <strong>connexion est refusée</strong> (« Accès expiré ») et une <strong>tâche planifiée quotidienne désactive</strong> le compte. Utile pour les vacataires, stagiaires et prestataires. C'est complémentaire des <strong>droits par personne</strong> (permissions par module) et du <strong>périmètre de sites</strong> déjà gérés.</P>

          <H3>Permissions granulaires</H3>
          <P>Chaque utilisateur (sauf administrateur général qui a tout par défaut) peut recevoir des permissions par module. Les permissions sont regroupées en trois catégories :</P>
          <Ul>
            <Li><strong>Modules métier</strong> : catalogage (avancé), Circulation (avancé), Usagers (avancé), Périodiques</Li>
            <Li><strong>Modules complémentaires</strong> : planning RH, Action culturelle, Matériel</Li>
            <Li><strong>Configuration</strong> : RFID, Paramètres, Site public</Li>
          </Ul>
          <P>Les permissions conditionnent l'affichage du menu d'administration : seuls les éléments correspondant aux modules autorisés apparaissent dans la barre latérale. Un utilisateur sans aucune permission ne voit pas le lien "Administration".</P>
          <P>Les permissions sont également vérifiées côté serveur : chaque endpoint d'administration exige la permission du module correspondant ou le rôle administrateur général.</P>

          <H3>Sécurité</H3>
          <Ul>
            <Li>Authentification par JWT (token valide 12h)</Li>
            <Li>Mots de passe hashés en bcrypt</Li>
            <Li>Le champ mot de passe n'est pas affiché en modification : cliquer sur "Changer le mot de passe" pour y accéder</Li>
            <Li>Les permissions sont stockées dans le token JWT et vérifiées à chaque requête</Li>
          </Ul>
        </>
      ),
    },
    {
      id: 'admin-habilitations', title: 'Profils nommés d\'habilitation',
      content: (
        <>
          <H2>Profils nommés d'habilitation</H2>
          <P>Les droits d'un agent se règlent compte par compte : un rôle, puis une case cochée par module accessible. Ce réglage cesse de suffire dans un service qui compte cent personnes, parce que la définition de ce qu'est « un moniteur étudiant » n'existe alors nulle part : elle est répartie dans autant de fiches que de comptes. Le profil nommé lui donne un endroit. Il porte un code, un libellé, un rôle et le jeu de modules qui va avec, s'attribue à des comptes, et se modifie une fois pour tous ses titulaires.</P>

          <H3>Chemin d'activation</H3>
          <P>Il n'y a rien à activer. La table <Code>profils_habilitation</Code> et la colonne <Code>utilisateurs.profil_id</Code> sont créées au démarrage de l'application, par la même migration automatique que le reste du schéma. L'écran s'ouvre par <Badge>Administration → Habilitations</Badge>, réservé à l'administrateur général, et figure aussi bien dans le menu principal que dans la barre latérale de la section d'administration. Un service qui n'en veut pas laisse la liste vide : les comptes continuent alors de porter des droits individuels, exactement comme avant.</P>

          <H3>Créer un profil et l'attribuer</H3>
          <Ol>
            <Li>Onglet <Badge>Profils</Badge>, bouton <Badge>Nouveau profil</Badge>. Le code sert aux échanges et aux journaux, le nom sert aux écrans.</Li>
            <Li>Choisir le rôle, puis cocher les modules accordés. Un profil sans module accordé reste valide : il décrit un compte qui accède à la circulation courante sans aucun écran d'administration.</Li>
            <Li>Enregistrer, puis <Badge>Titulaires</Badge> sur la ligne du profil. La liste de gauche montre les comptes déjà rattachés, celle de droite les comptes disponibles.</Li>
            <Li>Sélectionner un ou plusieurs comptes et valider par <Badge>Attribuer</Badge>. Le rôle et les modules du profil <strong>remplacent</strong> les droits que ces comptes portaient.</Li>
          </Ol>
          <P>Modifier ensuite le profil descend sur tous ses titulaires en une opération. Ouvrir le module Périodiques aux quarante moniteurs d'un réseau devient une case à cocher au lieu de quarante fiches à rouvrir.</P>

          <H3>L'écart au profil</H3>
          <P>Un compte peut s'écarter de son profil, parce qu'un administrateur a modifié ses modules directement depuis <Badge>Administration → Utilisateurs</Badge>. Cet écart n'est pas interdit : ouvrir un module à une personne pour la durée d'un remplacement est une décision légitime. Ce qui n'est pas acceptable, c'est qu'il reste invisible. Chaque titulaire affiche donc son état de conformité, et l'écart est détaillé module par module. Le bouton <Badge>Réappliquer</Badge> de la ligne du profil remet tous ses titulaires sur les droits déclarés.</P>

          <H3>La page de suivi</H3>
          <P>L'onglet <Badge>Suivi des habilitations</Badge> produit la matière de la revue annuelle des droits. Cinq compteurs cliquables filtrent le tableau : nombre total de comptes, accès fermés, comptes sans profil, comptes en écart, comptes sans action depuis six mois. Un tableau des comptes par rôle donne pour chacun le total et le nombre de comptes réellement ouverts, parce que quinze comptes d'administration générale dont douze désactivés n'appellent pas la même conversation que quinze comptes ouverts. Un second tableau liste les titulaires de chaque profil.</P>
          <P>Le tableau des comptes réunit, pour chaque agent, son rôle, son profil et son écart éventuel, son état et la date de sa dernière action. L'état résume trois colonnes qui ferment un accès pour des raisons différentes : la désactivation, la date de fin d'accès dépassée et le verrou consécutif à des échecs de connexion. Les afficher séparément obligerait le lecteur à faire lui-même la synthèse, et c'est là que se perdent les comptes qui auraient dû être fermés.</P>

          <H3>D'où vient la date de dernière action</H3>
          <P>Elle est reconstituée à partir de deux journaux. Le journal de sécurité connaît les connexions et les changements de droits ; l'historique de catalogage connaît le travail quotidien sur les notices. Un agent qui catalogue tous les jours sans jamais rien administrer paraîtrait dormant si l'on ne regardait que le premier. La date retenue est la plus récente des deux, avec la nature de l'action et le nombre de jours écoulés.</P>

          <Note>Supprimer un profil ne retire aucun droit à ses titulaires : ils redeviennent des comptes à droits individuels. Un ménage dans les libellés ne doit pas se transformer en interruption de service au comptoir. Détacher un compte produit le même effet : il cesse seulement de tenir ses droits du profil.</Note>
          <Tip>Pour préparer la revue annuelle, filtrer sur <Badge>sans action depuis 180 jours</Badge> puis sur <Badge>en écart au profil</Badge>.</Tip>

          <H3>Interface de programmation</H3>
          <Code block>{`GET    /api/admin/habilitations/vocabulaire            # modules, rôles, états connus
GET    /api/admin/habilitations/profils
POST   /api/admin/habilitations/profils
PUT    /api/admin/habilitations/profils/{id}?propager=true
DELETE /api/admin/habilitations/profils/{id}
GET    /api/admin/habilitations/profils/{id}/titulaires
POST   /api/admin/habilitations/profils/{id}/titulaires
DELETE /api/admin/habilitations/profils/{id}/titulaires/{utilisateur_id}
POST   /api/admin/habilitations/profils/{id}/reappliquer
GET    /api/admin/habilitations/suivi?inactifs_depuis_jours=180`}</Code>
        </>
      ),
    },
    {
      id: 'admin-site-complements', title: 'Compléments de la fiche d\'une bibliothèque',
      content: (
        <>
          <H2>Compléments de la fiche d'une bibliothèque</H2>
          <P>La fiche d'une bibliothèque portait une seule adresse, qui servait à la fois au public, au transporteur et au service financier. Ces trois adresses ne coïncident presque jamais dans une université : les livres arrivent par un quai de livraison, les factures partent vers un service facturier central, et l'adresse publiée dans le catalogue est celle de la porte d'entrée. Quatre compléments s'ajoutent donc à la fiche : les adresses de livraison et de facturation, les correspondants par fonction, les plages d'adresses réseau reconnues et les imprimantes rattachées.</P>

          <H3>Chemin d'activation</H3>
          <P>Rien à activer. Les colonnes de livraison et de facturation sont ajoutées à la table <Code>sites</Code> au démarrage, et les tables <Code>site_contacts</Code>, <Code>site_plages_ip</Code> et <Code>site_imprimantes</Code> sont créées par la même migration. L'écran s'ouvre par <Badge>Administration → Sites / Bibliothèques</Badge>. Les deux adresses complémentaires se saisissent dans les onglets <Badge>Livraison</Badge> et <Badge>Facturation</Badge> de la fiche ; les trois listes rattachées s'ouvrent par le bouton <Badge>Compléments</Badge> de la ligne d'une bibliothèque. La lecture est ouverte à tout agent connecté, l'écriture réservée à l'administrateur général : un agent de banque de prêt doit pouvoir lire le nom de l'imprimante d'étiquettes de son site sans détenir le droit de la reconfigurer.</P>

          <H3>Adresses de livraison et de facturation</H3>
          <P>Les deux blocs sont facultatifs et retombent sur l'adresse postale lorsqu'ils sont vides : une bibliothèque qui reçoit ses colis par sa porte d'entrée n'a rien à saisir. Le bloc de livraison porte le destinataire, l'adresse complète, la personne à prévenir et les créneaux de réception acceptés, mention que le transporteur lit sur le bon et qui évite les présentations hors horaire. Le bloc de facturation porte la raison sociale, l'adresse, le courriel, le SIRET et le code service attendu par le portail de facturation. La liste des bibliothèques signale d'un coup d'œil celles dont la livraison ou la facturation est distincte.</P>

          <H3>Correspondants par fonction</H3>
          <P>Un contact est identifié par sa <strong>fonction</strong> et non par son nom, parce que c'est la fonction qui survit au départ de la personne et c'est elle qu'un fournisseur ou un collègue cherche. Le nom peut donc rester vide le temps d'une vacance de poste sans que la ligne perde son sens : elle s'affiche alors comme poste vacant. Chaque correspondant porte un courriel, un téléphone, une note et un indicateur d'activité.</P>

          <H3>Plages d'adresses réseau</H3>
          <P>Une plage se note en notation CIDR. L'adresse d'un poste est acceptée à la place de celle du sous-réseau et ramenée à ce dernier : <Code>193.51.24.17/24</Code> devient <Code>193.51.24.0/24</Code>. Une plage illisible est refusée à la saisie avec un message explicite plutôt qu'enregistrée pour échouer plus tard. Chaque plage déclare son usage, ce qui n'entre pas dans le calcul mais oriente la lecture le jour où un accès est refusé et qu'il faut comprendre pourquoi.</P>
          <P>Un encadré <Badge>Vérifier une adresse</Badge> montre, en bas de la liste, quelle bibliothèque une adresse donnée désigne. La règle appliquée est celle du préfixe le plus long : une salle de lecture déclarée à l'intérieur d'une plage de campus désigne la bibliothèque et non le campus.</P>

          <H3>Imprimantes rattachées</H3>
          <P>Chaque imprimante porte un nom d'usage, lisible par l'agent, et un <strong>nom de file</strong>, qui est la chaîne exacte que le poste expose au pilote d'impression. Confondre les deux condamne l'un des deux usages. L'imprimante déclare son usage prévu (étiquettes, tickets, reçus, impression courante) et peut être marquée par défaut : une seule le reste par usage et par bibliothèque, les autres étant démarquées automatiquement. Deux imprimantes d'étiquettes marquées par défaut donneraient un tirage au sort à chaque impression, et l'agent croirait à une panne intermittente.</P>

          <Note>La suppression d'une bibliothèque emporte ses correspondants, ses plages et ses imprimantes : aucune de ces lignes n'a de sens détachée de son site.</Note>
          <Tip>La reconnaissance par adresse sert aussi à un poste qui s'ignore : l'appel sans paramètre utilise l'adresse de l'appelant et renvoie, avec la bibliothèque, la liste de ses imprimantes en service.</Tip>

          <H3>Interface de programmation</H3>
          <Code block>{`GET|POST         /api/sites/{id}/contacts
PUT|DELETE       /api/sites/{id}/contacts/{contact_id}
GET|POST         /api/sites/{id}/plages-ip
PUT|DELETE       /api/sites/{id}/plages-ip/{plage_id}
GET|POST         /api/sites/{id}/imprimantes
PUT|DELETE       /api/sites/{id}/imprimantes/{imprimante_id}
GET              /api/sites/reconnaissance?ip=193.51.24.17`}</Code>
        </>
      ),
    },
    {
      id: 'admin-fermetures-communes', title: 'Fermetures communes à l\'établissement',
      content: (
        <>
          <H2>Fermetures communes à l'établissement</H2>
          <P>Le calcul des dates de retour tient les calendriers de fermeture à trois niveaux : l'établissement, un regroupement de bibliothèques et une bibliothèque, la déclaration la plus fine l'emportant. Chaque fermeture porte en outre son mode, qui décide de son effet sur les prêts. Ce qui manquait était le moyen de dire l'inverse de ce que dit l'établissement : une bibliothèque de garde qui ouvre le jour où tout le reste ferme n'avait aucune façon de le déclarer, puisqu'une ligne de portée bibliothèque ne pouvait que fermer davantage. La dérogation d'ouverture comble ce trou, et la génération du calendrier des jours fériés évite d'avoir à saisir onze dates par an et par bibliothèque.</P>

          <H3>Chemin d'activation</H3>
          <P>Rien à activer. Les colonnes <Code>ouverture</Code> et <Code>source</Code> sont ajoutées à la table <Code>fermetures_exceptionnelles</Code> au démarrage de l'application. L'écran s'ouvre par <Badge>Administration → Horaires</Badge>. Le calendrier affiché est celui de la bibliothèque sélectionnée dans la barre d'onglets, fermetures héritées comprises.</P>

          <H3>Saisir une fermeture au bon niveau</H3>
          <P>Le formulaire de déclaration commence par le niveau : <strong>Établissement</strong> vaut pour toutes les bibliothèques, <strong>Réseau</strong> pour celles qui y sont rattachées, <strong>Cette bibliothèque seulement</strong> pour la seule bibliothèque affichée. Une fermeture de fin d'année se saisit donc une fois, sans désigner de bibliothèque, et apparaît immédiatement dans le calendrier des onze bibliothèques du réseau. Chaque ligne du calendrier dit d'où elle vient, et une ligne héritée ne se supprime pas depuis l'écran d'une bibliothèque : elle se modifie au niveau où elle est déclarée.</P>
          <P>Le second choix est l'effet sur les prêts. <strong>Décomptée</strong> allonge la durée du prêt d'autant, ce qui convient au jour férié isolé. <strong>Non décomptée</strong> laisse la durée inchangée et fait glisser la date de retour à la réouverture, ce qui convient à une fermeture estivale. <strong>Retour fixe</strong> impose une date commune à tous les prêts dont l'échéance tombe dans la période, pratique courante à l'approche des congés.</P>

          <H3>S'écarter d'une fermeture commune</H3>
          <P>Sur toute fermeture héritée, un bouton <Badge>S'en écarter</Badge> pose en un clic une dérogation locale couvrant exactement la période. La ligne créée porte la mention <em>ouverture maintenue</em>, et la fermeture héritée signale désormais que cette bibliothèque s'en écarte déjà. La même déclaration se compose à la main en cochant <em>La bibliothèque reste ouverte sur cette période</em> dans le formulaire, ce qui permet d'en choisir librement les bornes.</P>
          <P>La dérogation ne vaut que par la règle de préséance : c'est parce que la déclaration la plus fine l'emporte qu'une ligne de bibliothèque peut contredire une ligne d'établissement. Elle l'emporte aussi sur l'horaire hebdomadaire, seul ordre qui la rende utilisable pour une permanence de dimanche en période d'examens. Une dérogation ne se décompte jamais et annule le retour fixe hérité : la journée redevient un jour ordinaire pour le calcul.</P>

          <H3>Jours fériés</H3>
          <P>Le bloc <Badge>Jours fériés</Badge> inscrit les onze jours fériés d'une année civile au niveau de l'établissement, décomptés de la durée des prêts. Les quatre dates mobiles sont calculées à partir de Pâques, sans dépendance extérieure à maintenir. Une case ajoute le Vendredi saint et la Saint-Étienne pour les établissements soumis au droit local d'Alsace-Moselle.</P>
          <P>L'opération se rejoue sans risque : elle ne crée que les fériés absents et rend le compte de ceux qui étaient déjà là. Le retrait, symétriquement, ne supprime que les lignes que la génération a produites, reconnaissables à leur origine. Une fermeture estivale saisie à la main pendant la même année n'est jamais concernée.</P>

          <Note>Les fermetures communes entrent dans tous les calculs de circulation, prolongation comprise. La prolongation d'un prêt ne peut donc plus tomber un jour où l'établissement ferme, ce qui n'était pas le cas des calendriers déclarés au seul niveau d'une bibliothèque.</Note>
          <Tip>Générer les fériés de l'année à venir en même temps que la saisie des fermetures de vacances : le calendrier complet est alors visible avant que les premiers prêts de la rentrée ne soient enregistrés.</Tip>

          <H3>Interface de programmation</H3>
          <Code block>{`GET    /api/admin/site-public/fermetures?site_id=7
GET    /api/admin/site-public/fermetures/heritage?site_id=7
GET    /api/admin/site-public/fermetures/modes        # portées, modes, origines
POST   /api/admin/site-public/fermetures              # portee, mode, ouverture
PUT    /api/admin/site-public/fermetures/{id}
DELETE /api/admin/site-public/fermetures/{id}
POST   /api/admin/site-public/fermetures/jours-feries # {annee, droit_local}
DELETE /api/admin/site-public/fermetures/jours-feries/{annee}`}</Code>
        </>
      ),
    },
    {
      id: 'admin-planning', title: 'Planning RH',
      content: (
        <>
          <H2>Planning RH (Bibsolver)</H2>
          <P>Module de planification des agents, propulsé par <strong>Bibsolver</strong> (solveur OR-Tools). Fonctionne en bridge API : le moteur de calcul tourne sur une instance Bibsolver séparée.</P>

          <H3>Activation</H3>
          <P>Dans <Badge>Administration → Paramètres généraux</Badge> :</P>
          <Ul>
            <Li><Code>bibsolver_url</Code> : URL de l'instance Bibsolver</Li>
            <Li><Code>bibsolver_api_key</Code> : token JWT Bibsolver</Li>
            <Li><Code>bibsolver_actif</Code> : passer à 1</Li>
          </Ul>

          <H3>Synchronisation des agents</H3>
          <P>Le bouton <Badge>Sync agents</Badge> pousse les utilisateurs pro actifs de QuadriSIGB vers Bibsolver (matching par email). Pas de double saisie.</P>

          <H3>Fonctionnalités</H3>
          <Ul>
            <Li><strong>Lancer le solveur</strong> : choisir bibliothèque + semaine, le solveur optimise le planning</Li>
            <Li><strong>Historique</strong> : tous les plannings générés avec statut (brouillon/publié)</Li>
            <Li><strong>Agents</strong> : vue des agents synchronisés avec catégorie et type</Li>
            <Li><strong>Lien Bibsolver complet</strong> : bouton pour accéder à l'interface complète (grilles, postes, absences, poids du solveur)</Li>
          </Ul>
          <Note>Le module Planning dans QuadriSIGB est une vue intégrée. Pour la configuration avancée (grilles de demande, postes, poids du solveur, absences), utilisez l'interface Bibsolver complète.</Note>
        </>
      ),
    },
    {
      id: 'admin-action-culturelle', title: 'Action culturelle',
      content: (
        <>
          <H2>Action culturelle</H2>
          <P>Gestion des événements (animations, formations, ateliers, expositions, spectacles, rencontres). Accessible via <Badge>Action culturelle → Événements</Badge>.</P>

          <H3>Événements</H3>
          <Ul>
            <Li>7 catégories : animation, formation, atelier, exposition, spectacle, rencontre, autre</Li>
            <Li>Public cible : tout public, enfants, ados, adultes, familles, professionnels</Li>
            <Li>Capacité, lieu, intervenant, tarif (gratuit ou payant)</Li>
            <Li>Statut : brouillon → publié → terminé (ou annulé)</Li>
            <Li>Publication sur le site public (désactivable par événement)</Li>
          </Ul>

          <H3>Inscriptions</H3>
          <Ul>
            <Li>Inscription depuis l'interface pro ou depuis le site public (sans auth)</Li>
            <Li>Gestion des places : inscription automatique ou liste d'attente si complet</Li>
            <Li>Pointage de présence : marquer les inscrits comme présents/absents</Li>
          </Ul>

          <H3>Rappels automatiques avant l'événement</H3>
          <P>Une tâche planifiée envoie chaque jour un <strong>rappel par courriel</strong> aux personnes inscrites (statut <em>inscrit</em>) des événements dont la date approche. Le délai est paramétrable (<Code>ac_rappel_jours_avant</Code>, 2 jours par défaut) ; chaque inscription n'est relancée qu'une fois (horodatage <Code>rappel_le</Code>). Un envoi manuel est aussi possible : <Code>POST /api/action-culturelle/evenements/{'{'}id{'}'}/rappels</Code> (option <Code>force=true</Code> pour renvoyer). Ce mécanisme complète la <strong>promotion automatique depuis la liste d'attente</strong> en cas de désistement.</P>

          <H3>Rapport SLL (codes H)</H3>
          <P>L'endpoint <Code>GET /api/action-culturelle/stats?annee=</Code> fournit les statistiques d'animation par catégorie (nombre d'événements, fréquentation) pour alimenter les codes H du rapport SLL.</P>
        </>
      ),
    },
    {
      id: 'admin-support', title: 'Support',
      content: (
        <>
          <H2>Module Support</H2>
          <P>Système de tickets intégré pour la gestion des demandes usagers et incidents techniques. Accessible via <Badge>Support → Tickets</Badge>.</P>

          <H3>Triage IA automatique</H3>
          <P>À la création d'un ticket, Claude IA analyse le titre et la description pour :</P>
          <Ul>
            <Li>Produire un <strong>diagnostic</strong> en une phrase</Li>
            <Li>Proposer une <strong>réponse</strong> concrète (ajoutée comme premier commentaire)</Li>
            <Li>Évaluer l'<strong>urgence</strong> : faible, normale, haute</Li>
          </Ul>
          <Note>Le triage IA nécessite une clé API Anthropic configurée dans la variable d'environnement ANTHROPIC_API_KEY. Sans clé, les tickets sont créés sans triage.</Note>

          <H3>Workflow</H3>
          <Ul>
            <Li><strong>Ouvert</strong> → <strong>En cours</strong> (prise en charge par un agent)</Li>
            <Li><strong>En cours</strong> → <strong>Résolu</strong> (problème traité)</Li>
            <Li><strong>Résolu</strong> → <strong>Fermé</strong> (clôture définitive)</Li>
          </Ul>

          <H3>Catégories</H3>
          <P>Prêt/retour, inscription, catalogue, réservation, informatique, suggestion, autre.</P>

          <H3>Commentaires</H3>
          <P>Fil de discussion sur chaque ticket. Les commentaires IA sont affichés en violet, les commentaires agent en bleu, les commentaires usager en gris.</P>
        </>
      ),
    },
    {
      id: 'admin-amendes', title: 'Amendes & suspensions',
      content: (
        <>
          <H2>Amendes & suspensions</H2>
          <P>Accessible via <Badge>Circulation → Amendes</Badge>. Deux onglets : amendes de retard et suspensions d'usagers.</P>

          <H3>Amendes de retard</H3>
          <Ul>
            <Li>Générées automatiquement par le module Circulation selon les règles configurées</Li>
            <Li>Statuts : <strong>en cours</strong>, <strong>payée</strong>, <strong>annulée</strong>, <strong>dispensée</strong></Li>
            <Li>Affichage du nombre de jours de retard, montant, usager et date</Li>
            <Li>Actions : marquer comme payée, annuler ou dispenser</Li>
          </Ul>

          <H3>Suspensions</H3>
          <Ul>
            <Li>Un usager suspendu ne peut plus emprunter pendant la durée de suspension</Li>
            <Li>Champs : date de début, date de fin, motif</Li>
            <Li>Possibilité de lever une suspension avant son terme</Li>
          </Ul>
        </>
      ),
    },
    {
      id: 'admin-notifications', title: 'Notifications',
      content: (
        <>
          <H2>Notifications usagers</H2>
          <P>Accessible via <Badge>Administration → Notifications</Badge>. Configuration des lettres de rappel envoyées aux usagers.</P>

          <H3>Types de notification</H3>
          <Ul>
            <Li><strong>Documents en retard</strong> : relance automatique des prêts dépassés</Li>
            <Li><strong>Réservation disponible</strong> : notification quand un document réservé est prêt à retirer</Li>
            <Li><strong>Abonnement expirant</strong> : rappel avant expiration de l'abonnement</Li>
          </Ul>

          <H3>Canaux</H3>
          <P>Chaque type de notification peut être envoyé par un ou plusieurs canaux :</P>
          <Ul>
            <Li><strong>Email</strong> : nécessite la configuration SMTP dans les paramètres généraux</Li>
            <Li><strong>SMS</strong> : nécessite un fournisseur SMS configuré</Li>
            <Li><strong>Papier</strong> : génération de lettres imprimables (PDF)</Li>
          </Ul>

          <H3>Modèles personnalisables</H3>
          <P>Chaque notification dispose d'un modèle de message (objet + corps) avec des variables de fusion :</P>
          <Ul>
            <Li><Code>{"{{prenom}}"}</Code>, <Code>{"{{nom}}"}</Code>, <Code>{"{{nom_bibliotheque}}"}</Code> : informations usager/bibliothèque</Li>
            <Li><Code>{"{{nb_documents}}"}</Code>, <Code>{"{{liste_documents}}"}</Code> : pour les retards</Li>
            <Li><Code>{"{{titre}}"}</Code>, <Code>{"{{auteur}}"}</Code>, <Code>{"{{date_expiration_resa}}"}</Code> : pour les réservations</Li>
          </Ul>
          <Tip>Le bouton Aperçu permet de visualiser le rendu du message avec des données fictives avant activation.</Tip>
        </>
      ),
    },
    {
      id: 'admin-courriels-html', title: 'Habiller les courriels de notification',
      content: (
        <>
          <H2>Habillage HTML des courriels</H2>
          <P>Les modèles de notification se saisissent en texte brut, et c'est voulu : un bibliothécaire doit pouvoir corriger une lettre de rappel sans écrire une balise. Le message qui partait ensuite arrivait tel quel, sans logo, sans identification visuelle de l'établissement, difficile à distinguer d'un courrier indésirable. L'habillage se fabrique désormais au moment de l'envoi, à partir du même texte : le modèle reste lisible et modifiable, l'apparence est tenue par le logiciel.</P>

          <H3>Chemin d'activation</H3>
          <P>L'habillage est actif à l'installation. Il se coupe et se rallume depuis <Badge>Administration → Notifications</Badge>, onglet <strong>Modèles</strong>, bloc <strong>Habillage des courriels</strong> placé en tête de la liste. La bascule est immédiate et vaut pour les trois types de notification comme pour les autres messages du système. Le paramètre correspondant est <Code>courriel_habillage_html</Code>.</P>

          <H3>D'où viennent le logo et les couleurs</H3>
          <P>Aucune charte ne se règle ici. L'en-tête reprend le logo et la couleur principale saisis dans <Badge>Administration → Personnalisation</Badge>, ceux-là mêmes qui habillent le catalogue public. Le pied de page reprend le nom de la bibliothèque, l'adresse publique du catalogue et le contenu libre du pied de page. Un changement d'identité visuelle se fait donc en un seul endroit et se voit partout : sur le catalogue, sur les courriels, sans risque qu'une des deux chartes reste en arrière. À défaut de logo, l'en-tête porte le nom de l'établissement en toutes lettres.</P>

          <H3>Le repli en texte simple part dans le même message</H3>
          <P>Le courriel est composé en deux parties : le corps en texte, puis l'habillage HTML. C'est l'ordre qui compte, la norme voulant que le client de messagerie affiche la dernière version qu'il sait rendre. Un client configuré pour n'afficher que du texte, un lecteur d'écran, une passerelle d'établissement qui refuse le HTML reçoivent donc exactement le modèle saisi par le service, sans dégradation ni pièce jointe parasite. Couper l'habillage n'est pas nécessaire pour servir ces destinataires : ils sont servis de toute façon.</P>

          <H3>Ce que devient le texte du modèle</H3>
          <P>La transposition est volontairement pauvre, parce que le modèle est écrit par un agent et non par un intégrateur. Une ligne vide sépare deux paragraphes. Une ligne qui commence par un tiret devient un élément de liste, ce qui met en forme la liste des documents en retard sans rien changer au modèle. Une adresse Internet devient un lien cliquable. Tout le reste est du texte. Aucune balise saisie dans le modèle n'est interprétée : le texte est échappé avant toute mise en forme, de sorte qu'un modèle recopié depuis un traitement de texte ne puisse pas injecter de balisage dans le message.</P>

          <H3>Vérifier avant d'envoyer</H3>
          <P>Dans l'onglet <strong>Modèles</strong>, ouvrir un modèle de canal courriel : le bouton <strong>Aperçu du courriel</strong> ouvre le message tel qu'il partira, habillage compris, avec un jeu de données d'exemple. L'aperçu relit la charte sans passer par le cache, si bien qu'une couleur ou un logo modifiés à l'instant se voient immédiatement. Habillage coupé, le même bouton montre le texte nu, c'est-à-dire là aussi ce qui partira réellement.</P>

          <H3>Les messages techniques ne sont pas habillés</H3>
          <P>Deux familles de messages restent volontairement en texte nu : les codes de vérification de la double authentification et les alertes de sécurité destinées à l'exploitant. Un code d'authentification présenté dans la charte de la bibliothèque serait plus facile à imiter, et une alerte technique n'a pas à ressembler à une lettre au public. Les lettres de rappel, les avis de réservation disponible, les avis d'expiration d'abonnement, les accusés de réception de suggestion d'achat et les envois d'exports programmés reçoivent l'habillage.</P>

          <Note>L'habillage n'a d'effet que si l'envoi de courriels est configuré : sans serveur d'envoi renseigné, aucun message ne part, habillé ou non.</Note>
        </>
      ),
    },
    {
      id: 'admin-types-doc', title: 'Types de document',
      content: (
        <>
          <H2>Types de document configurables</H2>
          <P>Accessible via <Badge>Administration → Types de document</Badge>. Permet de gérer la liste des types de document utilisés pour les exemplaires.</P>
          <Ul>
            <Li>Chaque type a un <strong>code</strong> (identifiant technique), un <strong>libellé</strong> (affiché dans l'interface) et une <strong>icône</strong></Li>
            <Li>Les types peuvent être réordonnés, activés/désactivés et supprimés</Li>
            <Li>Les types par défaut (monographie, périodique, DVD, numérique, manuscrit, carte) sont pré-configurés à l'installation</Li>
            <Li>Les types désactivés n'apparaissent plus dans les formulaires mais restent en base</Li>
          </Ul>
        </>
      ),
    },
    {
      id: 'admin-zones-locales', title: 'Zones locales exemplaire',
      content: (
        <>
          <H2>Zones locales de l'exemplaire</H2>
          <P>Écran <Badge>Administration → Zones locales exemplaire</Badge> (URL <Code>/admin/zones-locales-exemplaire</Code>), réservé aux administrateurs du module <Code>catalogage</Code>. Trois champs sont réservés d'avance sur chaque exemplaire pour les besoins de gestion que le produit n'a pas à connaître : le programme d'enseignement qui a justifié un achat, le legs dont un document provient, un marquage de concours.</P>

          <H3>Ouvrir une zone</H3>
          <P>Chaque zone porte un <strong>nom</strong>, une <strong>aide de saisie</strong> affichée sous le champ dans la fiche, et un état <strong>ouverte / fermée</strong>. Une zone ne peut pas être ouverte sans nom : « Zone locale 2 » n'apprendrait rien à l'agent qui la remplit ni au destinataire d'un export. Une zone fermée disparaît de la fiche, des filtres de recherche et du choix des colonnes d'export, sans que les valeurs déjà saisies soient effacées.</P>

          <H3>Fixer les valeurs autorisées</H3>
          <P>L'agent choisit dans une liste, il ne saisit pas de texte libre. Un champ libre se remplit en quelques mois de variantes orthographiques qui rendent la facette de recherche et le tri des exports inutilisables. Le contrôle s'applique aussi à l'API et aux traitements par lot, qui écrivent sans passer par la fiche.</P>
          <Ul>
            <Li>L'écran indique, à côté de chaque valeur, <strong>combien d'exemplaires la portent</strong></Li>
            <Li><strong>Désactiver</strong> une valeur la retire du choix sans toucher aux exemplaires qui la portent déjà</Li>
            <Li><strong>Supprimer</strong> une valeur est refusé tant qu'un exemplaire la porte : corrigez-les d'abord, par lot depuis un panier</Li>
            <Li>Une zone ouverte sans aucune valeur ne permet rien de saisir : l'écran le signale</Li>
          </Ul>

          <H3>Où les zones se retrouvent</H3>
          <Ul>
            <Li><strong>Fiche d'exemplaire</strong> : onglet Gestion, sous le nom que vous avez donné à la zone</Li>
            <Li><strong>Recherche professionnelle</strong> : filtre et facette dans <Badge>Catalogue → Exemplaires</Badge></Li>
            <Li><strong>Traitements par lot</strong> : action <em>Renseigner « … »</em> depuis un panier ou une sélection</Li>
            <Li><strong>Exports</strong> : colonne proposée sous le nom de la zone, en export d'exemplaires comme en export unifié</Li>
            <Li><strong>Reprise de données</strong> : les valeurs reprises d'un système quitté entrent d'office au référentiel, faute de quoi les fiches migrées seraient inéditables</Li>
          </Ul>
        </>
      ),
    },
    {
      id: 'admin-acquisitions', title: 'Acquisitions',
      content: (
        <>
          <H2>Module Acquisitions</H2>
          <P>Circuit complet d'acquisition documentaire : notices d'acquisition, fournisseurs, commandes, réception, facturation.</P>

          <H3>Workflow</H3>
          <Ul>
            <Li><strong>1. Notice d'acquisition</strong> : créer une notice simplifiée (titre, auteur, ISBN, prix public) depuis <Badge>Commandes → Nouvelle notice</Badge></Li>
            <Li><strong>2. Commande</strong> : créer une commande brouillon, ajouter des lignes (notice + quantité + prix + remise), puis envoyer</Li>
            <Li><strong>3. Réception</strong> : réceptionner chaque ligne (bouton vert) : crée automatiquement l'exemplaire et convertit la notice d'acquisition en notice catalogue</Li>
            <Li><strong>4. Facturation</strong> : enregistrer la facture fournisseur et la rattacher aux commandes reçues → clôture</Li>
          </Ul>

          <H3>Fournisseurs</H3>
          <P>Accessible via <Badge>Acquisitions → Fournisseurs</Badge>. CRUD simple : nom, contact, email, remise par défaut.</P>

          <H3>Bon de commande PDF</H3>
          <P>Les boutons <Badge>PDF</Badge>, <Badge>Word</Badge> et <Badge>Tableur</Badge> de chaque commande éditent le bon, avec le détail des lignes et le total, selon le modèle réglé dans <Badge>Administration → Acquisitions</Badge>.</P>

          <H3>Numérotation automatique</H3>
          <P>Chaque commande reçoit un numéro séquentiel (CMD-00001, CMD-00002…). Les notices d'acquisition conservent un lien vers la notice catalogue après conversion.</P>

          <H3>Archivage des commandes</H3>
          <P>Une commande <strong>reçue ou clôturée</strong> peut être <strong>archivée</strong> (bouton <Badge>Archiver</Badge>) : elle sort des listes courantes tout en restant consultable via la case <strong>« Afficher les commandes archivées »</strong>, et reste désarchivable. Une commande archivée peut ensuite être <strong>supprimée définitivement</strong> par l'administrateur général ; la suppression retire de façon transparente toutes les lignes et rattachements de facture (intégrité référentielle).</P>

          <H3>Réservation anticipée d'un titre en commande</H3>
          <P>Si le réglage <strong>Réserver un titre encore en commande</strong> est coché dans <Badge>Administration → Acquisitions</Badge>, un usager peut <strong>réserver un titre encore en commande</strong> (non encore en rayon) depuis le catalogue public : la réservation entre dans la file d'attente du titre. À la <strong>réception</strong> de l'exemplaire, la première réservation de la file lui est automatiquement <strong>mise de côté</strong> (notification de mise à disposition).</P>

          <H3>Suggestions d'achat</H3>
          <P>Accessible via <Badge>Acquisitions → Suggestions</Badge>. Workflow complet :</P>
          <Ul>
            <Li><strong>Proposée</strong> : par un bibliothécaire ou un usager</Li>
            <Li><strong>Acceptée</strong> : crée automatiquement une notice d'acquisition prête à commander</Li>
            <Li><strong>Rejetée</strong> : avec motif (budget insuffisant, doublon, hors thématique…)</Li>
            <Li><strong>Commandée / Reçue</strong> : suivi du statut dans le workflow d'acquisition</Li>
          </Ul>

          <H3>Réclamations (commandes en retard)</H3>
          <P>L'endpoint <Code>GET /api/acquisitions/reclamations?jours_retard=30</Code> liste les lignes de commande non reçues au-delà du seuil configurable. Inclut les coordonnées du fournisseur pour relance.</P>

          <H3>Annulation</H3>
          <P>Bouton <Badge>Annuler</Badge> sur chaque commande (sauf clôturées). Annule toutes les lignes en attente avec motif. Les lignes déjà reçues sont conservées.</P>

          <H3>Politique documentaire</H3>
          <P>Accessible via <Badge>Acquisitions → Pol. documentaire</Badge>. Pilotage budgétaire des acquisitions par enveloppes paramétrables.</P>
          <Ul>
            <Li><strong>Enveloppes</strong> : critères libres (section, type de document, préfixe de cote), budget cible, objectif documents, taux de renouvellement</Li>
            <Li><strong>Exécution temps réel</strong> : pour chaque enveloppe : dépensé (exemplaires acquis correspondant aux critères) / engagé (commandes en attente, imputées selon les critères évaluables avant réception : type de document) / reste, avec barre de progression et alertes de dépassement</Li>
            <Li><strong>Reconduction N+1</strong> : copie toutes les enveloppes vers l'année suivante avec ajustement % des montants</Li>
            <Li><strong>Synthèse globale</strong> : budget total cible / dépensé / engagé / reste / % exécution</Li>
          </Ul>
          <H3>Suggestion d'achat par l'usager</H3>
          <P>Les suggestions d'achat des usagers alimentent la même file que celles saisies par les agents :</P>
          <Ul>
            <Li>Depuis <Badge>Mon compte → Suggérer un achat</Badge> (usager authentifié) : un accusé de réception est envoyé par courriel.</Li>
            <Li>Depuis le formulaire de contact public, la catégorie « Suggestion d'achat » est routée vers les acquisitions (et non vers un ticket de support). Aucun accusé ne part : l'adresse saisie n'est rattachée à aucun compte. L'agent la retrouve sur la suggestion et répond à la personne.</Li>
            <Li>À la décision de l'acquéreur (<strong>accepter</strong> → création d'une notice d'acquisition, ou <strong>rejeter</strong> avec motif), l'usager est notifié par courriel.</Li>
          </Ul>
        </>
      ),
    },
    {
      id: 'admin-veille', title: 'Veille (actualités)',
      content: (
        <>
          <H2>Module Veille : actualités, dossiers thématiques</H2>
          <P>Accessible via <Badge>Administration → Veille (actualités)</Badge>. Module dédié à la publication continue d'un fil de veille documentaire : actualités courtes (titre, résumé, sources), classées par dossiers thématiques et régions, exposées sur le site public à l'adresse <Code>/veille</Code>.</P>

          <H3>Cas d'usage typique</H3>
          <P>Un service de documentation publie chaque semaine quelques actualités : analyses de presse, alertes réglementaires, synthèses de rapports, billets thématiques. Chaque actualité est rangée dans un dossier (ex : <em>Innovation</em>, <em>Réglementation</em>, <em>Économie locale</em>) et éventuellement une sous-thématique. Une localisation régionale facultative permet aux lecteurs de filtrer par territoire.</P>

          <H3>Organisation des contenus</H3>
          <Ul>
            <Li><strong>Dossiers thématiques</strong> : grandes rubriques de la veille. Un dossier porte un code (slug pour les URLs), un nom, une couleur d'identification, un ordre d'affichage. Onglet <em>Dossiers thématiques</em> de l'écran admin.</Li>
            <Li><strong>Sous-thématiques</strong> : subdivisions à l'intérieur d'un dossier (ex. dans <em>Réglementation</em> → <em>Fiscal</em>, <em>Social</em>, <em>Environnement</em>). Optionnelles.</Li>
            <Li><strong>Actualités</strong> : publications individuelles. Chaque actualité comporte titre, résumé, contenu HTML, sources externes (liste d'URLs), date de publication, dossier, sous-thématique, code région, image d'illustration, statut.</Li>
          </Ul>

          <H3>Cycle de vie d'une actualité</H3>
          <Ul>
            <Li><strong>Brouillon</strong> : par défaut à la création, non visible côté public. Permet la rédaction et la relecture interne.</Li>
            <Li><strong>Publié</strong> : visible sur le site public à partir de la date de publication renseignée. Si la date est dans le futur, l'article reste invisible jusqu'à cette date (publication différée).</Li>
            <Li><strong>Archivé</strong> : retiré du listing public mais conservé en base, et toujours accessible via son URL directe. Utile pour les actualités obsolètes que l'on ne veut pas supprimer.</Li>
          </Ul>

          <H3>Sources</H3>
          <P>Le champ Sources contient une URL par ligne. Les sources sont affichées en pied d'article avec un lien externe. Recommandé : citer systématiquement les sources d'origine (article de presse, communiqué, document officiel) pour la traçabilité documentaire.</P>

          <H3>Code région</H3>
          <P>Le code région permet le filtrage géographique côté public. Conventions habituelles : codes INSEE des régions françaises (<Code>IDF</Code>, <Code>ARA</Code>, <Code>NAQ</Code>…), <Code>FR</Code> pour une portée nationale, <Code>EU</Code> pour une portée européenne, ou laissé vide pour une actualité sans dimension géographique.</P>

          <H3>Page publique</H3>
          <P>Les actualités publiées sont consultables à <Code>/veille</Code>. La page propose :</P>
          <Ul>
            <Li>une <strong>carte de France interactive</strong> des 13 régions métropolitaines : la couleur de chaque région reflète le nombre d'actualités la concernant (plus une région a d'actualités, plus elle est foncée), et un clic filtre instantanément le listing pour ne montrer que les actualités de la région sélectionnée ;</Li>
            <Li>une <strong>grille des dossiers thématiques</strong> avec compteur d'actualités par dossier, cliquable pour filtrer ;</Li>
            <Li>combinaison libre des filtres : on peut sélectionner à la fois une région et un dossier (ex. « Innovation » × « Auvergne-Rhône-Alpes ») ;</Li>
            <Li>recherche plein texte sur titre et résumé ;</Li>
            <Li>chips de filtres actifs en haut de page, chacune supprimable d'un clic pour revenir à la vue globale ;</Li>
            <Li>page de détail par article (<Code>/veille/{`{id}`}</Code>) avec sources cliquables.</Li>
          </Ul>
          <P>La carte est un SVG inline (37 Ko, pas de dépendance JavaScript externe) construit à partir des contours administratifs INSEE des 13 régions métropolitaines, simplifiés par algorithme Ramer-Douglas-Peucker pour rester lisible et léger. Codes utilisés : <Code>IDF</Code>, <Code>HDF</Code>, <Code>NOR</Code>, <Code>BRE</Code>, <Code>PDL</Code>, <Code>CVL</Code>, <Code>GES</Code>, <Code>BFC</Code>, <Code>NAQ</Code>, <Code>ARA</Code>, <Code>OCC</Code>, <Code>PAC</Code>, <Code>COR</Code>.</P>

          <H3>Abonnements aux alertes (newsletter)</H3>
          <P>Le public peut s'abonner à un fil de notifications par email depuis la page <Code>/veille/abonnement</Code>. Le formulaire propose une fréquence (quotidienne, hebdomadaire le lundi, mensuelle le 1er) et permet de filtrer par dossiers thématiques et/ou régions. Si aucun filtre n'est sélectionné, l'abonné reçoit l'ensemble des actualités.</P>

          <H3>Double opt-in et désinscription</H3>
          <P>Le processus d'inscription est conforme aux exigences RGPD :</P>
          <Ul>
            <Li>après soumission du formulaire, un email de confirmation est envoyé immédiatement à l'adresse renseignée ;</Li>
            <Li>l'abonnement n'est activé qu'après que l'utilisateur a cliqué sur le lien de confirmation contenu dans cet email : aucune alerte n'est envoyée tant que cette confirmation n'a pas eu lieu ;</Li>
            <Li>chaque email d'alerte contient un lien de désinscription en pied. Un clic suffit, l'abonné est désactivé immédiatement, sans authentification ni confirmation supplémentaire.</Li>
          </Ul>
          <P>Côté admin, la liste des abonnés (confirmés ou non) est consultable. L'endpoint <Code>POST /api/admin/veille/abonnements/{`{id}`}/renvoyer-confirmation</Code> permet de renvoyer le mail de double opt-in à un abonné qui ne l'aurait pas reçu.</P>

          <H3>Envoi périodique du digest</H3>
          <P>Trois tâches planifiées (APScheduler) compilent et envoient le digest aux abonnés confirmés :</P>
          <Ul>
            <Li><strong>Quotidien</strong> : chaque jour à 06h00 ;</Li>
            <Li><strong>Hebdomadaire</strong> : chaque lundi à 06h30 ;</Li>
            <Li><strong>Mensuel</strong> : le 1er de chaque mois à 07h00.</Li>
          </Ul>
          <P>Pour chaque abonné, le digest contient les actualités publiées depuis son dernier envoi qui correspondent à ses filtres. Si aucune actualité ne correspond, aucun email n'est envoyé. Le timestamp du dernier envoi n'est mis à jour qu'en cas d'envoi effectif.</P>
          <P>L'endpoint admin <Code>POST /api/admin/veille/newsletter/envoyer-maintenant?frequence=…</Code> permet de déclencher manuellement l'envoi pour rattraper un envoi raté ou tester la configuration SMTP.</P>

          <Tip>En préproduction (<Code>QSIGB_ENV=preprod</Code>), le SMTP est redirigé vers le mailcatcher local : aucun mail n'atteint d'usager réel, mais l'on peut visualiser les emails effectivement générés. Cohérent avec la promesse de neutralisation des effets externes en pré-production.</Tip>

          <H3>Indexation Meilisearch</H3>
          <P>Les actualités sont indexées dans un <strong>index Meilisearch dédié</strong> (<Code>veille_actualites</Code>, distinct de l'index <Code>notices</Code> du catalogue bibliographique). Indexation asynchrone à chaque création, modification ou suppression d'actualité depuis l'admin. Réindexation complète disponible via <Code>POST /api/admin/veille/reindex-meilisearch</Code> en cas de désynchronisation.</P>
          <P>L'endpoint public <Code>GET /api/public/veille/recherche</Code> expose la recherche Meilisearch avec :</P>
          <Ul>
            <Li>tolérance native aux fautes de frappe (un usager qui tape « régelementation » trouvera quand même les actualités sur la « réglementation ») ;</Li>
            <Li>recherche pondérée par champ : titre prioritaire sur résumé et contenu ;</Li>
            <Li>filtres combinables sur dossier, sous-thématique, région, statut ;</Li>
            <Li>distribution de facettes en temps réel (compteurs par dossier et par région recalculés à chaque requête en fonction des filtres actifs) ;</Li>
            <Li>tri secondaire par date de publication décroissante.</Li>
          </Ul>
          <P>La page publique <Code>/veille</Code> bascule automatiquement sur Meilisearch dès que l'usager saisit une recherche, et utilise l'endpoint SQL classique pour le listing par date sans recherche : meilleur des deux mondes : recherche moderne quand utile, listing déterministe pour le défilement chronologique.</P>

          <Tip>Les actualités sont indépendantes du catalogue documentaire : elles ne sont pas rattachées à des notices bibliographiques. Le module est conçu pour la <em>publication éditoriale</em>, pas pour le signalement bibliographique : qui reste le domaine du catalogage classique.</Tip>

          <H3>Paywall freemium (Stripe)</H3>
          <P>Le module veille intègre un paywall freemium permettant de proposer une partie du contenu en accès libre et le reste réservé à des abonnés payants. Le paiement et la gestion des abonnements sont délégués à <strong>Stripe</strong> : aucun moyen de paiement n'est stocké côté QuadriSIGB.</P>

          <H4>Activation et configuration</H4>
          <Ul>
            <Li>Le paywall est inactif par défaut (<Code>stripe_actif=0</Code> dans <Code>parametres_globaux</Code>). Tant qu'il est inactif, la page <Code>/veille/tarifs</Code> affiche un message « Paywall non activé » et les endpoints publics renvoient une liste d'offres vide.</Li>
            <Li>Configurer la clé secrète Stripe via la variable d'environnement <Code>STRIPE_SECRET_KEY</Code> (commencer par <Code>sk_test_…</Code> en mode test).</Li>
            <Li>Configurer le secret de signature des webhooks via <Code>STRIPE_WEBHOOK_SECRET</Code> (<Code>whsec_…</Code>) : déclarer côté tableau de bord Stripe l'URL <Code>{`<PUBLIC_BASE_URL>`}/api/public/veille/stripe-webhook</Code> en mode subscription.</Li>
            <Li>Renseigner <Code>stripe_publishable_key</Code> dans les paramètres globaux (clé publique <Code>pk_test_…</Code>).</Li>
            <Li>Passer <Code>stripe_actif</Code> à <Code>1</Code> pour activer le paywall.</Li>
          </Ul>

          <H4>Création des offres</H4>
          <Ol>
            <Li>Côté Stripe : créer un produit puis un prix (récurrent, mensuel ou annuel). Noter le <em>Price ID</em> (<Code>price_…</Code>).</Li>
            <Li>Côté QuadriSIGB : créer une offre via les endpoints admin <Code>POST /api/admin/veille/offres</Code> en renseignant code, nom, description, prix en centimes, devise, périodicité et le <Code>stripe_price_id</Code>.</Li>
            <Li>L'offre apparaît automatiquement sur la page publique <Code>/veille/tarifs</Code>.</Li>
          </Ol>

          <H4>Parcours d'abonnement</H4>
          <Ul>
            <Li>L'utilisateur saisit son email sur <Code>/veille/tarifs</Code> et clique « S'abonner » sur l'offre choisie ;</Li>
            <Li>Le frontend appelle <Code>POST /api/public/veille/checkout</Code> qui crée une session Stripe Checkout, l'utilisateur est redirigé vers la page de paiement hébergée par Stripe ;</Li>
            <Li>Après paiement, Stripe redirige vers <Code>/veille/checkout/success</Code> et envoie en parallèle un webhook au backend pour activer la souscription dans <Code>veille_souscriptions</Code> ;</Li>
            <Li>L'utilisateur peut consulter son abonnement à tout moment via <Code>/veille/mon-abonnement</Code> : il saisit son adresse, reçoit un lien signé valable trente minutes, et ce lien seul affiche son statut et ouvre le <em>Stripe Customer Portal</em> pour modifier son moyen de paiement, télécharger ses factures ou résilier.</Li>
          </Ul>

          <H4>Statuts utilisateur</H4>
          <P>L'endpoint <Code>POST /api/public/veille/mon-statut</Code> (corps : <Code>{"{"}jeton{"}"}</Code>) retourne le niveau d'accès de l'abonné désigné par le lien signé ; une adresse seule ne donne rien :</P>
          <Ul>
            <Li><Code>anonyme</Code> : email inconnu, jamais souscrit.</Li>
            <Li><Code>freemium</Code> : email connu, mais aucune souscription active actuellement.</Li>
            <Li><Code>abonne</Code> : souscription <Code>active</Code> ou <Code>trialing</Code> avec <Code>current_period_end</Code> dans le futur.</Li>
          </Ul>

          <H4>Webhooks Stripe traités</H4>
          <Ul>
            <Li><Code>checkout.session.completed</Code> : création initiale de la souscription après paiement.</Li>
            <Li><Code>customer.subscription.created</Code> / <Code>updated</Code> / <Code>deleted</Code> : synchro de l'état (statut, période, résiliation programmée).</Li>
          </Ul>

          <Tip>En préproduction, utiliser des clés Stripe en mode test (<Code>sk_test_…</Code>, <Code>pk_test_…</Code>) et les cartes de test Stripe (<Code>4242 4242 4242 4242</Code> avec n'importe quelle date future et CVC). Aucun prélèvement réel n'est effectué.</Tip>
        </>
      ),
    },
    {
      id: 'admin-rapport-mensuel', title: 'Rapport mensuel',
      content: (
        <>
          <H2>Rapport mensuel</H2>
          <P>Accessible via <Badge>Évaluation → Rapport mensuel</Badge>. Tableau de bord d'activité pour un mois donné, avec graphiques interactifs et export PDF.</P>

          <H3>Indicateurs</H3>
          <Ul>
            <Li><strong>8 KPIs</strong> avec comparaison N-1 : prêts, retours, inscriptions, emprunteurs actifs, acquisitions (nombre + montant), réservations, amendes</Li>
            <Li><strong>Courbe des prêts par jour</strong> : visualisation de l'activité quotidienne</Li>
            <Li><strong>Camembert par type de document</strong> : répartition des prêts</Li>
            <Li><strong>Barres inscriptions par tranche d'âge</strong> : profil démographique</Li>
          </Ul>

          <H3>Top 10</H3>
          <Ul>
            <Li><strong>Documents les plus prêtés</strong> du mois</Li>
            <Li><strong>Emprunteurs les plus actifs</strong> du mois</Li>
          </Ul>

          <H3>Export PDF</H3>
          <P>Le bouton <Badge>Imprimer / PDF</Badge> ouvre le dialogue d'impression du navigateur. Le rapport est formaté en A4 paysage avec les graphiques et les couleurs préservées.</P>
          <Note>Sélectionnez le mois, l'année et le site avant d'imprimer. Le PDF inclut un pied de page avec la date de génération.</Note>
        </>
      ),
    },
    {
      id: 'admin-stats', title: 'Stats à la demande',
      content: (
        <>
          <H2>Statistiques à la demande</H2>
          <P>Accessible via <Badge>Évaluation → Stats à la demande</Badge>. Permet de croiser librement toutes les données du SIGB sans écrire de SQL.</P>

          <H3>Principe</H3>
          <Ul>
            <Li><strong>Mesure</strong> : ce qu'on compte : prêts, retours, usagers inscrits ou actifs, exemplaires, acquisitions, réservations, amendes, matériel, notices, et les usages des ressources électroniques (consultations, refus d'accès, recherches, coût par consultation, dépense annuelle)</Li>
            <Li><strong>Dimensions</strong> (deux au plus) : comment on regroupe : par mois, année, trimestre, jour de la semaine, type de document, section, localisation, type d'usager, tranche d'âge, ville, abonnement, site, catégorie de matériel, et pour les ressources électroniques par bouquet, plateforme, fournisseur, titre, rapport normalisé, métrique, type d'accès, imputation budgétaire et statut du bouquet</Li>
            <Li><strong>Filtres</strong> : période (date début/fin) et site/bibliothèque</Li>
          </Ul>
          <Note>Chaque mesure ne propose que les dimensions qu'elle sait croiser : la liste des regroupements change quand vous changez de mesure, et les regroupements devenus sans objet sont abandonnés. Une dimension qui ne rendrait jamais de ligne vaut moins que son absence.</Note>

          <H3>Visualisation</H3>
          <P>4 modes : tableau, barres, courbes, camembert. Basculer avec les icônes en haut à droite des résultats. Export CSV disponible pour chaque requête.</P>

          <H3>Exemples de requêtes</H3>
          <Ul>
            <Li>"Nombre de prêts" par mois → courbe d'activité</Li>
            <Li>"Inscriptions" par tranche d'âge → camembert démographique</Li>
            <Li>"Acquisitions (montant)" par type de document → répartition budgétaire</Li>
            <Li>"Usagers actifs" par site → comparaison inter-sites</Li>
            <Li>"Prêts en retard" par section → identification des sections problématiques</Li>
            <Li>"Coût par consultation" par bouquet → arbitrage de renouvellement des abonnements numériques</Li>
          </Ul>
          <H3>Rapports sauvegardés</H3>
          <P>Une requête peut être <strong>enregistrée comme rapport</strong> (titre + configuration) pour être rejouée à l'identique. Ces rapports sauvegardés servent de modèles aux <strong>rapports programmés</strong> (ci-dessous).</P>
        </>
      ),
    },
    {
      id: 'admin-bi', title: 'Module décisionnel (BI)',
      content: (
        <>
          <H2>Module décisionnel ouvert (BI)</H2>
          <P>En complément des statistiques intégrées, QuadriSIGB expose une <strong>couche décisionnelle ouverte</strong> : vos données peuvent être analysées avec un outil de <strong>business intelligence</strong> libre (Metabase, Apache Superset), branché directement sur la base <strong>en lecture seule</strong>. Quand il est déployé, l'outil est accessible depuis <Badge>Évaluation → Module décisionnel (BI)</Badge>.</P>

          <H3>À quoi ça sert</H3>
          <P>Là où le générateur de statistiques couvre les besoins courants (une mesure croisée à des dimensions), le module décisionnel permet une <strong>exploration libre</strong> : tableaux de bord personnalisés, graphiques, partage, et surtout le croisement des données de <strong>catalogue, de collection et de public</strong> dans une même analyse, par exemple « quels publics empruntent quels sujets » (sujet croisé avec la tranche d'âge).</P>

          <H3>Comment c'est possible : les vues analytiques</H3>
          <P>Le SIGB fournit un jeu de <strong>vues SQL documentées</strong> qui exposent les données en colonnes en clair, <strong>y compris l'UNIMARC aplati</strong> (titre, auteur, sujet, collection, langue…). Un agent compose donc ses analyses en pointer-cliquer, <strong>sans connaître les codes UNIMARC</strong> ni écrire de requête :</P>
          <Ul>
            <Li><Code>v_prets_analyse</Code>, <Code>v_retours_analyse</Code> : un enregistrement par prêt / retour, croisant catalogue, exemplaire, usager, temps et site</Li>
            <Li><Code>v_exemplaires_analyse</Code> : l'état du fonds, par exemplaire</Li>
            <Li><Code>v_notices_analyse</Code> : les notices du catalogue</Li>
            <Li><Code>v_reservations_analyse</Code>, <Code>v_usagers_analyse</Code> : réservations et usagers</Li>
            <Li><Code>v_esr_usages_analyse</Code> : un enregistrement par relevé d'usage électronique, avec son bouquet, sa plateforme, son fournisseur, son titre, son mois et son imputation budgétaire</Li>
            <Li><Code>v_esr_cout_usage_analyse</Code> : un enregistrement par bouquet, année et métrique : dépense, consultations, titres rapprochés et coût par consultation</Li>
          </Ul>
          <Tip>Un dictionnaire de données (liste des vues et de leurs colonnes) accompagne la solution et sert d'antisèche pour savoir quelle colonne croiser.</Tip>

          <H3>Sécurité</H3>
          <Ul>
            <Li>L'outil de BI se connecte avec un compte <strong>strictement en lecture seule</strong> (<Code>bi_readonly</Code>) limité aux seules vues : aucun accès aux tables brutes, aucune écriture possible.</Li>
            <Li>L'outil est protégé par son propre compte ; rien n'est exposé de façon anonyme.</Li>
          </Ul>

          <H3>Mise en place</H3>
          <Ul>
            <Li>Les vues sont créées automatiquement à l'installation, et regénérables via <Code>POST /api/search/vues-analyse</Code> (après une évolution de schéma).</Li>
            <Li>L'outil de BI (Metabase) est fourni en option et branché à la mise en service.</Li>
            <Li>Le lien dans le menu <Badge>Évaluation</Badge> s'ajoute depuis <Badge>Administration → Configuration du menu</Badge> : un lien personnalisé vers l'URL de l'outil, ouvert dans un nouvel onglet.</Li>
          </Ul>
          <Note>La base reste une base relationnelle standard (MariaDB) : les données appartiennent à la collectivité et n'importe quel outil décisionnel du marché les réutilise directement, sans format captif.</Note>
        </>
      ),
    },
    {
      id: 'admin-cycle-vie-pret', title: 'Cycle de vie d\'une donnée de prêt',
      content: (
        <>
          <H2>Cycle de vie d'une donnée de prêt</H2>
          <P>Un prêt enregistré aujourd'hui ne gardera pas indéfiniment le nom de celui qui l'a emprunté. Cette fiche dit ce que la base conserve, ce qu'elle efface, à quelle échéance, et ce qui reste mesurable ensuite. Elle s'adresse au service qui prépare le rapport d'activité comme au délégué à la protection des données.</P>

          <H3>Les trois âges d'une ligne de prêt</H3>
          <Ul>
            <Li><strong>Pendant le prêt, et jusqu'au terme de la rétention</strong> : la ligne désigne son emprunteur. Le compte affiche le document, la relance part à la bonne adresse, l'amende se rattache au bon dossier.</Li>
            <Li><strong>Au terme de la rétention</strong> (<Code>retention_prets_mois</Code>, deux mois par défaut) : une tâche de nuit efface le lien vers le compte sur les prêts rendus. La ligne demeure, l'emprunteur non. Les lecteurs qui ont demandé à conserver leur historique pour recevoir des suggestions ne sont pas concernés.</Li>
            <Li><strong>Le journal de circulation suit sa propre horloge</strong> (<Code>retention_journal_mois</Code>, trois mois par défaut) : le nom disparaît, l'événement reste attaché à l'exemplaire.</Li>
          </Ul>

          <H3>Ce qui reste mesurable, et pourquoi</H3>
          <P>Le rapport d'activité et l'enquête statistique annuelle portent sur l'année écoulée, donc sur des prêts déjà anonymisés. Pour que les chiffres restent produisibles, le système relève sur la ligne de prêt, <strong>au moment où le prêt est enregistré</strong>, les codes qui rangent l'emprunteur dans une population :</P>
          <Ul>
            <Li>catégorie de population, composante d'inscription ou de rattachement, niveau d'étude, diplôme préparé ;</Li>
            <Li>type d'abonnement, nature du compte, tranche d'âge et grande catégorie de public ;</Li>
            <Li>bibliothèque où le prêt a été enregistré, déjà portée par la ligne.</Li>

          </Ul>
          <P>Ces codes sont figés à la date de la transaction et jamais recalculés. Un étudiant passé de licence en master reste compté en licence pour l'année où il empruntait en licence, ce qu'une jointure vers son compte d'aujourd'hui ne saurait rendre. La date du relevé est conservée à côté, dans la colonne <Code>caracterisation_le</Code>.</P>

          <H3>Pourquoi ces codes ne désignent personne</H3>
          <P>Chacun décrit un groupe de plusieurs dizaines à plusieurs milliers de lecteurs, et reste donc inoffensif une fois le lien vers le compte effacé. Deux champs sont écartés pour cette raison même. L'<strong>identifiant à l'établissement</strong> désigne une personne et une seule : le recopier reviendrait à ne pas anonymiser. La <strong>structure de recherche</strong> compte souvent moins de dix membres et, croisée avec le diplôme, désignerait parfois un doctorant unique. La date de naissance, l'adresse et la ville ne sont pas davantage recopiées : seule la tranche d'âge l'est. Ces champs restent lisibles sur le compte tant qu'il existe, où ils servent aux effectifs et non à l'historique.</P>

          <H3>Ce qu'on ne peut plus faire</H3>
          <Ul>
            <Li>Retrouver qui a emprunté un document au-delà de la rétention. C'est le but.</Li>
            <Li>Croiser les prêts anonymisés avec la ville ou le code postal du lecteur : ces colonnes viennent du compte et s'éteignent avec le lien.</Li>
            <Li>Revenir en arrière : l'effacement est définitif.</Li>

            <Li>Caractériser après coup les prêts anonymisés avant cette mise à jour. Ils restent comptés, sans population.</Li>
          </Ul>

          <H3>Où cela se voit</H3>
          <P>Dans <Badge>Évaluation → Analyse croisée</Badge>, le thème <strong>Population</strong> propose les dimensions catégorie de population, composante, niveau d'étude et diplôme, sur les mesures <strong>Prêts</strong> et <strong>Retours</strong>. Une colonne <strong>Prêt anonymisé</strong> indique, ligne à ligne, si le lien vers le compte a déjà été effacé. Les mêmes colonnes figurent dans les vues <Code>v_prets_analyse</Code> et <Code>v_retours_analyse</Code> exposées à l'outil décisionnel externe.</P>

          <H3>Chemin d'activation</H3>
          <Ul>
            <Li>Les deux durées se règlent dans <Badge>Administration → Paramètres</Badge>, section <strong>Protection des données</strong>. Elles sont exprimées en mois et prennent effet au passage suivant de la tâche de nuit.</Li>
            <Li>Le relevé des codes ne s'active pas : il est fait à chaque prêt, à la banque comme à la borne, à la synchronisation d'un poste hors ligne et lors d'une reprise de données.</Li>
            <Li>À la mise à jour, les prêts déjà en base dont l'emprunteur est encore connu sont caractérisés une fois pour toutes, sans intervention.</Li>
            <Li>Les champs propres à l'enseignement supérieur sont alimentés par l'annuaire de l'établissement depuis <Badge>Circuits universitaires → Comptes venus de l'annuaire</Badge>. Sans annuaire raccordé, les autres dimensions fonctionnent seules.</Li>
            <Li>Le journal s'anonymise aussi à la demande depuis <Badge>Administration → Diagnostic</Badge>, bouton <strong>Anonymiser le journal</strong>.</Li>
          </Ul>
          <Note>L'anonymisation des prêts et celle du journal sont deux traitements distincts : le premier porte sur le prêt, le second sur la trace des mouvements d'un exemplaire.</Note>
        </>
      ),
    },
    {
      id: 'admin-rapports-programmes', title: 'Rapports programmés (envoi automatique)',
      content: (
        <>
          <H2>Rapports programmés</H2>
          <P>Accessible via <Badge>Administration → Rapports programmés</Badge> (permission module <strong>paramètres</strong>). Permet d'<strong>envoyer automatiquement par e-mail</strong> un rapport d'analyse sauvegardé, selon une périodicité.</P>
          <H3>Créer une planification</H3>
          <Ul>
            <Li>Choisir un <strong>rapport sauvegardé</strong> (créé depuis <Badge>Évaluation → Stats à la demande / Analyse croisée</Badge>).</Li>
            <Li><strong>Fréquence</strong> : quotidienne, hebdomadaire (jour de la semaine) ou mensuelle (jour du mois), à l'<strong>heure</strong> choisie.</Li>
            <Li><strong>Destinataires</strong> : une ou plusieurs adresses e-mail (séparées par des virgules).</Li>
            <Li>Le rapport est généré au format <strong>CSV</strong> (UTF-8 avec BOM, compatible Excel) et envoyé en pièce jointe.</Li>
          </Ul>
          <H3>Fonctionnement</H3>
          <Ul>
            <Li>Une tâche planifiée s'exécute chaque heure et déclenche les rapports dont l'heure correspond, en respectant la fréquence (pas de double envoi sur la même période).</Li>
            <Li>Le bouton <strong>Tester</strong> exécute et envoie immédiatement le rapport (vérification de la configuration et des destinataires).</Li>
            <Li>La date du dernier envoi et l'éventuelle dernière erreur sont affichées par planification.</Li>
          </Ul>
          <Note>L'envoi nécessite un serveur SMTP configuré (variables <Code>SMTP_HOST</Code>, <Code>SMTP_USER</Code>…). En l'absence de SMTP, le test renvoie une erreur explicite.</Note>
        </>
      ),
    },
    {
      id: 'admin-carto-stats', title: 'Cartographie des statistiques',
      content: (
        <>
          <H2>Cartographie des statistiques</H2>
          <P>Accessible via <Badge>Administration → Cartographie stats</Badge>. Affiche une mesure par bibliothèque sur une <strong>carte</strong> (OpenStreetMap), avec des <strong>cercles proportionnels</strong> à la valeur (aire ∝ valeur).</P>
          <Ul>
            <Li><strong>Mesures</strong> : prêts, réservations, exemplaires (fonds), usagers rattachés : par site.</Li>
            <Li><strong>Période</strong> (du / au) pour les mesures temporelles (prêts, réservations).</Li>
            <Li>Chaque cercle ouvre une infobulle avec le nom du site et la valeur ; le total réseau est affiché.</Li>
          </Ul>
          <Note>Seules les bibliothèques <strong>géolocalisées</strong> apparaissent. Renseigner la latitude/longitude des sites dans <Badge>Administration → Sites</Badge> (les sites sans coordonnées sont comptés dans le total mais non affichés sur la carte).</Note>
        </>
      ),
    },
    {
      id: 'admin-frequentation', title: 'Fréquentation site',
      content: (
        <>
          <H2>Fréquentation du site public</H2>
          <P>Accessible via <Badge>Évaluation → Fréquentation site</Badge>. Tableau de bord intégré qui affiche les statistiques de fréquentation du site public, alimenté par <strong>Matomo</strong> (self-hosted).</P>

          <H3>Configuration</H3>
          <Ul>
            <Li>Renseigner <Code>matomo_url</Code>, <Code>matomo_site_id</Code> et <Code>matomo_token</Code> dans <Badge>Administration → Paramètres généraux</Badge></Li>
            <Li>Le token API Matomo est stocké côté serveur et n'est jamais exposé au navigateur</Li>
          </Ul>

          <H3>Indicateurs affichés</H3>
          <Ul>
            <Li><strong>Visiteurs uniques</strong> : nombre de visiteurs distincts sur la période</Li>
            <Li><strong>Visites</strong> : nombre total de sessions, avec taux de rebond</Li>
            <Li><strong>Pages vues</strong> : nombre d'actions, avec moyenne par visite</Li>
            <Li><strong>Durée moyenne</strong> : temps passé moyen par visite</Li>
          </Ul>

          <H3>Graphiques</H3>
          <Ul>
            <Li><strong>Évolution des visites</strong> : barres jour par jour sur la période sélectionnée</Li>
            <Li><strong>Pages les plus visitées</strong> : top 10 des URLs avec nombre de visites</Li>
            <Li><strong>Appareils</strong> : répartition desktop / mobile / tablette (camembert)</Li>
            <Li><strong>Sources de trafic</strong> : accès direct, moteurs de recherche, liens entrants (camembert)</Li>
          </Ul>

          <H3>Périodes</H3>
          <P>Sélecteur en haut de page : Aujourd'hui, 7 jours, 30 jours, Ce mois, 12 derniers mois.</P>

          <Note>L'interface Matomo elle-même n'est pas exposée aux utilisateurs du SIGB. Toutes les données transitent par l'API backend de QuadriSIGB.</Note>
        </>
      ),
    },
    {
      id: 'admin-sll', title: 'Rapport SLL',
      content: (
        <>
          <H2>Rapport annuel SLL (Neoscrib)</H2>
          <P>QuadriSIGB produit automatiquement les données SIGB du rapport annuel SLL (enquête Neoscrib du ministère de la Culture). <strong>55 codes Neoscrib</strong> sont calculés directement depuis la base.</P>

          <H3>Endpoints</H3>
          <Ul>
            <Li><Code>GET /api/rapport-sll/{'{annee}'}?site_id=</Code> : rapport structuré JSON (55 codes avec libellé, section, valeur, confiance)</Li>
            <Li><Code>GET /api/rapport-sll/{'{annee}'}/csv?site_id=</Code> : export CSV pré-rempli (séparateur ; BOM UTF-8)</Li>
            <Li><Code>GET /api/rapport-sll/{'{annee}'}/quadrieval?site_id=</Code> : format compact pour injection dans Quadrieval (dict code → valeur)</Li>
          </Ul>
          <Note>Le paramètre <Code>site_id</Code> est important : le rapport SLL se fait par bibliothèque (site), pas globalement. Sans site_id, les données sont agrégées sur tous les sites.</Note>

          <H3>Données couvertes</H3>
          <Ul>
            <Li><strong>C2</strong> : catalogue : nombre de notices, nom du SIGB</Li>
            <Li><strong>D1-D5</strong> : collections : fonds par type (livres adulte/jeunesse, périodiques, AV, numériques, jeux), via comptage des exemplaires</Li>
            <Li><strong>E1</strong> : usagers : inscrits, nouvelles inscriptions, emprunteurs actifs, par tranche d'âge (0-14 / 15-64 / 65+), collectivités</Li>
            <Li><strong>E2</strong> : prêts : par type de document, collectivités, jeux de société et jeux vidéo (module matériel)</Li>
            <Li><strong>E3</strong> : réservations</Li>
            <Li><strong>F7</strong> : total dépenses d'acquisition (somme des prix d'achat des exemplaires de l'année)</Li>
          </Ul>

          <H3>Intégration Quadrieval</H3>
          <P>L'endpoint <Code>/quadrieval</Code> retourne un dict <Code>{'{code: valeur}'}</Code> injectable directement dans Quadrieval pour compléter le rapport SLL avec les données hors périmètre SIGB (personnel, budget, locaux, animations).</P>
        </>
      ),
    },
    {
      id: 'admin-sso', title: 'SSO (OIDC)',
      content: (
        <>
          <H2>Authentification SSO : OpenID Connect</H2>
          <P>QuadriSIGB supporte l'authentification unique (SSO) via le protocole <strong>OpenID Connect</strong>. Compatible avec OneLogin, Azure AD, Okta, Auth0, Keycloak, Google Workspace, France Connect, et tout fournisseur d'identité OIDC standard.</P>

          <H3>Activer le SSO</H3>
          <P>Dans <Badge>Administration → Paramètres généraux</Badge>, renseigner les paramètres OIDC :</P>
          <Ul>
            <Li><Code>oidc_actif</Code> : passer à <strong>1</strong> pour activer</Li>
            <Li><Code>oidc_discovery_url</Code> : URL de découverte du fournisseur (ex : <Code>https://&lt;sub&gt;.onelogin.com/oidc/2/.well-known/openid-configuration</Code> pour OneLogin, <Code>https://login.microsoftonline.com/TENANT/v2.0/.well-known/openid-configuration</Code> pour Azure AD)</Li>
            <Li><Code>oidc_client_id</Code> : identifiant de l'application enregistrée auprès du fournisseur</Li>
            <Li><Code>oidc_client_secret</Code> : secret de l'application</Li>
            <Li><Code>oidc_redirect_uri</Code> : URI de callback (ex : <Code>https://quadrisigb.example.com/api/auth/oidc/callback</Code>)</Li>
            <Li><Code>oidc_scope</Code> : par défaut <Code>openid email profile</Code> ; ajouter <Code>groups</Code> ou un scope spécifique si le mapping des rôles utilise un claim de groupe</Li>
          </Ul>

          <H3>Fonctionnement et sécurité</H3>
          <Ul>
            <Li>Un bouton <strong>« Se connecter avec le SSO »</strong> apparaît sur la page de connexion (personnalisable via <Code>oidc_bouton_label</Code>).</Li>
            <Li>L'utilisateur est redirigé vers le fournisseur d'identité, puis revient avec un jeton.</Li>
            <Li>QuadriSIGB associe l'email du fournisseur à un compte utilisateur local.</Li>
            <Li>L'échange est protégé par <strong>state aléatoire</strong> stocké côté serveur (anti-CSRF), <strong>nonce</strong> vérifié dans l'id_token (anti-rejeu) et <strong>PKCE S256</strong>.</Li>
            <Li>La signature de l'id_token est vérifiée cryptographiquement via le JWKS du fournisseur, avec contrôle de l'audience et de l'issuer.</Li>
          </Ul>

          <H3>Création automatique de comptes</H3>
          <P>Si <Code>oidc_auto_create_user</Code> est à <strong>1</strong> (par défaut), un compte est créé automatiquement lors de la première connexion SSO. Le rôle attribué dépend du <em>mapping des rôles</em> ci-dessous ; à défaut de mapping, le rôle <Code>oidc_default_role</Code> est appliqué (par défaut <Code>user</Code>).</P>

          <H3>Mapping des rôles via les claims du fournisseur</H3>
          <P>Pour que les agents arrivent dans QuadriSIGB avec le bon rôle (administrateur général, agent catalogueur, agent circulation, etc.) selon leur appartenance dans le fournisseur d'identité, configurer un <strong>mapping de rôles</strong>.</P>
          <Ul>
            <Li>Le paramètre <Code>oidc_role_claim</Code> (par défaut <Code>groups</Code>) indique le nom du claim source à lire dans le jeton. Il supporte les claims simples (chaîne ou liste) et les claims imbriqués via la notation pointée (ex : <Code>department.code</Code>).</Li>
            <Li>Les règles de mapping sont stockées en base et gérées via les endpoints <Code>/api/auth/oidc/mappings</Code> (réservés à l'administrateur général). Chaque règle associe une valeur de claim à un rôle QuadriSIGB et à un jeu de permissions.</Li>
            <Li>À chaque connexion, la première règle dont la valeur de claim correspond à l'une des valeurs présentes dans le jeton (par ordre de priorité croissante) détermine le rôle et les permissions.</Li>
            <Li>Si <Code>oidc_overwrite_roles_on_login</Code> est à <strong>1</strong> (par défaut), le rôle et les permissions de l'utilisateur sont resynchronisés à chaque connexion. Un changement de groupe côté fournisseur d'identité est ainsi répercuté immédiatement.</Li>
          </Ul>

          <H3>Single Logout</H3>
          <P>Quand un utilisateur connecté en SSO clique sur « Se déconnecter », QuadriSIGB termine la session locale, révoque le refresh token côté serveur, puis redirige vers le fournisseur d'identité pour fermer aussi la session côté fournisseur. Cela évite qu'une simple reconnexion à QuadriSIGB rouvre silencieusement la session précédente.</P>

          <H3>Renouvellement silencieux de session (refresh token)</H3>
          <P>Si <Code>oidc_request_offline_access</Code> est à <strong>1</strong> (par défaut), QuadriSIGB demande au fournisseur d'identité un <em>refresh token</em> au moment de l'authentification. Ce jeton est conservé côté serveur et permet de prolonger automatiquement la session sans nouvelle interaction utilisateur.</P>
          <Ul>
            <Li>Quand une requête authentifiée échoue avec une erreur d'expiration de session, le client tente automatiquement un renouvellement via le refresh token avant de rejouer la requête.</Li>
            <Li>Le refresh token est stocké en base (table <Code>oidc_user_tokens</Code>), un par utilisateur, et tourne automatiquement à chaque renouvellement si le fournisseur le rotate.</Li>
            <Li>Si le fournisseur rejette le refresh token (révocation, expiration, changement de groupe restrictif…), il est supprimé côté QuadriSIGB et l'utilisateur doit se reconnecter explicitement.</Li>
            <Li>Le mapping des rôles est ré-appliqué à chaque renouvellement : un changement de groupe côté fournisseur est répercuté sans attendre un nouveau login.</Li>
          </Ul>

          <H3>Diagnostic de la configuration</H3>
          <P>L'endpoint <Code>GET /api/auth/oidc/health</Code> (réservé à l'administrateur général) vérifie en temps réel l'accessibilité du fournisseur d'identité, la complétude des paramètres et les capacités déclarées par l'IdP (présence de <Code>end_session_endpoint</Code> pour le Single Logout, support du grant <Code>refresh_token</Code>, nombre de clés publiées dans le JWKS). Permet de valider la configuration avant l'activation, sans risquer de couper l'authentification.</P>

          <H3>Configuration pas-à-pas : OneLogin</H3>
          <P>Procédure complète pour intégrer un tenant OneLogin (équivalent pour Okta, Azure AD, autres IdP : les noms d'écrans changent mais le flux est identique).</P>

          <H4>1. Côté OneLogin (administrateur du tenant)</H4>
          <Ol>
            <Li>Se connecter à l'interface d'administration OneLogin (<Code>&lt;sub&gt;.onelogin.com</Code>).</Li>
            <Li>Aller dans <strong>Applications → Add App</strong>, rechercher et sélectionner <strong>« OpenId Connect (OIDC) »</strong>.</Li>
            <Li>Donner un nom (ex. <em>QuadriSIGB</em>), une icône, et enregistrer.</Li>
            <Li>Dans l'onglet <strong>Configuration</strong> de l'application, renseigner les Redirect URIs : <Code>https://&lt;votre-domaine-quadrisigb&gt;/api/auth/oidc/callback</Code>. Cocher <em>Login URL</em> si OneLogin propose un IdP-initiated login.</Li>
            <Li>Onglet <strong>SSO</strong> : noter le <em>Client ID</em> et le <em>Client Secret</em> (générer un nouveau secret si nécessaire). Choisir <em>Token Endpoint Authentication Method</em> = <strong>POST</strong>.</Li>
            <Li>Onglet <strong>Parameters</strong> : ajouter un paramètre custom nommé <Code>groups</Code> de type <em>OneLogin Roles</em> (ou <em>User Groups</em> selon votre organisation). Cocher <em>Include in token</em> pour qu'il soit envoyé dans l'id_token et l'userinfo.</Li>
            <Li>Onglet <strong>Access</strong> : attribuer l'application aux rôles ou utilisateurs concernés (les agents et administrateurs autorisés à se connecter à QuadriSIGB).</Li>
          </Ol>

          <H4>2. Côté QuadriSIGB (administrateur général)</H4>
          <P>Dans <Badge>Administration → Paramètres généraux</Badge>, renseigner :</P>
          <Ul>
            <Li><Code>oidc_discovery_url</Code> = <Code>https://&lt;sub&gt;.onelogin.com/oidc/2/.well-known/openid-configuration</Code></Li>
            <Li><Code>oidc_client_id</Code> = client ID copié depuis OneLogin</Li>
            <Li><Code>oidc_client_secret</Code> = client secret copié depuis OneLogin</Li>
            <Li><Code>oidc_redirect_uri</Code> = <Code>https://&lt;votre-domaine&gt;/api/auth/oidc/callback</Code> (identique au Redirect URI déclaré côté OneLogin)</Li>
            <Li><Code>oidc_scope</Code> = <Code>openid email profile groups offline_access</Code></Li>
            <Li><Code>oidc_role_claim</Code> = <Code>groups</Code> (le paramètre custom déclaré à l'étape 6)</Li>
            <Li><Code>oidc_bouton_label</Code> = <em>Se connecter avec OneLogin</em> (libellé personnalisable affiché sur la page de connexion)</Li>
          </Ul>
          <P>Avant d'activer, créer les <strong>mappings de rôles</strong> via <Code>POST /api/auth/oidc/mappings</Code> pour chaque rôle OneLogin attendu. Exemple typique :</P>
          <Ul>
            <Li><Code>{`{"claim_value": "QuadriSIGB Admin", "qsigb_role": "admin_general", "permissions": {}}`}</Code></Li>
            <Li><Code>{`{"claim_value": "QuadriSIGB Catalogueur", "qsigb_role": "agent", "permissions": {"catalogage": true, "circulation": true}}`}</Code></Li>
          </Ul>
          <P>Une fois les mappings posés, lancer un diagnostic via <Code>GET /api/auth/oidc/health</Code> et vérifier que tous les checks sont au vert. Activer enfin <Code>oidc_actif = 1</Code> : un bouton « Se connecter avec OneLogin » apparaît sur la page de connexion publique.</P>

          <Note>La connexion classique (identifiant + mot de passe) reste toujours disponible, même quand le SSO est activé. Les deux méthodes coexistent.</Note>
        </>
      ),
    },
    {
      id: 'admin-annuaire', title: 'Annuaire LDAP ou Active Directory',
      content: (
        <>
          <H2>Connexion par l'annuaire de la collectivité</H2>
          <P>Un agent qui dispose d'un compte dans l'annuaire de la collectivité, OpenLDAP ou Active Directory, peut ouvrir sa session dans le SIGB avec le même identifiant et le même mot de passe. Il n'a pas de second mot de passe à retenir, et son départ de la collectivité ferme son accès au SIGB dès que la direction des systèmes d'information désactive son compte dans l'annuaire.</P>
          <P>Le SIGB ne recopie pas l'annuaire. À chaque connexion, il cherche la personne avec un compte de service, vérifie son mot de passe par une liaison à son propre nom, lit ses groupes et en déduit son profil. Il crée ensuite, ou met à jour, le compte local qui porte ses droits. Le reste du produit ne lit que ce compte local : une panne de l'annuaire ne peut donc ni ouvrir un accès ni l'élargir.</P>

          <H3>Accès</H3>
          <P><Badge>Administration → Annuaire LDAP / AD</Badge>, réservé à l'administrateur général. Les profils que reçoivent les agents se définissent à <Badge>Administration → Habilitations</Badge> ; cinq profils sont proposés au premier démarrage et restent modifiables : Administrateur, Catalogueur, Prêt et retour, Régisseur, Bénévole.</P>

          <H3>Connexion au serveur</H3>
          <Ul>
            <Li><strong>Nature de l'annuaire</strong> : LDAP ou Active Directory. Le bouton <em>Proposer les réglages d'Active Directory</em> remplit le filtre et les attributs usuels (<Code>sAMAccountName</Code>, <Code>memberOf</Code>) ; on les vérifie avant d'enregistrer.</Li>
            <Li><strong>Serveur</strong>, <strong>port</strong> et <strong>chiffrement</strong> : seules les liaisons chiffrées sont admises, LDAPS (port 636 en général) ou StartTLS (port 389 en général). Une liaison en clair ferait passer les mots de passe des agents sur le réseau.</Li>
            <Li><strong>Vérifier le certificat</strong> : coché par défaut. Quand le certificat du serveur est signé par une autorité interne, on colle le certificat de cette autorité, au format PEM, dans le champ prévu. Décocher la vérification expose la connexion à une interception ; on ne le fait que le temps d'un essai.</Li>
            <Li><strong>Compte de service</strong> et son <strong>mot de passe</strong> : compte en lecture seule fourni par la direction des systèmes d'information, qui sert à chercher la personne. Le mot de passe est chiffré en base et l'écran ne l'affiche jamais : un masque signale qu'il est enregistré. Laisser le masque en place conserve le mot de passe existant.</Li>
            <Li><strong>Délai d'attente</strong> : au-delà, l'annuaire est tenu pour injoignable.</Li>
          </Ul>

          <H3>Recherche des agents et de leurs groupes</H3>
          <Ul>
            <Li><strong>Base de recherche</strong> : branche de l'annuaire qui contient les agents, par exemple <Code>ou=agents,dc=example,dc=org</Code>.</Li>
            <Li><strong>Filtre</strong> : <Code>{'{login}'}</Code> reçoit l'identifiant saisi. Le SIGB l'échappe selon la RFC 4515 : un identifiant comme <Code>*</Code> ou <Code>x)(uid=*</Code> ne peut ni élargir la recherche ni réécrire le filtre. La recherche doit désigner exactement une personne ; si elle en trouve deux, la connexion est refusée.</Li>
            <Li><strong>Attributs</strong> de l'identifiant, du nom, du prénom et du courriel : recopiés sur le compte du SIGB à chaque connexion.</Li>
            <Li><strong>Groupes</strong> : par l'attribut <Code>memberOf</Code> de l'entrée, ou, quand l'annuaire ne le tient pas, par une recherche dans une base de groupes avec un filtre où <Code>{'{dn}'}</Code> reçoit le nom distinctif de la personne. Sous Active Directory, le filtre <Code>(member:1.2.840.113556.1.4.1941:={'{dn}'})</Code> retrouve aussi les groupes imbriqués.</Li>
          </Ul>

          <H3>Groupes de l'annuaire et profils du SIGB</H3>
          <P>Chaque ligne relie un groupe à un profil. Le groupe se désigne par son nom distinctif complet (<Code>cn=sigb-catalogueurs,ou=groupes,dc=example,dc=org</Code>) ou par son seul nom commun (<Code>sigb-catalogueurs</Code>), sans tenir compte de la casse. Quand une personne appartient à plusieurs groupes, la ligne de plus petite priorité l'emporte. Sans correspondance, la connexion est refusée, sauf si un profil par défaut est renseigné.</P>

          <H3>Comptes du SIGB</H3>
          <Ul>
            <Li><strong>Créer le compte à la première connexion</strong> : sinon, seul un agent dont le compte existe déjà peut entrer.</Li>
            <Li><strong>Recopier les droits à chaque connexion</strong> : un changement de groupe dans l'annuaire change le profil au SIGB dès la connexion suivante. Décoché, l'administrateur garde la main sur les droits après la première connexion.</Li>
            <Li><strong>Comptes locaux</strong> : un compte créé dans le SIGB, sans annuaire, par exemple le compte d'administration de secours, garde son mot de passe local. Décoché, seuls les comptes de l'annuaire peuvent entrer.</Li>
            <Li><strong>Repli si l'annuaire est injoignable</strong> : le SIGB garde alors l'empreinte du dernier mot de passe accepté par l'annuaire et l'admet pendant la panne. Décoché, le compte ne s'ouvre que par l'annuaire, et une panne de celui-ci empêche la connexion des agents qui en dépendent.</Li>
            <Li><strong>Rattacher un compte local de même identifiant</strong> : décoché par défaut. Un compte local existant n'est pas repris par l'annuaire sans décision de l'administrateur, pour éviter qu'un homonyme de l'annuaire n'hérite des droits d'un compte du SIGB.</Li>
          </Ul>

          <H3>Lecteurs du portail</H3>
          <P>Sur option, un lecteur peut se connecter au portail avec son compte de l'annuaire, par exemple l'annuaire d'une université ou d'un établissement scolaire. Le SIGB le retrouve par l'identifiant immuable déjà lié à sa fiche, sinon par le numéro de carte que porte l'attribut réglé. À la première connexion, la fiche retient cet identifiant et n'en accepte plus d'autre. Le courriel ne rattache un lecteur que si l'administrateur coche l'option prévue : une personne peut souvent modifier elle-même son adresse dans l'annuaire, et prendrait sinon la fiche d'un autre lecteur. Même cochée, l'option ne rattache jamais une fiche déjà liée à une autre entrée, ni une adresse que partagent deux fiches. S'il est inconnu, le SIGB peut inscrire le lecteur dans la bibliothèque et sous le type d'abonnement choisis. La connexion par carte et mot de passe reste ouverte.</P>

          <H3>Tester la connexion</H3>
          <P>Le bouton <em>Tester la connexion</em> joue les réglages affichés, même non enregistrés, étape par étape : liaison chiffrée du compte de service, recherche de la personne, lecture de ses groupes, profil qui en découle et, si on saisit son mot de passe, vérification de celui-ci. Chaque étape affiche sa réussite ou son motif d'échec.</P>

          <H3>Protections</H3>
          <Ul>
            <Li>Un mot de passe vide est refusé avant tout échange : il produirait une liaison anonyme, que beaucoup d'annuaires acceptent.</Li>
            <Li>Un compte se rattache à l'identifiant immuable de l'entrée : <Code>entryUUID</Code> sous OpenLDAP, <Code>objectGUID</Code> sous Active Directory, attribut réglable à l'écran. Cet identifiant ne change ni au renommage ni au déplacement de l'entrée ; le SIGB le compare à l'octet près, sans tenir compte d'aucune règle de casse ou d'accent, et un seul compte peut le porter. Le nom distinctif ne sert qu'à l'affichage et au journal.</Li>
            <Li>Si l'annuaire ne renvoie pas l'identifiant immuable, la connexion est refusée. Une fiche liée à un autre identifiant, ou qui porte un nom distinctif sans identifiant, n'est jamais reprise à la connexion : l'administrateur la rattache à la main, au bloc <em>Rattacher une fiche à l'annuaire</em>, avec l'identifiant que donne l'essai de connexion. Les règles automatiques (option de rattachement des comptes, numéro de carte, courriel admis) ne valent que pour une fiche jamais liée.</Li>
            <Li>Tant que l'annuaire n'a pas accepté le mot de passe, toute erreur rend la même réponse, « Identifiants incorrects », et compte comme un échec : personne inconnue, nom ambigu, mot de passe faux. Rien ne permet de deviner qui figure dans l'annuaire.</Li>
            <Li>Un identifiant de connexion plus long que les cinquante caractères d'un compte du SIGB est refusé, jamais tronqué.</Li>
            <Li>Les essais manqués comptent contre le verrou du compte, comme pour la connexion locale ; ceux qui portent sur un identifiant encore inconnu du SIGB sont bornés à part.</Li>
            <Li>Chaque connexion, chaque refus, chaque panne, chaque création de compte et chaque modification des réglages entre au journal de sécurité (<Code>auth.ldap.*</Code>, <Code>annuaire.*</Code>).</Li>
            <Li>Le second facteur réglé pour la classe du compte s'applique après l'annuaire, comme après un mot de passe local.</Li>
          </Ul>
          <Note>Désactiver l'annuaire rend la main aux mots de passe locaux. Un compte créé par l'annuaire sans repli porte une empreinte que personne ne connaît : l'administrateur lui attribue un nouveau mot de passe à la page Utilisateurs.</Note>

          <H3>Référence technique</H3>
          <Ul>
            <Li><Code>GET/PUT /api/admin/annuaire</Code> : réglages (clés <Code>ldap_*</Code> des paramètres globaux) ; le secret sort masqué.</Li>
            <Li><Code>POST /api/admin/annuaire/tester</Code> : essai pas à pas.</Li>
            <Li><Code>GET/POST /api/admin/annuaire/correspondances</Code>, <Code>PUT/DELETE /api/admin/annuaire/correspondances/{'{id}'}</Code> : table <Code>ldap_correspondances</Code>.</Li>
            <Li><Code>GET /api/admin/annuaire/comptes</Code> : comptes dont la colonne <Code>origine_authentification</Code> vaut <Code>ldap</Code>.</Li>
            <Li><Code>POST /api/admin/annuaire/rattachements</Code>, <Code>DELETE /api/admin/annuaire/rattachements/{'{cible}'}/{'{id}'}</Code> : rattachement manuel. Colonnes <Code>ldap_uid</Code> (collation binaire, index unique) sur <Code>utilisateurs</Code> et <Code>usagers</Code> ; la colonne <Code>ldap_dn</Code> ne sert qu'à l'affichage et au journal.</Li>
            <Li>Les portes de connexion inchangées pour l'interface : <Code>POST /api/auth/login</Code>, <Code>POST /api/public/auth/login</Code> et <Code>/api/public/auth/unified-login</Code>.</Li>
            <Li>Bibliothèque <Code>ldap3</Code> (pure Python), présente dans <Code>requirements.txt</Code>.</Li>
          </Ul>
        </>
      ),
    },
    {
      id: 'admin-saml', title: 'SSO (SAML 2.0)',
      content: (
        <>
          <H2>Authentification SAML 2.0 (fournisseur de service)</H2>
          <P>En complément du SSO OpenID Connect, QuadriSIGB intègre un <strong>fournisseur de service (SP) SAML 2.0</strong>, pour les annuaires d'agents exposés via une fédération SAML (cas fréquent des collectivités : annuaire LDAP relié à un IdP SAML). La logique est la même qu'OIDC : l'authentification est déléguée à l'IdP, les <strong>groupes</strong> renvoyés sont mappés vers les profils QuadriSIGB, et un jeton de session est émis.</P>

          <H3>Points d'accès</H3>
          <Ul>
            <Li><Code>GET /api/auth/saml/metadata</Code> : métadonnées du SP, à transmettre à l'administrateur de l'IdP de la collectivité.</Li>
            <Li><Code>GET /api/auth/saml/login</Code> : démarre l'authentification (génère l'AuthnRequest et redirige vers l'IdP).</Li>
            <Li><Code>POST /api/auth/saml/acs</Code> : assertion Consumer Service : valide la réponse signée de l'IdP, mappe les attributs et ouvre la session.</Li>
            <Li><Code>GET /api/auth/saml/health</Code> : diagnostic (paramètres présents, certificat, module xmlsec).</Li>
          </Ul>

          <H3>Activation</H3>
          <P>Tout se configure dans <Badge>Administration → Paramètres</Badge> (table des paramètres globaux), sans redéploiement. Permission requise : administrateur général.</P>
          <Ul>
            <Li><Code>saml_actif</Code> : passer à <strong>1</strong> pour activer (fait apparaître le bouton sur la page de connexion).</Li>
            <Li><Code>saml_sp_entity_id</Code> / <Code>saml_acs_url</Code> : identité du SP (ex. <Code>https://&lt;domaine&gt;/api/auth/saml/metadata</Code> et <Code>.../api/auth/saml/acs</Code>).</Li>
            <Li><Code>saml_idp_entity_id</Code>, <Code>saml_idp_sso_url</Code>, <Code>saml_idp_slo_url</Code> : coordonnées de l'IdP de la collectivité.</Li>
            <Li><Code>saml_idp_x509cert</Code> : certificat de signature de l'IdP (les assertions sont vérifiées : <Code>wantAssertionsSigned</Code>).</Li>
            <Li><Code>saml_sp_x509cert</Code> / <Code>saml_sp_private_key</Code> : optionnels, pour <strong>signer</strong> les requêtes du SP (SHA-256).</Li>
            <Li><Code>saml_attr_email</Code> (déf. <Code>email</Code>), <Code>saml_attr_nom</Code> (<Code>sn</Code>), <Code>saml_attr_prenom</Code> (<Code>givenName</Code>) : noms des attributs SAML lus.</Li>
            <Li><Code>saml_role_attr</Code> (déf. <Code>groups</Code>) : attribut portant les groupes, mappés vers les profils via la <strong>même table de mapping que l'OIDC</strong>.</Li>
            <Li><Code>saml_default_role</Code>, <Code>saml_auto_create_user</Code>, <Code>saml_overwrite_roles_on_login</Code> : mêmes comportements que côté OIDC.</Li>
          </Ul>

          <H3>Mise en œuvre</H3>
          <Ul>
            <Li>Communiquer l'URL de métadonnées du SP à la DSI ; récupérer en retour l'<strong>entity ID</strong>, l'<strong>URL SSO</strong> et le <strong>certificat</strong> de l'IdP.</Li>
            <Li>Renseigner les paramètres, activer, vérifier via <Code>/api/auth/saml/health</Code>.</Li>
            <Li>Sécurité : assertions signées exigées, vérification anti-rejeu de l'<Code>InResponseTo</Code> (les AuthnRequests émis sont mémorisés et consommés), liaison HTTP-POST pour l'ACS.</Li>
          </Ul>
          <Note>Comme pour l'OIDC, la connexion par identifiant/mot de passe reste disponible, et les deux SSO (OIDC et SAML) peuvent coexister.</Note>
        </>
      ),
    },
    {
      id: 'admin-cas-sso', title: 'SSO sortant : ressources numériques (CAS)',
      content: (
        <>
          <H2>SSO sortant : propagation d'identité vers les ressources numériques</H2>
          <P>Les SSO précédents (OIDC, SAML) sont <strong>entrants</strong> : quadriSIGB y <em>consomme</em> l'identité d'un fournisseur externe pour connecter ses agents. Le SSO <strong>sortant</strong> est l'inverse : QuadriSIGB <em>fournit</em> l'identité du lecteur (n° de carte, catégorie d'abonnement…) aux <strong>ressources numériques tierces</strong> (presse en ligne, VOD, autoformation) pour que l'usager y accède sans se ré-authentifier. Le protocole standard en bibliothèque française est <strong>CAS</strong> (Apereo, versions 1.0/2.0/3.0) : quadriSIGB joue ici le rôle de <strong>serveur CAS</strong>.</P>

          <H3>Principe</H3>
          <Ol>
            <Li>La ressource numérique (cliente CAS) redirige le navigateur du lecteur vers <Code>https://&lt;votre-portail&gt;/api/cas/login?service=&lt;url-retour&gt;</Code>.</Li>
            <Li>Le lecteur s'identifie avec sa carte de bibliothèque (page <Code>/cas-login</Code>).</Li>
            <Li>QuadriSIGB renvoie le navigateur vers <Code>&lt;url-retour&gt;?ticket=ST-xxxx</Code>.</Li>
            <Li>La ressource valide le ticket en serveur-à-serveur : <Code>GET /api/cas/serviceValidate?service=&amp;ticket=</Code> → QuadriSIGB répond en XML CAS avec l'identité et les attributs autorisés.</Li>
          </Ol>
          <P>Endpoints conformes : <Code>/api/cas/login</Code>, <Code>/api/cas/serviceValidate</Code> (et <Code>/api/cas/p3/serviceValidate</Code> pour CAS 3.0), <Code>/api/cas/validate</Code> (CAS 1.0), <Code>/api/cas/logout</Code>. <strong>L'URL CAS à communiquer à l'éditeur (« CAS server URL prefix ») est <Code>https://&lt;votre-portail&gt;/api/cas</Code>.</strong></P>

          <H3>Activation</H3>
          <P>Page <Badge>Administration → SSO ressources num.</Badge> (réservé à l'administrateur général) :</P>
          <Ul>
            <Li>Bouton <strong>Activer</strong> / Désactiver le service (paramètre global <Code>cas_actif</Code>, désactivé par défaut).</Li>
            <Li><strong>Registre des services autorisés</strong> : pour chaque ressource, un <em>nom</em> et une <em>URL de service autorisée</em> (préfixe). Seules les URL de retour commençant par un préfixe enregistré et actif sont acceptées : c'est la garde anti-fuite d'identité vers un service non déclaré.</Li>
            <Li><strong>Libération d'attributs par service</strong> (cases à cocher) : nom/prénom, e-mail, catégorie d'abonnement, ville. Le n° de carte est toujours transmis comme identifiant (<Code>cas:user</Code>). Principe de moindre divulgation : ne cocher que ce dont l'éditeur a besoin.</Li>
          </Ul>

          <H3>Sécurité</H3>
          <Ul>
            <Li>Les <strong>tickets de service</strong> sont à usage unique, à durée de vie courte (5 minutes), liés au <Code>service</Code> exact présenté au login et revalidés à l'identique.</Li>
            <Li>Seuls les comptes <strong>lecteurs</strong> (carte de bibliothèque) peuvent ouvrir une session sur une ressource numérique.</Li>
            <Li>Aucun service non enregistré ne peut obtenir d'identité (protection contre l'open-redirect et la captation d'attributs).</Li>
          </Ul>

          <Note>Le mécanisme SSO sortant standard est livré. Le raccordement effectif d'une ressource nommée (Cafeyn, Arte, ToutApprendre…) suppose son enregistrement par l'éditeur côté plateforme et l'accord sur les attributs à transmettre : c'est une opération de paramétrage menée en phase de déploiement, conjointe avec l'éditeur de la ressource.</Note>

          <H3>Enregistrement d'une ressource (self-service)</H3>
          <P>L'ajout d'une plateforme dans le SSO CAS est <strong>autonome</strong> depuis <Badge>Administration → SSO sortant (CAS)</Badge> : l'administrateur crée, modifie, active/désactive et supprime les <strong>services autorisés</strong> (nom, URL de service, attributs libérés) sans intervention de l'éditeur du SIGB. Endpoints : <Code>GET/POST/PUT/DELETE /api/cas/services</Code>.</P>
        </>
      ),
    },
    {
      id: 'admin-webkiosk', title: 'Connecteur Webkiosk (réservation de postes)',
      content: (
        <>
          <H2>Connecteur Webkiosk</H2>
          <P>QuadriSIGB s'interface avec une instance <strong>Aesis Webkiosk</strong> pour la gestion des postes publics : <strong>poussée des comptes usagers</strong> (chiffrée RSA) et <strong>lien SSO</strong> de réservation de poste depuis la fiche usager.</P>
          <H3>Configuration</H3>
          <P>Dans <Badge>Administration → Paramètres généraux → Connecteur Webkiosk</Badge>, renseigner :</P>
          <Ul>
            <Li><strong>URL de l'instance</strong> Webkiosk (<Code>https://…</Code>).</Li>
            <Li><strong>Clé publique RSA (PEM)</strong> fournie par l'instance Webkiosk. La clé est <strong>validée à l'enregistrement</strong> (format PEM/RSA) ; laisser le champ vide conserve la clé déjà en place.</Li>
          </Ul>
          <P>L'état du connecteur (configuré / non configuré) est visible et conditionne l'apparition du lien SSO. Endpoints : <Code>GET /api/webkiosk/status</Code>, <Code>POST /api/webkiosk/config</Code>, <Code>POST /api/webkiosk/push</Code>.</P>
        </>
      ),
    },
    {
      id: 'admin-api-keys', title: 'Clés API & interopérabilité',
      content: (
        <>
          <H2>Clés API : Interopérabilité</H2>
          <P>Les clés API permettent à des systèmes tiers (portail usager, script Python, connecteur RH, automate de prêt…) d'accéder à l'API QuadriSIGB sans session utilisateur interactive. Accessible via <Badge>Administration → Clés API</Badge> (réservé à l'administrateur général).</P>

          <H3>Créer une clé</H3>
          <Ul>
            <Li>Saisir un nom descriptif (ex : "Portail usager", "Script export stats", "Connecteur SIRH")</Li>
            <Li>Cocher les modules accessibles : Catalogage, Circulation, Usagers, Périodiques, RFID, Paramètres</Li>
            <Li>Cliquer sur <strong>Générer la clé</strong></Li>
          </Ul>
          <Note>La clé complète n'est affichée <strong>qu'une seule fois</strong> à la création. La copier immédiatement : il est impossible de la récupérer ensuite.</Note>

          <H3>Utiliser une clé</H3>
          <P>Ajouter l'en-tête <Code>X-API-Key</Code> à chaque requête :</P>
          <Pre>{`# Python
import requests
resp = requests.get(
    "https://sigb.mairie.fr/api/circulation/prets/usager/42",
    headers={"X-API-Key": "qsigb_xxxxxxxxxxxxxxxxxxxx"}
)

# curl
curl https://sigb.mairie.fr/api/notices \
  -H "X-API-Key: qsigb_xxxxxxxxxxxxxxxxxxxx"

# JavaScript / fetch
fetch('/api/usagers', {
  headers: { 'X-API-Key': 'qsigb_xxxxxxxxxxxxxxxxxxxx' }
})`}</Pre>

          <H3>Gestion</H3>
          <Ul>
            <Li><strong>Désactiver</strong> : la clé cesse de fonctionner immédiatement, sans la supprimer (réactivable)</Li>
            <Li><strong>Supprimer</strong> : suppression définitive, irréversible</Li>
            <Li><strong>Dernière utilisation</strong> : horodatage mis à jour à chaque appel authentifié avec cette clé</Li>
          </Ul>

          <H3>Documentation interactive</H3>
          <P>L'interface Swagger UI est accessible à <Code>/api/docs</Code> et permet de tester tous les endpoints directement depuis le navigateur. Le schéma OpenAPI (JSON) est disponible à <Code>/api/openapi.json</Code> pour générer des clients dans n'importe quel langage.</P>
          <Tip>Pour tester dans Swagger UI avec une clé API : cliquer sur <strong>Authorize</strong> en haut de la page, saisir la clé dans le champ <em>apiKeyAuth</em>.</Tip>

          <H3>Serveur NCIP (Z39.83)</H3>
          <P>En complément de SIP2, QuadriSIGB expose un <strong>serveur NCIP</strong> (NISO Circulation Interchange Protocol, norme ANSI/NISO Z39.83) en <strong>requête/réponse HTTP/XML</strong> sur l'endpoint unique <Code>POST /api/ncip</Code>. NCIP est utilisé par certains automates récents et surtout pour le <strong>partage de ressources entre établissements</strong> (prêt entre bibliothèques piloté de système à système).</P>
          <P><strong>Messages pris en charge</strong> : <Code>LookupUser</Code>, <Code>LookupItem</Code>, <Code>CheckOutItem</Code> (prêt), <Code>CheckInItem</Code> (retour), <Code>RenewItem</Code> (prolongation), <Code>RequestItem</Code> (réservation), <Code>CancelRequestItem</Code> (annulation). Tout autre message reçoit une réponse <Code>Problem</Code> (Unsupported Service). Les opérations réutilisent exactement la même logique métier que la circulation manuelle (règles, quotas, suspensions, transit, fonds flottant).</P>
          <H4>Activation</H4>
          <Ul>
            <Li><strong>Activer le service</strong> : <Badge>Administration → Paramètres</Badge>, passer <Code>ncip_actif</Code> à <Code>1</Code> (administrateur général). Tant qu'il vaut <Code>0</Code>, l'endpoint répond <Code>403</Code>.</Li>
            <Li><strong>Authentifier le partenaire</strong> : créer une clé API (ci-dessus) avec le module <em>Circulation</em>, transmise par le système tiers dans l'en-tête <Code>X-API-Key</Code> (un jeton Bearer fonctionne aussi).</Li>
            <Li><strong>Identifiants</strong> : l'usager est désigné par son numéro de carte (<Code>UserIdentifierValue</Code>), l'exemplaire par son code-barres (<Code>ItemIdentifierValue</Code>).</Li>
          </Ul>
          <P>Sécurité : le XML entrant est analysé via <Code>defusedxml</Code> (protection contre les attaques XXE / expansion d'entités).</P>
          <Pre>{`curl -X POST https://sigb.mairie.fr/api/ncip \\
  -H "X-API-Key: qsigb_xxxxxxxxxxxxxxxxxxxx" \\
  -H "Content-Type: application/xml" \\
  --data '<NCIPMessage version="http://www.niso.org/schemas/ncip/v2_0/ncip_v2_0.xsd"
    xmlns="http://www.niso.org/2008/ncip">
  <CheckOutItem>
    <UserId><UserIdentifierValue>0012345</UserIdentifierValue></UserId>
    <ItemId><ItemIdentifierValue>2010000123</ItemIdentifierValue></ItemId>
  </CheckOutItem>
</NCIPMessage>'`}</Pre>
        </>
      ),
    },
    {
      id: 'admin-diagnostic', title: 'Diagnostic systeme',
      content: (
        <>
          <H2>Outil de diagnostic</H2>
          <P>Accessible via <Badge>Administration &rarr; Diagnostic</Badge> (administrateur général uniquement). Affiche en temps réel l'état de santé du serveur et de tous les services.</P>

          <H3>Métriques affichées</H3>
          <Ul>
            <Li><strong>Système</strong> : nom du serveur, version OS, uptime, version Python</Li>
            <Li><strong>Espace disque</strong> : espace total, utilisé et libre avec jauge visuelle (vert &lt; 70%, jaune 70-85%, rouge &gt; 85%). Taille du dossier uploads</Li>
            <Li><strong>Mémoire</strong> : RAM totale, utilisée et disponible avec jauge visuelle</Li>
            <Li><strong>Base de données</strong> : statut de connexion, version MariaDB, taille totale, nombre de tables, top 5 des tables les plus volumineuses, temps de réponse</Li>
            <Li><strong>Meilisearch</strong> : statut, version, liste des index avec nombre de documents et taille</Li>
            <Li><strong>Services</strong> : état du serveur SIP2 (automates de prêt), du serveur SMTP (emails), et temps de réponse de l'API</Li>
          </Ul>

          <H3>Copier le diagnostic</H3>
          <P>Le bouton <strong>Copier le diagnostic</strong> en bas de page copie un rapport texte complet dans le presse-papiers. Ce rapport est formaté pour être collé directement dans un ticket de support Quadrifoglio. Il contient toutes les métriques dans un format lisible.</P>
          <Tip>En cas d'incident, commencez par ouvrir la page Diagnostic, cliquez sur Copier le diagnostic, puis collez le résultat dans votre ticket de support. Cela accélère considérablement le traitement de votre demande.</Tip>

          <H3>Actualisation</H3>
          <P>Le bouton <strong>Actualiser</strong> recharge les données. La case <strong>Auto (30s)</strong> active un rafraîchissement automatique toutes les 30 secondes, utile pour surveiller une situation en temps réel.</P>

          <H3>Actions de maintenance</H3>
          <P>Lorsque le socket Docker est disponible, une section <strong>Actions de maintenance</strong> apparaît avec des boutons permettant d'intervenir directement sans accès au serveur :</P>
          <Ul>
            <Li><strong>Redémarrer l'API</strong> : relance le backend FastAPI. Coupure de quelques secondes. Utile si l'application semble lente ou bloquée.</Li>
            <Li><strong>Redémarrer Meilisearch</strong> : relance le moteur de recherche. La recherche sera brièvement indisponible. Utile si les résultats de recherche semblent incorrects.</Li>
            <Li><strong>Redémarrer SIP2</strong> : relance le serveur SIP2 pour les automates de prêt. Les automates seront déconnectés quelques secondes.</Li>
            <Li><strong>Réindexer les notices</strong> : reconstruit complètement l'index de recherche. Peut prendre quelques minutes selon le volume de notices. Utile après un import ou si la recherche renvoie des résultats incohérents.</Li>
            <Li><strong>Redémarrer le serveur</strong> : <strong>action critique</strong> qui redémarre la machine entière. Tous les services seront coupés pendant 1 à 2 minutes. Une double confirmation est demandée. À utiliser en dernier recours si le serveur est dans un état incohérent.</Li>
          </Ul>
          <Tip>La base de données n'est volontairement pas redémarrable depuis cette interface pour éviter tout risque de corruption. En cas de problème avec la base, contactez le support.</Tip>
        </>
      ),
    },
    {
      id: 'admin-preprod', title: 'Préproduction',
      content: (
        <>
          <H2>Environnement de préproduction</H2>
          <P>Accessible via <Badge>Administration &rarr; Préproduction</Badge> (administrateur général uniquement). Permet de consulter l'état d'un second environnement, copie de la production, dédié aux tests, à l'intégration et à la formation.</P>

          <H3>Principe</H3>
          <Ul>
            <Li>La préproduction est un serveur séparé qui héberge une copie complète de la base et des fichiers de production.</Li>
            <Li>Aucun envoi externe (mail, SMS, webhook) n'est effectué depuis la préproduction. Les mails sont capturés localement et consultables via une interface dédiée fournie par l'éditeur.</Li>
            <Li>Un bandeau rouge en haut de l'application signale en permanence qu'on est en préproduction.</Li>
            <Li>Les saisies effectuées en préproduction sont éphémères : elles seront écrasées au prochain rafraîchissement.</Li>
          </Ul>

          <H3>Rafraîchissement à la demande</H3>
          <P>Le rafraîchissement de la préproduction est <strong>uniquement manuel</strong>, pour ne pas écraser une recette ou une préparation de formation en cours. Le bouton <strong>Lancer le rafraîchissement</strong> dépose une demande qui sera traitée dans la minute. Pendant l'opération, la préproduction est temporairement indisponible (généralement quelques minutes selon le volume de données).</P>
          <Tip>Avant un atelier de formation, pensez à rafraîchir la préproduction pour disposer d'un jeu de données à jour. Après une recette validée, pas besoin de rafraîchir : tant que vous ne le demandez pas, la préprod reste figée dans l'état où vous l'avez laissée.</Tip>

          <H3>Adresse</H3>
          <P>L'adresse de la préproduction est affichée en haut de la page. Elle est paramétrée par l'éditeur à l'installation et n'est pas modifiable depuis l'interface (sécurité).</P>
        </>
      ),
    },
    {
      id: 'admin-menu', title: 'Menu navigation',
      content: (
        <>
          <H2>Configuration du menu</H2>
          <P>Accessible via <Badge>Administration &rarr; Menu navigation</Badge> (administrateur général uniquement). Permet de personnaliser le menu latéral de l'application.</P>

          <H3>Visibilité des items</H3>
          <P>Chaque item du menu (standalone ou sous-item de groupe) peut être affiché ou masqué via un interrupteur. Les groupes entiers peuvent également être masqués, ce qui cache toutes leurs sous-entrées.</P>
          <Ul>
            <Li>Par défaut, tous les items sont visibles (aucune configuration requise)</Li>
            <Li>Les items masqués restent accessibles par URL directe : seul le lien dans le menu disparaît</Li>
            <Li>Masquer un groupe masque tous ses sous-items dans le menu</Li>
          </Ul>

          <H3>Liens personnalisés</H3>
          <P>L'administrateur peut ajouter des liens externes dans le menu, par exemple vers un intranet, un outil RH ou un portail partenaire.</P>
          <Ul>
            <Li><strong>Libellé</strong> : texte affiché dans le menu</Li>
            <Li><strong>URL</strong> : adresse du lien (https://...)</Li>
            <Li><strong>Groupe parent</strong> : le groupe dans lequel le lien apparaît (ou standalone)</Li>
            <Li><strong>Icône</strong> : choix parmi 20 icônes courantes</Li>
            <Li><strong>Cible</strong> : ouverture dans un nouvel onglet ou dans la même fenêtre</Li>
          </Ul>
          <P>Les liens personnalisés apparaissent dans le menu avec une petite icône de lien externe pour les distinguer des items natifs.</P>
        </>
      ),
    },
    {
      id: 'admin-securite', title: 'Sécurité & durcissement',
      content: (
        <>
          <H2>Sécurité de la plateforme</H2>
          <P>Cette section décrit les mesures de sécurité intégrées au produit. Elles complètent l'isolation par serveur dédié et l'hébergement en Union européenne décrits dans le contrat d'hébergement.</P>

          <H3>Authentification et mots de passe</H3>
          <Ul>
            <Li><strong>Verrou de la carte</strong> : après plusieurs codes manqués, le portail refuse la carte quelle que soit l'adresse réseau de l'appelant. Réglez le seuil et la durée dans <Badge>Réglages du portail → Sécurité des connexions</Badge> ; un seuil de 0 retire le verrou. Une réinitialisation du mot de passe le lève.</Li>
            <Li><strong>Lien de réinitialisation</strong> : valable une heure et une seule fois. Dès qu'un lien sert ou que le code change, les liens déjà envoyés cessent de valoir.</Li>
            <Li><strong>Application d'authentification</strong> : cinq essais par session de connexion. Au-delà, l'agent saisit de nouveau son mot de passe.</Li>
            <Li><strong>Adresse du visiteur</strong> : le journal et les limites de débit lisent le maillon posé par le dernier mandataire de confiance. L'exploitant déclare leur nombre dans <Code>QSIGB_MANDATAIRES_CONFIANCE</Code>.</Li>
            <Li><strong>Compte fermé</strong> : un compte désactivé ou arrivé à sa date d'expiration perd ses accès en trente secondes au plus, sans attendre la fin de sa session.</Li>
            <Li>Mots de passe stockés <strong>hachés</strong> (bcrypt) : jamais en clair, jamais réversibles.</Li>
            <Li><strong>Politique de robustesse</strong> appliquée à la création et à la modification d'un compte professionnel : 12 caractères minimum et au moins 3 classes parmi minuscules, majuscules, chiffres et caractères spéciaux. Un mot de passe trop faible est refusé.</Li>
            <Li>Double facteur (OTP) disponible, contrôle d'accès par rôle et par module, révocation immédiate des comptes.</Li>
            <Li>Limitation des tentatives d'authentification (anti-force brute).</Li>
          </Ul>

          <H3>Secret de signature des jetons</H3>
          <P>La clé de signature des jetons (<Code>SECRET_KEY</Code>) est <strong>obligatoire</strong> : en production, l'application refuse de démarrer si elle n'est pas définie, et aucune valeur par défaut n'est admise (un secret connu permettrait de forger des jetons). En développement (<Code>QSIGB_ENV=dev|test|local</Code>), une clé éphémère aléatoire est générée.</P>

          <H3>Chiffrement des secrets de tiers au repos</H3>
          <P>Les secrets des services tiers (clé OVH SMS, clé La Poste, secret de signature des webhooks) sont <strong>chiffrés au repos</strong> (Fernet / AES) avant stockage en base. La clé de chiffrement provient de l'environnement (<Code>QSIGB_SECRET_ENC_KEY</Code>, à défaut dérivée de <Code>SECRET_KEY</Code>) et n'est pas stockée en base : un export de la base seule ne révèle aucun secret. Les valeurs ne sont déchiffrées qu'au moment de l'appel sortant, et l'administration les masque.</P>

          <H3>Parsing XML durci (anti-XXE)</H3>
          <P>Tout le traitement XML de flux externes (SRU, OAI-PMH, BnF, ONIX/PNB, RSS, MARCXML) est durci par <Code>defusedxml</Code> : les entités externes et les DTD sont neutralisées, ce qui protège contre les attaques XXE et « billion laughs ».</P>

          <H3>Durcissement applicatif et analyse de code</H3>
          <Ul>
            <Li>Requêtes SQL paramétrées, assainissement des sorties HTML (anti-XSS), en-têtes de sécurité HTTP (anti-clickjacking, nosniff, HSTS).</Li>
            <Li><strong>Analyse statique de code (SAST)</strong> en intégration continue : Bandit et Semgrep (règles OWASP) s'exécutent à chaque modification du code.</Li>
          </Ul>
          <Tip>L'état de sécurité détaillé et la trajectoire de sécurisation (audits, test d'intrusion, jalons ISO 27001) figurent dans la réponse au questionnaire de sécurité jointe aux offres.</Tip>
        </>
      ),
    },
    {
      id: 'pret-secouru', title: 'Pret secouru (mode hors-ligne)',
      content: (
        <>
          <H2>Prêt secouru</H2>
          <P>Le prêt secouru est un <strong>mode d'urgence</strong> qui s'active automatiquement lorsque le réseau est coupé. Il permet de continuer à enregistrer des prêts même sans connexion au serveur.</P>

          <H3>Principe</H3>
          <P>En fonctionnement normal, QuadriSIGB fonctionne en temps réel avec le serveur. Aucune donnée n'est mise en cache, aucune latence n'est introduite. Lorsque le réseau tombe, la page Circulation bascule automatiquement sur un formulaire simplifié :</P>
          <Ul>
            <Li><strong>Étape 1</strong> : scanner (ou saisir) le numéro de carte de l'usager</Li>
            <Li><strong>Étape 2</strong> : scanner (ou saisir) le code-barres de l'exemplaire</Li>
            <Li><strong>Enregistrement</strong> : la paire (usager, exemplaire) est stockée localement dans le navigateur avec un horodatage</Li>
          </Ul>
          <P>C'est tout. Pas de recherche, pas de validation, pas de vérification de quota ou d'abonnement. Le prêt est enregistré tel quel : c'est le principe du mode dégradé.</P>

          <H3>Retour du réseau</H3>
          <P>Lorsque la connexion revient, les prêts de secours sont <strong>automatiquement rejoués</strong> dans l'ordre chronologique. Pour chaque prêt :</P>
          <Ul>
            <Li>L'usager est identifié par son numéro de carte</Li>
            <Li>L'exemplaire est identifié par son code-barres</Li>
            <Li>Le prêt est créé dans le système avec la date d'origine (celle du prêt de secours)</Li>
            <Li>Les règles de gestion normales (quota, abonnement, amendes) ne sont pas appliquées : le prêt a déjà été effectué physiquement</Li>
          </Ul>

          <H3>Conflits</H3>
          <P>Si un prêt de secours ne peut pas être rejoué (exemplaire déjà prêté à un autre usager, carte usager inconnue, etc.), il est signalé comme <strong>conflit</strong> dans un bandeau rouge en haut de la page Circulation. L'agent peut alors traiter chaque conflit manuellement.</P>

          <H3>Ce qui n'est PAS disponible en mode hors-ligne</H3>
          <Ul>
            <Li>Le <strong>retour</strong> : les retours impliquent des traitements complexes (amendes, réservations, transits) et doivent attendre le retour du réseau</Li>
            <Li>Les <strong>prolongations</strong>, <strong>recherches</strong>, <strong>réservations</strong> et toutes les autres opérations</Li>
          </Ul>
          <Tip>Le prêt secouru ne nécessite aucune préparation ni activation préalable. Il suffit que la page Circulation soit ouverte : la bascule est instantanée dès que le réseau tombe.</Tip>
        </>
      ),
    },
    {
      id: 'bibliobus', title: 'Bibliobus',
      content: (
        <>
          <H2>Bibliobus</H2>
          <P>Le module Bibliobus permet aux bibliothèques mobiles de fonctionner en <strong>mode autonome</strong> dans les zones sans couverture réseau. Contrairement au prêt secouru (mode d'urgence sans validation), le bibliobus embarque une copie complète des données et offre une circulation pleinement fonctionnelle hors-ligne.</P>

          <H3>Synchronisation</H3>
          <P>Avant chaque tournée, le bibliothécaire synchronise les données depuis le serveur vers le navigateur (IndexedDB) :</P>
          <Ul>
            <Li><strong>Première synchronisation</strong> : téléchargement complet : usagers, exemplaires, prêts en cours, règles de circulation, types d'abonnement</Li>
            <Li><strong>Synchronisations suivantes</strong> : incrémentales : seules les données modifiées depuis la dernière sync sont téléchargées (usagers et exemplaires). Les prêts en cours sont toujours rafraîchis intégralement.</Li>
          </Ul>
          <P>La carte de synchronisation affiche en permanence le nombre d'usagers, exemplaires et prêts cachés, ainsi que la date de dernière synchronisation.</P>

          <H3>Circulation hors-ligne</H3>
          <P>Une fois les données synchronisées, la page Bibliobus offre une interface de prêt et retour complète :</P>
          <Ul>
            <Li><strong>Recherche usager</strong> : recherche par nom, prénom ou numéro directement dans les données locales</Li>
            <Li><strong>Prêt</strong> : scan du code-barres, validation locale (exemplaire disponible, prêt autorisé, usager actif, abonnement non expiré), calcul automatique de la date de retour prévue</Li>
            <Li><strong>Retour</strong> : scan du code-barres, identification du prêt en cours, mise à jour locale</Li>
          </Ul>
          <P>Chaque opération effectuée hors-ligne est ajoutée à une <strong>file d'attente</strong> visible en bas de page.</P>

          <H3>Retour en ligne</H3>
          <P>Lorsque le réseau revient, les opérations en attente sont <strong>automatiquement rejouées</strong> dans l'ordre chronologique :</P>
          <Ul>
            <Li>Les prêts sont envoyés au serveur via l'API standard</Li>
            <Li>Les retours sont également rejoués</Li>
            <Li>En cas d'erreur serveur (exemplaire déjà prêté, usager inconnu), l'opération est marquée comme <strong>conflit</strong> et signalée dans un bandeau rouge</Li>
            <Li>Après le replay, une synchronisation fraîche est lancée automatiquement</Li>
          </Ul>

          <H3>Limitations</H3>
          <Ul>
            <Li>Les <strong>prolongations</strong> ne sont pas disponibles en mode autonome</Li>
            <Li>Les <strong>transits</strong> inter-sites ne sont pas gérés hors-ligne</Li>
            <Li>Les <strong>réservations</strong> ne sont pas consultables hors-ligne</Li>
            <Li>Les données cachées peuvent être <strong>légèrement obsolètes</strong> si un autre poste a modifié des données depuis la dernière synchronisation</Li>
          </Ul>
          <Tip>Pour une tournée type, synchronisez juste avant le départ. Les données restent disponibles aussi longtemps que le navigateur n'est pas vide (pas de limite de durée).</Tip>
        </>
      ),
    },
    ],
  },
  {
    id: 'budget-acquisitions', title: 'Budget des acquisitions',
    sections: [
      {
        id: 'budget-transferts', title: 'Transférer des crédits entre deux enveloppes',
        content: (
          <>
            <H2>Transférer des crédits entre deux enveloppes</H2>
            <P>Un transfert déplace une somme d'une ligne budgétaire vers une autre sans passer par une commande. C'est l'opération qui traduit une décision de gestion : la commission des acquisitions redéploie vingt mille euros du fonds imprimé vers la documentation électronique, un segment disciplinaire rend en fin d'année ce qu'il n'a pas consommé, un abondement reçu en cours d'exercice est ventilé entre plusieurs sections. Comme aucune facture ni aucun exemplaire ne vient témoigner du mouvement, tout repose sur la trace que l'application en garde.</P>

            <H3>Chemin d'activation</H3>
            <P>Menu <Badge>Acquisitions</Badge> puis <Badge>Pol. documentaire</Badge>. Sélectionnez l'exercice dans la liste déroulante en haut de page, puis cliquez sur <strong>Transférer des crédits</strong> dans le bandeau de l'exercice. Aucun paramètre n'est à activer au préalable et aucun module n'est à allumer : la fonction est disponible dès que deux enveloppes existent sur le même exercice. Le bouton est grisé lorsque l'exercice affiché est clos ou archivé.</P>

            <H3>Ce que le formulaire demande</H3>
            <Ul>
              <Li><strong>Enveloppe de départ</strong> : la liste affiche le nom de chaque enveloppe et sa dotation. Une fois l'enveloppe choisie, la ligne d'aide rappelle son disponible réel, c'est-à-dire sa dotation diminuée du réalisé et de l'engagé.</Li>
              <Li><strong>Enveloppe d'arrivée</strong> : même liste, privée de l'enveloppe de départ.</Li>
              <Li><strong>Montant</strong> : strictement positif. Pour rendre des crédits, inversez le départ et l'arrivée plutôt que de saisir un montant négatif.</Li>
              <Li><strong>Note de transaction</strong> : obligatoire. Un transfert sans note est refusé, parce que c'est la seule pièce qui expliquera le mouvement à la clôture de l'exercice.</Li>
            </Ul>

            <H3>Les refus et ce qu'ils veulent dire</H3>
            <P>Le transfert est refusé quand l'enveloppe de départ n'a plus le disponible correspondant. Le contrôle porte sur le disponible et non sur la dotation brute : retirer des crédits déjà dépensés ou déjà engagés fabriquerait un dépassement invisible sur la ligne de départ, qui n'apparaîtrait qu'à la réception des commandes en cours. Le message indique les deux montants, celui qui reste et celui qui était demandé.</P>
            <P>Il est également refusé entre deux enveloppes de deux exercices différents, un mouvement entre exercices relevant de la reconduction, et entre deux enveloppes tenues dans deux devises différentes. Dans ce dernier cas, l'application n'applique aucun taux de change de sa propre initiative : elle vous demande d'ouvrir une enveloppe dans la devise d'arrivée et de saisir vous-même le montant converti, ce qui laisse la responsabilité du taux à l'établissement.</P>

            <H3>La trace laissée par l'opération</H3>
            <P>Chaque transfert écrit une ligne dans le journal des mouvements, consultable dans l'onglet <Badge>Mouvements de crédits</Badge> de la même page. La ligne porte la date, la nature du mouvement, les deux enveloppes, le montant, la devise, la note de transaction et le compte de l'agent. Le nom des enveloppes y est recopié à côté de leur identifiant, de sorte que l'historique reste lisible même si une enveloppe est supprimée plus tard.</P>
            <P>Le même événement est écrit au <strong>journal d'audit de sécurité</strong> sous le code <Code>budget.transfert</Code>, avec l'auteur, son adresse réseau, les deux enveloppes et le montant. Ce journal est consultable dans <Badge>Administration → Journal d'audit</Badge> et s'exporte vers un collecteur de supervision.</P>

            <H3>Revenir sur un transfert</H3>
            <P>Un mouvement ne se supprime pas : il se contrepasse. Dans l'onglet <Badge>Mouvements de crédits</Badge>, l'icône de retour arrière en fin de ligne demande un motif, puis écrit le mouvement inverse. Les crédits repartent vers l'enveloppe de départ, le mouvement d'origine reste affiché avec la date de contrepassation, l'auteur, le motif et le numéro du mouvement qui l'annule. L'historique se lit donc dans les deux sens, ce que demande tout contrôle a posteriori.</P>
            <P>La contrepassation est elle-même refusée si l'enveloppe d'arrivée a entre-temps consommé les crédits reçus : reprendre une somme déjà engagée créerait le dépassement que le contrôle initial cherchait à éviter. Le message indique ce qui reste disponible.</P>
            <Note>Un transfert modifie la dotation des deux enveloppes, pas leur consommation. Le réalisé et l'engagé continuent de se calculer à l'affichage à partir des exemplaires acquis et des lignes de commande, sans traitement différé.</Note>
          </>
        ),
      },
      {
        id: 'budget-chargement', title: 'Charger les crédits depuis un fichier tableur',
        content: (
          <>
            <H2>Charger les crédits depuis un fichier tableur</H2>
            <P>Les dotations d'un exercice viennent le plus souvent du système financier de la collectivité ou de l'établissement, sous forme d'un tableau : une ligne par compte, un montant, parfois une note. Les ressaisir à la main sur cinquante ou deux cents enveloppes est long et risqué. Le chargement lit ce tableau et fixe les dotations, en rendant compte ligne par ligne de ce qu'il a retenu et de ce qu'il a écarté.</P>

            <H3>Chemin d'activation</H3>
            <P>Menu <Badge>Acquisitions</Badge> puis <Badge>Pol. documentaire</Badge>, bouton <strong>Charger des crédits</strong> dans le bandeau de l'exercice. Pour alimenter la liste des fichiers déposés sur le serveur, renseignez au préalable le paramètre <Code>poldoc_credits_depot</Code> dans <Badge>Administration → Paramètres</Badge> avec le chemin du répertoire où le service financier dépose ses fichiers, par exemple un dossier alimenté par transfert sécurisé. Le téléversement depuis le poste de l'agent fonctionne sans ce paramètre.</P>

            <H3>Le format attendu</H3>
            <P>La première ligne du fichier porte les intitulés des colonnes. Deux colonnes sont indispensables, <strong>enveloppe</strong> et <strong>montant</strong>. Quatre autres sont facultatives : <strong>année</strong>, <strong>devise</strong>, <strong>note</strong> et <strong>mode</strong>. Les intitulés sont comparés sur une forme réduite, sans accents ni majuscules, si bien que « Ligne budgétaire », « Libellé » ou « Compte » sont reconnus comme la colonne des enveloppes, et « Crédits » ou « Dotation » comme celle des montants.</P>
            <P>Les montants se lisent à la française comme à l'anglo-saxonne : 1 234,56 comme 1,234.56, avec ou sans symbole monétaire, avec l'espace insécable que produisent les tableurs. Les formats lus sont le CSV avec point-virgule, virgule ou tabulation, ainsi que le classeur XLSX. Le vieux format XLS binaire est refusé avec la marche à suivre, plutôt qu'analysé au jugé : un fichier mal lu produirait des montants faux, ce qui est pire qu'un refus.</P>

            <H3>Simuler avant d'écrire</H3>
            <P>Le bouton <strong>Simuler</strong> lit le fichier sans rien modifier et affiche deux tableaux : les lignes retenues avec la dotation avant et après, puis les lignes rejetées avec leur numéro dans le fichier d'origine et la raison en clair. Le bouton <strong>Appliquer</strong> ne devient actif qu'après cette lecture. Un chargement qui touche cent lignes budgétaires ne doit pas partir sur un clic.</P>

            <H3>Ce qui provoque un rejet</H3>
            <Ul>
              <Li>Aucune enveloppe ne porte ce nom sur l'exercice visé.</Li>
              <Li>Le nom désigne plusieurs enveloppes, par exemple deux enveloppes « Monographies » sous deux disciplines. Le rejet indique les parents et invite à écrire le chemin complet, sous la forme « Droit &gt; Monographies ».</Li>
              <Li>Le montant ne se lit pas. Il devient un rejet, jamais un zéro.</Li>
              <Li>La devise de la ligne ne correspond pas à celle de l'enveloppe.</Li>
              <Li>Deux lignes visent la même enveloppe. La seconde est écartée en renvoyant au numéro de la première.</Li>
              <Li>La ligne vise un autre exercice que celui du chargement, ou un exercice clos.</Li>
            </Ul>
            <P>Le rapport de rejets se télécharge au format tableur depuis la fenêtre de chargement ou depuis l'onglet <Badge>Chargements</Badge>. L'agent le renvoie tel quel au service financier, qui retrouve ses propres numéros de ligne.</P>

            <H3>Après l'application</H3>
            <P>Chaque ligne appliquée écrit un mouvement de crédits rattaché au lot, visible dans l'onglet <Badge>Mouvements de crédits</Badge>. Le chargement complet s'annule d'un bouton dans l'onglet <Badge>Chargements</Badge> : chaque enveloppe retrouve la dotation qu'elle avait avant le passage, et le journal conserve les deux mouvements. L'opération est journalisée à l'audit sous le code <Code>budget.chargement</Code>.</P>
            <P>Un fichier venu du répertoire de dépôt est déplacé après application dans le sous-répertoire <Code>traites</Code>, horodaté. Sans cela, un dépôt quotidien rejouerait indéfiniment le même fichier. Si le répertoire est monté en lecture seule, le chargement reste acquis et un avertissement invite à retirer le fichier à la main. L'empreinte du fichier est conservée, ce qui permet à la liste des dépôts de signaler un fichier déjà chargé.</P>
          </>
        ),
      },
      {
        id: 'budget-archivage', title: 'Clore puis archiver un exercice budgétaire',
        content: (
          <>
            <H2>Clore puis archiver un exercice budgétaire</H2>
            <P>Un exercice budgétaire passe par quatre états successifs. Il est d'abord <strong>préparé</strong> : ses enveloppes existent, il reçoit la reconduction de l'année précédente, mais il n'est la caisse de personne. Il est ensuite <strong>ouvert</strong> : c'est l'exercice courant. Il est <strong>clos</strong> quand l'année est arrêtée, ses enveloppes devenant consultables sans être modifiables. Il est enfin <strong>archivé</strong> : il sort des listes courantes tout en restant lisible et réutilisable.</P>

            <H3>Chemin d'activation</H3>
            <P>Menu <Badge>Acquisitions</Badge> puis <Badge>Pol. documentaire</Badge>. Le bandeau situé sous le titre affiche l'état de l'exercice sélectionné et les opérations possibles : <strong>Clore l'exercice</strong>, puis <strong>Archiver</strong>, et symétriquement <strong>Désarchiver</strong> et <strong>Rouvrir</strong>. La case <strong>Exercices archivés</strong>, à côté de la liste des années, ramène les exercices archivés dans le sélecteur.</P>

            <H3>Ce que la clôture vérifie</H3>
            <P>La clôture est refusée tant que l'exercice porte des commandes envoyées et non encore reçues. Le message donne le montant concerné. La raison est simple : ces engagements retomberaient sur un exercice fermé, et les factures arriveraient sans ligne budgétaire pour les recevoir. Réceptionnez ou annulez ces lignes, ou assumez le report en clôturant de force.</P>
            <P>La clôture forcée est réservée au rôle d'<strong>administrateur général</strong>. Le bouton apparaît dans le message de refus. L'opération est écrite au journal d'audit sous le code <Code>budget.exercice.cloture</Code>, avec le montant des engagements laissés en suspens et la mention du forçage.</P>

            <H3>Ce que la clôture interdit ensuite</H3>
            <P>Sur un exercice clos, les enveloppes ne se créent plus, ne se modifient plus et ne se suppriment plus. Les transferts de crédits et les chargements de fichier sont refusés. Les contrepassations le sont aussi. Cette garde est posée côté serveur sur toutes les routes concernées, pas seulement dans l'écran : sans elle, la clôture ne serait qu'un filtre d'affichage et n'aurait aucune valeur.</P>
            <P>La lecture, elle, reste entière. La synthèse annuelle, l'arborescence des enveloppes, le réalisé, l'engagé et les taux de renouvellement d'un exercice clos s'affichent comme ceux d'un exercice ouvert. C'est ce qui permet de rendre compte d'une année terminée sans la rouvrir.</P>

            <H3>Ce que l'archivage change</H3>
            <P>Seul un exercice clos s'archive. L'archivage le retire de la liste des exercices, donc du sélecteur d'année et de tous les écrans qui l'utilisent. Rien n'est effacé : les enveloppes, les mouvements de crédits et les chargements restent en base et redeviennent visibles en cochant <strong>Exercices archivés</strong>.</P>
            <P>Surtout, un exercice archivé reste une <strong>source de reconduction valable</strong>. C'est le point important : archiver ne met pas l'année au rebut, il la range. La reconduction accepte de partir d'un exercice clos ou archivé, ce qui est même le cas courant, puisqu'on reconduit une année terminée. Seul l'exercice d'arrivée doit être en écriture. L'arborescence complète est recopiée avec les rattachements entre enveloppes, les critères, les cibles en documents, les devises et un ajustement en pourcentage sur les montants, positif ou négatif.</P>

            <H3>Revenir en arrière</H3>
            <P><strong>Désarchiver</strong> ramène l'exercice à l'état clos, donc dans les listes. <strong>Rouvrir</strong> ramène un exercice clos à l'état ouvert et le remet en écriture. La réouverture est réservée à l'administrateur général et journalisée sous le code <Code>budget.exercice.reouverture</Code> : remettre en écriture un budget déjà arrêté est une décision de gestion, pas une manipulation d'écran.</P>
            <Tip>La séquence habituelle en fin d'année tient en quatre gestes : reconduire l'exercice vers l'année suivante, ouvrir le nouvel exercice, clore l'ancien une fois les dernières réceptions faites, puis l'archiver quand le compte financier est rendu.</Tip>
          </>
        ),
      },
      {
        id: 'budget-devise', title: 'Tenir une enveloppe dans une autre devise',
        content: (
          <>
            <H2>Tenir une enveloppe dans une autre devise</H2>
            <P>La devise est portée par l'enveloppe et non par l'établissement. Une bibliothèque universitaire qui paie un agrégateur nord-américain en dollars, un fonds alimenté par un fournisseur suisse, une ligne consacrée à des acquisitions en livres sterling : ces cas cohabitent avec un budget tenu en euros. Chaque ligne budgétaire déclare donc sa propre monnaie, et l'application ne convertit jamais d'elle-même.</P>

            <H3>Chemin d'activation</H3>
            <P>Menu <Badge>Acquisitions</Badge> puis <Badge>Pol. documentaire</Badge>, bouton <strong>Nouvelle enveloppe</strong> ou icône de modification sur une enveloppe existante. Le champ <strong>Devise du compte</strong> se trouve sous les cibles budgétaires. La valeur proposée est celle de l'exercice, elle-même issue du paramètre <Code>poldoc_devise_defaut</Code> réglable dans <Badge>Administration → Paramètres</Badge>. La devise de référence d'un exercice se règle par ailleurs dans le bouton <strong>Période fiscale</strong> du bandeau.</P>

            <H3>Les codes acceptés</H3>
            <P>Le sélecteur propose une douzaine de monnaies courantes en Europe et dans les pays partenaires habituels des bibliothèques françaises, avec leur libellé. Un code ISO 4217 absent de cette liste reste accepté dès lors qu'il s'écrit en trois lettres majuscules : un établissement qui paie un fournisseur dans une monnaie rare n'a pas à attendre une livraison de logiciel pour saisir son budget. Une saisie qui ne ressemble pas à un code, comme « euros », est refusée plutôt que remplacée en silence par l'euro, parce qu'un budget libellé dans la mauvaise devise ne se voit pas à l'écran mais se découvre à la clôture.</P>

            <H3>Une arborescence tient une seule monnaie</H3>
            <P>Une sous-enveloppe reprend obligatoirement la devise de son enveloppe parente. Le champ est alors affiché en lecture seule, avec le rappel du nom de la parente. La raison tient au calcul : les enveloppes parentes agrègent leurs filles de proche en proche pour afficher le réalisé, l'engagé et le disponible du regroupement. Additionner des euros et des dollars donnerait un nombre qui ne veut rien dire. Changer la devise d'une enveloppe qui porte des filles répercute le changement sur ces dernières, pour que l'arborescence reste cohérente d'un seul geste.</P>
            <P>Une enveloppe dont la devise diffère de celle de l'exercice est signalée par une étiquette dans l'arborescence, afin qu'un lecteur pressé ne prenne pas un montant en dollars pour un montant en euros.</P>

            <H3>Ce que la devise change dans les écrans</H3>
            <P>Tous les montants sont formatés selon la devise de leur enveloppe, avec le nombre de décimales propre à chaque monnaie, deux pour l'euro et le dollar, aucune pour le yen. La synthèse annuelle exprime ses quatre totaux dans la devise de référence de l'exercice, puis présente un tableau séparé par devise avec les crédits, le réalisé, l'engagé, le disponible et le pourcentage d'exécution de chacune. Ce tableau n'apparaît que si l'exercice comporte effectivement plusieurs monnaies. Aucune ligne de total général ne mélange les devises.</P>

            <H3>Les opérations refusées</H3>
            <P>Un transfert de crédits entre deux enveloppes de devises différentes est refusé, et le message explique la marche à suivre : ouvrir une enveloppe dans la devise d'arrivée, puis saisir le montant converti au taux retenu par l'établissement. L'application ne connaît pas votre taux, ne va pas le chercher sur un service externe et n'en invente pas. La conversion reste une décision comptable, prise et assumée par le service financier.</P>
            <P>De la même façon, une ligne d'un fichier de chargement qui porte une devise différente de celle de l'enveloppe visée est rejetée, avec les deux codes dans le motif. Une ligne sans colonne devise est acceptée : elle est réputée libellée dans la devise de l'enveloppe.</P>
            <Note>La reconduction d'un exercice vers le suivant recopie la devise de chaque enveloppe. Une ligne tenue en dollars le reste l'année suivante, avec son ajustement en pourcentage appliqué dans sa propre monnaie.</Note>
          </>
        ),
      },
      {
        id: 'budget-ouverture', title: 'Ouvrir un exercice avant le début de la période fiscale',
        content: (
          <>
            <H2>Ouvrir un exercice avant le début de la période fiscale</H2>
            <P>Préparer le budget de l'année suivante pendant que l'année en cours s'exécute est une pratique normale : la reconduction est lancée en novembre, les arbitrages sont saisis en décembre, les premières commandes partent parfois avant le premier janvier. L'application accepte cette anticipation, mais l'encadre, pour qu'une préparation ne se transforme pas par mégarde en seconde caisse ouverte dans laquelle les commandes de l'année en cours iraient s'imputer.</P>

            <H3>Chemin d'activation</H3>
            <P>Menu <Badge>Acquisitions</Badge> puis <Badge>Pol. documentaire</Badge>. Choisissez l'année dans le sélecteur, puis cliquez sur <strong>Période fiscale</strong> dans le bandeau pour déclarer les dates et la fenêtre d'anticipation, et sur <strong>Ouvrir l'exercice</strong> pour l'ouvrir. La fenêtre d'anticipation générale de l'établissement se règle dans <Badge>Administration → Paramètres</Badge> avec le paramètre <Code>poldoc_ouverture_anticipee_jours</Code>, réglé à trente jours à la livraison.</P>

            <H3>La période fiscale se déclare</H3>
            <P>Chaque exercice porte une date de début et une date de fin. Elles suivent l'année civile par défaut, du premier janvier au trente et un décembre, ce qui correspond au budget des collectivités. Les paramètres <Code>poldoc_exercice_debut_mois</Code> et <Code>poldoc_exercice_debut_jour</Code> décalent cette période par défaut pour un établissement dont le budget court sur douze mois à partir d'un autre point de départ, une année universitaire par exemple. Chaque exercice peut ensuite recevoir ses propres dates dans la fenêtre <strong>Période fiscale</strong>.</P>

            <H3>La règle d'ouverture</H3>
            <P>Un exercice s'ouvre au plus tôt un certain nombre de jours avant le début de sa période fiscale. Ce nombre vient du paramètre général, et se surcharge exercice par exercice dans le champ <strong>Ouverture anticipée (jours)</strong>. Laisser ce champ vide renvoie à la valeur générale. La valeur zéro interdit toute anticipation : l'exercice ne s'ouvre qu'à partir du premier jour de sa période. Le bandeau affiche en clair la date à partir de laquelle l'exercice devient ouvrable.</P>
            <P>Une ouverture demandée trop tôt est refusée avec la date qui convient, jamais avec un message technique. Deux autres règles s'appliquent en toutes circonstances : un exercice déjà ouvert ne se rouvre pas, et un exercice qui ne porte aucune enveloppe ne s'ouvre pas. Cette dernière règle évite d'ouvrir une caisse vide ; le message renvoie vers la reconduction ou vers la création d'une première enveloppe.</P>

            <H3>Passer outre</H3>
            <P>Le message de refus porte un lien <strong>Ouvrir quand même</strong>, réservé au rôle d'<strong>administrateur général</strong>. Il lève la seule règle de calendrier, jamais les autres. L'ouverture est écrite au journal d'audit sous le code <Code>budget.exercice.ouverture</Code>, avec la date de début de période, le nombre d'enveloppes et la mention du forçage. Un agent qui ne dispose pas du rôle reçoit un refus explicite plutôt qu'un bouton inactif sans explication.</P>

            <H3>Ce que l'état préparé permet déjà</H3>
            <P>Il n'est pas nécessaire d'ouvrir un exercice pour y travailler. À l'état préparé, un exercice reçoit la reconduction de l'année précédente, accepte la création et la modification d'enveloppes, accepte les transferts de crédits entre ses lignes et accepte le chargement de ses dotations depuis un fichier. L'ouverture n'ajoute qu'une chose, mais elle est décisive : elle déclare que cet exercice est celui sur lequel l'établissement engage désormais ses dépenses. Les deux exercices coexistent donc dans la base pendant toute la période de recouvrement, chacun avec ses enveloppes et son exécution propre.</P>
            <Tip>La reconduction crée automatiquement l'exercice d'arrivée à l'état préparé s'il n'existe pas encore. Préparer l'année suivante ne demande donc aucune déclaration préalable : reconduisez, ajustez, puis ouvrez le moment venu.</Tip>
          </>
        ),
      },
    ],
  },
  {
    id: 'fonds-reseaux', title: 'Fonds & Réseaux',
    sections: [
      {
        id: 'reseau-principe', title: 'Fonctionnement en réseau : principe et réglages',
        content: (
          <>
            <H2>Fonctionnement en réseau</H2>
            <P>Un réseau partage son catalogue et peut garder, bibliothèque par bibliothèque, ses agents, son budget, ses règles de prêt, ses tarifs et ses cartes. Ces réglages restent facultatifs : une instance à un seul site et un administrateur général n'ont rien à régler, et rien ne change pour eux.</P>
            <H3>Où régler</H3>
            <Ul>
              <Li><Badge>Administration → Fonctionnement du réseau</Badge> : mode des acquisitions, visibilité des abonnés, quota du réseau, mode des cartes, statuts d'exemplaire, codes de gestion, état des codes-barres hors préfixe. Écran réservé à l'administrateur général.</Li>
              <Li><Badge>Administration → Utilisateurs</Badge> ou <Badge>Habilitations</Badge> : bibliothèques accessibles à un compte ou à un profil.</Li>
              <Li><Badge>Administration → Sites / Bibliothèques</Badge> : préfixe et longueur des codes-barres, quota de prêts de la bibliothèque.</Li>
              <Li><Badge>Administration → Règles de circulation</Badge> et <Badge>Types d'abonnement</Badge> : droits de prêt, quotas, tarifs et cotisations.</Li>
            </Ul>
            <H3>Limiter un compte à ses bibliothèques</H3>
            <P>Sur la fiche du compte, cochez les bibliothèques accessibles. Sans case cochée, le compte couvre tout le réseau. Un administrateur général couvre toujours tout le réseau. Un retrait prend effet à la demande suivante de l'agent, sans attendre la fin de sa session.</P>
            <P>L'agent limité peut :</P>
            <Ul>
              <Li>lire tout le catalogue et tous les exemplaires du réseau, car le catalogue reste commun ;</Li>
              <Li>créer, modifier, supprimer et traiter par panier les seuls exemplaires de ses bibliothèques ;</Li>
              <Li>prêter et rendre au nom de ses seules bibliothèques ;</Li>
              <Li>modifier les seuls lecteurs de ses bibliothèques, et ouvrir une carte chez lui à un lecteur rattaché ailleurs ;</Li>
              <Li>consulter le tableau de bord, les rapports, les statistiques et les exports de lecteurs et de prêts pour ses seules bibliothèques.</Li>
            </Ul>
            <Tip>Un panier qui contient un élément d'une autre bibliothèque est refusé en entier, avec le nombre d'éléments en cause : le logiciel ne saute rien en silence.</Tip>
            <H3>Abonnés du réseau ou de la bibliothèque connectée</H3>
            <P>La liste des usagers propose « Tout le réseau » ou le nom de la bibliothèque connectée. Un lecteur appartient à une bibliothèque par son rattachement ou par une carte active qu'il y détient. Le réglage « Abonnés visibles d'un agent limité » peut réduire la vue aux seules bibliothèques de l'agent : la liste, la fiche, les prêts et les réservations des autres lecteurs lui sont alors fermés.</P>
            <H3>Clés d'API</H3>
            <P>Une clé couvre tout le réseau par un choix explicite, ou une liste de bibliothèques. Sa création exige ce choix, et <Badge>Administration → Clés API</Badge> permet de le modifier. Une clé fausse reçoit un refus, même si la demande porte aussi le jeton d'un agent. Les clés créées avant ce réglage conservent tout le réseau : relisez leur périmètre après la mise à jour.</P>
          </>
        ),
      },
      {
        id: 'reseau-acquisitions', title: 'Acquisitions autonomes ou groupées',
        content: (
          <>
            <H2>Acquisitions par bibliothèque</H2>
            <P>En mode <strong>autonome</strong>, réglage par défaut, un agent limité ne voit que les commandes, lignes, factures, enveloppes budgétaires, mouvements de crédits et réclamations de ses bibliothèques. Il ne peut ni ouvrir ni modifier ceux d'une autre, et les listes les lui taisent.</P>
            <Ul>
              <Li><strong>Commande</strong> : la bibliothèque émettrice se choisit à la création. Un agent limité à un seul site n'a rien à préciser ; limité à plusieurs, il choisit. La liste se filtre par bibliothèque.</Li>
              <Li><strong>Fournisseur</strong> : commun au réseau, donc visible de tous et modifiable par un agent non limité, ou propre à une bibliothèque et invisible des autres. Une commande ne peut viser que l'un ou l'autre.</Li>
              <Li><strong>Enveloppe</strong> : le champ « Bibliothèque » en fait le budget propre d'un site. Son exécution ne compte alors que les exemplaires et les commandes de ce site, et la synthèse annuelle donne l'état des comptes de la bibliothèque.</Li>
              <Li><strong>Transfert de crédits</strong> : les deux enveloppes doivent appartenir à l'agent.</Li>
              <Li><strong>Reconduction</strong> : un agent limité reconduit ses seules enveloppes.</Li>
              <Li><strong>Exercices et chargement des dotations</strong> : ces opérations engagent tout le réseau et restent à un agent non limité. L'agent limité peut lire l'état de l'exercice.</Li>
            </Ul>
            <P>Une commande ou une enveloppe sans bibliothèque relève du réseau : seul un agent non limité peut la voir. Pour la confier à une bibliothèque après la mise à jour, renseignez son site.</P>
            <H3>Passer en gestion groupée</H3>
            <P>Réglez « Acquisitions » sur <strong>Gestion groupée</strong>. Tout agent ayant accès aux acquisitions voit et gère aussitôt l'ensemble. Aucune donnée ne change : chaque objet garde sa bibliothèque, et le retour au mode autonome rétablit le cloisonnement.</P>
          </>
        ),
      },
      {
        id: 'reseau-quotas', title: 'Quotas et règles de prêt en réseau',
        content: (
          <>
            <H2>Trois plafonds</H2>
            <P>Un prêt, hors consultation sur place, doit tenir dans trois plafonds :</P>
            <Ul>
              <Li><strong>Le quota de la règle ou de l'abonnement.</strong> Celui d'une règle se compte sur les prêts qui répondent à ses critères : une règle « section Jeunesse, 5 » ne compte que les documents de cette section. Celui d'un abonnement se compte sur tous les prêts du lecteur, ou sur ceux de la bibliothèque s'il vient d'une carte propre à cette bibliothèque.</Li>
              <Li><strong>Le quota de la bibliothèque</strong>, sur sa fiche : prêts simultanés du lecteur dans ce site.</Li>
              <Li><strong>Le quota du réseau</strong> : tous les prêts du lecteur. La valeur la plus précise s'applique : règle, puis type d'abonnement, puis réglage général. Vide ou nul partout, il n'y a aucun plafond.</Li>
            </Ul>
            <P>Le message de refus nomme le plafond atteint et le décompte, par exemple « Quota du réseau atteint (12/12) ». Le serveur SIP2 applique le quota de la bibliothèque, le quota du réseau et le contrôle de carte. Il ne lit pas les règles de circulation pour le quota : il garde celui de l'abonnement.</P>
            <H3>Règles par site, catégorie, section et fonds</H3>
            <P>Une règle croise la bibliothèque, le type d'abonnement (catégorie d'emprunteur), le type d'usager, le type de document, la section et le fonds. Un axe vide vaut « tous ». La règle la plus précise s'applique, dans cet ordre : site, fonds, section, type de document, abonnement, type d'usager. Deux règles identiques sont refusées.</P>
            <P>Un agent limité peut écrire les règles de ses bibliothèques et lire celles du réseau. Il ne peut pas écrire une règle valable pour tout le réseau.</P>
            <Tip>Une règle de quota par type de document ne compte plus que les prêts de ce type. Relisez vos règles existantes après la mise à jour : une règle posée sur un seul type avec un petit quota devient moins stricte qu'auparavant.</Tip>
          </>
        ),
      },
      {
        id: 'reseau-cartes', title: 'Tarifs, cotisations et cartes',
        content: (
          <>
            <H2>Tarifs et cotisations</H2>
            <P>Dans <Badge>Types d'abonnement</Badge>, un type vaut pour tout le réseau ou pour une bibliothèque. Le bouton « Tarifs » ouvre ses lignes de tarif. Chaque ligne peut viser une bibliothèque, une commune de résidence, une catégorie d'emprunteur, une tranche d'âge, un support, une section ou un fonds. La ligne applicable répond à tous ses critères et en précise le plus, la bibliothèque comptant plus que tous les autres réunis. Sans ligne applicable, le tarif de base s'applique.</P>
            <P>Le logiciel calcule ainsi la cotisation proposée quand on établit une carte, et l'agent peut la modifier. Il ne crée aucune écriture comptable : la case « Cotisation réglée » garde seulement la trace du règlement.</P>
            <H2>Cartes de lecteur</H2>
            <P>L'onglet <Badge>Cartes et droits</Badge> de la fiche d'un usager liste, par bibliothèque, le numéro, l'abonnement, la validité et la cotisation.</P>
            <H3>Carte unique, réglage par défaut</H3>
            <P>Le numéro de la fiche vaut partout. Une ligne ajoutée à l'onglet ne porte pas de numéro : elle fixe l'abonnement et la cotisation du lecteur dans cette bibliothèque. Les droits peuvent donc rester différents d'un site à l'autre.</P>
            <H3>Une carte par bibliothèque, ou réseau partiel</H3>
            <P>Chaque carte reçoit son propre numéro, automatique ou saisi. Ce numéro retrouve le lecteur à la recherche, à la banque de prêt, au portail, au poste public, sur l'automate et par NCIP. Une bibliothèque refuse le prêt à un lecteur rattaché ailleurs qui n'y détient pas de carte ; un lecteur sans site de rattachement relève de tout le réseau. Une carte expirée bloque le prêt dans sa bibliothèque.</P>
            <H3>Évoluer vers la carte unique</H3>
            <P>Depuis <Badge>Fonctionnement du réseau</Badge>, l'écran annonce le nombre de numéros retirés et de lignes conservées, puis demande confirmation. Le passage retire les numéros secondaires et garde, par bibliothèque, l'abonnement, la validité et la cotisation. Les anciens numéros identifient encore le lecteur, car des cartes imprimées circulent. Le retour au mode précédent rétablit les numéros.</P>
          </>
        ),
      },
      {
        id: 'reseau-exemplaires', title: 'Statuts d\'exemplaire et codes-barres',
        content: (
          <>
            <H2>Statuts paramétrables</H2>
            <P>Les statuts et les codes de gestion se règlent dans <Badge>Fonctionnement du réseau</Badge>. Un statut porte trois effets :</P>
            <Ul>
              <Li><strong>Autorise le prêt</strong> : la banque de prêt et l'automate acceptent un exemplaire à ce statut. Le logiciel fixe ce réglage pour « Disponible », « Prêtée » et « Désherbée ».</Li>
              <Li><strong>Compte pour la réservation</strong> : un titre reste réservable si un exemplaire réservable porte un tel statut.</Li>
              <Li><strong>Paraît au portail</strong> : décoché, l'exemplaire disparaît de la fiche publique.</Li>
            </Ul>
            <P>Les valeurs marquées « logiciel » servent au prêt, au retour et au transit : on peut changer leur libellé, pas les retirer. Une valeur encore portée par des exemplaires ne se supprime pas. Le portail ne compte comme disponibles que les exemplaires au statut « Disponible » ; un statut propre à l'établissement y paraît sous son libellé.</P>
            <P>Un panier d'exemplaires peut changer le statut ou le code de gestion de tout un lot, avec aperçu et annulation. La recherche d'exemplaires filtre sur les deux.</P>
            <H2>Préfixe de code-barres</H2>
            <P>Sur la fiche d'une bibliothèque, le préfixe admet de 1 à 12 lettres ou chiffres et ne peut pas commencer celui d'une autre. Dès qu'il existe :</P>
            <Ul>
              <Li>un exemplaire créé sans code reçoit le suivant, à la longueur réglée (10 caractères par défaut) ;</Li>
              <Li>un code saisi ou modifié doit porter le préfixe de sa bibliothèque ;</Li>
              <Li>une bibliothèque sans préfixe ne peut pas prendre un code portant le préfixe d'une autre.</Li>
            </Ul>
            <P>Un exemplaire déjà étiqueté garde son code, y compris après un transfert ou une reprise. L'état « Codes-barres hors préfixe » le relève. Le contrôle s'applique à la saisie sur la fiche de l'exemplaire : l'import de notices et le catalogage rapide ne le déclenchent pas.</P>
          </>
        ),
      },
      {
        id: 'doc-fonds', title: 'Fonds documentaires',
        content: (
          <>
            <H2>Fonds documentaires</H2>
            <P>{"Un fonds regroupe logiquement des collections : Romans, BD, Gros caractères, DVD fiction, Documentaires jeunesse… Distinct du thésaurus (hiérarchique, indexation matière) et de la section/localisation (physique, rangement)."}</P>
            <H3>Gestion des fonds</H3>
            <P>{"Accessible via Catalogue > Fonds. Chaque fonds a un code court (ROM, BD, GC, DVD…) et un nom complet."}</P>
            <H3>Assignation aux exemplaires</H3>
            <P>{"Le fonds est assigné manuellement sur chaque exemplaire via le sélecteur dans le formulaire. Il n'est jamais calculé automatiquement : les systèmes qui tentent cette approche produisent des erreurs en cascade."}</P>
            <H3>Statistiques</H3>
            <P>{"Le fonds est disponible comme dimension dans l'analyse croisée. En complément, la dimension Début de cote permet de faire des statistiques sur les préfixes de cote sans fonds configurés."}</P>
          </>
        ),
      },
      {
        id: 'doc-reseaux', title: 'Réseaux',
        content: (
          <>
            <H2>Réseaux de bibliothèques</H2>
            <P>{"QuadriSIGB gère la hiérarchie réseau > bibliothèques. Un réseau regroupe plusieurs sites : une bibliothèque centrale et ses annexes de quartier, ou les bibliothèques d'une intercommunalité. Visible dans Administration > Sites."}</P>
            <P>{"L'architecture supporte plusieurs réseaux (intercommunalité regroupant plusieurs BM)."}</P>
          </>
        ),
      },
    ],
  },
  {
    id: 'catalogue-acquisitions', title: 'Circuit du livre : commande, réception, dépôts',
    sections: [{
      id: 'circuit-commande', title: 'De la commande à la réception',
      content: (
        <>
          <H2>Commander un titre</H2>
          <P>Le module suit un document depuis la saisie de la notice d'acquisition jusqu'à l'exemplaire en rayon. On y accède par <Badge>Acquisitions → Commandes</Badge>. Tout agent connecté travaille sur les commandes de ses bibliothèques ; l'administrateur règle le circuit dans <Badge>Administration → Acquisitions</Badge>.</P>
          <H3>Contrôle des doublons à la saisie</H3>
          <P>Pendant que l'agent saisit le titre ou l'ISBN d'une notice d'acquisition, l'écran indique si ce titre figure déjà au catalogue, sur une commande ouverte ou parmi les suggestions. L'ISBN se compare sous ses formes à dix et à treize chiffres, avec ou sans tirets. Si l'ISBN retrouve une notice, la commande s'y rattache : aucune seconde notice ne se crée. L'alerte n'interdit rien, l'agent décide.</P>
          <H3>Remise, section et ligne budgétaire</H3>
          <P>Une ligne sans remise saisie reprend la remise du fournisseur. Chaque ligne peut porter sa section ; la commande peut porter un numéro d'engagement, un exercice et une ligne budgétaire. Les filtres de la liste interrogent le fournisseur, le numéro, l'engagement, l'exercice, la ligne budgétaire, l'auteur et le titre.</P>
          <H3>Envoi et entrée au catalogue</H3>
          <P>Le bouton <Badge>Marquer envoyée</Badge> date la commande et, selon le réglage, verse ses titres au catalogue. La notice reste « en cours » et invisible du portail, sauf si l'établissement a choisi de signaler ses commandes : elle paraît alors avec le badge « En commande ». Le catalogue professionnel affiche aussi « En commande » et « Suggéré » sur chaque résultat concerné.</P>
          <H3>Réserver un titre en commande ou une suggestion</H3>
          <P>Quand le réglage <strong>Réserver un titre encore en commande</strong> est coché, l'agent et le lecteur peuvent réserver le titre avant son arrivée. Le bouton <Badge>Réserver</Badge> de l'écran Suggestions réserve un titre dès l'acceptation de la suggestion ; un autre réglage peut le faire d'office pour le lecteur qui l'a suggéré. À la réception, le premier de la file reçoit l'exemplaire et la tournée quotidienne des notifications lui envoie l'avis.</P>
          <H3>Réceptionner</H3>
          <Ul>
            <Li><strong>Lecture de l'ISBN</strong> : l'agent scanne le document dans le champ en tête de la commande. Le produit retrouve la ligne et ouvre sa réception. Un code absent du bon se signale, avec la commande qui le porte s'il y en a une.</Li>
            <Li><strong>Réception partielle</strong> : l'agent indique la quantité reçue. La ligne reste en attente tant que le compte n'y est pas, et la commande passe à « Partielle ».</Li>
            <Li><strong>Réception globale</strong> : le bouton <Badge>Tout réceptionner</Badge> solde les lignes attendues. Une ligne qui échoue n'arrête pas les suivantes et figure au compte rendu.</Li>
            <Li><strong>Exemplaires en sus</strong> : un exemplaire livré au-delà de la commande reste rattaché à sa ligne et compte à part.</Li>
            <Li><strong>Conformité</strong> : un ISBN lu différent de l'ISBN commandé refuse la réception et consigne une anomalie. L'agent peut aussi signaler un manquant ou un document défectueux. Les anomalies ouvertes s'affichent sur la commande jusqu'à leur clôture.</Li>
            <Li><strong>Numérotation</strong> : l'agent saisit un code-barres par exemplaire. Laissé vide, le code suit le préfixe de la bibliothèque si elle en a déclaré un, et reste à poser sinon.</Li>
            <Li><strong>Statut</strong> : l'exemplaire prend le statut réglé dans le circuit, ou celui que l'agent choisit à la réception. Il garde son fournisseur et sa ligne budgétaire.</Li>
            <Li><strong>Annulation d'une ligne</strong> : l'agent en donne le motif, conservé et affiché sur la ligne.</Li>
          </Ul>
          <H3>Suivi et relances</H3>
          <P><Badge>Acquisitions → Suivi et relances</Badge> liste les documents commandés avec les mêmes filtres, la réponse du fournisseur (à paraître, en réimpression, épuisé) et le nombre de relances. La liste sort en tableur ou en CSV. L'onglet <Badge>Relances à émettre</Badge> regroupe par fournisseur les lignes envoyées depuis plus longtemps que le délai réglé : l'agent coche des lignes ou les prend toutes, puis prépare la lettre ou l'envoie par courriel avec son PDF. Chaque relance reste consultable, et la ligne compte ses relances.</P>
          <Tip>L'envoi par courriel demande un serveur SMTP configuré. Sans lui, le produit refuse l'envoi en le disant, et la lettre reste à préparer pour l'impression.</Tip>
          <H3>Bons de commande et lettres</H3>
          <P>Le bon sort en PDF, en Word ou en tableur, et le bouton <Badge>Courriel</Badge> l'envoie au fournisseur. Il indique le fournisseur, le numéro, la bibliothèque, la date d'envoi et l'engagement. <Badge>Administration → Acquisitions → Bons et lettres</Badge> règle, pour le réseau ou pour une bibliothèque, la police, la taille, la couleur, le logo, l'en-tête, le pied de page, les colonnes et le tri. L'agent peut changer le tri au moment d'éditer : titre, auteur, éditeur, section ou prix.</P>
          <H3>Signet vers le catalogue</H3>
          <P>Dans <Badge>Administration → Acquisitions → Signet fournisseur</Badge>, l'agent fait glisser le bouton dans sa barre de favoris. Sur la fiche d'un livre chez un fournisseur, ce favori lit le titre et l'ISBN, puis ouvre une fiche du SIGB : l'agent y voit si le titre existe déjà et l'ajoute à une commande en brouillon. Il doit être connecté au SIGB dans ce navigateur. Un site qui interdit les favoris actifs par sa politique de sécurité bloque le signet : l'agent saisit alors l'ISBN à l'adresse <Code>/acquisitions/signet</Code>.</P>
          <H3>Suggestions</H3>
          <P>Accepter une suggestion dont le titre existe déjà ouvre une confirmation qui dit où il se trouve. Le réglage <strong>Réserver la décision sur les suggestions</strong> limite l'acceptation et le rejet aux agents dotés du droit Acquisitions, à attribuer dans <Badge>Administration → Utilisateurs</Badge>. L'écran exporte les suggestions en tableur.</P>
          <H3>Technique</H3>
          <P>Routes : <Code>GET /api/acquisitions/verifier</Code>, <Code>POST /api/acquisitions/etats-titres</Code>, <Code>GET /api/acquisitions/commandes/&#123;id&#125;/reperer</Code>, <Code>POST …/recevoir-tout</Code>, <Code>POST /api/acquisitions/lignes/&#123;id&#125;/anomalies</Code>, <Code>GET /api/acquisitions/suivi</Code>, <Code>GET|POST /api/acquisitions/relances</Code>, <Code>GET …/commandes/&#123;id&#125;/document</Code>, <Code>GET|PUT /api/acquisitions/modeles</Code>, <Code>GET|PUT /api/acquisitions/valeurs</Code>. Les routes qui désignent une commande, une ligne ou une relance passent par la garde du périmètre.</P>
        </>
      ),
    }, {
      id: 'circuit-import', title: "Profils d'import et comptes rendus",
      content: (
        <>
          <H2>Recevoir le fichier d'une source</H2>
          <P>Un profil décrit le fichier d'une source et la façon de le recevoir. <Badge>Administration → Profils d'import</Badge> les gère ; le droit Catalogage suffit. L'écran <Badge>Import</Badge> propose le profil, ou le choix direct d'un format. Charger, confirmer ou récupérer une notice demande ce même droit, et une session d'import n'appartient qu'à l'agent qui a chargé le fichier.</P>
          <H3>Ce qu'un profil règle</H3>
          <Ul>
            <Li><strong>Format</strong> : UNIMARC, Intermarc, MARC 21, MarcXML, Dublin Core ou fichier tabulé avec son séparateur et son encodage.</Li>
            <Li><strong>Colonnes</strong> d'un fichier tabulé : chaque en-tête vise une zone, par exemple <Code>200$a</Code>. Un fichier dont aucune colonne ne répond se refuse, avec les colonnes lues.</Li>
            <Li><strong>Zones</strong> : à écarter, à renommer, à préserver lors d'un remplacement.</Li>
            <Li><strong>Exemplaires</strong> : la lecture de la 995 sous-zone par sous-zone, la correspondance des valeurs, la bibliothèque, le fonds et le statut par défaut.</Li>
            <Li><strong>Doublons</strong> : la stratégie par défaut et les critères propres à la source.</Li>
            <Li><strong>Autorités</strong> : la liaison au passage des zones 6XX et 7XX aux autorités du catalogue, en créant celles qui manquent.</Li>
            <Li><strong>Adresse du fournisseur</strong> : un modèle https contenant <Code>&#123;isbn&#125;</Code> permet de récupérer une notice chez un fournisseur qui en publie. Le produit refuse une adresse privée et ne suit aucune redirection.</Li>
          </Ul>
          <H3>Profils livrés</H3>
          <P>Le produit livre des profils pour un fichier UNIMARC avec exemplaires, la médiathèque départementale, GAM, IndexPresse, Libfly, WikiLudo et Electre. Ce sont des points de départ : leurs colonnes et leurs zones se vérifient sur le premier fichier que la source remet, puis s'ajustent à l'écran. Toute autre source s'ajoute de la même façon.</P>
          <H3>Critères de doublon</H3>
          <P>Le haut de l'écran des profils règle les critères de tout l'établissement, essayés dans l'ordre coché : ISBN, EAN, ISSN, titre et auteur, titre, auteur et éditeur, titre et édition.</P>
          <H3>Bibliothèque et périmètre</H3>
          <P>Un agent limité à certaines bibliothèques ne peut importer que pour elles, avec ou sans exemplaires. Un exemplaire dont la 995 désigne une bibliothèque étrangère à son périmètre ne se crée pas, et le compte rendu en donne le motif.</P>
          <H3>Compte rendu</H3>
          <P>Chaque import garde le sort de chaque notice, importée, remplacée, ignorée ou en erreur, avec son motif et les refus d'exemplaires. Le bouton <Badge>Comptes rendus</Badge> les rouvre et le CSV les emporte.</P>
        </>
      ),
    }, {
      id: 'circuit-depots', title: 'Dépôts de la médiathèque départementale',
      content: (
        <>
          <H2>Suivre un dépôt extérieur</H2>
          <P><Badge>/depots</Badge> suit les documents qu'un prêteur confie au réseau. Un import avec un profil de dépôt crée le dépôt et ses exemplaires, dans le fonds choisi ; on peut aussi ouvrir un dépôt vide et y rattacher des exemplaires présents.</P>
          <Ul>
            <Li><strong>Retour partiel</strong> : l'agent colle ou scanne les codes rendus. Le document cesse aussitôt d'être prêtable. Un document en prêt reste au dépôt et le bilan le nomme.</Li>
            <Li><strong>Retrait</strong> : les exemplaires rendus quittent le catalogue. Une variante supprime aussi les notices restées sans exemplaire.</Li>
            <Li><strong>Bordereau</strong> : la liste sort en tableur pour accompagner la navette.</Li>
            <Li><strong>Distinction</strong> : le fonds identifie ces documents dans les recherches, les paniers et les statistiques.</Li>
          </Ul>
        </>
      ),
    }, {
      id: 'circuit-catalogue', title: 'Outils de catalogage et de recherche',
      content: (
        <>
          <H2>Catalogage</H2>
          <H3>Grilles</H3>
          <P>Dans une grille, chaque sous-zone peut porter une valeur par défaut et une liste de valeurs. Fermée, la liste s'impose en menu ; ouverte, elle suggère. La grille peut aussi désigner un modèle d'exemplaire, proposé d'office à la création. <Badge>Administration → Réglages du catalogue</Badge> ajoute de nouveaux types de notice, aussitôt offerts au catalogage et aux grilles.</P>
          <H3>Cote proposée</H3>
          <P>Le bouton <Badge>Proposer</Badge> de la fiche d'exemplaire applique la règle de l'établissement : <Code>&#123;classe&#125;</Code> pour l'indice 676 ou 686, <Code>&#123;auteur3&#125;</Code> et <Code>&#123;titre3&#125;</Code> pour trois lettres, <Code>&#123;section&#125;</Code>, <Code>&#123;annee&#125;</Code>, <Code>&#123;type&#125;</Code>.</P>
          <H3>Alerte au prêt et au retour</H3>
          <P>Le champ <strong>Alerte au prêt et au retour</strong> de l'exemplaire porte le message à vérifier au guichet : nombre de pièces d'un jeu, disque joint, piège. L'écran de circulation l'affiche à chaque passage.</P>
          <H3>Autorités</H3>
          <P>Sous une zone liée aux autorités, l'agent peut créer l'autorité saisie au statut provisoire, ou corriger sa forme retenue, sans quitter la notice. La liste des autorités offre des actions par lot, avec aperçu : statut, agence, fusion, suppression de celles que rien ne lie.</P>
          <H3>Éléments RDA</H3>
          <P>Le bouton <Badge>RDA</Badge> de la notice déduit du type de document les zones 181 (type de contenu, source rdacontent), 182 (type de médiation, source rdamedia) et 183 (type de support, source RDAfrCarrier). Une zone déjà présente reste telle quelle. Les codes livrés suivent la liste RDAfrCarrier du Comité français Unimarc et le mémo de catalogage de l'Abes ; <Badge>Administration, Réglages du catalogue</Badge> permet de les ajuster type par type. Le produit conserve aussi les zones reçues de la BnF ou d'une autre source.</P>
          <H3>Zone 995 à l'export</H3>
          <P>Les exports UNIMARC restituent chaque exemplaire en zone 995, fournisseur et ligne budgétaire compris. La Recommandation 995 définit l'origine ($a), le dépositaire ($c), le code-barres ($f), la cote ($k), la catégorie de circulation ($o), le type ($r) et la note ($u). Elle ne prévoit ni prix, ni budget, ni statut, ni nouveauté, ni visibilité : ces données occupent les sous-zones locales $v à $z. <Badge>Administration, Réglages du catalogue</Badge> permet de déplacer ou d'écarter chaque donnée.</P>
          <H3>Suggestion d'achat au catalogue professionnel</H3>
          <P>Dès son dépôt, la suggestion porte le badge <Badge>Suggéré</Badge> sur la notice, dans la liste des notices, la recherche avancée et la fiche. Un titre absent du catalogue reçoit une notice en cours de catalogage, que le portail ne montre pas. Le rejet ou la suppression de la suggestion retire cette notice si rien d'autre ne s'y rattache ; une notice qui existait avant la suggestion reste intacte.</P>
          <H3>Récupération chez le fournisseur</H3>
          <P>Quand le profil d'import déclare une adresse de notice contenant <Code>{'{isbn}'}</Code>, l'écran d'import propose de saisir un ISBN : le produit peut télécharger la notice en https, depuis une adresse publique, puis ouvre l'aperçu habituel. Le fournisseur doit exposer une telle adresse.</P>
          <H3>Abonnements et enveloppes</H3>
          <P>Le montant annuel d'un abonnement imputé sur une enveloppe s'ajoute à l'engagé de chaque exercice que l'abonnement couvre, tant qu'il reste actif. Un exemplaire imputé nommément sur une enveloppe compte à son réalisé, quels que soient les critères de celle-ci.</P>
          <H3>Documents de gestion</H3>
          <P><Badge>Administration, Documents de gestion</Badge> règle pour chaque document la police, la taille, la couleur, l'en-tête, le pied de page et le logo : lettres de rappel et de relance, bons de commande, étiquettes de cote, avis de mise à disposition, statistiques, fermetures, invitations, listes de nouveautés et bibliographies. Le même écran tire les nouveautés, les fermetures et les invitations en PDF, en Word (.docx) ou en OpenDocument (.odt). Les exports de lignes, les statistiques, les lettres à imprimer et les paniers de notices offrent aussi ces deux formats, que peuvent ouvrir Microsoft Word, LibreOffice Writer et OnlyOffice. Les statistiques portent un histogramme. Sur l'étiquette de dos, la taille reste limitée à 10 points.</P>
          <H3>Statut du prêt hors site</H3>
          <P>Un document prêté par une autre bibliothèque que la sienne affiche le statut réglé dans <Badge>Administration, Réseau</Badge> jusqu'à son retour, et la bibliothèque qui l'a prêté. Il reste compté comme prêté par les quotas, les réservations et les statistiques. Un document rendu hors de sa bibliothèque passe « En transit ».</P>
          <H3>Tomes manquants</H3>
          <P><Badge>/series-manquants</Badge> compare les tomes présents d'une série à la suite 1…n. Le numéro vient de la sous-zone v des zones 461 et 225, à défaut de la tomaison de l'exemplaire. Le tome le plus élevé borne le calcul : un dernier tome absent ne se voit pas. Avec une bibliothèque choisie, seuls ses exemplaires comptent.</P>
          <H3>Traitements récurrents</H3>
          <P>Sur un panier d'exemplaires, l'agent peut enregistrer une correction répétée chaque jour, semaine, mois ou année. Elle passe par les corrections planifiées, avec le périmètre actuel de son auteur.</P>
          <H3>Dérivation sur plusieurs bases</H3>
          <P>Le choix <strong>Toutes les sources</strong> de la dérivation interroge ensemble les sources déclarées. Une source injoignable se nomme sans priver des autres. Dans <Badge>Administration, Sources de catalogues</Badge>, le champ <strong>Zones à écarter à l'import</strong> permet de retirer des zones par source, par exemple 610 ou 9xx.</P>
          <H2>Recherche</H2>
          <H3>Phonétique</H3>
          <P>Quand la recherche simple rend moins de résultats que le seuil réglé, le produit la complète par le son des mots : « filosofie » retrouve « philosophie ». Ces notices portent la mention « Orthographe voisine ». Les notices chargées avant l'arrivée de cette fonction demandent une réindexation, à lancer dans les réglages du catalogue.</P>
          <H3>Champs de la recherche simple et raccourcis</H3>
          <P>Les réglages du catalogue choisissent les champs interrogés par la recherche simple et les raccourcis de zones de la recherche avancée.</P>
          <H3>Abonnés</H3>
          <P>Le bouton <Badge>Plus de critères</Badge> de la liste des usagers ajoute le prénom, le courriel, la commune, le code postal, la catégorie socioprofessionnelle, le quartier, l'âge et l'état de l'abonnement.</P>
          <H3>Filtres enregistrés</H3>
          <P>La recherche avancée, la recherche d'exemplaires et la liste des usagers enregistrent leurs filtres sous un nom, propre à l'agent.</P>
        </>
      ),
    }, {
      id: 'circuit-collections', title: 'Périodiques, malles, récolement, désherbage, historique',
      content: (
        <>
          <H2>Périodiques</H2>
          <P>Sur la fiche d'un abonnement, l'agent déclare les périodes de non-parution : le calendrier les saute et les numéros attendus qui y tombent quittent les retards. Il y impute aussi un montant annuel et une ligne budgétaire. L'icône du journal, sur chaque numéro, ouvre sa couverture et son dépouillement : chaque article devient une notice analytique reliée au titre par la zone 461. Le lien <Badge>Rattacher les articles importés</Badge> relie aux numéros les références chargées par un profil de presse, quand leur zone 461 cite ce titre et ce numéro exactement.</P>
          <H2>Malles et outils d'animation</H2>
          <P>La catégorie « Malles thématiques » arrive prête dans l'inventaire du matériel. L'icône <Badge>Contenu</Badge> désigne la notice chapeau et les documents de la malle. Une réservation peut nommer la bibliothèque destinataire. Ces fiches restent invisibles du portail.</P>
          <H2>Récolement</H2>
          <P>L'écran filtre par bibliothèque. Après le rapport, une campagne pose sur les manquants un statut choisi dans le référentiel, « Absent du récolement » par défaut, et son libellé précise la bibliothèque et l'année. Le statut d'avant reste en mémoire : il revient seul si le document repasse au scan d'un récolement ou au retour du guichet. Une campagne de documents numériques vérifie le lien de chaque exemplaire numérique du périmètre, rend le rapport et peut déclarer absents les documents injoignables.</P>
          <H2>Désherbage</H2>
          <P>Les statuts intermédiaires « À donner », « À vendre » et « À pilonner » s'ajoutent au statut définitif « Désherbé ». Tous échappent au portail : une notice dont tous les exemplaires les portent quitte aussi les résultats et sa fiche publique répond introuvable. Les réglages du catalogue tiennent la liste des motifs. La recherche d'exemplaires filtre par motif, et l'export peut reprendre sa colonne.</P>
          <H2>Historique du réseau</H2>
          <P><Badge>Évaluation → Historique du réseau</Badge> compare d'une année à l'autre le fonds, les acquisitions, les prêts, les inscriptions et les réservations, pour le réseau, une bibliothèque ou une section. Chaque nuit, le produit fige le mois courant et le mois précédent ; un compteur figé ne baisse plus quand on supprime ensuite un exemplaire. Un bouton calcule une année passée à partir de ce que la base contient encore.</P>
        </>
      ),
    }],
  },
  {
    id: 'doc-desherbage', title: 'Désherbage',
    sections: [{
      id: 'desherbage-doc', title: 'Scoring intelligent',
      content: (
        <>
          <H2>Désherbage intelligent</H2>
          <P>{"Module isolé (Désherbage > Analyse). Score 0-100 par exemplaire, calculé chaque nuit (3h30) sur 6 critères pondérables : âge, nb prêts, dernier prêt, état physique, doublons réseau, date de publication."}</P>
          <H3>Protections</H3>
          <Ul>
            <Li>{"Dernier exemplaire sur le réseau : score réduit de 20%"}</Li>
            <Li>{"Fait partie d'une série/collection : score réduit de 15%"}</Li>
            <Li>{"Réservations actives : -20 points"}</Li>
          </Ul>
          <P>{"Les protections réduisent le score mais ne bloquent jamais. L'agent peut toujours sélectionner et désherber."}</P>
          <H3>Profil de pondération</H3>
          <P>{"Chaque utilisateur peut ajuster les poids des critères (bouton Pondération). Un bibliothécaire jeunesse et un bibliothécaire patrimonial n'ont pas les mêmes critères."}</P>
          <H3>Recherches enregistrées</H3>
          <P>{"Sauvegarder et rappeler des combinaisons de filtres. Ex : DVD fiction adulte Falala."}</P>
          <H3>Workflow</H3>
          <Ul>
            <Li>Consulter les scores (facettes : section, localisation, type, état, site)</Li>
            <Li>{"Filtrer par cote/préfixe, auteur, seuil de score"}</Li>
            <Li>{"Sélectionner > envoyer dans un panier de désherbage"}</Li>
            <Li>{"Depuis le panier : Désherber + supprimer (cascade notice si dernier exemplaire)"}</Li>
          </Ul>

          <H3>Codes de pilon</H3>
          <P>Le désherbage (en lot via les paniers ou unitairement sur la fiche exemplaire) peut porter un <strong>code de pilon</strong> (motif de retrait). La liste des codes est <strong>paramétrable</strong> via <Code>codes_pilon</Code> (libellés séparés par des virgules ; valeurs par défaut : Mauvais état, Obsolète, Doublon, Perdu, Don non retenu, Désuet, Peu emprunté). Le motif est enregistré sur l'exemplaire (<Code>motif_pilon</Code>) et exposé par <Code>GET /api/exemplaires/refs/codes-pilon</Code>.</P>

          <H3>Suppression du dernier exemplaire</H3>
          <P>À la suppression unitaire d'un exemplaire depuis la fiche, si c'est le <strong>dernier de la notice</strong>, l'agent est averti et l'application <strong>propose de supprimer aussi la notice bibliographique</strong> devenue sans exemplaire (choix explicite, jamais automatique). En lot, l'action « Désherber + supprimer » du panier supprime les notices devenues orphelines. La réponse de suppression indique <Code>notice_orpheline</Code> et <Code>notice_supprimee</Code>.</P>
        </>
      ),
    },
    {
      id: 'desherbage-periodiques', title: 'Périodiques (conservation)',
      content: (
        <>
          <H2>Désherbage des périodiques</H2>
          <P>{"Le désherbage des périodiques repose sur une politique de conservation définie par abonnement (c'est-à-dire par titre × par site)."}</P>
          <H3>Politique de conservation</H3>
          <P>{"Pour chaque abonnement, dans Périodiques > Éditer l'abonnement > Politique de conservation :"}</P>
          <Ul>
            <Li><strong>Indéfinie</strong> : tous les numéros sont conservés sans limite. C'est le comportement par défaut.</Li>
            <Li><strong>N mois</strong> : les numéros reçus depuis plus de N mois sont proposés au désherbage.</Li>
            <Li><strong>N années</strong> : les numéros reçus depuis plus de N années sont proposés au désherbage.</Li>
          </Ul>
          <P>{"Exemple : la bibliothèque Carnegie conserve L'Union indéfiniment, Falala un an, Chemin Vert trois mois. Chaque site a sa propre politique sur le même titre."}</P>
          <H3>Affichage public</H3>
          <P>{"La politique de conservation est affichée dans la fiche notice du catalogue public, au niveau de l'état de collection par site : « Conservé 1 an », « Conservation indéfinie », etc."}</P>
          <H3>Liste de désherbage</H3>
          <P>{"L'endpoint GET /api/desherbage/periodiques (filtre optionnel par site) retourne la liste des numéros arrivés dont la date de réception dépasse la durée de conservation. Ces numéros peuvent être envoyés au pilon."}</P>
        </>
      ),
    }],
  },
  {
    id: 'preferences', title: 'Préférences du compte',
    sections: [{
      id: 'preferences-ia', title: 'Régler les fonctions d\u2019intelligence artificielle pour son compte',
      content: (
        <>
          <H2>Réglage individuel des fonctions d'intelligence artificielle</H2>
          <P>Deux niveaux de décision se superposent sans se confondre. L'établissement décide de ce qui est installé et ouvert : sans index vectoriel calculé, sans modèle mis à disposition, une fonction n'existe pour personne. Chaque agent décide ensuite, pour son seul compte, de ce qu'il veut voir sur son poste. Le réglage individuel ne peut donc que restreindre : rallumer ici une fonction que l'établissement a fermée ne la ferait pas réapparaître.</P>

          <H3>Chemin d'activation</H3>
          <P>Le réglage est ouvert à tout agent connecté, sans droit particulier. Cliquer sur son nom en bas de la barre latérale, puis <strong>Préférences du compte</strong>. La page est également accessible par l'adresse <Code>/preferences</Code> et par la palette de commandes. Chaque case s'enregistre au moment où on la coche : il n'y a pas de bouton d'enregistrement ; l'effet est immédiat sur les écrans déjà ouverts.</P>

          <H3>Les suggestions sémantiques</H3>
          <P>Sous les résultats du catalogue, une liste de documents proches du sens de la recherche apparaît lorsque la recherche par mots-clés rend peu de résultats. Elle est calculée par similarité vectorielle : le libellé cherché et les notices sont projetés dans le même espace, et les plus voisins remontent, même sans mot commun. Un catalogueur qui travaille sur des cotes ou des codes-barres n'en tire rien et la trouve encombrante ; un agent de renseignement bibliographique s'en sert tous les jours. D'où le réglage par compte plutôt qu'un arbitrage d'administrateur.</P>
          <P>Éteintes, les suggestions disparaissent des écrans <strong>Catalogue</strong> et <strong>Recherche</strong>. L'interface cesse d'appeler l'adresse correspondante ; le serveur refuse de la servir pour ce compte même si la demande lui parvient autrement. Le modèle ne travaille donc plus pour cet agent, ce qui est le vrai objet du réglage : un simple masquage aurait laissé le calcul se faire à chaque frappe.</P>

          <H3>L'agent conversationnel</H3>
          <P>Le second réglage porte sur la question posée en langage courant. Le panneau <strong>Poser une question au catalogue</strong>, replié sous la barre de recherche de l'écran <strong>Recherche</strong>, reprend la requête en cours comme point de départ. La réponse est composée à partir des seules notices et des seuls articles retrouvés ; ses sources sont affichées avec elle sous forme de liens vers les notices : un agent doit pouvoir vérifier d'où sort ce qu'on lui répond avant de le redire au public. Quand la recherche ne rapporte rien d'exploitable, l'agent conversationnel le dit et oriente, plutôt que de produire une réponse plausible.</P>
          <P>Éteint, le panneau disparaît de l'écran et l'adresse répond un refus explicite, assorti du rappel de l'endroit où le rallumer. Rien ne dépend donc de l'affichage.</P>

          <H3>Ce que le réglage ne touche pas</H3>
          <P>Les préférences du compte ne modifient rien pour les autres agents, rien pour les lecteurs du catalogue public et rien aux réglages de l'établissement. Elles ne touchent pas non plus aux autres fonctions fondées sur des modèles : la recherche visuelle, la reconnaissance de caractères, la recommandation par co-emprunt, l'aide au désherbage et le regroupement par œuvre relèvent des paramètres généraux et de l'activation des modules, parce qu'ils produisent des données partagées et non un affichage personnel.</P>

          <H3>Ce qui se passe pour un compte créé après coup</H3>
          <P>Les deux réglages sont actifs par défaut. Un compte créé après la mise en service voit donc les fonctions que l'établissement a ouvertes ; un compte existant garde le comportement qu'il avait avant l'ajout de cette page. Un administrateur n'a rien à faire au moment de créer un compte, et rien à défaire.</P>

          <H3>Interface applicative</H3>
          <P><Code>GET /api/auth/preferences</Code> renvoie l'état des deux réglages pour le compte connecté. <Code>PUT /api/auth/preferences</Code> les modifie ; les clés absentes du corps restent inchangées, ce qui permet de basculer un seul réglage. Les valeurs sont portées par le compte lui-même, dans les colonnes <Code>pref_ia_suggestions</Code> et <Code>pref_ia_assistant</Code> de la table des utilisateurs.</P>

          <Tip>Le réglage suit le compte et non le poste : un agent qui se connecte depuis la banque de prêt retrouve ses préférences telles qu'il les a laissées sur son bureau.</Tip>
        </>
      ),
    }],
  },
  {
    id: 'exports', title: 'Exports',
    sections: [
      {
        id: 'exports-overview', title: 'Vue d\'ensemble',
        content: (
          <>
            <H2>Exports</H2>
            <P>Le module Exports permet d'extraire des données du SIGB en plusieurs formats. Accessible via <Code>/exports</Code> dans le menu Catalogue.</P>

            <H3>Types de données exportables</H3>
            <Ul>
              <Li><strong>Notices</strong> : titre, auteur, éditeur, ISBN, type de document, zones UNIMARC brutes (200, 210, 215, 225, 300, 606, 700, 701)</Li>
              <Li><strong>Exemplaires</strong> : code-barres, cote, titre, statut, localisation, section, site, date d'acquisition, prix</Li>
              <Li><strong>Usagers</strong> : numéro, nom, prénom, email, téléphone, adresse, type d'abonnement, dates d'inscription/expiration, nombre de prêts en cours</Li>
            </Ul>

            <H3>Sélection des champs</H3>
            <P>Chaque export propose une liste de champs à cocher, dont certains le sont par défaut : le titre, l'auteur puis l'ISBN pour les notices. Les boutons <strong>Tout cocher</strong> et <strong>Tout décocher</strong> ouvrent une sélection rapide.</P>

            <H3>Filtres</H3>
            <P>Des filtres optionnels permettent de restreindre l'export :</P>
            <Ul>
              <Li>Recherche textuelle (sur les champs principaux)</Li>
              <Li>Statut (en cours, valide, disponible, en prêt...)</Li>
              <Li>Site (pour les exemplaires et usagers en mode multi-site)</Li>
              <Li>Panier (exporter uniquement le contenu d'un panier existant)</Li>
            </Ul>

            <H3>Formats</H3>
            <Ul>
              <Li><strong>CSV</strong> : séparateur point-virgule (;), encodage UTF-8 avec BOM pour une ouverture correcte dans Excel. Télécharge un fichier <Code>.csv</Code></Li>
              <Li><strong>PDF</strong> : génère un tableau HTML imprimable dans un nouvel onglet. Utiliser Ctrl+P (ou Cmd+P) pour imprimer ou enregistrer en PDF</Li>
              <Li><strong>UNIMARC ISO 2709</strong> : disponible uniquement pour les notices. Génère un fichier <Code>.mrc</Code> compatible avec tout SIGB (import dans un autre système, archivage, échange inter-bibliothèques)</Li>
            </Ul>

            <H3>Modèles d'export</H3>
            <P>Une sélection de champs, un format et des filtres peuvent être <strong>enregistrés comme modèle</strong> réutilisable (bouton <Badge>Sauvegarder comme modèle</Badge>), puis rechargés en un clic.</P>

            <H3>Exports automatiques programmés</H3>
            <P>Un modèle d'export enregistré peut être <strong>programmé</strong> : il est alors rejoué automatiquement par l'ordonnanceur et <strong>envoyé par courriel en pièce jointe (CSV)</strong> à la fréquence choisie (quotidienne, hebdomadaire le lundi, mensuelle le 1er). Le panneau <Badge>Exports automatiques programmés</Badge> (bas de la page Exports) permet de créer une programmation (modèle, intitulé, courriel, fréquence), de l'<strong>activer/désactiver</strong>, de la <strong>supprimer</strong> et de l'<strong>exécuter immédiatement</strong>. La dernière exécution et l'éventuelle erreur sont affichées. Endpoints : <Code>GET/POST/DELETE /api/exports-programmes</Code>, <Code>PATCH /api/exports-programmes/{'{'}id{'}'}/toggle</Code>, <Code>POST /api/exports-programmes/{'{'}id{'}'}/executer</Code>.</P>
            <Note>Le module s'inscrit dans l'ordonnanceur de tâches du SIGB, qui exécute par ailleurs la levée automatique du statut « nouveauté », l'anonymisation RGPD, le traitement des réservations expirées, le moissonnage OAI, etc.</Note>
          </>
        ),
      },
      {
        id: 'exports-formats', title: 'Exporter en tableur et en XML',
        content: (
          <>
            <H2>Formats d'export tableur et XML</H2>
            <P>Le moteur d'export sert quatre formats tabulaires à partir de la même sélection de colonnes et des mêmes filtres : le CSV, le tableur, le XML et le tableau imprimable. Les deux derniers venus répondent à deux reproches précis faits au CSV, l'un sur la lecture par un service, l'autre sur la reprise par un programme.</P>

            <H3>Chemin d'activation</H3>
            <P>Aucun réglage préalable. Trois chemins mènent aux quatre formats. Depuis <Badge>Catalogue → Exports</Badge>, l'étape <strong>Format d'export</strong> propose CSV, Tableur, XML, PDF et UNIMARC. Depuis les listes d'exemplaires, de comptes de lecteurs et de prêts, la boîte d'export propose les quatre formats tabulaires sur les lignes cochées ou sur le résultat complet de la recherche courante. Depuis <Badge>Évaluation → Statistiques à la demande</Badge>, trois boutons apparaissent sous le formulaire une fois le croisement calculé : CSV, Tableur et XML.</P>

            <H3>Pourquoi le tableur plutôt que le CSV</H3>
            <P>Dans un fichier CSV, tout est du texte. Un tableur qui l'ouvre applique ses propres règles de conversion, se trompe régulièrement sur le séparateur décimal, transforme des cotes en dates et rend des colonnes de nombres sur lesquelles la somme ne fonctionne pas tant qu'on ne les a pas reconverties une par une. Le classeur produit ici écrit les nombres comme des nombres : un montant d'acquisition, un nombre de prêts, un compte d'exemplaires s'additionnent et se trient dès l'ouverture. La ligne de titres est en gras et reprend les libellés affichés dans l'interface, y compris pour les zones UNIMARC ajoutées à la main, qui portent leur numéro plutôt que leur clé technique.</P>
            <P>Le format est produit par le logiciel lui-même, sans bibliothèque tierce : un classeur est une archive contenant quelques documents XML, et un export tabulaire n'a besoin de rien de plus. C'est une dépendance de moins à suivre dans la veille de sécurité.</P>

            <H3>Pourquoi le XML</H3>
            <P>Le XML s'adresse aux programmes plutôt qu'aux personnes : reprise vers un autre système, alimentation d'une chaîne de traitement, rapport monté par un service extérieur. Le document porte une racine, une description des colonnes puis un élément par ligne. Les noms de balises sont dérivés des clés techniques et non des libellés affichés : renommer une colonne dans l'interface ne casse donc pas la chaîne qui lit le fichier. Le libellé, lui, voyage en attribut dans la description des colonnes, pour qu'un fichier reste lisible sans documentation.</P>
            <P>Pour l'export des statistiques, le document porte en outre la mesure, les dimensions et les bornes de période retenues. Un fichier retrouvé six mois plus tard dit ainsi de lui-même sur quoi il a été calculé, ce qu'un CSV de deux colonnes ne permet jamais.</P>

            <H3>Ce que les formats partagent</H3>
            <P>Les quatre formats tabulaires sortent des mêmes lignes : mêmes colonnes cochées, mêmes filtres, même portée. Changer de format ne change ni le contenu ni l'ordre des colonnes, seulement l'enveloppe. Un modèle d'export enregistre le format retenu au même titre que les colonnes et les filtres ; il se recharge tel quel.</P>

            <H3>Les envois automatiques suivent le format du modèle</H3>
            <P>Un export programmé rejoue son modèle et l'envoie en pièce jointe à la fréquence choisie. Il produit désormais le format enregistré dans le modèle : le destinataire d'un envoi hebdomadaire reçoit le classeur s'il a été demandé, et non plus un CSV systématique. Un modèle enregistré en PDF retombe sur le CSV, un tableau imprimable n'ayant pas de sens en pièce jointe.</P>

            <H3>Interface applicative</H3>
            <P>Le champ <Code>format</Code> accepte <Code>csv</Code>, <Code>xlsx</Code>, <Code>xml</Code> et <Code>pdf</Code> sur <Code>POST /api/export/download</Code> et sur <Code>POST /api/export/{'{'}entité{'}'}</Code>. Côté décisionnel, <Code>POST /api/stats/query/xlsx</Code> et <Code>POST /api/stats/query/xml</Code> prennent le même corps de requête que <Code>POST /api/stats/query</Code>.</P>

            <Tip>Pour un envoi à un service qui travaille dans un tableur, préférer le format tableur : il évite l'assistant d'importation et les erreurs de conversion qui vont avec.</Tip>
          </>
        ),
      },
    ],
  },
  {
    id: 'kiosk', title: 'Postes Internet (EPN)',
    sections: [
      {
        id: 'kiosk-overview', title: 'Présentation',
        content: (
          <>
            <H2>QuadriKiosk : postes Internet publics</H2>
            <P>
              QuadriKiosk gère l'espace public numérique d'une bibliothèque : l'inventaire des postes, l'identification
              des lecteurs, la durée des sessions, la réservation, les droits selon l'âge et la catégorie d'abonné,
              l'impression contingentée, le journal légal et le bilan d'utilisation. Le lecteur se connecte avec le compte
              qu'il utilise déjà sur le portail : numéro de carte et mot de passe.
            </P>
            <H3>Activation et accès</H3>
            <Ul>
              <Li>Activez le module dans <Badge>Administration → Paramètres généraux</Badge>, option « Module Postes Internet (EPN) ». Tant qu'il reste coupé, les postes et le portail refusent toute demande.</Li>
              <Li>L'écran d'administration se trouve dans le menu <Badge>Postes Internet → Gestion EPN</Badge>, réservé à l'administrateur général.</Li>
              <Li>Le poste affiche l'écran public <Code>/poste-public</Code>. Le lecteur retrouve ses créneaux, ses crédits et ses ressources dans <Badge>Mon compte → Postes Internet</Badge>.</Li>
            </Ul>
            <H3>Mise en service, dans l'ordre</H3>
            <Ul>
              <Li>Déclarez chaque poste dans l'onglet Postes : son nom, son adresse IP, son site, son profil et son mode d'accès. L'adresse MAC sert au démarrage réseau et n'authentifie rien.</Li>
              <Li>Vérifiez les profils et les droits de chaque catégorie dans l'onglet Droits.</Li>
              <Li>Fixez le créneau courant dans l'onglet Réglages.</Li>
              <Li>Construisez l'image et installez le serveur de démarrage (section « Image de démarrage »).</Li>
              <Li>Enrôlez chaque poste : dans l'onglet Postes, cliquez sur la clé en face du poste, puis saisissez le code affiché sur l'écran du poste.</Li>
            </Ul>
            <H3>Les onglets</H3>
            <Ul>
              <Li><strong>Tableau de bord</strong> : l'état de chaque poste. Un clic sur un poste libre ouvre une session pour un lecteur, un clic sur un poste occupé permet de la prolonger ou de la terminer.</Li>
              <Li><strong>Postes</strong> : ajout, modification, suppression, mise hors service.</Li>
              <Li><strong>Réservations</strong> : les créneaux de tous les lecteurs, par date et par site.</Li>
              <Li><strong>Droits</strong> : les profils et les droits par catégorie d'abonné.</Li>
              <Li><strong>Lecteurs</strong> : la situation d'un lecteur, son profil, son temps restant, ses crédits.</Li>
              <Li><strong>Impression</strong> : les documents déposés et leur état.</Li>
              <Li><strong>Statistiques</strong> : les sessions en cours et le bilan sur une période.</Li>
              <Li><strong>Journal</strong> : la traçabilité légale, filtrable et exportable.</Li>
              <Li><strong>Réglages</strong> : durées, réservation, file d'impression, validité des codes, clé du serveur de filtrage.</Li>
              <Li><strong>Démarrage réseau</strong> : les adresses fixes des postes, prêtes à coller dans dnsmasq ou ISC dhcpd.</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'kiosk-sessions', title: 'Sessions et durées',
        content: (
          <>
            <H2>Sessions et durées</H2>
            <H3>Ouverture par le lecteur</H3>
            <P>
              Le lecteur saisit ou scanne son numéro de carte, puis son mot de passe. Le poste présente alors son secret
              au serveur, et le serveur rend un jeton de session propre à cette session. Le poste présente ce jeton à chaque signal
              de vie et à la fermeture : connaître le numéro d'une session ne permet plus de la clore ni de la surveiller. La base
              ne garde que l'empreinte du jeton.
            </P>
            <H3>Ouverture par un agent</H3>
            <P>
              Dans le tableau de bord, cliquez sur un poste libre, cherchez le lecteur, indiquez la durée. Le tableau de bord affiche
              alors un code à six chiffres, que vous remettez au lecteur. Celui-ci le saisit sur le poste, qui affiche la session. Le code sert
              une seule fois, sur ce poste seulement, pendant cinq minutes (valeur réglable). Après cinq saisies fausses, il tombe. Le bouton
              « Nouveau code », dans la fenêtre de la session, en délivre un autre. Sans code ni mot de passe, le poste ne reçoit aucun droit sur le compte du lecteur.
            </P>
            <H3>Ce qui fixe la durée accordée</H3>
            <P>Le système retient la plus petite des valeurs suivantes :</P>
            <Ul>
              <Li>la durée demandée, sinon le créneau courant, ou la fin du créneau réservé par ce lecteur ;</Li>
              <Li>la durée maximale de son profil et celle de sa catégorie ;</Li>
              <Li>les minutes restantes de ses quotas du jour et de la semaine ;</Li>
              <Li>le temps qui sépare de la réservation suivante d'un autre lecteur sur ce poste.</Li>
            </Ul>
            <P>À moins de cinq minutes de cette réservation, ou sans minute de quota, le poste refuse la session et dit pourquoi.</P>
            <H3>Changer le créneau selon l'affluence</H3>
            <P>
              L'onglet Réglages propose trois boutons : forte affluence (15 minutes), affluence normale (une heure), faible affluence
              (3 heures). Un clic enregistre le créneau, et les sessions suivantes le prennent aussitôt. Le champ « Créneau courant » accepte
              toute autre valeur entre la durée la plus courte et la plus longue, elles aussi réglables. Les sessions déjà ouvertes gardent leur fin.
            </P>
            <H3>Prolonger à la volée</H3>
            <P>
              Dans le tableau de bord, cliquez sur le poste occupé, puis sur + 15, + 30, + 60 minutes, ou saisissez une durée. Le poste affiche
              le nouveau temps à son prochain signal de vie, au plus trente secondes plus tard. Si un autre lecteur a réservé le poste dans
              l'intervalle, l'écran vous en avertit et propose de prolonger malgré tout. La prolongation entre au journal avec le nom de l'agent,
              et elle ne dépend pas du quota. Le temps consommé compte ensuite dans le quota du lecteur.
            </P>
            <H3>Fin de session</H3>
            <Ul>
              <Li>Le lecteur clique sur « Terminer ma session », ou l'agent termine depuis le tableau de bord.</Li>
              <Li>À l'heure de fin, le serveur clôt la session même si le poste est éteint : le poste redevient libre.</Li>
              <Li>Le poste efface ensuite le profil du navigateur, les documents temporaires, le profil de LibreOffice, et démonte la clé USB.</Li>
              <Li>Un poste qui redémarre en pleine session perd son jeton : le titulaire s'identifie de nouveau et reprend son temps, l'ancien jeton cesse de valoir.</Li>
            </Ul>
            <H3>Essais répétés</H3>
            <P>
              Après cinq échecs en quinze minutes sur une même carte (valeur réglable), le poste refuse les essais suivants. Le message d'erreur reste
              le même pour une carte inconnue et pour un mauvais mot de passe. Chaque échec entre au journal avec sa raison.
            </P>
            <Tip>Si l'authentification à deux facteurs des lecteurs est activée sur le portail, le poste ne la demande pas : l'identification se fait devant le poste, dans les murs, sur un poste enrôlé.</Tip>
          </>
        ),
      },
      {
        id: 'kiosk-droits', title: 'Profils et droits',
        content: (
          <>
            <H2>Profils et droits</H2>
            <H3>Le profil d'un lecteur</H3>
            <P>Le système retient, dans cet ordre :</P>
            <Ul>
              <Li>le profil posé sur le lecteur, dans l'onglet Lecteurs ;</Li>
              <Li>le profil dont la tranche d'âge contient son âge, calculé d'après sa date de naissance ;</Li>
              <Li>le profil de sa catégorie d'abonné, s'il n'a pas de date de naissance ;</Li>
              <Li>le profil par défaut de l'onglet Réglages.</Li>
            </Ul>
            <P>
              L'installation propose les profils enfant (jusqu'à 12 ans), adolescent (13 à 17 ans) et adulte, ainsi que deux profils réservés aux postes :
              catalogue seul et sans filtrage. Vous pouvez les modifier et en créer d'autres dans l'onglet Droits.
            </P>
            <H3>Les champs d'un profil</H3>
            <Ul>
              <Li><strong>Code et libellé</strong> : le code reste figé après la création, car postes et lecteurs y renvoient. Le libellé peut changer.</Li>
              <Li><strong>Âge minimal et maximal</strong> : la tranche servie par ce profil. Laissez-les vides pour un profil sans condition d'âge.</Li>
              <Li><strong>Accès aux postes</strong> : décochez pour refuser l'accès à une tranche d'âge ; le lecteur voit le motif du refus.</Li>
              <Li><strong>Durée maximale</strong> : un plafond propre au profil, en minutes.</Li>
              <Li><strong>Sévérité</strong> : sur un poste, le profil le plus sévère du lecteur et du poste s'applique. Un enfant reste filtré sur un poste adulte, un adulte reste filtré sur le poste de l'espace jeunesse.</Li>
              <Li><strong>Catégories bloquées</strong> : les listes que le proxy applique (section « Filtrage »).</Li>
              <Li><strong>Applicable à un lecteur, à un poste</strong> : limite l'emploi du profil.</Li>
              <Li><strong>Poste sans identification</strong> : le poste affiche directement le catalogue, sans session.</Li>
            </Ul>
            <H3>Les droits par catégorie d'abonné</H3>
            <P>Chaque ligne de l'onglet Droits règle une catégorie, puis se valide avec son bouton Enregistrer :</P>
            <Ul>
              <Li><strong>Accès aux postes</strong> : décochez pour fermer les postes à cette catégorie.</Li>
              <Li><strong>Durée maximale</strong> : un plafond par session, vide pour suivre le réglage général.</Li>
              <Li><strong>Minutes par jour et par semaine</strong> : les quotas, comptés du lundi au dimanche.</Li>
              <Li><strong>Profil sans date de naissance</strong> : le profil des lecteurs de cette catégorie dont l'âge n'est pas connu.</Li>
              <Li><strong>Crédits par mois</strong> : la dotation d'impression, vide pour suivre la dotation générale.</Li>
            </Ul>
            <Tip>Un abonnement expiré ou un compte désactivé ferme l'accès, quels que soient le profil et la catégorie.</Tip>
          </>
        ),
      },
      {
        id: 'kiosk-reservation', title: 'Libre accès et réservation',
        content: (
          <>
            <H2>Libre accès et réservation</H2>
            <H3>Le mode de chaque poste</H3>
            <Ul>
              <Li><strong>Libre accès</strong> : le premier lecteur identifié prend le poste. Ce poste ne se réserve pas.</Li>
              <Li><strong>Sur réservation</strong> : seul le lecteur qui a un créneau en cours peut l'ouvrir. Un agent peut l'ouvrir pour un lecteur hors de tout créneau occupé.</Li>
              <Li><strong>Libre accès et réservation</strong> : le poste reste libre entre les créneaux. Une session s'écourte d'elle-même avant le créneau suivant.</Li>
            </Ul>
            <H3>Réserver</H3>
            <Ul>
              <Li><strong>Depuis son compte</strong>, sur ordinateur ou téléphone : <Badge>Mon compte → Postes Internet</Badge>. Le lecteur choisit la bibliothèque, le jour et la durée, puis clique sur une heure. Le système lui attribue le premier poste libre.</Li>
              <Li><strong>Sur place, devant un poste</strong> : le lecteur saisit sa carte et son mot de passe, puis choisit « Réserver un créneau pour plus tard ». Aucune session ne s'ouvre, et le poste reste disponible.</Li>
              <Li><strong>À l'accueil</strong> : un agent crée le créneau dans l'onglet Réservations, et peut désigner un poste.</Li>
            </Ul>
            <P>Le lecteur annule lui-même un créneau depuis son compte. L'agent peut annuler tout créneau dans l'onglet Réservations.</P>
            <H3>Les règles</H3>
            <Ul>
              <Li>Le créneau respecte les durées la plus courte et la plus longue, ainsi que le plafond du profil et de la catégorie du lecteur.</Li>
              <Li>Il tient dans les horaires du site et évite ses fermetures exceptionnelles. Pour un site sans horaires saisis, l'écran propose la plage de 8 h à 20 h.</Li>
              <Li>Le lecteur réserve au plus 14 jours à l'avance et deux créneaux par jour : ces deux valeurs se règlent dans l'onglet Réglages. Les créneaux créés par un agent en sont dispensés.</Li>
              <Li>Deux lecteurs n'obtiennent jamais le même poste au même moment, et un lecteur ne cumule pas deux créneaux qui se chevauchent.</Li>
              <Li>Le lecteur peut s'installer dix minutes avant son créneau. Passé dix minutes de retard, le créneau se libère et compte comme non honoré. Cette marge se règle dans l'onglet Réglages.</Li>
            </Ul>
            <H3>Pendant le créneau</H3>
            <P>
              Le poste affiche « réservé » au tableau de bord. Un autre lecteur reçoit un refus, et un agent aussi. Quand le titulaire s'identifie, la session
              court jusqu'à la fin du créneau, sous réserve de ses quotas, et le créneau passe à l'état « honoré ».
            </P>
            <Tip>Les heures s'entendent dans le fuseau de la bibliothèque, réglable dans l'onglet Réglages, quel que soit le fuseau du serveur.</Tip>
          </>
        ),
      },
      {
        id: 'kiosk-impression', title: 'Impression contingentée',
        content: (
          <>
            <H2>Impression contingentée</H2>
            <H3>Principe</H3>
            <P>
              Chaque lecteur dispose de crédits. Il dépose un document depuis un poste ou depuis son téléphone, une fois connecté à son compte. Il vérifie le coût, puis lance
              l'impression. Le système débite ses crédits et transmet le document à une file CUPS.
            </P>
            <H3>Configuration, dans l'onglet Réglages</H3>
            <Ul>
              <Li><strong>Impression</strong> : ouvre ou ferme le service.</Li>
              <Li><strong>Adresse de la file</strong> : par exemple <Code>ipp://impression.local:631/printers/accueil</Code>. La forme <Code>ipps://</Code> chiffre l'échange.</Li>
              <Li><strong>Interroger la file</strong> : vérifie que l'adresse répond et donne l'état annoncé par CUPS, sans rien imprimer.</Li>
              <Li><strong>Crédits par page</strong> : un coût en noir et un coût en couleur.</Li>
              <Li><strong>Dotation mensuelle</strong> : à la première consultation du mois, le solde remonte à cette valeur s'il lui est inférieur. Les crédits ne se cumulent donc pas d'un mois sur l'autre, sauf au-dessus de la dotation. Une catégorie peut fixer sa propre dotation dans l'onglet Droits.</Li>
              <Li><strong>Taille maximale et conservation</strong> : au-delà du délai, le document non imprimé disparaît.</Li>
            </Ul>
            <H3>Le parcours du lecteur</H3>
            <Ul>
              <Li>Dans <Badge>Mon compte → Postes Internet</Badge> ou sur l'écran du poste, le lecteur choisit un fichier, le nombre de copies, la couleur et le recto verso, puis clique sur « Déposer ».</Li>
              <Li>Le système reconnaît le format, compte les pages et affiche le coût. Rien n'est débité à ce stade.</Li>
              <Li>Le lecteur clique sur « Imprimer » s'il dispose d'assez de crédits, ou retire son document.</Li>
            </Ul>
            <P>
              Le service accepte le PDF, le JPEG et le PNG, et il refuse un PDF protégé par un mot de passe. Depuis LibreOffice, sur le poste, exportez d'abord le
              document en PDF : le service ne compte pas les pages d'un fichier de traitement de texte.
            </P>
            <H3>Si l'impression échoue</H3>
            <Ul>
              <Li>Une file injoignable ou un refus de CUPS rend les crédits sur-le-champ. Le document reste disponible pour une nouvelle tentative.</Li>
              <Li>Après l'envoi, le bouton « Relire l'état » de l'onglet Impression interroge CUPS : un travail imprimé passe à l'état « Imprimé », un travail abandonné rend ses crédits.</Li>
            </Ul>
            <H3>L'administration</H3>
            <Ul>
              <Li>L'onglet <strong>Impression</strong> liste les documents, filtrés par état. L'agent peut lancer ou retirer un document pour le compte d'un lecteur.</Li>
              <Li>L'onglet <strong>Lecteurs</strong> affiche le solde et ses vingt derniers mouvements, et permet d'ajouter ou de retirer des crédits, avec un motif.</Li>
            </Ul>
            <H3>Limites à connaître</H3>
            <Ul>
              <Li>Il faut un serveur CUPS joignable depuis le SIGB, avec une file reliée à l'imprimante. QuadriSIGB ne fournit ni ce serveur ni les pilotes.</Li>
              <Li>« Imprimé » reflète l'état annoncé par CUPS. Un bourrage ou un manque de papier peuvent échapper à ce contrôle selon le modèle d'imprimante.</Li>
              <Li>Le débit porte sur le nombre de pages du document, et le système ne relit aucun compteur de l'imprimante.</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'kiosk-ressources', title: 'Ressources sans réidentification',
        content: (
          <>
            <H2>Ressources numériques sans réidentification</H2>
            <P>
              Une session ouverte sur un poste connecte aussi le lecteur au portail, le temps de sa session. Il consulte son compte sans ressaisir son mot de passe. Les ressources numériques
              enregistrées auprès du serveur CAS du SIGB le reconnaissent de la même façon, sur le poste comme sur son téléphone une fois connecté au portail.
            </P>
            <H3>Mise en place</H3>
            <Ul>
              <Li>Activez le serveur CAS et enregistrez chaque ressource dans <Badge>Administration → SSO ressources num.</Badge> : son nom, l'adresse de service, les attributs transmis.</Li>
              <Li>La ressource doit savoir déléguer sa connexion à un serveur CAS. Le fournisseur règle ce point de son côté : une ressource qui ne connaît pas ce protocole redemandera ses propres identifiants.</Li>
              <Li>La liste apparaît alors dans <Badge>Mon compte → Postes Internet</Badge> et sur l'écran de session.</Li>
            </Ul>
            <P>
              Le jeton du lecteur vit quelques minutes de plus que la session, et le poste le renouvelle à chaque signal de vie. En fin de session, le poste efface le profil du navigateur, jeton compris.
            </P>
          </>
        ),
      },
      {
        id: 'kiosk-stats', title: 'Statistiques et journal',
        content: (
          <>
            <H2>Statistiques et journal</H2>
            <H3>Bilan d'utilisation</H3>
            <P>
              L'onglet Statistiques calcule le bilan sur la période et le site choisis : sessions, lecteurs distincts, temps total, durée moyenne, puis la répartition par heure, par jour, par poste,
              par profil appliqué et par catégorie d'abonné. Il ajoute les réservations honorées, annulées et non honorées, les prolongations et les documents imprimés.
              Le bouton « Exporter en CSV » rend les mêmes répartitions, pour un tableur.
            </P>
            <H3>Journal légal</H3>
            <P>
              Le décret n° 2006-358 du 24 mars 2006 impose de conserver un an les données de connexion. Le journal enregistre l'identité du lecteur, la date et l'heure, la durée, le poste et l'adresse IP,
              ainsi que les échecs d'identification, les expirations et les prolongations avec le nom de l'agent. L'onglet Journal filtre par période, par type et par carte, et il exporte en CSV pour répondre à une réquisition.
            </P>
          </>
        ),
      },
      {
        id: 'kiosk-filtrage', title: 'Filtrage',
        content: (
          <>
            <H2>Filtrage de la navigation</H2>
            <P>
              Un proxy Squid, installé sur le réseau des postes, filtre la navigation. Pour chaque destination, il interroge l'assistant <Code>kiosk-acl-profil</Code>, qui lit le profil appliqué à chaque poste auprès du SIGB :
              celui du poste hors session, le plus strict du poste et du lecteur pendant une session. Le filtre porte sur le nom de domaine, y compris en HTTPS, sans déchiffrer les échanges.
            </P>
            <H3>Installation sur le serveur du proxy</H3>
            <Ul>
              <Li>Installez <Code>squid</Code> et copiez <Code>kiosk/proxy/kiosk-acl-profil</Code> dans <Code>/usr/local/bin</Code>.</Li>
              <Li>Créez <Code>/etc/quadrikiosk/kiosk.conf</Code>, avec les lignes <Code>KIOSK_SERVER=</Code> et <Code>KIOSK_CLE_FILTRAGE=</Code>, lisible par l'utilisateur de Squid. La clé se génère dans l'onglet Réglages, bloc « Clé du serveur de filtrage ».</Li>
              <Li>Adaptez <Code>kiosk/proxy/squid.modele</Code> à votre sous-réseau et installez-le comme <Code>/etc/squid/squid.conf</Code>.</Li>
              <Li>Lancez <Code>kiosk/proxy/maj-listes.sh</Code> avec les catégories de vos profils, puis programmez-le chaque semaine. Il télécharge les listes publiées par l'université Toulouse Capitole.</Li>
              <Li>Construisez l'image avec l'option <Code>--proxy adresse:3128</Code> : la politique du navigateur impose ce proxy.</Li>
            </Ul>
            <H3>Comportements</H3>
            <Ul>
              <Li>Un poste non déclaré n'obtient aucun accès par le proxy.</Li>
              <Li>Un poste « catalogue seul » n'atteint que le serveur du SIGB.</Li>
              <Li>Si le SIGB ne répond plus, la dernière configuration lue continue de s'appliquer.</Li>
              <Li>Une catégorie dont la liste manque ne bloque rien : l'assistant le signale dans le journal de Squid.</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'kiosk-windows', title: 'Postes sous Windows',
        content: (
          <>
            <H2>Installer le poste public sur un Windows existant</H2>
            <P>Le gestionnaire d'EPN s'installe aussi sur les postes Windows déjà en place, sans réinstaller le système ni démarrer par le réseau. Le poste garde son Windows et les comptes du personnel ; un compte local réservé au public ouvre sa session tout seul et affiche l'écran du poste public dans Microsoft Edge en mode kiosque. Le gestionnaire pilote alors la session du lecteur exactement comme sur l'image Linux : identification, minutage, prolongation, fin de session.</P>
            <H3>Installation</H3>
            <Ol>
              <Li>Copiez le dossier <Code>kiosk/windows</Code> sur le poste.</Li>
              <Li>Dans PowerShell ouvert en administrateur : <Code>powershell -ExecutionPolicy Bypass -File .\installer-poste.ps1 -Serveur https://adresse-du-sigb</Code>. Options : <Code>-Compte</Code>, <Code>-LibreOffice</Code>, <Code>-Edge</Code>, <Code>-ProfilNeuf $false</Code> pour garder le profil du public d'un démarrage à l'autre.</Li>
              <Li>Redémarrez. La session du public s'ouvre, se ferme une fois pour poser ses verrous, puis se rouvre sur l'écran du poste.</Li>
              <Li>Créez un code d'enrôlement dans l'onglet Postes et saisissez-le sur le poste. Le service local l'échange lui-même contre le secret, une seule fois ; une installation refaite efface l'ancien secret et demande un nouvel enrôlement.</Li>
            </Ol>
            <H3>Ce que l'installation pose</H3>
            <Ul>
              <Li>Un compte local standard, <Code>PostePublic</Code> par défaut, au mot de passe aléatoire, ouvert automatiquement au démarrage, sans écran de verrouillage.</Li>
              <Li>Pour ce seul compte, l'Explorateur remplacé par l'écran du poste : ni barre des tâches, ni menu Démarrer, ni explorateur de fichiers. En édition Entreprise ou Éducation, le lanceur de shell de Windows porte ce réglage hors de la portée du public ; en édition Professionnelle, le système le pose dans une clé que le public lit sans pouvoir la modifier. Après chaque fin de session, l'écran revient sur un profil Edge vierge, et chaque démarrage sur un profil Windows neuf.</Li>
              <Li>Le service local <Code>127.0.0.1:9876</Code>, équivalent de celui de l'image Linux. Il tourne sous le compte système, garde le secret du poste dans un dossier fermé au public et relaie lui-même au SIGB les demandes de l'écran du poste : le secret ne sort jamais du service. Il ne répond qu'à l'adresse du SIGB. À sa demande, des tâches propres à la session du public ouvrent le traitement de texte, le tableur, la présentation et une fenêtre de navigation, et effacent la trace du lecteur en fin de session (applications fermées, clés USB éjectées, Documents, Bureau, Images, Téléchargements et fichiers temporaires vidés).</Li>
              <Li>Les programmes et les réglages du poste, lisibles par le public, modifiables par les seuls administrateurs.</Li>
              <Li>Les verrous de session, posés par le système à chaque ouverture et fermés en écriture au public : gestionnaire des tâches, invite de commandes, éditeur du registre, boîte Exécuter, panneau de configuration, verrouillage, changement de mot de passe et écran de veille retirés.</Li>
              <Li>Les stratégies de LibreOffice : macros désactivées, réglage figé.</Li>
              <Li>Les stratégies d'Edge : outils de développement, mots de passe enregistrés, synchronisation, profils, extensions et navigation privée retirés ; adresses <Code>file://</Code> et <Code>edge://</Code> bloquées.</Li>
            </Ul>
            <H3>Administrer et retirer</H3>
            <P>Un agent reprend la main en ouvrant une session administrateur, Maj enfoncée pendant l'ouverture automatique ou à distance. Après la révocation d'un poste dans l'onglet Postes, un administrateur du poste lance <Code>reinscrire-poste.ps1</Code>, qui efface le secret, puis saisit un nouveau code d'enrôlement. Le script <Code>C:\Program Files\QuadriKiosque\desinstaller-poste.ps1</Code> retire l'installation ; avec <Code>-SupprimerCompte</Code>, il supprime aussi le compte du public.</P>
            <H3>Différences avec l'image Linux</H3>
            <Ul>
              <Li>Le poste garde son système et ses mises à jour, que l'établissement continue de gérer.</Li>
              <Li>La navigation sur Internet s'ouvre dans un profil Edge à part : le compte du lecteur ouvert au portail ne la suit pas.</Li>
              <Li>Ctrl+Alt+Suppr reste actif, avec des options réduites ; seul le filtre de clavier de l'édition Entreprise le retire tout à fait.</Li>
            </Ul>
            <P>Pour interdire tout exécutable apporté par le lecteur, une liste d'applications autorisées complète les verrous : AppLocker ou Windows Defender Application Control, réglés pour le compte du public ; le guide <Code>kiosk/windows/README.md</Code> en donne les règles.</P>
            <Note>L'épreuve <Code>kiosk/windows/epreuves/epreuve-service.ps1</Code> vérifie la syntaxe des scripts, les droits que l'installation accorde, et joue le service local sous PowerShell 7. L'installation n'a encore jamais été jouée sur un vrai Windows : elle doit l'être sur un poste de test avant la mise en service.</Note>
          </>
        ),
      },
      {
        id: 'kiosk-technique', title: 'Image de démarrage',
        content: (
          <>
            <H2>Image de démarrage réseau</H2>
            <P>
              Les postes démarrent par le réseau et chargent un système Debian en lecture seule : il fonctionne en mémoire vive et n'écrit rien sur le disque du poste. Les scripts se trouvent dans le dossier <Code>kiosk/</Code> du dépôt.
            </P>
            <Note>
              Ces scripts ont été réécrits d'après cette documentation : le script d'origine est perdu. Leur syntaxe et les services Python ont passé une épreuve automatique, mais l'image n'a encore démarré ni en machine virtuelle ni sur un poste réel. Jouez
              <Code> kiosk/test-vm.sh</Code> puis un essai sur un poste avant toute mise en production.
            </Note>
            <H3>Prérequis du serveur de démarrage</H3>
            <Ul>
              <Li>Une machine Debian ou Ubuntu sur le réseau des postes, Docker, cinq gigaoctets libres pendant la construction.</Li>
              <Li>Un sous-réseau dédié aux postes : dnsmasq y distribue les adresses et entrerait en conflit avec un autre serveur DHCP.</Li>
            </Ul>
            <H3>Prérequis des postes</H3>
            <Ul>
              <Li>Démarrage réseau activé dans le BIOS ou l'UEFI, processeur x86_64 à deux cœurs, 4 Go de mémoire vive.</Li>
              <Li>Liaison filaire de préférence. Le disque dur n'est pas nécessaire.</Li>
              <Li>En UEFI, le démarrage sécurisé (Secure Boot) doit être désactivé.</Li>
            </Ul>
            <H3>Installation</H3>
            <P>Exécutez sur le serveur de démarrage, en administrateur :</P>
            <Ul>
              <Li><Code>kiosk/pxe/installer-serveur-pxe.sh --interface enp2s0 --ip 192.168.50.1 --plage 192.168.50.100,192.168.50.200</Code> installe dnsmasq (DHCP et TFTP) et nginx (système des postes), dans <Code>/srv/quadrikiosk</Code>.</Li>
              <Li><Code>kiosk/image/build-image.sh --serveur https://sigb.exemple.fr --sortie /srv/quadrikiosk</Code> produit <Code>www/filesystem.squashfs</Code>, <Code>tftpboot/vmlinuz</Code> et <Code>tftpboot/initramfs.img</Code>. L'option <Code>--debian</Code> permet de choisir la version de Debian.</Li>
              <Li>Copiez le contenu de l'onglet Démarrage réseau dans <Code>/etc/dnsmasq.d/quadrikiosk-postes.conf</Code> et relancez dnsmasq.</Li>
              <Li>Le poste doit joindre le SIGB en HTTPS, ou le poste ne pourra pas ouvrir de session.</Li>
              <Li>Sur chaque poste, créez une petite partition étiquetée <Code>QKPOSTE</Code> : <Code>mkfs.ext4 -L QKPOSTE /dev/sdXn</Code>. Elle garde le secret du poste d'un démarrage à l'autre. Sans elle, le poste garde son secret en mémoire et s'enrôle à chaque démarrage.</Li>
              <Li>Enrôlez chaque poste depuis l'onglet Postes. Le poste qui n'a pas de secret affiche de lui-même l'écran d'enrôlement.</Li>
            </Ul>
            <H3>Contenu de l'image</H3>
            <Ul>
              <Li>Debian, connexion automatique d'un utilisateur sans droits d'administration, bureau Openbox avec une barre des tâches.</Li>
              <Li>Chromium, qui ouvre <Code>/poste-public</Code>. Une politique interdit les outils de développement, l'accès aux fichiers locaux et les extensions.</Li>
              <Li>LibreOffice Writer, Calc et Impress en français.</Li>
              <Li>Montage des clés USB par udisks2.</Li>
              <Li><Code>kiosk-launcher</Code> : un service local, sur <Code>127.0.0.1:9876</Code>, qui garde le secret du poste pour l'écran de session, lance les applications et efface les traces. Il ne répond qu'à l'origine du SIGB : une page visitée par le lecteur ne peut pas lire le secret.</Li>
            </Ul>
            <H3>Mise à jour</H3>
            <P>
              L'écran du poste vient du SIGB : il suit donc les versions du produit sans nouvelle image. Pour changer un logiciel de l'image, reconstruisez l'image, puis redémarrez les postes : ils gardent leur secret sur leur partition.
            </P>
            <H3>Sécurité</H3>
            <Ul>
              <Li>L'image ne porte aucun secret : le serveur de démarrage la sert sans contrôle sur le sous-réseau des postes. Chaque poste reçoit le sien à son enrôlement, et la base n'en garde que l'empreinte.</Li>
              <Li>Le secret d'un poste ne désigne que ce poste. Il permet de lire son état et de lui présenter une carte et un mot de passe, ou un code. Il ne donne aucun droit sur le compte d'un lecteur et ne permet pas de parler au nom d'un autre poste.</Li>
              <Li>Un utilisateur habile du poste peut lire ce secret : le logiciel de bureautique et le service local tournent sous le même compte. Si vous soupçonnez une fuite ou le vol d'un poste, cliquez sur le cadenas dans l'onglet Postes : le secret cesse aussitôt de valoir, et la session en cours se ferme. Le poste affiche alors l'écran d'enrôlement à sa prochaine demande.</Li>
            </Ul>
            <H3>Poste sans image</H3>
            <P>
              Un ordinateur ordinaire peut ouvrir <Code>/poste-public</Code> : l'écran demande alors un code d'enrôlement, et le navigateur garde le secret reçu. Les lecteurs y disposent de la session, de la réservation, de l'impression et des ressources, sans le lancement de LibreOffice ni l'effacement du poste.
            </P>
            <H3>Dépannage</H3>
            <Ul>
              <Li><strong>Le poste ne démarre pas sur le réseau</strong> : vérifiez l'ordre de démarrage du BIOS, puis l'état de dnsmasq.</Li>
              <Li><strong>« Secret du poste refusé »</strong> : le secret a été révoqué, ou un autre écran a repris l'enrôlement de ce poste. Enrôlez-le de nouveau.</Li>
              <Li><strong>Le poste demande un code à chaque démarrage</strong> : la partition <Code>QKPOSTE</Code> manque, ou le poste ne la voit pas.</Li>
              <Li><strong>Écran noir après le démarrage</strong> : ajoutez <Code>nomodeset</Code> à la ligne <Code>APPEND</Code> du fichier <Code>pxelinux.cfg/default</Code>.</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'kiosk-api', title: 'Référence technique',
        content: (
          <>
            <H2>Référence technique</H2>
            <H3>Trois portes</H3>
            <Ul>
              <Li><strong>Administration</strong>, sous <Code>/api/kiosk</Code> : <Code>postes</Code>, <Code>sessions</Code>, <Code>sessions/id/prolonger</Code>, <Code>reservations</Code>, <Code>profils</Code>, <Code>categories</Code>, <Code>lecteurs/id</Code>, <Code>lecteurs/id/profil</Code>, <Code>lecteurs/id/credits</Code>, <Code>impression/travaux</Code>, <Code>impression/tester</Code>, <Code>stats</Code>, <Code>stats/usage</Code>, <Code>stats/usage.csv</Code>, <Code>logs</Code>, <Code>reglages</Code>, <Code>cle-filtrage</Code>, <Code>postes/id/enrolement</Code>, <Code>postes/id/secret</Code>, <Code>sessions/id/code</Code>, <Code>pxe-config</Code>. Le rôle d'administrateur général est exigé.</Li>
              <Li><strong>Poste</strong>, avec l'en-tête <Code>X-Kiosk-Cle</Code>, qui porte le secret du poste : <Code>GET poste/etat</Code>, <Code>POST poste/ouvrir</Code>, <Code>POST poste/code</Code>, <Code>POST poste/identifier</Code>. Sans en-tête, contre un code d'enrôlement : <Code>POST poste/enroler</Code>. Le proxy présente <Code>X-Kiosk-Filtrage</Code> à <Code>GET postes-config</Code>. Avec l'en-tête <Code>X-Kiosk-Session</Code> : <Code>POST heartbeat</Code>, <Code>POST sessions/id/terminer</Code>.</Li>
              <Li><strong>Lecteur</strong>, sous <Code>/api/public/kiosk</Code>, avec le jeton du portail : <Code>etat</Code>, <Code>disponibilites</Code>, <Code>reservations</Code>, <Code>impression</Code>, <Code>impression/id/lancer</Code>.</Li>
            </Ul>
            <H3>Modèle de données</H3>
            <Ul>
              <Li><Code>kiosk_profils</Code> : le référentiel des profils.</Li>
              <Li><Code>kiosk_usager_reglages</Code> : le profil posé sur un lecteur et son solde de crédits.</Li>
              <Li><Code>kiosk_credits_mouvements</Code> : chaque mouvement de crédits.</Li>
              <Li><Code>kiosk_impressions</Code> : les documents déposés. Le contenu réside en base, jamais dans un dossier public, et disparaît après l'impression ou le délai de conservation.</Li>
              <Li><Code>kiosk_sessions</Code> reçoit l'empreinte du jeton, le profil appliqué et les minutes prolongées. <Code>kiosk_postes</Code> reçoit le mode d'accès. <Code>types_abonnement</Code> reçoit les droits par catégorie.</Li>
            </Ul>
            <H3>Reprise des données</H3>
            <P>
              La migration ajoute ce qui manque au démarrage de l'API, sans rien retirer. La colonne du profil d'un poste passe du type énuméré au texte et garde ses valeurs. Les postes existants prennent le mode « Libre accès et réservation ». L'ancienne route anonyme <Code>/api/kiosk/auth</Code> disparaît.
            </P>
            <H3>Connecteur Webkiosk</H3>
            <P>Une bibliothèque déjà équipée du logiciel Webkiosk peut garder sa gestion de postes et utiliser le connecteur décrit dans la section d'administration correspondante. QuadriKiosk n'en dépend pas.</P>
          </>
        ),
      },
    ],
  },
  {
    id: 'portail-documentaire', title: 'Portail documentaire',
    sections: [
      {
        id: 'portail-articles', title: 'Articles et circuit de validation',
        content: (
          <>
            <H2>Articles et circuit de validation</H2>
            <P>Un article réunit un titre, un chapeau, une image à la une et un contenu mis en forme. Il paraît sur la page publique <Code>/actualites</Code> et peut se rattacher à une page, à une bibliothèque, à une catégorie et à un centre d'intérêt.</P>
            <P><strong>Accès :</strong> Site public &gt; Articles (<Code>/admin/portail/articles</Code>). Le droit « Rédaction des articles » permet d'écrire et de soumettre, le droit « Validation des articles » permet de valider, de refuser et de publier. L'administrateur attribue ces deux droits dans Administration &gt; Utilisateurs ou Habilitations.</P>
            <H3>Fiche d'un article</H3>
            <Ul>
              <Li><strong>Titre</strong> : obligatoire ; il forme aussi l'adresse de la page.</Li>
              <Li><strong>Image à la une</strong> : un fichier déposé, accompagné d'une description que lisent les lecteurs d'écran. Sans cette description, l'enregistrement est refusé.</Li>
              <Li><strong>Contenu</strong> : gras, italique, souligné, couleur, alignement et justification, tableaux, images, vidéos, documents joints et code HTML.</Li>
              <Li><strong>Publier à partir du</strong> et <strong>Retirer le</strong> : date et heure, à la minute près, à l'heure du fuseau réglé pour le réseau.</Li>
            </Ul>
            <H3>Circuit</H3>
            <Ul>
              <Li>Le rédacteur enregistre un brouillon, puis le soumet. L'article passe à l'état « À valider » et lui-même ne peut plus le corriger.</Li>
              <Li>Une personne habilitée valide ou refuse ; un refus demande un motif, que le journal de l'article conserve.</Li>
              <Li>L'article paraît dès que le nombre de validations requis est atteint, ou à la date prévue. Il reste « Planifié » jusque-là.</Li>
              <Li>L'auteur ne peut pas valider son propre article, sauf réglage contraire.</Li>
            </Ul>
            <P>La liste se filtre par statut, catégorie, page, bibliothèque et titre.</P>
            <Tip>Dans Site public &gt; Réglages du portail, on peut couper la validation, fixer le nombre de validations requises ou masquer les articles du portail.</Tip>
          </>
        ),
      },
      {
        id: 'portail-documents', title: 'Documents hébergés',
        content: (
          <>
            <H2>Documents hébergés</H2>
            <P>Le bouton « trombone » de l'éditeur dépose un document et insère son lien dans le texte.</P>
            <P>Le portail n'accepte que les formats pdf, doc, docx, odt, xls, xlsx, ods, ppt, pptx, odp, txt, csv, jpg, jpeg, png, webp, gif, mp3, mp4 et zip. Le réglage « Formats acceptés » peut restreindre cette liste, jamais l'étendre : un format qui s'exécute dans le navigateur reste refusé, quel que soit le réglage.</P>
            <P>Les images, les sons et les vidéos s'affichent dans la page. Les autres documents se téléchargent. Une taille maximale par fichier et un volume total se règlent dans Réglages du portail, rubrique Documents hébergés.</P>
          </>
        ),
      },
      {
        id: 'portail-agenda', title: 'Agenda, inscriptions et APIDAE',
        content: (
          <>
            <H2>Agenda, inscriptions et APIDAE</H2>
            <P>L'écran Site public &gt; Agenda (<Code>/admin/portail/agenda</Code>, droit « Action culturelle ») alimente la page publique <Code>/agenda</Code>. Un événement y paraît lorsqu'il est au statut « Publié » et marqué « Publier sur le portail ».</P>
            <H3>Côté lecteur</H3>
            <Ul>
              <Li>L'agenda se filtre par date, type, public, bibliothèque, lieu et durée. L'onglet Critères de l'écran d'administration règle ces listes.</Li>
              <Li>La fiche <Code>/agenda/:id</Code> présente le visuel, le partage sur les réseaux, l'ajout à l'agenda personnel au format iCalendar, l'inscription et les commentaires.</Li>
              <Li>Les commentaires demandent une connexion et paraissent après modération, dans l'onglet Commentaires.</Li>
            </Ul>
            <H3>Inscription</H3>
            <P>Chaque événement peut fixer une date d'ouverture et une date de clôture, indépendantes de sa date de déroulement, ainsi que ses champs obligatoires. Sans choix propre, le réglage général s'applique.</P>
            <Ul>
              <Li><strong>Lecteur connecté, ou numéro de carte avec son code</strong> : l'inscription se rattache au compte et reprend ses coordonnées.</Li>
              <Li><strong>Numéro de carte seul</strong> : la valeur reste déclarée. Aucune donnée du compte n'est lue ni renvoyée. La bibliothèque la contrôle avec le bouton « Vérifier » de la liste des inscrits.</Li>
              <Li><strong>Adresse de courriel</strong> : l'inscription se fait sans compte.</Li>
            </Ul>
            <P>Lorsque la jauge est atteinte, la demande rejoint la liste d'attente.</P>
            <H3>Connecteur APIDAE</H3>
            <P>L'adresse, le projet, la sélection, la clé d'accès et le jeton d'écriture se règlent dans Réglages du portail, onglet Raccordements. L'onglet APIDAE de l'agenda permet ensuite de vérifier le raccordement, d'importer les manifestations, de déposer l'agenda ou d'en télécharger le fichier. Le connecteur exige le compte APIDAE de la collectivité et des adresses en https.</P>
          </>
        ),
      },
      {
        id: 'portail-reseau', title: 'Carte et pages des bibliothèques',
        content: (
          <>
            <H2>Carte et pages des bibliothèques</H2>
            <P>La carte de l'accueil et de la page <Code>/bibliotheque</Code> place les sites qui portent des coordonnées (Administration &gt; Sites). Au survol, une bulle donne l'adresse, le statut à l'instant et le lien vers la page de la bibliothèque, sans changer de page. Au clavier, la touche Entrée ouvre la même bulle.</P>
            <P>Le statut ouvert ou fermé se calcule côté serveur d'après les horaires, les fermetures exceptionnelles et le fuseau réglé. Un site sans horaires affiche « Horaires non renseignés ».</P>
            <P><strong>Réglages du portail, onglet Bibliothèques :</strong> adresse de la page, image, présentation et services proposés. La liste des services se règle dans l'onglet Listes et gabarits et nourrit le filtre de la carte, qui garde les bibliothèques proposant tous les services cochés.</P>
            <P>La page <Code>/bibliotheques/:adresse</Code> réunit horaires, services, actualités, coups de cœur et rendez-vous du site. Un agent habilité y compose des blocs en mode édition, comme sur toute page du portail, et le plan du site la référence.</P>
          </>
        ),
      },
      {
        id: 'portail-recherche', title: 'Recherche et notice',
        content: (
          <>
            <H2>Recherche et notice</H2>
            <Ul>
              <Li><strong>Recherche phonétique</strong> : lorsque les résultats sont rares, le portail ajoute les titres qui se prononcent comme la saisie et le signale au lecteur. Le réglage peut la couper ou fixer son seuil.</Li>
              <Li><strong>Filtres</strong> : disponibles, nouveautés, coups de cœur, ressources numériques, s'ajoutant aux facettes définies dans Administration &gt; Facettes. La durée d'une nouveauté se règle en mois.</Li>
              <Li><strong>Rebonds</strong> : dans Site public &gt; Affichage notices, chaque champ peut devenir cliquable et relancer une recherche sur sa valeur.</Li>
              <Li><strong>Documents similaires</strong> : même auteur, même thème, version numérique, et associations manuelles posées dans l'onglet « Mise en valeur » de la notice, avec les coups de cœur.</Li>
              <Li><strong>Liens vers des sites tiers</strong> : la liste « Liens vers des sites tiers » compose, à partir du titre, de l'auteur ou de l'ISBN, un lien vers un site d'avis ou une fiche de film. Aucun appel ne part du portail et aucune clé d'API n'est requise.</Li>
              <Li><strong>Réservation</strong> : sur le titre ou, si le réglage l'ouvre, sur un exemplaire, avec le choix de la bibliothèque de retrait.</Li>
              <Li><strong>Suggestions d'achat</strong> : le lecteur peut joindre un lien externe, que l'agent retrouve dans Acquisitions &gt; Suggestions. Un réglage coupe la fonction.</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'portail-compte', title: 'Compte lecteur et lettres',
        content: (
          <>
            <H2>Compte lecteur et lettres d'information</H2>
            <Ul>
              <Li><strong>Prolongation groupée</strong> : le bouton « Tout prolonger, famille comprise » applique à chaque prêt les règles de circulation et donne le résultat ligne par ligne, avec le motif de chaque refus.</Li>
              <Li><strong>Historique</strong> : prêts rendus, dans la limite de la durée de conservation ou du consentement du lecteur.</Li>
              <Li><strong>Export</strong> : la liste des prêts se télécharge en PDF ou part par courriel à l'adresse du compte.</Li>
              <Li><strong>Alertes de l'accueil</strong> : fin d'adhésion, réservations disponibles, retards et échéances. Le délai d'annonce se règle en jours.</Li>
              <Li><strong>Centres d'intérêt</strong> : le lecteur coche ceux de la liste réglée par la bibliothèque ; ils orientent les contenus de son compte et ses lettres.</Li>
              <Li><strong>Lettres d'information</strong> : l'onglet du même nom prépare une lettre pour tous les abonnés ou pour un centre d'intérêt, puis l'envoie sur confirmation.</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'portail-numerique', title: 'Ressources numériques',
        content: (
          <>
            <H2>Connecteurs de ressources numériques</H2>
            <P>Un connecteur interroge une plateforme lors de chaque recherche du catalogue et présente ses résultats à part, avec son logo. Il se déclare dans Réglages du portail, onglet Raccordements, et demande l'adresse et le compte fournis par la plateforme.</P>
            <Ul>
              <Li><strong>Protocole</strong> : OPDS, SRU ou JSON, ce dernier avec une correspondance des champs.</Li>
              <Li><strong>Adresse de recherche</strong> : en https, avec la variable <Code>{'{q}'}</Code> et les variables facultatives <Code>{'{max}'}</Code> et <Code>{'{cle}'}</Code>. Le serveur refuse les adresses privées ou locales, plafonne la taille du flux et le délai de réponse.</Li>
              <Li><strong>Accès du lecteur</strong> : sans identification, par le serveur CAS du portail, par numéro de carte transmis ou par adresse signée à durée courte. Avec une session de lecteur, la ressource s'ouvre sans seconde identification lorsque la plateforme accepte ce mode.</Li>
              <Li><strong>État à déclarer</strong> : déployé, inclus ou en développement.</Li>
            </Ul>
            <Tip>Le bouton « Essayer » interroge le connecteur et rend ce qu'il répond. Un fournisseur muet n'empêche pas les autres de répondre.</Tip>
          </>
        ),
      },
      {
        id: 'portail-accessibilite', title: 'Accessibilité et version allégée',
        content: (
          <>
            <H3>Contrôle de l'accessibilité</H3>
            <P>Le script <Code>scripts/audit_accessibilite.py</Code> parcourt un échantillon de pages dans un navigateur sans interface, y injecte le moteur axe-core et relève les défauts des niveaux A et AA détectables automatiquement. Le 18 novembre 2026, le contrôle a porté sur dix-sept pages du portail, en largeur de bureau et de téléphone, et sur le compte du lecteur connecté : aucun défaut ne subsiste. Le contrôle manuel des critères clés a suivi : parcours au clavier depuis le lien d'évitement, indicateur de focus visible à chaque arrêt, titre propre à chaque page, redistribution sans défilement horizontal à 320 pixels de large.</P>
            <P>Corrections apportées à cette occasion : titre de page propre à chaque écran du portail, titre du document sur sa fiche ; bouton des filtres nommé et relié à son panneau ; boutons « Effacer la recherche » et « Afficher le mot de passe » agrandis à 32 pixels et contrastés ; plus de focus automatique sur la recherche de l'accueil, qui faisait sauter au clavier le lien d'évitement et la navigation ; recherche avancée sans débordement sur un petit écran.</P>
            <P>Un contrôle automatique ne couvre qu'une partie du RGAA. L'audit complet de conformité, sur l'échantillon que fixe le référentiel, revient à un auditeur indépendant ; la déclaration d'accessibilité se met à jour à la page des réglages du portail.</P>
            <H2>Accessibilité et version allégée</H2>
            <P>Le bandeau de toutes les pages publiques donne accès à deux modes, que l'administrateur peut couper dans Réglages du portail.</P>
            <Ul>
              <Li><strong>Affichage adapté</strong> : contraste renforcé, grands caractères, texte plus espacé et suppression des animations. Le navigateur du lecteur garde son choix d'une page à l'autre.</Li>
              <Li><strong>Version allégée</strong> : <Code>/api/public/allege</Code> sert le catalogue, les notices, l'agenda et les bibliothèques en pages sans script ni image, pour les connexions à bas débit.</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'portail-charte', title: 'Charte, gabarits et habillages',
        content: (
          <>
            <H2>Charte, gabarits et habillages</H2>
            <Ul>
              <Li><strong>Site public &gt; Personnalisation</strong> : couleurs principale et d'accent, bannière, logo, police de la charte déposée en fichier, position du logo, ordre des sections de l'accueil et feuille de style propre. La feuille de style refuse les balises, <Code>@import</Code> et les scripts.</Li>
              <Li><strong>Gabarits</strong> : largeur et sommaire d'une page ; chaque page choisit le sien dans Pages, et la liste se règle dans Réglages du portail.</Li>
              <Li><strong>Habillages événementiels</strong> : pendant leur période, couleurs, bannière et logo remplacent ceux de la charte, puis la charte revient d'elle-même.</Li>
              <Li><strong>Terminaux</strong> : chaque bloc peut se masquer sur téléphone, tablette ou ordinateur.</Li>
              <Li><strong>Données en format bureautique</strong> : l'agenda, les nouveautés, les bibliothèques et les articles se récupèrent en CSV ou en classeur par <Code>/api/public/widgets/:nom/export</Code>. Un widget intégré depuis un site tiers reste un cadre dont le portail ne détient pas les données.</Li>
            </Ul>
          </>
        ),
      },
    ],
  },
  {
    id: 'mobilite', title: 'Mobilité & bornes',
    sections: [{
      id: 'pwa-func', title: 'Application mobile (PWA)',
      content: (
        <>
          <H2>Application mobile (PWA)</H2>
          <P>{"Le catalogue public de QuadriSIGB est conçu comme une Progressive Web App (PWA) : il s'installe en un clic depuis le navigateur sur n'importe quel smartphone (Android et iPhone) sans passer par les stores d'applications."}</P>
          <P>{"Fonctionnalités disponibles sur mobile : recherche au catalogue, fiche de notice, réservation, Mon compte (prêts en cours, historique, listes), notifications réglées par le lecteur, barre des modules de son choix."}</P>
          <P>{"Sans connexion, seul l'agenda reste consultable : les pages et les événements déjà ouverts sur l'appareil demeurent lisibles pendant quatorze jours. Le catalogue, le compte et l'inscription à un événement demandent le réseau, et un bandeau l'indique au lecteur."}</P>
          <P>{"Notifications : le lecteur les active dans Mon compte > Mes notifications, appareil par appareil, et choisit type d'alerte par type d'alerte le courriel, le SMS ou la notification. L'administrateur renseigne au préalable, dans Site public > Réglages du portail, l'adresse de contact et la liste des services de notification admis : sans cette liste, aucun appareil ne peut s'abonner."}</P>
          <P>{"La page /application du site public permet aux usagers d'installer l'application. Elle affiche un bouton d'installation (Android), des instructions pas-à-pas (iOS), et un QR code pour scanner depuis un ordinateur."}</P>
          <Tip>{"Sur iPhone, les notifications demandent iOS 16.4 ou plus et l'installation de l'application sur l'écran d'accueil. Aucun compte Apple Developer (99 $/an) ni processus de validation App Store n'est nécessaire : les mises à jour sont instantanées."}</Tip>
        </>
      ),
    },
    {
      id: 'scan-camera-func', title: 'Scan caméra',
      content: (
        <>
          <H2>Scan code-barres par caméra</H2>
          <P>{"L'interface de circulation intègre un scanner de code-barres par caméra (icône caméra à droite des champs de saisie). Compatible Code 128 et Code 39 (standards bibliothèque)."}</P>
          <P>{"Disponible sur trois champs : recherche usager (carte de lecteur), code-barres exemplaire (prêt), code-barres exemplaire (retour)."}</P>
          <P>{"Le workflow est optimisé pour le zéro-clic :"}</P>
          <Ul>
            <Li><strong>Retour</strong> : scan = retour enregistré immédiatement (date du jour)</Li>
            <Li><strong>Prêt</strong> : identifier l'usager (scan carte ou recherche), puis chaque scan de document enregistre le prêt automatiquement</Li>
          </Ul>
          <Tip>{"Ce mode permet d'utiliser une simple tablette ou un smartphone comme poste de prêt/retour mobile : idéal pour le bibliobus, les animations hors-les-murs, ou en renfort aux heures de pointe."}</Tip>
        </>
      ),
    },
    {
      id: 'borne-func', title: 'Borne libre-service',
      content: (
        <>
          <H2>Borne libre-service</H2>
          <P>{"L'interface /borne transforme n'importe quel PC en automate de prêt/retour en libre-service. Interface fullscreen, gros boutons tactiles, conçue pour un usage autonome par les usagers sans intervention du personnel."}</P>

          <H3>Workflow usager</H3>
          <Ul>
            <Li><strong>Emprunter</strong> : l'usager appuie sur « Emprunter », scanne sa carte de bibliothèque (code-barres ou RFID), puis scanne chaque document un par un. Chaque prêt est enregistré et confirmé à l'écran immédiatement.</Li>
            <Li><strong>Rendre</strong> : l'usager appuie sur « Rendre », scanne le code-barres du document. Le retour est enregistré immédiatement, sans identification préalable.</Li>
          </Ul>

          <H3>Alertes automatiques au retour</H3>
          <Ul>
            <Li><strong>Document réservé</strong> : bandeau orange clignotant : « RÉSERVÉ : Merci de déposer ce document au bureau d'accueil ». L'usager est invité à ne pas le remettre en rayon.</Li>
            <Li><strong>Document en transit</strong> : bandeau bleu indiquant le site de destination.</Li>
            <Li><strong>Retard</strong> : mention du nombre de jours de retard.</Li>
          </Ul>

          <H3>Configuration d'une borne</H3>
          <P>{"Étapes de mise en service :"}</P>
          <Ul>
            <Li><strong>1. Créer un compte dédié</strong> : dans Administration &gt; Utilisateurs, créer un compte (ex. « borne-accueil », « borne-jeunesse ») avec le rôle Utilisateur, la permission Circulation uniquement, et le <strong>site par défaut</strong> correspondant à la localisation de la borne.</Li>
            <Li><strong>2. Se connecter</strong> : sur la machine de la borne, ouvrir Chrome, aller sur /login, se connecter avec le compte dédié.</Li>
            <Li><strong>3. Ouvrir /borne</strong> : la borne utilise automatiquement le site par défaut du compte connecté pour rattacher les prêts et retours.</Li>
            <Li><strong>4. Mode kiosque</strong> : F11 (plein écran) ou lancer Chrome en mode kiosque : <Code>{"chromium-browser --kiosk --noerrdialogs --disable-translate --no-first-run https://monsite.fr/borne"}</Code></Li>
          </Ul>
          <Tip>{"Le site par défaut se configure dans la fiche utilisateur (Administration > Utilisateurs > champ « Site par défaut »). Chaque borne a son propre compte avec son propre site : pas besoin de paramètre dans l'URL."}</Tip>

          <H3>Déploiement (multi-bornes)</H3>
          <P>{"Quadrifoglio fournit une image disque autonome (ISO ou fichier img) prête à flasher sur une clé USB ou un disque. Le déploiement d'une borne se résume à :"}</P>
          <Ul>
            <Li><strong>Flasher l'image</strong> : télécharger l'image fournie par Quadrifoglio, la flasher sur une clé USB (avec Balena Etcher ou dd).</Li>
            <Li><strong>Brancher et démarrer</strong> : insérer la clé dans le PC, configurer le BIOS pour booter sur USB. La borne démarre automatiquement en mode kiosque.</Li>
            <Li><strong>Aucune installation</strong> : le système est autonome : Linux minimal + Chrome kiosque. Pas de configuration côté collectivité.</Li>
            <Li><strong>Résilience</strong> : si une borne plante, un simple reboot restaure l'état initial. Aucune donnée n'est stockée localement.</Li>
          </Ul>

          <H3>Matériel</H3>
          <P>{"La collectivité fournit le matériel standard :"}</P>
          <Ul>
            <Li><strong>PC</strong> : PC de récupération possible et recommandé. Minimum 2 Go de RAM, un port USB, une sortie vidéo.</Li>
            <Li><strong>Écran tactile</strong> : un écran tactile USB standard suffit.</Li>
            <Li><strong>Douchette code-barres</strong> : douchette USB, souvent déjà en place dans la bibliothèque.</Li>
          </Ul>
          <P>{"Apport Quadrifoglio :"}</P>
          <Ul>
            <Li><strong>Image disque</strong> : système complet préconfigurée, prête à flasher sur clé USB. Inclut le système d'exploitation, Chrome en mode kiosque, et les identifiants du compte borne.</Li>
            <Li><strong>Kit RFID</strong> : lecteur RFID USB ISO 15693 avec support de fixation et adaptateur USB-C, pour les bibliothèques équipées de tags RFID et souhaitant la gestion de l'antivol sur la borne.</Li>
          </Ul>

          <H3>Menu technicien</H3>
          <P>{"Un menu technicien protégé par code est accessible en appuyant sur le texte « QuadriSIGB » en bas de l'écran d'accueil de la borne. Il permet de :"}</P>
          <Ul>
            <Li>Recharger la page (en cas de problème d'affichage)</Li>
            <Li>Changer de compte (pour reconfigurer la borne)</Li>
            <Li>Accéder à l'interface professionnelle</Li>
            <Li>Voir les informations de la borne (compte, site, état du token)</Li>
          </Ul>
          <P>{"Le code technicien se configure dans Administration > Paramètres > borne_code_technicien (par défaut : 1234)."}</P>

          <H3>Sécurité</H3>
          <Ul>
            <Li>Compte borne avec permissions limitées (circulation uniquement) : pas d'accès au catalogage, à l'administration, aux données usagers.</Li>
            <Li>Mode kiosque Chrome : pas d'accès au bureau ni à d'autres sites web.</Li>
            <Li>Timeout de 60 secondes : retour automatique à l'écran d'accueil après inactivité.</Li>
            <Li>Menu technicien protégé par code : pas d'accès aux fonctions avancées sans le code.</Li>
            <Li>Aucune donnée personnelle stockée sur la borne : tout est côté serveur.</Li>
          </Ul>
        </>
      ),
    }],
  },
  {
    id: 'automatismes', title: 'Automatismes de règles',
    sections: [
      {
        id: 'auto-a-quoi', title: 'À quoi ça sert',
        content: (
          <>
            <H2>Automatismes : à quoi ça sert</H2>
            <P>Les automatismes de règles permettent de dire au SIGB : <em>quand tel événement survient, alors déclencher telle action</em>. Concrètement, une règle est composée de trois éléments :</P>
            <Ol>
              <li><strong>Un déclencheur</strong> : l'événement qui lance la règle (un prêt effectué, une réservation prise, une inscription, un cron quotidien, etc.) ;</li>
              <li><strong>Une condition (facultative)</strong> : un filtre qui limite le déclenchement aux cas qui vous intéressent (uniquement sur le fonds jeunesse, uniquement si le solde dépasse 5 €, etc.) ;</li>
              <li><strong>Une action</strong> : ce que le SIGB doit faire automatiquement (envoyer un e-mail, suspendre un usager, appeler un webhook externe, créer un ticket support).</li>
            </Ol>
            <H3>Exemples concrets pour une bibliothèque</H3>
            <Ul>
              <Li>Recevoir un e-mail à chaque suggestion d'achat déposée sur le fonds dont je suis responsable.</Li>
              <Li>Suspendre automatiquement le droit de prêt d'un usager qui dépasse 10 € d'amendes impayées.</Li>
              <Li>Envoyer un message de bienvenue à chaque nouvel usager inscrit avec la carte des bibliothèques du réseau en pièce jointe.</Li>
              <Li>Appeler un webhook de l'intranet universitaire à chaque prêt effectué, pour alimenter le tableau de bord de la direction.</Li>
              <Li>Créer un ticket support chaque fois qu'un exemplaire est marqué perdu, pour que la comptabilité puisse lancer la procédure de remplacement.</Li>
              <Li>Alerter le référent multimédia dès qu'un prêt est effectué sur un DVD, pour relancer le nettoyage hebdomadaire.</Li>
            </Ul>
            <Tip>Les automatismes remplacent les tâches répétitives que vous faisiez à la main : ouvrir un e-mail, consulter un tableau, faire une recherche. Une fois la règle posée et testée, elle s'exécute sans intervention.</Tip>
          </>
        ),
      },
      {
        id: 'auto-fonctionnement', title: 'Comment ça marche',
        content: (
          <>
            <H2>Fonctionnement interne</H2>
            <P>Lorsqu'un événement survient dans le SIGB (un agent effectue un prêt, par exemple), le moteur de règles consulte la liste des règles actives associées à cet événement, évalue leur condition, et exécute les actions correspondantes.</P>
            <H3>Ce que voit l'utilisateur</H3>
            <P>Strictement rien. L'événement est traité normalement, l'action d'automatisation s'exécute en parallèle sans ralentir la transaction. Si une règle plante (par exemple un e-mail à destinataire invalide), l'erreur est journalisée mais la transaction métier se termine normalement.</P>
            <H3>Ce qui se passe en arrière-plan</H3>
            <Ol>
              <li>L'événement est capturé par le moteur (<Code>pret_cree</Code>, <Code>usager_inscrit</Code>, etc.) ;</li>
              <li>Les règles actives pour ce type d'événement sont chargées ;</li>
              <li>Pour chaque règle : la condition est évaluée sur les données de l'événement ;</li>
              <li>Si la condition passe (ou si la règle n'a pas de condition), l'action est exécutée ;</li>
              <li>L'exécution est journalisée dans <Code>rule_executions</Code>, que vous consultez via le bouton « Historique » de la règle.</li>
            </Ol>
            <Note>Le moteur est volontairement simple : une règle = un déclencheur + une condition (facultative) + une action. Les chaînes complexes (si A alors B sinon C, enchaînement de plusieurs actions, conditions imbriquées) ne sont pas encore supportées ; elles arriveront dans une version ultérieure si le besoin se confirme à l'usage.</Note>
          </>
        ),
      },
      {
        id: 'auto-creer', title: 'Créer une règle pas à pas',
        content: (
          <>
            <H2>Créer une règle</H2>
            <P>Depuis <strong>Administration → Automatismes</strong>, cliquer sur <Badge color="blue">Nouvelle règle</Badge>.</P>
            <H3>Étape 1 : Identité</H3>
            <Ul>
              <Li><strong>Nom</strong> : court et descriptif. Exemple : « Alerte fonds jeunesse : nouvelles suggestions ».</Li>
              <Li><strong>Description (facultative)</strong> : pour que vos collègues comprennent sans ouvrir le détail.</Li>
            </Ul>
            <H3>Étape 2 : Déclencheur</H3>
            <P>Choisir le type d'événement dans la liste. Ils se répartissent en deux familles :</P>
            <Ul>
              <Li><strong>Événements métier</strong> : prêt effectué, retour enregistré, réservation prise / satisfaite, nouvel usager inscrit, suggestion d'achat déposée, exemplaire marqué perdu, etc.</Li>
              <Li><strong>Événements temporels (cron)</strong> : quotidien (tous les jours à minuit), hebdomadaire (lundi matin), mensuel (1er du mois).</Li>
            </Ul>
            <H3>Étape 3 : Condition (facultative)</H3>
            <P>Pour limiter la règle à certains cas seulement. La condition est une expression simple <Code>champ, opérateur, valeur</Code>.</P>
            <P>Exemple : sur l'événement « prêt effectué », ajouter la condition <Code>exemplaire.fonds_id = 4</Code> pour ne déclencher que sur les prêts du fonds d'identifiant 4 (par exemple le fonds jeunesse).</P>
            <P>Si vous ne mettez pas de condition, la règle s'exécute à <strong>chaque</strong> événement du type choisi.</P>
            <H3>Étape 4 : Action</H3>
            <P>Quatre types d'actions sont disponibles :</P>
            <Ul>
              <Li><strong>Envoyer un e-mail</strong> : destinataire, sujet, corps. Les corps et sujets acceptent des placeholders <Code>{'{{ nom_du_champ }}'}</Code> qui seront remplacés par les valeurs réelles de l'événement. Exemple : <Code>Bonjour {'{{ usager.prenom }}'}</Code>.</Li>
              <Li><strong>Appeler un webhook</strong> : URL et secret. Le serveur envoie un POST HTTP JSON contenant tout le payload de l'événement, signé HMAC-SHA256 avec le secret si fourni. Utile pour connecter le SIGB à un outil tiers (tableau de bord Grafana, Mattermost, Slack, intranet, etc.).</Li>
              <Li><strong>Suspendre l'usager</strong> : pour les déclenchements d'amendes : durée en jours et motif. Note automatique ajoutée à la fiche usager.</Li>
              <Li><strong>Créer un ticket support</strong> : titre et corps. Le ticket arrive dans Bibsupport (module support interne).</Li>
            </Ul>
            <H3>Étape 5 : Tester avant d'activer</H3>
            <P>Le bouton <Badge color="blue">Tester sur les 7 derniers jours</Badge> effectue un <em>dry run</em> : il rejoue la condition sur les événements historiques de ce type et vous dit combien de fois la règle aurait été déclenchée. <strong>Utilisez-le avant d'activer</strong> une règle nouvelle, surtout si l'action est lourde (envoi de mail en masse) ou irréversible (suspension).</P>
          </>
        ),
      },
      {
        id: 'auto-bonnes-pratiques', title: 'Bonnes pratiques',
        content: (
          <>
            <H2>Bonnes pratiques</H2>
            <Ul>
              <Li><strong>Toujours tester en dry run</strong> avant d'activer. Une règle mal ciblée peut envoyer des centaines de mails en quelques minutes ou suspendre tous vos usagers.</Li>
              <Li><strong>Commencer simple</strong>. Une première règle avec un seul critère, testée, observée quelques jours, puis éventuellement complexifiée.</Li>
              <Li><strong>Surveiller l'historique</strong> les premiers jours via le bouton <Badge>Historique</Badge> de chaque règle. Les erreurs sont listées ; elles indiquent un problème de paramétrage (destinataire invalide, URL inaccessible, etc.).</Li>
              <Li><strong>Utiliser les champs de l'usager et du contexte</strong> dans les placeholders : <Code>{'{{ usager.prenom }}'}</Code>, <Code>{'{{ usager.email }}'}</Code>, <Code>{'{{ exemplaire.titre }}'}</Code>. Cela personnalise les notifications automatiques et les rend moins « robot ».</Li>
              <Li><strong>Désactiver plutôt que supprimer</strong>. Le bouton interrupteur à gauche de chaque règle permet de la suspendre sans perdre son paramétrage, pratique pour un test saisonnier ou une campagne ponctuelle.</Li>
              <Li><strong>Nommer les règles de manière parlante</strong>. « r1 » n'est pas un bon nom ; « Alerte fonds BD : prêts du week-end » permet à un collègue de comprendre sans ouvrir le détail.</Li>
            </Ul>
            <Note>Si vous constatez un comportement inattendu, désactivez d'abord la règle (interrupteur), consultez son historique, corrigez, testez en dry run, puis réactivez. Ne pas supprimer avant d'avoir compris : l'historique contient la trace du problème.</Note>
          </>
        ),
      },
      {
        id: 'auto-limites', title: 'Limites connues',
        content: (
          <>
            <H2>Ce que le moteur ne fait pas (encore)</H2>
            <Ul>
              <Li>Conditions imbriquées ou combinées AND/OR : une règle a une seule condition. Pour combiner deux critères, il faut créer deux règles distinctes ou utiliser un webhook vers une application tierce qui gère la logique complexe.</Li>
              <Li>Chaînes d'actions : une règle déclenche une seule action. Pour enchaîner (envoyer un e-mail ET créer un ticket), créer deux règles sur le même événement.</Li>
              <Li>Actions retardées : une règle s'exécute immédiatement. Pour programmer une action à J+7, passer par un cron quotidien et filtrer sur la date.</Li>
              <Li>Workflows multi-étapes avec validation humaine : pour ça, utiliser un webhook vers un outil dédié (Bibsupport, intranet).</Li>
            </Ul>
            <P>Ces limites sont délibérées : elles rendent le moteur lisible et prédictible pour un administrateur fonctionnel non développeur. Elles pourront être levées si le besoin terrain se confirme.</P>
          </>
        ),
      },
    ],
  },
  {
    id: 'webhooks', title: 'Webhooks',
    sections: [
      {
        id: 'wh-a-quoi', title: 'À quoi ça sert',
        content: (
          <>
            <H2>Webhooks : à quoi ça sert</H2>
            <P>Un webhook est une URL à laquelle QuadriSIGB envoie automatiquement une requête HTTP POST à chaque fois qu'un événement métier choisi survient. Sur l'URL distante, un système tiers (votre intranet, un outil d'évaluation, un tableau de bord, une messagerie d'équipe) peut recevoir ces notifications et les traiter comme il l'entend.</P>
            <H3>Différence avec les automatismes de règles</H3>
            <Ul>
              <Li><strong>Automatismes</strong> : quadriSIGB agit en interne (envoie un mail, suspend un usager, crée un ticket). Tout se passe dans le SIGB.</Li>
              <Li><strong>Webhooks</strong> : quadriSIGB notifie un système tiers. C'est le système tiers qui décide quoi faire avec l'information.</Li>
            </Ul>
            <P>Les deux sont complémentaires : une même action peut être traitée côté SIGB par un automatisme et relayée en parallèle à votre intranet via un webhook.</P>
            <H3>Exemples concrets</H3>
            <Ul>
              <Li>Alimenter en temps réel un tableau de bord Grafana ou Metabase de la direction : chaque prêt, retour et inscription déclenche une mise à jour.</Li>
              <Li>Envoyer une notification sur un canal Mattermost / Slack / Teams quand un exemplaire marqué perdu est retrouvé.</Li>
              <Li>Alimenter l'outil d'évaluation de l'Université avec les statistiques de prêt quotidiennes.</Li>
              <Li>Synchroniser automatiquement les nouvelles inscriptions avec un annuaire institutionnel ou une CRM.</Li>
              <Li>Déclencher une tâche dans un outil de workflow externe (n8n, Zapier, make.com) à chaque suggestion d'achat.</Li>
            </Ul>
          </>
        ),
      },
      {
        id: 'wh-format', title: 'Format des requêtes',
        content: (
          <>
            <H2>Format technique</H2>
            <P>Chaque webhook livré est une requête HTTP POST avec les caractéristiques suivantes :</P>
            <H3>En-têtes</H3>
            <Pre>{`POST /votre-endpoint HTTP/1.1
Content-Type: application/json
User-Agent: QuadriSIGB-Webhook/1.0
X-QuadriSIGB-Event: pret_cree
X-QuadriSIGB-Signature: sha256=<hmac-hex>`}</Pre>
            <H3>Corps (JSON)</H3>
            <Pre>{`{
  "event": "pret_cree",
  "entity_id": 1234,
  "delivered_at": "2026-04-24T15:30:00Z",
  "payload": {
    "id": 1234,
    "usager": { "id": 42, "nom": "Martin", ... },
    "exemplaire": { "id": 7890, "code_barre": "EX001", ... },
    "date_pret": "2026-04-24",
    "date_retour_prevue": "2026-05-15"
  }
}`}</Pre>
            <H3>Vérification de la signature (HMAC-SHA256)</H3>
            <P>Si vous avez défini un secret lors de la création du webhook, chaque requête inclut un en-tête <Code>X-QuadriSIGB-Signature: sha256=&lt;hex&gt;</Code> calculé comme HMAC-SHA256 du corps complet de la requête avec votre secret. Exemple de vérification côté serveur Python :</P>
            <Pre>{`import hmac, hashlib

def verifier(body: bytes, signature_header: str, secret: str) -> bool:
    attendu = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    recu = signature_header.removeprefix("sha256=")
    return hmac.compare_digest(attendu, reçu)`}</Pre>
            <Note>N'acceptez pas de webhook sans vérifier la signature. Sinon, n'importe qui connaissant votre URL peut envoyer de fausses notifications.</Note>
          </>
        ),
      },
      {
        id: 'wh-creer', title: 'Créer un webhook',
        content: (
          <>
            <H2>Créer un webhook</H2>
            <P>Depuis <strong>Administration → Webhooks</strong>, cliquer sur <Badge color="blue">Nouveau webhook</Badge>.</P>
            <Ol>
              <li><strong>Nom</strong> : descriptif, pour retrouver le webhook plus tard dans la liste.</li>
              <li><strong>URL</strong> : l'endpoint HTTPS où QuadriSIGB enverra les requêtes. Doit être accessible depuis internet ; pour un test local, utilisez un tunnel type ngrok ou webhook.site.</li>
              <li><strong>Secret</strong> : facultatif. Laissé vide, un secret fort est généré automatiquement et affiché <strong>une seule fois</strong> à la création : copiez-le immédiatement dans le système qui reçoit les webhooks.</li>
              <li><strong>Événements</strong> : cochez les types d'événements auxquels ce webhook doit s'abonner. Plusieurs types sont possibles sur un même webhook.</li>
              <li><strong>Timeout</strong> : durée maximale d'attente de la réponse du serveur distant (par défaut 10 s). Si le serveur est lent, augmentez.</li>
            </Ol>
            <Tip>Bouton <Badge color="blue">Ping</Badge> (icône avion) : envoie une requête de test synchrone au webhook et affiche la réponse. À utiliser pour vérifier que l'URL est accessible et que la signature est correctement validée côté distant avant d'activer l'abonnement sur les événements réels.</Tip>
          </>
        ),
      },
      {
        id: 'wh-livraisons', title: 'Livraisons et historique',
        content: (
          <>
            <H2>Historique des livraisons</H2>
            <P>Depuis la liste des webhooks, l'icône <Badge>Œil</Badge> ouvre l'historique des 100 dernières livraisons. Chaque ligne indique :</P>
            <Ul>
              <Li>Date et heure de livraison</Li>
              <Li>Type d'événement</Li>
              <Li>Code de statut HTTP retourné (succès si 2xx)</Li>
              <Li>Durée en millisecondes</Li>
              <Li>Extrait de la réponse serveur, ou message d'erreur en cas d'échec</Li>
            </Ul>
            <H3>En cas d'échec</H3>
            <P>Les livraisons échouées (pas de réponse, HTTP 4xx/5xx, timeout, erreur réseau) sont journalisées avec l'erreur. <strong>La version actuelle ne retente pas automatiquement</strong> : si votre serveur distant était temporairement indisponible, vous verrez l'échec dans le journal mais pas de nouvelle tentative.</P>
            <Note>Si vous avez besoin de garantie de livraison à toute épreuve, prévoyez côté serveur distant une file d'attente acceptant les pertes occasionnelles, ou interrogez l'API REST de QuadriSIGB à intervalles réguliers pour combler les trous.</Note>
          </>
        ),
      },
      {
        id: 'wh-bonnes-pratiques', title: 'Bonnes pratiques',
        content: (
          <>
            <H2>Bonnes pratiques</H2>
            <Ul>
              <Li>Toujours <strong>vérifier la signature HMAC</strong> côté serveur distant avant de traiter la requête.</Li>
              <Li>Répondre <strong>rapidement</strong> avec un 2xx (200/204) : le serveur distant doit acquitter en moins du timeout configuré, ou la livraison sera comptée en échec. Si le traitement est long, répondre 2xx immédiatement et traiter en tâche de fond.</Li>
              <Li>Rendre votre endpoint <strong>idempotent</strong> : si pour une raison quelconque le même événement arrive deux fois, le résultat doit être le même. QuadriSIGB ne renvoie pas automatiquement, mais un redémarrage ou un bug peut causer un double envoi.</Li>
              <Li>Ne pas s'abonner à <strong>plus d'événements que nécessaire</strong> : un webhook configuré sur 10 types d'événements reçoit 10 fois plus de trafic. Séparez vos webhooks par usage si les consommateurs sont différents.</Li>
              <Li>Utiliser le bouton <strong>Ping</strong> après chaque modification de configuration pour vérifier que le serveur distant reçoit toujours correctement.</Li>
              <Li>Surveiller l'historique <strong>les premiers jours</strong>. Un webhook qui échoue 100 % du temps est sans doute mal configuré (URL, certificat TLS, firewall).</Li>
            </Ul>
          </>
        ),
      },
    ],
  },
  {
    id: 'exploitation', title: 'Exploitation et assistance',
    sections: [
      {
        id: 'expl-guichet', title: "Guichet d'assistance",
        content: (<>
          <H2>Déclarer et suivre une anomalie</H2>
          <P>Le guichet reçoit les anomalies du logiciel et leur applique des délais mesurés. Chaque agent y accède par le menu Support, Tickets et assistance. L'en-tête de l'écran donne les horaires, le téléphone et le courriel du guichet, et indique s'il est ouvert à cet instant.</P>
          <H3>Déclarer</H3>
          <Ul>
            <Li>Cliquez sur Nouveau, gardez « Anomalie du logiciel », choisissez la gravité : l'écran rappelle sa définition.</Li>
            <Li>Décrivez ce qui se passe : la page, le geste, le message affiché, le numéro de la notice ou de la carte concernée.</Li>
            <Li>Le serveur horodate la déclaration et calcule deux échéances, l'accusé de réception et la correction. Vous déclarez à toute heure : l'horodatage ne dépend pas de l'ouverture du guichet.</Li>
            <Li>Le guichet et vous-même recevez un avis par courriel, si la messagerie de l'instance est réglée.</Li>
          </Ul>
          <H3>Les trois niveaux</H3>
          <Ul>
            <Li><strong>Bloquante</strong> : la solution ou une fonction essentielle ne s'utilise plus. Accusé sous 2 heures, correction sous 4 heures.</Li>
            <Li><strong>Majeure</strong> : une partie des fonctions ne s'utilise plus, les fonctions essentielles restent disponibles. Accusé sous 2 heures, correction sous 24 heures.</Li>
            <Li><strong>Mineure</strong> : tout reste utilisable, au besoin par un contournement. Accusé sous 2 heures, correction sous 14 jours ouvrables.</Li>
          </Ul>
          <P>Ces valeurs sont celles de l'installation. L'administrateur les modifie dans Administration, Exploitation, onglet Guichet d'assistance.</P>
          <H3>Le traitement, geste par geste</H3>
          <P>Un administrateur général fait avancer le ticket. Chaque geste s'horodate, s'inscrit au fil des échanges et part en avis au déclarant.</P>
          <Ul>
            <Li><strong>Accuser réception</strong> : sans geste à l'échéance, l'accusé vaut acquis à cette échéance et le rapport l'indique comme réputé.</Li>
            <Li><strong>Prendre en charge</strong> : passe le ticket en cours, et vaut accusé s'il manquait.</Li>
            <Li><strong>Suspendre le décompte</strong> : lorsque le traitement attend la collectivité. Le motif est obligatoire. À la reprise, l'échéance recule de la durée de la suspension.</Li>
            <Li><strong>Livrer un contournement</strong> : l'anomalie devient mineure et reçoit l'échéance de ce niveau. Le rapport garde la gravité déclarée et vérifie que le contournement a tenu l'échéance initiale.</Li>
            <Li><strong>Livrer la correction</strong> : la description est obligatoire. Puis <strong>Clore</strong>, ou <strong>Rouvrir</strong> avec un motif si le défaut revient.</Li>
          </Ul>
          <H3>Garde-fous</H3>
          <Ul>
            <Li>Une anomalie déclarée ne se supprime pas : le rapport de suivi en rend compte.</Li>
            <Li>Un agent limité à une bibliothèque ne lit que les tickets de ses bibliothèques. Un ticket du portail, sans bibliothèque, reste aux comptes du réseau.</Li>
            <Li>Les autres demandes gardent leur circuit simple, sans délai engagé.</Li>
          </Ul>
          <H3>Plages d'ouverture et décompte</H3>
          <P>Le réglage d'origine ouvre le guichet du mardi au samedi, de 9 h à 18 h 30, fériés exclus. Chaque jour se coche et ses horaires se saisissent à l'écran. Pour chaque niveau, le décompte peut suivre les heures d'horloge, qui courent à toute heure, ou les heures d'ouverture, qui s'arrêtent à la fermeture du guichet. L'installation retient les heures d'horloge. Le courriel d'astreinte reçoit une alerte avant l'échéance d'une anomalie bloquante ou majeure, une fois par ticket, à toute heure.</P>
        </>),
      },
      {
        id: 'expl-etat', title: 'État du service',
        content: (<>
          <H2>Vérifier la réalisation des sauvegardes</H2>
          <P>Administration, Exploitation, onglet État du service, réservé à l'administrateur général. L'écran constate, il ne déclare rien : les scripts inscrivent chaque opération au journal de l'instance, le moteur de la base dit quelles tables il tient chiffrées, le système dit quel volume porte les fichiers.</P>
          <Ul>
            <Li><strong>Sauvegarde quotidienne et copie chez le client</strong> : date de la dernière réussite, taille, dernier échec. Au-delà de l'âge réglé, 30 heures à l'installation, l'écran affiche une alerte.</Li>
            <Li><strong>Essai de restauration</strong> : alerte au-delà de 35 jours. Un essai joué sur un poste qui ne joint pas la base se consigne par le formulaire du journal.</Li>
            <Li><strong>Chiffrement au repos</strong> : nombre de tables chiffrées, et pour chaque dossier de fichiers, la présence d'un volume LUKS.</Li>
            <Li><strong>Second facteur</strong> : l'exigence de chaque classe de compte et le nombre d'administrateurs sans application.</Li>
            <Li><strong>Sonde extérieure</strong> : dernière mesure reçue. Le bouton tire le jeton à déposer sur le serveur de la sonde : il s'affiche une seule fois, et un nouveau jeton remplace le précédent.</Li>
          </Ul>
          <H3>Copie quotidienne chez le client</H3>
          <P>Chaque nuit, l'éditeur peut déposer sur un serveur que la collectivité indique une copie complète du service : base, fichiers, configuration et code de la version en service, chiffrés avec la clé publique de la collectivité. Elle détient seule la clé privée. Le script livré avec chaque copie lui permet de contrôler les copies reçues, d'éprouver chaque mois une restauration et de rouvrir le service sur son serveur, sans l'éditeur ni l'hébergeur. La perte de données maximale est celle de la copie restaurée : un jour au plus.</P>
        </>),
      },
      {
        id: 'expl-second-facteur', title: 'Second facteur',
        content: (<>
          <H2>Application d'authentification et obligation par classe de compte</H2>
          <P>Tout agent peut protéger son compte : menu de son nom, en bas de la barre latérale, Sécurité du compte, puis Activer une application d'authentification. Il photographie l'image avec FreeOTP, Google Authenticator ou Microsoft Authenticator, ou recopie la clé, saisit le premier code et conserve ses dix codes de secours, qui ne s'afficheront plus.</P>
          <H3>Rendre le second facteur obligatoire</H3>
          <P>Administration, Paramètres, section Sécurité. Trois classes de compte, chacune avec son exigence :</P>
          <Ul>
            <Li><strong>Administrateurs généraux</strong> : les comptes au rôle d'administrateur général.</Li>
            <Li><strong>Administrateurs de module</strong> : les comptes qui portent au moins un droit de module.</Li>
            <Li><strong>Agents et bénévoles</strong> : les comptes sans droit de module.</Li>
          </Ul>
          <P>L'exigence vaut mot de passe seul, code par courriel, ou application d'authentification. Ainsi, l'administrateur peut imposer l'application à ses administrateurs sans la demander aux bénévoles. Un compte soumis à l'application et encore sans appareil l'enrôle à sa prochaine connexion : le mot de passe seul n'ouvre plus rien.</P>
          <H3>À la connexion</H3>
          <P>Après le mot de passe, l'écran demande le code de l'application. Un code ne sert qu'une fois. En cas de perte du téléphone, un code de secours ouvre une connexion, puis cesse de valoir.</P>
          <H3>Appareil perdu</H3>
          <Ul>
            <Li>L'agent qui garde un accès retire son application depuis Sécurité du compte, avec son mot de passe.</Li>
            <Li>L'administrateur général retire l'application d'un agent depuis Administration, Utilisateurs, par le bouton en forme de bouclier.</Li>
            <Li>Si le dernier administrateur a tout perdu, l'éditeur exécute sur le serveur la commande <Code>python -m services.second_facteur --retirer identifiant</Code>.</Li>
          </Ul>
          <Note>Un code par courriel qui ne part pas ferme la connexion en production : réglez la messagerie avant de l'exiger. Une connexion déléguée à un fournisseur d'identité relève de la politique de ce fournisseur. La connexion professionnelle par le portail refuse un compte soumis à l'application.</Note>
        </>),
      },
      {
        id: 'expl-rapport', title: 'Rapport de suivi',
        content: (<>
          <H2>Disponibilité, tickets, délais, correctifs</H2>
          <P>Administration, Exploitation, onglet Rapport de suivi. Choisissez la période : la borne de fin est exclue, et le mois précédent se présente d'emblée.</P>
          <Ul>
            <Li><strong>Disponibilité</strong> : la sonde extérieure mesure le service à intervalle régulier. Le taux rapporte les défauts aux mesures, maintenances annoncées exclues. La couverture indique la part des mesures attendues qui ont été reçues : une sonde muette ne passe jamais pour une disponibilité parfaite.</Li>
            <Li><strong>Tickets et délais</strong> : anomalies déclarées, corrigées, en cours, accusés et corrections dans le délai, retard cumulé, par gravité déclarée.</Li>
            <Li><strong>Correctifs de sécurité</strong> et <strong>versions</strong> inscrits sur la période, à l'onglet Versions et correctifs.</Li>
            <Li><strong>Sauvegardes</strong> : réussites et échecs de chaque opération.</Li>
          </Ul>
          <P>Rapport complet télécharge une page HTML autonome. Tableau des anomalies télécharge un CSV avec chaque horodatage. Envoyer le rapport l'adresse en pièce jointe. Les réglages en bas de page fixent le taux garanti, la périodicité de l'envoi automatique, ses destinataires, l'intervalle de la sonde et la durée de conservation des archives.</P>
        </>),
      },
      {
        id: 'expl-versions', title: 'Versions et évolutions',
        content: (<>
          <H2>Numérotation, préavis, notes de version</H2>
          <P>Le numéro suit la forme majeure.mineure.corrective et s'affiche dans la réponse de santé de l'API. À l'onglet Versions et correctifs, l'administrateur inscrit chaque version : date d'annonce, date de passage sur la plateforme de test, date de mise en production, notes. Tout agent lit ces notes depuis Support, Évolutions du produit.</P>
          <H3>Revenir à la version antérieure</H3>
          <P>Chaque sauvegarde emporte le code de la version en service. L'éditeur restaure la sauvegarde précédant la mise à jour, code compris : la procédure figure dans le dossier d'exploitation du dépôt.</P>
          <H2>Version en service et journal</H2>
          <P>Support, Versions du produit, ou le numéro affiché dans le menu. L'écran donne la version du service et celle de l'interface chargée, avec un avertissement si elles diffèrent, puis le journal des versions. Ce journal vient du fichier <Code>JOURNAL_DES_VERSIONS.md</Code> du dépôt, et chaque version y porte une balise de même numéro. Tout agent connecté peut le lire.</P>
          <H2>Feuille de route</H2>
          <P>Support, Feuille de route. L'administrateur général rédige les entrées à l'écran : titre, description, échéance, état, ordre. Une entrée reste invisible des autres agents tant qu'il n'a pas coché « Publier ». Le bloc Réglages porte la cadence des versions et le mode de livraison, publiés en tête de page, et la liste des états proposés à la saisie. Les agents lisent les entrées publiées, rangées par échéance. Le produit livre cette page vide : son contenu appartient à l'éditeur.</P>
          <H2>Évolutions proposées par le réseau</H2>
          <P>Support, Évolutions du produit. Chaque agent propose une évolution et vote pour celles des autres ; un second clic retire son vote. L'administrateur répond, fixe un statut (proposée, à l'étude, planifiée, livrée, écartée) et un horizon. Les évolutions planifiées forment la feuille de route, et la liste nourrit le comité de suivi.</P>
        </>),
      },
      {
        id: 'expl-reversibilite', title: 'Réversibilité',
        content: (<>
          <H2>Archive complète des données</H2>
          <P>Administration, Exploitation, onglet Réversibilité, réservé à l'administrateur général. Choisissez l'usage (export d'essai, export définitif, export annuel), puis Produire l'archive. La production se déroule en tâche de fond ; la liste se met à jour seule. Le compte de démonstration ne peut ni produire ni télécharger une archive.</P>
          <H3>Contenu</H3>
          <Ul>
            <Li><Code>bibliographie/</Code> : notices et autorités en UNIMARC, en ISO 2709 et en MARCXML, exemplaires en 995.</Li>
            <Li><Code>donnees/</Code> : chaque table en CSV UTF-8, rangée par famille : lecteurs, transactions, réservations, paramètres, portail, catalogue, autres. La marque <Code>\N</Code> désigne une valeur absente.</Li>
            <Li><Code>portail/</Code> : contenus en JSON, pages et blocs en HTML. <Code>medias/</Code> : fichiers d'origine.</Li>
            <Li><Code>dictionnaire/</Code> : chaque colonne de chaque table, en CSV et en JSON. <Code>schema/</Code> : structure de la base.</Li>
            <Li><Code>outils/charger_archive.py</Code> : recharge l'archive dans une base vide, avec la seule bibliothèque standard de Python.</Li>
            <Li><Code>MANIFESTE.json</Code> : nombre de lignes et empreinte de chaque table, éléments retirés.</Li>
          </Ul>
          <H3>Garde-fous</H3>
          <Ul>
            <Li>Les mots de passe, empreintes, jetons, clés et codes secrets ne figurent pas dans l'archive. Lecteurs et agents définissent un nouveau mot de passe sur le système repreneur.</Li>
            <Li>L'archive contient des données personnelles : le serveur la garde hors du site servi, la retire après la durée réglée (7 jours à l'installation) et journalise chaque téléchargement.</Li>
            <Li>Une seule production à la fois. Une production interrompue par un redémarrage passe en échec au bout de 24 heures.</Li>
          </Ul>
        </>),
      },
      {
        id: 'expl-formation', title: 'Formation et documentation',
        content: (<>
          <H2>Guides, parcours, évaluation</H2>
          <P>Support, Formation. Chaque profil dispose d'un guide, composé de chapitres de cette documentation. L'agent coche les chapitres lus : c'est son parcours, qu'il suit à son rythme, nouvel arrivant compris. Télécharger le guide produit une page HTML autonome, à la version en service. L'administrateur règle le contenu de chaque guide et ajoute des profils.</P>
          <H3>Évaluer une session</H3>
          <P>L'administrateur crée la session, puis compose son questionnaire : satisfaction de 1 à 5, question à choix avec sa bonne réponse pour mesurer les acquis, texte libre. Le stagiaire répond depuis le même écran et ne voit jamais la bonne réponse. Les résultats donnent le nombre de répondants, la note moyenne et la part de bonnes réponses.</P>
          <H2>Documentation en fichier</H2>
          <P>Le bouton Télécharger toute la documentation, en haut de cette page, produit une page HTML complète, datée et numérotée à la version en service. Elle suit donc chaque évolution du logiciel.</P>
          <H2>Plateforme de test et de formation</H2>
          <P>La seconde instance sert à valider chaque version et à former. Son clonage pseudonymise les lecteurs. Le fichier <Code>docker-compose.chiffrement.yml</Code> s'y applique comme en production.</P>
        </>),
      },
    ],
  },
]

// ── CONTENU TECHNIQUE ─────────────────────────────────────────────────────────

const TECH_CHAPTERS: Chapter[] = [
  {
    id: 'archi', title: 'Architecture',
    sections: [{
      id: 'faible-debit', title: 'Faible débit (1 Mbit/s)',
      content: (
        <>
          <H2>Premier chargement sur une connexion lente</H2>
          <P>L'interface se charge par morceaux. Le navigateur reçoit d'abord un socle de 245 Ko, 82 Ko compressés, puis seulement la page demandée. Une bibliothèque reliée à 1 Mbit/s voit le portail ou l'écran de connexion en moins de deux secondes.</P>
          <H3>Mesure du 18 novembre 2026</H3>
          <P>Chromium sans cache ni service worker, réseau bridé à 1 Mbit/s descendant, 512 kbit/s montant et 80 ms de latence ; nginx du produit avec sa compression.</P>
          <Ul>
            <Li>Portail, accueil : utilisable en 4,5 s au lieu de 10,1 s ; première peinture à 1,9 s ; 445 Ko reçus au lieu de 1 174.</Li>
            <Li>Portail, catalogue : utilisable en 2,4 s au lieu de 10,1 s ; 212 Ko reçus.</Li>
            <Li>Espace professionnel, connexion : utilisable en 2,4 s au lieu de 10,0 s ; 227 Ko reçus.</Li>
          </Ul>
          <H3>Ce qui produit ce résultat</H3>
          <Ul>
            <Li>Chaque page et la mise en page de l'espace professionnel se chargent à la demande (<Code>React.lazy</Code>) ; une page lourde comme l'aide intégrée ne pèse que sur qui l'ouvre.</Li>
            <Li>Le service worker ne précharge que le socle, 364 Ko au lieu de 6,5 Mo. Les autres morceaux entrent au cache à leur premier usage, sous des noms à empreinte, et restent disponibles hors connexion.</Li>
            <Li>nginx compresse le JavaScript, les feuilles de style et le JSON.</Li>
          </Ul>
          <P>Méthode et chiffres : <Code>docs/performance_faible_debit.md</Code> ; script de mesure : <Code>scripts/mesure_faible_debit.py</Code>.</P>
        </>
      ),
    }, {
      id: 'stack', title: 'Stack & Services',
      content: (
        <>
          <H2>Architecture technique</H2>
          <H3>Services Docker</H3>
          <Ul>
            <Li><Code>quadrisigb-api</Code> : fastAPI (Python 3.11), port 8000</Li>
            <Li><Code>quadrisigb-frontend</Code> : react 18 + Vite, servi par Nginx</Li>
            <Li><Code>quadrisigb-db</Code> : mariaDB 10.11</Li>
            <Li><Code>quadrisigb-meili</Code> : Meilisearch 1.x (moteur de recherche)</Li>
            <Li><Code>quadrisigb-adminer</Code> : interface web base de données</Li>
            <Li><Code>quadrisigb-metabase</Code> : metabase, module décisionnel ouvert (optionnel, profil <Code>bi</Code>), branché sur la base en lecture seule via le compte <Code>bi_readonly</Code> limité aux vues analytiques (cf. doc fonctionnelle « Module décisionnel (BI) »)</Li>
          </Ul>
          <H3>Stack frontend</H3>
          <Ul>
            <Li>React 18, TypeScript, Vite</Li>
            <Li>TailwindCSS pour le style</Li>
            <Li>React Router v6, TanStack Query v5 (cache API)</Li>
            <Li>Axios pour les appels HTTP</Li>
            <Li>Lucide React pour les icônes</Li>
          </Ul>
          <H3>Stack backend</H3>
          <Ul>
            <Li>FastAPI avec routeurs modulaires</Li>
            <Li>mysql-connector-python (connexion directe, pas d'ORM)</Li>
            <Li>python-jose pour les JWT, bcrypt pour les mots de passe</Li>
            <Li>pymarc pour le parsing MARC ISO 2709 / MarcXML</Li>
            <Li>meilisearch-python pour l'indexation</Li>
          </Ul>
          <H3>Déploiement (vatanen)</H3>
          <Pre>{`# Build et démarrage
cd /home/olivier/quadrisigb
docker compose build
docker compose up -d --force-recreate

# Logs API
docker logs quadrisigb-api --tail 50

# Réinitialisation DB (⚠ destructif)
docker compose down -v && docker compose up -d`}</Pre>
        </>
      ),
    }],
  },
  {
    id: 'bdd', title: 'Base de données',
    sections: [{
      id: 'schema', title: 'Schéma',
      content: (
        <>
          <H2>Schéma de base de données</H2>
          <H3>Tables notices</H3>
          <Ul>
            <Li><Code>notices</Code> : id, type_doc, statut, created_at, updated_at</Li>
            <Li><Code>zones</Code> : id, notice_id, code (ex: "200"), ind1, ind2, position</Li>
            <Li><Code>sous_zones</Code> : id, zone_id, code (ex: "a"), valeur, position</Li>
            <Li><Code>exemplaires</Code> : id, notice_id, code_barres, cote, localisation, section, statut, pret_possible, réservable, date_acquisition, prix…</Li>
            <Li><Code>notice_relations</Code> : id, parent_id, child_id, type_relation, position (notices analytiques)</Li>
          </Ul>
          <H3>Tables catalogage</H3>
          <Ul>
            <Li><Code>grilles</Code> : id, nom, type_doc, is_default</Li>
            <Li><Code>grille_zones</Code> : id, grille_id, code, position, obligatoire</Li>
            <Li><Code>grille_sous_zones</Code> : id, grille_zone_id, code, position, obligatoire, visible</Li>
            <Li><Code>search_facets</Code> : id, zone_code, sous_zone_code, label, facet_key, position, actif</Li>
          </Ul>
          <H3>Tables usagers</H3>
          <Ul>
            <Li><Code>usagers</Code> : id, numero, type_usager, nom, prénom, raison_sociale, adresse, code_postal, ville, type_abonnement_id, date_inscription, date_expiration, compte_maitre_id, solde_portefeuille…</Li>
            <Li><Code>types_abonnement</Code> : id, nom, type_usager, duree_mois, quota_pret, quota_reservation, tarif, actif</Li>
            <Li><Code>portefeuille_mouvements</Code> : id, usager_id, type (crédit/debit), montant, motif, reference_id, agent_login, created_at</Li>
          </Ul>
          <H3>Tables auth</H3>
          <Ul>
            <Li><Code>utilisateurs</Code> : id, login, email, nom, prénom, password_hash (bcrypt), rôle (admin_general|admin|user), permissions (JSON), actif</Li>
          </Ul>
        </>
      ),
    }],
  },
  {
    id: 'api', title: 'API REST',
    sections: [{
      id: 'endpoints', title: 'Endpoints',
      content: (
        <>
          <H2>API REST : Endpoints</H2>
          <P>Base URL : <Code>/api</Code>. Documentation interactive : <Code>/api/docs</Code> (Swagger UI) · Schéma : <Code>/api/openapi.json</Code>.</P>
          <P>Toutes les routes (sauf <Code>/api/auth/login</Code>, <Code>/api/health</Code> et les routes publiques <Code>/api/public/*</Code>) requièrent une authentification via l'un des deux mécanismes :</P>
          <Ul>
            <Li><strong>Bearer token JWT</strong> : <Code>Authorization: Bearer &lt;token&gt;</Code> (sessions interactives)</Li>
            <Li><strong>Clé API</strong> : <Code>X-API-Key: qsigb_xxx</Code> (intégrations tierces, scripts, automatisations)</Li>
          </Ul>
          <H3>Auth</H3>
          <Pre>{`POST /api/auth/login          # form: username, password → access_token
GET  /api/auth/me             # payload du token courant`}</Pre>
          <H3>Notices</H3>
          <Pre>{`GET    /api/notices                      # liste
POST   /api/notices                      # créer
GET    /api/notices/{id}                 # fiche complète avec zones
PUT    /api/notices/{id}                 # modifier
DELETE /api/notices/{id}                 # supprimer
GET    /api/notices/{id}/unimarc         # UNIMARC brut
POST   /api/notices/batch                # {notice_ids[], action, params}
POST   /api/notices/export               # {notice_ids[], format} → téléchargement MARC
POST   /api/notices/{id}/merge/{other}   # fusion (exemplaires + zones transférés)`}</Pre>
          <H3>Modèles d'exemplaires</H3>
          <Pre>{`GET    /api/exemplaire-templates         # liste
POST   /api/exemplaire-templates         # créer
PUT    /api/exemplaire-templates/{id}    # modifier
DELETE /api/exemplaire-templates/{id}    # supprimer`}</Pre>
          <H3>Exemplaires</H3>
          <Pre>{`GET    /api/notices/{id}/exemplaires
POST   /api/notices/{id}/exemplaires
PUT    /api/exemplaires/{id}
DELETE /api/exemplaires/{id}
GET    /api/exemplaires/search    # q, statut, page, limit`}</Pre>
          <H3>Relations (notices analytiques)</H3>
          <Pre>{`GET    /api/notices/{id}/children     # parties constitutives
GET    /api/notices/{id}/parents      # notices mères
POST   /api/notices/{id}/children     # {child_id, position}
DELETE /api/notices/{id}/relations/{rid}`}</Pre>
          <H3>Images IIIF</H3>
            <Code block>{`GET    /api/notices/{id}/images           # lister les images (inclut contrat)
POST   /api/notices/{id}/images           # upload image (multipart)
PUT    /api/notices/{id}/images/{imgId}   # modifier légende/ordre
DELETE /api/notices/{id}/images/{imgId}   # supprimer
POST   /api/notices/{id}/images/batch     # import ZIP (une notice)
POST   /api/images/batch-multi            # import ZIP multi-notices
GET    /api/iiif/{imgId}/info.json        # IIIF Image Info
GET    /api/iiif/{imgId}/{region}/{size}/{rotation}/{quality}.{fmt}[?watermark=0|1]
GET    /api/iiif/{noticeId}/manifest.json # IIIF Présentation manifest`}</Code>

            <H3>Contrats images</H3>
            <Code block>{`GET    /api/images/{imgId}/contrat                  # contrat d'une image
PUT    /api/images/{imgId}/contrat                  # créer/modifier contrat
DELETE /api/images/{imgId}/contrat                  # supprimer contrat
GET    /api/notices/{id}/contrats-images             # contrats de la notice
POST   /api/notices/{id}/contrats-images/batch       # appliquer en lot
GET    /api/public/images/{imgId}/licence            # info licence (public)`}</Code>

          <H3>Couvertures</H3>
          <Pre>{`GET    /api/cover/{isbn}              # externe (Open Library / Google Books)
GET    /api/cover/notice/{id}        # couverture locale
POST   /api/cover/notice/{id}        # upload image (multipart)
DELETE /api/cover/notice/{id}        # supprimer couverture locale`}</Pre>
          <H3>Étiquettes</H3>
          <Pre>{`POST   /api/etiquettes/pdf            # {exemplaire_ids, format, contenu}
POST   /api/etiquettes/pdf/panier/{id}  # ?format=standard|dos&contenu=...
GET    /api/etiquettes/formats       # formats disponibles`}</Pre>
          <H3>Recherche</H3>
          <Pre>{`GET /api/search?q=&facets[auteur]=&type_doc=&limit=&offset=
GET /api/search/facets         # configuration des facettes
POST /api/search/reindex       # réindexation complète
GET  /api/search/index-status/42  # vérifier si notice 42 est indexée
POST /api/search/reindex/42       # réindexer la notice 42 seule`}</Pre>
          <P>Dans la fiche notice, un indicateur affiche le statut d'indexation. Si la notice n'est pas indexée, un bouton <strong>réindexer</strong> permet de corriger sans relancer l'indexation complète.</P>
          <H3>Usagers</H3>
          <Pre>{`GET    /api/usagers            # liste (q, type_usager, actif, limit, offset)
POST   /api/usagers            # créer
GET    /api/usagers/{id}       # fiche + abonnement + famille
PUT    /api/usagers/{id}       # modifier
DELETE /api/usagers/{id}       # désactiver
POST   /api/usagers/{id}/portefeuille  # {montant, sens: credit|debit}
GET    /api/usagers/{id}/portefeuille         # solde + 50 derniers mouvements
POST   /api/usagers/{id}/portefeuille/credit  # {montant, motif}
POST   /api/usagers/{id}/portefeuille/debit   # {montant, motif}
GET    /api/portefeuille/config               # {actif: boolean}`}</Pre>
          <H3>Circulation</H3>
          <Pre>{`GET  /api/circulation/stats
GET  /api/circulation/prets                              # statut, q, limit
GET  /api/circulation/prets/usager/{id}
GET  /api/circulation/prets/exemplaire/{id}
POST /api/circulation/pret                               # {code_barres, usager_id, site_pret_id}
POST /api/circulation/retour                             # {code_barres, site_retour_id}
POST /api/circulation/prolonger/{pret_id}
POST /api/circulation/prets/{id}/reclamer_retour
POST /api/circulation/prets/{id}/resoudre_reclamation    # {action: retrouve|perdu}
POST /api/circulation/prets/{id}/marquer_perdu           # {montant_remplacement?}
PATCH /api/circulation/prets/{id}/note                   # {note: string|null}
POST /api/circulation/pret/lot                           # {usager_id, codes_barres[], site_id}
GET  /api/transits                                       # site_destination_id, statut
POST /api/transits/{id}/recevoir
GET  /api/reservations
POST /api/reservations
DELETE /api/reservations/{id}`}</Pre>
          <H3>Périodiques</H3>
          <Pre>{`GET    /api/periodiques                          # liste des abonnements
POST   /api/periodiques                          # créer un abonnement
GET    /api/periodiques/{id}                     # fiche complète (abo + numéros)
PUT    /api/periodiques/{id}                     # modifier l'abonnement
POST   /api/periodiques/{id}/recevoir/{num_id}   # réceptionner (+ créer exemplaire si CB)
POST   /api/periodiques/{id}/generer?nb=52       # pré-générer N numéros
POST   /api/periodiques/{id}/renumeroter         # recalculer labels selon pattern actuel
POST   /api/periodiques/{id}/numeros             # ajouter un numéro manuellement
PUT    /api/periodiques/{id}/numeros/{num_id}    # renommer un numéro
DELETE /api/periodiques/{id}/numeros/{num_id}    # supprimer un numéro
PATCH  /api/periodiques/{id}/numeros/{num_id}    # changer le statut
GET    /api/periodiques/{id}/etat_collection     # résumé par statut (rétrocompat)
GET    /api/periodiques/etat-collection/notice/{notice_id}  # cardex structuré
POST   /api/periodiques/etat-collection/recalculer/{notice_id}  # recalculer
PUT    /api/periodiques/etat-collection/{ec_id}  # modifier notes/support
GET    /api/periodiques/frequences               # fréquences disponibles
GET    /api/periodiques/patterns                 # modèles de numérotation`}</Pre>
          <H3>Admin</H3>
          <Pre>{`GET/POST        /api/admin/users
PUT/DELETE      /api/admin/users/{id}
GET/POST        /api/admin/abonnements
PUT/DELETE      /api/admin/abonnements/{id}
GET             /api/reseau/perimetre            # bibliothèques et modes du compte connecté
GET/PUT         /api/reseau/reglages
GET/POST        /api/reseau/cartes-mode(/apercu)
GET/POST        /api/reseau/usagers/{id}/cartes
PUT/DELETE      /api/reseau/cartes/{id}
GET/POST        /api/reseau/abonnements/{id}/tarifs
PUT/DELETE      /api/reseau/tarifs/{id}
GET             /api/reseau/usagers/{id}/tarif
GET/POST        /api/reseau/statuts-exemplaire
PUT/DELETE      /api/reseau/statuts-exemplaire/{famille}/{code}
GET             /api/reseau/code-barres/prochain
GET             /api/reseau/code-barres/ecarts
PUT             /api/admin/api-keys/{id}/perimetre
GET/POST/PUT    /api/admin/grilles
GET/POST        /api/admin/facettes
POST            /api/convert          # conversion de fichier
POST            /api/import/upload    # upload → session_id
POST            /api/import/confirm/{session_id}
POST            /api/admin/anonymiser-circulation  # anonymisation RGPD (> 3 mois)`}</Pre>
          <H3>Journal de circulation</H3>
          <Pre>{`GET  /api/exemplaires/{id}/historique?limit=50   # journal d'un exemplaire`}</Pre>
          <H3>Clés API</H3>
          <Pre>{`GET    /api/admin/api-keys             # liste (sans secret)
POST   /api/admin/api-keys             # {nom, permissions} → retourne la clé en clair UNE fois
PATCH  /api/admin/api-keys/{id}/toggle # activer / désactiver
DELETE /api/admin/api-keys/{id}        # suppression définitive`}</Pre>
          <H3>Catalogue public (sans auth)</H3>
          <Pre>{`GET /api/public/notices          # recherche publique
GET /api/public/notices/{id}    # fiche notice
GET /api/public/reservations    # réservations usager (token portail)
POST /api/public/reservations   # créer réservation
GET /api/public/prets           # prêts usager (token portail)
GET /api/public/horaires        # horaires d'ouverture`}</Pre>
          <H3>SRU (Search/Retrieve via URL) : sans auth</H3>
          <Pre>{`GET /api/sru?operation=explain                              # capacités du serveur
GET /api/sru?operation=searchRetrieve&query=dc.title="mot"  # recherche par titre
GET /api/sru?operation=searchRetrieve&query=dc.creator="nom"&recordSchema=unimarc`}</Pre>
          <H3>OAI-PMH 2.0 (moissonnage de métadonnées) : sans auth</H3>
          <Pre>{`GET /api/oai?verb=Identify                                  # informations du dépôt
GET /api/oai?verb=ListMetadataFormats                       # formats supportes (oai_dc, unimarc)
GET /api/oai?verb=ListSets                                  # groupements (sites, types de doc)
GET /api/oai?verb=ListIdentifiers&metadataPrefix=oai_dc     # en-tetes uniquement
GET /api/oai?verb=ListRecords&metadataPrefix=oai_dc         # notices completes
GET /api/oai?verb=GetRecord&identifier=oai:quadrisigb:notice:1&metadataPrefix=oai_dc`}</Pre>
        </>
      ),
    }],
  },
  {
    id: 'auth', title: 'Authentification',
    sections: [
      {
        id: 'mfa-otp', title: 'MFA : OTP par mail',
        content: (
          <>
            <H2>Double authentification (MFA / OTP par mail)</H2>
            <P>QuadriSIGB peut imposer une étape de vérification supplémentaire après le mot de passe : un code à 6 chiffres à usage unique envoyé par mail. Conforme aux exigences de la <strong>CNIL délibération n°2022-100</strong> et aux marchés publics à confidentialité moyenne ou forte.</P>

            <H3>Activation (paramètres globaux)</H3>
            <P>Aller dans <strong>Administration → Paramètres généraux → section « Sécurité : Double authentification (OTP e-mail) »</strong> : deux interrupteurs (back-office et portail public) et la durée de validité du code. Ces réglages correspondent aux paramètres globaux suivants :</P>
            <Ul>
              <Li><Code>mfa_staff_actif</Code> = <Code>1</Code> : active la MFA sur le back-office SIGB (comptes <Code>utilisateurs</Code>).</Li>
              <Li><Code>mfa_patron_actif</Code> = <Code>1</Code> : active la MFA sur le portail public (comptes <Code>usagers</Code>).</Li>
              <Li><Code>mfa_validity_minutes</Code> : durée de validité d'un code (défaut 10 min).</Li>
            </Ul>
            <P>Les deux peuvent être activés indépendamment selon la sensibilité du périmètre (typiquement : MFA staff dès le départ, MFA patron uniquement sur les fonds patrimoniaux à accès restreint). Permission requise : <Code>parametres</Code> ou admin général.</P>

            <P><strong>Avant d'activer</strong> : vérifier impérativement que le serveur SMTP est configuré (variables d'env <Code>SMTP_HOST</Code>, <Code>SMTP_PORT</Code>, <Code>SMTP_USER</Code>, <Code>SMTP_PASS</Code>, <Code>SMTP_FROM</Code>), et que <strong>tous les comptes actifs ont un email renseigné</strong> dans leur fiche. Sinon le login échoue en 403. Pour tester en isolation : activer <Code>mfa_staff_actif</Code> sur un compte de test, faire un login → vérifier la réception du mail.</P>

            <H3>Workflow utilisateur</H3>
            <Ul>
              <Li>L'usager saisit son identifiant + mot de passe / PIN comme d'habitude.</Li>
              <Li>Le serveur génère un code 6 chiffres, l'envoie à l'adresse mail enregistrée, et renvoie une <Code>session_id</Code> (au lieu du JWT).</Li>
              <Li>L'usager saisit le code reçu dans l'écran de vérification ; le serveur valide et renvoie alors le JWT.</Li>
              <Li>L'adresse mail est <strong>masquée</strong> à l'affichage (<Code>ex***@d***.fr</Code>) : limite la fuite d'info en cas de capture d'écran.</Li>
            </Ul>

            <H3>Sécurité du code</H3>
            <Ul>
              <Li>Code généré via <Code>secrets</Code> (CSPRNG Python).</Li>
              <Li>Stocké en base au format SHA-256 ; le code en clair n'existe qu'en RAM le temps de l'envoi.</Li>
              <Li>Validité par défaut 10 minutes (paramétrable).</Li>
              <Li>5 tentatives maximum par session ; au-delà, la session est bloquée jusqu'à expiration naturelle.</Li>
              <Li>Sessions expirées purgées automatiquement par une tâche planifiée (<Code>purge_expired</Code> au-delà d'1h).</Li>
            </Ul>

            <H3>Pré-requis</H3>
            <Ul>
              <Li>Compte utilisateur disposant d'un <strong>email valide</strong> (sinon login refusé avec MFA actif).</Li>
              <Li>Serveur <strong>SMTP configuré</strong> via les variables d'env <Code>SMTP_HOST</Code>, <Code>SMTP_PORT</Code>, <Code>SMTP_USER</Code>, <Code>SMTP_PASS</Code>, <Code>SMTP_FROM</Code>.</Li>
              <Li>Si SMTP indisponible en dev/staging, le code est journalisé pour ne pas bloquer le test (à proscrire en prod).</Li>
            </Ul>

            <H3>Endpoints</H3>
            <Ul>
              <Li><Code>POST /api/auth/login</Code> : staff : renvoie soit le JWT, soit <Code>&#123;otp_required, session_id, otp_target&#125;</Code></Li>
              <Li><Code>POST /api/auth/verify-otp</Code> : staff : valide le code, renvoie le JWT</Li>
              <Li><Code>POST /api/public/auth/login</Code> : patron : idem</Li>
              <Li><Code>POST /api/public/auth/verify-otp</Code> : patron : idem</Li>
              <Li><Code>POST /api/public/auth/unified-login</Code> : patron/staff combiné : gère aussi le MFA selon le type de compte détecté</Li>
            </Ul>

            <Tip>L'activation du MFA est compatible avec l'OIDC : les utilisateurs qui se connectent via SSO n'ont pas besoin de MFA secondaire (la double authentification est gérée par l'IdP). Le MFA QuadriSIGB ne s'applique qu'aux comptes locaux.</Tip>
          </>
        ),
      },
      {
      id: 'jwt', title: 'JWT & droits',
      content: (
        <>
          <H2>Authentification : Deux mécanismes</H2>
          <P>L'API supporte deux modes d'authentification cumulables. Le serveur détecte automatiquement lequel utiliser.</P>

          <H3>1. Bearer token JWT (sessions interactives)</H3>
          <P>Standard OAuth2 Password Flow, tokens HS256 valides 12h.</P>
          <Pre>{`# Login
POST /api/auth/login
Content-Type: application/x-www-form-urlencoded
Body: username=admin&password=xxx
→ { "access_token": "eyJ...", "token_type": "bearer" }

# Appels authentifiés
GET /api/usagers
Authorization: Bearer eyJ...`}</Pre>

          <H3>2. Clé API (intégrations tierces)</H3>
          <P>Clés longue durée, générées depuis <Badge>Administration → Clés API</Badge>. Pas d'expiration, révocables à tout moment.</P>
          <Pre>{`# Même endpoint, header différent
GET /api/usagers
X-API-Key: qsigb_xxxxxxxxxxxxxxxxxxxx`}</Pre>
          <Tip>Les clés API ont des permissions par module identiques à celles des utilisateurs. Une clé "Circulation seule" ne peut pas accéder au catalogage.</Tip>

          <H3>Payload JWT</H3>
          <Pre>{`{
  "sub": "1",              // id utilisateur
  "login": "admin",
  "role": "admin_general",
  "permissions": {
    "catalogage": true,
    "circulation": true,
    "usagers": true,
    "periodiques": true,
    "rfid": true,
    "parametres": true
  },
  "nom": "Admin",
  "prenom": "Super",
  "exp": 1743600000        // timestamp d'expiration (12h)
}`}</Pre>
          <H3>Flow</H3>
          <Pre>{`# 1. Login
POST /api/auth/login
Content-Type: application/x-www-form-urlencoded
Body: username=admin&password=xxx

# Réponse
{ "access_token": "eyJ...", "token_type": "bearer" }

# 2. Appels authentifiés
GET /api/usagers
Authorization: Bearer eyJ...`}</Pre>
          <H3>Durée de session</H3>
          <P>Les tokens JWT expirent après <strong>12 heures</strong>. À l'expiration, le frontend déconnecte automatiquement l'utilisateur (intercepteur Axios sur les 401). Les clés API n'expirent pas.</P>
          <H3>Réinitialisation de mot de passe (admin)</H3>
          <Pre>{`docker exec quadrisigb-api python3 -c "
import sys; sys.path.insert(0, '/app')
from auth import hash_password
import mysql.connector
h = hash_password('NouveauMotDePasse')
conn = mysql.connector.connect(host='db', database='quadrisigb_db',
                               user='root', password='changeme')
cur = conn.cursor()
cur.execute('UPDATE utilisateurs SET password_hash=%s WHERE login=%s', (h, 'admin'))
conn.commit()
print('OK')
"`}</Pre>
        </>
      ),
    }],
  },
  {
    id: 'marc', title: 'Formats MARC',
    sections: [{
      id: 'marc-formats', title: 'UNIMARC / MARC21 / MarcXML',
      content: (
        <>
          <H2>Formats MARC supportés</H2>
          <H3>UNIMARC ISO 2709 (et Intermarc)</H3>
          <P>Format binaire défini par la norme ISO 2709. Utilisé par la majorité des SIGB français (PMB, Koha-FR, Symphony…). Le parseur utilise <Code>pymarc.MARCReader</Code> avec conversion UTF-8 automatique.</P>
          <H3>MARC21 ISO 2709</H3>
          <P>Format ISO 2709 utilisé dans le monde anglo-saxon. À l'import, les zones MARC21 sont converties en UNIMARC via une table de correspondance. Correspondances clés :</P>
          <Pre>{`MARC21  → UNIMARC
020 $a  → 010 $a  (ISBN)
245 $a  → 200 $a  (Titre)
100 $a  → 700 $a  (Auteur principal)
650 $a  → 606 $a  (Sujet)
260 $c  → 210 $d  (Date)
300 $a  → 215 $a  (Collation)`}</Pre>
          <H3>MarcXML</H3>
          <P>Encodage XML du format MARC (UNIMARC ou MARC21). La détection se fait automatiquement à la présence de la zone 245 (MARC21) ou de son absence (UNIMARC).</P>
          <H3>Dublin Core XML</H3>
          <P>Format simplifié 15 éléments. Supporté en entrée OAI-PMH ou fichier DC simple. À l'import, les éléments DC sont mappés vers les zones UNIMARC correspondantes.</P>
          <Pre>{`DC title       → 200 $a
DC creator     → 700 $a
DC subject     → 606 $a
DC publisher   → 210 $c
DC date        → 210 $d
DC identifier  → 010 $a (ISBN) ou 011 $a (ISSN)`}</Pre>
        </>
      ),
    }],
  },
  {
    id: 'sru', title: 'SRU',
    sections: [{
      id: 'sru-server', title: 'Serveur SRU 1.2',
      content: (
        <>
          <H2>SRU : Search/Retrieve via URL</H2>
          <P>QuadriSIGB expose un serveur <strong>SRU 1.2</strong> (protocole Library of Congress) permettant à tout système externe d'interroger le catalogue via de simples requêtes HTTP GET. Ce protocole est le standard d'interopérabilité entre SIGB.</P>
          <Note>Le point d'accès SRU est <strong>public</strong> (aucune authentification requise). Il est en lecture seule.</Note>

          <H3>Point d'accès</H3>
          <Pre>{`GET /api/sru`}</Pre>

          <H3>Opérations supportées</H3>
          <P><strong>explain</strong> : découverte des capacités du serveur :</P>
          <Pre>{`GET /api/sru?operation=explain`}</Pre>
          <P><strong>searchRetrieve</strong> : recherche dans le catalogue :</P>
          <Pre>{`GET /api/sru?operation=searchRetrieve&query=dc.title="Petit Prince"
GET /api/sru?operation=searchRetrieve&query=dc.creator="Hugo"&maximumRecords=20
GET /api/sru?operation=searchRetrieve&query=dc.identifier="978-2-07-040850-4"
GET /api/sru?operation=searchRetrieve&query=dc.subject="histoire"&recordSchema=unimarc
GET /api/sru?operation=searchRetrieve&query=cql.anywhere="bibliotheque"
GET /api/sru?operation=searchRetrieve&query=roman&startRecord=11&maximumRecords=10`}</Pre>

          <H3>Index CQL supportés</H3>
          <Ul>
            <Li><Code>dc.title</Code> : titre (UNIMARC 200$a)</Li>
            <Li><Code>dc.creator</Code> : auteur (UNIMARC 700$a)</Li>
            <Li><Code>dc.subject</Code> : sujet (UNIMARC 606$a)</Li>
            <Li><Code>dc.identifier</Code> : ISBN (UNIMARC 010$a)</Li>
            <Li><Code>cql.anywhere</Code> : recherche plein texte dans toutes les zones</Li>
          </Ul>
          <P>Une recherche sans préfixe d'index (ex: <Code>query=roman</Code>) est traitée comme <Code>cql.anywhere</Code>.</P>

          <H3>Paramètres</H3>
          <Ul>
            <Li><Code>operation</Code> : <Code>searchRetrieve</Code> ou <Code>explain</Code></Li>
            <Li><Code>query</Code> : chaîne CQL (obligatoire pour searchRetrieve)</Li>
            <Li><Code>maximumRecords</Code> : nombre max de résultats (défaut 10, max 100)</Li>
            <Li><Code>startRecord</Code> : position de départ, 1-indexé (défaut 1)</Li>
            <Li><Code>recordSchema</Code> : <Code>dc</Code> (Dublin Core, défaut) ou <Code>unimarc</Code> (MarcXML)</Li>
          </Ul>

          <H3>Schémas de réponse</H3>
          <P><strong>Dublin Core</strong> (<Code>recordSchema=dc</Code>) : format simplifié 15 éléments, mapping depuis les zones UNIMARC :</P>
          <Pre>{`200$a → title      700$a → creator    606$a → subject
210$d → date       210$c → publisher  010$a → identifier
330$a → description  200$b → type     101$a → language`}</Pre>
          <P><strong>UNIMARC XML</strong> (<Code>recordSchema=unimarc</Code>) : zones MARC complètes au format MarcXML (namespace MARC21/slim).</P>

          <H3>Cas d'usage</H3>
          <Ul>
            <Li>Recherche fédérée depuis un portail de réseau de bibliothèques</Li>
            <Li>Moissonnage de catalogue par un système tiers</Li>
            <Li>Intégration avec des outils de découverte (VuFind, Primo…)</Li>
            <Li>Scripts d'interrogation automatisée du catalogue</Li>
          </Ul>
        </>
      ),
    }],
  },
  {
    id: 'oai-pmh', title: 'OAI-PMH',
    sections: [{
      id: 'oai-pmh-server', title: 'Serveur OAI-PMH 2.0',
      content: (
        <>
          <H2>OAI-PMH : Open Archives Initiative Protocol for Metadata Harvesting</H2>
          <P>QuadriSIGB expose un serveur <strong>OAI-PMH 2.0</strong> permettant le moissonnage incrémental des métadonnées du catalogue. Ce protocole est utilisé par les BDP (bibliothèques départementales), portails de réseau, et agrégateurs pour collecter les notices de multiples SIGB.</P>
          <Note>Le point d'accès OAI-PMH est <strong>public</strong> (aucune authentification requise). Il est en lecture seule.</Note>

          <H3>Point d'accès</H3>
          <Pre>{`GET /api/oai`}</Pre>
          <P>L'opération est déterminée par le paramètre <Code>verb</Code>.</P>

          <H3>Verbes supportés</H3>
          <Ul>
            <Li><Code>Identify</Code> : informations sur le dépôt (nom, URL, version du protocole, date la plus ancienne)</Li>
            <Li><Code>ListMetadataFormats</Code> : formats de métadonnées disponibles (<Code>oai_dc</Code>, <Code>unimarc</Code>)</Li>
            <Li><Code>ListSets</Code> : groupements disponibles (par site : <Code>site:1</Code>, par type : <Code>type:monographie</Code>)</Li>
            <Li><Code>ListIdentifiers</Code> : en-têtes uniquement (identifiant, datestamp, sets) pour un moissonnage léger</Li>
            <Li><Code>ListRecords</Code> : notices complètes avec métadonnées (Dublin Core ou UNIMARC XML)</Li>
            <Li><Code>GetRecord</Code> : une notice par son identifiant OAI</Li>
          </Ul>

          <H3>Exemples de requêtes</H3>
          <Pre>{`GET /api/oai?verb=Identify
GET /api/oai?verb=ListMetadataFormats
GET /api/oai?verb=ListSets
GET /api/oai?verb=ListIdentifiers&metadataPrefix=oai_dc
GET /api/oai?verb=ListRecords&metadataPrefix=oai_dc&from=2026-01-01T00:00:00Z
GET /api/oai?verb=ListRecords&metadataPrefix=unimarc&set=site:1
GET /api/oai?verb=GetRecord&identifier=oai:quadrisigb:notice:123&metadataPrefix=oai_dc`}</Pre>

          <H3>Formats de métadonnées</H3>
          <P><strong>Dublin Core</strong> (<Code>metadataPrefix=oai_dc</Code>) : format simplifié 15 éléments, mapping depuis les zones UNIMARC (même mapping que SRU) :</P>
          <Pre>{`200$a → title      700$a → creator    606$a → subject
210$d → date       210$c → publisher  010$a → identifier
330$a → description  200$b → type     101$a → language`}</Pre>
          <P><strong>UNIMARC XML</strong> (<Code>metadataPrefix=unimarc</Code>) : zones MARC complètes au format MarcXML.</P>

          <H3>Paramètres de filtrage</H3>
          <Ul>
            <Li><Code>from</Code> : date de début (format ISO 8601 : <Code>2026-01-01T00:00:00Z</Code>)</Li>
            <Li><Code>until</Code> : date de fin</Li>
            <Li><Code>set</Code> : filtrer par set (<Code>site:1</Code>, <Code>type:dvd</Code>...)</Li>
            <Li><Code>resumptionToken</Code> : pagination automatique (100 notices par page)</Li>
          </Ul>

          <H3>Identifiants OAI</H3>
          <P>Chaque notice est identifiée par un identifiant unique de la forme : <Code>oai:quadrisigb:notice:{'<id>'}</Code></P>

          <H3>Cas d'usage</H3>
          <Ul>
            <Li>Moissonnage par une BDP pour le catalogue collectif départemental</Li>
            <Li>Alimentation d'un portail de réseau de bibliothèques</Li>
            <Li>Synchronisation avec un outil de découverte (VuFind, Primo...)</Li>
            <Li>Moissonnage incrémental quotidien (paramètres <Code>from</Code>/<Code>until</Code>)</Li>
          </Ul>
        </>
      ),
    },
    {
      id: 'oai-pmh-entites', title: 'Diffusion du modèle entités-relations',
      content: (
        <>
          <H2>Moissonner le catalogue au modèle entités-relations</H2>
          <P>L'entrepôt de moissonnage servait deux formats : les quinze éléments du Dublin Core simple et l'UNIMARC en XML. Un agrégateur qui construit un service au modèle entités-relations recevait donc des notices plates et devait refaire lui-même le travail de projection : c'est-à-dire deviner ce que la bibliothèque sait déjà. Un troisième format s'ajoute, sous le préfixe <Code>bibframe</Code>, qui diffuse l'œuvre, ses réalisations, ses éditions matérielles et les exemplaires détenus, reliés entre eux.</P>

          <H3>Interroger l'entrepôt</H3>
          <Pre>{`GET /api/oai?verb=ListMetadataFormats
GET /api/oai?verb=GetRecord&metadataPrefix=bibframe&identifier=oai:quadrisigb:notice:42
GET /api/oai?verb=ListRecords&metadataPrefix=bibframe&from=2026-01-01
GET /api/oai?verb=ListIdentifiers&metadataPrefix=bibframe&set=site:2`}</Pre>
          <P>Le format est annoncé par <Code>ListMetadataFormats</Code> au même titre que les deux autres, avec son espace de noms <Code>http://id.loc.gov/ontologies/bibframe/</Code> et son schéma. Il est accepté par les quatre verbes qui prennent un préfixe, se combine avec la sélection par ensemble comme avec le moissonnage incrémental par dates, et se pagine par jeton de reprise. Un préfixe inconnu reçoit toujours l'erreur <Code>cannotDisseminateFormat</Code> exigée par le protocole.</P>

          <H3>Ce que contient un enregistrement</H3>
          <Ul>
            <Li><strong>L'œuvre</strong> : le texte lui-même, identifié par le titre uniforme quand la notice en porte un, par le titre propre sinon, et par le point d'accès auteur.</Li>
            <Li><strong>La réalisation</strong> : la langue du texte et, quand la zone <Code>101</Code> porte une langue d'origine différente, la mention de traduction.</Li>
            <Li><strong>L'édition matérielle</strong> : le titre propre, la mention d'édition, le lieu, l'éditeur, l'année, l'ISBN, la description matérielle.</Li>
            <Li><strong>Les exemplaires</strong> : cote, code à barres et bibliothèque détentrice, ce qui rend l'enregistrement exploitable par un catalogue collectif.</Li>
          </Ul>
          <P>La projection est celle du service d'export notice par notice : l'entrepôt ne réinvente pas un second modèle, il diffuse celui que le catalogue produit déjà. Ce qui n'est pas dans la notice n'est pas inventé. Une notice qui ne distingue pas la traduction de l'original ne produit qu'une réalisation et non deux, parce qu'une entité devinée se propagerait ensuite dans le web de données, où plus personne ne pourrait la corriger.</P>

          <H3>L'adresse des entités</H3>
          <P>Chaque entité porte une adresse construite sur la racine <Code>&#123;adresse publique du portail&#125;/entites</Code>, suivie du type d'entité et de sa clé : par exemple <Code>https://catalogue.maville.fr/entites/oeuvre/w366689a7dc4b1a87</Code>. Ces adresses sont destinées à être citées et suivies : elles doivent porter le domaine de l'établissement et non une valeur d'exemple.</P>
          <P>L'adresse publique du portail se saisit dans <Badge>Administration → Paramètres</Badge>, section <strong>Identité du réseau</strong>. Tant qu'elle n'est pas renseignée, l'entrepôt retombe sur l'adresse par laquelle il a été appelé, ce qui reste juste pour un moissonneur mais ne survit pas à un changement de nom de domaine. C'est le premier réglage à faire avant d'ouvrir l'entrepôt à un agrégateur.</P>
          <P>La clé d'œuvre qui figure dans ces adresses est celle du regroupement par œuvre : les règles réglées dans <Badge>Administration → Regroupement par œuvre</Badge> gouvernent donc aussi ce que l'entrepôt diffuse. Changer une règle change les adresses des œuvres : c'est voulu, puisque la clé nomme un rapprochement, mais c'est une décision à prendre avant qu'un agrégateur ne les ait référencées.</P>
          <Note>Les trois formats coexistent sans arbitrage : un moissonneur qui ne connaît que le Dublin Core continue de recevoir ce qu'il recevait, tandis que l'UNIMARC reste le format de référence pour un transfert entre systèmes de gestion de bibliothèque. Le format entités-relations s'adresse aux services de découverte et aux catalogues collectifs qui travaillent déjà sur ce modèle.</Note>
        </>
      ),
    },
    {
      id: 'oai-pmh-suppressions', title: 'Exposition des suppressions',
      content: (
        <>
          <H2>Exposition des suppressions par l'entrepôt OAI-PMH</H2>
          <P>Un moissonneur revient chaque nuit demander « qu'est-ce qui a changé depuis hier ? ». Sans exposition des suppressions, il apprend les créations et les corrections, mais jamais les disparitions : les notices supprimées ici restent indéfiniment dans son catalogue, et les lecteurs du portail de réseau continuent de trouver des documents qui n'existent plus. QuadriSIGB annonce donc ses suppressions dans les mêmes réponses que ses nouveautés.</P>

          <H3>Ce que reçoit le moissonneur</H3>
          <P>Une notice supprimée apparaît dans <Code>ListIdentifiers</Code> et <Code>ListRecords</Code> sous la forme d'un en-tête portant l'attribut <Code>status="deleted"</Code>, sans partie métadonnées, comme le protocole l'exige :</P>
          <Pre>{`<record>
  <header status="deleted">
    <identifier>oai:quadrisigb:notice:1842</identifier>
    <datestamp>2026-07-14T09:12:03Z</datestamp>
    <setSpec>site:2</setSpec>
    <setSpec>type:monographie</setSpec>
  </header>
</record>`}</Pre>
          <P>Le verbe <Code>GetRecord</Code> répond de la même façon sur l'identifiant d'une notice disparue : un en-tête de suppression, et non une erreur <Code>idDoesNotExist</Code>. Un identifiant que l'entrepôt a connu reste un identifiant qu'il reconnaît.</P>
          <P>Le verbe <Code>Identify</Code> déclare <Code>{'<deletedRecord>persistent</deletedRecord>'}</Code>, ce qui engage l'établissement : les traces de suppression sont conservées sans limite de durée, un moissonneur absent depuis deux ans peut se remettre à jour d'un seul passage.</P>

          <H3>Activation et réglage</H3>
          <P>Il n'y a rien à activer et rien à programmer. La table qui porte les traces est créée au démarrage de l'application par la migration automatique du schéma, et l'entrepôt s'en sert dès la première suppression. Le point d'accès reste <Code>/api/oai</Code>, public et en lecture seule.</P>
          <P>Pour vérifier en une minute que l'exposition fonctionne, supprimer une notice de test depuis <Badge>Catalogue → Catalogage</Badge>, puis appeler :</P>
          <Pre>{`GET /api/oai?verb=Identify
GET /api/oai?verb=ListIdentifiers&metadataPrefix=oai_dc&from=2026-07-01T00:00:00Z
GET /api/oai?verb=GetRecord&identifier=oai:quadrisigb:notice:1842&metadataPrefix=oai_dc`}</Pre>
          <P>La première requête doit annoncer <Code>persistent</Code>, la deuxième faire apparaître l'en-tête barré du <Code>status="deleted"</Code>.</P>

          <H3>Suppressions par bibliothèque et par type</H3>
          <P>Les sets fonctionnent aussi pour les suppressions. Un moissonneur abonné à <Code>set=site:2</Code> reçoit les suppressions des notices qui étaient exemplarisées dans cette bibliothèque, et elles seules. Il reçoit également les notices qui ont <strong>quitté</strong> cette bibliothèque parce que leur dernier exemplaire y a été supprimé, même si la notice vit toujours ailleurs dans le réseau : de son point de vue, le document a bien disparu du périmètre qu'il moissonne. Le set <Code>type:periodique</Code> fonctionne de la même manière, le type de document étant conservé dans la trace.</P>

          <H3>Ce qui alimente la liste</H3>
          <Ul>
            <Li>Suppression d'une notice depuis la fiche ou depuis un panier, définitive comme logique.</Li>
            <Li>Notice absorbée par une fusion de doublons.</Li>
            <Li>Notice devenue orpheline après la suppression de son dernier exemplaire, quand l'agent demande de la supprimer avec lui.</Li>
            <Li>Titre retiré d'un bouquet de ressources électroniques par le fournisseur.</Li>
            <Li>Suppression d'exemplaire, exposée dans le set de la bibliothèque concernée.</Li>
          </Ul>
          <P>Une notice supprimée puis rétablie cesse d'être annoncée comme supprimée dès sa remise en service : la trace de restauration suffit, il n'y a rien à effacer.</P>

          <H3>Les pièges</H3>
          <Note>Les suppressions <strong>antérieures</strong> à la mise en service de cette fonction ne sont pas toutes connues. Les notices restées en statut supprimé ont reçu une trace rétroactive lors de la migration, datée de leur dernière modification ; celles qui avaient été effacées définitivement sont hors d'atteinte. Un moissonneur déjà en place gagne à faire un moissonnage complet une fois, après la mise en service.</Note>
          <Note>Ne jamais purger la table des traces de suppression. Cette conservation est ce que déclare <Code>deletedRecord=persistent</Code> ; une purge obligerait à repasser la déclaration à <Code>transient</Code>, et les moissonneurs devraient alors recharger le catalogue entier à intervalles réguliers.</Note>
          <Note>Un premier moissonnage sans paramètre <Code>from</Code> renvoie aussi les suppressions déjà connues. C'est sans conséquence pour un moissonneur qui découvre l'entrepôt, mais cela explique un écart entre le nombre d'en-têtes reçus et le nombre de notices vivantes annoncé par le catalogue.</Note>
          <Tip>Pour savoir qui a supprimé une notice et quand, ouvrir <Badge>Catalogue → Historique du catalogue</Badge>, choisir l'action <strong>Suppression</strong> et la période. C'est la même trace qui alimente l'entrepôt et cet écran.</Tip>
        </>
      ),
    },
    {
      id: 'oai-pmh-harvest', title: 'Moissonnage entrant (client OAI)',
      content: (
        <>
          <H2>Moissonneur OAI-PMH : ingestion de sources distantes</H2>
          <P>En complément du serveur OAI (qui <em>expose</em> le catalogue), QuadriSIGB embarque un <strong>moissonneur</strong> qui <em>récupère</em> des notices depuis des entrepôts OAI-PMH distants (autre bibliothèque, BDP, agrégateur, dépôt patrimonial) et les insère dans le catalogue.</P>

          <H3>Fonctionnement</H3>
          <Ul>
            <Li>Verbe <Code>ListRecords</Code> avec pagination automatique par <Code>resumptionToken</Code> (jusqu'à épuisement).</Li>
            <Li>Format <Code>oai_dc</Code> (Dublin Core, obligatoire dans la norme OAI : fonctionne avec tout entrepôt) ou <Code>marcxml</Code>.</Li>
            <Li>Mapping vers les zones UNIMARC via les mêmes parseurs que l'import manuel de notices.</Li>
            <Li><strong>Dédoublonnage par ISBN</strong> : une notice déjà présente (zone 010$a) est ignorée.</Li>
            <Li>Indexation Meilisearch immédiate des notices insérées.</Li>
            <Li>Moissonnage <strong>incrémental</strong> possible via une date de départ (<Code>from</Code>).</Li>
          </Ul>

          <H3>Activation</H3>
          <Note>Page <Badge>Administration → Sources OAI moissonnées</Badge> (permission de module <Code>catalogage</Code>). Y déclarer une source : nom, URL de base OAI, format (<Code>oai_dc</Code> par défaut), set éventuel, date de départ, et fréquence automatique en jours (<Code>0</Code> = manuel uniquement). Le bouton <strong>Moissonner</strong> déclenche une récupération immédiate ; les sources actives à fréquence non nulle sont moissonnées chaque nuit (5h00) par le planificateur.</Note>

          <H3>API</H3>
          <Pre>{`GET    /api/oai-sources                 # lister les sources déclarées
POST   /api/oai-sources                 # déclarer une source
PUT    /api/oai-sources/{id}            # modifier
DELETE /api/oai-sources/{id}            # supprimer
POST   /api/oai-sources/{id}/moissonner # déclencher le moissonnage`}</Pre>
        </>
      ),
    }],
  },
  {
    id: 'ocr-alto', title: 'OCR & ALTO',
    sections: [{
      id: 'ocr-tech', title: 'Module OCR (Tesseract + ocrmypdf)',
      content: (
        <>
          <H2>Module OCR : architecture technique</H2>
          <P>QuadriSIGB intègre un pipeline OCR complet basé sur <strong>Tesseract 5</strong> (via <Code>ocrmypdf</Code> pour les PDF et <Code>pytesseract</Code> pour les images isolées). Les sorties sont indexées dans un index Meilisearch dédié (<Code>ocr_words</Code>) pour la recherche plein texte avec coordonnées.</P>

          <H3>Stack</H3>
          <Ul>
            <Li><Code>tesseract-ocr</Code> 5.x avec langpacks <Code>fra</Code>, <Code>frk</Code> (fraktur), <Code>eng</Code> : installés dans l'image Docker API</Li>
            <Li><Code>ocrmypdf</Code> ≥ 16.0 (PDF → PDF/A + sidecar ALTO XML)</Li>
            <Li><Code>pytesseract</Code> ≥ 0.3.10 (<Code>image_to_alto_xml()</Code>)</Li>
            <Li><Code>poppler-utils</Code> (<Code>pdftotext -bbox-layout</Code> pour détection « déjà OCRisé » + fallback ALTO sans repasser Tesseract)</Li>
            <Li><Code>lxml</Code> pour parsing ALTO v3 / v4</Li>
            <Li>Index Meilisearch <Code>ocr_words</Code> séparé de l'index <Code>notices</Code></Li>
          </Ul>

          <H3>Modèle de données</H3>
          <P>Colonnes ajoutées à <Code>notice_images</Code> : <Code>ocr_status</Code> (none, processing, done, failed), <Code>ocr_alto_path</Code>, <Code>ocr_lang</Code>, <Code>ocr_words_count</Code>, <Code>ocr_at</Code>, <Code>ocr_error</Code>.</P>
          <P>Document Meilisearch <Code>ocr_words</Code> : <Code>id (notice_image_id:page:seq)</Code>, <Code>notice_image_id</Code>, <Code>notice_id</Code>, <Code>page</Code>, <Code>text</Code>, <Code>x/y/w/h</Code>, <Code>line_id</Code>, <Code>lang</Code>. <Code>searchableAttributes</Code> : <Code>text</Code>. <Code>filterableAttributes</Code> : <Code>notice_id</Code>, <Code>notice_image_id</Code>, <Code>page</Code>, <Code>lang</Code>.</P>

          <H3>Endpoints</H3>
          <Ul>
            <Li><Code>POST /api/ocr/run/&#123;notice_image_id&#125;?sync=false&lang=fra+frk</Code> : lance l'OCR (sync ou async)</Li>
            <Li><Code>POST /api/ocr/bulk</Code> : enfile un lot <Code>&#123;notice_image_ids: [...]&#125;</Code></Li>
            <Li><Code>GET /api/ocr/status/&#123;notice_image_id&#125;</Code> : statut courant</Li>
            <Li><Code>GET /api/ocr/alto/&#123;notice_image_id&#125;</Code> : export ALTO XML brut</Li>
            <Li><Code>GET /api/public/ocr/search?q=&hellip;</Code> : recherche plein texte avec surlignage</Li>
            <Li><Code>GET /api/public/notices/&#123;id&#125;/ocr-hits?q=&hellip;</Code> : bbox prêtes à overlay côté visionneuse</Li>
          </Ul>

          <H3>Exécution asynchrone</H3>
          <P>Un <Code>ThreadPoolExecutor</Code> dédié (2 workers) traite les jobs OCR sans bloquer l'API. Chaque job obtient une connexion DB propre via <Code>get_db_connection()</Code>. Les erreurs sont enregistrées dans <Code>notice_images.ocr_error</Code> et journalisées.</P>

          <H3>Standards</H3>
          <Ul>
            <Li><strong>ALTO v4</strong> (Library of Congress) : format de sortie par défaut, compatible avec Veridian, Goobi-Viewer, IIIF Search API, etc.</Li>
            <Li>Coordonnées en pixels image (compatible OpenSeadragon overlay <Code>tiledImage.imageToViewportCoordinates</Code>).</Li>
            <Li><strong>IIIF Image API 3.0</strong> sert les images sources (<Code>iiif_router</Code>) → cohérence avec la visionneuse OSD.</Li>
          </Ul>

          <Tip>Pour ajouter une langue OCR : installer <Code>tesseract-ocr-XXX</Code> dans le Dockerfile, redéployer, et passer <Code>?lang=fra+XXX</Code> à l'endpoint de run.</Tip>
        </>
      ),
    }],
  },
  {
    id: 'ead', title: 'EAD3',
    sections: [{
      id: 'ead-export-tech', title: 'Export EAD3 : archi technique',
      content: (
        <>
          <H2>Export EAD3 : architecture technique</H2>
          <P>Module d'export <strong>EAD3</strong> (Encoded Archival Description, version 3 : 2015) à partir des notices UNIMARC de QuadriSIGB. Schéma officiel : <Code>http://ead3.archivists.org/schema/</Code>.</P>

          <H3>Stack</H3>
          <Ul>
            <Li><Code>lxml</Code> ≥ 5.0 : construction et sérialisation XML avec espaces de noms</Li>
            <Li>Namespaces déclarés : <Code>ead3</Code> (défaut) + <Code>xlink</Code> pour les <Code>&lt;dao&gt;</Code></Li>
            <Li>Module : <Code>api/services/ead_export.py</Code> ; routeur : <Code>api/routers/ead_router.py</Code></Li>
          </Ul>

          <H3>Structure produite</H3>
          <Ul>
            <Li><Code>&lt;ead&gt;</Code> racine</Li>
            <Li><Code>&lt;control&gt;</Code> : recordid, filedesc (titlestmt, publicationstmt), maintenancestatus, maintenanceagency, languagedeclaration, maintenancehistory</Li>
            <Li><Code>&lt;archdesc level="..."&gt;</Code> : did (unitid, unittitle, repository), dsc</Li>
            <Li><Code>&lt;dsc&gt;</Code> : 1 <Code>&lt;c&gt;</Code> par notice exportée</Li>
          </Ul>

          <H3>Mapping UNIMARC → EAD3</H3>
          <Ul>
            <Li>200$a (+ $e sous-titre) → <Code>unittitle</Code></Li>
            <Li>010$a / 001$a / id notice → <Code>unitid</Code></Li>
            <Li>210$d ou 100$a (positions date) → <Code>unitdate</Code></Li>
            <Li>700 / 701 / 702 (auteurs pers. phys.) → <Code>origination/persname/part</Code> (avec <Code>localtype="surname|forename"</Code>)</Li>
            <Li>710 (auteur collectivité) → <Code>origination/corpname/part</Code></Li>
            <Li>215$a $c $d $e → <Code>physdesc</Code> (joint par <Code> ; </Code>)</Li>
            <Li>101$a → <Code>langmaterial/language[@langcode]</Code> (normalisé ISO 639-2/B : fre, eng, ger, lat&hellip;)</Li>
            <Li>856$u → <Code>dao[@xlink:href]</Code> avec <Code>xlink:title</Code> depuis 856$y/$z</Li>
            <Li>330$a → <Code>scopecontent/p</Code></Li>
            <Li>600 → <Code>controlaccess/persname/part</Code></Li>
            <Li>606 / 610 → <Code>controlaccess/subject/part</Code></Li>
            <Li>607 → <Code>controlaccess/geogname/part</Code></Li>
          </Ul>

          <H3>Endpoints</H3>
          <Ul>
            <Li><Code>GET /api/ead/export?panier_id=&hellip;&title=&hellip;&agency_code=&hellip;</Code> : export filtré (panier, type_doc, site_id)</Li>
            <Li><Code>POST /api/ead/export/notices</Code> : body <Code>&#123;notice_ids:[&hellip;], title, agency_code, &hellip;&#125;</Code></Li>
          </Ul>

          <H3>Niveau archivistique</H3>
          <P>Le paramètre <Code>fonds_level</Code> accepte les valeurs EAD3 : <Code>fonds</Code>, <Code>collection</Code>, <Code>recordgrp</Code>, <Code>series</Code>, <Code>subfonds</Code>, <Code>subgrp</Code>, <Code>subseries</Code>, <Code>file</Code>, <Code>item</Code>, <Code>otherlevel</Code>. Le niveau de chaque composant <Code>&lt;c&gt;</Code> est dérivé du <Code>type_doc</Code> UNIMARC (manuscrit/carte/monographie → item ; périodique → séries).</P>

          <Tip>Pour valider un export EAD3 : utiliser le schéma XSD officiel <Code>https://github.com/SAA-SDT/EAD3</Code> avec <Code>xmllint --schema ead3.xsd fonds.ead.xml --noout</Code>. La sortie de QuadriSIGB est conforme par construction (ordre des éléments dans <Code>&lt;control&gt;</Code> et <Code>&lt;did&gt;</Code> respecté).</Tip>
        </>
      ),
    },
    {
      id: 'ead-import', title: 'Import EAD : fonds patrimoniaux',
      content: (
        <>
          <H2>Import EAD : instruments de recherche archivistiques</H2>
          <P>QuadriSIGB importe les <strong>instruments de recherche EAD</strong> produits par un outil tiers (typiquement <strong>Tapir</strong>, BnF) pour les <strong>indexer</strong>, les rendre <strong>cherchables</strong> et les <strong>afficher</strong> dans un module patrimonial du portail. Le périmètre est volontairement l'<em>import</em> : la production/édition de l'EAD reste assurée par l'outil archivistique d'origine.</P>

          <H3>Formats pris en charge</H3>
          <Ul>
            <Li><strong>EAD3</strong> (<Code>http://ead3.archivists.org/schema/</Code>) : composants <Code>&lt;c level="…"&gt;</Code> imbriqués.</Li>
            <Li><strong>EAD 2002</strong> (<Code>urn:isbn:1-931666-22-9</Code>) : composants numérotés <Code>&lt;c01&gt;…&lt;c12&gt;</Code> ou <Code>&lt;c level&gt;</Code> (format usuel de Tapir).</Li>
            <Li>EAD sans espace de noms également toléré (le parseur raisonne sur le nom local des balises).</Li>
          </Ul>

          <H3>Importer un fonds</H3>
          <P>Page <Badge>Administration → Fonds patrimoniaux (EAD)</Badge> (permission catalogage) :</P>
          <Ul>
            <Li>Déposer un <strong>fichier .xml</strong> EAD, ou indiquer une <strong>URL</strong>.</Li>
            <Li>L'import lit les métadonnées de l'instrument (EAD ID, titre, repository) et reconstruit la <strong>hiérarchie complète</strong> des composants (fonds → séries → sous-séries → pièces).</Li>
            <Li>Pour chaque composant sont extraits : cote (<Code>unitid</Code>), intitulé (<Code>unittitle</Code>), dates (<Code>unitdate</Code>), description matérielle (<Code>physdesc</Code>), présentation du contenu (<Code>scopecontent</Code>) et le lien vers la ressource numérisée (<Code>&lt;dao&gt;</Code> → IIIF/visionneuse).</Li>
          </Ul>

          <H3>Recherche et affichage dans le portail</H3>
          <Ul>
            <Li>Bouton <strong>Activer</strong> le « module patrimonial public » (paramètre <Code>ead_public_actif</Code>, désactivé par défaut).</Li>
            <Li>Page publique <Code>/patrimoine</Code> : recherche plein texte (intitulé, cote, contenu) dans tous les fonds importés, puis affichage de l'instrument de recherche sous forme d'<strong>arborescence</strong> avec liens vers les documents numérisés. Ajoutable au menu du portail via <Badge>Pages &amp; menu</Badge>.</Li>
          </Ul>

          <H3>Endpoints &amp; technique</H3>
          <Ul>
            <Li><Code>POST /api/ead/import</Code> (fichier ou <Code>?url=</Code>) · <Code>GET /api/ead/fonds</Code> · <Code>DELETE /api/ead/fonds/&#123;id&#125;</Code> · <Code>GET/POST /api/ead/status|config</Code> (admin catalogage).</Li>
            <Li><Code>GET /api/ead/public/recherche?q=</Code> · <Code>GET /api/ead/public/fonds/&#123;id&#125;</Code> (gardés par <Code>ead_public_actif</Code>).</Li>
            <Li>Parseur <Code>api/services/ead_import.py</Code> ; stockage tables <Code>ead_fonds</Code> / <Code>ead_composants</Code> (index <Code>FULLTEXT</Code> sur intitulé/cote/contenu). Parsing XML durci (pas de résolution d'entités ni d'accès réseau → protection XXE).</Li>
          </Ul>

          <Note>L'extension de la recherche au <strong>CCFr</strong> (Catalogue collectif de France) est un point distinct du elle s'appuie sur les accès standardisés du CCFr et se paramètre au déploiement.</Note>
        </>
      ),
    }],
  },
  {
    id: 'clip', title: 'CLIP (recherche visuelle)',
    sections: [{
      id: 'clip-tech', title: 'Module CLIP : archi technique',
      content: (
        <>
          <H2>Module CLIP : architecture technique</H2>
          <P>Moteur de recherche visuelle on-premise basé sur le modèle <strong>CLIP</strong> (Contrastive Language-Image Pre-training). Permet image-to-image (image inversée) et text-to-image (recherche par description) dans un même espace d'embeddings 512D.</P>

          <H3>Stack</H3>
          <Ul>
            <Li><Code>sentence-transformers</Code> : wrapper qui charge le modèle CLIP via Hugging Face</Li>
            <Li>Modèle <Code>clip-ViT-B-32-multilingual-v1</Code> (encoder image ViT-B/32 + encoder texte multilingue projetés dans le même espace 512D)</Li>
            <Li><Code>faiss-cpu</Code> : <Code>IndexFlatIP</Code> (similarité cosinus sur vecteurs unitaires)</Li>
            <Li><Code>Pillow</Code> : décodage des images uploadées</Li>
            <Li>Index persistant : <Code>/app/data/clip/faiss.index</Code> + <Code>id_map.json</Code> (mapping position FAISS → notice_image_id)</Li>
            <Li>Modèle pré-téléchargé dans l'image Docker → boot rapide en prod</Li>
          </Ul>

          <H3>Hooks</H3>
          <Ul>
            <Li><strong>Upload d'image</strong> (<Code>POST /api/notices/&#123;id&#125;/images</Code>) → <Code>clip_search.index_image_async()</Code> en best-effort (ne bloque pas la réponse)</Li>
            <Li><strong>Boot de l'API</strong> (lifespan startup) → <Code>clip_search.load_index()</Code> charge l'index existant en RAM</Li>
            <Li><strong>Réindexation manuelle</strong> via <Code>POST /api/clip/reindex</Code> (admin) : parcourt <Code>notice_images</Code> où <Code>mime_type LIKE 'image/%'</Code></Li>
          </Ul>

          <H3>Endpoints</H3>
          <Ul>
            <Li><Code>POST /api/public/clip/search/by-image</Code> (multipart, fichier image) : retourne top-k voisins</Li>
            <Li><Code>GET /api/public/clip/search/by-text?q=...&k=20</Code> : text-to-image multilingue</Li>
            <Li><Code>POST /api/clip/reindex?max_count=...</Code> (admin) : backfill du fonds</Li>
            <Li><Code>POST /api/clip/index/&#123;id&#125;</Code> (admin) : réindexation ciblée</Li>
            <Li><Code>DELETE /api/clip/index/&#123;id&#125;</Code> (admin) : suppression de l'index</Li>
          </Ul>

          <H3>Souveraineté</H3>
          <P>Tout fonctionne en local : aucun appel sortant vers OpenAI, Google ou autres services tiers. Le modèle est chargé une fois en mémoire (~600 Mo RAM) et sert toutes les requêtes. Compatible avec un hébergement à confidentialité forte (ANSSI, marchés publics sensibles, fonds patrimoniaux non diffusables).</P>

          <H3>Limites de l'IndexFlatIP</H3>
          <P><Code>IndexFlatIP</Code> calcule la similarité exhaustivement (O(n)) : parfait jusqu'à ~100 k images, devient lent au-delà. Si le fonds dépasse, migrer vers <Code>IndexHNSWFlat</Code> ou <Code>IndexIVFFlat</Code> (FAISS supporte ces variantes sans changer le code applicatif).</P>

          <Tip>Pour brancher CLIP sur un fonds existant : déployer la nouvelle version, puis <Code>POST /api/clip/reindex?max_count=100</Code> pour valider sur un échantillon, puis sans <Code>max_count</Code> pour le backfill complet en heures creuses.</Tip>
        </>
      ),
    }],
  },
  {
    id: 'api-publique', title: 'API publique',
    sections: [{
      id: 'api-rest', title: 'API REST',
      content: (
        <>
          <H2>API REST publique</H2>
          <P>QuadriSIGB expose une <strong>API REST complète et documentée</strong>, accessible à tout système tiers autorisé : portail usager, application mobile, script d'import/export, connecteur RH, borne de consultation…</P>

          <H3>Documentation interactive</H3>
          <Ul>
            <Li><strong>Swagger UI</strong> : <Code>/api/docs</Code> : interface interactive pour tester les endpoints</Li>
            <Li><strong>ReDoc</strong> : <Code>/api/redoc</Code> : documentation lisible et navigable</Li>
            <Li><strong>OpenAPI JSON</strong> : <Code>/api/openapi.json</Code> : schéma machine pour générer des clients</Li>
          </Ul>

          <H3>Authentification</H3>
          <P>Deux méthodes sont supportées :</P>
          <Ul>
            <Li><strong>Bearer token</strong> : pour les sessions interactives. Obtenu via <Code>POST /api/auth/login</Code></Li>
            <Li><strong>{"Clé API (X-API-Key)"}</strong> : pour les intégrations permanentes. Générée depuis <Badge>Administration → Clés API</Badge></Li>
          </Ul>

          <H3>Principaux endpoints</H3>
          <Ul>
            <Li><strong>Catalogue</strong> : recherche full-text, CRUD notices et exemplaires, import/export</Li>
            <Li><strong>Circulation</strong> : prêt, retour, prolongation, réservations, transit</Li>
            <Li><strong>Usagers</strong> : inscription, recherche, abonnements, historique</Li>
            <Li><strong>Statistiques</strong> : dashboard, rapports, analyse croisée</Li>
            <Li><strong>Site public</strong> : catalogue, Mon compte, réservation (sans auth staff)</Li>
          </Ul>

          <H3>Interopérabilité normalisée</H3>
          <Ul>
            <Li><strong>SRU</strong> : <Code>/api/sru</Code> : search/Retrieve via URL, compatible Z39.50</Li>
            <Li><strong>OAI-PMH</strong> : <Code>/api/oai</Code> : moissonnage de métadonnées (Dublin Core, UNIMARC)</Li>
            <Li><strong>IIIF</strong> : <Code>/api/iiif</Code> : image API pour les documents numérisés</Li>
            <Li><strong>SIP2</strong> : serveur SIP2 intégré pour les automates de prêt</Li>
          </Ul>

          <Tip>{"L'API est auto-documentée : chaque endpoint porte un résumé et une description. Ouvrez /api/docs dans un navigateur pour explorer l'intégralité des 379 endpoints disponibles."}</Tip>
        </>
      ),
    }],
  },
  {
    id: 'rfid', title: 'RFID',
    sections: [{
      id: 'bibliotheca', title: 'Bibliotheca staffConnect',
      content: (
        <>
          <H2>RFID : Bibliotheca staffConnect link</H2>
          <P>L'intégration RFID repose sur l'API REST locale fournie par le logiciel <strong>Bibliotheca staffConnect link</strong> (v1.31.005), à installer sur chaque poste bibliothécaire équipé d'une platine. Le module est disponible via <strong>Circulation &gt; Platine RFID</strong> et se configure dans <strong>Administration &gt; RFID</strong>.</P>
          <H3>Prérequis par poste</H3>
          <Ul>
            <Li>Installer <strong>staffConnect link v1.31.005</strong> (fourni par Bibliotheca)</Li>
            <Li>Connecter la platine RFID USB</Li>
            <Li>Lancer le service (icône barre des tâches) : vérifié via <strong>Admin &gt; RFID &gt; IsOnline</strong></Li>
          </Ul>
          <H3>Service local</H3>
          <P>Le service écoute en local sur :</P>
          <Pre>{`http://localhost:21645/TagService/Web/`}</Pre>
          <H3>Endpoints principaux</H3>
          <Pre>{`# État de la platine
GET  ConnectReader          # connexion au lecteur
GET  IsConnected            # bool
GET  IsOnline               # bool
POST DisconnectReader

# Lecture des tags posés sur la platine
GET  GetItems               # → [{Id: "cote-barres", Tags: [{Id: "UID-RFID"}]}]

# Sécurisation antivol
POST SetTagSecurity         # {tagId, isSecured: true|false}

# Écriture d'un tag
POST WriteTag               # {tag: {Id, TagFormat, Type, Fields}}`}</Pre>
          <H3>Formats de tags supportés</H3>
          <Ul>
            <Li><Code>768</Code> : ISO Object (recommandé, standard international)</Li>
            <Li><Code>769</Code> : ISO Fixed</Li>
            <Li><Code>640</Code> : danish Model</Li>
            <Li><Code>3</Code> / <Code>4</Code> : 3M Numeric / Alphanumeric</Li>
          </Ul>
          <H3>Workflow prêt avec RFID</H3>
          <Ul>
            <Li>Poser le document sur la platine → <Code>GetItems</Code> retourne le code-barres</Li>
            <Li>Vérification de l'exemplaire et de l'usager via l'API QuadriSIGB</Li>
            <Li>Enregistrement du prêt → <Code>SetTagSecurity(tagId, false)</Code> pour désarmer</Li>
            <Li>Au retour → <Code>SetTagSecurity(tagId, true)</Code> pour réarmer</Li>
          </Ul>
          <Tip>Les automates de prêt (SIP2) seront supportés en v2. La configuration stunnel sera gérée depuis Administration &gt; RFID.</Tip>
        </>
      ),
    }],
  },
  {
    id: 'impression', title: 'Impression directe',
    sections: [{
      id: 'qz-tray', title: 'QZ Tray (autoprint)',
      content: (
        <>
          <H2>Impression directe : QZ Tray</H2>
          <P>Par défaut, l'impression des tickets (réservation, prêt, retour) ouvre le dialogue d'impression du navigateur. Pour une impression automatique (sans dialogue), QuadriSIGB peut communiquer avec <strong>QZ Tray</strong>, un agent local open source.</P>

          <H3>Principe</H3>
          <P>QZ Tray est un petit service qui tourne en arrière-plan sur le poste de travail. Il reçoit les commandes d'impression via WebSocket depuis le navigateur et les envoie directement à l'imprimante configurée : sans dialogue, sans intervention.</P>
          <P>La détection est <strong>automatique</strong> : si QZ Tray est présent, l'impression est directe. Sinon, le dialogue navigateur classique s'ouvre. Un badge vert <em>Impression directe</em> apparaît dans l'interface quand QZ Tray est actif.</P>

          <H3>Installation sur le poste</H3>
          <Ul>
            <Li>Télécharger QZ Tray sur <Code>qz.io</Code> (gratuit, open source LGPL)</Li>
            <Li>Installer (nécessite les droits administrateur sur le poste)</Li>
            <Li>QZ Tray démarre automatiquement au démarrage du poste</Li>
            <Li>L'imprimante par défaut du système est utilisée : s'assurer qu'elle est bien configurée comme imprimante par défaut dans les paramètres Windows/Mac</Li>
          </Ul>

          <H3>Compatibilité</H3>
          <Ul>
            <Li><strong>Systèmes</strong> : Windows, macOS, Linux</Li>
            <Li><strong>Navigateurs</strong> : Chrome, Firefox, Edge (tout navigateur supportant les WebSockets)</Li>
            <Li><strong>Imprimantes</strong> : toute imprimante thermique (58 mm ou 80 mm) ou standard visible par le système</Li>
          </Ul>

          <H3>Tickets concernés</H3>
          <Ul>
            <Li>Ticket de réservation (transit, mise de côté)</Li>
            <Li>Ticket au retour quand une réservation est activée</Li>
            <Li>Ticket au détransitage quand une réservation est activée</Li>
          </Ul>

          <Note>L'installation de QZ Tray est optionnelle. Sans QZ Tray, toutes les fonctionnalités d'impression restent disponibles via le dialogue standard du navigateur.</Note>
        </>
      ),
    }],
  },
  {
    id: 'exploitation-tech', title: 'Exploitation',
    sections: [
      {
        id: 'expl-tech-scripts', title: 'Scripts et chiffrement',
        content: (<>
          <H2>Le dossier exploitation</H2>
          <Ul>
            <Li><Code>sauvegarder.sh</Code> : base par <Code>mysqldump --single-transaction</Code>, fichiers, configuration, code ; flux chiffrés avant écriture ; empreintes vérifiées à destination ; rotation. Une seconde configuration dépose la copie chez le client, avec <Code>DEPOSER_KIT_SECOURS=1</Code> et <Code>NATURE_JOURNAL=depot_client</Code>.</Li>
            <Li><Code>restaurer.sh</Code> : pile distincte, chronométrée contre l'objectif de 240 minutes. Sans <Code>--reprise-production</Code>, l'application démarre en préproduction, sans messagerie.</Li>
            <Li><Code>tester_restauration.sh</Code> : test mensuel, compte rendu, destruction de la pile.</Li>
            <Li><Code>basculer.sh</Code> : côté client, <Code>--etat</Code>, <Code>--preparer</Code>, <Code>--essai</Code>, <Code>--basculer</Code>, <Code>--arreter</Code>.</Li>
            <Li><Code>preparer_s3.sh</Code>, <Code>retablir_s3.sh</Code> : compartiment verrouillé en mode conformité. <Code>sonde.py</Code> : mesure extérieure.</Li>
          </Ul>
          <H2>Chiffrement au repos</H2>
          <P>La base utilise le greffon <Code>file_key_management</Code> de MariaDB : tablespaces, journaux, tables Aria, fichiers temporaires, par <Code>docker-compose.chiffrement.yml</Code>. <Code>chiffrer_au_repos.sh --chiffrer</Code> traite une base existante, <Code>--verifier</Code> lit <Code>information_schema.INNODB_TABLESPACES_ENCRYPTION</Code>. Les fichiers reposent sur un volume LUKS, posé par <Code>preparer_volume_chiffre.sh</Code>. Les clés restent hors du volume qu'elles protègent, avec une copie hors du serveur.</P>
        </>),
      },
      {
        id: 'expl-tech-api', title: 'Routes',
        content: (<>
          <H2>Guichet</H2>
          <Ul>
            <Li><Code>GET /api/support/guichet</Code>, <Code>GET|PUT /api/support/guichet/reglages</Code>, <Code>PUT /api/support/guichet/niveaux/&#123;code&#125;</Code></Li>
            <Li><Code>POST /api/support</Code> avec <Code>nature=anomalie</Code> et <Code>gravite</Code> ; <Code>POST /api/support/&#123;id&#125;/action</Code> : accuser, prendre_en_charge, suspendre, reprendre, contourner, requalifier, resoudre, clore, rouvrir</Li>
          </Ul>
          <H2>Exploitation</H2>
          <Ul>
            <Li><Code>GET /api/exploitation/etat</Code>, <Code>GET|POST /api/exploitation/journal</Code>, <Code>GET|PUT /api/exploitation/reglages</Code></Li>
            <Li><Code>POST /api/exploitation/sonde</Code>, avec l'en-tête <Code>X-Sonde-Jeton</Code> : liste de mesures <Code>&#123;horodatage, ok, duree_ms, detail&#125;</Code>, rejouable sans doublon</Li>
            <Li><Code>GET /api/exploitation/rapport</Code>, <Code>/rapport/page.html</Code>, <Code>POST /rapport/envoyer</Code>, <Code>GET /api/support/suivi/export.csv</Code></Li>
            <Li><Code>/api/exploitation/versions</Code>, <Code>/correctifs</Code>, <Code>/maintenances</Code>, <Code>/evolutions</Code>, <Code>/formation/*</Code></Li>
            <Li><Code>GET|POST /api/exploitation/reversibilite</Code>, <Code>GET /reversibilite/&#123;id&#125;/telecharger</Code>, <Code>DELETE /reversibilite/&#123;id&#125;</Code>, <Code>GET /reversibilite/dictionnaire</Code></Li>
          </Ul>
          <H2>Second facteur</H2>
          <Ul>
            <Li><Code>POST /api/auth/login</Code> rend le jeton, <Code>&#123;otp_required, methode&#125;</Code> ou <Code>&#123;enrolement_requis, session_id&#125;</Code></Li>
            <Li><Code>POST /api/auth/mfa-enrolement/demarrer</Code>, <Code>/confirmer</Code> : premier appareil à la connexion, sans jeton</Li>
            <Li><Code>/api/auth/mfa/totp/enroll|confirm|status|disable|codes-secours</Code> ; <Code>POST /api/admin/users/&#123;id&#125;/second-facteur/retirer</Code></Li>
          </Ul>
          <P>Variable <Code>REVERSIBILITE_DIR</Code> : dossier des archives, hors du site servi. La version se lit dans <Code>api/VERSION</Code>, à tenir égale à <Code>frontend/package.json</Code>.</P>
        </>),
      },
    ],
  },
]

// ── Page principale ───────────────────────────────────────────────────────────

/** Rend la documentation dans une page autonome, à conserver ou à remettre au réseau. */
export function chapitresDocumentation(): { id: string; titre: string }[] {
  return FUNC_CHAPTERS.map(c => ({ id: c.id, titre: c.title }))
}

export async function telechargerDocumentation(ids: string[] | null, titre: string) {
  const retenus = [...FUNC_CHAPTERS, ...TECH_CHAPTERS].filter(c => (ids ? ids.includes(c.id) : true))
  const hote = document.createElement('div')
  const racine = createRoot(hote)
  flushSync(() => racine.render(
    <MemoryRouter>
      <div>
        {retenus.map(c => (
          <section key={c.id}>
            <h1>{c.title}</h1>
            {c.sections.map(s => <div key={s.id}>{s.content}</div>)}
          </section>
        ))}
      </div>
    </MemoryRouter>
  ))
  const corps = hote.innerHTML
  racine.unmount()
  const version = __APP_VERSION__
  const echappe = (t: string) => t.replace(/&/g, '&amp;').replace(/</g, '&lt;')
  const page = `<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>${echappe(titre)}</title><style>
body{font:15px/1.6 system-ui,sans-serif;color:#1f2937;max-width:860px;margin:2rem auto;padding:0 1rem}
h1{font-size:1.6rem;border-bottom:2px solid #e5e7eb;padding-bottom:.3rem;margin-top:2.5rem}h2{font-size:1.25rem;margin-top:1.6rem}h3{font-size:1.05rem}
pre,code{background:#f3f4f6;border-radius:4px;padding:.1rem .3rem;font-size:.9em}pre{padding:.8rem;overflow-x:auto}
table{border-collapse:collapse;width:100%}th,td{border:1px solid #d1d5db;padding:.3rem .5rem;text-align:left}
svg{display:none}
</style></head><body><p>${echappe(titre)}, QuadriSIGB ${echappe(version)}, éditée le ${new Date().toLocaleDateString('fr-FR')}.</p>${corps}</body></html>`
  const lien = document.createElement('a')
  lien.href = URL.createObjectURL(new Blob([page], { type: 'text/html;charset=utf-8' }))
  lien.download = `${titre.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^A-Za-z0-9]+/g, '_')}_${version}.html`
  lien.click()
  URL.revokeObjectURL(lien.href)
}

export default function Doc({ tab }: { tab: 'func' | 'tech' | 'licence' }) {
  const [activeSection, setActiveSection] = useState(tab === 'licence' ? '' : 'overview')
  const [search, setSearch] = useState('')

  const chapters = tab === 'func' ? FUNC_CHAPTERS : tab === 'tech' ? TECH_CHAPTERS : []
  const allSections = chapters.flatMap(c => c.sections)
  const current = allSections.find(s => s.id === activeSection) ?? allSections[0]
  const displaySection = allSections.some(s => s.id === activeSection) ? current : allSections[0]

  const q = search.toLowerCase().trim()
  const filteredChapters = q
    ? chapters.map(c => ({
        ...c,
        sections: c.sections.filter(s => s.title.toLowerCase().includes(q) || c.title.toLowerCase().includes(q)),
      })).filter(c => c.sections.length > 0)
    : chapters

  return (
    <div className="flex min-h-full">
      {/* Sidebar doc */}
      <aside className="w-56 bg-white border-r border-gray-100 flex flex-col shrink-0 sticky top-0 self-start h-screen">
        {/* Recherche */}
        <div className="p-2 border-b border-gray-100">
          <input value={search} onChange={e => setSearch(e.target.value)}
            placeholder="Rechercher…"
            className="w-full px-3 py-1.5 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary/30 placeholder:text-gray-300" />
        </div>
        {/* Navigation par chapitres */}
        <nav className="flex-1 overflow-y-auto p-2">
          {filteredChapters.map(chapter => (
            <div key={chapter.id} className="mb-3">
              <p className="text-xs font-semibold text-gray-400 uppercase tracking-wider px-2 mb-1">{chapter.title}</p>
              {chapter.sections.map(section => (
                <button
                  key={section.id}
                  onClick={() => { setActiveSection(section.id); setSearch('') }}
                  className={clsx(
                    'w-full text-left px-3 py-1.5 rounded-lg text-sm transition-colors',
                    (displaySection?.id === section.id)
                      ? 'bg-primary/10 text-primary font-medium'
                      : 'text-gray-500 hover:text-gray-800 hover:bg-gray-50'
                  )}
                >
                  {section.title}
                </button>
              ))}
            </div>
          ))}
          {filteredChapters.length === 0 && q && (
            <p className="text-xs text-gray-300 text-center py-4">Aucun résultat</p>
          )}
        </nav>
      </aside>

      {/* Contenu */}
      <div className="flex-1">
        <div className="max-w-3xl mx-auto p-8">
          {tab !== 'licence' && (
            <div className="flex justify-end mb-4">
              <button data-testid="doc-telecharger" onClick={() => telechargerDocumentation(null, 'Documentation')}
                className="text-xs px-3 py-1.5 border border-gray-200 rounded-lg text-gray-600 hover:bg-gray-50">
                Télécharger toute la documentation (HTML)
              </button>
            </div>
          )}
          {tab === 'licence' ? (
            <div>
              <h1 className="text-2xl font-bold text-gray-900 mb-1 flex items-center gap-3"><Shield size={22} className="text-primary" />Licence</h1>
              <p className="text-sm text-gray-400 mb-8">Conditions d'utilisation de QuadriSIGB</p>

              <H2>Licence AGPL 3</H2>
              <P>Quadrifoglio.ai édite QuadriSIGB et le publie sous la licence publique générale GNU Affero, version 3 (AGPL 3). Le texte complet figure dans le fichier <Code>LICENSE</Code>, à la racine du dépôt. <strong>© 2026 Quadrifoglio.ai.</strong></P>

              <H2>Droits ouverts par la licence</H2>
              <Ul>
                <Li>Exécuter QuadriSIGB pour tout usage, sans limite du nombre d'agents ni du nombre d'accès simultanés</Li>
                <Li>Étudier et modifier le code source</Li>
                <Li>Redistribuer le logiciel, modifié ou non, sous la même licence</Li>
                <Li>Obtenir le code source de la version exploitée, y compris lorsqu'elle est utilisée à travers un réseau</Li>
              </Ul>

              <H2>Prestations du contrat</H2>
              <P>Le contrat porte sur les services que Quadrifoglio.ai assure autour du logiciel : mise en œuvre, reprise des données, formation, hébergement, maintenance et assistance. La collectivité peut récupérer à tout moment la totalité de ses données, dans des formats ouverts et documentés.</P>

              <H2>Propriété des données</H2>
              <P>Les données saisies ou importées par la collectivité restent sa propriété pleine et entière. Quadrifoglio.ai n'en revendique aucun droit et n'en fait aucun usage étranger à l'exécution du service. La base demeure une base relationnelle standard, que n'importe quel outil décisionnel du marché interroge directement. Le plan de réversibilité annexé au contrat décrit la restitution complète en fin de marché.</P>

              <H2>Composants tiers</H2>
              <P>QuadriSIGB intègre des composants libres, chacun soumis à sa propre licence. Quadrifoglio.ai en tient l'inventaire à jour, licence par licence, et le communique à la collectivité sur simple demande.</P>

              <H2>Assistance et contact</H2>
              <P>Pour l'assistance contractuelle, un développement spécifique ou toute question commerciale : <a href="https://quadrifoglio.ai" target="_blank" rel="noopener" className="text-primary underline font-medium">quadrifoglio.ai</a></P>
            </div>
          ) : displaySection?.content}
        </div>
      </div>
    </div>
  )
}
