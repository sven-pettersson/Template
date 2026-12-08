# AI i mallen

Backend kan anropa AI-modeller, både **externa** (molntjänster) och **lokala** (Ollama, AnythingLLM). Allt går genom ett gemensamt gränssnitt, `AIRouter` i `code/backend/app/ai/`.

- **Inställningarna** bestämmer standardvärdena: vilken leverantör, vilken modell och om grafikkortet används.
- **Varje anrop** kan välja något annat: target, modell och GPU.
- Embeddings finns redan i gränssnittet (`embed()`) som förberedelse för RAG.

## Innehåll
- [Begrepp](#begrepp)
- [Inställningar](#inställningar)
- [Färdiga exempel per leverantör](#färdiga-exempel-per-leverantör)
- [Styrning per anrop](#styrning-per-anrop)
- [Grafikkort (GPU) för den lokala modellen](#grafikkort-gpu-för-den-lokala-modellen)
- [API](#api)
- [Lägga till en leverantör eller ett target](#lägga-till-en-leverantör-eller-ett-target)
- [Felsökning](#felsökning)
- [Embeddings och dokumentsökning](#embeddings-och-dokumentsökning)

## Begrepp

| Begrepp | Vad det är |
|---|---|
| **Target** | En namngiven AI-destination, som standard `external` och `local`. Fler kan läggas till. |
| **Providertyp** | Hur target pratar med AI:n: `anthropic` (Claude via officiell SDK), `openai_compatible` (OpenAI-kompatibelt API) eller `ollama` (Ollamas API). |
| **Modell** | Modellnamnet hos leverantören, till exempel `claude-opus-5-5` eller `llama3.2`. |

```mermaid
flowchart LR
    call["router.chat(request, target=?)"] --> pick{"target angivet?"}
    pick -- "nej" --> def["AI_DEFAULT_TARGET"]
    pick -- "ja" --> t["valt target"]
    def --> cfg["AI_&lt;TARGET&gt;_PROVIDER / MODEL / BASE_URL / API_KEY / GPU"]
    t --> cfg
    cfg --> a["anthropic → Claude"]
    cfg --> o["openai_compatible → OpenAI, Mistral, Groq, AnythingLLM ..."]
    cfg --> l["ollama → lokal modell (CPU/GPU)"]
```

**Att byta leverantör kräver bara ändringar i `.env`.** Koden som anropar AI:n ändras inte, och `targets()` visar vad som faktiskt används.

## Inställningar

Alla inställningar läses från miljön (`.env`), via `get_ai_settings()` i `code/backend/app/settings.py`. Backend-containern läser hela `.env`, så även nya targets följer med utan att compose behöver ändras. Starta om backend efter en ändring: `docker compose up -d backend`.

### Globala

| Variabel | Standard | Betydelse |
|---|---|---|
| `AI_TARGETS` | `external,local` | Vilka targets som finns, kommaseparerade |
| `AI_DEFAULT_TARGET` | `external` | Används när ett anrop inte anger target |
| `AI_EMBED_TARGET` | `local` | Används av `embed()` när inget target anges |
| `AI_TIMEOUT_SECONDS` | `120` | Tidsgräns per anrop |

### Per target (`<TARGET>` = target-namnet med versaler, till exempel `EXTERNAL`)

| Variabel | Standard (`external` / `local`) | Betydelse |
|---|---|---|
| `AI_<TARGET>_PROVIDER` | `anthropic` / `ollama` | Providertyp |
| `AI_<TARGET>_MODEL` | `claude-opus-5-5` / `llama3.2` | Standardmodell |
| `AI_<TARGET>_BASE_URL` | providerns standard | Anthropic: SDK:ns standard. Ollama: `http://host.docker.internal:11434`. **Krävs** för `openai_compatible` |
| `AI_<TARGET>_API_KEY` | tom | **Krävs** för `anthropic`, och för de flesta molntjänster via `openai_compatible`. Behövs inte för Ollama |
| `AI_<TARGET>_EMBED_MODEL` | tom / `nomic-embed-text` | Modell för `embed()` |
| `AI_<TARGET>_GPU` | `auto` | `auto`, `on` eller `off`. Gäller bara lokala providertyper (`ollama`), se [Grafikkort](#grafikkort-gpu-för-den-lokala-modellen) |

Ett target som saknar en nödvändig inställning räknas som **inte konfigurerat**. Det syns i `GET /api/ai/targets` (`configured: false` och `missing`), och ett anrop mot det ger 503.

**Nycklar visas aldrig** i API-svar eller felmeddelanden. Lägg dem bara i `.env`, som inte versionshanteras.

## Färdiga exempel per leverantör

Klistra in i `.env` och starta om backend.

**Claude (Anthropic)**
```env
AI_EXTERNAL_PROVIDER=anthropic
AI_EXTERNAL_MODEL=claude-opus-5-5
AI_EXTERNAL_API_KEY=sk-ant-...
```
Claude-anrop använder server-side refusal fallback (`fallbacks: "default"`). Om modellen avböjer en förfrågan tar API:t om den på en annan lämplig modell i samma anrop. Avböjer även den blir `stop_reason` `refusal`.

**OpenAI eller annan OpenAI-kompatibel molntjänst** (Mistral, Groq, Together, OpenRouter …)
```env
AI_EXTERNAL_PROVIDER=openai_compatible
AI_EXTERNAL_BASE_URL=https://api.openai.com/v1     # eller tjänstens URL, till exempel https://api.mistral.ai/v1
AI_EXTERNAL_MODEL=<modellnamn hos tjänsten>
AI_EXTERNAL_API_KEY=<nyckel>
```

**Ollama på den här datorn** (standard för `local`)
```env
AI_LOCAL_PROVIDER=ollama
AI_LOCAL_MODEL=llama3.2
AI_LOCAL_BASE_URL=                                  # tomt = http://host.docker.internal:11434
```
Hämta modellerna först: `ollama pull llama3.2` och `ollama pull nomic-embed-text`.

**Ollama i Docker** (profilen `local-ai`)
```env
AI_LOCAL_BASE_URL=http://ollama:11434
```
```bash
docker compose --profile local-ai up -d
docker compose exec ollama ollama pull llama3.2
```

**AnythingLLM** (lokalt, OpenAI-kompatibelt API)
```env
AI_LOCAL_PROVIDER=openai_compatible
AI_LOCAL_BASE_URL=http://host.docker.internal:3001/api/v1/openai
AI_LOCAL_MODEL=<workspace-slug>                     # AnythingLLM använder workspace som "modell"
AI_LOCAL_API_KEY=<API-nyckel från AnythingLLM: Settings → Developer API>
```

**Ett tredje target**, till exempel en snabb och billig lokal modell:
```env
AI_TARGETS=external,local,fast
AI_FAST_PROVIDER=ollama
AI_FAST_MODEL=phi3
AI_FAST_GPU=on
```

## Styrning per anrop

Inställningarna ger standardvärden. Varje anrop kan välja annorlunda.

| Parameter | Effekt | Om den utelämnas |
|---|---|---|
| `target` | Vilken typ av AI som används, och därmed providertyp, URL och nyckel | `AI_DEFAULT_TARGET` |
| `model` | Vilken modell som används hos target | `AI_<TARGET>_MODEL` |
| `gpu` | `auto`, `on` eller `off` för just detta anrop (bara lokala modeller, ignoreras för moln) | `AI_<TARGET>_GPU` |
| `system` | Systemprompt | ingen |
| `max_tokens` | Max längd på svaret (1–32000) | 16000 |

### I koden (backend)

Anropa alltid via `get_ai_router()`, aldrig direkt mot en SDK.

```python
from app.ai import ChatMessage, ChatRequest, get_ai_router

router = get_ai_router()
question = [ChatMessage("user", "Sammanfatta texten i tre punkter: ...")]

router.chat(ChatRequest(messages=question))                                   # standard (AI_DEFAULT_TARGET)
router.chat(ChatRequest(messages=question), target="external")                # extern AI
router.chat(ChatRequest(messages=question, model="llama3.1:70b"), target="local")   # lokal, annan modell
router.chat(ChatRequest(messages=question, gpu="off"), target="local")        # lokal, bara CPU
router.chat(ChatRequest(messages=question, system="Svara på svenska."))       # med systemprompt

result = router.chat(ChatRequest(messages=question), target="local")
print(result.text, result.target, result.provider, result.model, result.output_tokens)
```

Fel att fånga (alla ärver `AIError`):

| Undantag | När |
|---|---|
| `UnknownTargetError` | Target finns inte i `AI_TARGETS` |
| `TargetNotConfiguredError` | Nyckel, URL eller modell saknas. Meddelandet säger vilken variabel |
| `CapabilityNotSupportedError` | Till exempel `embed()` mot `anthropic` |
| `ProviderError` | Tjänsten svarade med fel, gick inte att nå eller tog för lång tid |

### Via API:t (curl)

```bash
# standard-target
curl -s localhost:8000/api/ai/chat -H "Content-Type: application/json" \
  -d '{"prompt": "Vad är RAG? En mening."}'

# lokal modell, annan modell, utan GPU
curl -s localhost:8000/api/ai/chat -H "Content-Type: application/json" \
  -d '{"prompt": "Hej", "target": "local", "model": "llama3.1", "gpu": "off"}'

# en hel konversation med systemprompt
curl -s localhost:8000/api/ai/chat -H "Content-Type: application/json" -d '{
  "system": "Svara kort.",
  "messages": [
    {"role": "user", "content": "Vad heter Sveriges huvudstad?"},
    {"role": "assistant", "content": "Stockholm."},
    {"role": "user", "content": "Och Norges?"}
  ]}'
```

När inloggning är påslagen behövs dessutom `-H "Authorization: Bearer <token>"`.

I frontend finns fliken **AI**, där du väljer target, modell och GPU och skickar en prompt.

## Grafikkort (GPU) för den lokala modellen

För att använda grafikkortet behövs två saker. Ollama måste ha **tillgång** till kortet, och inställningen `AI_<TARGET>_GPU` (eller `gpu` per anrop) bestämmer om det **används**.

| Värde | Betydelse (Ollama-option `num_gpu`) |
|---|---|
| `auto` | Ollama väljer själv och använder GPU om den finns och modellen får plats (`num_gpu` skickas inte) |
| `on` | Alla modellager läggs på grafikkortet (`num_gpu: 999`) |
| `off` | Ingen GPU, bara CPU (`num_gpu: 0`). Bra för felsökning eller om kortet behövs till annat |

Molnproviders ignorerar inställningen. I `GET /api/ai/targets` visas `gpu: null` för dem.

### Ollama direkt på datorn (rekommenderat på Windows och macOS)
Ollama för Windows och macOS använder grafikkortet automatiskt (NVIDIA, AMD och Apple Silicon). Det behövs ingen extra konfiguration, och `AI_LOCAL_GPU` styr användningen.

### Ollama i Docker med NVIDIA-kort
Krav: en NVIDIA-drivrutin, och Docker Desktop med WSL 2 på Windows eller NVIDIA Container Toolkit på Linux.

```bash
docker compose -f docker-compose.yml -f docker-compose.gpu.yml --profile local-ai up -d
docker compose exec ollama nvidia-smi        # ska visa kortet
docker compose exec ollama ollama ps         # PROCESSOR-kolumnen: "100% GPU" eller "100% CPU"
```

Utan `docker-compose.gpu.yml` kör Ollama-containern bara på CPU.

### AMD-kort i Docker (Linux)
Byt till imagen `ollama/ollama:rocm` och ge containern `/dev/kfd` och `/dev/dri` (`devices:` i en egen override-fil). Det ingår inte i mallen.

## API

| Metod | Sökväg | Beskrivning |
|---|---|---|
| GET | `/api/ai/targets` | Alla targets: provider, modell, `configured`, `missing`, `capabilities`, `runs_locally`, `gpu`, `default`, `embed_default`. Inga nycklar |
| POST | `/api/ai/chat` | `{prompt` eller `messages, system?, target?, model?, gpu?, max_tokens?}` → `{text, target, provider, model, stop_reason, input_tokens, output_tokens}` |

| Status | När |
|---|---|
| 200 | Svar, även `stop_reason: "refusal"` om modellen avböjde |
| 401 | Inloggning är på och token saknas |
| 422 | Ogiltig förfrågan: både och inget av `prompt` och `messages`, för lång text (över 200 000 tecken), fel `gpu` eller okänt target |
| 502 | Leverantören svarade med fel, gick inte att nå eller tog för lång tid |
| 503 | Target är inte konfigurerat (meddelandet säger vilken variabel som saknas) |

URL:er till leverantörer kommer bara från inställningarna, aldrig från förfrågan.

## Lägga till en leverantör eller ett target

**Nytt target** med en befintlig providertyp: lägg till namnet i `AI_TARGETS` och sätt `AI_<NAMN>_*`. Ingen kod behövs.

**Ny providertyp** (för ett API som inte är OpenAI-kompatibelt):
1. Skapa `code/backend/app/ai/<namn>_provider.py` med en klass som ärver `AIProvider` (eller `HTTPProvider` för JSON över HTTP). Implementera `chat()`, och `embed()` om det stöds. Sätt `type_name`, `capabilities` och `runs_locally`.
2. Lägg till den i `PROVIDERS` i `code/backend/app/ai/registry.py` och i `AI_PROVIDER_TYPES` i `settings.py`.
3. Skriv tester som i `code/tests/test_ai_providers.py`, där `httpx2.MockTransport` används och inga riktiga anrop görs.

## Felsökning

| Problem | Trolig orsak |
|---|---|
| 503 `set AI_EXTERNAL_API_KEY` | Nyckeln saknas i `.env`, eller backend har inte startats om |
| 502 `Could not reach ollama` | Ollama körs inte, eller fel `AI_LOCAL_BASE_URL`. Prova `curl http://localhost:11434/api/tags` på datorn |
| 502 `ollama returned 404` | Modellen är inte hämtad: `ollama pull <modell>` |
| 502 `openai_compatible returned 401` | Fel nyckel, eller fel workspace-slug i AnythingLLM |
| Långsamma svar lokalt | Modellen kör på CPU. Kontrollera med `ollama ps`, sätt `AI_LOCAL_GPU=on` och se avsnittet om grafikkort |
| Timeout | Höj `AI_TIMEOUT_SECONDS`, eller använd en mindre modell |

## Embeddings och dokumentsökning

`router.embed(texts, target=None, model=None, gpu=None)` ger `EmbeddingResult(vectors, dimensions, ...)`. Den stöds av `ollama` och `openai_compatible`. Som standard används `AI_EMBED_TARGET` (`local`) och dess `AI_<TARGET>_EMBED_MODEL` (`nomic-embed-text`).

### Flödet

```mermaid
flowchart LR
    upload["POST /api/documents"] --> sections["document_sections (en per sida)"]
    sections --> chunk["chunking.py: chunk_text (CHUNK_SIZE, CHUNK_OVERLAP)"]
    chunk --> embed["indexing.py: router.embed() i omgångar om 32"]
    embed --> table["document_chunks: text, metadata, embedding vector(768), embedding_model"]
    query["POST /api/documents/search"] --> qembed["router.embed(fråga)"]
    qembed --> sql["SQL: ORDER BY embedding <=> fråga (HNSW-index)"]
    table --> sql
    sql --> hits["träffar med dokument, sida och score"]
```

1. **Chunkning** (`app/chunking.py`): varje sektion delas i bitar om högst `CHUNK_SIZE` tecken. Den delar helst vid stycke, sedan vid radbrytning, mening och ord. `CHUNK_OVERLAP` tecken upprepas i början av nästa bit, så att ett sammanhang som korsar en gräns inte försvinner. En chunk korsar aldrig en sektionsgräns, så en träff kan alltid visa sin sida.
2. **Indexering** (`app/indexing.py`): chunkarna sparas i `document_chunks` med sektionens metadata (till exempel `{"page": 3}`), sin embedding och namnet på modellen. Det görs automatiskt vid uppladdning. Går embedding inte att göra, till exempel för att Ollama inte körs eller modellen inte är hämtad, sparas chunkarna ändå utan vektor. Svaret innehåller då `embedding_error`, och du kan köra `POST /api/documents/{id}/index` senare.
3. **Sökning** sker i databasen med pgvector:
   - frågan embeddas med samma target och modell
   - PostgreSQL sorterar på cosinusavstånd (`<=>`) med HNSW-indexet `ix_document_chunks_embedding`
   - bara vektorer från samma modell jämförs (`embedding_model`)

### API

| Metod | Sökväg | Beskrivning |
|---|---|---|
| POST | `/api/documents` | Laddar upp, chunkar och embeddar. Svaret har `chunk_count`, `embedded_count` och `embedding_error`. |
| POST | `/api/documents/{id}/index` | Chunkar och embeddar ett dokument igen, till exempel äldre dokument, efter byte av modell eller när Ollama inte körde. |
| POST | `/api/documents/search` | `{"query": "...", "limit": 5, "document_ids": [1, 2], "target": null, "model": null}` ger träffar med `document_title`, `section_label`, `metadata`, `text`, `distance` och `score` (1 − distance). |

```bash
curl -s http://localhost:8000/api/documents/search   -H "Content-Type: application/json"   -d '{"query": "Vad säger avtalet om uppsägning?", "limit": 3}'
```

Felkoderna är samma som för `/api/ai/chat`: 422 (okänt target eller fel dimension), 503 (target ej konfigurerat) och 502 (providern svarar inte).

### Inställningar

| Variabel | Standard | Betydelse |
|---|---|---|
| `DOCUMENT_EMBEDDING_DIM` | `768` | Vektorlängden i `document_chunks.embedding`. Måste stämma med embedding-modellen. |
| `CHUNK_SIZE` | `1000` | Högsta antal tecken per chunk, minst 100. |
| `CHUNK_OVERLAP` | `150` | Tecken som upprepas i nästa chunk, högst halva `CHUNK_SIZE`. |
| `AI_EMBED_TARGET` | `local` | Vilket target som gör embeddings. |
| `AI_<TARGET>_EMBED_MODEL` | `nomic-embed-text` (local) | Embedding-modellen. |

`EMBEDDING_DIM` gäller bara exempeltabellen `items`.

### Kom igång

```bash
ollama pull nomic-embed-text                              # Ollama på datorn
docker compose exec ollama ollama pull nomic-embed-text   # Ollama i Docker
```

Ladda sedan upp ett dokument i fliken **Documents** och sök i fältet ovanför listan. Dokument som laddades upp innan modellen fanns indexerar du med knappen **Index**.

### Byta embedding-modell

Vektorer från olika modeller kan inte jämföras. Byter du modell gör du så här:
1. Sätt `AI_<TARGET>_EMBED_MODEL` och, om dimensionen ändras, `DOCUMENT_EMBEDDING_DIM`. Exempel: OpenAI `text-embedding-3-small` har 1536 dimensioner och `mxbai-embed-large` har 1024.
2. Ändras dimensionen måste tabellen göras om, eftersom `create_all` aldrig ändrar en befintlig tabell. Backend varnar i loggen vid start. Kör `DROP TABLE document_chunks;` med `/db --write`, eller `/db-reset` som raderar all data, och starta om backend med `docker compose up -d backend`.
3. Indexera dokumenten igen med `POST /api/documents/{id}/index`.

**Begränsning:** HNSW-indexet klarar högst 2000 dimensioner. Modeller med fler dimensioner, till exempel OpenAI `text-embedding-3-large` med 3072, fungerar bara utan index, eller med `halfvec` som inte ingår här.

### Nästa steg: RAG
Hämta de bästa träffarna med sökningen och lägg in deras text, med dokument och sida som källa, i `system` eller i prompten till `router.chat(...)`.
