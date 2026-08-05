# Mettre Luma sur GitHub

Le dossier est déjà prêt : fichiers privés exclus, licence, documentation, tests, templates et automatisations GitHub sont inclus.

## Méthode simple avec GitHub Desktop

1. Crée un nouveau dépôt vide nommé `luma-pc-agent` sur GitHub.
2. Ne coche pas l’ajout automatique d’un README, d’une licence ou d’un `.gitignore`.
3. Ouvre GitHub Desktop.
4. Choisis **File → Add local repository** puis sélectionne ce dossier.
5. Si GitHub Desktop propose de créer un dépôt ici, accepte.
6. Crée le commit `Initial release: Luma PC Agent 0.4.0`.
7. Clique sur **Publish repository**.
8. Choisis **Public** ou **Private**, puis publie.

## Méthode terminal

Crée d’abord un dépôt vide sur GitHub, puis copie son URL HTTPS.

```powershell
git init
git branch -M main
git add .
git commit -m "Initial release: Luma PC Agent 0.4.0"
git remote add origin URL_HTTPS_COPIÉE_DEPUIS_GITHUB
git push -u origin main
```

## Après la mise en ligne

Dans les réglages du dépôt :

1. active **Issues** et éventuellement **Discussions** ;
2. active **Private vulnerability reporting** dans Security ;
3. protège la branche `main` en exigeant le workflow **CI** ;
4. ajoute une courte description, par exemple :

```text
Privacy-first persistent desktop AI companion with durable memory and bounded autonomy.
```

5. ajoute les topics :

```text
ai-agent desktop-assistant local-ai ollama python tkinter privacy memory
```

## Créer la première release

```powershell
git tag -a v0.4.0 -m "Luma PC Agent 0.4.0"
git push origin v0.4.0
```

Le workflow GitHub prépare automatiquement :

- le wheel Python ;
- l’archive source Python ;
- un ZIP Windows prêt à décompresser ;
- `SHA256SUMS.txt`.

La release est créée en brouillon pour te laisser relire avant publication.
