"""
Sequential Document Processing Pipeline
Integrates all modules: extraction -> tagging -> chunking -> vectorization -> storage
"""

import os
import sys
from typing import Dict, Any
from uuid import uuid4
from datetime import datetime
from pydantic import BaseModel
import time
# Add parent directory to path so we can import from components and core
if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from components.text_extraction import DocumentExtractor
from components.llm_tagging import LLMProvider, Prompts, DocumentTagger
from components.chunking import DocumentChunker
from components.vectorization import EmbeddingGenerator
from core import QdrantManager, QdrantConfig, get_db_session, Document, DocumentLink
from dotenv import load_dotenv
from components.similarity import DocumentSimilarityComparator, DocumentLinker

load_dotenv()

EXTRACTOR = DocumentExtractor(output_format="html")
RECREATE = False
TAGGER = DocumentTagger(
    provider=LLMProvider.OPENAI,
    model_name="gpt-4o-mini",
    prompts=Prompts
)

CHUNKER = DocumentChunker(
    chunk_size=1000,
    chunk_overlap=200,
    sentence_chunking=False,
    separators=None
)

VECTORIZER = EmbeddingGenerator(model="text-embedding-3-small",api_key=os.getenv("OPENAI_API_KEY"))

QDRANT_CONFIG = QdrantConfig(
    host="localhost",
    port=6333,
    vector_size=1536
)



class PipelineResult(BaseModel):
    """Result of document processing pipeline"""
    success: bool
    document_id: str
    stages_completed: list[str]
    metadata: Dict[str, Any]
    error: str = None


