"""Smoke test kontraktu API (docs/rag-api-contract.md) na działającym serwerze.

    uv run rag-api --fake          # w osobnym terminalu
    uv run python -m rag.api.smoke [--base http://127.0.0.1:8000] [--real]

--real: serwer z prawdziwym grafem; pomija testy specjalnych wiadomości FakeChatService (#error, #raise).
Tworzy i usuwa własne wątki testowe. Kod wyjścia 0 = wszystko przeszło.
"""

import argparse
import json
import sys
import uuid

import httpx

FAILURES: list[str] = []


def check(cond: bool, label: str, detail: object = "") -> None:
    print(f"  {'OK  ' if cond else 'FAIL'} {label}" + (f"  ({detail})" if not cond and detail else ""))
    if not cond:
        FAILURES.append(label)


def read_sse(client: httpx.Client, thread_id: str, message: str, filters: dict | None = None) -> list[dict]:
    """Parser SSE: event:/data:, puste linie kończą zdarzenie, linie ':' (ping) ignorowane."""
    events: list[dict] = []
    event_name, data_lines = None, []
    body = {"message": message, **({"filters": filters} if filters else {})}
    with client.stream("POST", f"/api/threads/{thread_id}/chat", json=body, timeout=300) as resp:
        if resp.status_code != 200:
            resp.read()
            return [{"type": "_http", "status": resp.status_code, "body": resp.text}]
        assert resp.headers["content-type"].startswith("text/event-stream")
        for line in resp.iter_lines():
            if line.startswith(":"):
                continue
            if line == "":
                if data_lines:
                    payload = json.loads("\n".join(data_lines))
                    assert payload.get("type") == event_name, (event_name, payload)
                    events.append(payload)
                event_name, data_lines = None, []
            elif line.startswith("event:"):
                event_name = line[6:].strip()
            elif line.startswith("data:"):
                data_lines.append(line[5:].lstrip())
    return events


