# Twiggy Genie — Render Free + Neon Free Deployment Guide

Target architecture:
- **Web Service**: Render Free Web Service (Python 3, 512 MB RAM)
- **Database**: Neon Free PostgreSQL (`postgresql://...?sslmode=require`)
- **App Server**: Single Uvicorn worker (`--workers 1`) bound to `0.0.0.0:$PORT`

---

## 1. Neon Free PostgreSQL Setup

1. Create a free Neon project and database (e.g. `neondb`).
2. Copy the **Connection String** (e.g. `postgresql://user:pass@ep-xxxx.region.aws.neon.tech/neondb?sslmode=require`).
3. `requirements.txt` includes `psycopg[binary]>=3.2.0`, and `app/database.py` configures `pool_pre_ping=True` and `pool_recycle=300` to handle Neon serverless idle disconnects cleanly. `postgres://` URLs are automatically normalized to `postgresql://`.

---

## 2. Render Free Web Service Configuration

Create a **Web Service** connected to your GitHub repository:
- **Environment**: `Python 3`
- **Build Command**:
  ```bash
  pip install --upgrade pip && pip install -r requirements.txt
  ```
- **Start Command**:
  ```bash
  uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1 --proxy-headers
  ```
  - `--workers 1` is required because `MCPServer`'s `StreamableHTTPSessionManager` stores active MCP transport sessions in process memory.
  - `--proxy-headers` handles Render's TLS reverse proxy without blindly trusting all forwarded headers via `*`.

---

## 3. Render Environment Variables

Set these in the Render **Environment** tab:

| Variable | Value |
|---|---|
| `APP_NAME` | `Twiggy Genie` |
| `ENVIRONMENT` | `production` |
| `DEBUG` | `false` |
| `DATABASE_URL` | `<your-neon-postgresql-connection-string>` |
| `SECRET_KEY` | `<strong-random-string-at-least-32-chars>` |
| `JWT_ALGORITHM` | `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `1440` |
| `DATASET_DIR` | `data/twiggy_genie_v1` |
| `SEED_ON_STARTUP` | `true` |
| `ORDER_CONFIRMATION_EXPIRE_MINUTES` | `10` |
| `HIGH_VALUE_ORDER_THRESHOLD` | `2000.0` |
| `GEMINI_API_KEY` | `<your-gemini-api-key>` |
| `GEMINI_MODEL` | `gemini-2.5-flash` |
| `GEMINI_TIMEOUT_SECONDS` | `30.0` |
| `MCP_ALLOWED_HOSTS` | `127.0.0.1:*,localhost:*` *(Render's `RENDER_EXTERNAL_HOSTNAME` is automatically added)* |
| `MCP_ALLOWED_ORIGINS` | `http://127.0.0.1:*,http://localhost:*` *(`https://<RENDER_EXTERNAL_HOSTNAME>` is automatically added)* |

> **Notes**:
> - Startup will fail fast if `ENVIRONMENT=production` and `SECRET_KEY` is missing, shorter than 32 characters, or left as the dev default, or if `MCP_ALLOWED_HOSTS`/`MCP_ALLOWED_ORIGINS` contains `*`.
> - On Render, `PORT` is automatically injected, and Genie communicates with `/mcp` locally via `http://127.0.0.1:$PORT/mcp` instead of hairpinning through the external HTTPS proxy.

---

## 4. Verification After Deployment

1. `GET https://<your-app>.onrender.com/health` → `{"status":"ok","database":"connected","restaurants":120,"dishes":3000}`
2. `GET https://<your-app>.onrender.com/` → Genie Web UI
3. `POST https://<your-app>.onrender.com/api/eval/token` → Returns fresh bearer token
4. `POST https://<your-app>.onrender.com/mcp` → Authenticated Streamable HTTP MCP endpoint
