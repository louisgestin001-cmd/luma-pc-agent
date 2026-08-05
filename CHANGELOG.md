# Changelog

## 0.4.0 — 5 août 2026

- Ajout du **Centre Luma**, huitième espace de l’interface.
- État de présence transparent avec indicateurs fonctionnels.
- Mode privé temporaire de 30 minutes, une heure ou durée manuelle.
- Retours `utile`, `plus tard`, `trop fréquent` et `ignorer` sur les interventions.
- Cooldown adaptatif borné, sans modification des permissions.
- Système de permissions précises, temporaires, auditables et à usage unique.
- Table SQLite `action_requests` et expiration automatique.
- Sauvegardes `.lumabackup` créées par l’API de sauvegarde SQLite.
- Vérification de chaque sauvegarde avec `PRAGMA quick_check`.
- Restauration appliquée avant ouverture de SQLite et copie `.pre_restore`.
- Sauvegarde automatique configurable avant les cycles de sommeil.
- Diagnostic intégré au Centre Luma.
- Réglages pour fréquence adaptative, expiration et rétention des sauvegardes.
- Aperçu visuel v0.4 renouvelé.
- 39 tests automatisés et parcours des huit pages sous affichage virtuel.
- Préparation du dépôt GitHub : CI Windows/Linux, releases automatiques, templates, Dependabot et contrôle anti-secrets.
- Ressources graphiques intégrées au wheel Python pour les installations hors du dossier source.

## 0.3.0 — 5 août 2026

- Refonte complète de l’application de bureau avec sept pages.
- Tableau de bord, discussion, projets, mémoire, sommeil, activité et réglages.
- Thèmes sombre/clair, zone de notification et export d’activité.

## 0.2.0 — 5 août 2026

- Multi-fournisseurs, coffre de clés, fallback et mode heuristique.
- Mémoire corrigeable, SomniCore borné et projets autonomes.

## 0.1.0

- Prototype initial de mémoire SQLite, sommeil, interventions et projets.
