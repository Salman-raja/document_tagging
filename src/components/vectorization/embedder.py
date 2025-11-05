"""
Vectorization Module using LangChain + OpenAI
Converts text chunks into embeddings and creates aggregate document embeddings.
"""

from typing import List, Optional
import os
import sys
import numpy as np
from pydantic import BaseModel, Field
from langchain_openai import OpenAIEmbeddings

# Handle imports for both direct execution and module import
try:
    from components.chunking.chunker import Chunk
except ModuleNotFoundError:
    # Add parent directories to path for direct execution
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))
    from components.chunking.chunker import Chunk




class ChunkEmbedding(BaseModel):
    """Single chunk with its embedding vector"""
    chunk_index: int
    chunk_text: str
    embedding: List[float]
    metadata: dict


class DocumentEmbeddings(BaseModel):
    """Complete embeddings for a document"""
    document_id: str
    chunk_embeddings: List[ChunkEmbedding]
    aggregate_embedding: List[float]
    embedding_dimension: int
    total_chunks: int
    metadata: dict = Field(default_factory=dict)


class EmbeddingGenerator:
    """
    Generates embeddings for document chunks using OpenAI via LangChain.
    """
    
    def __init__(
        self,
        api_key: str,
        model: str = "text-embedding-3-small",
        batch_size: int = 100
    ):
        """
        Initialize the embedding generator.
        
        Args:
            api_key: OpenAI API key
            model: OpenAI embedding model 
                   - "text-embedding-3-small" (1536 dims, cheaper)
                   - "text-embedding-3-large" (3072 dims, more accurate)
                   - "text-embedding-ada-002" (1536 dims, legacy)
            batch_size: Number of texts to embed in one API call (max 100 for OpenAI)
        """
        self.model = model
        self.batch_size = batch_size
        
        # Initialize LangChain OpenAI embeddings
        self.embeddings = OpenAIEmbeddings(
            openai_api_key=api_key,
            model=model
        )
        
        # Set dimension based on model
        self.embedding_dim = 3072 if "large" in model else 1536
    
    def embed_chunks(self, document_id, chunks: List[Chunk]) -> List[List[float]]:
        """
        Embed multiple chunks in batches.
        
        Args:
            chunks: List of Chunk objects
            
        Returns:
            List of embedding vectors (one per chunk)
        """
        if not chunks:
            return []
        
        # Extract text from chunks
        texts = [chunk.text for chunk in chunks]
        
        # Embed in batches to respect API limits
        all_embeddings = []
        
        for i in range(0, len(texts), self.batch_size):
            batch = texts[i:i + self.batch_size]
            batch_embeddings = self.embeddings.embed_documents(batch)
            all_embeddings.extend(batch_embeddings)
        
        return all_embeddings
    
    def embed_single(self, text: str) -> List[float]:
        """
        Embed a single text (useful for queries).
        
        Args:
            text: Text to embed
            
        Returns:
            Embedding vector
        """
        return self.embeddings.embed_query(text)
    
    def create_aggregate_embedding(
        self,
        chunk_embeddings: List[List[float]]
    ) -> List[float]:
        """
        Create aggregate document embedding by averaging all chunk embeddings.
        
        Args:
            chunk_embeddings: List of chunk embedding vectors
            
        Returns:
            Aggregate embedding vector (same dimension as individual chunks)
        """
        if not chunk_embeddings:
            raise ValueError("Cannot create aggregate from empty embeddings list")
        
        # Convert to numpy for efficient averaging
        embeddings_array = np.array(chunk_embeddings)
        
        # Average across all chunks (axis=0)
        aggregate = np.mean(embeddings_array, axis=0)
        
        # Convert back to list
        return aggregate.tolist()
    
    def vectorize_document(
        self,
        chunks: List[Chunk],
        document_id: str
    ) -> DocumentEmbeddings:
        """
        Complete vectorization pipeline for a document.
        
        Args:
            chunks: List of Chunk objects from chunker
            document_id: Document identifier
            
        Returns:
            DocumentEmbeddings with chunk and aggregate embeddings
        """
        if not chunks:
            raise ValueError("Cannot vectorize document with no chunks")
        
        # Generate embeddings for all chunks
        chunk_vectors = self.embed_chunks(chunks=chunks, document_id=document_id)
        
        # Create ChunkEmbedding objects
        chunk_embeddings = []
        for chunk, vector in zip(chunks, chunk_vectors):
            chunk_embeddings.append(
                ChunkEmbedding(
                    chunk_index=chunk.metadata.chunk_index,
                    chunk_text=chunk.text,
                    embedding=vector,
                    metadata=chunk.metadata.model_dump()
                )
            )
        
        # Create aggregate embedding
        aggregate_vector = self.create_aggregate_embedding(chunk_vectors)
        
        # Build result
        return DocumentEmbeddings(
            document_id=document_id,
            chunk_embeddings=chunk_embeddings,
            aggregate_embedding=aggregate_vector,
            embedding_dimension=self.embedding_dim,
            total_chunks=len(chunks),
            metadata={
                "model": self.model,
                "avg_chunk_size": sum(len(c.text) for c in chunks) // len(chunks),
                "total_chars": sum(len(c.text) for c in chunks)
            }
        )


