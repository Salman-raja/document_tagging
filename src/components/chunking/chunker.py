"""
Document Chunking Module using LangChain
Uses RecursiveCharacterTextSplitter for intelligent chunking
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from pydantic import BaseModel, Field
from langchain.text_splitter import RecursiveCharacterTextSplitter


class ChunkMetadata(BaseModel):
    """Minimal metadata to store with each chunk in Qdrant"""
    document_id: UUID
    chunk_index: int
    domain: Optional[str] = None
    primary_tag: Optional[str] = None
    space_id: str
    user_id: UUID
    doc_title: str
    secondary_tags: Optional[Dict[str, str]] = None


class Chunk(BaseModel):
    """Single chunk with text and metadata"""
    text: str
    word_count: int
    char_count: int
    metadata: ChunkMetadata


class ChunkResult(BaseModel):
    """Result of chunking operation"""
    chunks: List[Chunk]
    total_word_count: int
    total_char_count: int
    chunk_count: int
    chunking_info: Dict[str, Any]


class DocumentChunker:
    """
    Document chunker using LangChain's RecursiveCharacterTextSplitter.
    Supports intelligent recursive chunking with custom separators.
    """
    
    def __init__(
        self,
        chunk_size: int = 1000,
        chunk_overlap: int = 200,
        sentence_chunking: bool = False,
        separators: Optional[List[str]] = None
    ):
        """
        Initialize chunker with LangChain's RecursiveCharacterTextSplitter.
        
        Args:
            chunk_size: Maximum characters per chunk (or sentences if sentence_chunking=True)
            chunk_overlap: Number of characters (or sentences) to overlap
            sentence_chunking: If True, chunk by sentence count; else by characters
            separators: Custom separators (default: ["\n\n", "\n", ". ", " ", ""])
        """
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.sentence_chunking = sentence_chunking
        
        if sentence_chunking:
            # For sentence chunking, only split on sentence boundaries
            separators = [". ", "! ", "? ", "\n"]
            # Note: chunk_size now means "number of sentences"
        elif separators is None:
            # Default recursive separators prioritize semantic boundaries
            separators = [
                "\n\n",  # Paragraph breaks
                "\n",    # Line breaks
                ". ",    # Sentences
                " ",     # Words
                ""       # Characters (fallback)
            ]
        
        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            separators=separators,
            length_function=len,
            is_separator_regex=False
        )
    
    @staticmethod
    def count_words(text: str) -> int:
        """Count words in text"""
        return len(text.split())
    
    def chunk(
        self,
        text: str,
        document_id: UUID,
        domain: str,
        primary_tag: str,
        space_id: UUID,
        user_id: UUID,
        doc_title: str,
        secondary_tags: Optional[List[str]] = None
    ) -> ChunkResult:
        """
        Chunk document text using recursive splitting.
        
        Args:
            text: Text to chunk
            document_id: Document UUID
            domain: Document domain
            primary_tag: Primary tag
            space_id: Space UUID
            user_id: User UUID
            doc_title: Document title
            secondary_tags: List of secondary tags
            
        Returns:
            ChunkResult with chunks and metadata
        """
        if not text or not text.strip():
            return ChunkResult(
                chunks=[],
                total_word_count=0,
                total_char_count=0,
                chunk_count=0,
                chunking_info={"error": "Empty text provided"}
            )
        
        # Clean text
        text = text.strip()
        
        # Count totals
        total_words = self.count_words(text)
        total_chars = len(text)
        
        # Split using LangChain
        text_chunks = self.splitter.split_text(text)
        
        # Create Chunk objects with metadata
        chunks = []
        for idx, chunk_text in enumerate(text_chunks):
            metadata = ChunkMetadata(
                document_id=document_id,
                chunk_index=idx,
                domain=domain,
                primary_tag=primary_tag,
                space_id=space_id,
                user_id=user_id,
                doc_title=doc_title,
                secondary_tags=secondary_tags or []
            )
            
            chunks.append(Chunk(
                text=chunk_text,
                word_count=self.count_words(chunk_text),
                char_count=len(chunk_text),
                metadata=metadata
            ))
        
        # Build result
        return ChunkResult(
            chunks=chunks,
            total_word_count=total_words,
            total_char_count=total_chars,
            chunk_count=len(chunks),
            chunking_info={
                "chunk_size": self.chunk_size,
                "chunk_overlap": self.chunk_overlap,
                "avg_chunk_words": sum(c.word_count for c in chunks) // len(chunks) if chunks else 0,
                "avg_chunk_chars": sum(c.char_count for c in chunks) // len(chunks) if chunks else 0
            }
        )


# def chunk_document(
#     text: str,
#     document_id: str,
#     domain: str,
#     primary_tag: str,
#     space_id: str,
#     user_id: str,
#     doc_title: str,
#     secondary_tags: Optional[List[str]] = None,
#     chunk_size: int = 1000,
#     chunk_overlap: int = 200,
#     sentence_chunking: bool = False
# ) -> ChunkResult:
#     """
#     Convenience function to chunk a document.
    
