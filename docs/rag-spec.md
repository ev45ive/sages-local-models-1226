# Specyfikacja wstępna: lokalny asystent RAG nad dokumentami PDF

Status: **wersja wstępna (v0.1)**, 2026-12-09
Powiązane: [rag-architecture.md](rag-architecture.md) · [rag-plan.md](rag-plan.md)

## 1. Cel

System, który odpowiada na pytania w języku polskim na podstawie zbioru dokumentów PDF. Każda odpowiedź podaje źródła (plik i stronę). Całość działa lokalnie: model językowy, embeddingi, baza wektorowa i reranker uruchamiane są na maszynie użytkownika, a treść dokumentów i rozmów nie trafia do zewnętrznych usług.

## 2. Zakres

### W zakresie v1

- Indeksowanie folderu PDF-ów (tylko tekstowych) skryptem CLI, przyrostowo.
- Wyszukiwanie hybrydowe: wektorowe + trigramowe + filtry po metadanych + reranking.
- Czat w przeglądarce: streaming odpowiedzi, cytowania, rozmowa wieloturowa.
- Trwałe wątki rozmów (lista, wznawianie, zmiana nazwy, archiwizacja, usuwanie).
- Filtry wybierane w UI oraz filtry wyciągane z pytania przez LLM (self-query).
- Ewaluacja jakości wyszukiwania na zestawie pytań testowych.

### Poza zakresem v1

| Element | Uwagi |
|---|---|
| OCR / skany, tabele, obrazy | parser PyMuPDF czyta tylko warstwę tekstową |
| Upload PDF z UI | ingest wyłącznie przez CLI |
| Uwierzytelnianie, wielu użytkowników | jeden lokalny użytkownik, API bez auth |
| Migracje schematu (Alembic) | schemat z `init.sql` |
| Testy automatyczne (pytest) | jedynie ewaluacja retrievalu |
| Konteneryzacja API i frontendu | w compose tylko infra |
| Ewaluacja jakości odpowiedzi (LLM-as-judge) | tylko metryki wyszukiwania |

## 3. Użytkownicy i scenariusze

**Użytkownik**: osoba pracująca z lokalnym zbiorem dokumentów (np. regulaminy, raporty, dokumentacja), uruchamiająca system na własnym komputerze.

| ID | Scenariusz |
|---|---|
| S1 | Użytkownik wrzuca PDF-y do `data/pdfs/<kategoria>/` i uruchamia `rag-ingest`. Widzi raport: co dodano, zmieniono, usunięto. |
| S2 | Użytkownik zadaje pytanie. Odpowiedź pojawia się na bieżąco, z odnośnikami `[n]` do fragmentów (plik, strona). |
| S3 | Użytkownik zadaje pytanie uzupełniające („a ile to kosztuje?”). System rozumie je w kontekście rozmowy. |
| S4 | Użytkownik zawęża wyszukiwanie w UI do wybranych dokumentów lub kategorii. |
| S5 | Użytkownik pisze „w regulaminie 2024 …”. System sam zawęża wyszukiwanie do pasującego dokumentu. |
| S6 | Użytkownik wraca do wcześniejszej rozmowy z listy wątków, razem z jej cytowaniami. |
| S7 | Developer zmienia parametry wyszukiwania i uruchamia `rag-eval`, żeby porównać metryki. |

## 4. Wymagania funkcjonalne

### Ingest

- **FR-1** CLI `rag-ingest <katalog>` przetwarza rekurencyjnie wszystkie pliki `*.pdf`.
- **FR-2** Nazwa podfolderu względem katalogu głównego staje się kategorią dokumentu.
- **FR-3** Indeksowanie jest przyrostowe według SHA-256 pliku: nowe pliki są dodawane, zmienione indeksowane ponownie, usunięte kasowane z bazy, a niezmienione pomijane.
- **FR-4** Fragmenty (chunki) nie przekraczają granicy strony. Każdy fragment zna swoją stronę.
- **FR-5** Pusta strona albo PDF bez warstwy tekstowej nie przerywa indeksowania. Kończy się ostrzeżeniem w raporcie.
- **FR-6** Błąd przy jednym pliku nie przerywa indeksowania pozostałych. Dane dokumentu zapisywane są w jednej transakcji: albo wszystko, albo nic.

### Wyszukiwanie

- **FR-7** Wyszukiwanie łączy podobieństwo wektorowe i trigramowe metodą Reciprocal Rank Fusion.
- **FR-8** Kandydaci po fuzji są sortowani rerankerem (cross-encoder). Do modelu trafia top-k fragmentów powyżej progu.
- **FR-9** Filtry po metadanych (źródło, kategoria) działają w obu gałęziach wyszukiwania.
- **FR-10** Filtr z UI jest twardy. Filtr z self-query może go tylko zawęzić. Nieznane wartości z self-query są odrzucane, a gdy filtr LLM daje 0 wyników, system ponawia wyszukiwanie bez niego.

### Czat

