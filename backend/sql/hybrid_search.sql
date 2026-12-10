-- =============================================================================
-- StationeryIQ (Toko Anugrah) — Hybrid Search SQL & Performance Patch
-- Jalankan file ini di Supabase SQL Editor (idempotent / aman dijalankan ulang).
--
-- Skema tabel target (schema public):
--   1. products         (product_id, dataset_type, category, base_name, category_synonyms)
--   2. product_variants (variant_id, product_id, brand_or_name, variant_value, variant_type,
--                        price, search_document, fts, embedding, min_stock)
--   3. inventory_stocks (id, variant_id, stock_source, quantity)
--   4. rag_chat_logs    (id, session_id, user_query, extracted_filters,
--                        retrieved_variant_ids, bot_reply, model_name,
--                        latency_ms, is_fallback, created_at)
-- =============================================================================

-- 1. Aktifkan extension yang dibutuhkan
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- 2. Patch aman UNIQUE (variant_id, stock_source) pada public.inventory_stocks
--    (diperlukan agar upsert stok per lokasi tidak pernah menduplikasi baris)
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_index i
        JOIN pg_class t ON t.oid = i.indrelid
        JOIN pg_namespace n ON n.oid = t.relnamespace
        WHERE n.nspname = 'public'
          AND t.relname = 'inventory_stocks'
          AND i.indisunique
          AND (
              SELECT array_agg(a.attname::text ORDER BY k.ord)
              FROM unnest(i.indkey) WITH ORDINALITY AS k(attnum, ord)
              JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = k.attnum
          ) = ARRAY['variant_id', 'stock_source']
    ) THEN
        -- Bersihkan duplikat lama jika ada (pertahankan baris terbaru)
        DELETE FROM public.inventory_stocks a
        USING public.inventory_stocks b
        WHERE a.variant_id = b.variant_id
          AND a.stock_source = b.stock_source
          AND (
              a.updated_at < b.updated_at
              OR (a.updated_at = b.updated_at AND a.id < b.id)
              OR (a.updated_at IS NULL AND b.updated_at IS NOT NULL)
          );

        ALTER TABLE public.inventory_stocks
            ADD CONSTRAINT inventory_stocks_variant_id_stock_source_key
            UNIQUE (variant_id, stock_source);
    END IF;
END $$;

-- 3. Patch defensif kolom fts pada public.product_variants
--    Jika fts bukan generated column, backfill nilai NULL dan pasang trigger otomatis.
CREATE OR REPLACE FUNCTION public.sync_product_variants_fts()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.fts := to_tsvector('indonesian', COALESCE(NEW.search_document, ''));
    RETURN NEW;
END;
$$;

DO $$
DECLARE
    v_is_generated text;
BEGIN
    SELECT c.is_generated
    INTO v_is_generated
    FROM information_schema.columns c
    WHERE c.table_schema = 'public'
      AND c.table_name = 'product_variants'
      AND c.column_name = 'fts';

    IF v_is_generated = 'NEVER' THEN
        UPDATE public.product_variants
        SET fts = to_tsvector('indonesian', COALESCE(search_document, ''))
        WHERE fts IS NULL;

        DROP TRIGGER IF EXISTS trg_sync_product_variants_fts ON public.product_variants;
        CREATE TRIGGER trg_sync_product_variants_fts
            BEFORE INSERT OR UPDATE OF search_document
            ON public.product_variants
            FOR EACH ROW
            EXECUTE FUNCTION public.sync_product_variants_fts();
    END IF;
END $$;

-- 4. Index pendukung performa retrieval, filter, join stok, dan riwayat chat
CREATE INDEX IF NOT EXISTS idx_product_variants_product_id
    ON public.product_variants (product_id);

CREATE INDEX IF NOT EXISTS idx_product_variants_fts_gin
    ON public.product_variants USING gin (fts);

