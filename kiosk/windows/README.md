# Poste public sous Windows

Le gestionnaire d'espace public numérique s'installe aussi sur les postes Windows existants, sans
réinstaller le système ni démarrer par le réseau. Le poste garde son Windows, ses pilotes et ses
comptes du personnel ; un compte local réservé au public ouvre sa session tout seul et affiche
l'écran du poste public du SIGB dans Microsoft Edge en mode kiosque.

## Ce que fait l'installation

| Élément | Rôle |
|---|---|
| Compte local `PostePublic` | Compte standard du public, sans droit d'administration, mot de passe aléatoire que personne n'a à connaître |
| Ouverture automatique | La session du public s'ouvre au démarrage ; l'écran de verrouillage de Windows est coupé |
| `session-kiosque.ps1` | Bureau du seul compte du public, à la place de l'Explorateur : pas de barre des tâches, pas de menu Démarrer ; garde ouvert l'écran `/poste-public` dans Edge en mode kiosque et le relance sur un profil vide après chaque fin de session |
| `service-poste.ps1` | Service local `127.0.0.1:9876`. Il tourne sous le compte système (tâche `QuadriKiosque-Service`, lancée au démarrage), enrôle le poste une seule fois, garde son secret et relaie au SIGB les appels de l'écran du poste en y ajoutant ce secret. Aucune route ne rend le secret ; le public ne peut ni arrêter le service ni lire son dossier |
| `reinscrire-poste.ps1` | Efface le secret du poste pour un nouvel enrôlement, après une révocation ; réservé aux administrateurs du poste |
| `actions-session.ps1` | Ouvre le traitement de texte, le tableur, la présentation et une fenêtre de navigation, efface la trace du lecteur en fin de session. Il s'exécute sous le compte du public, dans sa session, par les tâches `QuadriKiosque-Action-*` que le service démarre |
| `verrous-session.ps1` | Exécuté par le système à chaque ouverture de session du public : pose le bureau de remplacement, retire gestionnaire des tâches, invite de commandes, éditeur du registre, boîte Exécuter, panneau de configuration, verrouillage, changement de mot de passe et écran de veille, puis ferme ces clés en écriture au public |
| `commun-poste.psm1` | Règles communes : droits des dossiers et des clés, noms des actions |
| Stratégies d'Edge | Outils de développement, gestionnaire de mots de passe, synchronisation, profils, extensions, navigation privée retirés ; `file://` et `edge://` bloqués ; accès de l'écran du poste au service local ouvert |
| Stratégies de LibreOffice | Macros désactivées, sécurité des macros au plus haut, réglages figés |

## Droits sur le poste

| Emplacement | Système, administrateurs | Compte du public |
|---|---|---|
| `C:\Program Files\QuadriKiosque` (scripts) | contrôle total | lecture et exécution |
| `C:\ProgramData\QuadriKiosque\kiosk.conf` (réglages) | contrôle total | lecture seule |
| `C:\ProgramData\QuadriKiosque\service` (secret du poste) | contrôle total | aucun accès |
| Clés de sa ruche posées par le système (Winlogon, stratégies) | contrôle total, propriétaire : administrateurs | lecture seule |

Le secret du poste ne sort jamais du service : l'écran du poste, Edge et le compte du public ne voient
que les réponses du SIGB. Le public ne peut réécrire ni l'adresse du serveur, ni les réglages, ni le
secret, et rien de ce qu'il modifierait ne survit au redémarrage : le service supprime le profil du public à chaque
démarrage du poste, avant l'ouverture automatique (`-ProfilNeuf $false` à l'installation pour le garder).

## Bureau du public et édition de Windows

- Éditions Entreprise et Éducation : l'installation active le lanceur de shell de Windows (Shell
  Launcher). `verrous-session.ps1` y inscrit le bureau du poste public pour le seul compte du public ;
  ce réglage vit hors de sa ruche. Un redémarrage suit l'installation.
- Édition Professionnelle : le lanceur de shell n'existe pas. Le système pose le bureau de remplacement
  dans la clé `Winlogon` de la ruche du public, puis la lui ferme en écriture ; le groupe des
  administrateurs en devient propriétaire, et le public ne peut donc pas en réécrire les droits. Comme
  le profil est neuf à chaque démarrage, la première ouverture de session montre l'Explorateur un
  instant, puis se ferme et se rouvre sur l'écran du poste.
