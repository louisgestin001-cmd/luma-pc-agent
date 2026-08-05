# Guide de l’interface Luma 0.4

## Accueil

Affiche les souvenirs actifs, les projets, les observations à consolider, les appels IA, l’activité récente et le projet prioritaire. Les actions rapides ouvrent la discussion, les projets, le sommeil ou le Centre Luma.

## Discussion

Recharge l’historique SQLite et affiche le fournisseur et le modèle des réponses. **Mémoriser** transforme le texte saisi en souvenir explicite.

## Projets

Permet de créer, modifier, mettre en pause, reprendre et terminer un projet. La chronologie conserve les plans, notes, changements d’état et demandes d’aide.

## Mémoire

Recherche dans les titres, contenus et tags. Les filtres distinguent types et archives. Le panneau de détail montre confiance, importance, sources et liens. Une correction manuelle repasse le souvenir en forte confiance.

## Sommeil

Explique pourquoi SomniCore doit ou non dormir, lance une consolidation manuelle et présente l’historique des sessions.

## Centre Luma

### Présence et interventions

L’état affiché est dérivé de la situation du système. Les jauges d’énergie et d’attention sont des indicateurs fonctionnels, pas des émotions.

Le mode privé suspend l’observation pendant une durée choisie. La boîte d’interventions permet d’indiquer qu’un message était utile, prématuré ou trop fréquent.

### Permissions

La colonne de gauche montre les capacités connues et leur niveau de risque. La colonne de droite montre chaque demande précise et son état : `pending`, `approved`, `denied`, `expired` ou `executed`.

Une permission approuvée reste limitée à une seule action et expire automatiquement.

### Sauvegardes et santé

Le diagnostic vérifie SQLite, la configuration, les fournisseurs détectés, les échecs IA récents et les permissions en attente.

Une sauvegarde peut être créée, vérifiée ou sélectionnée pour une restauration au prochain lancement. Les clés sont exclues sauf choix explicite accompagné d’un avertissement.

## Activité

Trois journaux : observations autorisées, interventions et appels IA. L’export produit un rapport texte local.

## Réglages

### Identité

Nom, utilisateur, personnalité, heures silencieuses, fréquence minimale, apprentissage de fréquence et démarrage minimisé.

### Intelligence

Fournisseur, modèle, clé, détection, test de connexion, paramètres de génération et cloud en arrière-plan.

### Vie privée

Fenêtre active, inactivité, dossier autorisé, lecture d’extraits et pause globale.

### Autonomie

Projets, budget quotidien, confirmation, expiration des permissions, intervalle de sauvegarde automatique et nombre de copies conservées.

### Interface

Thème, notifications, arrière-plan, confirmation de sortie, zone de notification et démarrage Windows.
