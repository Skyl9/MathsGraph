# Rapport d'Audit DevSecOps - Configuration & Environnement

## Résumé Exécutif
L'audit de la configuration et des environnements des projets MathGraph (Backend et Frontend) a révélé **plusieurs vulnérabilités critiques**.
Les problèmes majeurs concernent une configuration CORS permissive en production, des valeurs par défaut pour les clés secrètes non bloquées en production et l'absence totale de documentation d'environnement (`.env.example`).

## 1. Fuites & Secrets en dur
- **Backend (`app/core/config.py`)** : Plusieurs secrets utilisent des valeurs par défaut statiques qui ne sont pas bloquées en production.
  - `SECRET_KEY = "default_secret_key_for_dev_change_in_prod"`
  - `PASSWORD_SALT = "dev_password_salt"`
  - `DB_PASSWORD = "password"`
- **Backend (`.env`)** : Un mot de passe d'application SMTP semble renseigné de manière réelle (`SMTP_PASSWORD="zdwl rysn hear awqq"`). Bien que ce soit dans `.env`, l'absence de `.env.example` augmente le risque de commit accidentel de ce fichier.
- **Frontend** : Aucun secret ou clé API n'a été détecté en dur dans le code (`src/`).

## 2. Synchronisation `.env`
| Projet | `.env` présent ? | `.env.example` présent ? | Constat |
|--------|----------------|------------------------|---------|
| Backend | Oui | **Non** | Les développeurs n'ont pas de template clair pour configurer le backend. |
| Frontend| Oui | **Non** | Les variables attendues par Vite ne sont pas documentées. |

## 3. Audit Pydantic (Backend)
Le fichier `app/core/config.py` présente plusieurs faiblesses structurelles et de sécurité :
1. **Vulnérabilité CORS Critique** : `BACKEND_CORS_ORIGINS` possède une valeur par défaut de `["*"]`. La fonction `get_settings()` remplace cette valeur par des origines strictes **uniquement** si l'environnement est `development`. En production, la valeur reste `["*"]`, exposant potentiellement l'API !
2. **Absence de validation stricte en production** : Il n'y a aucun validateur (`@field_validator`) pour empêcher le lancement de l'application si `ENVIRONMENT == "production"` et que `SECRET_KEY` ou `DB_PASSWORD` utilisent leurs valeurs par défaut non sécurisées.
3. **Formatage de la Base de Données** : La connexion à la DB est construite manuellement via une chaîne formatée (f-string) au lieu de tirer parti des types validés de Pydantic comme `PostgresDsn`.

## 4. Audit Vite/React (Frontend)
1. **Préfixe VITE_** : Les variables configurées (`VITE_BACKEND_LINK`, `VITE_PORT`) respectent bien le préfixe. Les autres variables sans préfixe (`GENERATE_SOURCEMAP`, `NODE_ENV`) sont légitimes car exploitées par Node/Vite directement.
2. **Typage strict manquant** : Le fichier `src/vite-env.d.ts` est vierge de tout typage. Aucune interface `ImportMetaEnv` n'est définie, ce qui empêche TypeScript de valider correctement `import.meta.env.VITE_BACKEND_LINK` dans le code.
3. **Exposition de Secrets** : Aucun secret backend n'a été exposé accidentellement via le préfixe VITE_.

## 5. Plan d'Action
- [ ] **Urgent** : Modifier la logique de `get_settings()` dans `config.py` pour bloquer `["*"]` en production et restreindre le CORS aux domaines attendus.
- [ ] **Urgent** : Ajouter des validateurs Pydantic pour interdire l'utilisation des valeurs par défaut de `SECRET_KEY` et `PASSWORD_SALT` en production.
- [ ] **Important** : Créer les fichiers `.env.example` pour le backend et le frontend.
- [ ] **Qualité** : Typer les variables d'environnement frontend dans `src/vite-env.d.ts` via l'interface `ImportMetaEnv`.
- [ ] **Qualité** : Utiliser `PostgresDsn` dans `app/core/config.py` pour la validation d'URL de base de données.
