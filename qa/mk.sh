source /home/anike/hqnn/venv/bin/activate
ls /home/anike/hqnn/venv/bin | grep -i -E "mk_|meeko"
cd /tmp && curl -s https://files.rcsb.org/download/1M17.pdb -o 1m17.pdb && grep -v HETATM 1m17.pdb | grep -v "^CONECT" > rec.pdb
mk_prepare_receptor.py --read_pdb rec.pdb -o rec -p 2>&1 | tail -15
echo rc=$?; ls -la rec* | head