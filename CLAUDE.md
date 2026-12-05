# CLAUDE.md — Kararsızım Web Uygulaması Teknik Spesifikasyonu (FastAPI + Supabase + Vercel)

> **Claude Code Sistem Talimatı:** Bu dosya **Kararsızım** projesinin tek doğruluk kaynağıdır (Single Source of Truth). Kod yazarken, dosya oluştururken veya mimari karar verirken bu dokümandaki kurallara, klasör yapısına, veritabanı şemasına, güvenlik ilkelerine ve tasarım token'larına eksiksiz uy. Geliştirmeyi Bölüm 9'daki faz sırasına göre adım adım ilerlet ve her fazın sonunda doğrulama kriterlerini kontrol et.

---

## 1. Proje Vizyonu ve Temel İş Kuralları

**Kararsızım**, kullanıcıların günlük veya önemli karar anlarında (örn: *"Bugün sinemaya mı gitsem yoksa restorana mı mı?"*, *"Hangi tasarımı seçmeliyim?"*) topluluğa danışabilmesini sağlayan, genç odaklı, hızlı ve etkileşimli bir mikro-anket platformudur.

### 1.1. Ürün ve İş Kuralları (Business Logic)
1. **Anket Yapısı:** Her anket 1 adet soru metni (`min 5, max 280 karakter`) ve **en az 2, en fazla 5** adet seçenek (`min 1, max 100 karakter`) içerir.
2. **Takip Mekanizması Yok (Açık Akış):** Takip etme, takipçi, arkadaşlık veya özel grup kavramları **yoktur**. Platform tek bir kronolojik akıştan (en yeniden en eskiye) oluşur; herkes tüm anketleri görebilir.
3. **Yetkilendirme Matrisi:**

| Özellik / Aksiyon | Misafir Kullanıcı (Giriş Yapmamış) | Kayıtlı Kullanıcı (Giriş Yapmış) |
| :--- | :---: | :---: |
| Tüm anketleri görüntüleme | ✅ Evet | ✅ Evet |
| Anketlere oy kullanma | ✅ Evet (HTTPOnly `guest_id` cookie ile 1 oy) | ✅ Evet (`user_id` ile 1 oy) |
| Yeni anket oluşturma | ❌ Hayır (`/login?next=/create` yönlendirmesi) | ✅ Evet |
| Kendi anketini silme | ❌ Hayır | ✅ Evet |

4. **Gizlilik ve Kimlik Kuralı:**
   * Kayıt olurken **E-posta (`email`)**, **Kullanıcı Adı (`username`)** ve **Parola (`password`)** zorunludur.
   * Giriş işlemi **E-posta + Parola** ile yapılır.
   * Arayüzde, anket kartlarında, Jinja2 şablonlarında ve JSON API yanıtlarında kullanıcının **yalnızca `@kullaniciadi` bilgisi** yer alır. **E-posta adresi hiçbir koşulda istemciye (HTML veya JSON) gönderilmez.**

---

## 2. Teknoloji Yığını ve Mimari Kararlar

Harici frontend framework'ü (React, Vue, Next.js vb.) veya ağır CSS/JS kütüphanesi (Tailwind, Bootstrap, jQuery) **kullanılmayacaktır**. Tüm uygulama tek bir Python deposu içinde hafif, modern ve Vercel Serverless mimarisine doğal uyumlu araçlarla geliştirilecektir:

* **Backend Framework:** Python 3.12+, **FastAPI** (ASGI, Pydantic v2 veri doğrulama, otomatik OpenAPI şeması).
* **Frontend (Aynı Repo İçinde):** **Jinja2 Templates** (`templates/`) + **Semantic HTML5** + **Vanilla CSS3** (CSS Custom Properties, Flexbox/Grid, Keyframe Animations) + **Vanilla JavaScript (ES6+ Fetch API)**.
* **Veritabanı İletişimi:** **Supabase (PostgreSQL)** — Resmi `supabase` Python SDK (`supabase-py`) üzerinden HTTPS/PostgREST protokolü ile haberleşir. *(Bu mimari, Vercel Serverless ortamında TCP bağlantı havuzu tükenmesini ve cold-start ORM gecikmelerini sıfıra indirir.)*
* **Kimlik Doğrulama & Güvenlik:**
  * Parola hashleme: `bcrypt` (veya `passlib[bcrypt]`).
  * Oturum yönetimi: `PyJWT` ile imzalanmış `HTTPOnly`, `SameSite=Lax`, `Secure` cookie (`access_token`).
  * Misafir oylama takibi: Sunucu tarafından üretilen ve imzalanan `HTTPOnly` `guest_id` (UUIDv4) cookie'si.
