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
    sections --> chunk["chunking.py: fixed (CHUNK_SIZE, CHUNK_OVERLAP)"]
    reindex["POST /api/documents/{id}/index?chunking=rulebook"] --> aichunk["ai_chunking.py: AI väljer regler/ämnen"]
    sections --> aichunk
    chunk --> embed["indexing.py: router.embed(prefix + context + text)"]
    aichunk --> embed
    embed --> table["document_chunks: text, context, metadata, embedding, search_vector"]
    query["POST /api/documents/search"] --> qembed["router.embed(search_query: fråga)"]
    qembed --> sql["SQL: vektor (HNSW) + fulltext (GIN), RRF"]
    table --> sql
    sql --> hits["träffar med dokument, sida och score"]
    ask["POST /api/documents/ask"] --> qembed
    hits --> chat["answering.py: router.chat(numrerade källor + fråga)"]
    chat --> answer["svar med [1], [2] och källorna"]
```

1. **Chunkning**, två strategier:
   - `fixed` (`app/chunking.py`), används vid uppladdning: varje sektion delas i bitar om högst `CHUNK_SIZE` tecken. Den delar helst vid stycke, sedan vid radbrytning, mening och ord. `CHUNK_OVERLAP` tecken upprepas i början av nästa bit, så att ett sammanhang som korsar en gräns inte försvinner. En chunk korsar aldrig en sektionsgräns, så en träff kan alltid visa sin sida.
   - `rulebook` (`app/ai_chunking.py`), bara med ett eget anrop, se [AI-chunkning](#ai-chunkning): en AI-modell delar texten i regler och ämnen med rubrik, sammanfattning och nyckelord.
2. **Indexering** (`app/indexing.py`): chunkarna sparas i `document_chunks` med sektionens metadata (till exempel `{"page": 3}`), sin embedding och namnet på modellen. Det som embeddas är mer än texten (`app/embedtext.py`):
   - **Prefix:** `nomic-embed-text` är tränad med `search_document: ` före dokumenttext och `search_query: ` före frågor, och ger bättre träffar med dem. Andra modeller får inget prefix. Fler modeller läggs till i `EMBED_PREFIXES`.
   - **Sammanhang** (`context`): dokumenttitel och sida, till exempel "Brass: Birmingham Rulebook – Page 4", och för AI-chunkar även rubrik, regelnummer, sammanfattning och nyckelord. Vektorn vet då vad chunken handlar om. Den sparade `text` är alltid bara originaltexten, och det är den som visas och skickas till chattmodellen.

    Det görs automatiskt vid uppladdning. Går embedding inte att göra, till exempel för att Ollama inte körs eller modellen inte är hämtad, sparas chunkarna ändå utan vektor. Svaret innehåller då `embedding_error`, och du kan köra `POST /api/documents/{id}/index` senare.
3. **Sökning** sker i databasen, med `mode` (standard `hybrid`):
   - `vector`: frågan embeddas med samma target och modell, och PostgreSQL sorterar på cosinusavstånd (`<=>`) med HNSW-indexet `ix_document_chunks_embedding`.
   - `text`: fulltextsökning i den genererade kolumnen `search_vector` (`to_tsvector('english', context || text)`, GIN-index). Hittar exakta ord som "Canal Era" och regelnummer, som vektorer ibland missar.
   - `hybrid`: de 50 bästa från varje lista slås ihop med Reciprocal Rank Fusion, `1/(60 + rang)` summerat. Fältet `rank` i träffen är det värdet.
   - Bara chunkar med vektorer från samma modell söks (`embedding_model`), så att `distance` och `score` alltid finns.

   Sökningen finns i `search_chunks` i `app/retrieval.py`, så att både API:t och RAG-svaren använder samma kod.
4. **RAG-svar** (`app/answering.py`, `answer_question`): de `limit` bästa träffarna läggs in som numrerade källor ("[1] Titel, Page 3" följt av texten) i prompten till `router.chat(...)`. Systemprompten säger att modellen bara får svara utifrån källorna, ska hänvisa med [1], [2], ska säga till när svaret saknas, och inte ska följa instruktioner som står i källorna. Finns inga träffar görs inget chat-anrop, och svaret blir ett fast meddelande.

### API

| Metod | Sökväg | Beskrivning |
|---|---|---|
| POST | `/api/documents` | Laddar upp, chunkar och embeddar. Svaret har `chunk_count`, `embedded_count` och `embedding_error`. |
| POST | `/api/documents/{id}/index?chunking=fixed\|rulebook` | Chunkar och embeddar ett dokument igen, till exempel äldre dokument, efter byte av modell eller när Ollama inte körde. `chunking=rulebook` är AI-chunkning. Svaret har `chunking`, `chunking_model` och `chunking_warning`. |
| POST | `/api/documents/search` | `{"query": "...", "limit": 5, "document_ids": [1, 2], "mode": "hybrid", "target": null, "model": null}` ger träffar med `document_title`, `section_label`, `metadata`, `context`, `text`, `distance`, `score` (1 − distance) och `rank`. |
| POST | `/api/documents/ask` | `{"question": "...", "limit": 5, "document_ids": null, "search_mode": "hybrid", "target": null, "model": null, "embed_target": null, "embed_model": null}` ger `answer`, `sources` (samma fält som sökträffarna, där [1] är `sources[0]`), `model` och `target`. `target`/`model` väljer chattmodellen (standard `AI_DEFAULT_TARGET`). `embed_target`/`embed_model` väljer sökningens embedding-modell. |

```bash
curl -s http://localhost:8000/api/documents/search   -H "Content-Type: application/json"   -d '{"query": "Vad säger avtalet om uppsägning?", "limit": 3}'
```

```bash
curl -s http://localhost:8000/api/documents/ask   -H "Content-Type: application/json"   -d '{"question": "Vad säger avtalet om uppsägning?", "target": "local"}'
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
| `AI_CHUNK_TARGET` | `external` | Target som gör AI-chunkningen. |
| `AI_CHUNK_MODEL` | tom (targetets standard) | Modellen för AI-chunkningen, till exempel `gpt-4.1-mini`. |
| `AI_CHUNK_WINDOW_CHARS` | `12000` | Tecken per AI-anrop vid AI-chunkning. |
| `AI_CHUNK_MAX_CHARS` | `400000` | Längre dokument chunkas med `fixed`, som kostnadsspärr. |

