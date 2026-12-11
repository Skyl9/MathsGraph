# Rapport d'Audit Infrastructure Docker & Sécurité
## Projet: MathGraph (Backend & Frontend)

### 1. Résumé Exécutif
**Score de Sécurité & Fiabilité : 60/100**

L'infrastructure actuelle possède de bonnes bases (images minimalistes `alpine`/`slim`, build multi-stage sur le frontend, séparation des variables d'environnement), mais présente plusieurs lacunes critiques en termes de sécurité système et d'orchestration.

**Vulnérabilités et problèmes les plus urgents :**
- 🔴 **Exécution en tant que root** : Les conteneurs backend (FastAPI) et frontend (Nginx) s'exécutent avec les privilèges `root`.
- 🔴 **Absence de limites de ressources** : Le fichier `docker-compose.prod.yml` ne définit aucune limite de CPU/RAM, exposant le serveur hôte à un risque de saturation (OOM / DoS).
- 🔴 **En-têtes de sécurité web manquants** : Les configurations Nginx ne protègent pas contre les attaques XSS, Clickjacking ou l'exploitation de failles connues (fuite de la version via `server_tokens`).

---

### 2. Audit des Dockerfile

#### 2.1 Backend (FastAPI)
**Problèmes :**
- Le cache des dépendances n'est pas optimisé car l'installation (`uv sync`) est faite *après* avoir copié tout le code source (`COPY . /app`). Toute modification du code invalide le cache des dépendances.
- Le conteneur s'exécute en tant qu'utilisateur `root`.

**Snippet de correction recommandé :**
```dockerfile
# Use a lightweight official Python image as the base
FROM python:3.13-slim

# Install PostgreSQL system dependencies
RUN apt-get update && apt-get install -y libpq5 && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

# Optimisation du cache : copier uniquement les fichiers de lock/deps d'abord
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-cache

# Copie du reste de l'application
COPY . /app

# Sécurité : Création et utilisation d'un utilisateur non-root
RUN useradd -m appuser && chown -R appuser /app
USER appuser

EXPOSE 8000

CMD /app/.venv/bin/uvicorn app.main:app --host :: --port ${PORT:-8000} --workers 2
```

#### 2.2 Frontend (React / Nginx)
**Problèmes :**
- L'image de build (`node:22-alpine`) est bien gérée avec une optimisation du cache de dépendances.
- L'image finale Nginx s'exécute par défaut en tant que `root`.

**Snippet de correction recommandé (ajout avant EXPOSE) :**
```dockerfile
# Ajustement des permissions pour l'utilisateur non-root nginx
RUN chown -R nginx:nginx /usr/share/nginx/html /var/cache/nginx /var/log/nginx /etc/nginx/conf.d
RUN touch /var/run/nginx.pid && chown -R nginx:nginx /var/run/nginx.pid

USER nginx
```

---

### 3. Audit Nginx (Sécurité Web)

**Problèmes (Front et Back) :**
- Fuite d'informations serveur via l'en-tête `Server: nginx/x.x.x`.
- Manque des headers essentiels : HSTS, X-Frame-Options, X-Content-Type-Options, CSP, et Referrer-Policy.

**Snippet de configuration recommandé (à ajouter dans le bloc `http` ou `server`) :**
```nginx
# Masquer la version de Nginx
server_tokens off;

# Headers de sécurité
add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
add_header X-Frame-Options "SAMEORIGIN" always;
add_header X-Content-Type-Options "nosniff" always;
add_header Content-Security-Policy "default-src 'self'; connect-src 'self' https://votre-backend-url.com; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline';" always;
add_header Referrer-Policy "strict-origin-when-cross-origin" always;
```

---

### 4. Audit Docker Compose (Orchestration)

**Problèmes :**
- Les politiques de redémarrage (`restart: always`) sont bien définies.
- Les données PostgreSQL sont bien persistées avec `postgres_data`.
- 🔴 **Limites de ressources (CPU/RAM)** : Non définies. Un conteneur défaillant pourrait utiliser 100% du CPU.

**Snippet de correction recommandé (pour les services backend, frontend, db, etc.) :**
```yaml
  backend:
    image: ghcr.io/${GITHUB_REPOSITORY_OWNER}/mathsgraph-backend:latest
    container_name: mathsgraph-backend
    restart: always
    deploy:
      resources:
        limits:
          cpus: '0.5'
          memory: 512M
        reservations:
          cpus: '0.1'
          memory: 128M
    # ... suite de la configuration
```

---

### 5. Audit de env.sh (Frontend)

- Le script d'injection `env.sh` gère correctement `VITE_BACKEND_LINK`.
- Il ne divulgue pas de secrets systèmes ou l'intégralité du contexte Docker.
- Les permissions d'exécution (`chmod +x`) sont bien assignées dans le Dockerfile.

---

### 6. Plan d'Action DevOps

- 🔴 **Bloquant** : Ajouter des limites de ressources (CPU/RAM) dans `docker-compose.prod.yml` pour prévenir la saturation du serveur hôte.
- 🔴 **Bloquant** : Implémenter l'utilisateur non-root dans le Dockerfile du Backend.
- 🟠 **Important** : Ajouter `server_tokens off;` et les en-têtes de sécurité (HSTS, CSP, X-Frame-Options) sur les deux serveurs Nginx.
- 🟠 **Important** : Implémenter l'utilisateur non-root dans le conteneur Nginx Frontend.
- 🟡 **Optimisation** : Corriger l'ordre des commandes COPY/RUN dans le Dockerfile du backend pour profiter correctement du cache des dépendances (via `pyproject.toml` et `uv.lock`).
