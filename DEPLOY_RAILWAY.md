# Deploying Adios to Railway

This guide walks you through deploying Adios to Railway with PostgreSQL, Redis, and all required services.

## Prerequisites

- [Railway account](https://railway.app) (free tier available)
- [Railway CLI](https://docs.railway.app/develop/cli) installed
- Your Gemini API key ready

## Quick Deploy Steps

### 1. Install Railway CLI

```bash
# macOS
brew install railway

# or via npm
npm install -g @railway/cli

# or via shell script
curl -fsSL https://railway.app/install.sh | sh
```

### 2. Login to Railway

```bash
railway login
```

### 3. Create a New Project

```bash
cd /path/to/adios
railway init
```

Select "Empty Project" when prompted.

### 4. Add PostgreSQL Database

```bash
railway add --plugin postgresql
```

### 5. Add Redis

```bash
railway add --plugin redis
```

### 6. Deploy the Web Service

```bash
# Link to the project and deploy
railway up
```

This deploys using the main `Dockerfile` (the FastAPI web server).

### 7. Create Worker Service

In the Railway dashboard (https://railway.app/dashboard):

1. Open your project
2. Click "New" → "Service" → "Empty Service"
3. Name it `worker`
4. Go to Settings → Build → Change Dockerfile path to `Dockerfile.worker`
5. Connect to your GitHub repo or deploy from local:
   ```bash
   railway link  # select the worker service
   railway up
   ```

### 8. Create Beat Service (Scheduler)

Repeat the above for the beat service:

1. Click "New" → "Service" → "Empty Service"
2. Name it `beat`
3. Settings → Build → Dockerfile path: `Dockerfile.beat`
4. Deploy

### 9. Configure Environment Variables

For each service (web, worker, beat), add these environment variables in the Railway dashboard:

**Required for all services:**
```
DATABASE_URL=${{Postgres.DATABASE_URL}}
REDIS_URL=${{Redis.REDIS_URL}}
GOOGLE_API_KEY=your-gemini-api-key-here
```

**Additional for web service:**
```
BASE_URL=https://your-app.railway.app
STORAGE_PATH=/var/adios/audio
SECRET_KEY=generate-a-random-string-here
```

**Note:** Railway automatically injects `${{Postgres.DATABASE_URL}}` and `${{Redis.REDIS_URL}}` from the plugin services.

### 10. Add Persistent Storage (for audio files)

In the Railway dashboard for the `web` and `worker` services:
1. Go to Settings → Volumes
2. Add a volume mounted at `/var/adios/audio`
3. Use the same volume for both services

### 11. Run Database Migrations

After the first deployment:

```bash
railway run alembic upgrade head
```

### 12. Get Your Public URL

In the Railway dashboard:
1. Select the `web` service
2. Go to Settings → Networking
3. Click "Generate Domain" to get a public URL

## Architecture on Railway

```
┌─────────────────────────────────────────────────────────┐
│                    Railway Project                       │
│                                                          │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐              │
│  │   web    │  │  worker  │  │   beat   │              │
│  │ (FastAPI)│  │ (Celery) │  │(Scheduler)│              │
│  └────┬─────┘  └────┬─────┘  └────┬─────┘              │
│       │             │              │                    │
│       └─────────────┼──────────────┘                    │
│                     │                                    │
│       ┌─────────────┼─────────────┐                     │
│       │             │             │                     │
│  ┌────▼────┐  ┌─────▼────┐  ┌────▼─────┐              │
│  │PostgreSQL│  │  Redis   │  │  Volume  │              │
│  │(Database)│  │ (Queue)  │  │ (Audio)  │              │
│  └──────────┘  └──────────┘  └──────────┘              │
└─────────────────────────────────────────────────────────┘
```

## Estimated Costs

Railway's pricing (as of 2024):
- **Hobby Plan**: $5/month includes $5 of usage
- **PostgreSQL**: ~$0.000231/GB/hour
- **Redis**: ~$0.000231/GB/hour
- **Services**: ~$0.000231/vCPU/minute

For a small podcast app with moderate usage, expect **$5-15/month**.

## Troubleshooting

### Check Logs
```bash
railway logs
```

### Connect to Database
```bash
railway connect postgresql
```

### Run One-off Commands
```bash
railway run python -c "from src.models import Base; print('Models OK')"
```

### Restart Services
Use the Railway dashboard to restart individual services.

## Alternative: One-Click Deploy with Template

You can also create a Railway template by pushing to GitHub and using Railway's template feature. This allows one-click deploys for others.