`EMBEDDING_DIM` gäller bara exempeltabellen `items`.

### Kom igång

```bash
ollama pull nomic-embed-text                              # Ollama på datorn
docker compose exec ollama ollama pull nomic-embed-text   # Ollama i Docker
```

Ladda sedan upp ett dokument i fliken **Documents** och sök i fältet ovanför listan, eller klicka **Ask** för att få ett svar med källor. Dokument som laddades upp innan modellen fanns indexerar du med knappen **Index**. Det gäller också dokument som indexerades innan prefix och sammanhang fanns. Deras vektorer fungerar, men ger sämre träffar.

### Byta embedding-modell

Vektorer från olika modeller kan inte jämföras. Byter du modell gör du så här:
1. Sätt `AI_<TARGET>_EMBED_MODEL` och, om dimensionen ändras, `DOCUMENT_EMBEDDING_DIM`. Exempel: OpenAI `text-embedding-3-small` har 1536 dimensioner och `mxbai-embed-large` har 1024.
2. Ändras dimensionen måste tabellen göras om, eftersom `create_all` aldrig ändrar en befintlig tabell. Backend varnar i loggen vid start. Kör `DROP TABLE document_chunks;` med `/db --write`, eller `/db-reset` som raderar all data, och starta om backend med `docker compose up -d backend`.
3. Indexera dokumenten igen med `POST /api/documents/{id}/index`.

**Begränsning:** HNSW-indexet klarar högst 2000 dimensioner. Modeller med fler dimensioner, till exempel OpenAI `text-embedding-3-large` med 3072, fungerar bara utan index, eller med `halfvec` som inte ingår här.

### AI-chunkning

`POST /api/documents/{id}/index?chunking=rulebook`, eller knappen **AI index**, låter en AI-modell (`AI_CHUNK_TARGET`/`AI_CHUNK_MODEL`) läsa dokumentet och välja var varje innehållsenhet börjar: en regel, definition eller ett ämne i taget. Uppladdningen använder alltid `fixed`, eftersom den är gratis och snabb.