* **Deployment:** **Vercel** (Yerel FastAPI algılama desteği ile sıfır karmaşık yapılandırma).

---

## 3. Hedef Dizin Yapısı (Repository Structure)

Proje dosyaları aşağıdaki temiz ve modüler hiyerarşide oluşturulmalıdır:

```text
kararsizim/
├── CLAUDE.md                    # Bu teknik rehber dosyası
├── schema.sql                   # Supabase SQL Editor'de çalıştırılacak tablo şeması
├── requirements.txt             # Python bağımlılıkları
├── .env.example                 # Ortam değişkenleri şablonu
├── .gitignore
├── app/
│   ├── __init__.py
│   ├── main.py                  # FastAPI uygulama giriş noktası (Vercel entrypoint)
│   ├── config.py                # Pydantic BaseSettings ile .env yönetimi
│   ├── database.py              # Singleton Supabase istemci bağlantısı
│   ├── security.py              # Bcrypt hashleme, JWT üretimi/doğrulama, cookie yardımcıları
│   ├── dependencies.py          # get_current_user, require_user, get_or_create_guest_id
│   ├── schemas.py               # Pydantic Request/Response modelleri (email gizlilik filtreli)
│   └── routers/
│       ├── __init__.py
│       ├── pages.py             # HTML sayfa rotaları (/, /login, /register, /create)
│       ├── auth.py              # Kayıt, giriş ve çıkış işlemleri
│       └── polls.py             # Anket oluşturma, silme ve JSON oylama API endpoint'leri
├── templates/
│   ├── base.html                # Ana HTML iskeleti (Sticky Navbar, Toast alanı, Google Fonts)
│   ├── index.html               # Ana akış (Feed) ve iki durumlu anket kartları
│   ├── create_poll.html         # Dinamik 2-5 seçenekli anket oluşturma ekranı
│   ├── login.html               # Giriş ekranı
│   └── register.html            # Kayıt ekranı
└── static/
    ├── css/
    │   └── style.css            # "Soft Layered Pastel" tasarım sistemi ve animasyonlar
    └── js/
        ├── app.js               # Genel UI etkileşimleri ve Toast bildirim yöneticisi
        ├── create_poll.js       # Dinamik seçenek ekleme/çıkarma (min 2, max 5)
        └── voting.js            # Sayfa yenilemeden AJAX oylama ve pastel bar animasyonu
```

---

## 4. Veritabanı Şeması (`schema.sql`)

Aşağıdaki SQL şeması projenin kök dizininde `schema.sql` olarak bulunmalı ve Supabase projesinin **SQL Editor** ekranında bir kez çalıştırılmalıdır. Tüm mükerrer oy engelleri veritabanı düzeyinde `UNIQUE` kısıtlamaları ile garanti altına alınmıştır:

