# Mimari Doküman (`ARCHITECTURE.md`)

## 1. Sistem Özeti ve Teknoloji Yığını

**Supermarket Catalog & 2D Floor Map**, mağaza yöneticilerinin 2D süpermarket kat planları (raflar ve mimari sabitler/fixture'lar) tasarlamasını, ürün/barkod envanterini raf içi derinlik (`pos_x`, `pos_y`) konumlarıyla yönetmesini ve son kullanma tarihi (SKT) uyarılarını harita üzerinde anlık izlemesini sağlayan tam yığın (full-stack) bir uygulamadır. Sistem hem geçici RAM tabanlı **Demo Modu** hem de kalıcı **Yönetici Modu** sunar.

| Bileşen | Teknoloji / Araç | Giriş Noktası (Entry Point) |
| --- | --- | --- |
| **Backend API** | Python 3.12, FastAPI, Uvicorn (`--workers 1`), `bcrypt`, `PyJWT` | `backend/app/main.py` (`app = create_app()`) |
| **Veritabanı & Göçler** | SQLite (`aiosqlite`, WAL modu, `foreign_keys=ON`), saf `.sql` dosyaları | `backend/app/migrate.py` (`python -m app.migrate up`) |
| **Yönetici Seed CLI** | Python CLI (`AuthService.seed_manager`) | `backend/app/seed.py` (`python -m app.seed`) |
| **Frontend SPA** | Vanilla ES Modules, Konva.js `9.3.18`, CSS3 (`100dvh`, Safe Area) | `frontend/index.html` -> `frontend/js/ui.js` (`bootApp`) |
| **Altyapı & Kalite** | Docker (`python:3.12-slim`), Docker Compose, `pytest`, `ruff`, `mypy` | `Dockerfile`, `docker-compose.yml`, `Makefile` |

---

## 2. Dizin Yapısı ve İsimlendirme Kuralları

Önbellek (`__pycache__`), derleme çıktıları, loglar ve dışa aktarım klasörleri hariç tutulmuş temiz proje ağacı ve isimlendirme kuralları:

```text
Design_Project/
├── backend/
│   ├── app/
│   │   ├── main.py                 # FastAPI uygulama fabrikası ve lifespan yönetimi
│   │   ├── constants.py            # Paylaşılan limitler, enumlar, hata kodları ve mesajlar
│   │   ├── settings.py             # .env yükleyici ve üretim ortamı doğrulayıcı
│   │   ├── schemas.py              # API v1 Pydantic istek/yanıt sözleşmeleri
│   │   ├── dependencies.py         # FastAPI Depends sağlayıcıları, aktör & hız limiti kontrolleri
│   │   ├── error_handlers.py       # Merkezi ErrorResponse istisna yakalayıcıları
│   │   ├── exceptions.py           # Domain hata hiyerarşisi
│   │   ├── rate_limiter.py         # Sınırlı bellek içi kayan pencere IP hız sınırlayıcı
│   │   ├── security.py             # bcrypt parola doğrulama ve HS256 JWT işlemleri
│   │   ├── logger.py               # Standart formatlı konsol + RotatingFileHandler logger
│   │   ├── migrate.py / seed.py    # CLI göç çalıştırıcısı ve yönetici hesap tohumlayıcı
│   │   ├── utils.py                # Tarih, barkod, grid snap ve metin doğrulayıcıları
│   │   ├── models/                 # Saf OOP domain sınıfları (supermarket, shelf, fixture, product, template, user, geometry)
│   │   ├── routes/                 # REST uç noktaları (system, auth, demo, stores, templates)
│   │   ├── services/               # İş akışı ve arka uç stratejisi (store_service, store_backends, template_service, auth_service, config_service)
│   │   └── storage/                # SQLite havuzu (database.py), SQL önbelleği (sql_loader.py), repository'ler (*_repository.py) ve RAM demo (demo_store.py)
│   ├── sql/
│   │   ├── migrations/             # Sıralı şema göçleri: <NNN>_<slug>.sql (001..003)
│   │   └── queries/                # Varlık bazlı sorgular: <entity>/<action>.sql (fixtures, migrations, products, shelves, stores, templates, users)
│   └── tests/                      # Test fabrikası (helpers.py) ve modüler testler (test_*.py)
├── frontend/
│   ├── index.html                  # Tek sayfa kabuğu ve modal/drawer şablonları
│   ├── vercel.json                 # Vercel statik barındırma başlık ve yönlendirme ayarları
│   ├── css/styles.css              # Light/Dark tema tokenları ve duyarlı yerleşim
│   └── js/                         # ui.js, api.js, canvas.js, fixtures.js, layout.js, minimap.js, search.js, export.js, helpers.js, constants.js
├── data/supermarket.db             # Kalıcı SQLite veritabanı dosyası (çalışma anında -wal/-shm oluşur)
├── Dockerfile / docker-compose.yml # Tek worker API konteyneri ve kalıcı volume tanımı
├── Makefile / pyproject.toml       # Görev otomasyonu, pytest, ruff ve strict mypy ayarları
└── .env.example / README.md        # Ortam şablonu ve kurulum dokümanı
```

**İsimlendirme Kuralları:**
* **SQL Göçleri:** `backend/sql/migrations/<NNN>_<slug>.sql` desenine uymalıdır (`sql_loader.py` regex ile doğrular ve SHA-256 checksum alır).
* **SQL Sorguları:** `backend/sql/queries/<varlik>/<eylem>.sql` olarak gruplanır ve yalnızca göreceli yol anahtarıyla (`"stores/get_by_id.sql"`) çağrılır.
* **API Sürümü:** Tüm iş uç noktaları `/api/v1` öneki altındadır (`/health` hariç).

---

## 3. Katmanlar ve Modül Sorumlulukları

* **Sunum & Çizim Katmanı (`frontend/js/`):**
  * `ui.js` merkezi durum koordinatörüdür; `api.js` ile haberleşir, modal/drawer odak yönetimini (`Tab`/`Esc`) yürütür ve değişiklikleri `StoreMapCanvas`'a (`canvas.js`) aktarır.
  * `canvas.js` ve `fixtures.js` 6 ayrı Konva katmanı yönetir (`gridLayer`, `storageLayer`, `guideLayer`, `shelvesLayer`, `fixturesLayer`, `dimensionsLayer`). İki parmak pinch-zoom başladığında aktif sürüklemeyi API isteği atmadan iptal eder.
  * `layout.js` saf geometri motorudur; çoklu raf hizalama (`computeAlignmentBatch`), engel-duyarlı otomatik koridor yerleşimi (`computeAutoLayoutBatch`) ve koridor ölçüm çizgilerini (`computeAisleDimensions`) hesaplar.
  * `minimap.js` (`ShelfMinimapController`) raf içi Front/Back pin sürükleme kontrolünü, `search.js` (`ProductSearchController`) `300ms` debounce + `AbortController` ile ürün aramayı, `export.js` ise sunucuya yük bindirmeden `stage.toDataURL` ile başlık/lejantlı PNG üretimini üstlenir.
* **API & Güvenlik Katmanı (`routes/`, `dependencies.py`, `rate_limiter.py`, `error_handlers.py`):**
  * `get_current_actor()` gelen isteği `Authorization: Bearer` (JWT -> Yönetici) veya `X-Demo-Session` (RAM -> Demo) olarak `ActorContext` nesnesine çözer.
  * `InMemoryRateLimiter` genel (`120/60sn`), giriş (`15/60sn`) ve demo oluşturma (`5/300sn`) kovalarını IP bazlı sınırlar (`TRUST_PROXY_HEADERS=true` iken `CF-Connecting-IP` ve `X-Forwarded-For` okunur, `OPTIONS` istekleri atlanır).
  * `register_error_handlers()` tüm domain, Pydantic, auth, limit ve SQLite hatalarını tek tip `ErrorResponse(code, message, details)` JSON çıktısına çevirir.
* **Servis & Strateji Katmanı (`services/`):**
  * `StoreService` ve `TemplateService` gelen şemaları OOP modellerine dönüştürür; aktör tipine göre `DemoStoreBackend` veya `SqlStoreBackend` stratejisine delege eder.
  * `StoreLockRegistry` kalıcı yazma işlemlerinde aynı yöneticiye (`owner_user_id`) ait eşzamanlı SQLite mutasyonlarını `asyncio.Lock` ile sıraya sokar.
* **Saf Domain Katmanı (`backend/app/models/`):**
  * `Supermarket`, `Shelf`, `StoreFixture`, `ShelfTemplate`, `Product`, `User` ile `FloorRect`/`Dimensions`/`Position` değer nesnelerini içerir. Sınır, çakışma, kapı açılma alanı, atomik toplu yerleşim (`apply_batch_shelf_layout`), mağaza klonlama (`clone_for_store`) ve SKT hesaplamaları framework'ten tamamen bağımsızdır.
* **Depolama & Yaşam Döngüsü Katmanı (`storage/`, `migrate.py`):**
  * `DatabaseManager` `aiosqlite` bağlantılarını `PRAGMA foreign_keys=ON` ve `busy_timeout=5000` ile açar; dosya tabanlı DB'de WAL modunu etkinleştirir.
  * `StoreRepository` mağaza ağacını (`supermarkets`, `shelves`, `store_fixtures`, `products`) `IN (...)` sorgularıyla N+1 döngüsü olmadan toplu yükler.
  * `DemoSessionManager` izole RAM çalışma alanlarını oturum bazlı `asyncio.Lock` ile korur; arka plan görevi her `300sn`'de süresi dolan oturumları temizler.

---

## 4. Veri Akışı ve Yaşam Döngüsü (Data Flow)

```text
[Kullanıcı Etkileşimi (Konva Drag / Drawer / Form)]
        │  1. İstemci ön doğrulaması (helpers.js / layout.js)
        ▼
[api.js: apiRequest()] ──(Authorization: Bearer | X-Demo-Session)──┐
        │                                                          ▼
        │                                           [FastAPI Router + RateLimiter]
        │                                                          │
        │                                            get_current_actor() -> ActorContext
        │                                                          │
        │                                                          ▼
        │                                           [StoreService / TemplateService]
        │                                            (Pydantic -> Saf OOP Domain Kontrolü)
        │                                                ┌─────────┴─────────┐
        │                                      (is_demo=True)         (is_demo=False)
        │                                                ▼                   ▼
        │                                      [DemoStoreBackend]    [SqlStoreBackend]
        │                                       session.lock (RAM)    StoreLockRegistry
        │                                       remaining_edits -= 1  aiosqlite Transaction
        │                                                └─────────┬─────────┘
        │  2. Yanıt (Entity + warnings + demo_status)              │
        ◀──────────────────────────────────────────────────────────┘
        │
        ├─(Başarılı)──▶ Lokal store state güncellenir -> Konva katmanları + rozet yenilenir
        └─(Hata: 400/409/410/429)──▶ Önceki raf koordinatı geri alınır / Demo Yenile modalı açılır
```

* **Sunucu Başlangıç Yaşam Döngüsü (`lifespan`):** `DatabaseManager.initialize()` -> `preload_queries()` (diskten `.sql` önbellekleme) -> `apply_migrations()` (transactional DDL + `schema_migrations` kaydı) -> `DemoSessionManager` ve `_demo_cleanup_loop` arka plan görevinin başlatılması.
* **İstemci Başlangıç Yaşam Döngüsü (`bootApp`):** Tema tespiti -> `GET /api/v1/config` ile sunucu sınırlarının `RUNTIME_CONFIG`'e yazılması -> Konva sahnesinin kurulması -> `AUTH_TOKEN` varsa `/auth/me`, yoksa `/demo/session` üzerinden çalışma alanının yüklenmesi.

---

## 5. Veri Modelleri ve Tek Doğru Kaynak (Source of Truth)

| Katman / Kapsam | Tek Doğru Kaynak (SSOT) | Tutulan Veriler |
| --- | --- | --- |
| **Statik Kurallar & Limitler** | `backend/app/constants.py` & `settings.py` -> `GET /api/v1/config` -> `frontend/js/constants.js` (`RUNTIME_CONFIG`) | Mağaza/raf/fixture min-max boyutları, `0.5m` grid adımı, SKT uyarı gün sayısı (`7`), şekil/tip/ikon/renk enumları, demo kotaları (`25` edit / `7200s`), hız limitleri. |
| **Tema & Renk Tokenları** | `frontend/css/styles.css` (`:root`, `[data-theme="dark"]`) & `constants.js` (`THEMES`, `SHELF_COLOR_THEMES`) | Light/Dark DOM ve Konva renk paletleri, SKT uyarı renkleri ve boyut/z-index tokenları. |
| **Çalışma Zamanı (RAM & Tarayıcı)** | Backend `app.state` (`DemoSessionManager`, `InMemoryRateLimiter`, `StoreLockRegistry`, `_QUERY_CACHE`) & Frontend `ui.js` (`state`) + `localStorage` | Aktif demo mağazaları/şablonları, IP hız sayaçları, sahip kilitleri, önbellekli SQL metinleri; tarayıcıda JWT, demo ID, aktif mağaza ID ve tema tercihi. |
| **Kalıcı Veritabanı** | `data/supermarket.db` (Docker'da `/app/data/supermarket.db` volume) | `schema_migrations`, `users`, `supermarkets`, `shelves`, `store_fixtures`, `products`, `shelf_templates`. |

**Varlık İlişki Özeti:** `User (1) -> (0..*) Supermarket` ve `ShelfTemplate`. `Supermarket (1) -> (0..*) Shelf` ve `StoreFixture`. `Shelf (1) -> (0..*) Product`. `Supermarket` içinde ayrı bir ürün listesi tutulmaz; `get_all_products()` ürünleri her zaman raflardan dinamik toplar.

---

## 6. Sınıf Yapısı (Class Diagrams) ve Tasarım Desenleri

Çekirdek iş kuralları framework'ten bağımsız saf Python OOP modelleri içinde izole edilirken, servis katmanında kalıcı (SQLite) ve geçici (RAM Demo) çalışma modları ortak protokol sözleşmeleri arkasında birleştirilir.

### 6.1. Katmanlı Sınıf Diyagramları

#### 1. Katman: Domain Modeli (`backend/app/models/`)

Bu katman yalnızca saf Python `@dataclass` ve domain sınıflarından oluşur; FastAPI, Pydantic veya `aiosqlite` bağımlılığı içermez.

```mermaid
classDiagram
    class Supermarket {
        +str supermarket_id
        +str name
        +str location
        +Dimensions size
        +tuple~Shelf~ shelves
        +tuple~StoreFixture~ fixtures
        -_barcodes: set~str~
        +get_all_products() list~Product~
        +add_shelf(shelf) void
        +update_shelf_rect(shelf_number, new_rect) void
        +apply_batch_shelf_layout(updates) list~Shelf~
        +remove_shelf(shelf_number, force) Shelf
        +add_fixture(fixture) void
        +update_fixture(fixture_id, spec) StoreFixture
        +remove_fixture(fixture_id) StoreFixture
        +get_shelf_warnings(shelf_number) list~str~
        +clone_for_store(new_id, name, loc, include_products, id_gen) Supermarket
        +add_product(product) void
        +update_product(product_id, spec) Product
        +remove_product(product_id) Product
    }

    class Shelf {
        +int shelf_number
        +str label
        +FloorRect rect
        +str shape
        +int rotation
        +str shelf_type
        +str color
        +str icon
        +tuple~Product~ products
        +add_product(product) void
        +remove_product_by_id(product_id) Product
        +has_products() bool
        +has_barcode(barcode) bool
        +overlaps_with(other) bool
        +fits_within(store_size) bool
    }

    class StoreFixture {
        +str fixture_id
        +str fixture_type
        +str label
        +FloorRect rect
        +int rotation
        +str open_side
        +is_solid() bool
        +has_swing_clearance() bool
        +blocks_clearance() bool
        +fits_within(store_size) bool
        +swing_clearance_rect(store_size) FloorRect
        +blocks_rect(other, store_size) bool
        +warns_rect(other, store_size) bool
    }

    class Product {
        +str product_id
        +str name
        +str barcode
        +date expiration_date
        +int shelf_number
        +float pos_x
        +float pos_y
        +is_front_row() bool
        +days_until_expiry(reference_date) int
        +is_expired(reference_date) bool
        +is_expiring_soon(reference_date) bool
    }

    class ShelfTemplate {
        +str template_id
        +str name
        +float width
        +float height
        +str shape
        +str shelf_type
        +str color
        +str icon
    }

    class User {
        +str user_id
        +str username
        +str hashed_password
        +str role
    }

    class Dimensions {
        +float width
        +float height
    }

    class Position {
        +float x
        +float y
    }

    class FloorRect {
        +float x
        +float y
        +float width
        +float height
        +right() float
        +bottom() float
        +overlaps_with(other) bool
        +fits_within(bounds) bool
    }

    class SupermarketSpec {
        <<Parameter Object>>
        +str supermarket_id
        +str name
        +str location
        +Dimensions size
    }

    class ShelfSpec {
        <<Parameter Object>>
        +int shelf_number
        +str label
        +FloorRect rect
        +str shape
        +int rotation
        +str shelf_type
        +str color
        +str icon
    }

    class StoreFixtureSpec {
        <<Parameter Object>>
        +str fixture_id
        +str fixture_type
        +FloorRect rect
        +str label
        +int rotation
        +str open_side
    }

    class ProductSpec {
        <<Parameter Object>>
        +str product_id
        +str name
        +str barcode
        +date expiration_date
        +int shelf_number
        +float pos_x
        +float pos_y
    }

    class ProductUpdateSpec {
        <<Parameter Object>>
        +str name
        +str barcode
        +date expiration_date
        +int shelf_number
        +float pos_x
        +float pos_y
    }

    class ShelfLayoutItemSpec {
        <<Parameter Object>>
        +int shelf_number
        +FloorRect rect
        +int rotation
    }

    Supermarket "1" *-- "0..*" Shelf : contains
    Supermarket "1" *-- "0..*" StoreFixture : contains
    Shelf "1" *-- "0..*" Product : holds
    Supermarket "1" --> "1" Dimensions : floor size
    Shelf "1" --> "1" FloorRect : bounds
    StoreFixture "1" --> "1" FloorRect : bounds
    FloorRect ..> Position : validates x,y via
    FloorRect ..> Dimensions : validates w,h via
    Supermarket ..> SupermarketSpec : constructed via
    Supermarket ..> ProductUpdateSpec : updates via
    Supermarket ..> ShelfLayoutItemSpec : batch moves via
    Shelf ..> ShelfSpec : constructed via
    StoreFixture ..> StoreFixtureSpec : constructed via
    Product ..> ProductSpec : constructed via
```

*(Not: `FixtureUpdateSpec`, `ShelfTemplateSpec` ve `UserSpec` sınıfları da aynı `Parameter Object` desenini izler; diyagramı sade tutmak için temel örnekler gösterilmiştir.)*

#### 2. Katman: Servis, Strateji ve Depolama (`backend/app/services/`, `storage/`)

```mermaid
classDiagram
    class StoreService {
        <<Strategy Context>>
        -_id_generator: Callable
        -_demo_backend: StoreBackendProtocol
        -_sql_backend: StoreBackendProtocol
        +list_stores(actor) SupermarketListResponse
        +create_store(actor, payload) SupermarketResponse
        +clone_store(target, payload) SupermarketResponse
        +add_shelf(target, payload) ShelfResponse
        +batch_update_shelves(target, payload) ShelfBatchLayoutResponse
        +add_fixture(target, payload) FixtureResponse
        +add_product(target, payload) ProductResponse
        +search_products(target, query_text) ProductSearchResponse
        -_backend_for(actor) StoreBackendProtocol
    }

    class StoreBackendProtocol {
        <<Strategy Interface>>
        +list_stores(actor) tuple
        +create_store(actor, store) tuple
        +get_store(target) tuple
        +update_store(target, payload) tuple
        +delete_store(target) DemoStatusResponse
        +clone_store(target, spec) tuple
        +add_shelf(target, shelf) tuple
        +batch_update_shelves(target, updates) tuple
        +add_fixture(target, fixture) tuple
        +add_product(target, product) tuple
        +search_products(target, query_text) tuple
    }

    class DemoStoreBackend {
        <<Concrete Strategy>>
        -_demo_manager: DemoSessionManagerProtocol
        +list_stores(actor) tuple
        +create_store(actor, store) tuple
        +clone_store(target, spec) tuple
        +batch_update_shelves(target, updates) tuple
        +search_products(target, query_text) tuple
    }

    class SqlStoreBackend {
        <<Concrete Strategy>>
        -_store_repo: StoreRepositoryProtocol
        -_store_locks: StoreLockRegistryProtocol
        +list_stores(actor) tuple
        +create_store(actor, store) tuple
        +clone_store(target, spec) tuple
        +batch_update_shelves(target, updates) tuple
        +search_products(target, query_text) tuple
    }

    class StoreRepositoryProtocol {
        <<Repository Interface>>
        +create_supermarket(store, owner_user_id) Supermarket
        +list_by_owner(owner_user_id) list~Supermarket~
        +get_by_id(supermarket_id, owner_user_id) Supermarket
        +batch_update_shelves(supermarket_id, shelves) list~Shelf~
        +clone_supermarket(store, owner_user_id) Supermarket
        +search_products(supermarket_id, query_text) list~Product~
    }

    class StoreRepository {
        <<Concrete Repository>>
        -_db: DatabaseManager
        +create_supermarket(store, owner_user_id) Supermarket
        +list_by_owner(owner_user_id) list~Supermarket~
        +get_by_id(supermarket_id, owner_user_id) Supermarket
        +batch_update_shelves(supermarket_id, shelves) list~Shelf~
        +clone_supermarket(store, owner_user_id) Supermarket
        +add_fixture(supermarket_id, fixture) StoreFixture
        +add_product(ref) Product
    }

    class TemplateRepository {
        <<Concrete Repository>>
        -_db: DatabaseManager
        +list_by_owner(owner_user_id) list~ShelfTemplate~
        +create_template(template, owner_user_id) ShelfTemplate
        +delete_template(template_id, owner_user_id) void
    }

    class UserRepository {
        <<Concrete Repository>>
        -_db: DatabaseManager
        +get_by_username(username) User
        +get_by_id(user_id) User
        +create_user(user) User
        +upsert_seed_user(user) User
    }

    class DatabaseManager {
        -_db_path: str
        -_is_memory: bool
        +initialize() void
        +close() void
        +connection() AsyncIterator
        +transaction() AsyncIterator
    }

    class DemoSessionManagerProtocol {
        <<Protocol>>
        +run_read_op(session_id, operation) tuple
        +run_mutating_op(session_id, operation) tuple
    }

    class DemoSessionManager {
        -_max_sessions: int
        -_max_edits: int
        -_ttl_seconds: int
        -_sessions: dict~str, DemoSession~
        +create_session() DemoSession
        +get_session(session_id) DemoSession
        +cleanup_expired() int
        +run_read_op(session_id, operation) tuple
        +run_mutating_op(session_id, operation) tuple
    }

    class DemoSession {
        +str session_id
        +float expires_at
        +int remaining_edits
        +dict~str, Supermarket~ stores
        +dict~str, ShelfTemplate~ templates
        +asyncio.Lock lock
    }

    class StoreLockRegistry {
        -_locks: dict~str, asyncio.Lock~
        +for_owner(owner_user_id) asyncio.Lock
    }

    class TemplateService {
        -_template_repo: TemplateRepository
        -_demo_manager: DemoSessionManagerProtocol
        -_store_locks: StoreLockRegistryProtocol
        +list_templates(actor) ShelfTemplateListResponse
        +create_template(actor, payload) ShelfTemplateResponse
        +delete_template(actor, template_id) DeleteResponse
    }

    class AuthService {
        -_user_repo: UserRepository
        -_settings: Settings
        +login(username, password) TokenResponse
        +seed_manager(spec) User
    }

    class ActorContext {
        <<Parameter Object>>
        +bool is_demo
        +User user
        +str demo_session_id
    }

    StoreService "1" *-- "2" StoreBackendProtocol : routes via _backend_for()
    StoreBackendProtocol <|.. DemoStoreBackend : implements
    StoreBackendProtocol <|.. SqlStoreBackend : implements
    DemoStoreBackend "1" --> "1" DemoSessionManagerProtocol : delegates
    SqlStoreBackend "1" --> "1" StoreRepositoryProtocol : persists via
    SqlStoreBackend "1" --> "1" StoreLockRegistry : locks owner via
    DemoSessionManagerProtocol <|.. DemoSessionManager : implements
    StoreRepositoryProtocol <|.. StoreRepository : implements
    DemoSessionManager "1" *-- "0..*" DemoSession : manages
    StoreRepository "1" --> "1" DatabaseManager : executes SQL via
    TemplateRepository "1" --> "1" DatabaseManager : executes SQL via
    UserRepository "1" --> "1" DatabaseManager : executes SQL via
    TemplateService "1" --> "1" TemplateRepository : persists via
    TemplateService "1" --> "1" DemoSessionManagerProtocol : demo ops via
    AuthService "1" --> "1" UserRepository : queries via
    StoreService ..> ActorContext : dispatches by
```

#### 3. Katman: Frontend Kontrolcü Sınıfları (`frontend/js/`)

```mermaid
classDiagram
    class StoreMapCanvas {
        -_stage: Konva.Stage
        -_store: object
        -_isEditMode: bool
        -_snapToGrid: bool
        -_showDimensions: bool
        -_shelfGroups: Map
        -_fixtureGroups: Map
        +setTheme(themeMode) void
        +setStore(store) void
        +refreshStore(store) void
        +setEditMode(isEditMode) void
        +selectShelf(shelfNumber) void
        +selectShelves(shelfNumbers) void
        +selectFixture(fixtureId) void
        +exportFloorDataUrl(options) Promise~str~
        +resetZoom() void
        +zoomBy(factor) void
    }

    class ShelfMinimapController {
        -_boardEl: HTMLElement
        -_pinsEl: HTMLElement
        +render(shelf) void
        +computeBoardPosition(clientX, clientY, boardRect) object
    }

    class ProductSearchController {
        -_debounceTimer: int
        -_abortController: AbortController
        +clear() void
        +hideResults() void
        +isResultsVisible() bool
    }

    class ApiError {
        +int status
        +str code
        +str message
        +object details
    }

    Error <|-- ApiError : extends
```

### 6.2. Öne Çıkan Tasarım Desenleri

1. **Strategy Pattern (`StoreService` & `StoreBackendProtocol`):**
   * **Roller:** `StoreService` (**Context**), `StoreBackendProtocol` (**Strategy Interface**), `DemoStoreBackend` ve `SqlStoreBackend` (**Concrete Strategies**).
   * **Kullanım:** `StoreService._backend_for(actor)`, `ActorContext.is_demo` bayrağına göre tüm mağaza/raf/fixture/ürün işlemlerini çalışma anında RAM yöneticisine (`DemoStoreBackend`) veya kalıcı SQLite katmanına (`SqlStoreBackend`) yönlendirir; üst katmanlar veri kaynağından izole kalır.
2. **Repository Pattern + Dependency Inversion (`*Repository` & `*Protocol`):**
   * **Roller:** `StoreRepositoryProtocol` / `DemoSessionManagerProtocol` / `StoreLockRegistryProtocol` (**Port / Soyutlama**), `StoreRepository` / `TemplateRepository` / `UserRepository` (**Concrete Repositories**), `DatabaseManager` (**Veri Kaynağı Bağlantı Yöneticisi**).
   * **Kullanım:** Servis katmanı somut `aiosqlite` detayları yerine `store_backends.py` içindeki `Protocol` sözleşmelerine bağımlıdır. Repository sınıfları `.sql` sorgularını çalıştırıp veritabanı satırlarını doğrudan saf OOP domain nesnelerine dönüştürür.
3. **Parameter Object Pattern (`*Spec` & `*Target`):**
   * **Roller:** Domain katmanında `SupermarketSpec`, `ShelfSpec`, `StoreFixtureSpec`, `FixtureUpdateSpec`, `ProductSpec`, `ProductUpdateSpec`, `ShelfTemplateSpec`, `UserSpec`, `ShelfLayoutItemSpec`; servis katmanında `ActorContext`, `StoreTarget`, `ShelfTarget`, `ProductTarget`, `FixtureTarget`, `CloneStoreSpec`.
   * **Kullanım:** Çok parametreli kurucular ve metod imzaları yerine değişmez (`@dataclass(frozen=True)`) nesneler kullanılır; alan doğrulamaları kapsüllenir ve kısmi güncellemeler atomik olarak doğrulanır.

### 6.3. Gerçek Kod Sınırları ve Yapısal Notlar

* **Structural Subtyping (Örtük Kalıtım):** Python `typing.Protocol` kullanıldığı için `DemoStoreBackend`, `SqlStoreBackend`, `StoreRepository`, `DemoSessionManager` ve `StoreLockRegistry` sınıfları ilgili protokollerden sözdizimsel olarak kalıtım almaz; arayüz uyumu yapısal tiplendirme (`mypy --strict`) ile doğrulanır.
* **Asimetrik Servis Yapısı:** `StoreService` Strategy desenini kullanırken, `TemplateService` ayrı bir `TemplateBackendProtocol` tanımlamak yerine `if actor.is_demo:` dallanmasını doğrudan kendi metotları içinde uygular.
* **Sahiplik İlişkisinin Yeri:** `User` ile `Supermarket` / `ShelfTemplate` arasındaki `1 -> 0..*` sahiplik ilişkisi domain modellerinin içinde tutulmaz; yalnızca SQLite şemasındaki `owner_user_id` yabancı anahtarı ve repository sorguları üzerinden yönetilir.
* **Frontend Orkestratörü:** `frontend/js/ui.js` bir sınıf değildir; `StoreMapCanvas`, `ShelfMinimapController` ve `ProductSearchController` örneklerini yöneten modül seviyesinde bir koordinatördür.

---

## 7. Mimari Kurallar ve Kısıtlamalar (Invariants)

1. **Tek Worker Zorunluluğu (`--workers 1`):** `DemoSessionManager`, `InMemoryRateLimiter` ve `StoreLockRegistry` süreç içi bellekte yaşar. Birden fazla worker açılması demo oturumlarının kaybolmasına ve kilitlerin atlanmasına yol açar.
2. **Saf OOP İzolasyonu:** `backend/app/models/` altındaki sınıflar FastAPI, Pydantic veya `aiosqlite` bağımlılığı alamaz. Tarih hesaplamaları (`days_until_expiry`, `is_expired`) test izolasyonu için opsiyonel `reference_date` parametresiyle çalışır.
3. **Geometri, Çakışma ve Fixture Kuralları:**
   * Raflar ve fixture'lar mağaza sınırları içinde kalmalıdır (`x >= 0`, `y >= 0`, `right <= width`, `bottom <= height`); aksi halde `BoundaryError` (`400`) fırlatılır.
   * `ALLOW_SHELF_OVERLAP = False` nedeniyle iki raf kesişemez (`OverlapError` -> `409`).
   * `checkout`, `swing_door`, `sliding_door`, `fire_exit` gövdeleri katıdır ve raf çakışmasını `409` ile engeller. `fire_exit` kapı açılma alanı (`swing_clearance_rect`) da raf yerleştirmeyi engeller; `swing_door` açılma alanı engellemez, yumuşak uyarı (`warnings[]`) üretir; `storage_zone` içine raf konulabilir.
4. **Barkod ve Silme Kısıtları:** Barkodlar (8–14 haneli sayı) mağaza bazında `(supermarket_id, barcode)` olarak benzersizdir; farklı mağazalarda veya klonlanan mağazalarda aynı barkod izole şekilde bulunabilir. Ürün içeren raf (`ON DELETE RESTRICT`) `force=true` verilmeden silinemez (`409`).
5. **SKT Renk Ayrımı:** `SHELF_COLOR_PALETTE` yalnızca SKT uyarı renkleriyle çakışmayan tonları (`emerald`, `sky`, `teal`, `indigo`, `violet`, `slate`) içerir; sarı/kehribar/turuncu/kırmızı raf rengi olarak yasaktır. Haritada süresi dolmuş (kırmızı) ve yaklaşan (kehribar) kenarlıklar her raf renginin önüne geçer.
6. **Yetki ve Demo Kota Kuralı:** İstek başlığında `Authorization` varsa asla `X-Demo-Session` oturumuna düşülmez. Demo oturumlarında başarısız doğrulama, çakışma (`409`), sınır (`400`) veya geri alınan atomik batch işlemlerinde `remaining_edits` eksiltilmez; yalnız başarılı mutasyonlar `1` edit düşer.
7. **SQL & Migration Bütünlüğü:** Tüm DDL değişiklikleri numaralı `.sql` göçleriyle yapılır ve uygulanmış göçlerin checksum'ı değiştirilemez. Çalışma zamanında Python stringleri içine ham SQL yazılmaz; tüm sorgular `sql_loader.py` önbelleğinden okunur.
8. **Frontend Güvenlik ve Performans Kısıtları:** Kullanıcı verileri XSS'e karşı asla `innerHTML` ile yazılmaz (`textContent` kullanılır). Arka plan grid katmanı `listening: false` ile izole edilir; ürün noktaları yalnızca `LOD_PRODUCT_DOTS_SCALE` (`1.3`) yakınlaştırmasının üzerinde çizilir.