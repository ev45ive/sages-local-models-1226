# Wdrożenie: zdalna maszyna po SSH i Runpod

Wszędzie działa ten sam obraz (`Dockerfile`): Ollama + wbudowane `modelfiles/` + skrypt `docker/entrypoint.sh`, który przy starcie pobiera modele z `OLLAMA_PULL` i tworzy z `modelfiles/` modele `agent`, `embed` i `pii-anonymizer`.

| Cel | Czym uruchamiamy | Gdzie są modele |
|---|---|---|
| Lokalnie | `docker compose up -d` | `./data/ollama` |
| Zdalna maszyna (SSH) | ten sam `docker compose`, przez `docker context` | wolumen `ollama-data` na zdalnej maszynie |
| DGX Spark (NVIDIA Sync) | jak wyżej + tunel w Sync, patrz [deploy-dgx-spark.md](deploy-dgx-spark.md) | wolumen `ollama-data` na Sparku |
| Runpod Pod | sam obraz z rejestru (Runpod **nie** uruchamia `docker compose`) | `/workspace/ollama/models` |

---

## 1. Zdalna maszyna po SSH

**Wymagania na zdalnej maszynie:** Docker Engine z pluginem Compose, sterownik NVIDIA i NVIDIA Container Toolkit (dla GPU), Twój użytkownik w grupie `docker`, logowanie kluczem SSH.

Sprawdzenie (z Twojego komputera):

```bash
ssh user@host docker run --rm --gpus all ubuntu nvidia-smi
```

**Jednorazowo:** utwórz kontekst Dockera wskazujący na zdalną maszynę i plik z ustawieniami:

```bash
docker context create remote --docker "host=ssh://user@host"
cp .env.remote.example .env.remote
```

**Wdrożenie i aktualizacja** (budowanie odbywa się na zdalnej maszynie, pliki projektu są wysyłane przez SSH):

```bash
docker --context remote compose --env-file .env.remote up -d --build
docker --context remote compose logs -f ollama      # czekaj na "[setup] done"
```

Dlaczego `.env.remote`:
- `OLLAMA_DATA=ollama-data`: ścieżki bind mount (np. `./data/ollama`) są rozwiązywane **na zdalnej maszynie**, więc używamy nazwanego wolumenu.
- `OLLAMA_PORT=127.0.0.1:11434`: Ollama nie ma uwierzytelniania, więc nie wystawiamy jej do internetu.

**Dostęp do API** przez tunel SSH (zostaw okno otwarte):

```bash
ssh -N -L 11434:localhost:11434 user@host
curl http://localhost:11434/api/tags
```

Jeśli lokalnie też działa Ollama na 11434, użyj innego portu lokalnego: `-L 11435:localhost:11434`.

---

## 2. Runpod (Pod z GPU)

Pod na Runpod to **jeden kontener z gotowego obrazu**. Nie ma w nim Dockera, więc `docker-compose.yml` nie jest tam używany. Wszystko, co robił Compose, robi obraz i zmienne środowiskowe.

**Krok 1: zbuduj i wypchnij obraz** do rejestru (Docker Hub, GHCR). Runpod działa na x86_64, stąd `--platform`:

```bash
docker build --platform linux/amd64 -t <uzytkownik>/sages-ollama:1 .
docker push <uzytkownik>/sages-ollama:1
```

Albo przez Compose: `OLLAMA_IMAGE=<uzytkownik>/sages-ollama:1 docker compose build && docker compose push`.

Dla prywatnego obrazu dodaj dane logowania do rejestru w Runpod (*Settings → Container Registry Auth*).

**Krok 2: utwórz Pod** (konsola Runpod → *Pods → Deploy*, albo szablon w *Templates*):

| Pole | Wartość |
|---|---|
| Container image | `<uzytkownik>/sages-ollama:1` |
| Expose HTTP ports | `11434` |
| Volume disk, mount path | np. 20 GB, `/workspace` |
| Environment variables | `OLLAMA_MODELS=/workspace/ollama/models` (modele przetrwają restart Poda) |
| | opcjonalnie `OLLAMA_PULL=qwen2.5:7b bge-m3` |

**Krok 3: API** jest pod adresem:

```
https://<pod-id>-11434.proxy.runpod.net
```

Uwaga:
- Adres proxy jest **publiczny i bez uwierzytelniania**, a Ollama też go nie ma. Każdy, kto zna URL, może używać modelu. Do danych wrażliwych (np. `pii-anonymizer`) dodaj reverse proxy z kluczem API albo łącz się przez SSH Runpoda z tunelem.
- Proxy przerywa zapytania po **100 s** (błąd `524`). Przy długich odpowiedziach używaj `"stream": true`.
- `502` zaraz po starcie oznacza zwykle, że serwer jeszcze się uruchamia. Sprawdź logi Poda.
- Zatrzymany Pod nadal płaci za volume disk. Aby zakończyć wszystkie opłaty, usuń Pod (*Terminate*).

---

## 3. Zmienne konfiguracyjne

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `OLLAMA_PULL` | `qwen2.5:1.5b bge-m3` | Modele bazowe pobierane przy starcie (oddzielone spacją). |
| `OLLAMA_DATA` | `./data/ollama` | Tylko Compose: gdzie trzymać `/root/.ollama`. |
| `OLLAMA_PORT` | `11434` | Tylko Compose: port na hoście (np. `127.0.0.1:11434`). |
| `OLLAMA_IMAGE` | `sages-ollama:latest` | Tylko Compose: nazwa obrazu do `build` i `push`. |
| `OLLAMA_MODELS` | `/root/.ollama/models` | Katalog modeli w kontenerze (na Runpod: `/workspace/...`). |

Po zmianie plików w `modelfiles/` przebuduj obraz (`--build`, a dla Runpod nowy tag i `push`).
