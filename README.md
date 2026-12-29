# DeployPilot

Projet sous licence MIT. Le générateur local prévisualise un manifeste YAML, une unité systemd Gunicorn et une configuration Nginx HTTP sans les installer.

## Plan de travail

Stack : Python, Bash, YAML, Ubuntu, Nginx, systemd.
Objectif : toolkit de déploiement Django : Gunicorn, Daphne/WebSocket, Celery/Beat, templates Nginx/systemd, HTTPS, validation environnement, checks santé, rollback, logs.
MVP : générateur local de templates + dry-run + validation YAML/config et tests. Aucun SSH ni déploiement production sans autorisation. Ne pas exécuter de changement destructif ni stocker de credentials.

Critère de validation du MVP — Valider le YAML généré et vérifier que le dry-run laisse le système intact.

## Vérification

uv run --isolated --no-project --python 3.12 python -m unittest test_setup.py

Ce contrôle vérifie uniquement les prérequis et la documentation ; exécutez aussi les tests fonctionnels ci-dessous.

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

Pour valider les paramètres sans produire de configuration, utilisez `--check` à la place de `--dry-run`. Pour systemd, précisez également `--format systemd`, `--user` et `--wsgi-module`. Cette vérification est hors ligne et ne vérifie pas l'existence des comptes, fichiers ou services.

Pour créer un fichier qui ne doit pas déjà exister :

```sh
uv run --locked python deploypilot.py config.yml --output manifest.yml
```

Prévisualisez une unité systemd Gunicorn avec un compte non root et le module WSGI du projet :

```sh
uv run --locked python deploypilot.py config.yml --format systemd --dry-run --user deploy --wsgi-module demo.wsgi
```

La prévisualisation suppose Gunicorn dans `.venv/bin/gunicorn` et écoute sur `127.0.0.1:8000`. Elle ne crée ni n'installe de service ; vérifiez et adaptez l'unité avant utilisation.

Prévisualisez une unité systemd pour un worker Celery :

```sh
uv run --locked python deploypilot.py config.yml --format celery --dry-run --user deploy --celery-app demo.celery
```

Elle suppose Celery dans `.venv/bin/celery`. Elle ne démarre aucun worker et ne configure ni broker ni Celery Beat ; vérifiez et adaptez l'unité avant utilisation. `--check` valide les mêmes paramètres sans afficher l'unité.

Prévisualisez une configuration Nginx HTTP qui transmet les requêtes à ce même port :

```sh
uv run --locked python deploypilot.py config.yml --format nginx --dry-run
```

Cette configuration ne met pas en place HTTPS et n'est pas installée automatiquement. Vérifiez et adaptez-la avant utilisation. Les tests fonctionnels s'exécutent avec `PYTHONDONTWRITEBYTECODE=1 uv run --locked python -m unittest discover -v`.

Le dry-run et `--check` valident les paramètres pris en charge, sans vérifier la syntaxe native de Nginx ou systemd ni la présence des services. Sur Linux, vérifiez les fichiers générés avec les outils natifs disponibles, comme `systemd-analyze verify` et `nginx -t`, dans un environnement adapté. Sur macOS, ces outils peuvent être absents : les tests Python seuls ne remplacent pas une validation native Linux.

## Simulation de santé HTTP

Évaluez une réponse simulée sans effectuer de requête réseau :

```sh
uv run --locked python healthcheck.py --simulate-status 503 --expect-status 200
```

Le code de sortie est 0 si les codes correspondent, 1 sinon, et 2 si les arguments sont invalides. Le code attendu est 200 par défaut. Cette simulation ne vérifie pas la disponibilité réelle d'un service.

Pour vérifier un service HTTP local uniquement, utilisez par exemple :

```sh
uv run --locked python healthcheck.py --loopback-port 8000 --path /health --timeout 2
```

La connexion cible exclusivement `127.0.0.1`, sans proxy ni suivi de redirection. Une réponse inattendue, une expiration ou une erreur de connexion renvoie 1 ; ce contrôle ne teste pas un hôte distant.

## Plan de rollback simulé

```sh
uv run --locked python rollback_plan.py --previous release-1 --candidate release-2 --simulated-health unhealthy
```

Le résultat JSON décrit la cible précédente, la candidate et la décision simulée : conserver la candidate si elle est saine ou prévoir le retour à la précédente sinon. Aucune vérification de santé réelle, lecture de lien, modification de fichier ou exécution de rollback n'est effectuée.

Pour évaluer directement un statut HTTP simulé sans réseau, remplacez `--simulated-health unhealthy` par `--simulate-status 503` ; `--expect-status` vaut 200 par défaut. Le plan reste une prévisualisation et ne modifie aucun fichier.

Pour baser le plan sur une vérification HTTP locale, remplacez `--simulated-health unhealthy` par `--loopback-port 8000` ; `--path`, `--timeout` et `--expect-status` sont facultatifs. Une réponse inattendue ou une erreur de connexion prévoit le retour à la version précédente. Seule la santé sur `127.0.0.1` est vérifiée ; le plan reste non exécuté et ne lit ni ne modifie de lien.
