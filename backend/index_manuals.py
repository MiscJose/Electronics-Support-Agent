"""Index product manuals into manual_sections.

The backend fills in missing products when it starts. After editing a manual, rebuild it by hand:

    docker compose run --build --rm backend python index_manuals.py
"""
import os
from pathlib import Path

import psycopg2
from langchain_openai import OpenAIEmbeddings

from config import EMBEDDING_MODEL, EMBEDDING_DIMENSIONS, MODEL_TIMEOUT_SECONDS

MANUALS_DIR = Path(__file__).parent / "manuals"


def split_sections(text):
    """Split at '## ' headings. Text before the first '##' (the title) is dropped."""
    sections = []
    heading, lines = None, []
    for line in text.splitlines():
        if line.startswith("## "):
            if heading is not None:
                sections.append((heading, "\n".join(lines).strip()))
            heading, lines = line[3:].strip(), []
        elif heading is not None:
            lines.append(line)
    if heading is not None:
        sections.append((heading, "\n".join(lines).strip()))
    return sections


def to_vector_literal(vector):
    return "[" + ",".join(str(x) for x in vector) + "]"


def main(only_missing=False):
    """Index every manual. With only_missing, leave products that already have sections alone."""
    embedder = None
    conn = psycopg2.connect(os.getenv("DATABASE_URL"))
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT product_id, name, manual_file FROM products ORDER BY product_id")
            products = cur.fetchall()
            cur.execute("SELECT DISTINCT product_id FROM manual_sections")
            indexed = {row[0] for row in cur.fetchall()}

        for product_id, name, manual_file in products:
            if only_missing and product_id in indexed:
                continue
            path = MANUALS_DIR / manual_file
            if not path.exists():
                print(f"skip   {name}: {manual_file} not found", flush=True)
                continue
            sections = split_sections(path.read_text(encoding="utf-8"))
            if not sections:
                print(f"skip   {name}: no '##' sections in {manual_file}", flush=True)
                continue

            # Built only when there is something to embed, so a normal start needs no API call.
            embedder = embedder or OpenAIEmbeddings(
                model=EMBEDDING_MODEL, dimensions=EMBEDDING_DIMENSIONS, timeout=MODEL_TIMEOUT_SECONDS)
            # Embed first: an API error leaves the existing rows untouched.
            vectors = embedder.embed_documents([f"{h}\n\n{c}" for h, c in sections])
            for v in vectors:
                if len(v) != EMBEDDING_DIMENSIONS:
                    raise ValueError(f"expected {EMBEDDING_DIMENSIONS} dimensions, got {len(v)}")

            with conn:  # one transaction per product
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM manual_sections WHERE product_id = %s", (product_id,))
                    for (heading, content), vector in zip(sections, vectors):
                        cur.execute(
                            "INSERT INTO manual_sections (product_id, file, heading, content, embedding) "
                            "VALUES (%s, %s, %s, %s, %s::vector)",
                            (product_id, manual_file, heading, content, to_vector_literal(vector)),
                        )
            print(f"index  {name}: {len(sections)} sections", flush=True)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
