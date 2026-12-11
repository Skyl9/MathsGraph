# Ancienne configuration Scaleway

Ces fichiers sont archivés et ne décrivent pas la production actuelle. Les services de production sont déployés séparément sur Railway depuis les dépôts backend et frontend.

- `deploy.yml` était un workflow manuel GitHub Actions ciblant un VPS Scaleway.
- `docker-compose.prod.yml` assemblait les images backend et frontend, PostgreSQL, Redis et Nginx pour ce VPS.
- `nginx.conf` était la configuration Nginx correspondante.

Ils sont gardés pour référence historique et ne doivent pas être relancés comme procédure de déploiement courante.