- L'accès attribué (Assigned Access) de Windows ne convient pas : en mode d'application unique, il
  interdit la bureautique, et le mode multi-applications remplace l'écran du poste par un menu Démarrer
  restreint.

## Bloquer les exécutables arbitraires

Les verrous retirent les moyens ordinaires de lancer un programme ; ils n'empêchent pas un exécutable
apporté sur une clé USB ou téléchargé d'être ouvert depuis la boîte d'enregistrement d'une
application. Un tel programme pourrait emprunter le relais du service local en se présentant comme
l'écran du poste, car l'en-tête `Origin` ne prouve rien face à un programme local : il agirait alors
au nom du poste, sur ce poste, sans jamais obtenir le secret ni pouvoir l'emporter. Fermez cette porte
par une liste d'applications autorisées, posée par stratégie de groupe ou localement :

- AppLocker (édition Entreprise ou Éducation ; Professionnelle depuis Windows 10 2004 pour les règles
  locales) : règles par défaut pour les administrateurs, puis, pour le compte du public, exécutables,
  scripts et installateurs admis seulement depuis `C:\Windows` et `C:\Program Files` ; refus pour
  `%USERPROFILE%`, `%TEMP%` et les lecteurs amovibles. Démarrez le service « Identité de
  l'application » (`AppIDSvc`) en démarrage automatique.
- Windows Defender Application Control (WDAC), à toute édition récente : stratégie de base « Windows
  autorisé » complétée des éditeurs signés de Microsoft Edge et de LibreOffice, mode audit d'abord, puis
  mode appliqué une fois le journal propre.

Éprouvez la stratégie sur un poste de test avant de la déployer.

Le gestionnaire d'EPN pilote la session du lecteur comme sur l'image Linux : l'écran du poste
public reste fermé tant qu'un lecteur ne s'est pas identifié ou qu'un agent n'a pas ouvert la
session ; il minute la session, l'écourte avant une réservation, la prolonge à la demande d'un
agent et la ferme. La fin de session ferme la bureautique et les navigateurs, éjecte les clés USB,
vide les dossiers Documents, Bureau, Téléchargements et les fichiers temporaires du compte, puis
l'écran revient sur un profil vierge.

## Prérequis

- Windows 10 ou 11, édition Professionnelle ou Entreprise, Microsoft Edge installé.
- LibreOffice, si l'on veut proposer la bureautique (chemin réglable).
- Un compte administrateur local pour lancer l'installation.
- Le poste joint le SIGB en https.

## Installer

Dans une fenêtre PowerShell ouverte en administrateur, depuis ce dossier :

```powershell
powershell -ExecutionPolicy Bypass -File .\installer-poste.ps1 -Serveur https://sigb.example.org
```

Options : `-Compte` (nom du compte du public), `-LibreOffice` (chemin de `soffice.exe`), `-Edge`
(chemin de `msedge.exe`), `-ProfilNeuf $false` (garder le profil du public d'un démarrage à l'autre).
Le service local écoute toujours sur le port 9876, que l'écran du poste appelle.

L'installation se fait toujours à neuf : si elle trouve un ancien dossier `C:\ProgramData\QuadriKiosque`,
elle l'efface, secret compris, et le poste doit être enrôlé de nouveau. Elle ne suit aucune jonction
ni aucun lien en effaçant, et s'arrête si ce dossier n'appartient ni au système ni aux administrateurs :
le public peut créer un dossier dans `C:\ProgramData`. Supprimez alors ce dossier vous-même, après
l'avoir examiné, puis relancez l'installation. Elle retire aussi toute réservation HTTP du port 9876
(`netsh http show urlacl`) et crée ses dossiers avec leurs droits définitifs. Elle enregistre le SID du
compte du public dans `kiosk.conf` ; le service refuse de démarrer si ce compte a été supprimé puis
recréé sous le même nom.

Redémarrez. La session du public s'ouvre, se ferme une fois pour poser ses verrous, puis se
rouvre sur l'écran du poste, qui demande son code d'enrôlement.

## Enrôler le poste

