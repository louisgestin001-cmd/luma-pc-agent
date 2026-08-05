# Configurer les clés API

Le moyen le plus simple est de lancer `configurer_luma.bat`.

1. Choisis un fournisseur.
2. Clique sur **Créer une clé**.
3. Colle la clé dans le champ masqué.
4. Clique sur **Détecter…** pour récupérer les modèles disponibles.
5. Clique sur **Tester la connexion**.
6. Enregistre.

Le bouton **Toutes les clés…** permet d’enregistrer plusieurs fournisseurs pour la bascule automatique. Une clé existante n’est jamais réaffichée en clair : elle peut seulement être remplacée ou supprimée.

## Fournisseurs intégrés

| Fournisseur | Variable d’environnement | Particularité |
|---|---|---|
| OpenAI | `OPENAI_API_KEY` | utilise l’API Responses |
| Anthropic | `ANTHROPIC_API_KEY` | utilise l’API Messages |
| Gemini | `GEMINI_API_KEY` | utilise l’interface compatible OpenAI de Gemini |
| OpenRouter | `OPENROUTER_API_KEY` | une clé donne accès à de nombreux modèles |
| Groq | `GROQ_API_KEY` | faible latence, interface compatible OpenAI |
| Mistral | `MISTRAL_API_KEY` | interface Chat Completions |
| DeepSeek | `DEEPSEEK_API_KEY` | interface Chat Completions compatible OpenAI |
| Personnalisé | `CUSTOM_LLM_API_KEY` par défaut | URL et modèle configurables |

Les variables d’environnement ont priorité sur le coffre local. Cela permet de ne jamais enregistrer une clé dans le dossier du projet.

## Stockage local

- Windows : chiffrement DPAPI lié au compte Windows courant.
- Linux/macOS : fichier local avec permissions `0600` lorsque le système le permet.
- Le fichier `data/secrets.bin` est exclu du dépôt et du ZIP livré.

Ne partage jamais le dossier `data`, ne publie jamais `config.toml` si tu y as ajouté manuellement des secrets, et révoque immédiatement une clé exposée.

## Mode automatique

Avec **secours automatique** activé, Luma essaie les fournisseurs dans l’ordre défini par `fallback_order`. Il saute les fournisseurs sans clé, met temporairement de côté ceux qui échouent et garde le dernier fournisseur fonctionnel en priorité.

Le moteur heuristique est toujours le dernier secours. Il ne contacte aucun service mais ne remplace pas un vrai modèle de langage.

## Serveur compatible OpenAI

Sélectionne **Serveur compatible OpenAI**, puis saisis :

- l’URL de base, par exemple `http://127.0.0.1:1234/v1` ;
- l’identifiant exact du modèle ;
- une clé seulement si ton serveur l’exige.

Luma transforme automatiquement une URL de base en endpoint `/chat/completions`.

## Coût et confidentialité

Un fournisseur cloud peut facturer chaque requête et reçoit le texte envoyé pour générer la réponse. Le sommeil et les projets en arrière-plan restent locaux par défaut. Active l’option cloud en arrière-plan seulement après avoir compris le tarif et la politique de données de ton fournisseur.
