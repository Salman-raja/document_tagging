import numpy as np
from typing import List, Dict, Tuple, Optional
from uuid import UUID
from qdrant_client import QdrantClient
from qdrant_client.models import Filter, FieldCondition, MatchValue, ScoredPoint


class DocumentSimilarityComparator:
    """
    Hierarchical document-to-document similarity using aggregate and chunk embeddings.
    
    Three-stage approach:
    1. Document-level filtering (fast, coarse) - aggregate embeddings
    2. Chunk-level scoring (accurate, fine-grained) - detailed comparison
    3. Contextual validation - entity and tag matching
    """
    
    def __init__(
        self,
        qdrant_client: QdrantClient,
        aggregate_collection: str = "document_aggregates",
        chunks_collection: str = "document_chunks",
        top_n_candidates: int = 20,
        top_n_final: int = 5,
        min_confidence: float = 0.65
    ):
        """
        Initialize the similarity comparator.
        
        Args:
            qdrant_client: Qdrant client instance
            aggregate_collection: Collection name for document aggregate embeddings
            chunks_collection: Collection name for chunk embeddings
            top_n_candidates: Number of candidates to retrieve in Stage 1
            top_n_final: Number of final similar docs to return
            min_confidence: Minimum similarity threshold (0.0-1.0)
        """
        self.qdrant = qdrant_client
        self.aggregate_collection = aggregate_collection
        self.chunks_collection = chunks_collection
        self.top_n_candidates = top_n_candidates
        self.top_n_final = top_n_final
        self.min_confidence = min_confidence
        
        print(f"[SIMILARITY] Initialized comparator")
        print(f"  - Top candidates: {top_n_candidates}")
        print(f"  - Final results: {top_n_final}")
        print(f"  - Min confidence: {min_confidence}")
    
    
    def find_similar_documents(
        self,
        document_id: str,
        candidate_document_ids: Optional[List[str]] = None,
        filters: Optional[Dict] = None
    ) -> List[Dict]:
        """
        Find similar documents using hierarchical approach.
        
        Args:
            document_id: UUID of the new document
            candidate_document_ids: Optional pre-filtered list of candidate doc IDs (from Postgres)
            filters: Optional filters (domain, space_id, etc.) - only used if candidate_document_ids not provided
        
        Returns:
            List of similar documents with similarity scores and reasons
        """
        print(f"\n[SIMILARITY] Finding similar documents for: {document_id}")
        
        if candidate_document_ids is not None:
            print(f"  Using pre-filtered candidates: {len(candidate_document_ids)} documents")
        
        # Stage 1: Document-level filtering (aggregate embeddings)
        print(f"\n[STAGE 1] Document-level filtering...")
        candidates = self._stage1_aggregate_similarity(document_id, candidate_document_ids, filters)
        
        if not candidates:
            print(f"[STAGE 1] No candidates found")
            return []
        
        print(f"[STAGE 1] ✓ Found {len(candidates)} candidates")
        
        # Stage 2: Chunk-level scoring
        print(f"\n[STAGE 2] Chunk-level scoring...")
        detailed_scores = self._stage2_chunk_similarity(document_id, candidates)
        
        if not detailed_scores:
            print(f"[STAGE 2] No similar documents found")
            return []
        
        print(f"[STAGE 2] ✓ Computed detailed scores")
        
        # Stage 3: Contextual validation and final ranking
        print(f"\n[STAGE 3] Contextual validation...")
        final_results = self._stage3_contextual_validation(
            document_id,
            detailed_scores,
            candidates
        )
        
        print(f"[STAGE 3] ✓ Final results: {len(final_results)} documents")
        print(f"[SIMILARITY] ✅ Complete\n")
        
        return final_results
    
    
    def _stage1_aggregate_similarity(
        self,
        document_id: str,
        candidate_document_ids: Optional[List[str]],
        filters: Optional[Dict]
    ) -> List[ScoredPoint]:
        """
        Stage 1: Fast document-level filtering using aggregate embeddings.
        
        Returns top N candidate documents based on aggregate similarity.
        If candidate_document_ids is provided, only search within those IDs.
        """
        try:
            # Get the new document's aggregate embedding
            new_doc_point = self.qdrant.retrieve(
                collection_name=self.aggregate_collection,
                ids=[document_id]
            )
            
            if not new_doc_point:
                print(f"[ERROR] Document {document_id} not found in aggregates")
                return []
            
            new_doc_vector = new_doc_point[0].vector
            new_doc_payload = new_doc_point[0].payload
            
            print(f"  Retrieved aggregate embedding for {document_id}")
            print(f"  Domain: {new_doc_payload.get('domain')}")
            print(f"  Primary tag: {new_doc_payload.get('primary_tag')}")
            
            # Build Qdrant filter
            qdrant_filter = self._build_qdrant_filter(
                new_doc_payload, 
                filters, 
                document_id,
                candidate_document_ids
            )
            
            # Search for similar documents using aggregate embeddings
            search_results = self.qdrant.search(
                collection_name=self.aggregate_collection,
                query_vector=new_doc_vector,
                limit=self.top_n_candidates,
                query_filter=qdrant_filter,
                score_threshold=self.min_confidence
            )
            
            print(f"  Found {len(search_results)} candidates (similarity > {self.min_confidence})")
            
            return search_results
            
        except Exception as e:
            print(f"[ERROR] Stage 1 failed: {e}")
            return []
    
    
    def _stage2_chunk_similarity(
        self,
        document_id: str,
        candidates: List[ScoredPoint]
    ) -> List[Dict]:
        """
        Stage 2: Detailed chunk-level similarity for top candidates.
        
        For each candidate doc:
        - For each new doc chunk, find most similar chunk in candidate
        - Average the max similarities → final doc similarity
        """
        try:
            # Get all chunks for the new document
            new_doc_chunks = self._get_document_chunks(document_id)
            
            if not new_doc_chunks:
                print(f"[ERROR] No chunks found for document {document_id}")
                return []
            
            print(f"  New doc has {len(new_doc_chunks)} chunks")
            
            detailed_scores = []
            
            for candidate in candidates:
                candidate_id = candidate.payload["document_id"]
                aggregate_score = candidate.score
                
                # Get candidate document chunks
                candidate_chunks = self._get_document_chunks(candidate_id)
                
                if not candidate_chunks:
                    continue
                
                # Compute chunk-level similarity
                chunk_scores = []
                
                for new_chunk in new_doc_chunks:
                    # Find most similar chunk in candidate doc
                    max_similarity = 0.0
                    best_match_text = ""
                    
                    for cand_chunk in candidate_chunks:
                        similarity = self._cosine_similarity(
                            new_chunk["vector"],
                            cand_chunk["vector"]
                        )
                        
                        if similarity > max_similarity:
                            max_similarity = similarity
                            best_match_text = cand_chunk["payload"].get("chunk_text", "")[:100]
                    
                    chunk_scores.append(max_similarity)
                
                # Average max similarities
                avg_chunk_similarity = np.mean(chunk_scores)
                
                # Combine aggregate and chunk scores (weighted average)
                final_score = (0.4 * aggregate_score) + (0.6 * avg_chunk_similarity)
                
                detailed_scores.append({
                    "document_id": candidate_id,
                    "aggregate_score": aggregate_score,
                    "chunk_score": avg_chunk_similarity,
                    "final_score": final_score,
                    "payload": candidate.payload,
                    "chunk_count": len(candidate_chunks)
                })
            
            # Sort by final score
            detailed_scores.sort(key=lambda x: x["final_score"], reverse=True)
            
            print(f"  Computed chunk-level scores for {len(detailed_scores)} candidates")
            
            return detailed_scores
            
        except Exception as e:
            print(f"[ERROR] Stage 2 failed: {e}")
            return []
    
    
    def _stage3_contextual_validation(
        self,
        document_id: str,
        detailed_scores: List[Dict],
        candidates: List[ScoredPoint]
    ) -> List[Dict]:
        """
        Stage 3: Contextual validation and final ranking.
        
        Check for entity matches, shared tags, etc.
        """
        try:
            # Get new document metadata from first candidate search
            new_doc_point = self.qdrant.retrieve(
                collection_name=self.aggregate_collection,
                ids=[document_id]
            )[0]
            
            new_doc_payload = new_doc_point.payload
            new_entity = new_doc_payload.get("entity_name", "").lower()
            new_primary_tag = new_doc_payload.get("primary_tag", "")
            new_secondary_tags = new_doc_payload.get("secondary_tags", {})
            
            final_results = []
            
            for score_data in detailed_scores[:self.top_n_final]:
                candidate_payload = score_data["payload"]
                
                # Contextual boosting
                context_boost = 0.0
                reasons = []
                
                # Same entity name boost
                cand_entity = candidate_payload.get("entity_name", "").lower()
                if new_entity and cand_entity and new_entity == cand_entity:
                    context_boost += 0.1
                    reasons.append(f"Same entity: {candidate_payload.get('entity_name')}")
                
                # Same primary tag boost
                if new_primary_tag == candidate_payload.get("primary_tag"):
                    context_boost += 0.05
                    reasons.append(f"Same document type: {new_primary_tag}")
                
                # Shared secondary tags boost
                cand_secondary = candidate_payload.get("secondary_tags", {})
                if isinstance(new_secondary_tags, dict) and isinstance(cand_secondary, dict):
                    shared_tags = set(new_secondary_tags.keys()) & set(cand_secondary.keys())
                    if shared_tags:
                        context_boost += 0.05
                        reasons.append(f"Shared tags: {len(shared_tags)}")
                
                # Apply boost (cap at 1.0)
                boosted_score = min(1.0, score_data["final_score"] + context_boost)
                
                # Generate link reason
                link_reason = self._generate_link_reason(
                    score_data,
                    reasons,
                    new_doc_payload,
                    candidate_payload
                )
                
                final_results.append({
                    "document_id": score_data["document_id"],
                    "doc_title": candidate_payload.get("doc_title", "Untitled"),
                    "primary_tag": candidate_payload.get("primary_tag"),
                    "entity_name": candidate_payload.get("entity_name"),
                    "similarity_score": round(boosted_score, 4),
                    "aggregate_score": round(score_data["aggregate_score"], 4),
                    "chunk_score": round(score_data["chunk_score"], 4),
                    "link_reason": link_reason,
                    "context_boost": round(context_boost, 4),
                    "payload": candidate_payload
                })
            
            # Filter by minimum confidence
            final_results = [
                r for r in final_results
                if r["similarity_score"] >= self.min_confidence
            ]
            
            print(f"  Final validated results: {len(final_results)}")
            
            return final_results
            
        except Exception as e:
            print(f"[ERROR] Stage 3 failed: {e}")
            return []
    
    
    # ========== HELPER METHODS ==========
    
    def _get_document_chunks(self, document_id: str) -> List[Dict]:
        """Retrieve all chunks for a document"""
        try:
            chunks = self.qdrant.scroll(
                collection_name=self.chunks_collection,
                scroll_filter=Filter(
                    must=[
                        FieldCondition(
                            key="document_id",
                            match=MatchValue(value=document_id)
                        )
                    ]
                ),
                limit=10000  # Adjust based on max chunks per doc
            )
            
            # Extract points from scroll result
            points = chunks[0] if chunks else []
            
            return [
                {
                    "id": point.id,
                    "vector": point.vector,
                    "payload": point.payload
                }
                for point in points
            ]
            
        except Exception as e:
            print(f"[ERROR] Failed to get chunks for {document_id}: {e}")
            return []
    
    
    def _cosine_similarity(self, vec1: List[float], vec2: List[float]) -> float:
        """Compute cosine similarity between two vectors"""
        vec1_np = np.array(vec1)
        vec2_np = np.array(vec2)
        
        dot_product = np.dot(vec1_np, vec2_np)
        norm1 = np.linalg.norm(vec1_np)
        norm2 = np.linalg.norm(vec2_np)
        
        if norm1 == 0 or norm2 == 0:
            return 0.0
        
        return dot_product / (norm1 * norm2)
    
    
    def _build_qdrant_filter(
        self,
        new_doc_payload: Dict,
        custom_filters: Optional[Dict],
        exclude_document_id: str,
        candidate_document_ids: Optional[List[str]] = None
    ) -> Filter:
        """
        Build Qdrant filter for candidate search.
        
        If candidate_document_ids is provided, only search within those IDs (Postgres pre-filtering).
        Otherwise, use traditional filtering (domain, space, user).
        """
        must_conditions = []
        must_not_conditions = []
        
        # Always exclude the new document itself
        must_not_conditions.append(
            FieldCondition(
                key="document_id",
                match=MatchValue(value=exclude_document_id)
            )
        )
        
        # If candidate IDs provided, only search within those
        if candidate_document_ids is not None:
            print(f"  Applying Qdrant filter: restrict to {len(candidate_document_ids)} candidate IDs")
            
            # Filter by candidate document IDs using MatchAny
            from qdrant_client.models import MatchAny
            
            must_conditions.append(
                FieldCondition(
                    key="document_id",
                    match=MatchAny(any=candidate_document_ids)
                )
            )
            
            # Note: We don't add domain/space/user filters - Postgres already did that filtering
        else:
            # Traditional filtering (no Postgres pre-filtering)
            # Filter by domain (same domain)
            domain = new_doc_payload.get("domain")
            if domain:
                must_conditions.append(
                    FieldCondition(
                        key="domain",
                        match=MatchValue(value=domain)
                    )
                )
            
            # Apply custom filters if provided
            if custom_filters:
                if "space_id" in custom_filters:
                    must_conditions.append(
                        FieldCondition(
                            key="space_id",
                            match=MatchValue(value=custom_filters["space_id"])
                        )
                    )
                
                if "user_id" in custom_filters:
                    must_conditions.append(
                        FieldCondition(
                            key="user_id",
                            match=MatchValue(value=custom_filters["user_id"])
                        )
                    )
        
        return Filter(must_not=must_not_conditions, must=must_conditions if must_conditions else None)
    
    
    def _generate_link_reason(
        self,
        score_data: Dict,
        context_reasons: List[str],
        new_doc_payload: Dict,
        candidate_payload: Dict
    ) -> str:
        """Generate human-readable link reason"""
        parts = []
        
        # Similarity score
        parts.append(f"Semantic similarity: {score_data['final_score']:.2f}")
        
        # Context reasons
        if context_reasons:
            parts.extend(context_reasons)
        
        # Document type
        if new_doc_payload.get("primary_tag") == candidate_payload.get("primary_tag"):
            parts.append(f"Both are {candidate_payload.get('primary_tag')} documents")
        
        return " | ".join(parts)