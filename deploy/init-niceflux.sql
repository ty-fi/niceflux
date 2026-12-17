-- Give niceflux its own login role: it owns the `niceflux` schema and can only read the Miniflux
-- tables it needs. Run once against Miniflux's database as a superuser, e.g.:
--   docker compose exec -T db psql -U miniflux miniflux < deploy/init-niceflux.sql
-- Then use postgres://niceflux:<password>@db/miniflux as niceflux's DATABASE_URL.
CREATE ROLE niceflux LOGIN PASSWORD 'change-me';
CREATE SCHEMA IF NOT EXISTS niceflux AUTHORIZATION niceflux;
GRANT USAGE ON SCHEMA public TO niceflux;
GRANT SELECT ON public.entries, public.feeds, public.categories, public.schema_version TO niceflux;
