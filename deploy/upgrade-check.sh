#!/usr/bin/env bash
# Run from backend/ in the test build: make a database the way the previous release would, put rows in it,
# upgrade it with this code, and check the data survived.
set -e
echo "=== UPGRADE FROM PREVIOUS RELEASE"
docker exec pg psql -U hqnn -qc "create database upgrade_check"
export DATABASE_URL="postgresql+asyncpg://hqnn:hqnn@localhost:5432/upgrade_check"
(cd ../previous/backend && PYTHONPATH="$PWD" alembic upgrade head)
docker exec -i pg psql -U hqnn -d upgrade_check -v ON_ERROR_STOP=1 -q <<'SQL'
insert into users (id, cognito_sub, email, created_at, memory_enabled, email_alerts) values ('00000000-0000-0000-0000-000000000001','s1','a@x.test',now(),true,true);
insert into projects (id, name, created_by, created_at, updated_at) values ('00000000-0000-0000-0000-000000000002','P','00000000-0000-0000-0000-000000000001',now(),now());
insert into molecules (id, inchikey, canonical_smiles, name, created_at) values ('00000000-0000-0000-0000-000000000003','AAAAAAAAAAAAAA-BBBBBBBBBB-N','CCO','my name',now());
insert into project_molecules (id, project_id, molecule_id, stage, added_at) values ('00000000-0000-0000-0000-000000000004','00000000-0000-0000-0000-000000000002','00000000-0000-0000-0000-000000000003','new',now());
insert into molecules (id, inchikey, canonical_smiles, name, created_at) values ('00000000-0000-0000-0000-000000000006','CCCCCCCCCCCCCC-DDDDDDDDDD-N','CCC','second name',now());
insert into project_molecules (id, project_id, molecule_id, stage, label, added_at) values ('00000000-0000-0000-0000-000000000007','00000000-0000-0000-0000-000000000002','00000000-0000-0000-0000-000000000006','new','my label',now());
insert into api_keys (id, user_id, name, prefix, key_hash, created_at) values ('00000000-0000-0000-0000-000000000005','00000000-0000-0000-0000-000000000001','old','hq_old','h',now());
SQL
alembic upgrade head
docker exec pg psql -U hqnn -d upgrade_check -tAc "select 'label=' || label || ' notes=' || coalesce(notes,'') from project_molecules; select 'key=' || scope || ',' || coalesce(expires_at::text,'never') from api_keys"
test "$(docker exec pg psql -U hqnn -d upgrade_check -tAc "select label from project_molecules where id = '00000000-0000-0000-0000-000000000004'")" = "my name"
test "$(docker exec pg psql -U hqnn -d upgrade_check -tAc "select label || '/' || notes from project_molecules where id = '00000000-0000-0000-0000-000000000007'")" = "my label/Also called second name"
test "$(docker exec pg psql -U hqnn -d upgrade_check -tAc 'select scope from api_keys')" = "full"
echo "upgrade check passed"
python ../deploy/delete-check.py
export DATABASE_URL="postgresql+asyncpg://hqnn:hqnn@localhost:5432/hqnn"
