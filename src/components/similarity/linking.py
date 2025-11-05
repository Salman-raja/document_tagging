from typing import List, Dict, Optional
from uuid import UUID
from sqlalchemy.orm import Session
from datetime import datetime
from core.models import DocumentLink


class DocumentLinker:
    """
    Create and manage document-to-document links in Postgres.
    """
    
    def __init__(self, db_session: Session):
        """
        Initialize the document linker.
        
        Args:
            db_session: SQLAlchemy database session
        """
        self.db = db_session
        print(f"[LINKER] Initialized")
    
    
    def create_links(
        self,
        source_document_id: str,
        similar_documents: List[Dict],
        link_type: str = "semantic_similarity"
    ) -> List[str]:
        """
        Create links between source document and similar documents.
        
        Args:
            source_document_id: UUID of the source document
            similar_documents: List of similar docs from similarity comparator
            link_type: Type of link (default: semantic_similarity)
        
        Returns:
            List of created link IDs
        """
        print(f"\n[LINKER] Creating links for document: {source_document_id}")
        
        created_links = []
        
        for similar_doc in similar_documents:
            try:
                link = DocumentLink(
                    source_doc_id=UUID(source_document_id),
                    target_doc_id=UUID(similar_doc["document_id"]),
                    link_type=link_type,
                    link_reason=similar_doc.get("link_reason", "Semantic similarity"),
                    confidence=similar_doc.get("similarity_score", 0.0),
                    created_by="AI",
                    created_at=datetime.utcnow()
                )
                
                self.db.add(link)
                self.db.flush()  # Get the link_id
                
                created_links.append(str(link.link_id))
                
                print(f"  ✓ Linked to: {similar_doc.get('doc_title', 'Untitled')}")
                print(f"    Confidence: {similar_doc.get('similarity_score'):.2f}")
                print(f"    Reason: {similar_doc.get('link_reason')}")
                
            except Exception as e:
                print(f"  ✗ Failed to create link: {e}")
                continue
        
        # Commit all links
        try:
            self.db.commit()
            print(f"\n[LINKER] ✅ Created {len(created_links)} links")
        except Exception as e:
            print(f"[ERROR] Failed to commit links: {e}")
            self.db.rollback()
            return []
        
        return created_links
    
    
    def get_linked_documents(
        self,
        document_id: str,
        link_type: Optional[str] = None
    ) -> List[Dict]:
        """
        Retrieve all documents linked to a given document.
        
        Args:
            document_id: UUID of the document
            link_type: Optional filter by link type
        
        Returns:
            List of linked documents with link metadata
        """
        try:
            query = self.db.query(DocumentLink).filter(
                DocumentLink.source_doc_id == UUID(document_id)
            )
            
            if link_type:
                query = query.filter(DocumentLink.link_type == link_type)
            
            links = query.order_by(DocumentLink.confidence.desc()).all()
            
            return [link.to_dict() for link in links]
            
        except Exception as e:
            print(f"[ERROR] Failed to get linked documents: {e}")
            return []