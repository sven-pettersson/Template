# Template

## Om projektet
En minimal fullstack-mall att bygga vidare på: React-frontend, FastAPI-backend med Swagger och PostgreSQL med pgvector, allt i Docker Compose. Se `readme.md` för beskrivning av containrarna.

## Teknik
- Backend: Python 3.14, FastAPI, SQLAlchemy, psycopg, pgvector, pypdf och python-multipart för PDF-uppladdning, anthropic och httpx2 för AI-anrop (`code/backend/requirements.txt`)
- Frontend: React 19 + Vite, serveras av nginx (`code/frontend/package.json`)
- Databas: PostgreSQL 17 med pgvector (`pgvector/pgvector:pg17`)
- Tester: pytest (konfiguration i `pyproject.toml`, testberoenden i `code/backend/requirements-dev.txt`)

## Struktur
- `docker-compose.yml`, `.env.example` – tjänsterna `db`, `backend`, `frontend` och deras inställningar
- `code/backend/` – FastAPI-appen (`app/`), Dockerfile och requirements. Inloggning: `settings.py` (env), `features.py` (växlar), `security.py` (hashning, tokens), `auth.py` (Bearer-dependencies)
- AI: anropa alltid via `get_ai_router()` i `app/ai/` (target, modell och GPU per anrop), aldrig direkt mot en SDK eller ett HTTP-API. Leverantörer ställs in med `AI_*` i `.env`. Nya providertyper registreras i `app/ai/registry.py`. Se `docs/ai.md`. Tester får aldrig göra riktiga AI-anrop.
- Textrensning: använd `normalize_text` (flerradig text) och `normalize_line` (titlar, etiketter) i `app/textclean.py` för all text från externa källor. Skriv ingen egen rensning.
- Dokument: `extractors.py` gör om en fil till dokument och sektioner (`documents`, `document_sections`). En ny filtyp läggs till i `EXTRACTORS` där, och lagringen är generisk.
- Chunkning och embeddings: dela text med `chunk_text`/`chunk_sections` i `chunking.py` och indexera med `index_document` i `indexing.py` (skriver `document_chunks`). Det som embeddas byggs med `document_text`/`query_text` i `embedtext.py` (prefix och sammanhang). AI-chunkning (`chunking=rulebook`) finns i `ai_chunking.py`. Sökning görs i SQL (pgvector `cosine_distance` och fulltext, hybrid med RRF), inte i Python, via `search_chunks` i `retrieval.py`. RAG-svar byggs med `answer_question` i `answering.py`. Testerna använder `FakeEmbedRouter` (embed och chat) i `code/tests/embedding_fakes.py`. Sökkvalitet mäts med `code/libs/rag_eval.py` (riktiga modeller, ingen pytest).
- `code/frontend/` – React-appen (`src/`), Dockerfile och `nginx.conf`
- `code/tests/` – tester (pytest hittar modulerna i `libs/`, `settings/` och `backend/` via `pyproject.toml`)
- `.claude/` – projektets Claude Code-skills och `scripts/stack.py`
- `deploy/` – deploy till extern server: `docker-compose.prod.yml`, `Caddyfile`, `deploy.sh`, `server-setup.sh` (se `deploy/README.md`). Workflow: `.github/workflows/deploy.yml`
- `code/libs/` – egna hjälpbibliotek som delas mellan moduler
- `code/settings/` – programinställningar och data (t.ex. `seed.sql`)
- `ai/` – AI-material: `journal/`, `reviews/`, `prompts/`, `diagrams/` (se `ai/README.md`)
- Lägg ny kod och nya tester i rätt katalog ovan, aldrig i projektroten.

## Regler
- Svara mig på svenska. Kod och variabelnamn på engelska.
- Gör små ändringar. Fråga innan du lägger till nya beroenden.
- Skriv eller uppdatera tester för all ny logik.
- Kör testerna innan du säger att du är klar.
- Committa bara när jag ber om det.

## Dokumentation
- Journalen skrivs automatiskt i `ai/journal/` (ny fil efter 20 minuters inaktivitet).
- Innan commit: kör `/journal` för att lägga till en engelsk sammanfattning (AI-verktyg, promptar, ändringar, antaganden).
- Äldre promptloggar finns kvar i `ai/prompts/` som historik.
- Diagram över projektet skapas med `/mermaid` i `ai/diagrams/` (`/mermaid readme` uppdaterar även readme.md).

## Före commit
- Kör `/check-result` och åtgärda ❌-raderna i `ai/reviews/` innan commit. Claudes commit stoppas om granskningen saknas eller är inaktuell.
- `ai/` committas tillsammans med ändringen.

## Brancher och PR
- Flöde: `feature/<namn>` → `test` → `staging` → `main` (merge till main = release, taggas `vX.Y.Z`).
- Committa eller pusha aldrig direkt på `main`, `staging` eller `test` (hooken branch_guard stoppar det).
- `/branch <namn>` skapar en arbetsgren från `test`.
- `/pr` skapar en PR mot `test` med journal och granskning i PR-texten. Den mergar aldrig.
- `/promote staging|main` skapar en befordrings-PR och föreslår en release-tagg för main.
- CI (`.github/workflows/ci.yml`) kör pytest på PR:er och kräver en `ai/reviews/check-result-*.md` när `code/` ändras i PR:er mot `test`.

## Skills för stacken
- Projektets skills finns i `.claude/skills/`: `/stack`, `/stack-test`, `/diagnose`, `/db`, `/seed`, `/db-snapshot`, `/db-reset`, `/new-resource` och `/deploy`. Hjälpskriptet är `.claude/scripts/stack.py`. Se tabellen i readme.md.
- Använd `/db` i läsläge för att titta i databasen. Skriv bara med `/db --write` efter mitt godkännande.
- Nya resurser följer mönstret för `items`: modell, scheman, `app/routers/<namn>.py`, tester och `src/components/<Namn>.jsx`. Inkludera routern med `dependencies=[Depends(require_login)]` så att den skyddas när inloggning är på.
- Testfixturerna finns i `code/tests/api_fixtures.py` (laddas av `conftest.py` när backendberoendena finns).
- Deploya aldrig till production utan mitt uttryckliga godkännande. Kör aldrig ssh/scp mot servrarna, utan deploya via `/deploy` (GitHub Actions).
- Stoppa eller ta aldrig bort containrar från andra compose-projekt. Hooken docker_guard stoppar det.

## Kommandon
- Starta allt: `docker compose up --build` (frontend http://localhost:3000, Swagger http://localhost:8000/docs)
- Stoppa: `docker compose down` (lägg till `-v` för att radera databasen)
- Portar upptagna: sätt `DB_PORT`, `BACKEND_PORT` och `FRONTEND_PORT` i `.env`
- Frontend med hot reload: `cd code/frontend && npm install && npm run dev`
- Kör tester: `pip install -r code/backend/requirements-dev.txt`, `docker compose up -d db`, `pytest` (databastester hoppas över utan databas)
