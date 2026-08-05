# Politique de sécurité

## Versions prises en charge

| Version | Correctifs de sécurité |
|---|---|
| 0.4.x | oui |
| < 0.4 | non |

Luma est encore en alpha. Les correctifs critiques visent d’abord la dernière version publiée.

## Signaler une vulnérabilité

Ne publie pas de vulnérabilité exploitable dans une issue publique.

Utilise de préférence **Security → Report a vulnerability** sur GitHub lorsque les signalements privés sont activés. Sinon, contacte en privé le propriétaire du dépôt avant de partager les détails techniques.

Inclure :

- version concernée ;
- scénario d’attaque ;
- impact ;
- étapes minimales de reproduction ;
- proposition de correction si disponible.

Ne joins jamais une vraie clé API, une base mémoire personnelle ou une sauvegarde contenant des données privées.

## Modèle de sécurité

Luma suit une autonomie minimale : comprendre, mémoriser, proposer et demander une autorisation, sans disposer par défaut de capacités risquées.

Toujours désactivés sans module spécialisé : installation, achat, envoi de message, publication, suppression, contrôle souris/clavier, capture d’écran, micro, caméra, presse-papiers et historique du navigateur.

## Permissions ponctuelles

Une demande contient une capacité, une description exacte, une expiration et éventuellement un projet lié.

Une autorisation :

- doit être explicitement approuvée ;
- ne peut être consommée qu’une fois ;
- expire automatiquement ;
- reste journalisée après décision ;
- ne change pas les réglages globaux.

L’existence d’une demande approuvée ne signifie pas qu’un exécuteur est installé. Dans la v0.4, les actions à haut risque restent sans exécuteur.

## Observations et mode privé

La collecte utilise une liste positive : titre de fenêtre, inactivité et dossiers choisis. Le mode privé suspend les sources autorisées pour une durée définie ou jusqu’à reprise.

Protections : exclusion de dossiers techniques, noms sensibles, fenêtres de mots de passe, limites de taille et de nombre de fichiers, extraits bornés et masquage de formats courants de secrets.

Ces filtres ne peuvent pas reconnaître tous les secrets. La lecture du contenu des fichiers reste désactivée par défaut.

## Clés API

Sous Windows, DPAPI protège le coffre avec le compte utilisateur courant. Une personne contrôlant déjà la session Windows peut néanmoins utiliser Luma : le projet ne remplace ni le chiffrement du disque ni la sécurité du système.

Les variables d’environnement sont recommandées pour le développement et l’intégration continue.

## Sauvegardes

Les sauvegardes excluent `secrets.bin` par défaut. Lorsqu’une sauvegarde contient le coffre, elle doit être protégée comme un mot de passe.

La base est copiée avec l’API SQLite, puis vérifiée. La restauration est différée jusqu’au prochain lancement afin de ne jamais remplacer une base ouverte. Une copie pré-restauration est conservée.

Un fichier `.lumabackup` peut contenir des souvenirs privés même sans clés API.

## Réseau et coûts

Le cloud en arrière-plan est désactivé par défaut. Les retours sur les interventions changent uniquement leur fréquence et ne modifient ni les accès réseau ni les permissions.

## Fichiers à ne jamais partager

- `config.toml` après personnalisation ;
- `data/secrets.bin` ;
- `data/luma.sqlite3` ;
- `data/crash.log` sans relecture ;
- `backups/` ;
- `*.lumabackup` ;
- `*.pre_restore`.
