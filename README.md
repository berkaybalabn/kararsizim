# Kararsızım.

Karar veremediğin anlarda topluluğa danıştığın mikro-anket uygulaması.
FastAPI + Jinja2 + Vanilla CSS/JS, veritabanı Supabase (PostgreSQL), yayın Vercel.
Teknik kurallar: [CLAUDE.md](CLAUDE.md).

## 1. Supabase kurulumu

1. [supabase.com](https://supabase.com) üzerinde bir proje oluştur (Türkiye için `eu-central-1` / Frankfurt).
2. **SQL Editor**'de [schema.sql](schema.sql) dosyasının tamamını çalıştır.
3. **Project Settings → API**'den proje adresini, **API Keys**'ten `sb_secret_...` anahtarını al.
   Bu anahtar yalnızca sunucuda durur; depoya veya istemci koduna koyma.

## 2. Yerelde çalıştırma

```bash
python3.13 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
cp .env.example .env   # değerleri doldur
.venv/bin/uvicorn app.main:app --reload
```

Uygulama `http://localhost:8000` adresinde açılır. Testler (veritabanı gerektirmez):

```bash
.venv/bin/python -m pytest
```

## 3. Vercel ortam değişkenleri

| Değişken | Değer |
| :--- | :--- |
| `SUPABASE_URL` | `https://<proje-id>.supabase.co` |
| `SUPABASE_SERVICE_ROLE_KEY` | Supabase gizli anahtarı |
| `JWT_SECRET_KEY` | Uzun, rastgele bir değer (yereldekinden farklı olsun) |
| `ENVIRONMENT` | `production` (cookie'ler `Secure` olur) |

`JWT_SECRET_KEY` üretmek için:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(64))"
```

## 4. Deploy

[![Deploy with Vercel](https://vercel.com/button)](https://vercel.com/new/clone?repository-url=https%3A%2F%2Fgithub.com%2Fberkaybalabn%2Fkararsizim&env=SUPABASE_URL,SUPABASE_SERVICE_ROLE_KEY,JWT_SECRET_KEY,ENVIRONMENT)

Düğme deponun bir kopyasını oluşturur. Mevcut depoyu bağlamak için:

1. Vercel'de **Add New → Project** ile bu GitHub deposunu içe aktar.
2. Yukarıdaki dört değişkeni **Environment Variables** bölümüne gir.
3. **Deploy**'a bas. Sonrasında `main` dalına her push otomatik yayınlanır.

Ek ayar gerekmez: Vercel `app/main.py` içindeki `app` nesnesini algılar,
[vercel.json](vercel.json) fonksiyonu Frankfurt'ta (`fra1`) çalıştırır,
[.python-version](.python-version) Python sürümünü belirler.

### Yayın sonrası kontrol

- `/api/health` → `{"status":"ok"}`
- Ana sayfa stilli açılıyor, kayıt / giriş / anket / oy / silme çalışıyor.
- Girişsiz `/create` → `/login?next=/create`

## Bilinen sınırlar

- Cookie silen, gizli sekme veya başka tarayıcı kullanan misafir yeniden oy verebilir.
- İstek hız sınırı (rate limit) yoktur; kötüye kullanım görülürse eklenmelidir.
