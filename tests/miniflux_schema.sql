-- The parts of Miniflux 2.3.6's schema (schema_version 137) that niceflux reads.
-- Column names and types follow internal/database/migrations.go; unused columns are left out.
DROP SCHEMA IF EXISTS niceflux CASCADE;
DROP TABLE IF EXISTS public.entries, public.feeds, public.categories, public.users, public.schema_version CASCADE;
DROP TYPE IF EXISTS public.entry_status;

CREATE TABLE public.schema_version (version text NOT NULL);
INSERT INTO public.schema_version (version) VALUES ('137');

CREATE TABLE public.users (
    id        serial PRIMARY KEY,
    username  text NOT NULL UNIQUE
);

CREATE TABLE public.categories (
    id             serial PRIMARY KEY,
    user_id        int NOT NULL REFERENCES public.users (id) ON DELETE CASCADE,
    title          text NOT NULL,
    hide_globally  boolean NOT NULL DEFAULT false,
    UNIQUE (user_id, title)
);

CREATE TABLE public.feeds (
    id             bigserial PRIMARY KEY,
    user_id        int NOT NULL REFERENCES public.users (id) ON DELETE CASCADE,
    category_id    int NOT NULL REFERENCES public.categories (id) ON DELETE CASCADE,
    title          text NOT NULL,
    feed_url       text NOT NULL,
    site_url       text NOT NULL,
    disabled       boolean DEFAULT false,
    hide_globally  boolean NOT NULL DEFAULT false,
    UNIQUE (user_id, feed_url)
);

CREATE TYPE public.entry_status AS enum ('unread', 'read', 'removed');

CREATE TABLE public.entries (
    id            bigserial PRIMARY KEY,
    user_id       int NOT NULL REFERENCES public.users (id) ON DELETE CASCADE,
    feed_id       bigint NOT NULL REFERENCES public.feeds (id) ON DELETE CASCADE,
    hash          text NOT NULL,
    published_at  timestamptz NOT NULL,
    created_at    timestamptz NOT NULL DEFAULT now(),
    changed_at    timestamptz NOT NULL DEFAULT now(),
    title         text NOT NULL,
    url           text NOT NULL,
    author        text,
    content       text,
    status        public.entry_status DEFAULT 'unread',
    starred       boolean DEFAULT false,
    reading_time  int NOT NULL DEFAULT 0,
    UNIQUE (feed_id, hash)
);
