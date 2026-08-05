<div align="center">
  <img src="assets/luma.png" width="112" alt="Logo Luma">
  <h1>Luma PC Agent</h1>
  <p><strong>Un compagnon IA persistant, local d’abord, avec mémoire inspectable et autonomie bornée.</strong></p>
  <p>Version 0.4.0 · Alpha · Python 3.11+ · Windows 10/11</p>
</div>

> [English README](README.en.md)

![Aperçu de Luma](LUMA_PREVIEW.png)

Luma est une application de bureau qui peut rester active en arrière-plan, discuter, mémoriser durablement, suivre des projets, intervenir avec modération et consolider sa mémoire pendant des cycles de « sommeil ».

Luma **ne prétend pas être consciente**. Ses états, souvenirs, décisions, permissions et appels aux modèles sont locaux, visibles et corrigibles.

## Fonctionnalités

- mémoire SQLite durable, recherchable, modifiable et archivable ;
- projets autonomes bornés avec progression, demandes d’aide et budget quotidien ;
- SomniCore : consolidation, fusion des doublons et oubli réversible ;
- interventions proactives avec retours « utile », « plus tard » ou « trop fréquent » ;
- permissions précises, temporaires et à usage unique ;
- mode privé temporaire ;
- sauvegardes `.lumabackup` vérifiées avant restauration ;
- Ollama local et huit fournisseurs cloud ;
- coffre de clés protégé par DPAPI sous Windows ;
- interface complète : Accueil, Discussion, Projets, Mémoire, Sommeil, Centre Luma, Activité et Réglages.

## Installation Windows la plus simple

1. Télécharge la dernière archive depuis **Releases** puis décompresse-la complètement.
2. Double-clique sur `INSTALLER_LUMA.bat`.
3. Choisis Ollama local ou un fournisseur cloud.
4. Teste la connexion et enregistre.

Python 3.11 ou plus récent est requis. L’installateur ne demande pas de droits administrateur.

### Depuis Git

```powershell
git clone <URL_DU_DEPOT>
cd luma-pc-agent
.\INSTALLER_LUMA.bat
```

### Installation Python pour le développement

```bash
python -m venv .venv
# Windows : .venv\Scripts\activate
# Linux/macOS : source .venv/bin/activate
python -m pip install -e ".[desktop,test]"
python -m pytest -q
luma-gui
```

L’interface vise Windows. Le noyau et les tests sont portables, mais Linux/macOS restent expérimentaux.

## Fournisseurs IA

| Fournisseur | Variable d’environnement | Usage |
|---|---|---|
| Ollama | aucune | local, recommandé pour les tâches de fond |
| OpenAI | `OPENAI_API_KEY` | API Responses |
| Anthropic | `ANTHROPIC_API_KEY` | API Messages |
| Gemini | `GEMINI_API_KEY` | interface compatible OpenAI |
| OpenRouter | `OPENROUTER_API_KEY` | plusieurs familles de modèles |
| Groq | `GROQ_API_KEY` | faible latence |
| Mistral | `MISTRAL_API_KEY` | Chat Completions |
| DeepSeek | `DEEPSEEK_API_KEY` | compatible OpenAI |
| Personnalisé | `CUSTOM_LLM_API_KEY` | serveur compatible OpenAI |

Les clés se configurent dans **Réglages → Intelligence**. Le cloud en arrière-plan est désactivé par défaut. Voir [`API_KEYS.md`](API_KEYS.md).

## Confidentialité et sécurité

Par défaut, Luma n’enregistre ni les touches, ni l’écran, ni le presse-papiers, ni le micro, ni la caméra, ni l’historique du navigateur.

Les actions risquées — achat, installation, suppression, publication, envoi de message ou contrôle clavier/souris — n’ont aucun exécuteur autonome dans cette version. Une permission approuvée ne suffit donc pas à déclencher ces actions.

Ne publie jamais :

- `config.toml` après personnalisation ;
- `data/` ;
- `backups/` ;
- `*.lumabackup` ;
- `*.pre_restore`.

Le dépôt inclut un contrôle automatique contre ces fichiers et plusieurs formats courants de clés. Consulte [`SECURITY.md`](SECURITY.md).

## Architecture rapide

```text
Interface Tkinter
      │
    LumaCore
 ┌────┼───────────────┬──────────────┐
Mémoire  Projets  Permissions  Routeur LLM
  │        │          │              │
SQLite  autonomie   audit      Ollama / cloud
  │
SomniCore + sauvegardes vérifiées
```

Le détail se trouve dans [`ARCHITECTURE.md`](ARCHITECTURE.md).

## Développement

```bash
python -m compileall -q src
python scripts/check_repository.py
python -m pytest -q
python -m build
```

Les contributions sont les bienvenues. Commence par [`CONTRIBUTING.md`](CONTRIBUTING.md), puis consulte [`ROADMAP.md`](ROADMAP.md).

## État du projet

Luma est en **alpha**. La mémoire, les projets, les sauvegardes et le routage multi-modèles sont testés, mais une application persistante doit être utilisée avec prudence. Relis les permissions, garde des sauvegardes et commence avec Ollama local.

## Documentation

- [`UI_GUIDE.md`](UI_GUIDE.md) — utilisation de l’interface ;
- [`API_KEYS.md`](API_KEYS.md) — configuration des modèles ;
- [`SECURITY.md`](SECURITY.md) — modèle de sécurité et signalement ;
- [`ARCHITECTURE.md`](ARCHITECTURE.md) — conception interne ;
- [`CHANGELOG.md`](CHANGELOG.md) — historique des versions ;
- [`RELEASING.md`](RELEASING.md) — publication d’une version ;
- [`MISE_EN_LIGNE_GITHUB.md`](MISE_EN_LIGNE_GITHUB.md) — création et publication du dépôt.

## Licence

MIT — voir [`LICENSE`](LICENSE).
