# Safqati

Plateforme SaaS de veille, d'analyse et de gestion des marchés publics au Maroc.

## Stack

- **Frontend** : Next.js (App Router), TypeScript strict, Tailwind CSS, React Hook Form + Zod
- **Backend** : FastAPI, SQLAlchemy 2, Alembic, PostgreSQL, Argon2id, sessions en base
- **Infra** : Docker Compose, Nginx, Redis (tasks async à partir de la Phase 3)

## Démarrage rapide (Docker)

```bash
cp .env.example .env   # ajuster APP_SECRET_KEY
docker compose up --build
```

- Frontend : http://localhost:3000
- API : http://localhost:8000/docs
- Nginx : http://localhost (reverse proxy `/api` → backend)

## Développement local (sans Docker)

### Backend

```bash
cd backend
python -m venv .venv
.venv/Scripts/activate          # Windows
pip install -r requirements.txt
alembic upgrade head            # nécessite PostgreSQL (DATABASE_URL)
uvicorn app.main:app --reload
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

### Tests backend

```bash
cd backend
TEST_DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/safqati_test pytest tests/
```

## Structure

```
backend/app/        # api, core, models, schemas, services, permissions, integrations, ai, tasks
backend/migrations/ # Alembic
backend/tests/      # pytest
frontend/src/       # app (routes), components, lib (api, i18n), locales via dictionaries
infrastructure/     # docker, nginx, monitoring
docs/               # documentation projet
```

## Décisions actées (ADR à documenter dans docs/adr/)

- **Source données marchés** : import manuel au MVP (pas d'API officielle garantie — PMMP à étudier, section 9.1 du cahier des charges).
- **Fournisseur IA** : OpenAI / Azure OpenAI (couche `app/ai/` avec adaptateurs).
- **Hébergement cible** : cloud EU (OVH/Scaleway) — données hors Maroc, transfert à déclarer CNDP (loi 09-08).

## Sécurité

- Mots de passe : Argon2id, politique de complexité, reset par token hashé à usage unique.
- Sessions : token aléatoire stocké hashé (SHA-256) en base, cookie HttpOnly/SameSite=Lax.
- Rate limiting : slowapi sur les endpoints auth.
- CORS : liste blanche via `CORS_ORIGINS`.
- Aucun secret dans Git — voir `.env.example`.