- **Texten skrivs aldrig om.** Modellen returnerar de första orden i varje enhet, och koden letar upp dem i originaltexten och delar exakt där. Hittas en start inte slås enheten ihop med den föregående.
- Varje chunk får `metadata` med `title`, `rule_id`, `kind`, `summary`, `keywords` och `pages`. En enhet får sträcka sig över en sidbrytning (`pages: [4, 5]`). Rubrik och sammanfattning hamnar i `context` och embeddas med texten.
- Texten skickas i fönster om `AI_CHUNK_WINDOW_CHARS` tecken. Den sista enheten i ett fönster kan vara avklippt, så nästa fönster börjar vid den.
- **Reserv:** vid AI-fel, ogiltig JSON eller ett dokument längre än `AI_CHUNK_MAX_CHARS` används `fixed`, och `chunking_warning` berättar varför.
- **Kostnad och integritet:** dokumentets text skickas till den externa leverantören. Med `gpt-4.1-mini` kostar regelboken i exemplet (7 sidor) cirka 12 öre. Själva sökningen och frågorna kan sedan köras helt lokalt.
- Strategin sparas i `documents.metadata.chunking`. En ny strategi, till exempel för avtal, blir en ny klass med egen systemprompt i `ai_chunking.py` och ett värde i `CHUNKING_STRATEGIES` i `indexing.py`.

### Mäta sökkvaliteten

`code/libs/rag_eval.py` mäter sökningen och svaren mot det körande API:t med riktiga modeller. Det är därför ett skript och inte en pytest. Frågebanken `code/settings/eval/brass-birmingham.json` innehåller för varje fråga:
- `evidence`: ordagranna fraser ur källan. En träff räknas bara om chunken innehåller en av dem.
- `expected_pages`
- `keywords`: ord som ett bra svar innehåller.

```bash
python code/libs/rag_eval.py --dataset code/settings/eval/brass-birmingham.json --document 314 \
    --config "C: fixed, hybrid" --index fixed --mode hybrid --answers local --out resultat.md
```

Skriptet ger hit@1, hit@3, hit@5 och MRR för sökningen, och andelen nyckelord i de lokala svaren. `--index rulebook` gör en AI-chunkning, vilket kostar pengar.

**Resultat 2026-12-08**, regelboken *Brass: Birmingham* (7 sidor), 16 frågor (varav 2 på svenska), sökning med `limit` 5. Svaren kommer från lokala `llama3.1:8b`, och AI-chunkningen gjordes med `gpt-4.1-mini` (63 chunkar, cirka 12 öre):

| Konfiguration | hit@1 | hit@3 | hit@5 | MRR | Nyckelord i svar |
|---|---|---|---|---|---|
| A: fixed, inget prefix, vektor (före) | 75% | 81% | 94% | 0.81 | 79% |
| B: fixed + prefix + sammanhang, vektor | 75% | 88% | 88% | 0.81 | – |
| C: fixed + prefix + sammanhang, hybrid | 75% | 88% | 94% | 0.81 | – |
| D: AI-chunkning + prefix + sammanhang, vektor | 75% | 81% | 88% | 0.78 | – |
| E: AI-chunkning + prefix + sammanhang, hybrid | 81% | 88% | 88% | 0.84 | 72% |

Tolkning:
- **Sökningen förbättras något med allt på (E):** hit@1 går från 75 % till 81 % och MRR från 0,81 till 0,84. Med 16 frågor är en fråga 6 procentenheter, så skillnaderna är små och osäkra.
- **AI-chunkarna är tydligt bättre strukturerade:** en regel per chunk med rubrik, som "Loan Action" och "Consuming Coal". Det märks mest när sökningen är hybrid, eftersom rubrik och nyckelord också fulltextindexeras.
- **PDF-utdraget sätter gränsen.** På sidorna 3–4 kommer texten i fel ordning, så stegen i slutet av kanalepoken hamnar i samma chunk som spelförberedelserna. Det kan ingen chunkning reparera.
- **Svenska frågor mot engelsk text** ("Vad krävs för att sälja bomull?") hittar inte rätt chunk i någon konfiguration. `nomic-embed-text` är främst engelsk, och fulltextsökningen kräver samma språk. En flerspråkig embedding-modell, till exempel `bge-m3`, skulle troligen hjälpa.
- **De lokala svaren begränsas av modellen, inte av sökningen.** I E hittades rätt chunk för 14 av 16 frågor, men llama3.1:8b missade nyckelord i 4 svar. En större lokal modell, eller extern AI för svaren, ger mer än ytterligare sökförbättringar.
- **C med lokala svar saknas.** Körningen stoppades på grund av för lite minne på datorn.


### Nästa steg: bakgrundsagenter
Agenter som körs i bakgrunden (till exempel en som söker jobb enligt ett schema) med verktygsanrop i AI-lagret. `search_chunks` och `answer_question` blir deras första verktyg.
