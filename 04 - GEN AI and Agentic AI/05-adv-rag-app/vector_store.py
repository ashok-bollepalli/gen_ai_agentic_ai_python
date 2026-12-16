"""
vector_store.py
---------------
1. INGESTION : PDFs -> clean text -> section-aware chunks -> embeddings -> Chroma DB
2. RETRIEVAL : query -> top-k similar chunks from Chroma DB

Run:  python vector_store.py      (re-ingests every PDF in the documents folder)
"""

import os
import re
from collections import Counter
from functools import lru_cache

from langchain_chroma import Chroma
from langchain_community.document_loaders import PyPDFDirectoryLoader
from langchain_core.documents import Document
from langchain_experimental.text_splitter import SemanticChunker
from langchain_ollama import OllamaEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

# ---------------- Settings ----------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DOCS_FOLDER = os.path.join(BASE_DIR, "documents")   # put your PDF files here
DB_FOLDER = os.path.join(BASE_DIR, "chroma_db")     # Chroma saves data here
COLLECTION_NAME = "pdf_docs"
EMBED_MODEL = "nomic-embed-text"                   # ollama pull nomic-embed-text

CHUNK_SIZE = 1000
CHUNK_OVERLAP = 150
MIN_CHUNK_CHARS = 50

# Numbered section headings such as "3. Updating customer details"
HEADING_RE = re.compile(r"(?m)^(\d{1,2})\.\s+([A-Z][^\n]{2,80})$")

# Sections that hold no answers (e.g. a list of sample questions). They match
# user questions very closely but only crowd out the chunks that do answer them.
EXCLUDED_SECTIONS = [re.compile(p, re.I) for p in (r"suggested retrieval questions",)]


class NomicEmbeddings(OllamaEmbeddings):
    """nomic-embed-text expects task prefixes; without them similarity is noticeably worse."""

    def embed_documents(self, texts):
        return super().embed_documents([f"search_document: {t}" for t in texts])

    def embed_query(self, text):
        return super().embed_query(f"search_query: {text}")


embeddings = NomicEmbeddings(model=EMBED_MODEL)


@lru_cache(maxsize=1)
def get_vector_store():
    """Open (or create) the Chroma collection once and reuse it."""
    return Chroma(
        collection_name=COLLECTION_NAME,
        embedding_function=embeddings,
        persist_directory=DB_FOLDER,
        collection_metadata={"hnsw:space": "cosine"},
    )


# ================= INGESTION =================

def load_pdfs():
    """Load every PDF in the documents folder (one Document per page)."""
    if not os.path.isdir(DOCS_FOLDER):
        return []
    pages = PyPDFDirectoryLoader(DOCS_FOLDER).load()
    print(f"Loaded {len(pages)} pages from '{DOCS_FOLDER}'")
    return pages


def _normalize(line):
    return re.sub(r"\d+", "#", line.strip())


def _repeated_lines(pages):
    """Lines that appear on 2+ pages of one file (running headers/footers)."""
    counts = Counter()
    for page in pages:
        counts.update({_normalize(l) for l in page.page_content.splitlines() if l.strip()})
    return {line for line, n in counts.items() if n >= 2} if len(pages) > 1 else set()


def merge_pages(pages):
    """
    Join the pages of each PDF into one text (so sections that cross a page
    break stay together), removing repeated headers/footers.
    Returns {file_name: (full_text, [(start_offset, page_number), ...])}.
    """
    by_file = {}
    for page in pages:
        by_file.setdefault(os.path.basename(page.metadata.get("source", "")), []).append(page)

    merged = {}
    for name, file_pages in by_file.items():
        file_pages.sort(key=lambda p: p.metadata.get("page", 0))
        noise = _repeated_lines(file_pages)
        text, page_starts = "", []
        for page in file_pages:
            lines = [l for l in page.page_content.splitlines() if _normalize(l) not in noise]
            page_starts.append((len(text), page.metadata.get("page", 0) + 1))  # 1-based
            text += "\n".join(lines).strip() + "\n"
        merged[name] = (text, page_starts)
    return merged


def _page_at(offset, page_starts):
    page = page_starts[0][1]
    for start, number in page_starts:
        if start <= offset:
            page = number
    return page


def split_sections(text):
    """Split on numbered headings. Returns [(title, start_offset, section_text)]."""
    matches = list(HEADING_RE.finditer(text))
    if not matches:
        return []
    sections = []
    if matches[0].start() > 0:  # document title / intro before the first heading
        sections.append(("Introduction", 0, text[: matches[0].start()]))
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        sections.append((f"{m.group(1)}. {m.group(2).strip()}", m.start(), text[m.start():end]))
    return sections


def advanced_chunking(pages):
    """
    Advanced chunking:
      Step 1 - Merge pages + strip repeated headers/footers
      Step 2 - Section-aware split on numbered headings (semantic chunking
               is used as a fallback for documents without headings)
      Step 3 - Size guard: split long sections with overlap; every sub-chunk
               is prefixed with its section title so it keeps its context
      Step 4 - Metadata: file, page, section, chunk id
    """
    size_splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    final_chunks = []

    for name, (text, page_starts) in merge_pages(pages).items():
        sections = split_sections(text)
        if not sections:  # no headings -> semantic chunking
            semantic = SemanticChunker(embeddings, breakpoint_threshold_type="percentile")
            sections, cursor = [], 0
            for piece in semantic.split_text(text):
                start = text.find(piece[:50], cursor)
                start = cursor if start < 0 else start
                sections.append(("", start, piece))
                cursor = start

        for title, sec_start, sec_text in sections:
            if any(p.search(title) for p in EXCLUDED_SECTIONS):
                continue
            cursor = 0
            for piece in size_splitter.split_text(sec_text):
                piece = re.sub(r"[ \t]*\n[ \t]*(?=[a-z(])", " ", piece).strip()  # re-join wrapped lines
                if len(piece) < MIN_CHUNK_CHARS:
                    continue
                offset = sec_text.find(piece[:30], cursor)
                cursor = max(offset, cursor)
                content = piece if (not title or piece.startswith(title)) else f"{title}\n{piece}"
                final_chunks.append(Document(
                    page_content=content,
                    metadata={
                        "source": name,
                        "page": _page_at(sec_start + max(offset, 0), page_starts),
                        "section": title,
                        "chunk_id": len(final_chunks),
                    },
                ))

    print(f"Created {len(final_chunks)} chunks")
    return final_chunks


def ingest_documents():
    """Full ingestion pipeline. Returns number of chunks stored."""
    pages = load_pdfs()
    if not pages:
        return 0

    chunks = advanced_chunking(pages)

    store = get_vector_store()
    store.reset_collection()  # start fresh, so re-ingesting does not create duplicates
    store.add_documents(chunks, ids=[f"chunk-{c.metadata['chunk_id']}" for c in chunks])
    print("Stored chunks in Chroma DB")
    return len(chunks)


# ================= RETRIEVAL =================

def retrieve(query, k=5):
    """Return the top-k most similar chunks for a query."""
    return get_vector_store().similarity_search(query, k=k)


if __name__ == "__main__":
    ingest_documents()
