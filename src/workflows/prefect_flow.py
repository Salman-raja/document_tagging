# prefect_pipeline.py
import os
import sys
import time
from uuid import uuid4
from datetime import datetime
from typing import Dict, Any, List, Optional

from pydantic import BaseModel
from dotenv import load_dotenv

# Prefect
from prefect import task, flow, get_run_logger
from prefect.futures import wait, PrefectFuture

# Add project root to path so imports work when running this file directly
# Get the project root (2 levels up from this file: src/workflows/prefect_flow.py -> DOCUMENT_TAGGING_MODULE/)
project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

# Import your existing components / core
from src.components.text_extraction import DocumentExtractor
from src.components.llm_tagging import LLMProvider, Prompts, DocumentTagger
from src.components.chunking import DocumentChunker
from src.components.vectorization import EmbeddingGenerator
from src.core import QdrantManager, QdrantConfig, get_db_session, Document

load_dotenv()

# --- Global singletons (reuse existing objects) ---
EXTRACTOR = DocumentExtractor(output_format="html")
TAGGER = DocumentTagger(
    provider=LLMProvider.OPENAI,
    model_name=os.getenv("LLM_MODEL", "gpt-4o-mini"),
    prompts=Prompts
)
CHUNKER = DocumentChunker(
    chunk_size=int(os.getenv("CHUNK_SIZE", 1000)),
    chunk_overlap=int(os.getenv("CHUNK_OVERLAP", 200)),
    sentence_chunking=False,
    separators=None
)
VECTORIZER = EmbeddingGenerator(
    model=os.getenv("EMBEDDING_MODEL", "text-embedding-3-small"),
    api_key=os.getenv("OPENAI_API_KEY")
)
QDRANT_CONFIG = QdrantConfig(
    host=os.getenv("QDRANT_HOST", "localhost"),
    port=int(os.getenv("QDRANT_PORT", 6333)),
    vector_size=int(os.getenv("VECTOR_SIZE", 1536))
)
QDRANT_MANAGER = QdrantManager(QDRANT_CONFIG)

RECREATE_QDRANT = os.getenv("RECREATE_QDRANT", "false").lower() in ("1", "true", "yes")


# --- Pydantic result model (like your PipelineResult) ---
class PipelineResult(BaseModel):
    success: bool
    document_id: str
    stages_completed: List[str]
    metadata: Dict[str, Any]
    error: Optional[str] = None


# -------------------------
# Prefect tasks
# -------------------------
@task
def extract_text_task(file_path: str) -> str:
    logger = get_run_logger()
    t0 = time.time()
    
    logger.info("Starting text extraction for %s", file_path)
    content = EXTRACTOR.extract(file_path)
    extracted_text = EXTRACTOR.get_structured_content(content)
    elapsed = time.time() - t0
    logger.info("Extraction done (%.2fs), len=%d", elapsed, len(extracted_text or ""))
    if not extracted_text or len(extracted_text.strip()) < 10:
        raise ValueError("Extracted text is empty or too short")
    return extracted_text


@task
async def llm_tagging_task(extracted_text: str):
    logger = get_run_logger()
    t0 = time.time()
    logger.info("Starting LLM tagging")
    tags = await TAGGER.document_tagging(text_chunk=extracted_text)
    elapsed = time.time() - t0
    logger.info("Tagging done (%.2fs). Domain=%s, Primary=%s", elapsed, getattr(tags, "domain", None), getattr(tags, "primary_tag", None))
    return tags


@task
def save_partial_postgres_task(
    document_id: str,
    file_path: str,
    file_type: str,
    file_size_bytes: int,
    space_id: str,
    user_id: str,
    extracted_text: str,
) -> None:
    """
    Create or update a partial document record after extraction.
    """
    logger = get_run_logger()
    now = datetime.utcnow()
    logger.info("Saving partial document record to Postgres: %s", document_id)
    with get_db_session() as session:
        # Try to fetch existing record
        existing = session.query(Document).filter(Document.document_id == document_id).one_or_none()
        if existing:
            existing.file_path = file_path
            existing.file_type = file_type
            existing.file_size_bytes = file_size_bytes
            existing.space_id = space_id
            existing.extracted_text = extracted_text
            existing.updated_at = now
            existing.status = "extracted"
            session.add(existing)
        else:
            doc = Document(
                document_id=document_id,
                doc_title=os.path.basename(file_path),
                file_path=file_path,
                file_type=file_type,
                file_size_bytes=file_size_bytes,
                space_id=space_id,
                user_id=user_id,
                extracted_text=extracted_text,
                created_at=now,
                updated_at=now
                
            )
            session.add(doc)
        session.commit()
    logger.info("Partial record saved")


