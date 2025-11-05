"""
Qdrant Setup and Client
Manages vector storage for document chunks and aggregates.
"""

from typing import List, Optional, Dict, Any
from pydantic import BaseModel
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    VectorParams,
    PointStruct,
    Filter,
    FieldCondition,
    MatchValue
)


class QdrantConfig(BaseModel):
    """Configuration for Qdrant connection"""
    host: str = "localhost"
    port: int = 6333
    api_key: Optional[str] = None
    chunks_collection: str = "document_chunks"
    aggregates_collection: str = "document_aggregates"
    vector_size: int = 1536  # text-embedding-3-small
    distance: str = "Cosine"  # Cosine, Euclid, Dot


class QdrantManager:
    """
    Manages Qdrant collections and operations for document storage.
    """
    
    def __init__(self, config: QdrantConfig):
        """
        Initialize Qdrant client.
        
        Args:
            config: QdrantConfig with connection details
        """
        self.config = config
        
        # Initialize client
        self.client = QdrantClient(
            host=config.host,
            port=config.port,
            api_key=config.api_key
        )
        
        # Map distance string to enum
        distance_map = {
            "Cosine": Distance.COSINE,
            "Euclid": Distance.EUCLID,
            "Dot": Distance.DOT
        }
        self.distance = distance_map.get(config.distance, Distance.COSINE)
    
    def create_collections(self, recreate: bool = False) -> None:
        """
        Create both document_chunks and document_aggregates collections.
        
        Args:
            recreate: If True, delete existing collections and recreate
        """
        collections = [
            self.config.chunks_collection,
            self.config.aggregates_collection
        ]
        
        for collection_name in collections:
            # Check if collection exists
            exists = self.client.collection_exists(collection_name)
            
            if exists and recreate:
                print(f"Deleting existing collection: {collection_name}")
                self.client.delete_collection(collection_name)
                exists = False
            
            if not exists:
                print(f"Creating collection: {collection_name}")
                self.client.create_collection(
                    collection_name=collection_name,
                    vectors_config=VectorParams(
                        size=self.config.vector_size,
                        distance=self.distance
                    )
                )
                print(f"[SUCCESS] Collection created: {collection_name}")
            else:
                print(f"Collection already exists: {collection_name}")
    
    def insert_chunk_embeddings(
        self,
        chunk_embeddings: List[Dict[str, Any]]
    ) -> None:
        """
        Insert chunk embeddings into document_chunks collection.
        
        Args:
            chunk_embeddings: List of dicts with structure:
                {
                    "id": "doc123",
                    "vector": [0.1, 0.2, ...],
                    "payload": {
                        "document_id": "doc123",
                        "chunk_index": 0,
                        "chunk_text": "...",
                        "domain": "legal",
                        ...
                    }
                }
        """
        if not chunk_embeddings:
            return
        
        points = [
            PointStruct(
                id=emb["id"],
                vector=emb["vector"],
                payload=emb["payload"]
            )
            for emb in chunk_embeddings
        ]
        
        self.client.upsert(
            collection_name=self.config.chunks_collection,
            wait=True,
            points=points
        )
        
        print(f"[SUCCESS] Inserted {len(points)} chunk embeddings")
    
    def insert_aggregate_embedding(
        self,
        document_id: str,
        vector: List[float],
        payload: Dict[str, Any]
    ) -> None:
        """
        Insert aggregate embedding into document_aggregates collection.
        
        Args:
            document_id: Document ID (used as point ID)
            vector: Aggregate embedding vector
            payload: Metadata dict
        """
        point = PointStruct(
            id=document_id,
            vector=vector,
            payload=payload
        )
        
        self.client.upsert(
            collection_name=self.config.aggregates_collection,
            points=[point]
        )
        
        print(f"[SUCCESS] Inserted aggregate embedding for document: {document_id}")
    
    def search_similar_documents(
        self,
        query_vector: List[float],
        limit: int = 20,
        score_threshold: Optional[float] = None,
        filter_conditions: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Search for similar documents using aggregate embeddings.
        
        Args:
            query_vector: Query embedding vector
            limit: Number of results to return
            score_threshold: Minimum similarity score
            filter_conditions: Optional filters (e.g., {"domain": "legal"})
            
        Returns:
            List of similar documents with scores
        """
        # Build filter if provided
        query_filter = None
        if filter_conditions:
            conditions = [
                FieldCondition(
                    key=key,
                    match=MatchValue(value=value)
                )
                for key, value in filter_conditions.items()
            ]
            query_filter = Filter(must=conditions)
        
        # Search
        results = self.client.search(
            collection_name=self.config.aggregates_collection,
            query_vector=query_vector,
            limit=limit,
            score_threshold=score_threshold,
            query_filter=query_filter
        )
        
        return [
            {
                "document_id": hit.id,
                "score": hit.score,
                "payload": hit.payload
            }
            for hit in results
        ]
    
    def search_similar_chunks(
        self,
        query_vector: List[float],
        limit: int = 10,
        document_id: Optional[str] = None,
        filter_conditions: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Search for similar chunks.
        
        Args:
            query_vector: Query embedding vector
            limit: Number of results to return
            document_id: Optional - restrict search to specific document
            filter_conditions: Optional filters
            
        Returns:
            List of similar chunks with scores
        """
        # Build filter
        query_filter = None
        conditions = []
        
        if document_id:
            conditions.append(
                FieldCondition(
                    key="document_id",
                    match=MatchValue(value=document_id)
                )
            )
        
        if filter_conditions:
            for key, value in filter_conditions.items():
                conditions.append(
                    FieldCondition(
                        key=key,
                        match=MatchValue(value=value)
                    )
                )
        
        if conditions:
            query_filter = Filter(must=conditions)
        
        # Search
        results = self.client.search(
            collection_name=self.config.chunks_collection,
            query_vector=query_vector,
            limit=limit,
            query_filter=query_filter
        )
        
        return [
            {
                "chunk_id": hit.id,
                "score": hit.score,
                "payload": hit.payload
            }
            for hit in results
        ]
    
    def get_collection_info(self) -> Dict[str, Any]:
        """Get information about both collections."""
        info = {}
        
        for collection_name in [
            self.config.chunks_collection,
            self.config.aggregates_collection
        ]:
            if self.client.collection_exists(collection_name):
                collection_info = self.client.get_collection(collection_name)
                info[collection_name] = {
                    "points_count": collection_info.points_count,
                    "vectors_count": collection_info.vectors_count,
                    "status": collection_info.status
                }
            else:
                info[collection_name] = {"status": "not_found"}
        
        return info
    
    def delete_document(self, document_id: str) -> None:
        """
        Delete all data for a document from both collections.
        
        Args:
            document_id: Document ID to delete
        """
        # Delete from aggregates (single point)
        self.client.delete(
            collection_name=self.config.aggregates_collection,
            points_selector=[document_id]
        )
        
        # Delete from chunks (multiple points with filter)
        self.client.delete(
            collection_name=self.config.chunks_collection,
            points_selector=Filter(
                must=[
                    FieldCondition(
                        key="document_id",
                        match=MatchValue(value=document_id)
                    )
                ]
            )
        )
        
        print(f"[SUCCESS] Deleted document {document_id} from both collections")


# Convenience functions
def setup_qdrant(
    host: str = "localhost",
    port: int = 6333,
    vector_size: int = 1536,
    recreate: bool = False
) -> QdrantManager:
    """
    Setup Qdrant and create collections.
    
    Args:
        host: Qdrant host
        port: Qdrant port
        vector_size: Embedding dimension (1536 for text-embedding-3-small)
        recreate: If True, recreate collections
        
    Returns:
        QdrantManager instance
    """
    config = QdrantConfig(
        host=host,
        port=port,
        vector_size=vector_size
    )
    
    manager = QdrantManager(config)
    manager.create_collections(recreate=recreate)
    
    return manager


# Example usage and testing
if __name__ == "__main__":
    print("="*60)
    print("QDRANT SETUP")
    print("="*60)
    
    # Initialize and create collections
    print("\n1. Setting up Qdrant...")
    manager = setup_qdrant(
        host="localhost",
        port=6333,
        vector_size=1536,
        recreate=True  # Set to False to keep existing data
    )
    
    # Check collection info
    print("\n2. Collection info:")
    info = manager.get_collection_info()
    for name, details in info.items():
        print(f"   {name}: {details}")
    
    print("\n" + "="*60)
    print("[SUCCESS] Qdrant setup complete!")
    print("="*60)
    print("\nCollections created:")
    print("  - document_chunks: For individual chunk embeddings")
    print("  - document_aggregates: For document-level embeddings")
    print("\nAccess Qdrant UI at: http://localhost:6333/dashboard")