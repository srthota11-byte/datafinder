# Phase 4A local stack

## Fresh Compose fixture

Run from the repository root on a host with Docker and the Compose plug-in.
Use a dedicated project name for the fixture volume. The PostgreSQL-only
Compose command from earlier phases still works without `--profile stack`.

```sh
export POSTGRES_DB=datafinder_compose_browser_test
export POSTGRES_USER=datafinder POSTGRES_PASSWORD=local_dummy
export DATAFINDER_STACK_MODE=fixture DATAFINDER_WEB_PORT=3450 DATAFINDER_API_PORT=8945
docker compose -p datafinder-fixture --profile stack config --quiet
docker compose -p datafinder-fixture --profile stack up -d --build --wait --wait-timeout 180 frontend
curl -fsS http://127.0.0.1:3450/health
npm --prefix frontend ci
(cd frontend && npx playwright install chromium)
DATAFINDER_EXTERNAL_WEB=1 DATAFINDER_EXPERIMENTAL_SMOKE=1 DATAFINDER_PROFILE_SMOKE=1 DATAFINDER_WORKSPACE_SMOKE=1 DATAFINDER_STATS_SMOKE=1 npm --prefix frontend run test:browser
```

Ports on the host bind to loopback. PostgreSQL readiness gates the
one-shot migration and seed service. API startup waits for that service
to exit successfully, and frontend startup waits for API health. Fixture
seed work is serialized per database and is safe to repeat on the same
fixture. It produces six fictional identities, including a synthetic CSV
profile, and uses the deterministic fixture encoder. It makes no provider
requests and downloads no model. The first image build needs access to the
pinned registries and locked Python and npm dependencies. The GitHub
Actions workflow runs the same smoke, attaching Chromium to the running
stack. [Compose dependency startup](https://docs.docker.com/compose/how-tos/startup-order/)

```sh
docker compose -p datafinder-fixture --profile stack stop
docker compose -p datafinder-fixture --profile stack up -d --wait --wait-timeout 180 frontend
docker compose -p datafinder-fixture --profile stack down
```

Those commands retain the named volume. Use the same project name and
database variables when starting it again. Environment changes to
`POSTGRES_DB` only take effect on PostgreSQL's first initialization of
an empty volume. Use a fresh project name to initialize a separate stack.

## Native fixture and product startup

Use PostgreSQL 17 with pgvector, Python 3.12 and Node 24 or later. These
commands target the existing native cluster and a new database.

```sh
PG=/opt/homebrew/opt/postgresql@17/bin
export PGHOST="$PWD/.local" PGPORT=55439 PGUSER=datafinder
"$PG/createdb" datafinder_phase4a_clean_browser_test
export DATAFINDER_DATABASE_URL="postgresql+psycopg://datafinder@/datafinder_phase4a_clean_browser_test?host=$PGHOST&port=$PGPORT"
uv sync --offline --locked --python 3.12
uv run --offline --no-sync python -m datafinder.startup fixture
uv run --offline --no-sync uvicorn tests.experimental_app:app --host 127.0.0.1 --port 8950
```

In a second terminal, build and run the frontend. For a fresh checkout
without dependency caches, omit `--offline` from the initial `uv sync`
and run `npm --prefix frontend ci` before the build.

```sh
export DATAFINDER_API_ORIGIN=http://127.0.0.1:8950 NEXT_TELEMETRY_DISABLED=1
npm --prefix frontend run build
npm --prefix frontend run start -- --hostname 127.0.0.1 --port 3451
```

The container-equivalent standalone build uses
`DATAFINDER_STANDALONE=1 npm --prefix frontend run build`. Locally, copy
`frontend/.next/static` into `frontend/.next/standalone/.next/`. Run
`HOSTNAME=127.0.0.1 PORT=3451 node frontend/.next/standalone/server.js`
with the API origin above.

Product preparation requires a separate copy of the Phase 3B database.
No providers are contacted. Start the released code with lexical search as
the default. To enable semantic and hybrid candidates on the native copy,
provision the pinned model once through the encoder CLI or reuse the
verified local artifacts. Sync the `semantic` extra, then start the API
with `DATAFINDER_SEMANTIC=1`. The product copy already contains current
vectors. The fixture and demo use distinct databases and configurations.

```sh
"$PG/createdb" datafinder_phase4a
"$PG/pg_dump" -Fc -d datafinder_phase3b -f .local/phase3b-copy-for-4a.dump
"$PG/pg_restore" --exit-on-error -d datafinder_phase4a .local/phase3b-copy-for-4a.dump
export DATAFINDER_DATABASE_URL="postgresql+psycopg://datafinder@/datafinder_phase4a?host=$PGHOST&port=$PGPORT"
uv run --offline --no-sync python -m datafinder.startup product
uv run --offline --no-sync alembic check
uv run --offline --no-sync uvicorn datafinder.api:app --host 127.0.0.1 --port 8947
```

A local Compose product copy can use `DATAFINDER_STACK_MODE=product`
with an explicit `POSTGRES_DB=datafinder_phase4a` and a separate project
name. Start PostgreSQL, restore the custom-format dump with a PostgreSQL
17 client from the host, then start the stack. The stock images keep
semantic disabled and omit model files. The legacy local dummy password is
for loopback development. Hosted configuration needs a managed secret and
a separate read-only connection URL.

## Rollback

Before migrations, save a custom-format dump with PostgreSQL 17 and keep
the current active database or volume. To roll back, restore into a
separately named database, verify its Alembic revision and read endpoints,
then point the previous app build at that database. Keep the candidate
database for diagnosis. Reapply migrations on a copy before switching
back. The tested `alembic downgrade 0004` drops the Phase 3B loader grant
table. Re-upgrade recreates the schema, and restoring grant data requires
the pre-change backup. Avoid using a schema downgrade as a data recovery
procedure. Take a fresh backup before changing a database that contains
new evidence.
