from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import shutil
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, AsyncIterator

import requests
from dotenv import load_dotenv
from langchain_community.document_loaders import PyPDFLoader
from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from langchain_text_splitters import RecursiveCharacterTextSplitter


BACKEND_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_ROOT.parent
load_dotenv(PROJECT_ROOT / ".env", override=False)
load_dotenv(BACKEND_ROOT / ".env", override=False)
load_dotenv(PROJECT_ROOT / ".env.example", override=False)
load_dotenv(BACKEND_ROOT / ".env.example", override=False)
DEFAULT_PDF_PATH = BACKEND_ROOT / "data" / "5.2. Luat So huu tri tue sua doi.pdf"
INDEX_DIR = BACKEND_ROOT / os.getenv("FAISS_INDEX_DIR", "faiss_index_leagl_shtt")
CHUNK_SIZE = int(os.getenv("NAIVE_RAG_CHUNK_SIZE", "200"))
CHUNK_OVERLAP = int(os.getenv("NAIVE_RAG_CHUNK_OVERLAP", "50"))
TOP_K_DEFAULT = int(os.getenv("NAIVE_RAG_TOP_K", "4"))
LOCAL_EMBEDDING_DIM = int(os.getenv("LOCAL_EMBEDDING_DIM", "384"))

PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "Prefer the provided context for all document-specific claims. "
            "If the context does not contain enough information, you may answer from general knowledge, "
            "but you must clearly label that part as general knowledge and not a direct statement from the document. "
            "Do not invent citations or imply that unsupported facts came from the source text.",
        ),
        (
            "human",
            "Context:\n{context}\n\nQuestion: {question}\nAnswer:",
        ),
    ]
)


@dataclass(slots=True)
class SearchHit:
    content: str
    score: float
    metadata: dict[str, Any]

    def to_source(self) -> dict[str, Any]:
        return {
            "source": self.metadata.get("source"),
            "page": self.metadata.get("page"),
            "paragraph": self.metadata.get("paragraph"),
            "chunk_id": self.metadata.get("chunk_id"),
            "score": self.score,
            "excerpt": self.content[:280],
        }


class CloudflareEmbeddings(Embeddings):
    def __init__(
        self,
        account_id: str,
        api_token: str,
        model: str,
        dimension: int | None = None,
        batch_size: int = 16,
        timeout: int = 30,
    ):
        self.account_id = account_id
        self.api_token = api_token
        self.model = model
        self.dimension = dimension or int(os.getenv("CLOUDFLARE_EMBEDDING_DIM", "1024"))
        self.batch_size = batch_size
        self.timeout = timeout

    def _post_embeddings(self, texts: list[str]) -> list[list[float]]:
        url = f"https://api.cloudflare.com/client/v4/accounts/{self.account_id}/ai/run/{self.model}"
        headers = {
            "Authorization": f"Bearer {self.api_token}",
            "Content-Type": "application/json",
        }
        response = requests.post(
            url,
            headers=headers,
            json={"text": texts},
            timeout=self.timeout,
        )
        response.raise_for_status()

        payload = response.json()
        if isinstance(payload, dict) and payload.get("success") is False:
            raise RuntimeError(f"Cloudflare error: {payload.get('errors')}")

        result = payload.get("result", {}) if isinstance(payload, dict) else {}
        embeddings = result.get("data")
        if embeddings is None:
            raise RuntimeError("No embeddings data in the Cloudflare response.")

        if embeddings and isinstance(embeddings[0], dict) and "embedding" in embeddings[0]:
            embeddings = [item["embedding"] for item in embeddings]

        if len(embeddings) != len(texts):
            raise RuntimeError(
                f"Embedding count does not match input count. Expected {len(texts)}, got {len(embeddings)}."
            )

        return embeddings

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        output: list[list[float]] = []
        for index in range(0, len(texts), self.batch_size):
            batch = texts[index : index + self.batch_size]
            output.extend(self._post_embeddings(batch))
        return output

    def embed_query(self, text: str) -> list[float]:
        return self._post_embeddings([text])[0]


