-- =====================================================================
-- Kararsizin — Supabase (PostgreSQL) şeması
-- Supabase SQL Editor'de bir kez çalıştırılır. Tekrar çalıştırılabilir (idempotent).
--
-- Erişim modeli:
--   * Backend (FastAPI) yalnızca service_role anahtarıyla bağlanır; RLS'yi bypass eder.
--   * Tüm tablolarda RLS AÇIK ve hiç policy YOK  -> anon/authenticated anahtarlarıyla
--     PostgREST üzerinden hiçbir satır okunamaz/yazılamaz.
--   * RPC fonksiyonlarının EXECUTE yetkisi yalnızca service_role'dedir.
-- =====================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ---------------------------------------------------------------------
-- 1. Kullanıcılar
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) NOT NULL UNIQUE,          -- UNIQUE kendi index'ini oluşturur
    username VARCHAR(30) NOT NULL UNIQUE,        -- UNIQUE kendi index'ini oluşturur
    password_hash TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_users_email_lower CHECK (email = lower(email)),
    CONSTRAINT chk_users_username_format CHECK (username ~ '^[a-z0-9_]{3,24}$')
);

-- ---------------------------------------------------------------------
-- 2. Anketler
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS polls (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    author_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    question VARCHAR(280) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_polls_question_len CHECK (char_length(btrim(question)) BETWEEN 5 AND 280)
);

-- Akış sayfalaması (keyset): created_at DESC, id DESC
CREATE INDEX IF NOT EXISTS idx_polls_created_at_id ON polls(created_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS idx_polls_author_id ON polls(author_id);

-- ---------------------------------------------------------------------
-- 3. Seçenekler (anket başına 2-5 adet; sayı kuralı create_poll() içinde)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS choices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    poll_id UUID NOT NULL REFERENCES polls(id) ON DELETE CASCADE,
    text VARCHAR(100) NOT NULL,
    position SMALLINT NOT NULL DEFAULT 0,
    CONSTRAINT chk_choices_text_len CHECK (char_length(btrim(text)) BETWEEN 1 AND 100),
    CONSTRAINT uq_choices_id_poll UNIQUE (id, poll_id)   -- votes için bileşik FK hedefi
);

CREATE INDEX IF NOT EXISTS idx_choices_poll_id ON choices(poll_id);

-- ---------------------------------------------------------------------
-- 4. Oylar (üye veya misafir; anket başına tek oy)
--    user_id : oyun sahibi hesap (misafir oyunda NULL)
--    guest_id: oyun verildiği tarayıcı (üye oylarında da saklanır; çıkış yapıp
--              aynı tarayıcıdan misafir olarak tekrar oy vermeyi engeller)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS votes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    poll_id UUID NOT NULL REFERENCES polls(id) ON DELETE CASCADE,
    choice_id UUID NOT NULL,
    user_id UUID NULL REFERENCES users(id) ON DELETE CASCADE,
    guest_id VARCHAR(64) NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    -- Seçeneğin gerçekten bu ankete ait olduğunu veritabanı düzeyinde garanti eder
    CONSTRAINT fk_votes_choice_poll FOREIGN KEY (choice_id, poll_id)
        REFERENCES choices(id, poll_id) ON DELETE CASCADE
);

-- Kısıt ve misafir index'i ayrı tanımlanır: eski şemalı veritabanı da güncellenir.
ALTER TABLE votes DROP CONSTRAINT IF EXISTS chk_voter_identity;
ALTER TABLE votes ADD CONSTRAINT chk_voter_identity
    CHECK (user_id IS NOT NULL OR guest_id IS NOT NULL);
DROP INDEX IF EXISTS uq_votes_poll_guest;

CREATE UNIQUE INDEX IF NOT EXISTS uq_votes_poll_user
    ON votes(poll_id, user_id) WHERE user_id IS NOT NULL;

-- Yalnızca misafir oyları: aynı tarayıcıdan farklı hesaplar oy verebilir.
CREATE UNIQUE INDEX IF NOT EXISTS uq_votes_poll_guest
    ON votes(poll_id, guest_id) WHERE user_id IS NULL;