@task
def save_tags_postgres_task(document_id: str, tags) -> None:
    logger = get_run_logger()
    logger.info("Updating Postgres with tags for %s", document_id)
    with get_db_session() as session:
        existing = session.query(Document).filter(Document.document_id == document_id).one_or_none()
        if not existing:
            raise RuntimeError("Document row not found when saving tags")
        existing.domain = getattr(tags, "domain", None)
        existing.primary_tag = getattr(tags, "primary_tag", None)
        existing.secondary_tags = getattr(tags, "secondary_tags", None)
        existing.keywords = getattr(tags, "keywords", None)
        existing.updated_at = datetime.utcnow()
        existing.status = "tagged"
        session.add(existing)
        session.commit()
    logger.info("Tags saved to Postgres")


@task
def chunk_text_task(extracted_text: str, document_id: str, domain: str = None, primary_tag: str = None, space_id: str = None, user_id: str = None, doc_title: str = None, secondary_tags: dict = None):
    logger = get_run_logger()
    logger.info("Chunking text for document %s", document_id)
    t0 = time.time()
    chunk_result = CHUNKER.chunk(
        text=extracted_text,
        document_id=document_id,
        domain=domain,
        primary_tag=primary_tag,
        space_id=space_id,
        user_id=user_id,
        doc_title=doc_title,
        secondary_tags=secondary_tags or {}
    )
    logger.info("Chunking done in %.2fs - %d chunks", time.time() - t0, chunk_result.chunk_count)
    return chunk_result


@task
def vectorize_task(chunks, document_id: str):
    logger = get_run_logger()
    logger.info("Vectorizing %d chunks for document %s", len(chunks), document_id if document_id else "<no-id>")
    t0 = time.time()
    chunk_embeddings = VECTORIZER.vectorize_document(chunks=chunks, document_id=document_id)
    logger.info("Vectorization done in %.2fs - total chunks: %d", time.time() - t0, chunk_embeddings.total_chunks)
    return chunk_embeddings


@task
def save_qdrant_task(chunk_embeddings, document_id: str, tags, space_id: str, user_id: str, doc_title: str = None):
    logger = get_run_logger()
    logger.info("Saving embeddings to Qdrant for %s", document_id)
    # Prepare chunk points
    chunk_points = []
    for chunk_emb in chunk_embeddings.chunk_embeddings:
        payload = {
            "document_id": document_id,
            "chunk_index": chunk_emb.chunk_index,
            "chunk_text": chunk_emb.chunk_text,
            "domain": getattr(tags, "domain", None),
            "primary_tag": getattr(tags, "primary_tag", None),
            "space_id": space_id,
            "user_id": user_id,
            "doc_title": doc_title or "",
            "secondary_tags": getattr(tags, "secondary_tags", None)
        }
        chunk_points.append({
            "id": f"{document_id}",
            "vector": chunk_emb.embedding,
            "payload": payload
        })

    # Create collection if needed
    QDRANT_MANAGER.create_collections(recreate=RECREATE_QDRANT)
    QDRANT_MANAGER.insert_chunk_embeddings(chunk_points)

    # insert aggregate embedding
    aggregate_payload = {
        "document_id": document_id,
        "doc_title": doc_title or "",
        "domain": getattr(tags, "domain", None),
        "primary_tag": getattr(tags, "primary_tag", None),
        "space_id": space_id,
        "user_id": user_id,
        "secondary_tags": getattr(tags, "secondary_tags", None),
        "chunk_count": chunk_embeddings.total_chunks,
        
    }
    QDRANT_MANAGER.insert_aggregate_embedding(
        document_id=document_id,
        vector=chunk_embeddings.aggregate_embedding,
        payload=aggregate_payload
    )

    # Update Postgres with qdrant pointer / status
    with get_db_session() as session:
        existing = session.query(Document).filter(Document.document_id == document_id).one_or_none()
        if existing:
            existing.embedding_vector_id = f"{document_id}_aggregate"
            existing.updated_at = datetime.utcnow()
            existing.status = "vectorized"
            session.add(existing)
            session.commit()
    logger.info("Saved to Qdrant and updated Postgres for %s", document_id)


