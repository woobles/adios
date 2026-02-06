#!/bin/bash
# Adios Railway Deployment Script
# Run this from the adios directory after installing Railway CLI

set -e

echo "🚀 Adios Railway Deployment"
echo "=========================="
echo ""

# Check if railway CLI is installed
if ! command -v railway &> /dev/null; then
    echo "❌ Railway CLI not found. Install it first:"
    echo "   brew install railway"
    echo "   # or"
    echo "   npm install -g @railway/cli"
    exit 1
fi

# Check if logged in
if ! railway whoami &> /dev/null; then
    echo "📝 Please login to Railway..."
    railway login
fi

echo "✅ Railway CLI ready"
echo ""

# Initialize project if not already
if [ ! -f ".railway/config.json" ]; then
    echo "📦 Creating new Railway project..."
    railway init
    echo ""
fi

# Add PostgreSQL
echo "🐘 Adding PostgreSQL database..."
railway add --plugin postgresql || echo "   (PostgreSQL may already exist)"

# Add Redis
echo "📮 Adding Redis..."
railway add --plugin redis || echo "   (Redis may already exist)"

echo ""
echo "🌐 Deploying web service..."
railway up

echo ""
echo "✅ Web service deployed!"
echo ""
echo "📋 Next steps (do these in the Railway dashboard):"
echo ""
echo "1. Create 'worker' service:"
echo "   - New → Service → Empty Service → Name: worker"
echo "   - Settings → Build → Dockerfile path: Dockerfile.worker"
echo "   - Add shared environment variables"
echo "   - Connect to same repo and deploy"
echo ""
echo "2. Create 'beat' service:"
echo "   - New → Service → Empty Service → Name: beat"
echo "   - Settings → Build → Dockerfile path: Dockerfile.beat"
echo "   - Add shared environment variables"
echo "   - Connect to same repo and deploy"
echo ""
echo "3. Add environment variables to ALL services:"
echo "   DATABASE_URL=\${{Postgres.DATABASE_URL}}"
echo "   REDIS_URL=\${{Redis.REDIS_URL}}"
echo "   GOOGLE_API_KEY=<your-key>"
echo "   BASE_URL=<your-railway-url>"
echo "   STORAGE_PATH=/var/adios/audio"
echo ""
echo "4. Add a shared volume at /var/adios/audio for web & worker"
echo ""
echo "5. Run migrations:"
echo "   railway run alembic upgrade head"
echo ""
echo "6. Generate a public domain in Settings → Networking"
echo ""
echo "🎉 Done! See DEPLOY_RAILWAY.md for detailed instructions."
