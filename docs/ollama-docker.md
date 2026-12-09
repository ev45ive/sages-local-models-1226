# Lokalny model językowy: Ollama + qwen2.5:1.5b w Dockerze

Ten dokument opisuje, jak uruchomić na własnym komputerze lokalny model językowy (LLM) `qwen2.5:1.5b`, z którym rozmawia się przez HTTP API. Nie musisz znać Dockera ani Ollamy: poniżej jest wyjaśnienie pojęć, opis każdego pliku i instrukcja krok po kroku.

## Spis treści

1. [Co tu jest i jak to działa](#1-co-tu-jest-i-jak-to-działa)
2. [Słowniczek pojęć](#2-słowniczek-pojęć)
3. [Wymagania](#3-wymagania)
   - [3.1. Windows: WSL 2 dla Docker Desktop](#31-windows-wsl-2-dla-docker-desktop)
4. [Pliki w projekcie](#4-pliki-w-projekcie)
5. [Opis docker-compose.yml](#5-opis-docker-composeyml)
6. [Uruchomienie krok po kroku](#6-uruchomienie-krok-po-kroku)
7. [Jak korzystać z modelu](#7-jak-korzystać-z-modelu)
8. [Codzienne komendy](#8-codzienne-komendy)
9. [Rozwiązywanie problemów](#9-rozwiązywanie-problemów)
10. [Bezpieczeństwo](#10-bezpieczeństwo)

---

## 1. Co tu jest i jak to działa

```
 Twój kod / curl / przeglądarka
            │  HTTP, port 11434
            ▼
 ┌──────────────────────────────────────────┐
 │ kontener "ollama" (obraz sages-ollama)   │
 │ 1. serwer Ollama (stale działa)          │
 │ 2. przy starcie: pobiera modele bazowe   │
 │    i tworzy warianty z modelfiles/       │
 └──────────────┬───────────────────────────┘
                │ pliki modelu
                ▼
   ./data/ollama  (folder na Twoim dysku)
```

- **Ollama** to program, który pobiera modele językowe i udostępnia je przez HTTP API (domyślnie na porcie `11434`).
- **qwen2.5:1.5b** to mały model (1,5 mld parametrów, ok. 1 GB). Działa szybko nawet na laptopie, ale jego odpowiedzi są prostsze niż w dużych modelach.
- **Docker** uruchamia Ollamę w odizolowanym „pudełku” (kontenerze). Dzięki temu nie trzeba nic instalować w systemie poza samym Dockerem.
- **Docker Compose** opisuje w jednym pliku (`docker-compose.yml`), jakie kontenery uruchomić i jak je połączyć. Całość startuje jedną komendą.

Przebieg `docker compose up -d`:

1. Docker buduje obraz `sages-ollama` z `Dockerfile` (za pierwszym razem pobiera `ollama/ollama`, ok. 3 GB).
2. Startuje kontener `ollama`, czyli serwer.
3. Docker co 10 s sprawdza, czy serwer odpowiada (tzw. *healthcheck*).
4. Gdy serwer jest gotowy, skrypt startowy pobiera modele z `OLLAMA_PULL` (`qwen2.5:1.5b`, `bge-m3`) i tworzy z `modelfiles/` modele `agent`, `embed`, `pii-anonymizer`.
5. Modele trafiają do folderu `./data/ollama`. Przy kolejnych uruchomieniach nie są pobierane ponownie.

---

## 2. Słowniczek pojęć

| Pojęcie | Znaczenie |
|---|---|
| **Obraz** (image) | Gotowy „szablon” systemu z zainstalowanym programem, np. `ollama/ollama:latest`. Pobierany z Docker Hub. |
| **Kontener** (container) | Uruchomiona kopia obrazu. Można go zatrzymać, usunąć i stworzyć od nowa. Bez dodatkowej konfiguracji dane w środku znikają razem z nim. |
| **Docker Compose** | Narzędzie, które czyta `docker-compose.yml` i uruchamia opisane tam kontenery (tzw. *serwisy*). |
| **Mapowanie portów** | `"11434:11434"` oznacza: port 11434 na Twoim komputerze → port 11434 w kontenerze. Bez tego serwer nie byłby dostępny z zewnątrz kontenera. |
| **Bind mount** | `./data/ollama:/root/.ollama` oznacza, że folder `data/ollama` z projektu jest widoczny w kontenerze jako `/root/.ollama`. Dzięki temu pobrane modele przeżywają usunięcie kontenera. |
| **Healthcheck** | Komenda, którą Docker uruchamia cyklicznie, żeby sprawdzić, czy kontener „żyje”. |
| **Model** | Plik z wagami sieci neuronowej (tu w formacie GGUF), który Ollama ładuje do pamięci GPU lub RAM. |
| **Tag modelu** | `qwen2.5:1.5b`: przed dwukropkiem jest nazwa rodziny modeli, po nim wariant (rozmiar). Listę modeli znajdziesz na https://ollama.com/library. |

---

## 3. Wymagania

**Obowiązkowo:**
- **Docker Desktop** (Windows/macOS) albo Docker Engine z pluginem Compose (Linux). Na Windows Docker Desktop wymaga **WSL 2**. Jak go sprawdzić i zainstalować, opisuje [sekcja 3.1](#31-windows-wsl-2-dla-docker-desktop).
- Ok. **5 GB wolnego miejsca**: ok. 3 GB na obraz i 1 GB na model.
- Internet przy pierwszym uruchomieniu.

Sprawdzenie:

```bash
docker --version
docker compose version
```

Obie komendy muszą wypisać wersję. Jeśli `docker` zgłasza błąd połączenia, uruchom aplikację Docker Desktop i poczekaj, aż się włączy.

**Opcjonalnie (dla przyspieszenia przez GPU):**
- Karta **NVIDIA** z aktualnym sterownikiem. Na Windows + Docker Desktop + WSL 2 nic więcej nie trzeba instalować.
- Na Linuxie trzeba dodatkowo zainstalować **NVIDIA Container Toolkit**.
- Bez karty NVIDIA zobacz [sekcję 9: „Brak karty NVIDIA”](#brak-karty-nvidia). Model 1.5B działa wtedy na CPU, wolniej, ale używalnie.

### 3.1. Windows: WSL 2 dla Docker Desktop

**Po co to jest?** Kontenery z Ollamą to kontenery linuksowe, więc potrzebują jądra Linux. Na Windows dostarcza je **WSL 2** (*Windows Subsystem for Linux*), czyli lekka maszyna wirtualna wbudowana w system. Docker Desktop uruchamia w niej swój silnik (widoczny jako dystrybucja `docker-desktop`). Przez WSL 2 kontenery mają też dostęp do karty NVIDIA.

**Wymagania:** 64-bitowy Windows 10 (22H2) albo Windows 11 oraz włączona wirtualizacja sprzętowa w BIOS/UEFI.

#### Krok 1: sprawdź, czy wirtualizacja jest włączona

Otwórz *Menedżer zadań → Wydajność → CPU*. Pod wykresem powinno być **Wirtualizacja: Włączone** (ang. *Virtualization: Enabled*).

Jeśli jest „Wyłączone”, włącz ją w BIOS/UEFI. Opcja nazywa się zwykle **Intel VT-x** / *Intel Virtualization Technology* albo **AMD-V** / *SVM Mode*. Do BIOS-u wchodzi się klawiszem F2, F10, Del lub Esc tuż po włączeniu komputera; zależy to od producenta.

#### Krok 2: sprawdź, czy WSL jest zainstalowany

W PowerShell (zwykłym, bez uprawnień administratora):

```powershell
wsl --version     # wersja WSL i jądra; błąd lub "nieznana opcja" = brak WSL albo stara wersja
wsl --status      # domyślna wersja (powinno być 2)
wsl -l -v         # lista dystrybucji Linuxa; kolumna VERSION powinna mieć wartość 2
```

Przykładowy poprawny wynik `wsl -l -v` przy zainstalowanym Docker Desktop:

```
  NAME              STATE           VERSION
* Ubuntu            Running         2
  docker-desktop    Running         2
```

Jeśli wszystko wygląda tak jak wyżej, przejdź do kroku 5.

#### Krok 3: zainstaluj WSL

Otwórz PowerShell **jako administrator** (prawy przycisk na ikonie PowerShell → *Uruchom jako administrator*):

```powershell
wsl --install --no-distribution
```

Uruchom ponownie komputer. `--no-distribution` instaluje sam WSL, bez dodatkowego Linuxa, bo Docker Desktop tworzy sobie własną dystrybucję. Jeśli chcesz mieć też Ubuntu do pracy w terminalu, użyj samego `wsl --install`. Po restarcie Ubuntu poprosi o założenie użytkownika i hasła.

**Gdy `wsl --install` nie działa** (starsze kompilacje Windows 10), włącz składniki ręcznie i uruchom ponownie komputer:

```powershell
dism.exe /online /enable-feature /featurename:Microsoft-Windows-Subsystem-Linux /all /norestart
dism.exe /online /enable-feature /featurename:VirtualMachinePlatform /all /norestart
```

#### Krok 4: zaktualizuj WSL i ustaw wersję 2

```powershell
wsl --update
wsl --set-default-version 2
```

Jeśli masz starą dystrybucję w wersji 1 (kolumna VERSION = 1 w `wsl -l -v`), przekonwertuj ją: `wsl --set-version Ubuntu 2`.

#### Krok 5: zainstaluj i skonfiguruj Docker Desktop

1. Pobierz instalator z https://www.docker.com/products/docker-desktop/.
2. W trakcie instalacji zostaw zaznaczone **Use WSL 2 instead of Hyper-V**.
3. Po instalacji uruchom Docker Desktop i sprawdź, czy *Settings → General → Use the WSL 2 based engine* jest zaznaczone.
4. Opcjonalnie w *Settings → Resources → WSL integration* włącz integrację z Ubuntu. Wtedy komenda `docker` działa także w terminalu Ubuntu. Do tego projektu nie jest to potrzebne.

#### Krok 6: sprawdź, czy wszystko działa

```powershell
wsl -l -v                    # docker-desktop powinno mieć STATE Running i VERSION 2
docker run --rm hello-world  # powinno wypisać "Hello from Docker!"
```

#### Uruchamianie i zatrzymywanie WSL

- WSL **startuje sam**, gdy uruchamiasz Docker Desktop. Nie trzeba go włączać ręcznie.
- `wsl --shutdown` zatrzymuje wszystkie dystrybucje WSL, łącznie z silnikiem Dockera. Przydaje się po zmianie konfiguracji (patrz niżej) lub gdy coś się „zawiesi”. Potem uruchom ponownie Docker Desktop.

#### GPU w WSL

Wystarczy **sterownik NVIDIA zainstalowany w Windows**. **Nie instaluj** sterownika NVIDIA wewnątrz Linuxa w WSL, bo może to zepsuć dostęp do karty. Jeśli masz Ubuntu w WSL, kartę sprawdzisz komendą `wsl -d Ubuntu nvidia-smi`.

#### Ograniczenie pamięci i CPU (opcjonalnie)

WSL 2 domyślnie może zająć do połowy pamięci RAM komputera. Aby to zmienić, utwórz plik `.wslconfig` w katalogu użytkownika (`C:\Users\<twoja_nazwa>\.wslconfig`):

```ini
[wsl2]
memory=8GB
processors=4
```

Następnie wykonaj `wsl --shutdown` i uruchom ponownie Docker Desktop. Limit dotyczy RAM-u, nie pamięci karty graficznej. Przy modelach liczonych na CPU nie ustawiaj go za nisko.

#### Najczęstsze błędy

| Komunikat | Rozwiązanie |
|---|---|
| *WSL 2 installation is incomplete* / *WSL needs updating* | `wsl --update`, potem restart Docker Desktop. |
| *Please enable the Virtual Machine Platform Windows feature and ensure virtualization is enabled in the BIOS*, kod `0x80370102` | Włącz wirtualizację w BIOS (krok 1) i składnik `VirtualMachinePlatform` (krok 3). |
| Docker Desktop wisi na *Starting the Docker Engine...* | `wsl --shutdown`, potem uruchom ponownie Docker Desktop. Jeśli to nie pomoże: `wsl --update` i restart komputera. |
| `wsl` zwraca „nieznana opcja” dla `--version` / `--update` | Masz starą, wbudowaną wersję WSL. Zainstaluj aktualną: `wsl --install --no-distribution` (jako administrator) albo z Microsoft Store („Windows Subsystem for Linux”). |

---

## 4. Pliki w projekcie

| Ścieżka | Co to jest |
|---|---|
| `docker-compose.yml` | Definicja kontenera z serwerem Ollama. |
| `Dockerfile`, `docker/entrypoint.sh` | Własny obraz: Ollama + modelfiles + skrypt, który przy starcie pobiera modele i tworzy warianty z `modelfiles/`. |
| `.env.remote.example` | Przykładowe ustawienia dla zdalnej maszyny, patrz [deploy.md](deploy.md). |
| `modelfiles/` | Pliki Modelfile z własnymi wariantami modeli (anonimizator PII, agent, embeddingi). Wbudowane w obraz jako `/modelfiles`. Opis: [modelfiles.md](modelfiles.md). |
| `data/ollama/` | Dane Ollamy na Twoim dysku. Tworzy się sam przy pierwszym uruchomieniu. **Nie jest commitowany** (jest w `.gitignore`). |
| `data/ollama/models/` | Pobrane modele (ok. 1 GB). |
| `data/ollama/id_ed25519`, `id_ed25519.pub` | Klucze wygenerowane automatycznie przez Ollamę (służą do logowania w ollama.com). Klucz prywatny: **nie udostępniać, nie commitować**. |
| `.gitignore` | Zawiera wpis `data/`, aby modele i klucze nie trafiły do repozytorium. |

---

## 5. Opis docker-compose.yml

Kontener budowany jest z własnego obrazu (`Dockerfile`): oficjalna Ollama + wbudowane `modelfiles/` + skrypt startowy `docker/entrypoint.sh`. Ten sam obraz działa lokalnie, na zdalnej maszynie po SSH i na Runpod, patrz [deploy.md](deploy.md).

Skrypt startowy: uruchamia `ollama serve`, pobiera modele bazowe z `OLLAMA_PULL`, a potem tworzy model z każdego pliku `modelfiles/<nazwa>.Modelfile` pod nazwą `<nazwa>` (`agent`, `embed`, `pii-anonymizer`). Błąd pobierania jest tylko logowany, serwer działa dalej.

```yaml
services:
  ollama:
    build: .                                   # buduje obraz z Dockerfile
    image: ${OLLAMA_IMAGE:-sages-ollama:latest}  # nazwa obrazu (do docker compose push)
    container_name: ollama                     # stała nazwa, np. do: docker logs ollama
    ports:
      - "${OLLAMA_PORT:-11434}:11434"          # host:kontener, API na localhost:11434
    volumes:
      - ${OLLAMA_DATA:-./data/ollama}:/root/.ollama   # modele; lokalnie w folderze projektu
    environment:
      - OLLAMA_KEEP_ALIVE=24h                  # model zostaje w pamięci 24h po ostatnim użyciu
      - OLLAMA_PULL=${OLLAMA_PULL:-qwen2.5:1.5b bge-m3}  # modele bazowe pobierane przy starcie
    healthcheck:                               # jak Docker sprawdza, czy serwer już działa
      test: ["CMD", "ollama", "list"]
      interval: 10s
      timeout: 5s
      retries: 10
      start_period: 10s
    restart: unless-stopped                    # serwer sam wstaje po restarcie Dockera/komputera
    deploy:                                    # dostęp do GPU NVIDIA
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: all
              capabilities: [gpu]

volumes:
  ollama-data:                                 # używany tylko, gdy OLLAMA_DATA=ollama-data
```

Wartości `${ZMIENNA:-domyślna}` można nadpisać w pliku `.env` obok `docker-compose.yml` albo przez `--env-file`.

**Jak zmienić model?** Ustaw `OLLAMA_PULL` (np. w `.env`: `OLLAMA_PULL=qwen2.5:7b bge-m3`) i uruchom `docker compose up -d`. Po zmianie plików w `modelfiles/` uruchom `docker compose up -d --build`, bo są one wbudowane w obraz. Pamiętaj, że większe modele potrzebują więcej pamięci GPU lub RAM.

---

## 6. Uruchomienie krok po kroku

Wszystkie komendy uruchamiaj w folderze projektu (tam, gdzie leży `docker-compose.yml`).

**Krok 1: sprawdź, czy port 11434 jest wolny.** Jeśli masz już zainstalowaną Ollamę w systemie (Windows, WSL albo macOS), zajmuje ona ten sam port. Zobacz [sekcję 9: „Port 11434 zajęty”](#port-11434-zajęty).

**Krok 2: uruchom.**

```bash
docker compose up -d
```

`-d` (*detached*) uruchamia kontenery w tle. Pierwsze uruchomienie trwa kilka minut, bo pobiera obraz. Komenda kończy się, gdy serwer jest gotowy i rozpoczęło się pobieranie modelu.

**Krok 3: poczekaj na pobranie modelu (ok. 1 GB).**

```bash
docker compose logs -f ollama
```

`-f` (*follow*) wyświetla logi na bieżąco. Gdy zobaczysz `[setup] done`, naciśnij `Ctrl+C`. Spowoduje to tylko wyjście z podglądu logów, a kontenery nadal działają.

**Krok 4: sprawdź stan.**

```bash
docker compose ps -a
```

Oczekiwany wynik:
- `ollama`: `Up ... (healthy)`

**Krok 5: sprawdź, czy model jest dostępny i czy używa GPU.**

```bash
docker exec ollama ollama list     # powinno pokazać qwen2.5:1.5b
docker exec ollama ollama run qwen2.5:1.5b "Czym jest Docker? Odpowiedz jednym zdaniem."
docker exec ollama ollama ps       # kolumna PROCESSOR: "100% GPU" albo "100% CPU"
```

`docker exec ollama <komenda>` uruchamia komendę wewnątrz działającego kontenera `ollama`.

Sprawdzenie, czy Ollama wykryła GPU:

```bash
docker compose logs ollama | grep "inference compute"
```

W wyniku powinna pojawić się nazwa karty, np. `library=CUDA ... description="NVIDIA GeForce RTX 3060 Laptop GPU"`. Na Windows w PowerShell zamiast `grep` użyj `Select-String`.

---

## 7. Jak korzystać z modelu

### Tryb interaktywny (czat w terminalu)

```bash
docker exec -it ollama ollama run qwen2.5:1.5b
```

Czat kończy się komendą `/bye`.

### HTTP API: bash / Git Bash

```bash
# lista modeli
curl http://localhost:11434/api/tags

# pojedyncze zapytanie
curl http://localhost:11434/api/generate -d '{
  "model": "qwen2.5:1.5b",
  "prompt": "Wymień trzy zalety Dockera.",
  "stream": false
}'

# rozmowa (format wiadomości jak w czacie)
curl http://localhost:11434/api/chat -d '{
  "model": "qwen2.5:1.5b",
  "messages": [{"role": "user", "content": "Cześć! Kim jesteś?"}],
  "stream": false
}'
```

`"stream": false` zwraca całą odpowiedź naraz. Przy `true` (wartość domyślna) odpowiedź przychodzi kawałkami, linia po linii.

### HTTP API: PowerShell

```powershell
$body = @{ model = "qwen2.5:1.5b"; prompt = "Wymień trzy zalety Dockera."; stream = $false } | ConvertTo-Json
(Invoke-RestMethod -Uri http://localhost:11434/api/generate -Method Post -Body $body -ContentType "application/json").response
```

### API zgodne z OpenAI

Ollama udostępnia też endpoint zgodny z OpenAI: `http://localhost:11434/v1`. Dzięki temu biblioteki klienckie OpenAI (Python, JS, LangChain itp.) działają po zmianie `base_url`. Klucz API może być dowolnym tekstem, np. `"ollama"`.

```bash
curl http://localhost:11434/v1/chat/completions -H "Content-Type: application/json" -d '{
  "model": "qwen2.5:1.5b",
  "messages": [{"role": "user", "content": "Hello!"}]
}'
```

---

## 8. Codzienne komendy

| Cel | Komenda |
|---|---|
| Uruchom | `docker compose up -d` |
| Stan kontenerów | `docker compose ps -a` |
| Logi na żywo (wszystko) | `docker compose logs -f` |
| Logi serwera, ostatnie 50 linii + na żywo | `docker compose logs -f --tail 50 ollama` |
| Zatrzymaj (bez usuwania) | `docker compose stop` |
| Wznów po `stop` | `docker compose start` |
| Zatrzymaj i usuń kontenery | `docker compose down` (modele w `data/ollama` **zostają**) |
| Zaktualizuj Ollamę | `docker compose pull`, potem `docker compose up -d` |
| Dobierz inny model ręcznie | `docker exec ollama ollama pull <tag>` |
| Usuń model | `docker exec ollama ollama rm <tag>` |
| Jakie modele są załadowane do pamięci | `docker exec ollama ollama ps` |
| Usuń wszystko łącznie z modelami | `docker compose down`, potem usuń folder `data/` |

---

## 9. Rozwiązywanie problemów

### Port 11434 zajęty

**Objawy:**
- `docker compose up` kończy się błędem `port is already allocated` / `bind: address already in use`, albo
- (podstępniej) wszystko startuje, ale `curl localhost:11434/api/tags` pokazuje **inne modele** niż `docker exec ollama ollama list`, a API zwraca `model 'qwen2.5:1.5b' not found`. Oznacza to, że odpowiada inna instalacja Ollamy, np. w WSL.

**Diagnoza na Windows (PowerShell):**

```powershell
Get-NetTCPConnection -LocalPort 11434 -State Listen |
  ForEach-Object { "{0}  {1}" -f $_.LocalAddress, (Get-Process -Id $_.OwningProcess).ProcessName }
```

- `com.docker.backend` to nasz kontener (w porządku).
- `wslrelay` to Ollama zainstalowana w dystrybucji WSL (np. Ubuntu).
- `ollama` / `ollama app` to Ollama zainstalowana w Windows.

**Rozwiązanie A: wyłącz konkurencyjną Ollamę.**
- W WSL: `wsl -u root systemctl disable --now ollama`. Pobrane tam modele zostają na dysku. Ponowne włączenie: `wsl -u root systemctl enable --now ollama`.
- W Windows: zamknij Ollamę z zasobnika systemowego (ikona lamy) i wyłącz jej autostart.

**Rozwiązanie B: przenieś kontener na inny port.** W `docker-compose.yml` zmień `"11434:11434"` na np. `"11435:11434"` i używaj `http://localhost:11435`.

### Brak karty NVIDIA

Na komputerze bez GPU NVIDIA kontener `ollama` nie wystartuje (błąd typu `could not select device driver "nvidia"`). Usuń z `docker-compose.yml` cały blok `deploy:` (7 linii) i uruchom ponownie `docker compose up -d`. Model zadziała na CPU.

### GPU nie jest używane (`ollama ps` pokazuje `100% CPU`)

- Zaktualizuj sterownik NVIDIA na Windows.
- Sprawdź, czy Docker w ogóle widzi kartę: `docker run --rm --gpus all ubuntu nvidia-smi`. Powinna się wyświetlić tabelka z nazwą karty.
- Docker Desktop: *Settings → General → Use the WSL 2 based engine* musi być włączone.
- Zobacz `docker compose logs ollama` i szukaj linii z `inference compute` albo błędów zawierających `cuda`.

### W logach jest `[setup] FAILED`

Pobieranie albo tworzenie modelu się nie udało (np. brak internetu albo literówka w nazwie modelu). Serwer działa dalej. Sprawdź przyczynę i ponów:

```bash
docker compose logs ollama | grep setup
docker compose restart ollama   # skrypt startowy uruchomi się ponownie
```

### Pierwsza odpowiedź jest wolna

To normalne: model jest wtedy ładowany z dysku do pamięci. Kolejne zapytania są szybkie. `OLLAMA_KEEP_ALIVE=24h` sprawia, że model nie jest wyładowywany z pamięci przez dobę.

### Odpowiedzi modelu są słabe lub dziwne

`qwen2.5:1.5b` to bardzo mały model, dobry do testów i prostych zadań. Lepsze wyniki da większy wariant (np. `qwen2.5:7b`, ok. 4,7 GB). Potrzebuje on jednak odpowiednio więcej pamięci GPU lub RAM.

---

## 10. Bezpieczeństwo

- **API Ollamy nie ma uwierzytelniania.** Mapowanie `"11434:11434"` wystawia port na wszystkich interfejsach sieciowych komputera, więc w sieci lokalnej (np. w biurze, kawiarni) inni mogą używać Twojego modelu. Aby ograniczyć dostęp tylko do własnego komputera, zmień mapowanie na `"127.0.0.1:11434:11434"`.
- **Folder `data/` nie może trafić do repozytorium.** Zawiera duże pliki modeli oraz prywatny klucz `id_ed25519`. Jest wykluczony w `.gitignore`; nie usuwaj tego wpisu.
