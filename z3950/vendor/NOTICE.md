# Dépendance vendorisée : PyZ3950

Encodeur ASN.1/BER Z39.50 réutilisé pour la réponse Present du serveur Z39.50.

- Source : https://github.com/asl2/PyZ3950 (fork Python 3)
- Licence : **X Consortium License** (permissive, type MIT), Copyright (c) 2001
  Aaron S. Lav <asl2@pobox.com>. Le texte complet figure dans l'en-tête de
  chaque fichier source conservé (asn1.py, z3950.py, etc.).
- Modules client retirés (ccl, zoom, CQL*, pqf, c2query) : on ne conserve que
  asn1/z3950 et leurs dépendances. **Figé volontairement** (pas de mise à jour
  amont) : composant sidecar isolé, hors circuit de veille du produit.