1. Au gestionnaire d'EPN du SIGB, onglet Postes, cliquez sur « Enrôler » en face du poste : le SIGB
   affiche un code à usage unique, valable quelques minutes.
2. Saisissez ce code sur l'écran du poste. L'écran le remet au service local, qui l'échange lui-même
   auprès du SIGB contre le secret du poste et le range dans `C:\ProgramData\QuadriKiosque\service`,
   lisible du seul compte système et des administrateurs. Le secret ne passe pas par l'écran.
3. Le service n'admet qu'un enrôlement. Un second code saisi à l'écran est refusé tant que le poste
   garde son secret.

## Révoquer un poste et l'enrôler de nouveau

1. Au gestionnaire d'EPN, révoquez le secret du poste : le SIGB refuse aussitôt toute demande
   présentée avec ce secret, et l'écran du poste affiche « Ce poste ne peut pas s'ouvrir ».
2. Sur le poste, dans une session administrateur :
   ```powershell
   powershell -ExecutionPolicy Bypass -File "C:\Program Files\QuadriKiosque\reinscrire-poste.ps1"
   ```
   Le script efface le secret et relance le service.
3. Créez un nouveau code d'enrôlement au gestionnaire d'EPN et saisissez-le sur l'écran du poste.

Un poste perdu ou volé se révoque par la seule étape 1.

## Administrer le poste

Pour reprendre la main sur le poste, ouvrez une session administrateur : maintenez Maj enfoncée
pendant l'ouverture automatique, ou connectez-vous à distance avec un compte du personnel. Les
réglages du poste sont dans `C:\ProgramData\QuadriKiosque\kiosk.conf`.

## Retirer

```powershell
powershell -ExecutionPolicy Bypass -File "C:\Program Files\QuadriKiosque\desinstaller-poste.ps1" [-SupprimerCompte]
```

## Différences avec l'image Linux

- Le poste garde son système et ses mises à jour Windows, que l'établissement continue de gérer.
- Le secret du poste ne quitte jamais le service local, qui relaie lui-même les appels au SIGB.
  L'image Linux le remet encore à l'écran du poste ; l'écran sait servir les deux.
- La fenêtre « Naviguer sur Internet » s'ouvre dans un profil Edge à part : le compte du lecteur
  ouvert au portail dans l'écran du poste ne la suit pas.
- Les touches système de Windows (Ctrl+Alt+Suppr) restent actives ; les options qu'elles proposent
  au public sont réduites par les verrous de session. Le filtre de clavier de Windows, qui les
  retire tout à fait, n'existe que dans l'édition Entreprise.

## Épreuve

`epreuves/epreuve-service.ps1` analyse la syntaxe des scripts et du module, vérifie les droits que
l'installation accorde (aucune écriture du public sur les programmes, les réglages et les clés
verrouillées, aucun accès au dossier du secret, service sous le compte système, SID du compte du
public contrôlé). Il démarre ensuite un SIGB de banc et le service local en mode simulation, et
interroge le service comme l'écran du poste : origine du serveur admise et toute autre refusée,
enrôlement par un code à usage unique et une seule fois, secret absent de toutes les réponses, relais
borné aux quatre routes du poste et à leur méthode, actions transmises à la session du public, que
`actions-session.ps1` joue enfin en simulation. Sous Linux, avec l'image officielle de PowerShell :

```bash
docker run --rm --network none -v "$PWD/kiosk/windows:/kiosque:ro" \
  mcr.microsoft.com/powershell:7.4-alpine-3.20 pwsh -NoProfile -File /kiosque/epreuves/epreuve-service.ps1
```

Le 18 novembre 2026, l'épreuve passe entièrement sous PowerShell 7 (78 vérifications).

**L'installation n'a encore jamais été jouée sur un vrai Windows** : ni le compte, ni l'ouverture
automatique, ni les droits des dossiers et des clés, ni les tâches planifiées, ni le lanceur de shell,
ni les stratégies, ni le relais sous Windows PowerShell 5.1. Jouez-la sur un poste de test avant toute
mise en service. Depuis la session du public, vérifiez qu'il ne peut ni modifier `kiosk.conf`, ni
ouvrir le dossier `service`, ni réécrire la valeur `Shell` de sa clé `Winlogon` ; puis enrôlez,
révoquez et enrôlez de nouveau le poste.