CREATE INDEX IF NOT EXISTS idx_product_variants_search_doc_trgm
    ON public.product_variants USING gin (search_document gin_trgm_ops);

CREATE INDEX IF NOT EXISTS idx_product_variants_variant_value_upper
    ON public.product_variants (upper(trim(variant_value)));

CREATE INDEX IF NOT EXISTS idx_products_dataset_type
    ON public.products (dataset_type);

CREATE INDEX IF NOT EXISTS idx_products_category_synonyms_gin
    ON public.products USING gin (category_synonyms);

CREATE INDEX IF NOT EXISTS idx_inventory_stocks_variant_id
    ON public.inventory_stocks (variant_id);

CREATE INDEX IF NOT EXISTS idx_rag_chat_logs_session_created
    ON public.rag_chat_logs (session_id, created_at DESC);

-- Migrasi aman dimensi kolom embedding ke vector(1024) (qwen3-embedding:0.6b / Cloud API 1024-dim).
-- Otomatis menyimpan, melepas sementara, lalu membangun ulang view dependen (mis. v_inventory_catalog)
-- beserta reloptions (mis. security_invoker) dan GRANT privileges-nya.
DO $$
DECLARE
    v_col_type text;
    v_table_oid oid := 'public.product_variants'::regclass;
    v_attnum smallint;
    v_saved_views jsonb := '[]'::jsonb;
    v_rec record;
    v_elem record;
    v_grant record;
    v_opt_clause text;
