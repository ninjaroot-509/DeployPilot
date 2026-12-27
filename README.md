# DeployPilot

Projet sous licence MIT. La génération des templates de déploiement reste à implémenter.

## Plan de travail

Stack : Python, Bash, YAML, Ubuntu, Nginx, systemd.
Objectif : toolkit de déploiement Django : Gunicorn, Daphne/WebSocket, Celery/Beat, templates Nginx/systemd, HTTPS, validation environnement, checks santé, rollback, logs.
MVP : générateur local de templates + dry-run + validation YAML/config et tests. Aucun SSH ni déploiement production sans autorisation. Ne pas exécuter de changement destructif ni stocker de credentials.

Critère de validation du MVP — Valider le YAML généré et vérifier que le dry-run laisse le système intact.

## Vérification

uv run --isolated --no-project --python 3.12 python -m unittest test_setup.py

Ce contrôle vérifie uniquement les prérequis et la documentation. Lors du premier développement, verrouiller les dépendances et ajouter le test fonctionnel décrit ci-dessus.

## Manifeste local

Avec Python 3.12 et uv, installez les dépendances verrouillées :

```sh
uv sync --locked
```

Créez un fichier `config.yml` :

```yaml
name: demo
domain: example.com
project_dir: /srv/demo
```

Prévisualisez le manifeste YAML sans écrire de fichier :

```sh
uv run --locked python deploypilot.py config.yml --dry-run
```

Pour créer un fichier qui ne doit pas déjà exister :

```sh
uv run --locked python deploypilot.py config.yml --output manifest.yml
```

Cette première étape ne génère pas encore les templates Nginx ou systemd et ne déploie rien. Les tests fonctionnels s'exécutent avec `uv run --locked python -m unittest discover -v`.
