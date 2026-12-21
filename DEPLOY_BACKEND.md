# Despliegue backend (Debian)

Ejecutar en el servidor como usuario con acceso a Docker:

```bash
cd ~/sistemas/sipe-sipe-gestion-deploy
git status
git pull origin main

docker compose build backend
docker compose up -d

docker compose exec backend alembic upgrade head
docker compose exec backend python -m app.scripts.seed

docker compose ps
docker compose exec backend alembic current
```

Alembic esperado: **`gestion_0008`** (o la head vigente en `alembic heads`).

No usar `docker compose down -v`. No recrear el usuario admin.

Verificar CORS en `.env` del servidor (sin commitear secretos):

- `CORS_ALLOW_ORIGINS` debe incluir `https://gestion.sipesipe.gob.bo`
- `CORS_ALLOW_CREDENTIALS=true`
- Cookies refresh: `Secure` en producción HTTPS