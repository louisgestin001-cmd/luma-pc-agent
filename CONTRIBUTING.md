# Contribuer à Luma PC Agent

Merci de contribuer. Luma touche à la mémoire personnelle, aux clés API et à l’autonomie logicielle : les changements doivent donc rester explicables, testables et prudents.

## Avant de commencer

1. Cherche une issue existante.
2. Pour une modification importante, ouvre d’abord une discussion ou une issue de conception.
3. Évite les changements qui donnent silencieusement davantage d’accès au système.

## Installation de développement

```bash
python -m venv .venv
# Windows : .venv\Scripts\activate
# Linux/macOS : source .venv/bin/activate
python -m pip install -e ".[desktop,dev]"
```

## Vérifications obligatoires

```bash
python -m compileall -q src
python scripts/check_repository.py
python -m pytest -q
python -m build
```

Une pull request doit ajouter ou adapter des tests lorsqu’elle modifie le comportement.

## Principes de conception

- **Local d’abord** : aucune donnée cloud sans action ou réglage explicite.
- **Autonomie bornée** : une suggestion n’est pas une autorisation.
- **Permissions minimales** : portée précise, expiration et usage unique.
- **Mémoire corrigeable** : provenance et confiance visibles.
- **Pas d’anthropomorphisme trompeur** : les états décrivent le logiciel, pas une conscience.
- **Dégradation sûre** : sans modèle ou dépendance optionnelle, Luma doit rester utilisable.

## Style des changements

- Python 3.11 minimum.
- Fonctions courtes lorsque possible, noms explicites et exceptions ciblées.
- Aucun secret, chemin personnel ou base locale dans les commits.
- Pas de nouvelle dépendance obligatoire sans justification claire.
- Les textes destinés à l’utilisateur doivent rester compréhensibles sans jargon.

## Commits et pull requests

Un titre de PR efficace ressemble à :

```text
feat(memory): add reversible merge history
fix(backup): reject archives with unsafe paths
```

La description doit expliquer : le problème, la solution, les risques, les tests et les captures si l’interface change.

## Sécurité

Ne publie pas une vulnérabilité exploitable dans une issue publique. Suis la procédure de [`SECURITY.md`](SECURITY.md).
