#!/bin/bash
# start services + api + workers; keep session alive
S=/mnt/c/Users/anike/AppData/Local/Temp/claude/s/527204161754/scratchpad
service postgresql start >/dev/null 2>&1
(redis-cli ping|grep -q PONG)||redis-server --daemonize yes >/dev/null
rsync -a --delete --exclude .venv --exclude .data --exclude __pycache__ --exclude .env /mnt/c/Users/anike/Desktop/sup/backend/ /home/anike/hqnn/backend/
chown -R anike:anike /home/anike/hqnn/backend
mkdir -p /home/anike/hqnn/backend/.data/storage/models
cp -r $S/kg2/models/* /home/anike/hqnn/backend/.data/storage/models/
chown -R anike:anike /home/anike/hqnn/backend/.data
export PGPASSWORD=hqnn
psql -h localhost -p 5433 -U hqnn -d postgres -c "DROP DATABASE IF EXISTS hqnn_qa" -c "CREATE DATABASE hqnn_qa"
psql -h localhost -p 5433 -U hqnn -d hqnn_qa -c "CREATE EXTENSION IF NOT EXISTS vector" -c "CREATE EXTENSION IF NOT EXISTS pg_trgm" 2>&1 | tail -2
pkill -f "uvicorn app.main" ; pkill -f "app.worker"; sleep 1
cat > /home/anike/hqnn/runenv.sh <<EOF
set -a
source /mnt/c/Users/anike/Desktop/sup/backend/.env
set +a
export APP_ENV=local AUTH_MODE=local QUEUE_BACKEND=redis STORAGE_BACKEND=local EMBEDDING_BACKEND=hash OPENAI_MODEL=gpt-4.1
export REDIS_URL=redis://localhost:6379/0
export DATABASE_URL=postgresql+asyncpg://hqnn:hqnn@localhost:5433/hqnn_qa
source /home/anike/hqnn/venv/bin/activate
cd /home/anike/hqnn/backend
EOF
chown anike:anike /home/anike/hqnn/runenv.sh
su anike -c 'source /home/anike/hqnn/runenv.sh && alembic upgrade head' 2>&1 | tail -5
su anike -c 'source /home/anike/hqnn/runenv.sh && nohup uvicorn app.main:app --port 8000 > /home/anike/hqnn/api.log 2>&1 &'
su anike -c 'source /home/anike/hqnn/runenv.sh && nohup python -m app.worker --queue cpu > /home/anike/hqnn/w_cpu.log 2>&1 &'
su anike -c 'source /home/anike/hqnn/runenv.sh && nohup python -m app.worker --queue heavy > /home/anike/hqnn/w_heavy.log 2>&1 &'
sleep 12
curl -s localhost:8000/health; curl -s localhost:8000/ready
exec sleep 100000