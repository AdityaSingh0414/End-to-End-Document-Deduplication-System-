"""SQLAlchemy table definitions for sessions, PDFs, pages, duplicate clusters, and matches."""

from datetime import datetime
from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    Boolean,
    DateTime,
    Text,
    LargeBinary,
    ForeignKey,
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


class UploadSession(Base):
    """One analysis run, including its status, input totals, timing, and relationships."""

    __tablename__ = "upload_sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    status = Column(String(20), default="PENDING")  # PENDING, PROCESSING, COMPLETED, FINALIZED, FAILED
    total_documents = Column(Integer, default=0)
    total_pages = Column(Integer, default=0)
    processing_time = Column(Float, default=0.0)
    # Pairwise evaluation counters (persisted so dashboards/reports show real telemetry)
    total_comparisons = Column(Integer, default=0)
    akaze_comparisons = Column(Integer, default=0)
    finalized_at = Column(DateTime, nullable=True)

    documents = relationship("Document", back_populates="session", cascade="all, delete-orphan")
    clusters = relationship("DuplicateCluster", back_populates="session", cascade="all, delete-orphan")
    matches = relationship("MatchRecord", back_populates="session", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<UploadSession(id={self.id}, status='{self.status}')>"


class Document(Base):
    """A source PDF saved for an upload session."""

    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(Integer, ForeignKey("upload_sessions.id", ondelete="CASCADE"), nullable=False)
    filename = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    total_pages = Column(Integer, default=0)
    file_size = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

    session = relationship("UploadSession", back_populates="documents")
    pages = relationship("PageRecord", back_populates="document", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Document(id={self.id}, filename='{self.filename}', pages={self.total_pages})>"


class PageRecord(Base):
    """One 1-based page and its stored pHash, A-KAZE descriptors, and extracted text."""

    __tablename__ = "page_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    page_number = Column(Integer, nullable=False)  # 1-based index
    phash = Column(String(64), default="", nullable=True)
    akaze_des = Column(LargeBinary, nullable=True)
    akaze_rows = Column(Integer, default=0)
    akaze_cols = Column(Integer, default=0)
    extracted_text = Column(Text, default="", nullable=True)
    processed_at = Column(DateTime, default=datetime.utcnow)

    document = relationship("Document", back_populates="pages")
    cluster_memberships = relationship("ClusterMember", back_populates="page", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<PageRecord(id={self.id}, doc_id={self.document_id}, p={self.page_number})>"


class DuplicateCluster(Base):
    """A group of pages considered duplicates during one upload session."""

    __tablename__ = "duplicate_clusters"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(Integer, ForeignKey("upload_sessions.id", ondelete="CASCADE"), nullable=False)
    cluster_index = Column(Integer, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    session = relationship("UploadSession", back_populates="clusters")
    members = relationship("ClusterMember", back_populates="cluster", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<DuplicateCluster(id={self.id}, index={self.cluster_index}, session={self.session_id})>"


class ClusterMember(Base):
    """A page's membership in a cluster, including its review state and match evidence."""

    __tablename__ = "cluster_members"

    id = Column(Integer, primary_key=True, autoincrement=True)
    cluster_id = Column(Integer, ForeignKey("duplicate_clusters.id", ondelete="CASCADE"), nullable=False)
    page_id = Column(Integer, ForeignKey("page_records.id", ondelete="CASCADE"), nullable=False)
    match_stage = Column(String(20), default="pHash")  # pHash, A-KAZE, OCR, etc.
    phash_distance = Column(Integer, default=-1)
    akaze_matches = Column(Integer, default=0)
    similarity_score = Column(Float, default=0.0)
    confidence = Column(String(20), default="HIGH")  # VERY HIGH, HIGH, MEDIUM, LOW
    active = Column(Boolean, default=True)
    review_status = Column(String(30), default="PENDING")  # PENDING, CONFIRMED_DUPLICATE, NOT_DUPLICATE
    reviewed_at = Column(DateTime, nullable=True)

    cluster = relationship("DuplicateCluster", back_populates="members")
    page = relationship("PageRecord", back_populates="cluster_memberships")

    def __repr__(self):
        return f"<ClusterMember(id={self.id}, cluster={self.cluster_id}, page={self.page_id}, active={self.active})>"


class MatchRecord(Base):
    """Pairwise duplicate evidence retained for reports and audits."""

    __tablename__ = "match_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(Integer, ForeignKey("upload_sessions.id", ondelete="CASCADE"), nullable=False)
    page_a_id = Column(Integer, ForeignKey("page_records.id", ondelete="CASCADE"), nullable=False)
    page_b_id = Column(Integer, ForeignKey("page_records.id", ondelete="CASCADE"), nullable=False)
    phash_distance = Column(Integer, default=-1)
    akaze_matches = Column(Integer, default=0)
    match_stage = Column(String(50), default="pHash")
    similarity_score = Column(Float, default=0.0)
    confidence = Column(String(20), default="HIGH")
    is_duplicate = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    session = relationship("UploadSession", back_populates="matches")
    page_a = relationship("PageRecord", foreign_keys=[page_a_id])
    page_b = relationship("PageRecord", foreign_keys=[page_b_id])

    def __repr__(self):
        return f"<MatchRecord(id={self.id}, {self.page_a_id}<->{self.page_b_id}, sim={self.similarity_score:.1f})>"
