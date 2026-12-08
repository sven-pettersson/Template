# Template – minimal fullstack-mall

En liten utgångspunkt att bygga vidare på: ett React-frontend, ett FastAPI-backend med Swagger-dokumentation och en PostgreSQL-databas med stöd för vektorer (pgvector). Allt startas med Docker Compose.

## Snabbstart

Kräver Docker med Compose.

```bash
cp .env.example .env        # valfritt, standardvärden finns i docker-compose.yml
docker compose up --build   # bygger och startar alla tjänster
```

| Vad | URL |
|---|---|
| Frontend | http://localhost:3000 |
| Swagger UI | http://localhost:8000/docs (även http://localhost:3000/docs) |
| ReDoc | http://localhost:8000/redoc |
| Databas | `localhost:5432`, användare/lösenord/databas `app` |

```bash
docker compose down         # stoppar, databasen finns kvar
docker compose down -v      # stoppar och raderar databasvolymen
```

## Kom igång steg för steg

Kommandona är skrivna för bash (Git Bash på Windows, eller terminalen på macOS och Linux). Kör dem i projektroten.

### 1. Installera verktygen

| Verktyg | Behövs för | Kontrollera med |
|---|---|---|
| [Docker Desktop](https://www.docker.com/products/docker-desktop/) (på Windows med WSL 2) | Att köra stacken | `docker --version` och `docker compose version` |
| Git | Att hämta koden | `git --version` |
| Python 3.14 (valfritt) | Hjälpskriptet `stack.py` och att köra tester lokalt | `python --version` |
| Node 24 (valfritt) | Frontend med hot reload | `node --version` |

### 2. Hämta koden

```bash
git clone <repo-url> Template
cd Template
```

### 3. Starta Docker

Starta Docker Desktop och vänta tills den visar att motorn kör. Kontrollera sedan:

```bash
docker info > /dev/null && echo "Docker kör"
```

Får du `failed to connect to the docker API` är Docker Desktop inte igång.

### 4. Skapa `.env`

```bash
cp .env.example .env
```

Öppna `.env` och ändra åtminstone:

- `ADMIN_PASSWORD`: lösenordet för root-admin (`ADMIN_EMAIL`), som behövs om du slår på inloggning.
- `DB_PORT`, `BACKEND_PORT` och `FRONTEND_PORT`: bara om 5432, 8000 eller 3000 redan används på datorn.

Med Python installerat kan skriptet hitta lediga portar och skriva dem till `.env`:

```bash
python .claude/scripts/stack.py ports          # visar om portarna är lediga
python .claude/scripts/stack.py ports --write  # skriver förslag till .env
```

### 5. Bygg och starta

```bash
docker compose up --build -d
```

Första gången hämtas images och beroenden, vilket tar några minuter. Senare starter går snabbt.

### 6. Kontrollera att allt kör

```bash
docker compose ps                          # db ska vara "healthy", backend och frontend "Up"
curl http://localhost:8000/api/health      # ska svara {"status":"ok"}
```

Eller vänta automatiskt (upp till 2 minuter) och skriv ut adresserna:

```bash
python .claude/scripts/stack.py wait && python .claude/scripts/stack.py urls
```

### 7. Öppna appen

- Frontend: http://localhost:3000
- Swagger: http://localhost:8000/docs

Har du ändrat portarna i `.env` gäller dina portar i stället.

### 8. Ladda exempeldata (valfritt)

```bash
docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -q' < code/settings/seed.sql
```

Skriptet kan köras flera gånger utan att skapa dubbletter.

### 9. Slå på inloggning (valfritt)

1. Öppna fliken **Config** på http://localhost:3000.
2. Kryssa i **Login and sessions**, och **User management** om du vill att admins ska kunna hantera användare. Spara.
3. Logga in med `ADMIN_EMAIL` och `ADMIN_PASSWORD` från `.env`.

Se [Inloggning och användare](#inloggning-och-användare).

### 10. Kör testerna

```bash
python .claude/scripts/stack.py test       # i en container mot stackens databas, som i CI
```

Lokalt i stället: se [Tester](#tester).

### 11. Stoppa

```bash
docker compose down        # databasen finns kvar till nästa start
docker compose down -v     # raderar också databasen
```

### Om något går fel

| Problem | Åtgärd |
|---|---|
| `port is already allocated` | Byt port i `.env` (steg 4) och kör `docker compose up -d` igen |
| `backend` startar om hela tiden | `docker compose logs backend` visar felet, oftast att databasen inte nås |
| Frontend visar `Backend: unreachable` | Kontrollera `curl http://localhost:8000/api/health` och `docker compose logs frontend` |
| Bygget avbryts med `TLS handshake timeout` eller `failed to fetch` | Nätverksfel mot Docker Hub. Försök igen, eller hämta images en i taget med `docker pull` (`pgvector/pgvector:pg17`, `python:3.14-slim`, `node:24-alpine`, `nginx:alpine`) |
| Du har ändrat `EMBEDDING_DIM` eller databaslösenordet | Databasen måste skapas om: `docker compose down -v` och sedan `docker compose up --build -d` |
| `CERTIFICATE_VERIFY_FAILED` i containrarna (pip i `/stack-test`, "Could not reach ..." vid externa AI-anrop) | Ett antivirus eller en företagsproxy läser av TLS-trafiken med ett eget rotcertifikat som Windows litar på men inte containrarna. Exportera rotcertifikatet i PEM-format till `certs/<namn>.crt` och kör `python .claude/scripts/stack.py certs`. Det bygger `certs/ca-bundle.pem` och skriver `docker-compose.override.yml`, så att backend och `/stack-test` litar på certifikatet. Starta sedan om backend med `docker compose up -d backend`. Båda filerna är gitignorerade och gäller bara lokalt. Deployen läser aldrig override-filen |
| Du vet inte vad som är fel | `python .claude/scripts/stack.py diagnose` samlar status, portar, hälsokontroller och loggar |

### Staging och produktion

Deploy till en extern server, till exempel Hetzner, GCP eller AWS, görs med GitHub Actions och `deploy/`. Hela flödet, från att skapa servern till rollback, beskrivs i **[deploy/README.md](deploy/README.md)**.

Kortfattat:
- en merge till `staging` deployar staging
- en tagg `vX.Y.Z` deployar produktion
- *Run workflow*, eller `/deploy`, deployar manuellt eller gör en rollback

### Med Claude Code

Steg 4–7 och 10 görs med skills: `/stack up` startar och väntar, `/seed` laddar exempeldata, `/stack-test` kör testerna och `/diagnose` felsöker. Se [Claude Code-skills för stacken](#claude-code-skills-för-stacken).

## Använda mallen för ett nytt projekt

Så här startar du ett eget projekt från mallen. I exemplen heter projektet `my-app`, och visningsnamnet är `My App`. Med Claude Code gör `/new-project my-app` steg 1–5 automatiskt.

### 1. Kopiera utan git-historik

Kör från mallens rot:

```bash
mkdir ../my-app
git archive --format=tar main | tar -x -C ../my-app
cd ../my-app
```

`git archive` tar bara med spårade filer. `.git`, `.env`, `node_modules/` och `backups/` blir alltså kvar i mallen. Byt `main` mot `test` om du vill ha det senaste som inte är släppt.

### 2. Städa bort mallens historik

```bash
find ai/journal ai/reviews ai/prompts -type f ! -name .gitkeep -delete
: > ai/diagrams/diagrams.md
```

### 3. Byt namn

| Fil | Ändra | Till |
|---|---|---|
| `docker-compose.yml` | `name: template` | `name: my-app`. Styr namnen på containrar, nätverk och volymer, så att projektet inte krockar med mallen |
| `readme.md`, `AGENTS.md` | första rubriken | `# My App` och en egen beskrivning |
| `code/backend/app/main.py` | `title="Template API"` | `title="My App API"` |
| `code/frontend/package.json`, `package-lock.json` (två ställen) | `"name": "template-frontend"` | `"name": "my-app-frontend"` |
| `code/frontend/index.html`, `src/App.jsx` | `Template` i `<title>` och `<h1>` | `My App` |

Leta efter det som blivit kvar:

```bash
grep -rn -i template . --exclude-dir=node_modules --exclude-dir=.claude --exclude-dir=.git | grep -v '^./readme.md'
```

När allt är bytt ger kommandot inga träffar. `readme.md` är undantagen, eftersom den nämner mallen i det här avsnittet och i `git clone`-exemplet. Skriv om eller ta bort de delarna när du gör readme till ditt projekts egen.

### 4. `.env` och portar

```bash
cp .env.example .env                           # byt sedan ADMIN_PASSWORD
python .claude/scripts/stack.py ports --write  # väljer lediga portar om mallen redan kör
```

### 5. Git och grenar

```bash
git init -b main
git add -A
git commit -m "Initial commit from Template"
git branch test
git branch staging
gh repo create my-app --private --source . --push   # valfritt: repo på GitHub
git push -u origin test staging
```

Sedan arbetar du enligt [Arbetsflöde med git](#arbetsflöde-med-git), där all ny kod går via `feature/<namn>` → `test` → `staging` → `main`.

### 6. Starta och bygg vidare

- Starta stacken med steg 5–7 i [Kom igång steg för steg](#kom-igång-steg-för-steg).
- Lägg till egna tabeller och endpoints enligt [Bygga vidare](#bygga-vidare), eller med `/new-resource <namn>`.
- `items` är ett exempel. Behåll den som mönster eller ta bort den när du har egna resurser.

### Vad följer med?

| Del | Följer med i kopian? |
|---|---|
| Koden, Docker-filerna, testerna, `deploy/` och workflows (`.github/workflows/`) | Ja |
| Projektets skills i `.claude/skills/` (`/stack`, `/db`, `/seed` med flera) och `stack.py` | Ja |
| `/new-project`, `/branch`, `/pr`, `/promote`, `/journal`, `/check-result` och hookarna `branch_guard`, `commit_gate` och journalen | Nej. De ligger globalt i `~/.claude/` på datorn där mallen skapades. Utan dem gäller de manuella kommandona i [Arbetsflöde med git](#arbetsflöde-med-git) |

## Containrarna

| Tjänst | Image / bygge | Port (värd → container) | Ansvar |
|---|---|---|---|
| `frontend` | `code/frontend/Dockerfile` (Node 24 → nginx) | 3000 → 80 | Serverar React-appen och vidarebefordrar `/api` och `/docs` till backend |
| `backend` | `code/backend/Dockerfile` (Python 3.14) | 8000 → 8000 | REST-API med FastAPI och Uvicorn |
| `db` | `pgvector/pgvector:pg17` | 5432 → 5432 | PostgreSQL 17 med tillägget `vector` |

Tjänsterna når varandra via sina namn på Compose-nätverket (t.ex. `db:5432` och `backend:8000`). `backend` startar först när databasens healthcheck (`pg_isready`) är grön.

### frontend

- Koden ligger i `code/frontend/`: `src/App.jsx` är startsidan, `src/components/` har en komponent per resurs (t.ex. `Items.jsx`), `src/api.js` har fetch-hjälpare och `src/main.jsx` monterar appen.
- Dockerfilen bygger i två steg. Först kör `node:24-alpine` `npm ci` och `npm run build` (Vite). Sedan kopieras det statiska resultatet i `dist/` till `nginx:alpine`.
- `nginx.conf` skickar `/api/`, `/docs`, `/redoc` och `/openapi.json` vidare till `backend:8000`. Övriga sökvägar faller tillbaka på `index.html`, så att klientroutning fungerar.
- Startsidan visar backend-status, listar items och har ett formulär för att lägga till nya.
- **Lokal utveckling med hot reload:** kör `npm install` och `npm run dev` i `code/frontend/`. Vite proxar `/api` till `localhost:8000`, så backend och db kan köras i Docker under tiden (`docker compose up db backend`).

### backend

- Koden ligger i `code/backend/app/`:
  - `main.py`: appen, `/api/health` och registrering av routers
  - `routers/items.py`: endpoints för items (en fil per resurs)
  - `routers/auth.py`, `routers/users.py`, `routers/config.py`: inloggning, användarhantering och växlar (se "Inloggning och användare")
  - `settings.py`, `features.py`, `security.py`, `auth.py`: inställningar från env, växlar, lösenordshashning och Bearer-skydd
  - `db.py`: anslutning, session och uppstart av schemat
  - `models.py`: SQLAlchemy-modeller
  - `schemas.py`: Pydantic-modeller, som också syns i Swagger
- Swagger UI finns på `/docs` och ReDoc på `/redoc`. Båda genereras automatiskt från endpoints och scheman.
- Vid start körs `CREATE EXTENSION IF NOT EXISTS vector` och tabeller skapas med `Base.metadata.create_all`. Någon migrering finns inte än (se "Bygga vidare").
- Endpoints:

  | Metod | Sökväg | Beskrivning |
  |---|---|---|
  | GET | `/api/health` | Hälsokontroll, `{"status": "ok"}` |
  | GET | `/api/items` | Lista alla items |
  | POST | `/api/items` | Skapa ett item (`name`, valfri `description` och `embedding`) |
  | POST | `/api/items/search` | De närmaste items till en vektor, sorterade på cosinusavstånd |
  | GET | `/api/config` | Miljö och växlar (alltid öppen) |
  | PUT | `/api/config` | Slå på eller av växlarna. Bara när `APP_ENV` är `local` eller `test`, annars 404 |
  | POST | `/api/auth/login` | Logga in med `email` och `password` och få en token |
  | POST | `/api/auth/logout` | Avsluta sessionen |
  | GET | `/api/auth/me` | Den inloggade användaren |
  | GET, POST | `/api/users` | Lista och skapa användare (admin) |
  | POST | `/api/documents` | Ladda upp en PDF, `.txt` eller `.md` (`file`) och spara den som dokument med sektioner, chunkar och embeddings. 409 om samma fil redan finns |
  | POST | `/api/documents/search` | Sökning (`query`, `limit`, `document_ids`, `mode`: `hybrid` som standard, `vector` eller `text`) med pgvector och fulltext. Ger chunkar med dokument, sida och score |
  | POST | `/api/documents/ask` | Svar på en fråga utifrån dokumenten (RAG), med numrerade källor (`question`, `limit`, `document_ids`, `search_mode`, `target`, `model`) |
  | POST | `/api/documents/{id}/index` | Chunka och embedda ett dokument igen. `?chunking=rulebook` låter en AI-modell dela texten i regler och ämnen (kostar en liten summa) |
  | GET | `/api/documents` | Lista dokument (utan text) med antal sektioner, chunkar och embeddings |
  | GET, DELETE | `/api/documents/{id}` | Ett dokument med sektioner, respektive radera det |
  | POST | `/api/pdf/extract` | Ladda upp en PDF (`file`) och få texten per sida. Inget sparas. 413 om filen är större än `PDF_MAX_MB`, 415 om den inte är en PDF, 422 om den är krypterad eller trasig |
  | GET | `/api/ai/targets` | Konfigurerade AI-targets (utan nycklar). Se [docs/ai.md](docs/ai.md) |
  | POST | `/api/ai/chat` | Anropa AI med valfritt `target`, `model` och `gpu` per anrop |
  | DELETE | `/api/users/{id}` | Ta bort en användare (admin). Root-admin och den egna användaren kan inte tas bort |

  Items- och PDF-endpoints kräver `Authorization: Bearer <token>` när inloggning är påslagen.

  Exempel: `curl -F file=@dokument.pdf http://localhost:8000/api/documents`, eller `.../api/pdf/extract` för att bara se texten utan att spara.

- Beroenden finns i `requirements.txt`. Testberoenden finns i `requirements-dev.txt`.

### db

- Imagen är vanlig PostgreSQL 17 med tillägget pgvector förinstallerat.
- Datan sparas i volymen `pgdata` och finns kvar mellan omstarter.
- Tabellen `items` har kolumnen `embedding vector(EMBEDDING_DIM)`. Den får vara tom.
  - Längden sätts med `EMBEDDING_DIM` (standard 3, så att det är enkelt att testa i Swagger).
  - En embedding-modell ger oftast 384–1536 värden.
  - Byter du längd på en befintlig databas måste tabellen skapas om, till exempel med `docker compose down -v`.
- Vektorer med fel längd och nollvektorer avvisas med 422. Cosinusavstånd är inte definierat för en nollvektor.
- Exempel i Swagger: skapa items med `"embedding": [1, 0.1, 0]` och `[0, 1, 0]`. Sök sedan med `{"embedding": [1, 0, 0]}`.

## Dokument

Uppladdade filer sparas generiskt, alltså inte knutet till PDF, så att samma struktur fungerar för fler källtyper och för nästa steg med chunkning och embeddings.

| Tabell | Innehåll |
|---|---|
| `documents` | Ett rad per källa: `source_type` (`pdf`, `text` eller `markdown`), `title`, `filename`, `mime_type`, `size_bytes`, `sha256` (unik, så att samma fil inte sparas två gånger), `metadata` (JSONB, till exempel `page_count` och `author`), `created_by` och `created_at` |
| `document_sections` | Källans naturliga delar i ordning: `position`, `kind` (`page` för PDF, `body` för text), `label` (till exempel "Page 3"), `text`, `metadata` (JSONB, till exempel `{"page": 3}`) och `char_count` |
| `document_chunks` | Sektionerna delade i bitar om högst `CHUNK_SIZE` tecken: `section_id`, `position`, `text`, `char_start` och `char_end`, sektionens `metadata`, `embedding vector(DOCUMENT_EMBEDDING_DIM)` med HNSW-index, och `embedding_model` |

- **Ny filtyp:** lägg till en detektor och en extraktor i `EXTRACTORS` i `code/backend/app/extractors.py`. Databasen och API:t ändras inte.
- **Chunkning och embeddings:** sker automatiskt vid uppladdning (`chunking.py`, `indexing.py`) via `AI_EMBED_TARGET`, som standard Ollama `nomic-embed-text`. Varje chunk embeddas med prefix och sammanhang (dokument och sida). Sökningen görs i databasen, hybrid med pgvector (cosinusavstånd) och fulltext. Se [docs/ai.md](docs/ai.md#embeddings-och-dokumentsökning).
- **AI-chunkning:** knappen **AI index** eller `?chunking=rulebook` låter en extern modell (`AI_CHUNK_MODEL`, till exempel `gpt-4.1-mini`) dela texten i regler och ämnen med rubrik och sammanfattning. Texten skrivs aldrig om (`ai_chunking.py`).
- **Mätning:** `code/libs/rag_eval.py` mäter sökningens träffsäkerhet och de lokala svaren mot en frågebank. Se [docs/ai.md](docs/ai.md#mäta-sökkvaliteten).
- **RAG-svar:** `POST /api/documents/ask` hämtar de bästa träffarna och låter chattmodellen svara med hänvisningar som [1], [2] till dokument och sida (`answering.py`).
- Frontend har fliken **Documents** för att ladda upp, söka, ställa frågor (**Ask**), indexera, visa och ta bort dokument.

## AI

Backend kan anropa både externa AI-tjänster (Claude, OpenAI-kompatibla tjänster) och lokala modeller (Ollama, AnythingLLM) genom ett gemensamt gränssnitt.

- Leverantör, modell och GPU-användning ställs in med `AI_*` i `.env`. Att byta leverantör kräver ingen kodändring.
- Varje anrop kan välja `target` (till exempel `external` eller `local`), `model` och `gpu`.
- `POST /api/ai/chat` och `GET /api/ai/targets`, och fliken **AI** i frontend.
- `embed()` används för dokumentsökning och RAG-svar (`POST /api/documents/ask`).

Allt om inställningar, exempel per leverantör, styrning per anrop och grafikkort finns i **[docs/ai.md](docs/ai.md)**.

## Miljövariabler

Läses från `.env` i roten (se `.env.example`). Alla har standardvärden.

| Variabel | Standard | Används till |
|---|---|---|
| `POSTGRES_USER` | `app` | Databasanvändare |
| `POSTGRES_PASSWORD` | `app` | Databaslösenord. Byt utanför lokal utveckling |
| `POSTGRES_DB` | `app` | Databasnamn |
| `EMBEDDING_DIM` | `3` | Längd på vektorn i `items.embedding` |
| `DOCUMENT_EMBEDDING_DIM` | `768` | Längd på vektorn i `document_chunks.embedding`. Måste stämma med embedding-modellen |
| `CHUNK_SIZE`, `CHUNK_OVERLAP` | `1000`, `150` | Tecken per chunk och överlapp mellan chunkar |
| `AI_CHUNK_TARGET`, `AI_CHUNK_MODEL` | `external`, tom | Target och modell för AI-chunkning (tom modell = targetets standard) |
| `DB_PORT` | `5432` | Port på värden för databasen |
| `BACKEND_PORT` | `8000` | Port på värden för backend |
| `FRONTEND_PORT` | `3000` | Port på värden för frontend |
| `APP_ENV` | `local` | `local`, `test`, `staging` eller `production`. Config-sidan finns bara i `local` och `test` |
| `AUTH_ENABLED` | `false` | Inloggning och sessioner. I `local`/`test` kan config-sidan ändra den |
| `USER_MANAGEMENT_ENABLED` | `false` | Användarhantering. Kräver inloggning |
| `SESSION_TTL_MINUTES` | `60` | Hur länge en token gäller |
| `ADMIN_EMAIL` | `admin@example.com` | Root-admin, skapas eller uppdateras när backend startar |
| `PDF_MAX_MB` | `10` | Största PDF som `/api/pdf/extract` tar emot. nginx släpper igenom högst 20 MB |
| `ADMIN_PASSWORD` | tomt | Root-admins lösenord. Tomt betyder att ingen root-admin skapas |

Backend läser `DATABASE_URL`, som Compose bygger ihop från variablerna ovan.

## Inloggning och användare

Två valbara funktioner, båda avslagna från början:

- **Inloggning och sessioner:** e-post och lösenord. `POST /api/auth/login` ger en slumpad token som gäller i `SESSION_TTL_MINUTES` minuter. Den skickas som `Authorization: Bearer <token>`. I databasen sparas bara en sha256-hash av token, och lösenord hashas med scrypt.
- **Användarhantering:** admins skapar och tar bort användare på fliken Users. Kräver att inloggning är på.

**Slå på och av:**
- I `local` och `test` finns fliken **Config** i frontend (`PUT /api/config`). Valet sparas i tabellen `app_settings` och går före `.env`.
- I `staging` och `production` finns ingen config-sida. Där gäller bara `AUTH_ENABLED` och `USER_MANAGEMENT_ENABLED`.

**Staging och produktion:** utgå från `.env.production.example`. Den har `APP_ENV=production`, påslagen inloggning och kortare TTL, och platshållare för lösenorden. För staging byter du till `APP_ENV=staging`.

**Root-admin:** sätt `ADMIN_EMAIL` och `ADMIN_PASSWORD` i `.env`. Kontot skapas när backend startar, och lösenordet uppdateras om du ändrar det i `.env`. Root-admin kan inte tas bort.

```bash
TOKEN=$(curl -s -X POST localhost:8000/api/auth/login -H "Content-Type: application/json"   -d '{"email":"admin@example.com","password":"change-me"}' | python -c "import json,sys; print(json.load(sys.stdin)['access_token'])")
curl -H "Authorization: Bearer $TOKEN" localhost:8000/api/items
```

I Swagger loggar du in med `/api/auth/login`, klickar på **Authorize** och klistrar in token.

## Projektstruktur

```
.
├── docker-compose.yml
├── .env.example
├── pyproject.toml            # pytest-konfiguration
├── .claude/                  # Projektets Claude Code-skills och stack.py
├── docs/                     # ai.md: AI-koppling, inställningar och GPU
├── deploy/                   # Produktionscompose, Caddy, deploy- och serverskript (se deploy/README.md)
├── code/
│   ├── backend/              # FastAPI (Dockerfile, requirements*.txt, app/ med routers/)
│   ├── frontend/             # React + Vite + nginx (Dockerfile, nginx.conf, src/ med components/)
│   ├── libs/  settings/      # Delade hjälpbibliotek, inställningar och seed.sql
│   └── tests/                # pytest-tester
├── ai/                       # Journal, granskningar, prompter och diagram
└── .github/workflows/        # ci.yml: pytest med pgvector-databas, deploy.yml: bygg och deploya
```

## Tester

```bash
pip install -r code/backend/requirements-dev.txt
docker compose up -d db
pytest
```

- Databastesterna använder `DATABASE_URL` (standard `postgresql+psycopg://app:app@localhost:5432/app`).
- Varje test körs i en transaktion som rullas tillbaka, så ingen data blir kvar.
- Går databasen inte att nå hoppas databastesterna över. Övriga tester körs ändå.
- I CI startas en pgvector-databas som service-container, så där körs alla tester.

## Bygga vidare

- **Ny resurs:**
  1. Lägg till en modell i `models.py` och scheman i `schemas.py`.
  2. Lägg till en router i `app/routers/` och registrera den i `main.py`. Eller kör `/new-resource <namn>`.
  3. Skriv tester i `code/tests/`.
- **Riktiga embeddings:** sätt `EMBEDDING_DIM` till modellens längd och räkna fram vektorerna i backend innan de sparas.
- **Snabbare vektorsökning:** lägg till ett HNSW-index när datamängden växer, till exempel `CREATE INDEX ON items USING hnsw (embedding vector_cosine_ops)`.
- **Migreringar:** byt `create_all` mot Alembic när schemat börjar ändras i en databas som redan används.
- **Fler tjänster:** lägg till dem i `docker-compose.yml`, till exempel en worker eller Redis. De når varandra via tjänstnamnet.
- **Produktion:** byt lösenord, ta bort portmappningen för `db` och lägg till CORS eller autentisering efter behov.

## Claude Code-skills för stacken

Projektets egna skills ligger i `.claude/skills/` och följer med när mallen kopieras. De använder hjälpskriptet `.claude/scripts/stack.py`, som bara behöver standardbiblioteket.

| Skill | Gör |
|---|---|
| `/stack up\|down\|status` | Startar stacken med portkoll (föreslår lediga portar i `.env`), väntar tills db är healthy och API:t svarar och visar URL:erna. `down` raderar aldrig data |
| `/stack-test` | Kör pytest i en Python-container mot riktiga databasen (som CI) och bygger frontend |
| `/diagnose` | Samlar status, healthchecks, portar och loggar och föreslår en åtgärd. Ändrar ingenting |
| `/db` | SQL via psql. Läsläge som standard, `/db --write` först efter godkännande. Underkommandon `schema`, `sample <tabell>` och `explain <sql>`, eller en fråga på svenska |
| `/seed` | Laddar exempeldata med vektorer från `code/settings/seed.sql`. Kan köras flera gånger |
| `/db-snapshot save\|restore\|list` | `pg_dump`/`pg_restore` till `backups/` (gitignorerad) |
| `/db-reset` | Raderar databasvolymen, startar om och seedar. Frågar först |
| `/new-resource <namn>` | Ny tabell med API-router, tester och React-komponent enligt mönstret för `items` |
| `/deploy staging\|production [tagg]` | Startar Deploy-workflowen i GitHub Actions och följer den. Produktion kräver ett uttryckligt ja |

Globalt i `~/.claude/` (inte i repot) finns också:
- **`/new-project <namn>`:** skapar ett nytt projekt från mallen, med nytt namn, lediga portar och git med `main`, `test` och `staging`. Se [Använda mallen för ett nytt projekt](#använda-mallen-för-ett-nytt-projekt) för samma steg för hand.
- **Hooken `docker_guard`:**
  - ber om bekräftelse för `down -v`, `volume rm/prune`, `system prune`, `DROP`/`TRUNCATE`, `dropdb` och `pg_restore --clean`
  - stoppar `docker stop/rm/kill` på containrar som hör till andra compose-projekt

## Arbetsflöde med git

`feature/<namn>` → `test` → `staging` → `main` (merge till `main` = release, tagg `vX.Y.Z`)

| Steg | Med Claude Code | Manuellt / andra verktyg (t.ex. Copilot) |
|---|---|---|
| Skapa gren | `/branch <namn>` | `git fetch && git switch -c feature/<namn> --no-track origin/test` |
| Granska före commit | `/check-result` → `ai/reviews/` | Skriv en `ai/reviews/check-result-*.md` för hand |
| Journal | journal-hooken + `/journal` → `ai/journal/` | Skriv sammanfattningen för hand |
| PR mot test | `/pr` | `git push -u origin feature/<namn>` och sedan `gh pr create --base test` |
| Befordra | `/promote staging` / `/promote main` | `gh pr create --base staging --head test` / `gh pr create --base main --head staging` |

### Vad som skyddar flödet

- **Bara Claude Code:** hooks `branch_guard` (ingen commit/push på `main`, `staging` eller `test`) och `commit_gate` (kräver aktuell granskning). Skills och hooks ligger globalt i `~/.claude/` och finns inte i repot.
- **Alla verktyg:** CI (`.github/workflows/ci.yml`) kör pytest på PR:er och kräver en `ai/reviews/check-result-*.md` när `code/` ändras i PR:er mot `test`.