BEGIN
    SELECT a.attnum, format_type(a.atttypid, a.atttypmod)
    INTO v_attnum, v_col_type
    FROM pg_attribute a
    WHERE a.attrelid = v_table_oid
      AND a.attname = 'embedding'
      AND NOT a.attisdropped;

    IF v_col_type IS NOT NULL AND v_col_type NOT LIKE '%vector(1024)' THEN
        -- 1. Kumpulkan semua view (langsung & transitif) yang bergantung pada kolom embedding
        FOR v_rec IN
            WITH RECURSIVE dep_views(view_oid, depth) AS (
                SELECT DISTINCT rw.ev_class, 1
                FROM pg_depend d
                JOIN pg_rewrite rw ON rw.oid = d.objid
                JOIN pg_class c ON c.oid = rw.ev_class
                WHERE d.classid = 'pg_rewrite'::regclass
                  AND d.refclassid = 'pg_class'::regclass
                  AND d.refobjid = v_table_oid
                  AND d.refobjsubid = v_attnum
                  AND c.relkind = 'v'
                  AND rw.ev_class <> v_table_oid
                UNION
                SELECT DISTINCT rw.ev_class, dv.depth + 1
                FROM dep_views dv
                JOIN pg_depend d ON d.refobjid = dv.view_oid
                JOIN pg_rewrite rw ON rw.oid = d.objid
                JOIN pg_class c ON c.oid = rw.ev_class
                WHERE d.classid = 'pg_rewrite'::regclass
                  AND d.refclassid = 'pg_class'::regclass
                  AND c.relkind = 'v'
                  AND rw.ev_class <> dv.view_oid
            ),
            ordered_views AS (
                SELECT view_oid, MAX(depth) AS max_depth
                FROM dep_views
                GROUP BY view_oid
            )
            SELECT
                ov.view_oid,
                ov.max_depth,
                n.nspname AS view_schema,
                c.relname AS view_name,
                pg_get_viewdef(ov.view_oid, true) AS view_def,
                c.reloptions AS view_options,
                COALESCE(
                    (
                        SELECT jsonb_agg(
                            jsonb_build_object(
                                'privilege', acl.privilege_type,
                                'grantee', CASE
                                    WHEN acl.grantee = 0 THEN 'PUBLIC'
                                    ELSE quote_ident(pg_get_userbyid(acl.grantee))
                                END,
                                'with_grant', acl.is_grantable
                            )
                        )
                        FROM aclexplode(c.relacl) AS acl
                        WHERE acl.grantee <> c.relowner
                    ),
                    '[]'::jsonb
                ) AS view_grants
            FROM ordered_views ov
            JOIN pg_class c ON c.oid = ov.view_oid
            JOIN pg_namespace n ON n.oid = c.relnamespace
            ORDER BY ov.max_depth ASC
        LOOP
            v_saved_views := v_saved_views || jsonb_build_array(
                jsonb_build_object(
                    'schema', v_rec.view_schema,
                    'name', v_rec.view_name,
                    'def', rtrim(v_rec.view_def, '; ' || E'\n\r\t'),
                    'options', COALESCE(to_jsonb(v_rec.view_options), '[]'::jsonb),
                    'grants', v_rec.view_grants,
                    'depth', v_rec.max_depth
                )
            );
        END LOOP;

        -- 2. Lepas sementara view dependen dari depth terdalam ke paling dasar
        FOR v_elem IN
            SELECT t.val
            FROM jsonb_array_elements(v_saved_views) AS t(val)
            ORDER BY (t.val->>'depth')::integer DESC
        LOOP
            EXECUTE format(
                'DROP VIEW IF EXISTS %I.%I',
                v_elem.val->>'schema',
                v_elem.val->>'name'
            );
        END LOOP;

        -- 3. Drop index HNSW lama, bersihkan vektor dimensi lama, lalu ubah kolom ke vector(1024)
        DROP INDEX IF EXISTS public.idx_product_variants_embedding_hnsw;
        UPDATE public.product_variants SET embedding = NULL WHERE embedding IS NOT NULL;
        ALTER TABLE public.product_variants
            ALTER COLUMN embedding TYPE vector(1024);

        -- 4. Bangun ulang view dependen dari depth paling dasar ke terdalam + pulihkan reloptions & GRANT
        FOR v_elem IN
            SELECT t.val
            FROM jsonb_array_elements(v_saved_views) AS t(val)
            ORDER BY (t.val->>'depth')::integer ASC
        LOOP
            v_opt_clause := '';
            IF jsonb_array_length(v_elem.val->'options') > 0 THEN
                SELECT ' WITH (' || string_agg(opt, ', ') || ')'
                INTO v_opt_clause
                FROM jsonb_array_elements_text(v_elem.val->'options') AS opt;
            END IF;

            EXECUTE format(
                'CREATE VIEW %I.%I%s AS %s',
                v_elem.val->>'schema',
                v_elem.val->>'name',
                v_opt_clause,
                v_elem.val->>'def'
            );

            FOR v_grant IN
                SELECT g.val FROM jsonb_array_elements(v_elem.val->'grants') AS g(val)
            LOOP
                EXECUTE format(
                    'GRANT %s ON %I.%I TO %s%s',
                    v_grant.val->>'privilege',
                    v_elem.val->>'schema',
                    v_elem.val->>'name',
                    v_grant.val->>'grantee',
                    CASE WHEN (v_grant.val->>'with_grant')::boolean THEN ' WITH GRANT OPTION' ELSE '' END
                );
            END LOOP;
        END LOOP;
    END IF;
END $$;

-- Index HNSW opsional (dibuat jika kolom embedding memiliki dimensi eksplisit, mis. vector(1024))
DO $$
DECLARE
    v_typmod integer;
BEGIN
    SELECT a.atttypmod
    INTO v_typmod
    FROM pg_attribute a
    JOIN pg_class c ON c.oid = a.attrelid
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public'
      AND c.relname = 'product_variants'
      AND a.attname = 'embedding';

    IF v_typmod IS NOT NULL AND v_typmod > 0 THEN
        EXECUTE 'CREATE INDEX IF NOT EXISTS idx_product_variants_embedding_hnsw '
             || 'ON public.product_variants USING hnsw (embedding vector_cosine_ops)';
    END IF;
END $$;