```sql
-- UUID eklentisini etkinleştir
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 1. Kullanıcılar Tablosu
CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) NOT NULL UNIQUE,
    username VARCHAR(30) NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);

-- 2. Anketler Tablosu
CREATE TABLE IF NOT EXISTS polls (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    author_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    question VARCHAR(280) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_polls_created_at ON polls(created_at DESC);

-- 3. Anket Seçenekleri Tablosu (Anket başına 2-5 adet)
CREATE TABLE IF NOT EXISTS choices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    poll_id UUID NOT NULL REFERENCES polls(id) ON DELETE CASCADE,
    text VARCHAR(100) NOT NULL,
    position SMALLINT NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_choices_poll_id ON choices(poll_id);

-- 4. Oylar Tablosu (Üye veya Misafir bazlı tekil oy kısıtlamalı)
CREATE TABLE IF NOT EXISTS votes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    poll_id UUID NOT NULL REFERENCES polls(id) ON DELETE CASCADE,
    choice_id UUID NOT NULL REFERENCES choices(id) ON DELETE CASCADE,
    user_id UUID NULL REFERENCES users(id) ON DELETE CASCADE,
    guest_id VARCHAR(64) NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_voter_identity CHECK (
        (user_id IS NOT NULL AND guest_id IS NULL) OR
        (user_id IS NULL AND guest_id IS NOT NULL)
    )
);

-- Aynı kayıtlı kullanıcının aynı ankete ikinci kez oy vermesini engelle
CREATE UNIQUE INDEX IF NOT EXISTS uq_votes_poll_user
    ON votes(poll_id, user_id)
    WHERE user_id IS NOT NULL;

-- Aynı misafir oturumunun aynı ankete ikinci kez oy vermesini engelle
CREATE UNIQUE INDEX IF NOT EXISTS uq_votes_poll_guest
    ON votes(poll_id, guest_id)
    WHERE guest_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_votes_poll_id ON votes(poll_id);
CREATE INDEX IF NOT EXISTS idx_votes_choice_id ON votes(choice_id);
```

> **Güncelleme (güncel şema `schema.sql` dosyasıdır):** `votes.guest_id` tarayıcı kimliğidir ve üye oylarında da saklanır. `chk_voter_identity` yalnızca ikisinden en az birinin dolu olmasını ister; `uq_votes_poll_guest` yalnızca misafir oylarını (`user_id IS NULL`) kapsar. Bir ankete o tarayıcıdan herhangi bir oy verilmişse misafir tekrar oy veremez (`cast_vote`). Misafire, hesapla verilmiş bir oyun seçimi işaretlenmeden gösterilir.

> **Güncelleme:** Ürünün adı **kararsizin**, logosu XOX ızgarasıdır (`static/favicon.svg`). Üyeler her ankete en fazla bir yorum yazabilir (`comments` tablosu); misafirler yalnızca okur.

> **Güncelleme:** Giriş, **e-posta veya kullanıcı adı** + parola ile yapılır (form alanı `identifier`).

> **Güncelleme:** `/yazilar` köşe yazıları bölümünü herkes okur; yalnızca asli üyeler (`users.is_columnist`) yazar (başlık 5–120, yazı 200–5000 karakter, isteğe bağlı tek görsel, `yazi-gorselleri` deposu).

> **Güncelleme:** Admin (`users.is_admin`) her anket, yorum ve yazıyı silebilir; `/admin` panelinden asli üyelik ve engel yönetir. Parola `/hesap` sayfasından değişir (`session_version` eski oturumları düşürür). İstek sınırları `app/ratelimit.py` + `hit_rate_limit()`.

> **Güncelleme:** Profil: `users.avatar` (16 hazır avatar veya `avatarlar` deposunda kare fotoğraf), `users.bio`; herkese açık `/u/{kullaniciadi}` sayfası.

> **Güncelleme:** `/sohbet` yalnızca üyelere açık genel odadır (`messages`, en fazla 300 karakter); istemci 4 saniyede bir son 50 mesajı ister.

> **Güncelleme:** Bildirimler seçicidir (`app/notify.py`): anketine yorum, oy eşikleri, yeni köşe yazısı, asli üyelik. `(user_id, ref)` tekildir; sohbet ve tekil oylar bildirim üretmez.

> **Güncelleme:** Her üye köşe yazısı yazar (günde 3). Rank puanla belirlenir: Acemi (0), Kalfa (100), Asli (300); admin elle de Asli verebilir (`is_columnist`). Puan `user_points()` ile hesaplanır. Anketlerde kategori, süre, tepki, günün anketi ve `/anket/{id}` sayfası vardır; akış `get_feed_v2` kullanır. Koyu tema düğmesi alttadır.

> **Güncelleme:** Herkes (misafirler dahil), sağ alttaki açılır panelde kimlerin çevrimiçi olduğunu görür (`GET /api/members`, `users.last_seen_at`; son 2,5 dakika).

