-- niceflux's own database role: it owns the `niceflux` schema and can only read the Miniflux tables
-- it needs. Safe to run any number of times.
--
-- The `niceflux-db-init` service in docker-compose.yml runs this same SQL on every `docker compose up`,
-- so you normally don't need this file. To run it by hand, as Miniflux's Postgres superuser, from
-- the folder with your docker-compose.yml:
--
--   docker compose exec -T db psql -U miniflux miniflux -v ON_ERROR_STOP=1 -v pw=YOUR_PASSWORD < init-niceflux.sql
--
-- Use letters and digits only for the password: it also goes into niceflux's DATABASE_URL.
SELECT 'CREATE ROLE niceflux LOGIN' WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'niceflux')\gexec
ALTER ROLE niceflux PASSWORD :'pw';
CREATE SCHEMA IF NOT EXISTS niceflux AUTHORIZATION niceflux;
ALTER SCHEMA niceflux OWNER TO niceflux;
GRANT USAGE ON SCHEMA public TO niceflux;
GRANT SELECT ON public.entries, public.feeds, public.categories, public.schema_version TO niceflux;
