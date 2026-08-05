# Publier une version

## 1. Préparer

- mettre à jour la version dans `pyproject.toml` et `src/luma_agent/__init__.py` ;
- compléter `CHANGELOG.md` ;
- vérifier les documents et captures ;
- s’assurer que `config.toml`, `data/` et `backups/` sont absents.

## 2. Vérifier

```bash
python -m compileall -q src
python scripts/check_repository.py
python -m pytest -q
python -m build
```

Tester aussi `INSTALLER_LUMA.bat` sur un compte Windows propre.

## 3. Taguer

```bash
git switch main
git pull --ff-only
git tag -a v0.4.0 -m "Luma PC Agent 0.4.0"
git push origin v0.4.0
```

Le workflow `release.yml` construit automatiquement le wheel, le sdist, un ZIP Windows portable et leurs empreintes SHA-256, puis crée une release GitHub en brouillon.

## 4. Publier

- vérifier les artefacts ;
- joindre l’archive Windows prête à décompresser si elle est produite séparément ;
- relire les notes ;
- publier la release.
