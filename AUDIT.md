# Audit évolutif de Luma

## Faiblesses des premières versions

La v0.1 validait mémoire et sommeil, mais manquait de conversation réelle, de configuration simple, de fournisseurs multiples et de contrôle utilisateur.

La v0.2 a corrigé le routage IA, les clés, les coûts de fond, la mémoire corrigeable et l’instance unique.

La v0.3 a transformé le moteur en application de bureau complète, mais trois risques restaient ouverts :

- aucune sauvegarde cohérente et simple ;
- aucune permission précise pour préparer de futurs outils ;
- interventions proactives sans boucle de retour directe ;
- pause globale sans durée automatique ;
- état de l’agent peu explicite.

## Corrections v0.4

- Centre Luma avec état transparent ;
- mode privé temporaire ;
- feedback sur les interventions et cooldown adaptatif borné ;
- permissions à usage unique avec expiration ;
- journal complet des demandes d’action ;
- sauvegardes SQLite cohérentes et vérifiées ;
- restauration avant ouverture avec copie de secours ;
- sauvegarde automatique configurable ;
- diagnostic intégré ;
- 38 tests automatisés et test visuel des huit pages.

## Limites restantes avant une version 1.0

- streaming des réponses ;
- chiffrement optionnel de toute la base mémoire ;
- recherche hybride avec embeddings locaux ;
- installateur Windows signé ;
- exécuteurs spécialisés et sandboxés pour les actions autorisées ;
- tests automatisés sur un véritable Windows ;
- estimation monétaire précise par fournisseur ;
- export sélectif de souvenirs au lieu d’une sauvegarde complète.
