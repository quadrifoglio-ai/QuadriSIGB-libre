# Scripts ponctuels de reprise

Patchs appliqués directement sur une base de reprise, **pas encore dans les chargeurs
`migration/`**. À transformer en code moteur avant une reprise de production — cf.
`../REPRISE_SIERRA.md` 

- `fix_localisations.py` — décomposition hiérarchique de la localisation (sites + refs_localisation + exemplaire site/section/localisation) depuis l'arbre `references.json`.
- `reextract.py` — ventile la note « Reprise Sierra … » vers `nb_prets_total` / `date_derniere_circulation` / `code_gestion`.
- `fix_abo.py` — crée un `types_abonnement` par code P TYPE + assigne via `migration_map`.
- `relink.py` — re-lien prêt ↔ usager via la clé lecteur (partiel sur un sous-échantillon).
- `idref_run.py` — boucle d'aspiration IdRef throttlée.
