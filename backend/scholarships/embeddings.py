import hashlib
import logging
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from threading import Lock

from django.conf import settings
from django.db import connections

from .models import Scholarship, ScholarshipEmbedding

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
DIM = 384
RELATIONS = ("course", "branch", "state", "district", "category")
lock = Lock()


@cache
def encoder():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(MODEL, device="cpu", local_files_only=True)


def document(row):
    parts = [row.name, row.provider]
    for key in RELATIONS:
        parts.extend(sorted(o.name for o in getattr(row, key).all()))
    if row.gender:
        parts.append(row.get_gender_display())
    for key in ("pwd", "minority"):
        if getattr(row, key):
            parts.append({"pwd": "students with disabilities", "minority": "minority students"}[key])
    for key in ("maximum_family_income", "minimum_percentage", "minimum_cgpa"):
        value = getattr(row, key)
        if value is not None:
            parts.append(f"{key.replace('_', ' ')} {value}")
    return ". ".join(parts + [row.description])


def digest(text):
    return hashlib.sha256(("v1:" + text).encode()).hexdigest()


def current(row, text):
    item = getattr(row, "embedding", None)
    return bool(item and item.model_id == MODEL and item.dimension == DIM
                and item.content_hash == digest(text) and len(item.vector) == DIM * 4)


def encode(texts):
    import numpy as np

    with lock:
        model = encoder()
        tokenizer = model.tokenizer
        limit = model.max_seq_length - tokenizer.num_special_tokens_to_add(pair=False)
        chunks, ends = [], [0]
        for text in texts:
            tokens = tokenizer.encode(text, add_special_tokens=False, truncation=False)
            for i in range(0, len(tokens), limit):
                chunks.append(tokenizer.decode(tokens[i:i+limit], clean_up_tokenization_spaces=False))
            ends.append(len(chunks))
        vectors = model.encode(chunks, batch_size=16, normalize_embeddings=True,
                               show_progress_bar=False, convert_to_numpy=True)
    pooled = np.stack([vectors[i:j].mean(axis=0) for i, j in zip(ends, ends[1:])])
    return (pooled / np.linalg.norm(pooled, axis=1, keepdims=True)).astype("<f4")


def rebuild(ids=None, force=False):
    rows = Scholarship.objects.select_related("embedding").prefetch_related(*RELATIONS)
    if ids is not None:
        rows = rows.filter(pk__in=ids)
    pending = []
    for row in rows:
        text = document(row)
        if force or not current(row, text):
            pending.append((row.pk, text))
    for offset in range(0, len(pending), 32):
        batch = pending[offset:offset+32]
        vectors = encode([text for _, text in batch])
        for (pk, text), vector in zip(batch, vectors):
            if Scholarship.objects.filter(pk=pk).exists():
                ScholarshipEmbedding.objects.update_or_create(
                    scholarship_id=pk, defaults=dict(model_id=MODEL, dimension=DIM,
                    content_hash=digest(text), vector=vector.tobytes()))
    return len(pending)


worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="scholarship-index")


def refresh(ids):
    try:
        rebuild(ids)
    except Exception:
        logging.getLogger(__name__).exception(
            "Index update failed for ids=%s. Run rebuild_scholarship_embeddings.", ids
        )
    finally:
        connections.close_all()


def rank(rows, query, warnings):
    if not query or not rows:
        return rows, "structured"
    texts = [document(row) for row in rows]
    valid = [i for i, row in enumerate(rows) if current(row, texts[i])]
    similarity = {}
    if valid:
        try:
            import numpy as np
            vector = encode([query])[0]
            similarity = {i: float(np.frombuffer(rows[i].embedding.vector, dtype="<f4") @ vector)
                          for i in valid}
        except Exception:
            similarity = {}
    degraded = len(similarity) != len(rows)
    if degraded:
        warnings.append("Semantic ranking unavailable for some or all results. Keyword matching used where needed.")
    threshold = getattr(settings, "SCHOLARSHIP_MIN_SIMILARITY", 0.30)
    weight = getattr(settings, "SCHOLARSHIP_KEYWORD_WEIGHT", 0.2)
    terms = set(query.lower().split())
    scores = {}
    for i, text in enumerate(texts):
        words = text.lower()
        lexical = sum(term in words for term in terms) / len(terms)
        cosine = similarity.get(i, 0)
        if cosine >= threshold or lexical:
            scores[i] = (1 - weight) * cosine + weight * lexical
    if not scores and similarity:
        warnings.append("No sufficiently relevant text matches.")
    return [rows[i] for i in sorted(scores, key=scores.get, reverse=True)], "degraded" if degraded else "hybrid"