-- 5. Hapus overload lama hybrid_search_inventory agar PostgREST tidak ambigu
DO $$
DECLARE
    r record;
BEGIN
    FOR r IN
        SELECT p.oid::regprocedure AS fn_sig
        FROM pg_proc p
        JOIN pg_namespace n ON n.oid = p.pronamespace
        WHERE n.nspname = 'public'
          AND p.proname = 'hybrid_search_inventory'
    LOOP
        EXECUTE 'DROP FUNCTION IF EXISTS ' || r.fn_sig;
    END LOOP;
END $$;

-- 6. RPC Hybrid Search:
--    55% Cosine Similarity (pgvector)
--  + 20% Full-Text Search (ts_rank_cd pada fts)
--  + 15% Typo Tolerance (pg_trgm similarity / word_similarity pada search_document)
--  + 10% Category Synonyms Match Bonus
--    + Live join agregasi stok (stock_store, stock_inv, stock_home, total_stock)
CREATE OR REPLACE FUNCTION public.hybrid_search_inventory(
    query_text text,
    query_embedding vector(1024),
    filter_dataset_type text DEFAULT NULL,
    filter_size text DEFAULT NULL,
    match_count integer DEFAULT 5
)
RETURNS TABLE (
    variant_id text,
    product_id text,
    dataset_type text,
    category text,
    base_name text,
    brand_or_name text,
    variant_value text,
    variant_type text,
    price numeric,
    stock_store integer,
    stock_inv integer,
    stock_home integer,
    total_stock integer,
    min_stock integer,
    score double precision,
    semantic_score double precision,
    fts_score double precision,
    trgm_score double precision,
    synonym_score double precision
)
LANGUAGE plpgsql
STABLE
AS $$
DECLARE
    v_clean_query text := trim(COALESCE(query_text, ''));
    v_tsquery_text text;
    v_tsquery tsquery;
    v_norm_dataset text := NULLIF(upper(trim(COALESCE(filter_dataset_type, ''))), '');
    v_norm_size text := NULLIF(
        upper(regexp_replace(trim(COALESCE(filter_size, '')), '\s+', ' ', 'g')),
        ''
    );
    v_limit integer := GREATEST(1, LEAST(COALESCE(match_count, 5), 50));