### 4.1. Supabase Erişim Kuralı (`app/database.py`)
* Backend yalnızca sunucu tarafında çalıştığı için `SUPABASE_SERVICE_ROLE_KEY` kullanarak Supabase istemcisini başlatır. Böylece `users` tablosundaki `password_hash` ve `email` alanları hiçbir zaman istemciye doğrudan açılmaz; tüm veri filtrelemesi FastAPI Pydantic şemalarından geçer.

---

## 5. Kimlik Doğrulama (Auth) ve Gizlilik Mimarisi

1. **Kayıt Validasyonu (`RegisterRequest`):**
   * `email`: Geçerli e-posta formatı, küçük harfe normalize edilir (`email.strip().lower()`).
   * `username`: `3–24` karakter uzunluğunda, yalnızca küçük harf, rakam ve alt çizgi (`^[a-z0-9_]{3,24}$`).
   * `password`: En az `6` karakter. `bcrypt` ile tuzlanarak (salted) hashlenir.
2. **JWT Oturum Yönetimi (`app/security.py`):**
   * Başarılı giriş veya kayıt sonrasında `{"sub": str(user_id), "username": username, "exp": ...}` payload'ı ile `HS256` imzalı JWT üretilir.
   * Token, `response.set_cookie(key="access_token", value=token, httponly=True, samesite="lax", secure=IS_PROD, max_age=60*60*24*7)` ile tarayıcıya yazılır.
3. **Misafir Oy Kimliği (`guest_id`):**
   * Giriş yapmamış bir kullanıcı siteye ilk girdiğinde veya oy verdiğinde `guest_id` cookie'si yoksa sunucu tarafında `uuid4()` üretilir ve `HTTPOnly` cookie olarak atanır.
4. **Sıfır E-posta Sızıntısı:**
   * Şablonlara gönderilen `current_user` veya `poll.author` nesneleri yalnızca `{"id": ..., "username": ...}` alanlarını içerir. `email` alanı `SELECT` sorgularında dahi ana akışta çekilmez.

---

## 6. Tasarım Sistemi ve UI/UX Rehberi ("Soft Layered Pastel")

Arayüz, genç kullanıcı kitlesine hitap eden **ferah açık arka plan üzerinde birbirinin üzerine katmanlanan (ton-sür-ton) canlı pastel yüzeyler** estetiğiyle tasarlanacaktır.

### 6.1. CSS Tasarım Token'ları (`static/css/style.css`)

```css
:root {
  /* Katmanlı Arka Planlar */
  --bg-canvas: #FAF9F6;              /* Ana sayfa zemini: Sıcak kırık beyaz */
  --bg-surface: #FFFFFF;             /* Anket kartı ana zemini */
  --bg-surface-subtle: #F5F3FF;      /* İkincil iç yüzeyler (Input ve alt paneller) */

  /* Canlı Pastel Tonlar ve Yüksek Kontrastlı Koyu Metinler (WCAG AA) */
  --pastel-lavender: #EDE9FE;        /* İkincil butonlar ve rozetler */
  --pastel-lavender-hover: #DDD6FE;
  --ink-lavender: #5B21B6;

  --pastel-mint: #D1FAE5;            /* Oy sonuç barı dolgu rengi */
  --pastel-mint-strong: #A7F3D0;     /* Kullanıcının seçtiği şık vurgusu */
  --ink-mint: #065F46;

  --pastel-peach: #FFEDD5;           /* Ana CTA ("+ Kararsızım Sor") */
  --pastel-peach-hover: #FED7AA;
  --ink-peach: #9A3412;

  --pastel-sky: #E0F2FE;             /* Seçenek hover ve aktif seçim yüzeyi */
  --pastel-sky-hover: #BAE6FD;
  --ink-sky: #075985;

  --pastel-rose: #FFE4E6;            /* Hata uyarıları ve silme aksiyonları */
  --ink-rose: #9F1239;

  /* Tipografi ve Kenarlıklar */
  --text-primary: #1E1B4B;           /* Yumuşak derin lacivert-antrasit */
  --text-secondary: #64748B;         /* Zaman damgası ve ikincil bilgiler */
  --border-pastel: #E9E5F5;          /* İnce pastel çerçeve */

  /* Köşe Yuvarlaklıkları ve Gölgeler */
  --radius-card: 22px;
  --radius-option: 14px;
  --radius-pill: 9999px;
  --shadow-card: 0 10px 30px -6px rgba(91, 33, 182, 0.06);
  --shadow-hover: 0 14px 34px -6px rgba(91, 33, 182, 0.11);
}
```

