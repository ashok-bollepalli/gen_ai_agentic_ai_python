"""
vector_store.py
---------------
1. INGESTION : PDFs  ->  advanced chunks  ->  embeddings  ->  Chroma DB
2. RETRIEVAL : query ->  top-k similar chunks from Chroma DB
"""

import os

from langchain_community.document_loaders import PyPDFDirectoryLoader
from langchain_experimental.text_splitter import SemanticChunker
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_ollama import OllamaEmbeddings
from langchain_chroma import Chroma

# ---------------- Settings ----------------
DOCS_FOLDER = "documents"          # put your 2 PDF files here
DB_FOLDER = "chroma_db"            # Chroma saves data here
COLLECTION_NAME = "pdf_docs"
EMBED_MODEL = "nomic-embed-text"   # ollama pull nomic-embed-text

embeddings = OllamaEmbeddings(model=EMBED_MODEL)


def get_vector_store():
    """Open (or create) the Chroma collection."""
    return Chroma(
        collection_name=COLLECTION_NAME,
        embedding_function=embeddings,
        persist_directory=DB_FOLDER,
    )


# ================= INGESTION =================

def load_pdfs():
    """Load every PDF in the documents folder (one Document per page)."""
    loader = PyPDFDirectoryLoader(DOCS_FOLDER)
    pages = loader.load()
    print(f"Loaded {len(pages)} pages from '{DOCS_FOLDER}'")
    return pages


def advanced_chunking(pages):
    """
    Advanced chunking in 3 steps:
      Step 1 - Semantic chunking : split where the MEANING changes
      Step 2 - Size guard        : split chunks that are still too big (with overlap)
      Step 3 - Metadata          : add file name, page and chunk id to every chunk
    """
    # Step 1: semantic chunking (uses embeddings to find topic changes)
    semantic_splitter = SemanticChunker(embeddings, breakpoint_threshold_type="percentile")
    semantic_chunks = semantic_splitter.split_documents(pages)

    # Step 2: keep every chunk under ~1000 characters, 150 overlap
    size_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=150,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    chunks = size_splitter.split_documents(semantic_chunks)

    # Step 3: clean text + add metadata, drop tiny useless chunks
    final_chunks = []
    for chunk in chunks:
        chunk.page_content = chunk.page_content.strip()
        if len(chunk.page_content) < 50:
            continue
        chunk.metadata["source"] = os.path.basename(chunk.metadata.get("source", ""))
        chunk.metadata["page"] = chunk.metadata.get("page", 0) + 1   # 1-based page number
        chunk.metadata["chunk_id"] = len(final_chunks)
        final_chunks.append(chunk)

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

def retrieve(query, k=8):
    """Return the top-k most similar chunks for a query."""
    store = get_vector_store()
    return store.similarity_search(query, k=k)


if __name__ == "__main__":
    # Run:  python vector_store.py   -> ingests PDFs from the documents folder
    ingest_documents()
