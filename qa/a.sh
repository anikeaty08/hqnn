service postgresql start >/dev/null 2>&1
(redis-cli ping|grep -q PONG)||redis-server --daemonize yes >/dev/null
ls ~anike/hqnn/ ; ls ~anike/hqnn/backend/.data/storage/models/* 2>&1 | head; ls ~anike/hqnn/backend | head -30
PGPASSWORD=hqnn psql -h localhost -p 5433 -U hqnn -d postgres -c "\l" | head -20
which blender obabel; ls /mnt/c/Users/anike/Desktop/sup/backend/.env >/dev/null && echo env ok
