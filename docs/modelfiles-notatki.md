# Modelfile dla trzech zastosowań: założenia, przebieg, wnioski

Notatki z sesji z 2026-12-09, w której przygotowaliśmy i przetestowaliśmy własne warianty modeli w Ollamie: anonimizator PII, agenta z wywoływaniem narzędzi i model do embeddingów dla RAG.

Ten dokument opisuje **dlaczego** i **co wyszło**. Szczegółowy opis parametrów, przykładowe zapytania i komendy są w [modelfiles.md](modelfiles.md). Uruchomienie samej Ollamy opisuje [ollama-docker.md](ollama-docker.md).

## Spis treści

1. [Cel](#1-cel)
2. [Środowisko](#2-środowisko)
3. [Definicje](#3-definicje)
4. [Założenia i decyzje projektowe](#4-założenia-i-decyzje-projektowe)
5. [Co zostało zrobione](#5-co-zostało-zrobione)
6. [Testy i wyniki](#6-testy-i-wyniki)
7. [Wnioski](#7-wnioski)
8. [Sugestie i dalsze kroki](#8-sugestie-i-dalsze-kroki)
9. [Pułapki](#9-pułapki)
10. [Czego nie zweryfikowano](#10-czego-nie-zweryfikowano)

---

## 1. Cel

Ustalić, jakie pliki Modelfile i jakie parametry przygotować dla trzech zastosowań:

- **anonimizator PII**: wykrywanie danych osobowych w tekście,
- **czat z tool callingiem (agent)**: model, który sam decyduje, kiedy wywołać funkcję,
- **embeddingi dla RAG**: zamiana fragmentów dokumentów na wektory do wyszukiwania.

---

## 2. Środowisko

| Element | Wartość |
|---|---|
| Ollama | 0.40.21, kontener `ollama` z [docker-compose.yml](../docker-compose.yml) |
| Model bazowy | `qwen2.5:1.5b` (Q4_K_M, kontekst do 32768 tokenów, capability `completion` + `tools`) |
| Sprzęt | GPU NVIDIA przez Docker Desktop + WSL 2 |
| System / powłoka | Windows 11, Git Bash i PowerShell |

---

## 3. Definicje

| Pojęcie | Znaczenie |
|---|---|
| **Modelfile** | Plik z przepisem na własny wariant modelu: model bazowy (`FROM`) + domyślne parametry, prompt systemowy, przykłady. Budowany komendą `ollama create`. Wagi nie są kopiowane, więc wariant nie zajmuje dodatkowego miejsca. |
| **`PARAMETER`** | Domyślna wartość ustawienia generowania (np. `temperature`, `num_ctx`). Można ją nadpisać w pojedynczym zapytaniu przez `"options"`. |
| **`SYSTEM`** | Prompt systemowy doklejany do każdej rozmowy. |
| **`MESSAGE`** | Przykładowa wymiana user/assistant doklejana na początek rozmowy (few-shot). |
| **`TEMPLATE`** | Szablon, który zamienia wiadomości na tekst w formacie oczekiwanym przez model. Dziedziczy się z `FROM`. |
| **PII** | *Personally Identifiable Information*: dane pozwalające zidentyfikować osobę (imię i nazwisko, PESEL, e-mail, telefon, adres, IBAN…). |
| **Encja** | Pojedynczy znaleziony fragment PII z przypisanym typem, np. `{"text": "Anna Nowak", "type": "PERSON"}`. |
| **Tool calling** | Model zamiast tekstu zwraca żądanie wywołania funkcji (`tool_calls`) z nazwą i argumentami. Funkcję wykonuje kod aplikacji i odsyła wynik jako wiadomość z rolą `tool`. |
| **Agent** | Pętla: model → wywołanie narzędzia → wynik → model…, aż model udzieli końcowej odpowiedzi. |
| **Embedding** | Wektor liczb opisujący znaczenie tekstu. Podobne znaczeniowo teksty mają bliskie wektory. |
| **RAG** | *Retrieval-Augmented Generation*: wyszukujemy fragmenty dokumentów podobne do pytania (po embeddingach) i dokładamy je do promptu modelu czatowego. |
| **Chunk** | Fragment dokumentu, dla którego liczymy jeden embedding. |
| **Structured outputs** | Pole `format` ze schematem JSON w zapytaniu. Ollama ogranicza wtedy generowanie do JSON-a zgodnego ze schematem. |
| **`num_ctx`** | Okno kontekstu w tokenach: prompt + historia + odpowiedź. Większe = więcej pamięci GPU/RAM. |
| **Few-shot** | Podanie modelowi kilku przykładów wejścia i oczekiwanego wyjścia. |

---

## 4. Założenia i decyzje projektowe

### Ogólne

- **Modelfile ustala tylko wartości domyślne.** Każdy parametr można nadpisać w zapytaniu, więc Modelfile służy wygodzie i spójności, a nie blokowaniu ustawień.
- **Modelfile jest konieczny przy API zgodnym z OpenAI** (`/v1`), bo tamtędy nie da się przekazać `num_ctx`.
- **Nie nadpisujemy `TEMPLATE`.** Szablon `qwen2.5` obsługuje już narzędzia (`.Tools`, `.ToolCalls`, rola `tool`). Własny szablon to łatwy sposób, żeby to zepsuć.
- **Model bazowy `qwen2.5:1.5b` nie ma własnych `PARAMETER`**, więc wszystko, czego nie ustawimy, przyjmuje wartości domyślne Ollamy.
- **Prompty systemowe są po angielsku**, z poleceniem odpowiadania w języku użytkownika. Małe modele lepiej trzymają się instrukcji po angielsku.

### Anonimizator PII

| Decyzja | Uzasadnienie |
|---|---|
| Model **wykrywa** encje i zwraca JSON. Podmianę na `[PERSON_1]` robi kod. | Mały model przepisujący cały tekst gubi i zmienia fragmenty. Kod przechowuje mapowanie placeholder → oryginał, więc anonimizację da się odwrócić. |
| `temperature 0`, `seed 42` | Determinizm: to samo wejście daje ten sam wynik (testy, audyt). |
| `repeat_penalty 1.0` | Model ma kopiować fragmenty 1:1. Domyślna kara 1.1 może zniekształcić powtarzające się cyfry czy nazwiska. |
| `num_ctx 8192`, `num_predict 1024` | Prompt + przykład + dokument mieszczą się w oknie; lista encji jest krótsza od tekstu. Dłuższe dokumenty dzielimy. |
| Zamknięta lista typów (`PERSON`, `EMAIL`, `PHONE`, `ADDRESS`, `PESEL`, `NIP`, `ID_NUMBER`, `IBAN`, `CARD_NUMBER`, `DATE_OF_BIRTH`, `IP_ADDRESS`, `ORGANIZATION`) | Typy da się wymusić przez `enum` w schemacie JSON. |
| Jeden przykład `MESSAGE` z polskimi danymi | Uczy dokładnego formatu odpowiedzi i polskich typów danych (PESEL). |
| Schemat JSON w polu `format` zapytania | Gwarantuje poprawny składniowo JSON zgodny ze schematem. |

### Agent

| Decyzja | Uzasadnienie |
|---|---|
| `temperature 0.2`, `top_p 0.9` | Przewidywalny wybór narzędzia i argumentów, a jednocześnie naturalny język w odpowiedziach. |
| `repeat_penalty 1.05` | Lekko przeciw zapętlaniu się małego modelu. Wyższa kara psuje JSON argumentów (`{`, `"`, `:` się powtarzają). |
| `num_ctx 16384` | Schematy narzędzi + historia + wyniki narzędzi szybko zapełniają kontekst. Kompromis względem maksimum 32768. |
| Narzędzia w zapytaniu (`tools`), nie w Modelfile | Zestaw narzędzi zależy od aplikacji i może się zmieniać między zapytaniami. |
| `SYSTEM` z zasadami: wołaj narzędzie tylko gdy trzeba, nie zmyślaj wyników, dopytuj o brakujące argumenty | Najczęstsze błędy małych modeli w tool callingu. |

### Embeddingi

| Decyzja | Uzasadnienie |
|---|---|
| Osobny model `bge-m3` zamiast `qwen2.5` | `qwen2.5` to model czatowy, nie embeddingowy. `bge-m3` jest wielojęzyczny (dobry dla polskiego), daje wektory 1024-wymiarowe, ma kontekst do 8192 tokenów i nie wymaga prefiksów. |
| Tylko `PARAMETER num_ctx 8192` | Parametry losowania, `SYSTEM` i `TEMPLATE` nie mają znaczenia, bo model nic nie generuje. Za długi chunk jest ucinany. |

---

## 5. Co zostało zrobione

1. Odczytano konfigurację modelu bazowego: `ollama show qwen2.5:1.5b` i `ollama show qwen2.5:1.5b --modelfile`. Potwierdzono capability `tools` i szablon z obsługą narzędzi.
2. Utworzono folder [modelfiles/](../modelfiles/) z trzema plikami:
   - [pii-anonymizer.Modelfile](../modelfiles/pii-anonymizer.Modelfile)
   - [agent.Modelfile](../modelfiles/agent.Modelfile)
   - [embed.Modelfile](../modelfiles/embed.Modelfile)
3. W [docker-compose.yml](../docker-compose.yml) dodano montowanie `./modelfiles:/modelfiles:ro`, żeby `ollama create` w kontenerze widział pliki.
4. Kontener przeładowano: `docker compose up -d ollama`. Kontener został utworzony od nowa, pobrane modele w `data/ollama` zostały.
5. Zbudowano modele:
   ```bash
   docker exec ollama ollama create pii-anonymizer -f /modelfiles/pii-anonymizer.Modelfile
   docker exec ollama ollama create agent          -f /modelfiles/agent.Modelfile
   ```
6. Sprawdzono parametry: `ollama show agent --parameters`. Model `agent` zachował capability `tools`.
7. Przetestowano oba modele przez `/api/chat` (wyniki w sekcji 6).
8. Dopisano dokumentację: [modelfiles.md](modelfiles.md) oraz wpisy w [ollama-docker.md](ollama-docker.md) (sekcja 4 i opis compose w sekcji 5).

**Nie zrobiono:** modelu `embed` nie zbudowano, bo wymaga pobrania `bge-m3` (ok. 1,2 GB). Zmian nie zacommitowano.

---

## 6. Testy i wyniki

### Anonimizator PII

Wejście (z polem `format` ze schematem JSON):

> Reklamację złożył Piotr Wiśniewski, tel. 512 345 678, e-mail p.wisniewski@firma.com.pl, NIP 525-000-11-22. Zwrot na konto PL61 1090 1014 0000 0712 1981 2874.

Wynik:

| Tekst | Typ od modelu | Poprawny typ |
|---|---|---|
| Piotr Wiśniewski | PERSON | ✅ |
| 512 345 678 | PHONE | ✅ |
| p.wisniewski@firma.com.pl | EMAIL | ✅ |
| 525-000-11-22 | PESEL | ❌ powinno być NIP |
| PL61 1090 1014 0000 0712 1981 2874 | CARD_NUMBER | ❌ powinno być IBAN |

**Wykrywanie: 5/5. Klasyfikacja: 3/5.** Wszystkie fragmenty skopiowane dokładnie, JSON poprawny.

### Agent

Narzędzie `get_weather(city: string)`, pytanie o pogodę w Krakowie.

| Model | Język pytania | Próby | Wywołał narzędzie |
|---|---|---|---|
| `qwen2.5:1.5b` (bez naszego promptu) | polski | 3 | 0/3 |
| `agent` | polski | 3 | 0/3 |
| `agent` | angielski | 1 | 1/1, `get_weather({"city": "Krakow"})` |

Po polsku model **zmyślił odpowiedź** z wymyśloną temperaturą 25°C zamiast wywołać narzędzie. Model bazowy bez naszego promptu zachował się tak samo, więc przyczyną nie jest prompt systemowy.

---

## 7. Wnioski

1. **Mechanika działa:** Modelfile się budują, parametry są stosowane, structured outputs dają poprawny JSON, a szablon z narzędziami dziedziczy się bez nadpisywania.
2. **`qwen2.5:1.5b` jest za mały do produkcyjnej anonimizacji.** Dobrze znajduje fragmenty, ale myli typy danych o podobnym wyglądzie (NIP/PESEL, IBAN/karta).
3. **`qwen2.5:1.5b` jest za mały na agenta w języku polskim.** Tool calling działa po angielsku, po polsku model zmyśla wyniki. To ograniczenie rozmiaru modelu, nie konfiguracji.
4. **Modelfile nie zastąpi większego modelu.** Parametry i prompt poprawiają format i powtarzalność, ale nie „inteligencję” modelu.
5. **Do RAG potrzebny jest osobny model embeddingowy.** Model czatowy się do tego nie nadaje.

---

## 8. Sugestie i dalsze kroki

### Anonimizator
- Dane o stałym formacie (PESEL, NIP, REGON, IBAN, numer karty, e-mail, telefon, IP) wykrywać **regexami z walidacją sum kontrolnych**. Są szybsze, deterministyczne i się nie mylą.
- LLM zostawić do tego, czego regex nie złapie: imion i nazwisk, adresów, nazw firm. Wyniki obu metod łączyć.
- Kod podmieniający encje na `[TYP_n]` ma przechowywać mapowanie, żeby można było odwrócić anonimizację, np. po odpowiedzi z zewnętrznego LLM.
- Długie dokumenty dzielić na fragmenty mieszczące się w `num_ctx`.
- Przy realnych danych przetestować większy model, np. `qwen2.5:7b` (zmiana linii `FROM`).
- Zbudować mały zestaw testowy (tekst → oczekiwane encje) i mierzyć precyzję i pełność przy każdej zmianie modelu lub promptu.

### Agent
- Przejść na większy model, np. `qwen2.5:7b` (ok. 4,7 GB). W Modelfile zmienia się tylko `FROM`.
- Do czasu zmiany modelu: pisać opisy narzędzi po angielsku i rozważyć tłumaczenie pytania lub testy po angielsku.
- Kod agenta musi obsługiwać przypadek, gdy model **nie** wywoła narzędzia, a powinien (np. walidacja, ponowienie, informacja dla użytkownika).
- Przetestować pełną pętlę: `tool_calls` → wykonanie funkcji → wiadomość `role: "tool"` → końcowa odpowiedź.

### Embeddingi / RAG
- Pobrać i zbudować model:
  ```bash
  docker exec ollama ollama pull bge-m3
  docker exec ollama ollama create embed -f /modelfiles/embed.Modelfile
  ```
- Używać **tego samego modelu** do indeksowania i do zapytań. Po zmianie modelu przeliczyć cały indeks.
- Chunki ok. 300–800 tokenów z zakładką 10–20%. `num_ctx` ≥ maksymalna długość chunka.
- Wysyłać wiele tekstów w jednym zapytaniu (`"input": [...]`).
- Alternatywy: `nomic-embed-text` (głównie angielski, wymaga prefiksów `search_query: ` / `search_document: `), `mxbai-embed-large` (angielski, kontekst 512).

### Serwer (zmienne w `docker-compose.yml`)
- `OLLAMA_MAX_LOADED_MODELS`: przy RAG trzymać w pamięci jednocześnie model czatowy i embeddingowy.
- `OLLAMA_NUM_PARALLEL`: pamięć na kontekst rośnie razy liczbę równoległych zapytań.
- `OLLAMA_CONTEXT_LENGTH`: domyślny `num_ctx` dla modeli bez własnego ustawienia.
- `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_KV_CACHE_TYPE=q8_0`: mniej pamięci przy długim kontekście.

### Porządki
- Zacommitować `modelfiles/`, zmianę w `docker-compose.yml` i dokumentację.
- Rozważyć jednorazowy serwis w compose (jak `ollama-pull`), który po starcie automatycznie wykona `ollama create` dla wszystkich plików z `modelfiles/`.

---

## 9. Pułapki

| Problem | Rozwiązanie |
|---|---|
| W Git Bash `docker exec ollama ls /modelfiles` zwraca `cannot access 'C:/Program Files/Git/modelfiles'` | Git Bash zamienia ścieżki zaczynające się od `/` na ścieżki Windows. Dodaj przed komendą `MSYS_NO_PATHCONV=1` albo użyj PowerShell. |
| `ollama create` nie widzi pliku Modelfile | Komenda działa w kontenerze, więc plik musi być w kontenerze. Stąd montowanie `./modelfiles:/modelfiles:ro`. |
| Zmiana w `volumes:` nie działa | Trzeba utworzyć kontener od nowa: `docker compose up -d ollama`. |
| Zmiana w Modelfile nie działa | Trzeba ponownie uruchomić `ollama create` z tą samą nazwą. |
| Parametry ustawione w Modelfile „nie działają” przez `/v1` | API zgodne z OpenAI przekazuje tylko część parametrów (np. `temperature`, `top_p`, `seed`, `max_tokens`). `num_ctx` ustawiaj w Modelfile. |
| Model zmyśla wynik narzędzia | Prawdopodobnie za mały model, zwłaszcza dla pytań po polsku (sekcja 6). |

---

## 10. Czego nie zweryfikowano

- **Wartości domyślnych parametrów** w tabeli w [modelfiles.md](modelfiles.md) nie porównano z aktualną dokumentacją Ollamy, bo była niedostępna podczas sesji. Na kontenerze potwierdzono tylko, że pliki się budują i parametry są ustawione.
- **Modelu `embed` (bge-m3) nie zbudowano ani nie przetestowano.**
- **Testy były pojedyncze** (1–3 próby na przypadek). To sygnał, nie pomiar jakości.
- **Nie testowano** pełnej pętli agenta (odesłanie wyniku narzędzia), większych modeli ani wydajności i zużycia pamięci przy `num_ctx 16384`.