def check_order(events: list[dict]) -> None:
    types = [e["type"] for e in events]
    check(types[-1:] == ["done"], "stream kończy się done", types[-3:])
    check(types.count("sources") == 1, "dokładnie jedno sources", types)
    if "sources" in types:
        i_src = types.index("sources")
        check(all(t == "status" for t in types[:i_src]), "przed sources tylko status", types[:i_src])
        after = events[i_src + 1]
        check(after == {"type": "status", "stage": "generate"}, "po sources status(generate)", after)
        tokens = types[i_src + 2 : -1]
        check(len(tokens) > 0 and set(tokens) == {"token"}, "potem tylko token*", set(tokens))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--real", action="store_true", help="serwer z prawdziwym grafem")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    missing = str(uuid.uuid4())
    created: list[str] = []
    with httpx.Client(base_url=args.base, timeout=30) as c:
        print("health / facets")
        r = c.get("/api/health")
        check(r.status_code == 200, "GET /health 200", r.status_code)
        h = r.json()
        check(h["status"] in ("ok", "degraded") and h["db"] is True, "health: db=true", h)
        print(f"       {h}")
        r = c.get("/api/documents/facets")
        f = r.json()
        check(r.status_code == 200 and set(f) == {"sources", "categories"}, "GET /facets kształt", f)
        check(
            all(set(s) == {"source", "filename", "category", "title"} for s in f["sources"]),
            "facets.sources pola",
        )
        print(f"       sources={[s['source'] for s in f['sources']]} categories={f['categories']}")

        print("threads CRUD")
        r = c.post("/api/threads")
        check(r.status_code == 201, "POST /threads bez body -> 201", r.status_code)
        t1 = r.json()
        created.append(t1["id"])
        check(
            set(t1) == {"id", "title", "archived", "created_at", "updated_at"} and t1["title"] is None,
            "Thread pola, title=null",
            t1,
        )
        r = c.post("/api/threads", json={"id": t1["id"], "title": "inny"})
        check(r.status_code == 200 and r.json()["title"] is None, "POST istniejące id -> 200 bez zmian")
        own_id = str(uuid.uuid4())
        r = c.post("/api/threads", json={"id": own_id, "title": "Mój wątek"})
        check(r.status_code == 201 and r.json()["id"] == own_id, "POST z własnym id -> 201")
        created.append(own_id)

        ids = [t["id"] for t in c.get("/api/threads").json()]
        check(t1["id"] in ids and own_id in ids, "GET /threads zawiera nowe wątki")
        check(ids.index(own_id) < ids.index(t1["id"]), "sortowanie po updated_at malejąco")
        check(c.get(f"/api/threads/{t1['id']}").json()["id"] == t1["id"], "GET /threads/{id}")

        r = c.patch(f"/api/threads/{own_id}", json={"archived": True})
        check(r.status_code == 200 and r.json()["archived"] is True, "PATCH archived=true")
        check(own_id not in [t["id"] for t in c.get("/api/threads").json()], "zarchiwizowany znika z listy")
        arch = [t["id"] for t in c.get("/api/threads", params={"archived": "true"}).json()]
        check(own_id in arch, "?archived=true pokazuje zarchiwizowany")
        r = c.patch(f"/api/threads/{own_id}", json={"title": "Nowy tytuł", "archived": False})
        check(r.json()["title"] == "Nowy tytuł" and not r.json()["archived"], "PATCH title + archived=false")

        print("chat SSE")
        question = "Jak uruchomić Ollamę w Dockerze? " * 3
        events = read_sse(c, t1["id"], question, {"sources": [], "categories": ["szkolenie"]})
        labels = [e["type"] + (f"({e['stage']})" if "stage" in e else "") for e in events]
        print(f"       zdarzenia: {labels}")
        check_order(events)
        src_ev = next((e for e in events if e["type"] == "sources"), None)
        if src_ev and src_ev["sources"]:
            check(
                {"n", "chunk_id", "document_id", "source", "filename", "category", "title", "page",
                 "snippet", "score"} == set(src_ev["sources"][0]),
                "Source pola",
            )  # fmt: skip
            check("applied_filters" in src_ev, "sources.applied_filters")
        answer = "".join(e["text"] for e in events if e["type"] == "token")
        print(f"       odpowiedź: {answer[:160]!r}")
        t1_after = c.get(f"/api/threads/{t1['id']}").json()
        check(t1_after["title"] is not None and len(t1_after["title"]) <= 60, "title z 1. wiadomości (<=60)")
        print(f"       title: {t1_after['title']!r}")
        check(t1_after["updated_at"] > t1["updated_at"], "updated_at zaktualizowany")

        r = c.get(f"/api/threads/{t1['id']}/messages")
        msgs = r.json()
        check(
            r.status_code == 200 and [m["role"] for m in msgs] == ["user", "assistant"],
            "messages: user+assistant",
        )
        if len(msgs) == 2:
            check(set(msgs[1]) == {"id", "role", "content", "sources"}, "ChatMessage pola")
            check(msgs[1]["content"] == answer, "treść assistant = złożone tokeny")
            done = events[-1]
            check(msgs[1]["id"] == done.get("message_id"), "id assistant = done.message_id", msgs[1]["id"])
        check(c.get(f"/api/threads/{own_id}/messages").json() == [], "messages pustego wątku = []")

        if not args.real:
            print("ścieżki błędów (FakeChatService)")
            ev = read_sse(c, own_id, "#error test")
            check(
                ev[-1]["type"] == "error" and ev[-1]["stage"] == "retrieve", "ErrorEvent z serwisu", ev[-1:]
            )
            ev = read_sse(c, own_id, "#raise test")
            check(
                ev[-1]["type"] == "error" and "Błąd serwera" in ev[-1]["message"], "wyjątek -> error", ev[-1:]
            )
            ev = read_sse(c, own_id, "#empty")
            src = next(e for e in ev if e["type"] == "sources")
            check(src["sources"] == [] and ev[-1]["type"] == "done", "puste sources -> done")

        print("rozłączenie klienta")
        with c.stream("POST", f"/api/threads/{own_id}/chat", json={"message": "przerwij mnie"}) as resp:
            for line in resp.iter_lines():
                if line.startswith("event:"):
                    break  # zamykamy po pierwszym zdarzeniu
        check(c.get("/api/health").status_code == 200, "serwer działa po rozłączeniu")

        print("404 / 422")
        check(c.get(f"/api/threads/{missing}").status_code == 404, "GET brak -> 404")
        check(c.patch(f"/api/threads/{missing}", json={"title": "x"}).status_code == 404, "PATCH brak -> 404")
        check(c.delete(f"/api/threads/{missing}").status_code == 404, "DELETE brak -> 404")
        check(c.get(f"/api/threads/{missing}/messages").status_code == 404, "messages brak -> 404")
        ev = read_sse(c, missing, "pytanie")
        check(ev[0].get("status") == 404, "chat brak -> 404", ev[0])
        ev = read_sse(c, own_id, "   ")
        check(ev[0].get("status") == 422, "chat pusta wiadomość -> 422", ev[0])
        r = c.get("/api/threads/nie-uuid")
        check(r.status_code == 422, "niepoprawne UUID -> 422", r.status_code)
        check("detail" in c.get(f"/api/threads/{missing}").json(), "błąd w formacie {detail}")

        print("DELETE")
        for tid in created:
            r = c.delete(f"/api/threads/{tid}")
            check(r.status_code == 204, f"DELETE {tid[:8]} -> 204", r.status_code)
            check(c.get(f"/api/threads/{tid}").status_code == 404, f"po DELETE {tid[:8]} -> 404")
        check(c.get(f"/api/threads/{t1['id']}/messages").status_code == 404, "messages usuniętego -> 404")

    print(f"\n{'WSZYSTKO OK' if not FAILURES else f'BŁĘDY: {len(FAILURES)}'}")
    for f in FAILURES:
        print(f"  - {f}")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
