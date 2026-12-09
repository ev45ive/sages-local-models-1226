# Modelfile: własne warianty modeli dla różnych zastosowań

**Modelfile** to przepis na „własny model” w Ollamie: bierze model bazowy (`FROM`) i dokłada do niego domyślne parametry, prompt systemowy i przykłady. Wagi się nie kopiują, więc nowy model nie zajmuje dodatkowego miejsca na dysku.

Pliki leżą w [modelfiles/](../modelfiles/) i są zamontowane w kontenerze jako `/modelfiles` (tylko do odczytu).

Założenia, przebieg testów, wnioski i dalsze kroki opisuje [modelfiles-notatki.md](modelfiles-notatki.md).

| Plik | Nazwa modelu | Model bazowy | Zastosowanie |
|---|---|---|---|
| [pii-anonymizer.Modelfile](../modelfiles/pii-anonymizer.Modelfile) | `pii-anonymizer` | `qwen2.5:1.5b` | wykrywanie danych osobowych → JSON |
| [agent.Modelfile](../modelfiles/agent.Modelfile) | `agent` | `qwen2.5:1.5b` | czat z wywoływaniem narzędzi |
| [embed.Modelfile](../modelfiles/embed.Modelfile) | `embed` | `bge-m3` | wektory (embeddingi) do RAG |

## Budowanie

```bash
docker exec ollama ollama create pii-anonymizer -f /modelfiles/pii-anonymizer.Modelfile
docker exec ollama ollama create agent          -f /modelfiles/agent.Modelfile

docker exec ollama ollama pull bge-m3           # model bazowy embeddingów, ok. 1,2 GB
docker exec ollama ollama create embed          -f /modelfiles/embed.Modelfile

docker exec ollama ollama show agent --parameters   # podgląd ustawionych parametrów
```

W Git Bash dodaj przed komendą `MSYS_NO_PATHCONV=1`, bo inaczej `/modelfiles/...` zostanie zamienione na ścieżkę Windows. Po edycji Modelfile wystarczy ponownie uruchomić `ollama create`.

## Instrukcje Modelfile

| Instrukcja | Do czego służy |
|---|---|
| `FROM` | model bazowy (tag z biblioteki albo plik GGUF) |
| `PARAMETER` | domyślne parametry generowania (tabela niżej) |
| `SYSTEM` | prompt systemowy |
| `MESSAGE user/assistant` | przykładowa rozmowa (few-shot), doklejana na początek każdej rozmowy |
| `TEMPLATE` | szablon promptu w formacie modelu. **Dziedziczy się z `FROM`**; nadpisuj tylko, gdy wiesz, po co. Szablon qwen2.5 już obsługuje narzędzia. |
| `ADAPTER` | adapter LoRA (dostrojenie) |
| `LICENSE` | tekst licencji |

## Parametry (`PARAMETER`)

| Parametr | Domyślnie | Co robi |
|---|---|---|
| `temperature` | 0.8 | Losowość. 0 = zawsze najbardziej prawdopodobny token. |
| `top_p` | 0.9 | Bierze tylko najbardziej prawdopodobne tokeny, których łączne prawdopodobieństwo sięga p. |
| `top_k` | 40 | Bierze tylko k najbardziej prawdopodobnych tokenów. |
| `min_p` | 0.0 | Odrzuca tokeny mniej prawdopodobne niż `min_p` × prawdopodobieństwo najlepszego. |
| `seed` | losowy | Stałe ziarno daje powtarzalne wyniki. |
| `repeat_penalty` | 1.1 | Kara za powtórzenia (1.0 = brak kary). |
| `repeat_last_n` | 64 | Ile ostatnich tokenów sprawdza kara za powtórzenia. |
| `num_ctx` | zależy od wersji i ustawień serwera | Okno kontekstu w tokenach (prompt + historia + odpowiedź). Więcej = więcej pamięci. |
| `num_predict` | -1 (bez limitu) | Maksymalna długość odpowiedzi w tokenach. |
| `stop` | z szablonu modelu | Tekst, na którym generowanie się zatrzymuje (można podać kilka). |

Wszystkie parametry można też nadpisać w pojedynczym zapytaniu (`"options": {...}` w `/api/chat`). Modelfile ustala tylko wartości domyślne. Jest jednak ważny wtedy, gdy używasz **API zgodnego z OpenAI** (`/v1`): w ten sposób nie da się przekazać `num_ctx`, więc trzeba go ustawić w Modelfile.

## Dobór parametrów do zastosowań

| | Anonimizator PII | Agent (tool calling) | Embeddingi (RAG) |
|---|---|---|---|
| `temperature` | **0** (determinizm) | **0.1–0.3** | nie dotyczy |
| `seed` | stały | opcjonalnie | nie dotyczy |
| `top_p` | nie ma znaczenia przy 0 | 0.9 | nie dotyczy |
| `repeat_penalty` | **1.0** (kopiowanie 1:1) | 1.0–1.05 (JSON argumentów) | nie dotyczy |
| `num_ctx` | 4096–8192 (dziel dokumenty) | **16384+** (schematy narzędzi + historia) | **≥ długość chunka** |
| `num_predict` | ograniczony (ok. 1024) | 512–2048 | nie dotyczy |
| `SYSTEM` | ścisły format wyjścia | zasady użycia narzędzi | ignorowany |
| `MESSAGE` | 1–3 przykłady | zwykle niepotrzebne | nie dotyczy |
| W zapytaniu | `"format": <schemat JSON>` | `"tools": [...]` | `/api/embed`, `"input": [...]` |