### 6.2. Bileşen ve Etkileşim Kuralları
* **Tipografi:** Google Fonts üzerinden `'Plus Jakarta Sans', sans-serif` (400, 500, 600, 700 ağırlıkları).
* **Sayfa Düzeni:** Ortalanmış tek sütunlu akış (`max-width: 640px`, mobil uyum için `padding: 0 16px`).
* **Navbar:** Sticky üst bar (`backdrop-filter: blur(12px)`). Solda marka logosu (**kararsızım.** — son nokta pastel şeftali/lavanta vurgulu), sağda misafirler için *"Giriş Yap"* & *"Kayıt Ol"*, üyeler için *"@kullaniciadi"*, *"+ Sor"* ve *"Çıkış"* butonları.
* **Anket Kartı İki Durumlu Görünümü:**
  1. **Oylama Öncesi (Interactive Mode):** Seçenekler tıklanabilir pastel çerçeveli kutular halinde listelenir. Üzerine gelindiğinde (`:hover`) arka plan `--pastel-sky` rengine döner ve hafifçe sağa kayar (`transform: translateX(4px)`).
  2. **Oylama Sonrası (Results Mode):** Kullanıcı bir seçeneğe tıkladığı anda (veya sayfayı yeniden açtığında daha önce oy vermişse) seçenek kutularının arkasında yüzdelik orana göre genişleyen (`transition: width 0.55s cubic-bezier(0.22, 1, 0.36, 1)`) pastel dolgu barları (`--pastel-mint` / `--pastel-mint-strong`), sağda `%XX` oranı, kullanıcının işaretlediği şıkta onay rozeti (`✓`) ve kart altında toplam oy sayacı görünür.

---

## 7. Sayfa Rotaları ve REST API Sözleşmeleri

### 7.1. HTML Sayfa Rotaları (`app/routers/pages.py`)
* `GET /` — Ana akış sayfası (`index.html`). Tüm anketleri, seçeneklerini, toplam oy sayılarını ve mevcut kullanıcının/misafirin oy verdiği şıkları tek seferde derleyerek render eder.
* `GET /register` — Kayıt sayfası (`register.html`). Giriş yapmış kullanıcıyı `/` adresine yönlendirir.
* `GET /login` — Giriş sayfası (`login.html`). `?next=/create` parametresini destekler.
* `GET /create` — Anket oluşturma sayfası (`create_poll.html`). Giriş yapmamış misafirleri `/login?next=/create` adresine yönlendirir (`303 See Other`).

### 7.2. Form ve API Endpoint'leri
* `POST /auth/register` — Yeni kullanıcı oluşturur, JWT cookie atar ve `/` adresine yönlendirir (Hata durumunda formu Türkçe hata mesajıyla yeniden render eder).
* `POST /auth/login` — E-posta ve parola doğrular, JWT cookie atar ve `next` adresine (varsayılan `/`) yönlendirir.
* `POST /auth/logout` — `access_token` cookie'sini siler ve `/` adresine yönlendirir.
* `POST /polls/create` — Giriş yapmış kullanıcıdan `question` ve `choices[]` listesini alır; `2 <= len(choices) <= 5` kuralını doğrular, veritabanına yazar ve `/` adresine yönlendirir.
* `POST /api/polls/{poll_id}/vote` — **Canlı Oylama JSON API'si:**
  * **Request Body:**
    ```json
    {
      "choice_id": "uuid-string"
    }
    ```
  * **Başarılı Yanıt (`200 OK`):**
    ```json
    {
      "status": "success",
      "poll_id": "uuid-string",
      "selected_choice_id": "uuid-string",
      "total_votes": 24,
      "choices": [
        { "id": "uuid-1", "text": "Sinemaya gitmek", "votes": 15, "percentage": 62.5 },
        { "id": "uuid-2", "text": "Restorana gitmek", "votes": 9, "percentage": 37.5 }
      ]
    }
    ```
  * **Hata Yanıtları:**
    * `400 Bad Request`: Seçenek bu ankete ait değilse.
    * `409 Conflict`: Kullanıcı veya misafir bu ankete daha önce oy vermişse (`{"detail": "Bu ankete zaten oy verdiniz."}`).