- **FR-11** Odpowiedź jest streamowana token po tokenie.
- **FR-12** Odpowiedź zawiera odnośniki `[n]`. UI pokazuje listę źródeł: plik, stronę i fragment tekstu.
- **FR-13** Gdy w znalezionych fragmentach nie ma odpowiedzi, model mówi to wprost i nie zgaduje.
- **FR-14** Przed wyszukiwaniem pytania uzupełniające są przepisywane na samodzielne, z uwzględnieniem historii rozmowy.
- **FR-15** UI pokazuje bieżący etap przetwarzania (np. „szukam…”, „generuję…”).

### Wątki

- **FR-16** Wątki i ich wiadomości, razem ze źródłami, przetrwają restart API i bazy.
- **FR-17** Na wątkach działają operacje: utwórz, lista, zmień nazwę, archiwizuj, usuń. Tytuł domyślny to pierwsze pytanie przycięte do 60 znaków.

### Ewaluacja

- **FR-18** CLI `rag-eval` liczy hit@1, hit@5, MRR@10 oraz opóźnienie p50/p95 dla wariantów: wektor, trigramy, hybryda, hybryda + reranker.
- **FR-19** Wyniki zapisywane są do pliku z datą, żeby dało się porównywać przebiegi.

## 5. Wymagania niefunkcjonalne

| ID | Wymaganie |
|---|---|
| NFR-1 | **Lokalność**: po pobraniu modeli (Ollama, HF) system działa bez internetu, a dane nie opuszczają maszyny. |
| NFR-2 | **Język**: interfejs, prompty i odpowiedzi po polsku. Modele embeddingów i rerankera wielojęzyczne. |
| NFR-3 | **Konfigurowalność**: modele, adresy usług i parametry wyszukiwania ustawiane w `.env`, bez zmian w kodzie. |
| NFR-4 | **Wydajność (orientacyjnie, CPU + GPU dla Ollamy)**: pierwszy token ≤ 5 s przy top-5 fragmentach. Ingest ≥ 10 stron/s bez embeddingów. |
| NFR-5 | **Idempotencja**: ponowny ingest bez zmian w plikach nie modyfikuje bazy. |
| NFR-6 | **Odporność**: niedostępność Ollamy albo bazy daje czytelny błąd w UI (zdarzenie `error`), a nie zawieszony stream. `/api/health` raportuje stan zależności. |
| NFR-7 | **Obserwowalność**: logi strukturalne z czasem każdego etapu grafu i liczbą kandydatów. |
| NFR-8 | **Powtarzalność środowiska**: `uv.lock`, `package-lock.json`, przypięte obrazy Dockera. |

## 6. Kryteria akceptacji v1

1. `docker compose up -d` uruchamia Ollamę (z modelami `qwen2.5:1.5b`, `bge-m3`) i pgvector ze schematem.
2. `rag-ingest` na przykładowym folderze indeksuje dokumenty. Drugie uruchomienie raportuje 0 zmian.
3. Podmiana jednego PDF-a powoduje ponowne zaindeksowanie tylko tego pliku.
4. Pytanie o fakt z dokumentu daje odpowiedź z poprawnym cytowaniem (plik i strona).
5. Pytanie spoza dokumentów daje odpowiedź „nie wiem / brak w dokumentach”.
6. Pytanie uzupełniające w tym samym wątku jest poprawnie rozumiane.
7. Po restarcie API wątek z listy otwiera się z historią i źródłami.
8. Filtr z UI ogranicza źródła w odpowiedzi do wybranych dokumentów.
9. `rag-eval` działa na zestawie ≥ 20 pytań i raportuje metryki dla 4 wariantów.

## 7. Założenia i ograniczenia

- Ollama działa w Dockerze z [docker-compose.yml](../docker-compose.yml) (GPU NVIDIA opcjonalnie). API łączy się przez `http://localhost:11434`.
- Model czatu: `qwen2.5:1.5b`. Jest mały, więc jakość przepisywania pytań, self-query i cytowań jest ograniczona. Nazwa modelu jest w konfiguracji, żeby łatwo podmienić go na większy.
- Embeddingi: `bge-m3` (1024 wymiary). Zmiana modelu embeddingów wymaga zmiany wymiaru kolumny i ponownego zaindeksowania.
- Reranker `BAAI/bge-reranker-v2-m3` pobierany z Hugging Face przy pierwszym uruchomieniu, potem z cache.
- PDF-y są tekstowe. Skany zostaną pominięte z ostrzeżeniem.

## 8. Otwarte kwestie

| # | Pytanie | Jak rozstrzygnąć |
|---|---|---|
| Q1 | Rozmiar chunka i overlap (start 1000/150 znaków) | ewaluacja (FR-18) |
| Q2 | Próg rerankera i k w gałęziach (start 30/30 → 20 → 5) | ewaluacja |
| Q3 | Czy gałąź trigramowa poprawia wyniki na długich pytaniach | ewaluacja: hybryda vs sam wektor |
| Q4 | Czy self-query z modelem 1.5B daje zysk, czy tylko szum | flaga `SELF_QUERY_ENABLED`, test ręczny |
| Q5 | Reranker na CPU vs GPU | pomiar opóźnienia (NFR-4) |
| Q6 | Dodatkowe metadane do filtrów (rok, tagi z nazwy pliku) | po pierwszej wersji, na podstawie zbioru dokumentów |
