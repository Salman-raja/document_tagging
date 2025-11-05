import sys, os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


from sqlalchemy import (
    Column, String, Text, Boolean, Date, DateTime, JSON, ARRAY,
    BigInteger, Float, ForeignKey, DECIMAL, func, UUID, UniqueConstraint
)
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime
import uuid

Base = declarative_base()

# -----------------------------
# Documents Table
# -----------------------------
class Document(Base):
    __tablename__ = "documents"

    document_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    doc_title = Column(Text, nullable=False)
    file_path = Column(Text, nullable=False)
    file_type = Column(String(20), nullable=False)
    file_size_bytes = Column(BigInteger)
    checksum = Column(String(128))
    storage_url = Column(Text)

    # CONTEXTUAL PLACEMENT
    space_id = Column(UUID(as_uuid=True))
    space_name = Column(Text)
    space_type = Column(String(50))
    folder_id = Column(UUID(as_uuid=True))
    project_id = Column(UUID(as_uuid=True))
    task_id = Column(UUID(as_uuid=True))
    user_id = Column(UUID(as_uuid=True))

    # HOT TAGS
    domain = Column(String(50), nullable=False)
    primary_tag = Column(String(100), nullable=False)
    entity_name = Column(String(255))
    document_number = Column(String(100))
    related_number = Column(String(100))
    document_date = Column(Date)

    # COLD TAGS
    secondary_tags = Column(JSON)
    keywords = Column(ARRAY(Text))

    # NLP/AI
    extracted_text = Column(Text)
    embedding_vector_id = Column(String(64))
    language = Column(String(10))

    # AUDIT
    ai_generated = Column(Boolean, default=True)
    last_edited_by = Column(UUID(as_uuid=True))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            "document_id": str(self.document_id),
            "doc_title": self.doc_title,
            "file_path": self.file_path,
            "file_type": self.file_type,
            "file_size_bytes": self.file_size_bytes,
            "checksum": self.checksum,
            "storage_url": self.storage_url,
            "space_id": str(self.space_id) if self.space_id else None,
            "domain": self.domain,
            "primary_tag": self.primary_tag,
            "entity_name": self.entity_name,
            "document_number": self.document_number,
            "related_number": self.related_number,
            "document_date": self.document_date.isoformat() if self.document_date else None,
            "secondary_tags": self.secondary_tags,
            "keywords": self.keywords,
            "extracted_text": self.extracted_text,
            "embedding_vector_id": self.embedding_vector_id,
            "language": self.language,
            "ai_generated": self.ai_generated,
            "last_edited_by": str(self.last_edited_by) if self.last_edited_by else None,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


# -----------------------------
# Document Links Table
# -----------------------------
class DocumentLink(Base):
    __tablename__ = "document_links"

    link_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_doc_id = Column(UUID(as_uuid=True), ForeignKey("documents.document_id", ondelete="CASCADE"))
    target_doc_id = Column(UUID(as_uuid=True), ForeignKey("documents.document_id", ondelete="CASCADE"))
    link_type = Column(String(50), nullable=False)
    link_reason = Column(Text)
    confidence = Column(DECIMAL(3, 2))
    created_by = Column(String(20), default="AI")
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint("source_doc_id", "target_doc_id", "link_type", name="uq_doc_links"),
    )

    def to_dict(self):
        return {
            "link_id": str(self.link_id),
            "source_doc_id": str(self.source_doc_id),
            "target_doc_id": str(self.target_doc_id),
            "link_type": self.link_type,
            "link_reason": self.link_reason,
            "confidence": float(self.confidence) if self.confidence else None,
            "created_by": self.created_by,
            "created_at": self.created_at.isoformat(),
        }


# -----------------------------
# Tag Changes Table
# -----------------------------
class TagChange(Base):
    __tablename__ = "tag_changes"

    change_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.document_id", ondelete="CASCADE"))
    edit_type = Column(String(50), nullable=False)
    changed_field = Column(String(100))
    old_value = Column(Text)
    new_value = Column(Text)
    changed_by = Column(UUID(as_uuid=True))
    change_reason = Column(Text)
    changed_at = Column(DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "change_id": str(self.change_id),
            "document_id": str(self.document_id),
            "edit_type": self.edit_type,
            "changed_field": self.changed_field,
            "old_value": self.old_value,
            "new_value": self.new_value,
            "changed_by": str(self.changed_by) if self.changed_by else None,
            "change_reason": self.change_reason,
            "changed_at": self.changed_at.isoformat(),
        }