* `DELETE /api/polls/{poll_id}` — Yalnızca anketin sahibi (`poll.author_id == current_user.id`) kendi anketini silebilir.

---

## 8. Vercel Deployment Yapılandırması

Vercel Python runtime'ı, `app/main.py` dosyası içindeki `app = FastAPI()` nesnesini otomatik olarak algılar ve serverless fonksiyon olarak dağıtır.

1. **`requirements.txt`:**
   ```text
   fastapi>=0.115.0
   uvicorn[standard]>=0.32.0
   jinja2>=3.1.4
   python-multipart>=0.0.12
   supabase>=2.10.0
   pydantic[email]>=2.9.0
   pydantic-settings>=2.6.0
   PyJWT>=2.9.0
   bcrypt>=4.2.0
   python-dotenv>=1.0.1
   ```
2. **Statik Dosyalar (`app/main.py`):**
   ```python
   from pathlib import Path
   from fastapi import FastAPI
   from fastapi.staticfiles import StaticFiles

   BASE_DIR = Path(__file__).resolve().parent.parent
   app = FastAPI(title="Kararsızım")
   app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
   ```
3. **Ortam Değişkenleri (`.env` ve Vercel Dashboard):**
   ```env
   SUPABASE_URL=https://your-project-id.supabase.co
   SUPABASE_SERVICE_ROLE_KEY=your-service-role-key
   JWT_SECRET_KEY=uzun-rastgele-guvenli-gizli-anahtar
   ENVIRONMENT=production
   ```

---

## 9. Fazlara Bölünmüş Uygulama Planı

Geliştirme süreci birbirinden bağımsız test edilebilir **6 faza** ayrılmıştır:

### FAZ 1: Proje İskeleti, Supabase Şeması ve Konfigürasyon
* **Görevler:**
  1. Bölüm 3'teki klasör ve dosya yapısını oluştur (`app/`, `templates/`, `static/`).
  2. `requirements.txt`, `.env.example`, `.gitignore` ve `schema.sql` dosyalarını hazırla.
  3. `app/config.py`, `app/database.py` ve `app/main.py` temel iskeletini ve `/api/health` uç noktasını yaz.
