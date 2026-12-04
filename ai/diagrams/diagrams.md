# Diagram – Template

_Genererad 2026-12-03 18:10 med /mermaid (gren `feature/add-ai`, inklusive ocommittade ändringar)._

## Innehåll
- [Katalogstruktur](#katalogstruktur)
- [Modulberoenden](#modulberoenden)
- [Klasser och funktioner](#klasser-och-funktioner)
- [AI-paketet](#ai-paketet)
- [Datamodell](#datamodell)
- [Dataflöde](#dataflöde)
- [Dataflöde för AI-anrop](#dataflöde-för-ai-anrop)
- [Tester](#tester)
- [Arbetsflöde](#arbetsflöde)
- [Brancher](#brancher)

## Katalogstruktur
Projektets viktigaste mappar och filer. Testfiler och AI-loggar är sammanfattade per mapp.

```mermaid
flowchart TD
    root["Template/"]
    root --> compose["docker-compose.yml, docker-compose.gpu.yml, .env.example, .env.production.example"]
    root --> agents["AGENTS.md, readme.md, pyproject.toml"]
    root --> claude[".claude/ (skills, scripts/stack.py)"]
    root --> github[".github/workflows/ (ci.yml, deploy.yml)"]
    root --> deploy["deploy/ (docker-compose.prod.yml, Caddyfile, deploy.sh, server-setup.sh)"]
    root --> ai["ai/ (journal, reviews, prompts, diagrams)"]
    root --> docs["docs/ (ai.md)"]
    root --> code["code/"]
    code --> backend["backend/ (Dockerfile, requirements*.txt)"]
    backend --> app["app/"]
    app --> core["main.py, db.py, models.py, schemas.py, settings.py"]
    app --> authmods["auth.py, security.py, features.py"]
    app --> docmods["pdf.py, extractors.py, textclean.py, uploads.py"]
    app --> aipkg["ai/ (router, registry, base, types, anthropic, openai_compatible, ollama, http)"]
    app --> routers["routers/ (ai, auth, config, documents, items, pdf, users)"]
    code --> frontend["frontend/ (Dockerfile, nginx.conf, vite.config.js)"]
    frontend --> src["src/ (App.jsx, api.js, main.jsx)"]
    src --> components["components/ (Items, Documents, Ai, Users, Login, Config)"]
    code --> settingsdir["settings/ (seed.sql)"]
    code --> libs["libs/"]
    code --> tests["tests/ (conftest, api_fixtures, pdf_samples, 17 test_*.py)"]
```

## Modulberoenden
Interna importer i backend (`code/backend/app`). AI-paketet visas som en nod, och detaljerna finns i [AI-paketet](#ai-paketet). Externa bibliotek visas grå, och bara de viktigaste är med.

```mermaid
flowchart LR
    main["main.py"]
    r_ai["routers/ai.py"]
    ai_pkg["ai/ (get_ai_router)"]
    r_auth["routers/auth.py"]
    r_config["routers/config.py"]
    r_documents["routers/documents.py"]
    r_items["routers/items.py"]
    r_pdf["routers/pdf.py"]
    r_users["routers/users.py"]
    auth["auth.py"]
    features["features.py"]
    security["security.py"]
    settings["settings.py"]
    extractors["extractors.py"]
    pdf["pdf.py"]
    textclean["textclean.py"]
    uploads["uploads.py"]
    schemas["schemas.py"]
    models["models.py"]
    db["db.py"]
    x_fastapi(["fastapi"])
    x_sqlalchemy(["sqlalchemy + pgvector"])
    x_pypdf(["pypdf"])
    x_ai(["anthropic + httpx2"])

    main --> r_ai & r_auth & r_config & r_documents & r_items & r_pdf & r_users
    main --> auth & db
    r_ai --> ai_pkg & schemas
    ai_pkg --> settings
    r_auth --> auth & db & models & schemas
    r_config --> db & features & schemas & settings
    r_documents --> auth & db & extractors & models & pdf & schemas & uploads
    r_items --> db & models & schemas
    r_pdf --> pdf & schemas & uploads
    r_users --> auth & db & models & schemas & security
    auth --> db & features & models & security & settings
    features --> models & settings
    extractors --> pdf & textclean
    pdf --> textclean
    uploads --> settings
    schemas --> db
    models --> db

    main -.-> x_fastapi
    db -.-> x_sqlalchemy
    models -.-> x_sqlalchemy
    pdf -.-> x_pypdf
    ai_pkg -.-> x_ai

    classDef ext fill:#eeeeee,stroke:#999999,color:#333333
    classDef router fill:#e8f0fe,stroke:#4a6fa5
    class x_fastapi,x_sqlalchemy,x_pypdf,x_ai ext
    class r_ai,r_auth,r_config,r_documents,r_items,r_pdf,r_users router
```

## Klasser och funktioner
Publika funktioner och klasser i modulerna för dokument och text, och i routrarna. Scheman och modeller för auth är utelämnade för läsbarhetens skull. Datamodellen finns i nästa avsnitt.

```mermaid
classDiagram
    class textclean {
        <<module>>
        +normalize_text(text)
        +normalize_line(text)
    }
    class pdf {
        <<module>>
        +extract_text(data) PdfText
    }
    class PdfText {
        +pages
        +metadata
        +page_count()
        +text()
        +has_text()
    }
    class PdfError
    class NotAPdfError
    class EncryptedPdfError
    class InvalidPdfError
    PdfError <|-- NotAPdfError
    PdfError <|-- EncryptedPdfError
    PdfError <|-- InvalidPdfError
    pdf *-- PdfText
    class extractors {
        <<module>>
        +EXTRACTORS
        +extract(filename, content_type, data) Extracted
        +extract_pdf(filename, data)
        +extract_plain_text(filename, data)
    }
    class Extracted {
        +source_type
        +title
        +mime_type
        +metadata
        +sections
    }
    class ExtractedSection {
        +kind
        +label
        +text
        +metadata
    }
    class UnsupportedTypeError
    extractors *-- Extracted
    Extracted *-- ExtractedSection
    extractors ..> pdf
    extractors ..> textclean
    pdf ..> textclean
    class uploads {
        <<module>>
        +read_upload(file) bytes
    }
    class routers_documents {
        <<router /api/documents>>
        +upload_document(file, db, user)
        +list_documents(db)
        +get_document(document_id, db)
        +delete_document(document_id, db)
    }
    class routers_pdf {
        <<router /api/pdf>>
        +extract(file)
    }
    class routers_items {
        <<router /api/items>>
        +list_items(db)
        +create_item(payload, db)
        +search_items(payload, db)
    }
    class routers_users {
        <<router /api/users>>
        +list_users(db)
        +create_user(payload, db)
        +delete_user(user_id, admin, db)
    }
    class routers_auth {
        <<router /api/auth>>
        +login(payload, db)
        +logout(session, db)
        +me(user)
    }
    class routers_config {
        <<router /api/config>>
        +read_config(db)
        +update_config(payload, db)
    }
    class auth {
        <<module>>
        +require_login(credentials, db)
        +require_admin(user)
        +current_user(session, db)
        +create_session(db, user)
        +ensure_root_admin(db)
    }
    routers_documents ..> extractors
    routers_documents ..> uploads
    routers_documents ..> auth
    routers_pdf ..> pdf
    routers_pdf ..> uploads
    routers_users ..> auth
    routers_auth ..> auth
```

## AI-paketet
Klasserna i `code/backend/app/ai/`. All kod anropar AI via `get_ai_router()`. Routern väljer provider utifrån target, och vilken klass ett target får bestäms av `AI_<TARGET>_PROVIDER` via `registry.PROVIDERS`.

```mermaid
classDiagram
    class AIRouter {
        +provider(target) AIProvider
        +chat(request, target) ChatResult
        +embed(texts, target, model, gpu) EmbeddingResult
        +targets() list
    }
    class get_ai_router {
        <<function, lru_cache>>
    }
    class registry {
        <<module>>
        +PROVIDERS
        +build_provider(settings, timeout_seconds)
    }
    class AIProvider {
        <<abstract>>
        +type_name
        +capabilities
        +runs_locally
        +missing_settings()
        +is_configured()
        +chat(request) ChatResult
        +embed(texts, model, gpu) EmbeddingResult
    }
    class AnthropicProvider {
        chat: beta.messages.create + fallbacks
    }
    class HTTPProvider {
        <<abstract>>
        +base_url()
        +_post(path, payload)
    }
    class OllamaProvider {
        /api/chat, /api/embed, num_gpu
    }
    class OpenAICompatibleProvider {
        /chat/completions, /embeddings
    }
    class AISettings {
        +targets
        +default_target
        +embed_target
        +timeout_seconds
    }
    class AITargetSettings {
        +name
        +provider
        +model
        +base_url
        +api_key
        +embed_model
        +gpu
    }
    class ChatRequest {
        +messages
        +system
        +model
        +max_tokens
        +gpu
    }
    class ChatResult {
        +text
        +target
        +provider
        +model
        +stop_reason
        +input_tokens
        +output_tokens
    }
    class AIError
    class UnknownTargetError
    class TargetNotConfiguredError
    class CapabilityNotSupportedError
    class ProviderError

    get_ai_router ..> AIRouter
    AIRouter ..> registry
    AIRouter o-- AIProvider
    AIRouter ..> AISettings
    AISettings *-- AITargetSettings
    registry ..> AIProvider
    AIProvider <|-- AnthropicProvider
    AIProvider <|-- HTTPProvider
    HTTPProvider <|-- OllamaProvider
    HTTPProvider <|-- OpenAICompatibleProvider
    AIProvider ..> ChatRequest
    AIProvider ..> ChatResult
    AIError <|-- UnknownTargetError
    AIError <|-- TargetNotConfiguredError
    AIError <|-- CapabilityNotSupportedError
    AIError <|-- ProviderError
```

## Datamodell
Tabellerna i PostgreSQL. `document_chunks` (streckad i texten nedan) är nästa steg och finns inte än.

```mermaid
erDiagram
    users ||--o{ sessions : "har"
    users |o--o{ documents : "created_by"
    documents ||--|{ document_sections : "sektioner i ordning"
    document_sections ||--o{ document_chunks : "nästa steg: chunkas"

    users {
        int id PK
        string email UK
        string password_hash
        bool is_admin
        bool is_root
        datetime created_at
    }
    sessions {
        int id PK
        string token_hash UK
        int user_id FK
        datetime expires_at
    }
    documents {
        int id PK
        string source_type "pdf, text, markdown"
        string title
        string filename
        string mime_type
        int size_bytes
        string sha256 UK
        jsonb metadata
        int created_by FK
        datetime created_at
    }
    document_sections {
        int id PK
        int document_id FK
        int position "unik per dokument"
        string kind "page, body"
        string label "Page 3"
        text text
        jsonb metadata
        int char_count
    }
    document_chunks {
        int id PK
        int section_id FK
        text text
        vector embedding "planerad"
    }
    items {
        int id PK
        string name
        text description
        vector embedding
    }
    app_settings {
        string key PK
        string value
    }
```

## Dataflöde
Vad som händer när en fil laddas upp till `POST /api/documents`.

```mermaid
flowchart TD
    upload["Fil från webbläsare eller curl (multipart: file)"] --> nginx["nginx (client_max_body_size 20m)"]
    nginx --> login{"require_login: inloggning på?"}
    login -- "ja, utan giltig token" --> e401["401"]
    login -- "nej, eller giltig token" --> read["uploads.read_upload"]
    read -- "större än PDF_MAX_MB" --> e413["413"]
    read -- "tom fil" --> e400["400"]
    read --> hash["sha256 av innehållet"]
    hash -- "finns redan" --> e409["409 med befintligt id"]
    hash --> detect{"extractors.extract: vilken typ?"}
    detect -- "%PDF-" --> pdfx["extract_pdf → pdf.extract_text (pypdf)"]
    detect -- "UTF-8 .txt / .md / text/*" --> textx["extract_plain_text"]
    detect -- "annat" --> e415["415"]
    pdfx -- "krypterad eller trasig" --> e422["422"]
    pdfx --> clean["textclean.normalize_text per sida, normalize_line för titel"]
    textx --> clean
    clean --> extracted["Extracted: source_type, title, metadata, sektioner"]
    extracted --> save["Document + DocumentSection i en transaktion"]
    save --> resp["201 DocumentRead med sektioner"]
    save -.-> next["Nästa steg: chunka, embeddings, sök, prompt med källa"]
```

## Dataflöde för AI-anrop
Vad som händer vid `POST /api/ai/chat` eller ett anrop i koden till `get_ai_router().chat(...)`. Target, modell och GPU kan anges per anrop, och annars används värdena från `.env`.

```mermaid
flowchart TD
    api["POST /api/ai/chat (prompt eller messages, target?, model?, gpu?)"] --> login{"require_login"}
    login -- "ja, utan giltig token" --> e401["401"]
    login --> valid{"AIChatRequest giltig?"}
    valid -- "nej" --> e422a["422"]
    valid --> req["ChatRequest"]
    code["Kod i backend: get_ai_router().chat(request, target)"] --> req
    req --> router["AIRouter.chat"]
    router --> pick{"target angivet?"}
    pick -- "nej" --> deftarget["AI_DEFAULT_TARGET"]
    pick -- "ja" --> known{"finns target i AI_TARGETS?"}
    deftarget --> known
    known -- "nej" --> e422b["UnknownTargetError → 422"]
    known --> conf{"is_configured: MODEL, API_KEY, BASE_URL?"}
    conf -- "nej" --> e503["TargetNotConfiguredError → 503"]
    conf --> gpu{"runs_locally?"}
    gpu -- "nej" --> dropgpu["gpu ignoreras"]
    gpu -- "ja" --> keepgpu["gpu per anrop, annars AI_TARGET_GPU"]
    dropgpu --> prov{"providertyp"}
    keepgpu --> prov
    prov -- "anthropic" --> claude["Anthropic SDK, beta.messages.create"]
    prov -- "openai_compatible" --> oai["POST base_url/chat/completions (OpenAI, Mistral, AnythingLLM ...)"]
    prov -- "ollama" --> oll["POST base_url/api/chat med options.num_gpu"]
    claude --> res["ChatResult: text, target, provider, model, stop_reason, tokens"]
    oai --> res
    oll --> res
    claude -- "nätverks- eller API-fel" --> e502["ProviderError → 502"]
    oai -- "fel eller timeout" --> e502
    oll -- "fel eller timeout" --> e502
    res --> resp["200 AIChatResponse"]
    router -.-> embed["Förberett: embed() via AI_EMBED_TARGET → document_chunks och RAG"]
```

## Tester
Vilka testfiler som testar vilka moduler. Testerna under `*_api.py` använder fixturerna i `api_fixtures.py` och behöver databasen.

```mermaid
flowchart LR
    conftest["conftest.py"] -->|"laddar om backend-beroenden finns"| fixtures["api_fixtures.py"]
    t_textclean["test_textclean.py"] --> m_textclean["textclean.py"]
    t_pdf["test_pdf.py"] --> m_pdf["pdf.py"]
    t_extractors["test_extractors.py"] --> m_extractors["extractors.py"]
    t_pdf_api["test_pdf_api.py"] --> m_r_pdf["routers/pdf.py"]
    t_documents_api["test_documents_api.py"] --> m_r_documents["routers/documents.py"]
    t_backend_api["test_backend_api.py"] --> m_r_items["routers/items.py"]
    t_auth_api["test_auth_api.py"] --> m_auth["auth.py + routers/auth.py"]
    t_users_api["test_users_api.py"] --> m_r_users["routers/users.py"]
    t_config_api["test_config_api.py"] --> m_features["features.py + routers/config.py"]
    t_security["test_security.py"] --> m_security["security.py"]
    t_settings["test_settings.py"] --> m_settings["settings.py"]
    t_stack["test_stack_script.py"] --> m_stack[".claude/scripts/stack.py"]
    t_deploy["test_deploy_config.py"] --> m_deploy["deploy/ + deploy.yml"]
    t_ai_settings["test_ai_settings.py"] --> m_settings
    t_ai_router["test_ai_router.py"] --> m_ai_router["ai/router.py + registry.py"]
    t_ai_providers["test_ai_providers.py"] --> m_ai_providers["ai/*_provider.py (MockTransport, fejkad SDK)"]
    t_ai_api["test_ai_api.py"] --> m_r_ai["routers/ai.py (fejkad router)"]
    t_ai_api --> fixtures
    samples["pdf_samples.py (bygger PDF:er)"]
    t_pdf --> samples
    t_extractors --> samples
    t_pdf_api --> samples
    t_documents_api --> samples
    t_pdf_api --> fixtures
    t_documents_api --> fixtures
    t_backend_api --> fixtures
    t_auth_api --> fixtures
    t_users_api --> fixtures
    t_config_api --> fixtures
```

## Arbetsflöde
Hur en ändring går från prompt till release med journal, granskning och spärrar.

```mermaid
flowchart LR
    branch["/branch namn → feature/namn från test"] --> prompt["Prompt i Claude Code"]
    prompt --> journal["journal-hook loggar i ai/journal/"]
    prompt --> change["Kodändring + tester"]
    change --> tests["pytest / /stack-test"]
    tests --> sum["/journal: engelsk Summary"]
    sum --> review["/check-result → ai/reviews/ med diff-hash"]
    review --> gate{"commit_gate: aktuell granskning?"}
    gate -- "nej" --> review
    gate -- "ja" --> commit["git commit"]
    commit --> guard{"branch_guard: main/staging/test?"}
    guard -- "ja" --> stop["stoppas"]
    guard -- "nej" --> pr["/pr → PR mot test (CI: pytest + ai-review)"]
    pr --> promote1["/promote staging → deploy till staging"]
    promote1 --> promote2["/promote main + tagg vX.Y.Z → deploy till produktion"]
```

## Brancher
Förenklad historik över flödet `feature/*` → `test` → `staging` → `main`. Äldre experimentgrenar från utbildningen är utelämnade.

```mermaid
gitGraph
    commit id: "c7049fe Restructure"
    commit id: "920ec2a Branch flow"
    branch test
    branch staging
    checkout test
    branch feature/docs-git-flow
    commit id: "46efbce Git flow docs"
    checkout test
    merge feature/docs-git-flow id: "PR 1"
    branch feature/adding-docker
    commit id: "dd5cd80 Docker stack"
    checkout test
    merge feature/adding-docker id: "PR 4"
    branch feature/add-user
    commit id: "e7b42a2 Login and users"
    checkout test
    merge feature/add-user id: "PR 5"
    branch feature/setup-guide
    commit id: "34085fb Setup guide"
    checkout test
    merge feature/setup-guide id: "PR 6"
    checkout staging
    merge test id: "PR 7"
    checkout main
    merge staging id: "PR 8" tag: "v0.1.1"
    checkout test
    branch feature/testing
    commit id: "ce080d6 Deploy flow"
    checkout test
    merge feature/testing id: "PR 9"
    checkout staging
    merge test id: "PR 10"
    checkout test
    branch feature/parse-pdf
    commit id: "4ed5df4 PDF + documents"
    checkout test
    merge feature/parse-pdf id: "PR 11"
    checkout staging
    merge test id: "PR 12"
    checkout main
    merge staging id: "PR 13" tag: "v0.2.1"
    checkout test
    branch feature/add-ai
    commit id: "AI-koppling (ocommittat)"
```