### Anonimizator PII

Model **zwraca listę znalezionych danych**, a podmianę na `[PERSON_1]`, `[EMAIL_1]` robi kod. Mały model, który przepisuje cały tekst, gubi i zmienia jego fragmenty. Kod zachowuje też mapowanie placeholder → oryginał, więc anonimizację da się odwrócić (np. po odpowiedzi z zewnętrznego LLM).

Wynik wymuszamy schematem JSON w polu `format` (structured outputs). Model może wtedy zwrócić tylko JSON zgodny ze schematem:

```json
{
  "model": "pii-anonymizer",
  "stream": false,
  "messages": [{"role": "user", "content": "Reklamację złożył Piotr Wiśniewski, tel. 512 345 678 ..."}],
  "format": {
    "type": "object",
    "properties": {
      "entities": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "text": {"type": "string"},
            "type": {"type": "string", "enum": ["PERSON","EMAIL","PHONE","ADDRESS","PESEL","NIP","ID_NUMBER","IBAN","CARD_NUMBER","DATE_OF_BIRTH","IP_ADDRESS","ORGANIZATION"]}
          },
          "required": ["text", "type"]
        }
      }
    },
    "required": ["entities"]
  }
}
```

**Wynik testu na `qwen2.5:1.5b`:** model znalazł wszystkie wartości, ale pomylił typy (NIP oznaczył jako PESEL, IBAN jako numer karty). Dlatego:
- dane o stałym formacie (PESEL, NIP, IBAN, e-mail, telefon, karta) wykrywaj **regexami z walidacją sum kontrolnych**,
- LLM zostaw do tego, czego regex nie złapie: imion i nazwisk, adresów, nazw firm,
- przy realnych danych użyj większego modelu (np. `qwen2.5:7b`).

### Agent (tool calling)

Narzędzia przekazuje się w każdym zapytaniu, nie w Modelfile:

```json
{
  "model": "agent",
  "stream": false,
  "messages": [{"role": "user", "content": "What is the weather in Krakow right now?"}],
  "tools": [{
    "type": "function",
    "function": {
      "name": "get_weather",
      "description": "Get current weather for a city",
      "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}
    }
  }]
}
```

Odpowiedź zawiera `message.tool_calls`. Twój kod wykonuje funkcję i odsyła wynik jako wiadomość `{"role": "tool", "content": "..."}`, a potem ponownie wywołuje `/api/chat` z całą historią.

**Wynik testu na `qwen2.5:1.5b`:** po angielsku model poprawnie wywołał `get_weather({"city": "Krakow"})`. Po polsku (3 próby, także bez naszego promptu) **zmyślił odpowiedź zamiast wywołać narzędzie**. Do agenta w praktyce potrzebny jest większy model, np. `qwen2.5:7b`. Wystarczy wtedy zmienić linię `FROM`.

### Embeddingi dla RAG

`qwen2.5:1.5b` to model czatowy. Do RAG potrzebny jest **osobny model embeddingowy**, np.:

| Model | Wymiar | Maks. kontekst | Uwagi |
|---|---|---|---|
| `bge-m3` | 1024 | 8192 | wielojęzyczny, dobry dla polskiego, bez prefiksów |
| `nomic-embed-text` | 768 | 8192 | głównie angielski; wymaga prefiksów `search_query: ` / `search_document: ` |
| `mxbai-embed-large` | 1024 | 512 | angielski |

W Modelfile embeddingów liczy się praktycznie tylko `num_ctx`: tekst dłuższy niż okno kontekstu jest **ucinany** i jego końcówka nie trafia do wektora. Ważniejsze ustawienia są poza Modelfile:
- **ten sam model** do indeksowania dokumentów i do zapytań (po zmianie modelu trzeba przeliczyć cały indeks),
- rozmiar chunka (np. 300–800 tokenów) i zakładka między chunkami (10–20%),
- wiele tekstów w jednym zapytaniu (`"input": ["...", "..."]`), bo to szybsze niż pojedyncze wywołania.

```bash
curl http://localhost:11434/api/embed -d '{"model": "embed", "input": ["pierwszy fragment", "drugi fragment"]}'
```

## Ustawienia serwera (docker-compose.yml, `environment:`)

Te zmienne dotyczą całego serwera, nie pojedynczego modelu:

| Zmienna | Po co |
|---|---|
| `OLLAMA_MAX_LOADED_MODELS` | ile modeli naraz w pamięci (np. `agent` i `embed` jednocześnie w RAG) |
| `OLLAMA_NUM_PARALLEL` | ile zapytań równolegle na model; pamięć na kontekst rośnie razy tę liczbę |
| `OLLAMA_CONTEXT_LENGTH` | domyślny `num_ctx` dla modeli, które go nie ustawiają |
| `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_KV_CACHE_TYPE=q8_0` | mniej pamięci na długi kontekst |