# Convenience function
def vectorize_document(
    chunks: List[Chunk],
    document_id: str,
    api_key: str,
    model: str = "text-embedding-3-small"
) -> DocumentEmbeddings:
    """
    Convenience function to vectorize a document.
    
    Args:
        chunks: List of Chunk objects
        document_id: Document identifier
        api_key: OpenAI API key
        model: OpenAI embedding model
        
    Returns:
        DocumentEmbeddings object
    """
    generator = EmbeddingGenerator(api_key=api_key, model=model)
    return generator.vectorize_document(chunks, document_id)


# Example usage
if __name__ == "__main__":
    import os
    try:
        from components.chunking.chunker import DocumentChunker
    except ModuleNotFoundError:
        from chunking.chunker import DocumentChunker
    
    # Sample document
    sample_text = """
    This is a sample legal contract document. It contains multiple sections.
    
    Article 1: Introduction
    This agreement establishes terms between Party A and Party B.
    
    Article 2: Payment Terms
    Payment is due within 30 days of invoice date.
    All payments must be made in USD.
    
    Article 3: Confidentiality
    Both parties agree to maintain confidentiality of proprietary information.
    """ * 3  # Repeat for more chunks
    
    # Get API key from environment
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        print("ERROR: OPENAI_API_KEY not set in environment")
        exit(1)
    
    print("="*60)
    print("DOCUMENT VECTORIZATION DEMO")
    print("="*60)
    
    # Step 1: Chunk the document
    print("\n1. Chunking document...")
    chunk_result = chunk_document(
        text=sample_text,
        document_id="doc_123",
        domain="legal",
        primary_tag="contract",
        space_id="space_456",
        user_id="user_789",
        doc_title="Sample Service Agreement",
        secondary_tags=["services", "payment"],
        chunk_size=300,
        chunk_overlap=50
    )
    print(f"   Created {chunk_result.chunk_count} chunks")
    
    # Step 2: Vectorize
    print("\n2. Generating embeddings...")
    embeddings = vectorize_document(
        chunks=chunk_result.chunks,
        document_id="doc_123",
        api_key=api_key,
        model="text-embedding-3-small"
    )
    
    print(f"   [SUCCESS] Generated {embeddings.total_chunks} chunk embeddings")
    print(f"   [SUCCESS] Generated 1 aggregate embedding")
    print(f"   [SUCCESS] Embedding dimension: {embeddings.embedding_dimension}")
    
    # Step 3: Show results
    print("\n3. Results:")
    print(f"   Document ID: {embeddings.document_id}")
    print(f"   Total chunks: {embeddings.total_chunks}")
    print(f"   Metadata: {embeddings.metadata}")
    
    print("\n4. Sample chunk embedding:")
    first_chunk = embeddings.chunk_embeddings[0]
    print(f"   Chunk {first_chunk.chunk_index}:")
    print(f"   Text: {first_chunk.chunk_text[:100]}...")
    print(f"   Vector (first 5 dims): {first_chunk.embedding[:5]}")
    
    print("\n5. Aggregate embedding:")
    print(f"   Vector (first 5 dims): {embeddings.aggregate_embedding[:5]}")
    
    print("\n" + "="*60)
    print("[SUCCESS] Vectorization complete!")
    print("="*60)