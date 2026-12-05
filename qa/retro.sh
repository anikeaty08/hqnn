su anike -c 'source /home/anike/hqnn/runenv.sh && nohup python -m app.worker --queue retro > /home/anike/hqnn/w_retro.log 2>&1 &'
sleep 8
tail -3 /home/anike/hqnn/w_retro.log | cut -c1-300
curl -s -m 10 -o /dev/null -w 'rcsb:%{http_code}\n' https://files.rcsb.org/download/1M17.pdb
which vina obabel
