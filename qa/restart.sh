#!/bin/bash
S=/mnt/c/Users/anike/AppData/Local/Temp/claude/s/527204161754/scratchpad/qa
rsync -a --delete --exclude .venv --exclude .data --exclude __pycache__ --exclude .env /mnt/c/Users/anike/Desktop/sup/backend/ /home/anike/hqnn/backend/
chown -R anike:anike /home/anike/hqnn/backend
cp $S/patch_runner.py /tmp/pr.py; python3 /tmp/pr.py
pkill -f "uvicorn app.main"; pkill -f "app.worker"; sleep 1
for q in "uvicorn app.main:app --port 8000:api" "python -m app.worker --queue cpu:w_cpu" "python -m app.worker --queue heavy:w_heavy"; do
  cmd="${q%%:*}"; 
done
su anike -c 'source /home/anike/hqnn/runenv.sh && nohup uvicorn app.main:app --port 8000 > /home/anike/hqnn/api.log 2>&1 &'
su anike -c 'source /home/anike/hqnn/runenv.sh && nohup python -m app.worker --queue cpu > /home/anike/hqnn/w_cpu.log 2>&1 &'
su anike -c 'source /home/anike/hqnn/runenv.sh && nohup python -m app.worker --queue heavy > /home/anike/hqnn/w_heavy.log 2>&1 &'
sleep 15; curl -s localhost:8000/ready; echo; ps aux | grep "app.worker" | grep -v grep | wc -l; tail -3 /home/anike/hqnn/w_cpu.log | cut -c1-200
