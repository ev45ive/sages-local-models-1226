"""Gałąź leksykalna: pg_trgm, dopasowanie per słowo z wagą IDF.

Dlaczego per słowo: word_similarity(całe_pytanie, fragment) wymaga, żeby prawie całe pytanie
wystąpiło w tekście ("ile kosztuje bilet" vs "Cena biletu..." = 0.28). Porównanie pojedynczych
słów łapie odmianę ("bilet" vs "biletu" = 0.83), a waga IDF obniża znaczenie słów częstych.
"""

import re

import psycopg

from rag.retrieval.types import Candidate, Filters

# Krótka lista słów funkcyjnych; słowa < 3 znaków odpadają i tak.
_STOPWORDS = frozenset(
    """
    ale ani albo bez był była było być będzie czy czym dla dlaczego gdy gdzie jak jaka jaki jakie
    jakiej jakim jest jeśli kiedy kto która które który której których mają może można nad nie
    oraz pod przed przez przy się są tak też tego tej ten tym jego jej ich ile czego co
    wszystko jako lub nam ona one oni sobie tylko już jeszcze bardzo the and for with what how
    """.split()
)
_WORD = re.compile(r"\w[\w-]*\w|\w", re.UNICODE)
MAX_TERMS = 12


def query_terms(query: str) -> list[str]:
    terms: list[str] = []
    for word in _WORD.findall(query.lower()):
        if len(word) >= 3 and word not in _STOPWORDS and word not in terms:
            terms.append(word)
    return terms[:MAX_TERMS]


def trigram_search(
    conn: psycopg.Connection,
    query: str,
    filters: Filters,
    k: int,
    threshold: float,
) -> list[Candidate]:
    terms = query_terms(query)
    if not terms:
        return []
    where, params = filters.where()
    with conn.transaction():
        conn.execute("SELECT set_config('pg_trgm.word_similarity_threshold', %s, true)", (str(threshold),))
        # "<%%" to operator <% (word similarity) - %% bo psycopg używa % do parametrów.
        # Waga słowa: ln(1 + N / df), df liczone wśród fragmentów pasujących do słowa.
        rows = conn.execute(
            f"""
            WITH terms AS (SELECT unnest(%(terms)s::text[]) AS term),
            matches AS (
                SELECT t.term, c.id, word_similarity(t.term, c.content) AS sim
                FROM terms t
                JOIN chunks c ON t.term <%% c.content
                WHERE {where}
            ),
            weighted AS (
                SELECT id,
                       sim * ln(1 + (SELECT count(*) FROM chunks)::float
                                    / count(*) OVER (PARTITION BY term)) AS w
                FROM matches
            ),
            scored AS (
                SELECT id, sum(w) AS score FROM weighted GROUP BY id
                ORDER BY score DESC LIMIT %(k)s
            )
            SELECT c.id, c.document_id, c.page, c.content, c.metadata, s.score
            FROM scored s JOIN chunks c ON c.id = s.id
            ORDER BY s.score DESC, c.id
            """,
            {"terms": terms, "k": k, **params},
        ).fetchall()
    return [
        Candidate(
            chunk_id=r[0],
            document_id=r[1],
            page=r[2],
            content=r[3],
            metadata=r[4],
            trigram_rank=rank,
            trigram_score=float(r[5]),
        )
        for rank, r in enumerate(rows, start=1)
    ]
