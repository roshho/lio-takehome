"""Catalog suggestions for an order line: exact article numbers, required specs, then semantics.

Pipeline for one organization's catalog:
1. An article number in the text (``HUD-00001``) returns that article first.
2. Explicit specs in the text (``USB-C``, ``4K``, ``512 GB``, ``i5``) must all appear in a
   candidate's description. Typing more detail therefore narrows the list.
3. Candidates are every spec-compatible article that matches the typed words (prefix match)
   or whose description embedding is close to the text's. Ranking is similarity plus small
   bonuses for word matches and for the request's vendor.

Without an OpenAI key or when the call fails, only the word matches remain and the page is
flagged ``limited``.
"""

import hashlib
import logging
import re
import uuid
from dataclasses import dataclass
from functools import lru_cache

from openai import OpenAI
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.models import Article, ArticleEmbedding

logger = logging.getLogger(__name__)

EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMENSIONS = 512  # shortened vectors are unit length and cheap to score in Python
# shortcut: tuned on the seeded catalog (noise tops out near 0.40, real matches sit at 0.44+);
# recalibrate when the catalog or embedding model changes.
MIN_SIMILARITY = 0.44
SIMILARITY_MARGIN = 0.05  # keep semantic results close to the strongest match
WORD_BONUS = 0.15
VENDOR_BONUS = 0.02
EMBED_BATCH = 128

ARTICLE_NUMBER = re.compile(r"\b[a-z]{2,}-?\d{3,}\b", re.I)
# Order matters: "kw" and "mah" must win over "k" and "w"/"ah".
SPEC = re.compile(
    r"\b(?:\d+(?:\.\d+)?\s*-?\s*(?:kw|kg|mah|gb|tb|mb|hz|mm|cm|ft|in|inch|ah|w|v|k|p)\b"
    r"|usb-?[a-c]|thunderbolt\s*\d|i[3579]|ryzen\s*\d)"
)

_vectors: dict[tuple[str, str], list[float]] = {}  # (text_hash, model) -> vector, per process


@dataclass
class Suggestions:
    items: list[Article]
    limited: bool  # True when semantic matching was unavailable


def _text_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().replace('"', " in ").replace("”", " in ")).strip()


def extract_specs(text: str) -> set[str]:
    return {re.sub(r"[\s-]+", "", m).replace("inch", "in") for m in SPEC.findall(_normalize(text))}


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", _normalize(text))


def _one_typo(a: str, b: str) -> bool:
    """True when a and b differ by one insertion, deletion, substitution or transposition."""
    if abs(len(a) - len(b)) > 1:
        return False
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    return (
        a[i + 1 :] == b[i + 1 :]  # substitution
        or a[i + 1 :] == b[i:]  # deletion
        or a[i:] == b[i + 1 :]  # insertion
        or (a[i : i + 2] == b[i : i + 2][::-1] and a[i + 2 :] == b[i + 2 :])  # transposition
    )


def _word_matches(query: str, word: str) -> bool:
    """A typed word matches a description word it prefixes, with one typo allowed once typed in full."""
    if word.startswith(query):
        return True
    return len(query) >= 5 and any(_one_typo(query, word[:n]) for n in (len(query) - 1, len(query), len(query) + 1))


def _words_match(query_words: list[str], description: str) -> bool:
    description_words = _words(description)
    return bool(query_words) and all(
        any(_word_matches(q, word) for word in description_words) for q in query_words
    )


def _embed(texts: list[str]) -> list[list[float]]:
    with OpenAI(api_key=settings.openai_api_key, timeout=10.0, max_retries=0) as client:
        response = client.embeddings.create(
            model=EMBEDDING_MODEL, input=texts, dimensions=EMBEDDING_DIMENSIONS
        )
    return [item.embedding for item in response.data]


@lru_cache(maxsize=512)
def _query_vector(text: str) -> tuple[float, ...]:
    return tuple(_embed([text])[0])


