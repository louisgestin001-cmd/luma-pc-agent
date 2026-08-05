# Architecture de Luma 0.4

```text
Interface Tkinter / console
          │
          ▼
       LumaCore
 ┌────────┼───────────┬───────────┬──────────────┐
 ▼        ▼           ▼           ▼              ▼
Dialogue  Observer    Projects    SomniCore      Centre de contrôle
 │        │           │           │              │
 ▼        └───────────┴─────┬─────┘       ┌──────┼──────────┐
Router IA                   MemorySystem   Permissions Presence Backup
 │                          │              │           │       │
 ▼                          ▼              └───────────┴───────┘
APIs/Ollama/secours     SQLite WAL + journaux auditables
```

## Modules principaux

- `core.py` : orchestration, modes privés, feedback, état et sauvegarde automatique.
- `dialogue.py` : conversation, rappel prudent et mémorisation explicite.
- `llm.py` : fournisseurs, délais, retries, fallback et secours heuristique.
- `observer.py` : observations bornées et filtrage des données sensibles.
- `memory.py` : consolidation, rappel, doublons, associations et archivage.
- `projects.py` : projets bornés, progression et demandes humaines.
- `sleep.py` : SomniCore et rapports de consolidation.
- `intervention.py` : score d’interruption et cooldown adaptatif.
- `presence.py` : état transparent calculé depuis la base et la configuration.
- `permissions.py` : demandes précises, expiration, décision et consommation unique.
- `backup.py` : copie SQLite cohérente, archive vérifiée et restauration avant ouverture.
- `gui.py` : huit pages, threads de travail et file d’événements Tkinter.
- `settings_ui.py` : réglages intégrés, y compris sécurité et sauvegardes.

## Sauvegarde cohérente

`Database.backup_to()` utilise l’API de sauvegarde SQLite afin d’éviter de copier directement un fichier WAL en activité. L’archive contient une base autonome, puis `PRAGMA quick_check` confirme son intégrité.

La restauration n’écrit jamais dans la base ouverte. `pending_restore.json` est lu au lancement, avant la création de `Database`. Une copie `.pre_restore` est conservée avant remplacement atomique.

## Permissions

La table `action_requests` enregistre : capacité, description exacte, charge utile, projet lié, expiration, décision et consommation. Une approbation n’est valide qu’après décision explicite, avant expiration et avant première consommation.

## Interventions adaptatives

Les retours sont stockés dans `interventions.user_response` et des compteurs `kv`. Le cooldown est ajusté dans des bornes strictes. Ce mécanisme ne modifie ni les permissions ni l’accès aux données.

## Base SQLite

Tables : observations, memories, memory_links, preferences, projects, project_events, interventions, sleep_sessions, conversations, llm_calls, action_requests et kv.

SQLite fonctionne en WAL avec verrou réentrant. Les sauvegardes utilisent la connexion SQLite plutôt qu’une copie brute du fichier.

## Hiérarchie de confiance

1. correction ou souvenir explicite de l’utilisateur ;
2. permission ponctuelle explicite ;
3. préférence répétée ;
4. souvenir consolidé avec plusieurs preuves ;
5. événement isolé ;
6. association exploratoire.