CREATE INDEX IF NOT EXISTS idx_votes_choice_id ON votes(choice_id);
CREATE INDEX IF NOT EXISTS idx_votes_guest_id ON votes(guest_id) WHERE guest_id IS NOT NULL;

-- ---------------------------------------------------------------------
-- 4b. Yorumlar (yalnızca üyeler; anket başına kişi başı tek yorum)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS comments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    poll_id UUID NOT NULL REFERENCES polls(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    body VARCHAR(280) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_comments_body_len CHECK (char_length(btrim(body)) BETWEEN 1 AND 280),
    CONSTRAINT uq_comments_poll_user UNIQUE (poll_id, user_id)
);

CREATE INDEX IF NOT EXISTS idx_comments_user_id ON comments(user_id);
ALTER TABLE comments ENABLE ROW LEVEL SECURITY;

-- ---------------------------------------------------------------------
-- 4c. Köşe yazıları (yalnızca asli üyeler yazar)
--     Asli üye yapmak: UPDATE users SET is_columnist = TRUE WHERE username = '...';
-- ---------------------------------------------------------------------
ALTER TABLE users ADD COLUMN IF NOT EXISTS is_columnist BOOLEAN NOT NULL DEFAULT FALSE;

CREATE TABLE IF NOT EXISTS articles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    author_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title VARCHAR(120) NOT NULL,
    body VARCHAR(5000) NOT NULL,
    image_path TEXT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_articles_title_len CHECK (char_length(btrim(title)) BETWEEN 5 AND 120),
    CONSTRAINT chk_articles_body_len CHECK (char_length(btrim(body)) BETWEEN 200 AND 5000)
);
CREATE INDEX IF NOT EXISTS idx_articles_created_at ON articles(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_articles_author_id ON articles(author_id);
ALTER TABLE articles ENABLE ROW LEVEL SECURITY;

-- Görseller herkese açık okunur; yalnızca sunucu (service_role) yazar.
INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES ('yazi-gorselleri', 'yazi-gorselleri', TRUE, 4194304, ARRAY['image/jpeg'])
ON CONFLICT (id) DO NOTHING;

-- ---------------------------------------------------------------------
-- 4d. Yönetim, oturum sürümü ve istek sınırı
--     Admin yapmak: UPDATE users SET is_admin = TRUE WHERE username = '...';
-- ---------------------------------------------------------------------
ALTER TABLE users ADD COLUMN IF NOT EXISTS is_admin BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE users ADD COLUMN IF NOT EXISTS is_banned BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE users ADD COLUMN IF NOT EXISTS session_version INT NOT NULL DEFAULT 0;

CREATE TABLE IF NOT EXISTS rate_limits (
    key TEXT PRIMARY KEY,
    hits INT NOT NULL,
    window_start TIMESTAMPTZ NOT NULL
);
ALTER TABLE rate_limits ENABLE ROW LEVEL SECURITY;

CREATE OR REPLACE FUNCTION hit_rate_limit(p_key TEXT, p_max INT, p_window_seconds INT)
RETURNS BOOLEAN
LANGUAGE sql
SET search_path = public
AS $$
    INSERT INTO rate_limits AS r (key, hits, window_start)
    VALUES (p_key, 1, now())
    ON CONFLICT (key) DO UPDATE SET
        hits = CASE WHEN r.window_start < now() - make_interval(secs => p_window_seconds) THEN 1 ELSE r.hits + 1 END,
        window_start = CASE WHEN r.window_start < now() - make_interval(secs => p_window_seconds) THEN now() ELSE r.window_start END
    RETURNING hits <= p_max;
$$;
REVOKE ALL ON FUNCTION hit_rate_limit(TEXT, INT, INT) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION hit_rate_limit(TEXT, INT, INT) TO service_role;

-- ---------------------------------------------------------------------
-- 4e. Profil: avatar ("preset:N" veya "photo:dosya.jpg") ve kısa tanıtım
-- ---------------------------------------------------------------------
ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar TEXT NULL;
ALTER TABLE users ADD COLUMN IF NOT EXISTS bio VARCHAR(160) NOT NULL DEFAULT '';

INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES ('avatarlar', 'avatarlar', TRUE, 1048576, ARRAY['image/jpeg'])
ON CONFLICT (id) DO NOTHING;

-- ---------------------------------------------------------------------
-- 4f. Genel sohbet (yalnızca üyeler)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS messages (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    body VARCHAR(300) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_messages_body_len CHECK (char_length(btrim(body)) BETWEEN 1 AND 300)
);
CREATE INDEX IF NOT EXISTS idx_messages_user_id ON messages(user_id);
ALTER TABLE messages ENABLE ROW LEVEL SECURITY;

-- ---------------------------------------------------------------------
-- 4g. Bildirimler. (user_id, ref) tekildir: aynı konu üst üste bildirim üretmez.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS notifications (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    ref TEXT NOT NULL,
    text VARCHAR(300) NOT NULL,
    url TEXT NOT NULL,
    read_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_notifications_user_ref UNIQUE (user_id, ref)
);
CREATE INDEX IF NOT EXISTS idx_notifications_user_created ON notifications(user_id, created_at DESC);
ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;

-- ---------------------------------------------------------------------
-- 4h. Anket ekleri (kategori, süre, sabitleme, tepki) ve puan
--     Akış get_feed_v2 ile okunur; cast_vote süresi dolan anketi reddeder (KZ001).
-- ---------------------------------------------------------------------
ALTER TABLE polls ADD COLUMN IF NOT EXISTS category TEXT NULL;
ALTER TABLE polls ADD COLUMN IF NOT EXISTS closes_at TIMESTAMPTZ NULL;
ALTER TABLE polls ADD COLUMN IF NOT EXISTS is_featured BOOLEAN NOT NULL DEFAULT FALSE;

CREATE TABLE IF NOT EXISTS reactions (
    poll_id UUID NOT NULL REFERENCES polls(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    emoji TEXT NOT NULL,
    PRIMARY KEY (poll_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_reactions_user_id ON reactions(user_id);
ALTER TABLE reactions ENABLE ROW LEVEL SECURITY;

-- ---------------------------------------------------------------------
-- 5. Row Level Security: açık, policy yok (yalnızca service_role erişir)
-- ---------------------------------------------------------------------
ALTER TABLE users   ENABLE ROW LEVEL SECURITY;
ALTER TABLE polls   ENABLE ROW LEVEL SECURITY;
ALTER TABLE choices ENABLE ROW LEVEL SECURITY;
ALTER TABLE votes   ENABLE ROW LEVEL SECURITY;

-- =====================================================================
-- 6. RPC fonksiyonları (supabase-py: client.rpc("ad", {...}))
-- =====================================================================

-- 6.1 Anket sonuçları: {poll_id, total_votes, choices:[{id,text,position,votes}]}
CREATE OR REPLACE FUNCTION get_poll_results(p_poll_id UUID)
RETURNS JSONB
LANGUAGE sql STABLE
SET search_path = public
AS $$
    SELECT jsonb_build_object(
        'poll_id', p_poll_id,
        'total_votes', (SELECT count(*) FROM votes v WHERE v.poll_id = p_poll_id),
        'choices', COALESCE((
            SELECT jsonb_agg(jsonb_build_object(
                       'id', c.id,
                       'text', c.text,
                       'position', c.position,
                       'votes', (SELECT count(*) FROM votes v WHERE v.choice_id = c.id)
                   ) ORDER BY c.position)
            FROM choices c WHERE c.poll_id = p_poll_id
        ), '[]'::jsonb)
    );
$$;

-- 6.2 Ana akış (keyset sayfalama). Yalnızca id + username döner; e-posta ASLA çekilmez.
--     İlk sayfa için p_before_* NULL; sonraki sayfa için son anketin created_at + id'si.
--     Giriş yapmış kullanıcı için p_user_id, misafir için p_guest_id verilir.
--     has_voted: kart sonuç modunda gösterilsin mi.
--     my_choice_id: işaretlenecek seçenek. Misafire, bu tarayıcıdan bir HESAPLA
--     verilmiş oyun seçimi gösterilmez (ortak bilgisayar gizliliği).
CREATE OR REPLACE FUNCTION get_feed(
    p_limit INT DEFAULT 20,
    p_before_created_at TIMESTAMPTZ DEFAULT NULL,
    p_before_id UUID DEFAULT NULL,
    p_user_id UUID DEFAULT NULL,
    p_guest_id TEXT DEFAULT NULL
)
RETURNS JSONB
LANGUAGE sql STABLE
SET search_path = public
AS $$
    WITH page AS (
        SELECT p.id, p.question, p.created_at, p.author_id, u.username, u.avatar
        FROM polls p
        JOIN users u ON u.id = p.author_id
        WHERE p_before_created_at IS NULL
           OR (p.created_at, p.id) < (p_before_created_at, COALESCE(p_before_id, 'ffffffff-ffff-ffff-ffff-ffffffffffff'::uuid))
        ORDER BY p.created_at DESC, p.id DESC
        LIMIT LEAST(GREATEST(COALESCE(p_limit, 20), 1), 50)
    )
    SELECT COALESCE(jsonb_agg(
        jsonb_build_object(
            'id', pg.id,
            'question', pg.question,
            'created_at', pg.created_at,
            'author', jsonb_build_object('id', pg.author_id, 'username', pg.username, 'avatar', pg.avatar),
            'comment_count', (SELECT count(*) FROM comments cm WHERE cm.poll_id = pg.id),
            'has_voted', EXISTS (
                SELECT 1 FROM votes v
                WHERE v.poll_id = pg.id
                  AND (
                      (p_user_id IS NOT NULL AND v.user_id = p_user_id)
                   OR (p_user_id IS NULL AND v.guest_id = p_guest_id)
                  )
            ),
            'my_choice_id', (
                SELECT v.choice_id FROM votes v
                WHERE v.poll_id = pg.id
                  AND (
                      (p_user_id IS NOT NULL AND v.user_id = p_user_id)
                   OR (p_user_id IS NULL AND v.user_id IS NULL AND v.guest_id = p_guest_id)
                  )
                LIMIT 1
            )
        ) || (get_poll_results(pg.id) - 'poll_id')
        ORDER BY pg.created_at DESC, pg.id DESC
    ), '[]'::jsonb)
    FROM page pg;
$$;

CREATE OR REPLACE FUNCTION get_feed_v2(
    p_limit INT DEFAULT 20,
    p_before_created_at TIMESTAMPTZ DEFAULT NULL,
    p_before_id UUID DEFAULT NULL,
    p_user_id UUID DEFAULT NULL,
    p_guest_id TEXT DEFAULT NULL,
    p_category TEXT DEFAULT NULL,
    p_poll_id UUID DEFAULT NULL,
    p_featured BOOLEAN DEFAULT FALSE
)
RETURNS JSONB
LANGUAGE sql STABLE
SET search_path = public
AS $$
    WITH page AS (
        SELECT p.id, p.question, p.created_at, p.author_id, u.username, u.avatar,
               p.category, p.closes_at, p.is_featured
        FROM polls p
        JOIN users u ON u.id = p.author_id
        WHERE (p_before_created_at IS NULL
               OR (p.created_at, p.id) < (p_before_created_at, COALESCE(p_before_id, 'ffffffff-ffff-ffff-ffff-ffffffffffff'::uuid)))
          AND (p_category IS NULL OR p.category = p_category)
          AND (p_poll_id IS NULL OR p.id = p_poll_id)
          AND (NOT p_featured OR p.is_featured)
        ORDER BY p.created_at DESC, p.id DESC
        LIMIT LEAST(GREATEST(COALESCE(p_limit, 20), 1), 50)
    )
    SELECT COALESCE(jsonb_agg(
        jsonb_build_object(
            'id', pg.id,
            'question', pg.question,
            'created_at', pg.created_at,
            'category', pg.category,
            'closes_at', pg.closes_at,
            'is_closed', COALESCE(pg.closes_at <= now(), FALSE),
            'is_featured', pg.is_featured,
            'reactions', COALESCE((SELECT jsonb_object_agg(r.emoji, r.n) FROM (
                SELECT emoji, count(*) AS n FROM reactions WHERE poll_id = pg.id GROUP BY emoji) r), '{}'::jsonb),
            'my_reaction', (SELECT emoji FROM reactions WHERE poll_id = pg.id AND user_id = p_user_id),
            'author', jsonb_build_object('id', pg.author_id, 'username', pg.username, 'avatar', pg.avatar),
            'comment_count', (SELECT count(*) FROM comments cm WHERE cm.poll_id = pg.id),
            'has_voted', EXISTS (
                SELECT 1 FROM votes v
                WHERE v.poll_id = pg.id
                  AND (
                      (p_user_id IS NOT NULL AND v.user_id = p_user_id)
                   OR (p_user_id IS NULL AND v.guest_id = p_guest_id)
                  )
            ),
            'my_choice_id', (
                SELECT v.choice_id FROM votes v
                WHERE v.poll_id = pg.id
                  AND (
                      (p_user_id IS NOT NULL AND v.user_id = p_user_id)
                   OR (p_user_id IS NULL AND v.user_id IS NULL AND v.guest_id = p_guest_id)
                  )
                LIMIT 1
            )
        ) || (get_poll_results(pg.id) - 'poll_id')
        ORDER BY pg.created_at DESC, pg.id DESC
    ), '[]'::jsonb)
    FROM page pg;
$$;

-- 6.6 Puan: mevcut içerikten hesaplanır (silinen içerik puanını da götürür).
CREATE OR REPLACE FUNCTION user_points(p_ids UUID[])
RETURNS JSONB
LANGUAGE sql STABLE
SET search_path = public
AS $$
    SELECT COALESCE(jsonb_object_agg(u.id,
          (SELECT count(*) FROM votes v JOIN polls p ON p.id = v.poll_id
            WHERE v.user_id = u.id AND p.author_id <> u.id)
        + 2 * (SELECT count(*) FROM comments c JOIN polls p ON p.id = c.poll_id
            WHERE c.user_id = u.id AND p.author_id <> u.id)
        + 5 * COALESCE((SELECT sum(LEAST(d.n, 3)) FROM (
              SELECT count(*) AS n FROM polls WHERE author_id = u.id
              GROUP BY (created_at AT TIME ZONE 'Europe/Istanbul')::date) d), 0)
        + 20 * (SELECT count(DISTINCT (created_at AT TIME ZONE 'Europe/Istanbul')::date)
              FROM articles WHERE author_id = u.id)
    ), '{}'::jsonb)
    FROM users u WHERE u.id = ANY(p_ids);
$$;

REVOKE ALL ON FUNCTION get_feed_v2(INT, TIMESTAMPTZ, UUID, UUID, TEXT, TEXT, UUID, BOOLEAN) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION get_feed_v2(INT, TIMESTAMPTZ, UUID, UUID, TEXT, TEXT, UUID, BOOLEAN) TO service_role;
REVOKE ALL ON FUNCTION user_points(UUID[]) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION user_points(UUID[]) TO service_role;

-- 6.3 Anket oluşturma (anket + seçenekler tek transaction'da)
CREATE OR REPLACE FUNCTION create_poll(p_author_id UUID, p_question TEXT, p_choices TEXT[])
RETURNS UUID
LANGUAGE plpgsql
SET search_path = public
AS $$
DECLARE
    v_poll_id UUID;
    v_count INT := COALESCE(array_length(p_choices, 1), 0);
BEGIN
    IF v_count < 2 OR v_count > 5 THEN
        RAISE EXCEPTION 'Bir anket 2 ile 5 arasında seçenek içermelidir.' USING ERRCODE = '22023';
    END IF;

    INSERT INTO polls (author_id, question)
    VALUES (p_author_id, btrim(p_question))
    RETURNING id INTO v_poll_id;

    INSERT INTO choices (poll_id, text, position)
    SELECT v_poll_id, btrim(t.choice_text), (t.ord - 1)::SMALLINT
    FROM unnest(p_choices) WITH ORDINALITY AS t(choice_text, ord);

    RETURN v_poll_id;
END;
$$;

-- 6.4 Oy verme. Hata kodları:
--   P0002 -> anket bulunamadı (404)
--   22023 -> seçenek bu ankete ait değil (400)
--   23505 -> bu ankete zaten oy verilmiş (409, UNIQUE index'ten gelir)
CREATE OR REPLACE FUNCTION cast_vote(
    p_poll_id UUID,
    p_choice_id UUID,
    p_user_id UUID DEFAULT NULL,
    p_guest_id TEXT DEFAULT NULL
)
RETURNS JSONB
LANGUAGE plpgsql
SET search_path = public
AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM polls WHERE id = p_poll_id) THEN
        RAISE EXCEPTION 'Anket bulunamadı.' USING ERRCODE = 'P0002';
    END IF;

    IF EXISTS (SELECT 1 FROM polls WHERE id = p_poll_id AND closes_at <= now()) THEN
        RAISE EXCEPTION 'Anketin süresi doldu.' USING ERRCODE = 'KZ001';
    END IF;

    IF NOT EXISTS (SELECT 1 FROM choices WHERE id = p_choice_id AND poll_id = p_poll_id) THEN
        RAISE EXCEPTION 'Seçenek bu ankete ait değil.' USING ERRCODE = '22023';
    END IF;

    -- Misafir: bu tarayıcıdan ankete (üye olarak bile) oy verilmişse reddet.
    -- Eş zamanlı iki misafir oyunu ayrıca uq_votes_poll_guest engeller.
    IF p_user_id IS NULL AND EXISTS (
        SELECT 1 FROM votes WHERE poll_id = p_poll_id AND guest_id = p_guest_id
    ) THEN
        RAISE EXCEPTION 'Bu ankete zaten oy verdiniz.' USING ERRCODE = '23505';
    END IF;

    INSERT INTO votes (poll_id, choice_id, user_id, guest_id)
    VALUES (p_poll_id, p_choice_id, p_user_id, p_guest_id);

    RETURN get_poll_results(p_poll_id);
END;
$$;

-- 6.5 Giriş/kayıt anında misafir oylarını hesaba aktarma.
--     Kullanıcının zaten oy verdiği anketlerde hesaptaki oy kalır (tarayıcı kimliği
--     ona yazılır), misafir oyu silinir. Kalan misafir oyları hesaba bağlanır;
--     guest_id korunur. Aktarılan oy sayısını döner.
CREATE OR REPLACE FUNCTION merge_guest_votes(p_user_id UUID, p_guest_id TEXT)
RETURNS INT
LANGUAGE plpgsql
SET search_path = public
AS $$
DECLARE
    v_moved INT;
BEGIN
    IF p_user_id IS NULL OR p_guest_id IS NULL THEN
        RETURN 0;
    END IF;

    UPDATE votes u
    SET guest_id = p_guest_id
    FROM votes g
    WHERE g.user_id IS NULL AND g.guest_id = p_guest_id
      AND u.user_id = p_user_id AND u.poll_id = g.poll_id;

    DELETE FROM votes g
    WHERE g.user_id IS NULL AND g.guest_id = p_guest_id
      AND EXISTS (SELECT 1 FROM votes u WHERE u.user_id = p_user_id AND u.poll_id = g.poll_id);

    UPDATE votes
    SET user_id = p_user_id
    WHERE user_id IS NULL AND guest_id = p_guest_id;

    GET DIAGNOSTICS v_moved = ROW_COUNT;
    RETURN v_moved;
END;
$$;

-- ---------------------------------------------------------------------
-- 7. Fonksiyon yetkileri: yalnızca service_role çalıştırabilir
-- ---------------------------------------------------------------------
REVOKE ALL ON FUNCTION get_poll_results(UUID) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION get_feed(INT, TIMESTAMPTZ, UUID, UUID, TEXT) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION create_poll(UUID, TEXT, TEXT[]) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION cast_vote(UUID, UUID, UUID, TEXT) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION merge_guest_votes(UUID, TEXT) FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION get_poll_results(UUID) TO service_role;
GRANT EXECUTE ON FUNCTION get_feed(INT, TIMESTAMPTZ, UUID, UUID, TEXT) TO service_role;
GRANT EXECUTE ON FUNCTION create_poll(UUID, TEXT, TEXT[]) TO service_role;
GRANT EXECUTE ON FUNCTION cast_vote(UUID, UUID, UUID, TEXT) TO service_role;
GRANT EXECUTE ON FUNCTION merge_guest_votes(UUID, TEXT) TO service_role;

-- Üyeler paneli: son görülme (çevrimiçi durumu için)
ALTER TABLE users ADD COLUMN IF NOT EXISTS last_seen_at TIMESTAMPTZ;
