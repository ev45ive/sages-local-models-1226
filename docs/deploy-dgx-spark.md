# Wdrożenie na zdalny DGX Spark przez NVIDIA Sync

Ten dokument opisuje uruchomienie naszego kontenera Ollama na **DGX Spark** i dostęp do API z laptopa przez **NVIDIA Sync**. Ogólny opis obrazu i innych celów (zwykły serwer po SSH, Runpod): [deploy.md](deploy.md).

Źródła: [NVIDIA Sync: Getting Started](https://docs.nvidia.com/sync/latest/getting-started.html), [Connections](https://docs.nvidia.com/sync/latest/connections.html), [Applications](https://docs.nvidia.com/sync/latest/applications.html), [playbook „Connect to your Spark”](https://build.nvidia.com/spark/connect-to-your-spark/sync).

```
 laptop (Windows)                                  DGX Spark
 ┌─────────────────────────────┐    SSH     ┌──────────────────────────────┐
 │ docker --context spark ...  │──────────▶│ Docker: kontener "ollama"     │
 │ NVIDIA Sync (tunel SSH)     │◀─────────▶│ 127.0.0.1:11434 + GPU         │
 │ http://localhost:11434      │            │ wolumen ollama-data (modele) │
 └─────────────────────────────┘            └──────────────────────────────┘
```

Podział ról:
- **NVIDIA Sync** konfiguruje logowanie kluczem SSH, dodaje użytkownika do grupy `docker` i trzyma tunel (port forwarding) do API.
- **`docker context`** wysyła projekt przez SSH, a obraz budowany jest na Sparku. Ten sam `docker-compose.yml` co lokalnie.

> DGX Spark ma procesor ARM (arm64). Obraz bazowy `ollama/ollama` jest dostępny dla `amd64` i `arm64`, a budowanie odbywa się na samym Sparku, więc nie trzeba podawać `--platform`.

---

## 1. Instalacja NVIDIA Sync (Windows)

1. Pobierz instalator z [playbooka](https://build.nvidia.com/spark/connect-to-your-spark/sync).
2. Uruchom plik `.exe` i zaakceptuj licencję (*Let's Get Started → Agree*).
3. Wybierz aplikacje (IDE), które Sync ma uruchamiać, i kliknij *Next*. Sync zacznie szukać Sparka w sieci.

## 2. Dodanie Sparka

1. Wybierz znalezione urządzenie (nazwa mDNS w stylu `spark-abcd.local`) albo *Add a device manually*. Jeśli sieć blokuje mDNS, podaj adres IP.
2. Wypełnij: *Name* (dowolna), *Hostname or IP*, *Port* (zwykle `22`), *Username*, *Password*. Hasło jest używane tylko do jednorazowej konfiguracji klucza SSH.
3. Kliknij *Add*.
4. Na pytanie **„Configure Docker Group?”** wybierz **Confirm**. Bez tego każda komenda `docker` na Sparku wymaga `sudo`, a `docker context` z laptopa nie zadziała. Uwaga: członkostwo w grupie `docker` daje w praktyce uprawnienia roota.
5. *Get Started* nawiązuje połączenie. W pasku zadań pojawi się Sync z aplikacjami *Terminal*, *DGX Dashboard*, *Resource Monitor*.

Sync tworzy **alias SSH** do Sparka. Dokumentacja nie podaje jego nazwy, więc sprawdź ją w PowerShell:

```powershell
Select-String -Path $HOME\.ssh\config -Pattern '^Host '
```

Test (w miejsce `<alias>` wstaw znalezioną nazwę):

```powershell
ssh <alias> "hostname; docker version --format '{{.Server.Version}}'; nvidia-smi -L"
```

Oczekiwany wynik: nazwa Sparka, wersja Dockera i linia z GPU. Brak pytania o hasło oznacza, że klucz działa.

> Jeśli aliasu nie ma w `~/.ssh/config`, możesz użyć `user@spark-abcd.local` (albo IP). Wtedy ssh zapyta o hasło przy każdym połączeniu, chyba że dodasz własny klucz do `~/.ssh/authorized_keys` na Sparku.

## 3. Wdrożenie kontenera

Jednorazowo na laptopie, w folderze projektu:

```powershell
docker context create spark --docker "host=ssh://<alias>"
Copy-Item .env.remote.example .env.remote
```

`.env.remote` ustawia nazwany wolumen na modele (`OLLAMA_DATA=ollama-data`) i port tylko na `127.0.0.1` Sparka, więc API nie jest wystawione w sieci.

Wdrożenie i każda aktualizacja (np. po zmianie `modelfiles/`):

```powershell
docker --context spark compose --env-file .env.remote up -d --build
docker --context spark compose logs -f ollama     # czekaj na "[setup] done", potem Ctrl+C
```

Pierwsze uruchomienie pobiera obraz Ollamy (ok. 3 GB) oraz modele z `OLLAMA_PULL`.

Sprawdzenie, czy model używa GPU:

```powershell
docker --context spark exec ollama ollama ps
```

## 4. Dostęp do API przez Sync (Custom app)

Custom app w Sync przekierowuje port lokalny na ten sam port na Sparku, dopóki aplikacja działa w Sync albo Sync się nie rozłączy.

1. Połącz się ze Sparkiem w Sync.
2. *Settings → Custom → Add New*.
3. W oknie *Add Custom*:
   - Name: `Ollama`
   - Port: `11434`
   - Launch Script:
     ```bash
     docker logs -f --tail 20 ollama
     ```
   - *Auto open in browser* i *Launch in Terminal* zostaw puste (uruchomienie w tle).
4. Kliknij *Add*, a potem w głównym oknie Sync w sekcji *Custom* kliknij **Ollama**.

Skrypt tylko podgląda logi, a kontener działa niezależnie od niego. Skrypt istnieje, żeby Sync trzymał tunel. Logi skryptu są na Sparku w `~/.config/NVIDIA/Sync/logs/scripts/port-11434.out`.

Test z laptopa:

```powershell
curl http://localhost:11434/api/tags
```

Zatrzymanie tunelu: kliknij *x* przy aplikacji w oknie Sync. Kontener nadal działa na Sparku.

> **Port 11434 zajęty na laptopie** (np. działa lokalna Ollama): Sync pokaże błąd konfliktu portu. Zatrzymaj lokalną Ollamę (`docker compose stop`) albo użyj innego portu po obu stronach: w `.env.remote` ustaw `OLLAMA_PORT=127.0.0.1:11435`, wdróż ponownie i w Sync podaj port `11435`. API będzie pod `http://localhost:11435`.

Bez Sync to samo daje zwykły tunel SSH: `ssh -N -L 11434:localhost:11434 <alias>`.

## 5. Obsługa

| Zadanie | Komenda (na laptopie) |
|---|---|
| Stan | `docker --context spark compose ps` |
| Logi | `docker --context spark compose logs -f --tail 50 ollama` |
| Lista modeli | `docker --context spark exec ollama ollama list` |
| Restart (ponownie uruchamia pobieranie i tworzenie modeli) | `docker --context spark compose restart ollama` |
| Zatrzymanie i usunięcie kontenera (modele zostają w wolumenie) | `docker --context spark compose --env-file .env.remote down` |
| Usunięcie także modeli | `docker --context spark compose --env-file .env.remote down -v` |
| Terminal na Sparku | *Terminal* w Sync albo `ssh <alias>` |

Kontener ma `restart: unless-stopped`, więc sam wstaje po restarcie Sparka. Tunel trzeba ponownie włączyć w Sync.

## 6. Większe modele

Spark ma dużo pamięci współdzielonej między CPU i GPU, więc można użyć większych modeli niż `qwen2.5:1.5b`. W `.env.remote`:

```
OLLAMA_PULL=qwen2.5:32b bge-m3
```

Modele z `modelfiles/` (`agent`, `pii-anonymizer`) dalej bazują na `qwen2.5:1.5b` (linia `FROM`). Aby użyć większego modelu, zmień `FROM` w danym pliku i wdróż ponownie z `--build`.

## 7. Problemy

- **`docker --context spark ...` pyta o hasło albo kończy się `permission denied`**: alias nie używa klucza albo użytkownik nie jest w grupie `docker`. Sprawdź `ssh <alias> docker ps`. Grupę dodasz na Sparku: `sudo usermod -aG docker $USER`, potem wyloguj się i zaloguj ponownie.
- **`could not select device driver "nvidia"`**: na Sparku brakuje NVIDIA Container Toolkit. Sprawdź `ssh <alias> docker run --rm --gpus all ubuntu nvidia-smi`.
- **`curl` do `localhost:11434` nie odpowiada**: sprawdź, czy custom app *Ollama* jest uruchomiona w Sync i czy kontener jest `healthy` (`docker --context spark compose ps`).
- **Sync nie znajduje Sparka**: sieć blokuje mDNS. Dodaj urządzenie ręcznie po IP. Dostęp spoza sieci lokalnej wymaga Tailscale (patrz dokumentacja Sync).