#     Args:
#         text: Text to chunk
#         document_id: Document UUID
#         domain: Document domain
#         primary_tag: Primary tag
#         space_id: Space UUID
#         user_id: User UUID
#         doc_title: Document title
#         secondary_tags: List of secondary tags
#         chunk_size: Max characters per chunk (default: 1000) OR sentences if sentence_chunking=True
#         chunk_overlap: Character/sentence overlap between chunks (default: 200)
#         sentence_chunking: If True, chunk by sentences only; else use recursive strategy
        
#     Returns:
#         ChunkResult object
#     """
#     chunker = DocumentChunker(
#         chunk_size=chunk_size,
#         chunk_overlap=chunk_overlap,
#         sentence_chunking=sentence_chunking
#     )
    
#     return chunker.chunk(
#         text=text,
#         document_id=document_id,
#         domain=domain,
#         primary_tag=primary_tag,
#         space_id=space_id,
#         user_id=user_id,
#         doc_title=doc_title,
#         secondary_tags=secondary_tags
#     )


# # Example usage
# if __name__ == "__main__":
#     sample_text = """
#     This is a sample legal contract document. It contains multiple paragraphs and sections.
    
#     Article 1: Introduction
#     This agreement is entered into on this day between Party A and Party B.
#     The purpose of this agreement is to establish terms and conditions for the provision of services.
    
#     Article 2: Terms and Conditions
#     The contractor agrees to provide services as outlined in Schedule A.
#     Payment terms are net 30 days from invoice date.
#     Either party may terminate this agreement with 30 days written notice.
    
#     Article 3: Confidentiality
#     Both parties agree to maintain confidentiality of all proprietary information.
#     This obligation survives termination of the agreement.
#     """ * 5  # Repeat to make it longer
    
#     # Chunk the document
#     result = chunk_document(
#         text=sample_text,
#         document_id="123e4567-e89b-12d3-a456-426614174000",
#         domain="legal",
#         primary_tag="contract",
#         space_id="space_123",
#         user_id="user_456",
#         doc_title="Sample Service Agreement",
#         secondary_tags=["services", "agreement", "confidentiality"],
#         chunk_size=500,  # Smaller for demo
#         chunk_overlap=100
#     )
    
#     print(f"{'='*60}")
#     print(f"CHUNKING RESULTS")
#     print(f"{'='*60}")
#     print(f"Total words: {result.total_word_count}")
#     print(f"Total characters: {result.total_char_count}")
#     print(f"Number of chunks: {result.chunk_count}")
#     print(f"Chunking info: {result.chunking_info}\n")
    
#     # Show first 2 chunks
#     for chunk in result.chunks[:2]:
#         print(f"{'-'*60}")
#         print(f"Chunk {chunk.metadata.chunk_index}")
#         print(f"{'-'*60}")
#         print(f"Words: {chunk.word_count} | Chars: {chunk.char_count}")
#         print(f"Text preview: {chunk.text[:200]}...")
#         print(f"\nMetadata:")
#         print(f"  Document ID: {chunk.metadata.document_id}")
#         print(f"  Domain: {chunk.metadata.domain}")
#         print(f"  Primary Tag: {chunk.metadata.primary_tag}")
#         print(f"  Title: {chunk.metadata.doc_title}")
#         print(f"  Secondary Tags: {chunk.metadata.secondary_tags}")
#         print()