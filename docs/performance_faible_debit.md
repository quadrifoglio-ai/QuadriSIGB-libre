# Premier chargement sur une connexion de 1 Mbit/s

Mesure du 18 novembre 2026, sur toivonen, avec `scripts/mesure_faible_debit.py`.

## Méthode

- Interface construite par `vite build`, servie par un nginx de banc avec la configuration du produit (`frontend/nginx.conf`, compression gzip), l'API de toivonen derrière.
- Chromium sans tête, profil vierge à chaque essai : ni cache, ni service worker.
- Réseau bridé par le protocole DevTools : 1 Mbit/s descendant, 512 kbit/s montant, 80 ms de latence.
- « Utilisable » : temps jusqu'à ce que l'élément attendu soit visible (pied de page de l'accueil, champ de recherche du catalogue, champ du mot de passe de la connexion). Meilleur de deux essais.

## Résultats

| Page | Avant : utilisable | Après : utilisable | Avant : première peinture | Après : première peinture | Avant : reçu avant usage | Après : reçu avant usage |
|---|---|---|---|---|---|---|
| Portail, accueil | 10,1 s | 4,5 s | 10,1 s | 1,9 s | 1 174 Ko | 445 Ko |
| Portail, catalogue | 10,1 s | 2,4 s | 10,1 s | 1,8 s | 1 174 Ko | 212 Ko |
| Espace professionnel, connexion | 10,0 s | 2,4 s | 10,0 s | 1,8 s | 1 174 Ko | 227 Ko |

Le service worker préchargeait 39 fichiers et 6,5 Mo à la première visite ; il n'en précharge plus que 11, pour 364 Ko.

## Ce qui a changé

- Chaque page de l'application se charge à la demande (`React.lazy`), ainsi que la mise en page de l'espace professionnel : le point d'entrée passe de 3 864 Ko (957 Ko compressés) à 245 Ko (82 Ko compressés).
- Le service worker ne précharge que le socle ; les autres morceaux entrent au cache à leur premier usage et restent ensuite disponibles hors connexion.

## Rejouer la mesure

```bash
python3 scripts/mesure_faible_debit.py <port du nginx de banc> <étiquette>
```