def ensure_embeddings(db: Session, descriptions: set[str]) -> dict[str, list[float]]:
    """Return a vector per description. Call with no pending writes in the session."""
    hashes = {text: _text_hash(text) for text in descriptions}
    missing = {h for h in hashes.values() if (h, EMBEDDING_MODEL) not in _vectors}
    if missing:
        for row in db.scalars(
            select(ArticleEmbedding).where(
                ArticleEmbedding.model == EMBEDDING_MODEL, ArticleEmbedding.text_hash.in_(missing)
            )
        ):
            _vectors[(row.text_hash, row.model)] = row.embedding
    # Release the catalog/example read transaction before embedding descriptions or the query.
    db.commit()
    todo = sorted(t for t, h in hashes.items() if (h, EMBEDDING_MODEL) not in _vectors)
    if todo and settings.openai_api_key:
        embedded: dict[str, list[float]] = {}
        for start in range(0, len(todo), EMBED_BATCH):
            batch = todo[start : start + EMBED_BATCH]
            embedded.update(zip(batch, _embed(batch), strict=True))
        db.add_all(
            ArticleEmbedding(text_hash=hashes[text], model=EMBEDDING_MODEL, embedding=vector)
            for text, vector in embedded.items()
        )
        try:
            db.commit()
        except IntegrityError:  # another worker stored the same rows first
            db.rollback()
        _vectors.update(
            {(hashes[text], EMBEDDING_MODEL): vector for text, vector in embedded.items()}
        )
    return {t: _vectors[(h, EMBEDDING_MODEL)] for t, h in hashes.items() if (h, EMBEDDING_MODEL) in _vectors}


def suggest_articles(
    db: Session, organization_id: uuid.UUID, text: str, vendor: str | None = None
) -> Suggestions:
    articles = list(
        db.scalars(
            select(Article)
            .where(Article.organization_id == organization_id)
            .options(joinedload(Article.supplier))
        )
    )
    numbers = {m.lower() for m in ARTICLE_NUMBER.findall(text)}
    remainder = ARTICLE_NUMBER.sub(" ", text).strip()
    exact = [a for a in articles if a.article_number.lower() in numbers]
    if not _words(remainder):
        return Suggestions(sorted(exact, key=lambda a: a.article_number), limited=False)

    specs = extract_specs(remainder)
    query_words = _words(remainder)
    candidates = [a for a in articles if specs <= extract_specs(a.description)]

    query_vector: tuple[float, ...] | None = None
    vectors: dict[str, list[float]] = {}
    if settings.openai_api_key:
        try:
            vectors = ensure_embeddings(db, {a.description for a in candidates})
            # Specs are already enforced above; embedding them would pull in unrelated items that share them.
            product_text = SPEC.sub(" ", _normalize(remainder))
            query_vector = _query_vector(product_text if _words(product_text) else _normalize(remainder))
        except Exception as exc:  # noqa: BLE001 — any provider failure degrades to word matching
            logger.warning("Embedding lookup failed (%s). Using word matching only.", type(exc).__name__)
            query_vector = None

    similarities = {
        description: sum(x * y for x, y in zip(query_vector, vector))
        for description, vector in vectors.items()
        if query_vector
    }
    cutoff = max(MIN_SIMILARITY, max(similarities.values(), default=0.0) - SIMILARITY_MARGIN)

    vendor_key = (vendor or "").strip().lower()
    scored: list[tuple[float, Article]] = []
    for a in candidates:
        words = _words_match(query_words, a.description)
        similarity = similarities.get(a.description, 0.0)
        if not words and similarity < cutoff:
            continue
        score = similarity + (WORD_BONUS if words else 0.0)
        if vendor_key and a.supplier and a.supplier.name.lower() == vendor_key:
            score += VENDOR_BONUS
        scored.append((score, a))

    scored.sort(key=lambda pair: (-pair[0], pair[1].article_number))
    ranked = list(exact) + [a for _, a in scored if a not in exact]
    return Suggestions(ranked, limited=query_vector is None)