class DocumentProcessor:
    """
    Sequential document processing pipeline.
    No async/queues - just simple step-by-step processing.
    """
    
    def __init__(
        self,
        openai_api_key: str,
        QDRANT_CONFIG : QdrantConfig
    ):
        """
        Initialize processor with required services.
        
        Args:
            openai_api_key: OpenAI API key for LLM and embeddings
            qdrant_host: Qdrant host
            qdrant_port: Qdrant port
        """
        self.openai_api_key = openai_api_key
        
        # Initialize Qdrant manager
        self.qdrant = QdrantManager(QDRANT_CONFIG)
    
    async def process_document(
        self,
        file_path: str,
        user_id: str,
        space_id: str,
        doc_title: str = None
    ) -> PipelineResult:
        """
        Process document through entire pipeline.
        
        Args:
            file_path: Path to document file
            user_id: User ID who uploaded the document
            space_id: Space/folder ID
            doc_title: Optional document title (defaults to filename)
            chunk_size: Chunk size for text splitting
            chunk_overlap: Overlap between chunks
            
        Returns:
            PipelineResult with success status and metadata
        """
        document_id = str(uuid4())
        stages_completed = []
        
        try:
            # ============================================
            # STAGE 1: TEXT EXTRACTION
            # ============================================
            print(f"\n{'='*60}")
            print(f"STAGE 1: Text Extraction")
            print(f"{'='*60}")
            
            start_time = time.time()
            content = EXTRACTOR.extract(file_path)
            extracted_text = EXTRACTOR.get_structured_content(content)
            end_time = time.time()
            print(f"Time taken for extraction: {end_time - start_time} seconds")
            if not extracted_text or len(extracted_text.strip()) < 10:
                raise ValueError("Extracted text is empty or too short")
            
            print(f"[SUCCESS] Extracted {len(extracted_text)} characters")
            stages_completed.append("extraction")
            
            # ============================================
            # STAGE 2: LLM TAGGING
            # ============================================
            print(f"\n{'='*60}")
            print(f"STAGE 2: LLM Tagging")
            print(f"{'='*60}")
            
            start_time = time.time()
            tags = await TAGGER.document_tagging(
                text_chunk=extracted_text
            )
            end_time = time.time()
            print(f"Time taken for tagging: {end_time - start_time} seconds")
            print(f"[SUCCESS] Generated tags:")
            print(f"  - Domain: {tags.domain}")
            print(f"  - Primary Tag: {tags.primary_tag}")
            print(f"  - Secondary Tags: {tags.secondary_tags}")
            print(f"  - Keywords: {tags.keywords[:5]}...")  # First 5
            stages_completed.append("tagging")
            
            # ============================================
            # STAGE 3: SAVE TO POSTGRES
            # ============================================
            print(f"\n{'='*60}")
            print(f"STAGE 3: Save Metadata to Postgres")
            print(f"{'='*60}")


            start_time = time.time()

            # Create document record
            doc_record = Document(
                document_id=document_id,
                doc_title=doc_title or os.path.basename(file_path),
                file_path=file_path,
                file_type=os.path.splitext(file_path)[1],
                file_size_bytes=os.path.getsize(file_path),
                space_id=space_id,
                user_id=user_id,
                domain=tags.domain,
                primary_tag=tags.primary_tag,
                entity_name=tags.secondary_tags.get('entity_name', None),
                document_number=tags.secondary_tags.get('document_number', None),
                related_number=tags.secondary_tags.get('related_number', None),
                document_date=tags.secondary_tags.get('document_date', None),
                secondary_tags=tags.secondary_tags,
                keywords=tags.keywords,
                extracted_text=extracted_text,
                language=getattr(tags, 'language', 'en'),
                ai_generated=True,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
            
            # Save to database
            with get_db_session() as session:
                session.add(doc_record)
                session.commit()
            end_time = time.time()
            print(f"Time taken for postgres save: {end_time - start_time} seconds")
            print(f"[SUCCESS] Saved document metadata to Postgres")
            print(f"  - Document ID: {document_id}")
            stages_completed.append("postgres_save")
            
            # ============================================
            # STAGE 4: CHUNKING
            # ============================================
            print(f"\n{'='*60}")
            print(f"STAGE 4: Text Chunking")
            print(f"{'='*60}")


            start_time = time.time()

            secondary_tags = tags.secondary_tags if isinstance(tags.secondary_tags, dict) else {}
            chunk_result = CHUNKER.chunk(
                text=extracted_text,
                document_id=document_id,
                domain=tags.domain,
                primary_tag=tags.primary_tag,
                space_id=space_id,
                user_id=user_id,
                doc_title=doc_title or os.path.basename(file_path),
                secondary_tags=secondary_tags

            )
            end_time = time.time()
            print(f"Time taken for chunking: {end_time - start_time} seconds")
            print(f"[SUCCESS] Created {chunk_result.chunk_count} chunks")
            print(f"  - Total words: {chunk_result.total_word_count}")
            print(f"  - Avg chunk size: {chunk_result.chunking_info['avg_chunk_words']} words")
            stages_completed.append("chunking")
            
            # ============================================
            # STAGE 5: VECTORIZATION
            # ============================================
            print(f"\n{'='*60}")
            print(f"STAGE 5: Vectorization")
            print(f"{'='*60}")
            
            start_time = time.time()
            chunk_embeddings = VECTORIZER.vectorize_document(
                chunks=chunk_result.chunks,
                document_id=document_id
                
            )
            end_time = time.time()
            print(f"Time taken for vectorization: {end_time - start_time} seconds")
            print(f"[SUCCESS] Generated embeddings:")
            print(f"  - Chunk embeddings: {chunk_embeddings.total_chunks}")
            print(f"  - Aggregate embedding: 1")
            print(f"  - Embedding dimension: {chunk_embeddings.embedding_dimension}")
            stages_completed.append("vectorization")

            # ============================================
            # STAGE 6: SAVE TO QDRANT
            # ============================================
            print(f"\n{'='*60}")
            print(f"STAGE 6: Save to Qdrant")
            print(f"{'='*60}")
            
            # 6a. Save chunk embeddings
            start_time = time.time()
            chunk_points = []
            for chunk_emb in chunk_embeddings.chunk_embeddings:
                chunk_points.append({
                    "id": f"{document_id}",
                    "vector": chunk_emb.embedding,
                    "payload": {
                        "document_id": document_id,
                        "chunk_index": chunk_emb.chunk_index,
                        "chunk_text": chunk_emb.chunk_text,
                        "domain": tags.domain,
                        "primary_tag": tags.primary_tag,
                        "space_id": space_id,
                        "user_id": user_id,
                        "doc_title": doc_title or os.path.basename(file_path),
                        "secondary_tags": tags.secondary_tags
                    }
                })
            
            self.qdrant.create_collections(recreate=RECREATE)
            self.qdrant.insert_chunk_embeddings(chunk_points)
            
            # 6b. Save aggregate embedding
            aggregate_payload = {
                "document_id": document_id,
                "doc_title": doc_title or os.path.basename(file_path),
                "domain": tags.domain,
                "primary_tag": tags.primary_tag,
                "space_id": space_id,
                "user_id": user_id,
                "secondary_tags": tags.secondary_tags,
                "chunk_count": chunk_embeddings.total_chunks,
                "total_words": chunk_result.total_word_count
            }
            
            self.qdrant.insert_aggregate_embedding(
                document_id=document_id,
                vector=chunk_embeddings.aggregate_embedding,
                payload=aggregate_payload
            )
            end_time = time.time()
            print(f"Time taken for qdrant save: {end_time - start_time} seconds")

            print(f"[SUCCESS] Saved to Qdrant:")
            print(f"  - {len(chunk_points)} chunks -> document_chunks")
            print(f"  - 1 aggregate -> document_aggregates")
            stages_completed.append("qdrant_save")



        # ============================================
        # 7. DOCUMENT SIMILARITY & LINKING
        # ============================================
            print(f"\n{'='*60}")
            print(f"[STAGE 7] Document Similarity & Linking")
            print(f"{'='*60}")

            # Initialize similarity comparator
            similarity_comparator = DocumentSimilarityComparator(
                qdrant_client=self.qdrant.client,
                aggregate_collection="document_aggregates",
                chunks_collection="document_chunks",
                top_n_candidates=20,
                top_n_final=5,
                min_confidence=0.65
            )

            # Find similar documents
            similar_docs = similarity_comparator.find_similar_documents(
                document_id=document_id,
                filters={
                    "space_id": space_id,
                    "user_id": user_id
                }
            )

            if similar_docs:
                print(f"\n[SUCCESS] Found {len(similar_docs)} similar documents")
                
                # Create links in database
                with get_db_session() as session:  # FIX: Use get_db_session() context manager
                    linker = DocumentLinker(db_session=session)
                    link_ids = linker.create_links(
                        source_document_id=document_id,
                        similar_documents=similar_docs
                    )

                end_time = time.time()
                print(f"Time taken for similarity & linking: {end_time - start_time} seconds")
                print(f"[SUCCESS] Created {len(link_ids)} document links")
                stages_completed.append("similarity_linking")
            else:
                end_time = time.time()
                print(f"Time taken for similarity check: {end_time - start_time} seconds")
                print(f"[INFO] No similar documents found")
                stages_completed.append("similarity_linking")
            
            # ============================================
            # PIPELINE COMPLETE
            # ============================================
            print(f"\n{'='*60}")
            print(f"[SUCCESS] PIPELINE COMPLETE!")
            print(f"{'='*60}")
            
            return PipelineResult(
                success=True,
                document_id=document_id,
                stages_completed=stages_completed,
                metadata={
                    "file_path": file_path,
                    "domain": tags.domain,
                    "primary_tag": tags.primary_tag,
                    "chunk_count": chunk_embeddings.total_chunks,
                    "total_words": chunk_result.total_word_count,
                    "embedding_dimension": chunk_embeddings.embedding_dimension
                }
            )
            
        except Exception as e:
            print(f"\n{'='*60}")
            print(f"[ERROR] PIPELINE FAILED at stage: {stages_completed[-1] if stages_completed else 'initialization'}")
            print(f"Error: {str(e)}")
            print(f"{'='*60}")
            
            return PipelineResult(
                success=False,
                document_id=document_id,
                stages_completed=stages_completed,
                metadata={},
                error=str(e)
            )



# Convenience function
async def process_document(
    file_path: str,
    user_id: str,
    space_id: str,
    doc_title: str = None,
    openai_api_key: str = None
) -> PipelineResult:
    """
    Simple function to process a document.
    
    Args:
        file_path: Path to document
        user_id: User ID
        space_id: Space ID
        doc_title: Optional document title
        openai_api_key: OpenAI API key (defaults to env var)
        
    Returns:
        PipelineResult
    """
    api_key = openai_api_key or os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise ValueError("OpenAI API key required")
    
    processor = DocumentProcessor(openai_api_key=api_key, QDRANT_CONFIG=QDRANT_CONFIG)
    return await processor.process_document(
        file_path=file_path,
        user_id=user_id,
        space_id=space_id,
        doc_title=doc_title
    )

# Example usage and testing
if __name__ == "__main__":
    import asyncio

    async def test_single_document():
        """Test processing a single document"""
        from uuid import uuid4
        
        file_path = r"C:\Users\DELL 7750\Desktop\MuSharp\Musharp\Faheem\FEATURES\AI IN SPACE\DOCUMENTS TAGGINGS\DOCUMENT_TAGGING_MODULE\financial_performance_english_aramco.docx"
        
        # Generate proper UUIDs for test
        test_user_id = str(uuid4())
        test_space_id = str(uuid4())
        
        print("\n" + "="*60)
        print("DOCUMENT PROCESSING PIPELINE - SINGLE DOCUMENT TEST")
        print("="*60)
        print(f"File: {os.path.basename(file_path)}")
        print(f"User ID: {test_user_id}")
        print(f"Space ID: {test_space_id}")
        print(f"Time: {datetime.now().isoformat()}")
        
        # Process document
        result = await process_document(
            file_path=file_path,
            user_id=test_user_id,
            space_id=test_space_id,
            doc_title=os.path.basename(file_path)
        )
        
        # Print result
        print("\n" + "="*60)
        print("FINAL RESULT")
        print("="*60)
        print(f"Success: {result.success}")
        print(f"Document ID: {result.document_id}")
        print(f"Stages Completed: {', '.join(result.stages_completed)}")
        
        if result.success:
            print("\n[SUCCESS] All stages completed successfully!")
            print(f"\nMetadata:")
            for key, value in result.metadata.items():
                print(f"  - {key}: {value}")
        else:
            print(f"\n[ERROR] Pipeline failed: {result.error}")
        
        print("\n" + "="*60)
        
        return result


    async def test_multiple_documents():
        """Test processing multiple documents and check similarity linking"""
        from uuid import uuid4
        
        # Same user and space for all documents
        test_user_id = str(uuid4())
        test_space_id = str(uuid4())
        
        # Multiple documents to test similarity
        test_files = [
            r"C:\Users\DELL 7750\Desktop\MuSharp\Musharp\Faheem\FEATURES\AI IN SPACE\DOCUMENTS TAGGINGS\DOCUMENT_TAGGING_MODULE\financial_performance_english_aramco.docx",
            r"C:\Users\DELL 7750\Desktop\MuSharp\Musharp\Faheem\FEATURES\AI IN SPACE\DOCUMENTS TAGGINGS\DOCUMENT_TAGGING_MODULE\Aramco announces second quarter and half year 2024 results (2).docx",
            r"C:\Users\DELL 7750\Desktop\MuSharp\Musharp\Faheem\FEATURES\AI IN SPACE\DOCUMENTS TAGGINGS\DOCUMENT_TAGGING_MODULE\SABIC EARNINGS THIRD QUARTER 2024 November 04.docx",
            r"C:\Users\DELL 7750\Desktop\MuSharp\Musharp\Faheem\FEATURES\AI IN SPACE\DOCUMENTS TAGGINGS\DOCUMENT_TAGGING_MODULE\PARTNERSHIP AGREEMENT.docx"
        ]
        
        print("\n" + "="*80)
        print("DOCUMENT PROCESSING PIPELINE - MULTI-DOCUMENT END-TO-END TEST")
        print("="*80)
        print(f"Processing {len(test_files)} documents")
        print(f"User ID: {test_user_id}")
        print(f"Space ID: {test_space_id}")
        print(f"Time: {datetime.now().isoformat()}")
        
        processed_docs = []
        
        # Process each document
        for idx, file_path in enumerate(test_files, 1):
            print(f"\n{'='*80}")
            print(f"PROCESSING DOCUMENT {idx}/{len(test_files)}: {os.path.basename(file_path)}")
            print(f"{'='*80}")
            
            result = await process_document(
                file_path=file_path,
                user_id=test_user_id,
                space_id=test_space_id,
                doc_title=os.path.basename(file_path)
            )
            
            if result.success:
                processed_docs.append(result)
                print(f"\n✅ Document {idx} processed successfully!")
                print(f"   Document ID: {result.document_id}")
                print(f"   Linked Documents: {result.metadata.get('linked_documents', 0)}")
            else:
                print(f"\n❌ Document {idx} failed: {result.error}")
        
        # ============================================
        # VERIFICATION: Check Postgres & Qdrant
        # ============================================
        print(f"\n{'='*80}")
        print("VERIFICATION: Checking Database & Vector Store")
        print(f"{'='*80}")
        
        # Check Postgres
        print("\n[POSTGRES] Checking saved documents...")
        with get_db_session() as session:
            for result in processed_docs:
                doc = session.query(Document).filter_by(
                    document_id=result.document_id
                ).first()
                
                if doc:
                    print(f"  ✅ Found: {doc.doc_title}")
                    print(f"     Domain: {doc.domain}, Primary Tag: {doc.primary_tag}")
                    print(f"     Keywords: {len(doc.keywords)} keywords")
                else:
                    print(f"  ❌ Not found: {result.document_id}")
        
        # Check Document Links
        print("\n[POSTGRES] Checking document links...")
        with get_db_session() as session:
            for result in processed_docs:
                links = session.query(DocumentLink).filter_by(
                    source_doc_id=result.document_id
                ).all()
                
                if links:
                    print(f"\n  📎 Document: {result.metadata.get('file_path', 'Unknown')}")
                    print(f"     Linked to {len(links)} documents:")
                    for link in links:
                        target_doc = session.query(Document).filter_by(
                            document_id=link.target_doc_id
                        ).first()
                        print(f"       - {target_doc.doc_title if target_doc else 'Unknown'}")
                        print(f"         Type: {link.link_type}, Confidence: {link.confidence}")
                        print(f"         Reason: {link.link_reason}")
                else:
                    print(f"  ℹ️  No links for {result.document_id}")
        
        # Check Qdrant
        print("\n[QDRANT] Checking vector collections...")
        processor = DocumentProcessor(
            openai_api_key=os.getenv("OPENAI_API_KEY"),
            QDRANT_CONFIG=QDRANT_CONFIG
        )
        
        for result in processed_docs:
            # Check aggregate collection
            aggregate_points = processor.qdrant.client.retrieve(
                collection_name="document_aggregates",
                ids=[result.document_id]
            )
            
            # Check chunks collection
            chunks = processor.qdrant.client.scroll(
                collection_name="document_chunks",
                scroll_filter={
                    "must": [
                        {
                            "key": "document_id",
                            "match": {"value": result.document_id}
                        }
                    ]
                },
                limit=1000
            )
            
            chunk_count = len(chunks[0]) if chunks else 0
            
            print(f"  ✅ Document: {result.document_id}")
            print(f"     Aggregate: {'Found' if aggregate_points else 'NOT FOUND'}")
            print(f"     Chunks: {chunk_count}")
        
        # ============================================
        # SUMMARY
        # ============================================
        print(f"\n{'='*80}")
        print("TEST SUMMARY")
        print(f"{'='*80}")
        print(f"Total documents processed: {len(processed_docs)}/{len(test_files)}")
        print(f"Success rate: {len(processed_docs)/len(test_files)*100:.1f}%")
        
        total_links = 0
        with get_db_session() as session:
            for result in processed_docs:
                links = session.query(DocumentLink).filter_by(
                    source_doc_id=result.document_id
                ).count()
                total_links += links
        
        print(f"Total document links created: {total_links}")
        print(f"\n✅ END-TO-END TEST COMPLETE!")
        print(f"{'='*80}\n")


    async def main():
        """Main test runner"""
        print("\nSelect test mode:")
        print("1. Single document test")
        print("2. Multiple documents test (end-to-end)")
        
        choice = input("\nEnter choice (1 or 2): ").strip()
        
        if choice == "1":
            await test_single_document()
        elif choice == "2":
            await test_multiple_documents()
        else:
            print("Invalid choice. Running single document test...")
            await test_single_document()
    
    
    # Run the async main function
    asyncio.run(main())