# -------------------------
# Flow (orchestration)
# -------------------------
@flow(name="document-processing-pipeline")
def process_document_flow(file_path: str, doc_title: str = None) -> PipelineResult:
    logger = get_run_logger()
    document_id = str(uuid4())
    space_id = str(uuid4())
    user_id = str(uuid4())
    stages: List[str] = []

    try:
        # 1) Extract text (sync)
        extracted_text_future: PrefectFuture = extract_text_task.submit(file_path)
        extracted_text = extracted_text_future.result()
        stages.append("extraction")

        # Save partial record now that we have extracted_text
        save_partial_postgres_task.submit(
            document_id=document_id,
            file_path=file_path,
            file_type=os.path.splitext(file_path)[1],
            file_size_bytes=os.path.getsize(file_path),
            space_id=space_id,
            user_id=user_id,
            extracted_text=extracted_text
        )
        stages.append("postgres_partial_save")

        # 2) Parallel: tagging & chunking
        tagging_fut = llm_tagging_task.submit(extracted_text)
        chunking_fut = chunk_text_task.submit(
            extracted_text,
            document_id,
            None,  # domain (tags not available yet)
            None,  # primary_tag
            space_id,
            user_id,
            doc_title,
            None
        )

        # Wait for both tasks to finish (we need both results)
        wait([tagging_fut, chunking_fut])
        tags = tagging_fut.result()
        chunk_result = chunking_fut.result()
        stages.append("tagging")
        stages.append("chunking")

        # 3) Save tags to Postgres (update existing row)
        save_tags_postgres_task.submit(document_id, tags)

        # 4) Vectorize chunks (sequential after chunking)
        # pass chunk_result.chunks (adjust based on your chunk_result shape)
        chunk_embeddings = vectorize_task.submit(chunk_result.chunks, document_id).result()
        stages.append("vectorization")

        # 5) Save to Qdrant
        save_qdrant_task.submit(chunk_embeddings, document_id, tags, space_id, user_id, doc_title).result()
        stages.append("qdrant_save")

        # 6) Finalize Postgres status -> completed
        with get_db_session() as session:
            existing = session.query(Document).filter(Document.document_id == document_id).one_or_none()
            if existing:
                existing.updated_at = datetime.utcnow()
                existing.status = "completed"
                session.add(existing)
                session.commit()
        stages.append("completed")

        # Build metadata
        metadata = {
            "file_path": file_path,
            "domain": getattr(tags, "domain", None),
            "primary_tag": getattr(tags, "primary_tag", None),
            "chunk_count": chunk_result.chunk_count,
        }

        logger.info("Pipeline completed for %s", document_id)
        return PipelineResult(success=True, document_id=document_id, stages_completed=stages, metadata=metadata)

    except Exception as exc:
        logger.exception("Pipeline failed for %s: %s", document_id, str(exc))
        # mark failed in DB if row exists
        with get_db_session() as session:
            existing = session.query(Document).filter(Document.document_id == document_id).one_or_none()
            if existing:
                existing.updated_at = datetime.utcnow()
                existing.status = "failed"
                session.add(existing)
                session.commit()
        return PipelineResult(success=False, document_id=document_id, stages_completed=stages, metadata={}, error=str(exc))


# -------------------------
# Example main runner (for testing locally)
# -------------------------
if __name__ == "__main__":
    import asyncio
    from uuid import uuid4

    # Example file (replace this with a real path)
    file_path = r"C:\Users\DELL 7750\Desktop\MuSharp\Musharp\Faheem\FEATURES\AI IN SPACE\DOCUMENTS TAGGINGS\DOCUMENT_TAGGING_MODULE\src\document_pipeline.py"
    test_user_id = str(uuid4())
    test_space_id = str(uuid4())

    # run flow synchronously
    result = process_document_flow(file_path=file_path, user_id=test_user_id, space_id=test_space_id, doc_title=os.path.basename(file_path))
    print("Result:", result.json())