* **Doğrulama:** `uvicorn app.main:app --reload` komutu hatasız başlamalı ve `GET /api/health` `{"status": "ok"}` dönmelidir. *(Kullanıcı bu aşamada `schema.sql` içeriğini Supabase SQL Editor'de çalıştırıp `.env` dosyasını doldurur.)*

### FAZ 2: Pastel Tasarım Sistemi ve Kimlik Doğrulama (Auth)
* **Görevler:**
  1. `static/css/style.css` dosyasına Bölüm 6'daki tüm pastel tasarım token'larını, kart stillerini, form bileşenlerini ve mobil uyumluluk kurallarını yaz.
  2. `templates/base.html`, `templates/login.html` ve `templates/register.html` şablonlarını oluştur.
  3. `app/security.py`, `app/dependencies.py` ve `app/routers/auth.py` dosyalarını kodla (`bcrypt` parola hashleme, `HTTPOnly` JWT cookie, `/register`, `/login`, `/logout`).
  4. E-posta adresinin hiçbir HTML çıktısında veya yanıt şemasında yer almadığını doğrula.
* **Doğrulama:** Kayıt olma, giriş yapma ve çıkış yapma akışları çalışmalı; giriş yapmamış kullanıcı `/create` adresine gittiğinde `/login?next=/create` adresine yönlendirilmelidir.

### FAZ 3: Dinamik Anket Oluşturma ve Ana Akış (Feed)
* **Görevler:**
  1. `templates/create_poll.html` ve `static/js/create_poll.js` dosyalarını oluştur. Başlangıçta 2 seçenek kutusu göster; *"Seçenek Ekle (+)"* ile en fazla 5'e kadar kutu eklenebilsin, 2'den fazla kutu varsa silme (`×`) butonu aktif olsun.
  2. Backend'de (`POST /polls/create`) en az 2, en fazla 5 dolu seçenek olduğunu doğrula ve `polls` ile `choices` tablolarına kaydet.
  3. `GET /` (`templates/index.html`) rotasında tüm anketleri yeniden eskiye listele. Henüz anket yoksa samimi bir "Boş Durum (Empty State)" kartı göster.
* **Doğrulama:** Giriş yapmış kullanıcı 2–5 seçenekli anket açabilmeli ve anket ana sayfada `@kullaniciadi` etiketiyle listelenmelidir.

### FAZ 4: Sayfa Yenilemeden Canlı Oylama (AJAX / Fetch)
* **Görevler:**
  1. `POST /api/polls/{poll_id}/vote` uç noktasını yaz. Giriş yapmamış misafirler için `guest_id` cookie'si üret/oku.
  2. Veritabanı `UNIQUE` kısıtlaması (`23505` duplicate key hatası) yakalandığında `409 Conflict` döndür.
  3. `static/js/voting.js` dosyasını yaz: Seçeneğe tıklandığında `fetch` isteği gönder, kartı sayfa yenilenmeden sonuç moduna geçir ve pastel doluluk çubuklarını animasyonla doldur.
  4. `GET /` açılışında kullanıcının veya misafir oturumunun daha önce oy verdiği anketleri tespit ederek doğrudan sonuç modunda render et.
* **Doğrulama:** Hem üye hem de gizli sekmedeki misafir kullanıcı oy verebilmeli, yüzdeler anında güncellenmeli ve sayfa yenilendiğinde mükerrer oy engellenmelidir.

### FAZ 5: Güvenlik Sertleştirme, Silme Özelliği ve UX İyileştirmeleri
* **Görevler:**
  1. Jinja2 auto-escaping ile XSS koruması ve uzun kelimeler için `overflow-wrap: anywhere` CSS kuralını uygula.
  2. Çift tıklamayı önlemek için anket oluşturma ve oylama sırasında butonlara `disabled / loading` durumu ekle.
  3. Anket sahibine kendi kartında görünür olan zarif bir *"Sil"* butonu (`DELETE /api/polls/{poll_id}`) ve onay mekanizması ekle.
* **Doğrulama:** Hatalı veya boş formlarda kullanıcı dostu Türkçe uyarı mesajları (Toast/Banner) görünmelidir.

### FAZ 6: Vercel Canlıya Alma (Deployment) Kontrolü
* **Görevler:**
  1. Tüm mutlak/göreli dosya yollarının (`Path(__file__).resolve()`) Vercel serverless ortamında sorunsuz çalıştığını doğrula.
  2. `README.md` içine Supabase kurulumu, Vercel Environment Variables tanımlama ve tek tıkla deploy adımlarını ekle.

---

## 10. Claude Code İçin Hazır Başlangıç Komutları

Claude Code terminalini proje klasöründe açtıktan sonra fazları şu komutlarla sırayla tetikleyebilirsin:
* **Faz 1:** `"CLAUDE.md dosyasını oku. Faz 1'deki klasör yapısını, requirements.txt, schema.sql ve temel FastAPI sağlık kontrolü uygulamasını oluştur."`
* **Faz 2:** `"Supabase şemasını çalıştırdım ve .env dosyasını hazırladım. Şimdi CLAUDE.md Faz 2'yi uygula: Pastel tasarım sistemini ve JWT cookie tabanlı kayıt/giriş sistemini kodla."`
* **Faz 3:** `"CLAUDE.md Faz 3'ü uygula: 2-5 seçenekli dinamik anket oluşturma sayfasını ve ana sayfa akışını tamamla."`
* **Faz 4:** `"CLAUDE.md Faz 4'ü uygula: Üye ve misafir destekli canlı oylama API'sini ve animasyonlu pastel sonuç barlarını kodla."`
* **Faz 5 & 6:** `"CLAUDE.md Faz 5 ve Faz 6'yı uygula: Anket silme özelliğini, UX iyileştirmelerini ve Vercel deployment hazırlıklarını tamamla."`