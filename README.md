# DeployPilot

Projet en préparation sous licence MIT. Le MVP reste à implémenter.

## Plan de travail

Stack : Python, Bash, YAML, Ubuntu, Nginx, systemd.
Objectif : toolkit de déploiement Django : Gunicorn, Daphne/WebSocket, Celery/Beat, templates Nginx/systemd, HTTPS, validation environnement, checks santé, rollback, logs.
MVP : générateur local de templates + dry-run + validation YAML/config et tests. Aucun SSH ni déploiement production sans autorisation. Ne pas exécuter de changement destructif ni stocker de credentials.

Critère de validation du MVP — Valider le YAML généré et vérifier que le dry-run laisse le système intact.

## Vérification

uv run --isolated --no-project --python 3.12 python -m unittest test_setup.py

Ce contrôle vérifie uniquement les prérequis et la documentation. Lors du premier développement, verrouiller les dépendances et ajouter le test fonctionnel décrit ci-dessus.