class LocalHashEmbeddings(Embeddings):
    def __init__(self, dimension: int = LOCAL_EMBEDDING_DIM):
        self.dimension = dimension

    def _encode(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        tokens = re.findall(r"\w+", text.lower())

        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            bucket = int.from_bytes(digest[:4], "big") % self.dimension
            vector[bucket] += 1.0

        norm = sum(value * value for value in vector) ** 0.5
        if norm:
            vector = [value / norm for value in vector]

        return vector

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._encode(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._encode(text)


def resolve_pdf_path(pdf_path: Path | str = DEFAULT_PDF_PATH) -> Path:
    candidate = Path(pdf_path)
    if candidate.exists():
        return candidate

    data_dir = BACKEND_ROOT / "data"
    alternatives = [
        data_dir / "5.2.+Luat+So+huu+tri+tue+sua+doi.pdf",
        data_dir / "5.2. Luat So huu tri tue sua doi.pdf",
    ]

    for alternative in alternatives:
        if alternative.exists():
            return alternative

    pdf_files = sorted(data_dir.glob("*.pdf"))
    if pdf_files:
        return pdf_files[0]

    return candidate


@lru_cache(maxsize=1)
def get_embeddings_client() -> CloudflareEmbeddings:
    account_id = os.getenv("CLOUDFLARE_ACCOUNT_ID", "")
    api_token = os.getenv("CLOUDFLARE_API_TOKEN", "")
    model = os.getenv("CLOUDFLARE_ACCOUNT_MODEL", "@cf/baai/bge-m3")

    if not account_id or not api_token:
        return LocalHashEmbeddings()

    return CloudflareEmbeddings(
        account_id=account_id,
        api_token=api_token,
        model=model,
    )


def get_embedding_profile(embeddings: Embeddings) -> dict[str, Any]:
    return {
        "embedding_backend": embeddings.__class__.__name__,
        "embedding_dim": int(getattr(embeddings, "dimension", 0) or 0),
    }


@lru_cache(maxsize=1)
def get_llm_client() -> ChatOpenAI:
    api_key = os.getenv("GROQ_API_KEY", "")
    model = os.getenv("GROQ_LLM_MODEL", "llama-3.3-70b-versatile")
    base_url = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1")

    if not api_key:
        raise RuntimeError("GROQ_API_KEY is required.")

    return ChatOpenAI(
        base_url=base_url,
        api_key=api_key,
        model=model,
        temperature=0.0,
        max_tokens=int(os.getenv("GROQ_MAX_TOKENS", "512")),
    )


def load_pdf_documents(pdf_path: Path | str = DEFAULT_PDF_PATH) -> list[Document]:
    source_path = resolve_pdf_path(pdf_path)
    loader = PyPDFLoader(str(source_path))
    documents = loader.load()

    for document in documents:
        document.metadata["source"] = source_path.name
        document.metadata["page"] = document.metadata.get("page")

    return documents


def split_documents(documents: list[Document]) -> list[Document]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        separators=["\n\n", "\n", " ", ""],
    )
    chunks = splitter.split_documents(documents)

    page_counters: defaultdict[int, int] = defaultdict(int)
    annotated_chunks: list[Document] = []

    for chunk_index, chunk in enumerate(chunks, start=1):
        metadata = dict(chunk.metadata)
        page = int(metadata.get("page") or 0)
        page_counters[page] += 1
        metadata["chunk_id"] = chunk_index
        metadata["paragraph"] = page_counters[page]
        annotated_chunks.append(
            Document(page_content=chunk.page_content, metadata=metadata)
        )

    return annotated_chunks


def build_vector_store(
    pdf_path: Path | str = DEFAULT_PDF_PATH,
    index_dir: Path | str = INDEX_DIR,
    embeddings: Embeddings | None = None,
) -> FAISS:
    source_path = resolve_pdf_path(pdf_path)
    target_dir = Path(index_dir)
    if target_dir.exists():
        shutil.rmtree(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    documents = load_pdf_documents(source_path)
    if not documents:
        raise RuntimeError(f"No text could be extracted from {source_path}.")

    chunks = split_documents(documents)
    if not chunks:
        raise RuntimeError("No chunks were generated from the source documents.")

    embeddings = embeddings or get_embeddings_client()
    store = FAISS.from_documents(chunks, embeddings)
    store.save_local(str(target_dir))
    save_manifest(target_dir, source_path, chunks, embeddings)
    _load_store_cached.cache_clear()
    return store


def save_manifest(
    index_dir: Path,
    source_path: Path,
    chunks: list[Document],
    embeddings: Embeddings,
) -> None:
    manifest = {
        "source_file": source_path.name,
        "chunk_size": CHUNK_SIZE,
        "chunk_overlap": CHUNK_OVERLAP,
        "chunk_count": len(chunks),
        "index_dir": str(index_dir),
        **get_embedding_profile(embeddings),
    }
    (index_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


@lru_cache(maxsize=1)
def _load_store_cached(index_dir: str) -> FAISS:
    return FAISS.load_local(
        index_dir,
        get_embeddings_client(),
        allow_dangerous_deserialization=True,
    )


def load_vector_store(index_dir: Path | str = INDEX_DIR) -> FAISS:
    target_dir = Path(index_dir)
    if not target_dir.exists():
        return build_vector_store(DEFAULT_PDF_PATH, target_dir)

    manifest_path = target_dir / "manifest.json"
    current_embeddings = get_embeddings_client()
    current_profile = get_embedding_profile(current_embeddings)

    if manifest_path.exists():
        try:
            saved_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            saved_manifest = {}

        if any(saved_manifest.get(key) != value for key, value in current_profile.items()):
            return build_vector_store(DEFAULT_PDF_PATH, target_dir, embeddings=current_embeddings)
    else:
        return build_vector_store(DEFAULT_PDF_PATH, target_dir, embeddings=current_embeddings)

    return _load_store_cached(str(target_dir))


def ensure_vector_store(index_dir: Path | str = INDEX_DIR) -> FAISS:
    target_dir = Path(index_dir)
    if not target_dir.exists() or not any(target_dir.iterdir()):
        return build_vector_store(DEFAULT_PDF_PATH, target_dir)
    return load_vector_store(target_dir)


def retrieve(question: str, top_k: int = TOP_K_DEFAULT) -> list[SearchHit]:
    store = ensure_vector_store()
    results = store.similarity_search_with_score(question, k=top_k)

    hits: list[SearchHit] = []
    for document, score in results:
        hits.append(
            SearchHit(
                content=document.page_content,
                score=float(score),
                metadata=dict(document.metadata),
            )
        )
    return hits


def build_context(hits: list[SearchHit]) -> str:
    parts: list[str] = []
    for position, hit in enumerate(hits, start=1):
        parts.append(
            "\n".join(
                [
                    f"[{position}] source={hit.metadata.get('source', 'unknown')} page={hit.metadata.get('page', 'unknown')} paragraph={hit.metadata.get('paragraph', 'unknown')} score={hit.score:.4f}",
                    hit.content,
                ]
            )
        )
    return "\n\n".join(parts)


async def stream_answer(question: str, top_k: int = TOP_K_DEFAULT) -> AsyncIterator[dict[str, Any]]:
    hits = await asyncio.to_thread(retrieve, question, top_k)
    context = build_context(hits)
    prompt_messages = PROMPT.format_messages(question=question, context=context)
    llm = get_llm_client()

    answer_parts: list[str] = []
    async for chunk in llm.astream(prompt_messages):
        content = getattr(chunk, "content", "")
        if content:
            answer_parts.append(content)
            yield {"type": "chunk", "content": content}

    yield {
        "type": "done",
        "answer": "".join(answer_parts).strip(),
        "sources": [hit.to_source() for hit in hits],
    }