BEGIN
    -- Ubah query alami menjadi OR-tsquery agar kata bantu seperti "cek" / "stok" tidak membuat FTS = 0
    IF v_clean_query <> '' THEN
        v_tsquery_text := NULLIF(
            replace(plainto_tsquery('indonesian', v_clean_query)::text, ' & ', ' | '),
            ''
        );
        IF v_tsquery_text IS NOT NULL THEN
            v_tsquery := v_tsquery_text::tsquery;
        END IF;
    END IF;

    RETURN QUERY
    WITH stock_agg AS (
        SELECT
            s.variant_id,
            COALESCE(SUM(s.quantity) FILTER (WHERE s.stock_source = 'stock_store'), 0)::integer AS stock_store,
            COALESCE(SUM(s.quantity) FILTER (WHERE s.stock_source = 'stock_inv'), 0)::integer AS stock_inv,
            COALESCE(SUM(s.quantity) FILTER (WHERE s.stock_source = 'stock_home'), 0)::integer AS stock_home,
            COALESCE(SUM(s.quantity), 0)::integer AS total_stock
        FROM public.inventory_stocks s
        GROUP BY s.variant_id
    ),
    scored AS (
        SELECT
            pv.variant_id,
            p.product_id,
            p.dataset_type,
            p.category,
            p.base_name,
            pv.brand_or_name,
            pv.variant_value,
            pv.variant_type,
            pv.price,
            COALESCE(sa.stock_store, 0) AS stock_store,
            COALESCE(sa.stock_inv, 0) AS stock_inv,
            COALESCE(sa.stock_home, 0) AS stock_home,
            COALESCE(sa.total_stock, 0) AS total_stock,
            COALESCE(pv.min_stock, 0) AS min_stock,
            -- 1. Vector cosine similarity [0..1]
            CASE
                WHEN pv.embedding IS NOT NULL AND query_embedding IS NOT NULL
                    THEN GREATEST(0.0::double precision, LEAST(1.0::double precision, 1.0 - (pv.embedding <=> query_embedding)))
                ELSE 0.0::double precision
            END AS sem_s,
            -- 2. Full-Text Search score [0..1]
            CASE
                WHEN v_tsquery IS NOT NULL
                    THEN LEAST(
                        1.0::double precision,
                        COALESCE(
                            ts_rank_cd(
                                COALESCE(pv.fts, to_tsvector('indonesian', COALESCE(pv.search_document, ''))),
                                v_tsquery
                            )::double precision * 2.0,
                            0.0::double precision
                        )
                    )
                ELSE 0.0::double precision
            END AS fts_s,
            -- 3. Trigram typo tolerance [0..1]
            CASE
                WHEN v_clean_query <> ''
                    THEN GREATEST(
                        similarity(lower(COALESCE(pv.search_document, '')), lower(v_clean_query))::double precision,
                        word_similarity(lower(v_clean_query), lower(COALESCE(pv.search_document, '')))::double precision
                    )
                ELSE 0.0::double precision
            END AS trgm_s,
            -- 4. Category synonyms match bonus [0 atau 1]
            CASE
                WHEN v_clean_query <> '' AND EXISTS (
                    SELECT 1
                    FROM unnest(COALESCE(p.category_synonyms, ARRAY[]::text[])) AS syn
                    WHERE length(trim(syn)) >= 2
                      AND (
                          lower(v_clean_query) LIKE '%' || lower(trim(syn)) || '%'
                          OR lower(trim(syn)) LIKE '%' || lower(v_clean_query) || '%'
                          OR similarity(lower(trim(syn)), lower(v_clean_query)) >= 0.45
                      )
                )
                    THEN 1.0::double precision
                ELSE 0.0::double precision
            END AS syn_s
        FROM public.product_variants pv
        JOIN public.products p ON p.product_id = pv.product_id
        LEFT JOIN stock_agg sa ON sa.variant_id = pv.variant_id
        WHERE (v_norm_dataset IS NULL OR upper(trim(p.dataset_type)) = v_norm_dataset)
          AND (
              v_norm_size IS NULL
              OR upper(regexp_replace(trim(COALESCE(pv.variant_value, '')), '\s+', ' ', 'g')) = v_norm_size
          )
    )
    SELECT
        sc.variant_id,
        sc.product_id,
        sc.dataset_type,
        sc.category,
        sc.base_name,
        sc.brand_or_name,
        sc.variant_value,
        sc.variant_type,
        sc.price,
        sc.stock_store,
        sc.stock_inv,
        sc.stock_home,
        sc.total_stock,
        sc.min_stock,
        ROUND((0.55 * sc.sem_s + 0.20 * sc.fts_s + 0.15 * sc.trgm_s + 0.10 * sc.syn_s)::numeric, 6)::double precision AS score,
        ROUND(sc.sem_s::numeric, 6)::double precision AS semantic_score,
        ROUND(sc.fts_s::numeric, 6)::double precision AS fts_score,
        ROUND(sc.trgm_s::numeric, 6)::double precision AS trgm_score,
        ROUND(sc.syn_s::numeric, 6)::double precision AS synonym_score
    FROM scored sc
    ORDER BY (0.55 * sc.sem_s + 0.20 * sc.fts_s + 0.15 * sc.trgm_s + 0.10 * sc.syn_s) DESC,
             sc.total_stock DESC,
             sc.variant_id ASC
    LIMIT v_limit;
END;
$$;

GRANT EXECUTE ON FUNCTION public.hybrid_search_inventory(text, vector, text, text, integer)
    TO anon, authenticated, service_role;
