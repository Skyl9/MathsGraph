from datetime import datetime, date
from typing import Any, List, Optional
import uuid
from uuid import UUID as PyUUID

from sqlalchemy import (
    String,
    Integer,
    Boolean,
    DateTime,
    Date,
    Double,
    ForeignKey,
    Text,
    Float,
    CheckConstraint,
    UniqueConstraint,
    Index,
    Table,
    Column,
    Computed,
    func,
    Enum,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.schemas.enums import VueLayout


class Base(DeclarativeBase):
    pass


# --- Tables d'association (Many-to-Many) ---

concept_tags = Table(
    "concept_tags",
    Base.metadata,
    Column("concept_id", Integer, ForeignKey("concepts.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", Integer, ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now()),
    Index("idx_concept_tags_tag_id", "tag_id"),
)

concepts_sources = Table(
    "concepts_sources",
    Base.metadata,
    Column("concept_id", Integer, ForeignKey("concepts.id", ondelete="CASCADE"), primary_key=True),
    Column("source_id", Integer, ForeignKey("sources.id", ondelete="CASCADE"), primary_key=True),
    Index("idx_concepts_sources_source_id", "source_id"),
)


# --- Modèles ---


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    nom: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    parent_id: Mapped[Optional[int]] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"))

    # Relations
    parent: Mapped[Optional["Category"]] = relationship("Category", remote_side=[id], back_populates="children")
    children: Mapped[List["Category"]] = relationship("Category", back_populates="parent")
    concepts: Mapped[List["Concept"]] = relationship("Concept", back_populates="category")
    user_favorites: Mapped[List["UserFavorite"]] = relationship("UserFavorite", back_populates="category")

    __table_args__ = (Index("idx_categories_parent_id", "parent_id"),)


class Mathematicien(Base):
    __tablename__ = "mathematiciens"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    nom: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    date_naissance: Mapped[Optional[date]] = mapped_column(Date)
    date_deces: Mapped[Optional[date]] = mapped_column(Date)
    birth_year: Mapped[Optional[int]] = mapped_column(Integer)
    death_year: Mapped[Optional[int]] = mapped_column(Integer)
    year_precision: Mapped[str] = mapped_column(String(20), nullable=False, server_default="exact")
    biographie: Mapped[Optional[str]] = mapped_column(Text)
    nationalite: Mapped[Optional[str]] = mapped_column(Text)
    domaine: Mapped[Optional[str]] = mapped_column(Text)
    url: Mapped[Optional[str]] = mapped_column(Text)
    recompenses: Mapped[Optional[str]] = mapped_column(Text)
    epoque: Mapped[Optional[str]] = mapped_column(Text)

    # Relations
    concept_links: Mapped[List["ConceptMathematicien"]] = relationship(
        "ConceptMathematicien", back_populates="mathematicien", cascade="all, delete-orphan"
    )
    concepts: Mapped[List["Concept"]] = relationship("Concept", secondary="concept_mathematiciens", viewonly=True)
    user_favorites: Mapped[List["UserFavorite"]] = relationship("UserFavorite", back_populates="mathematicien")

    __table_args__ = (
        CheckConstraint(
            "year_precision IN ('exact', 'circa', 'century', 'unknown')",
            name="chk_mathematiciens_year_precision",
        ),
        Index("idx_mathematiciens_domaine", "domaine"),
    )


class Source(Base):
    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    titre: Mapped[Optional[str]] = mapped_column(Text)
    auteur: Mapped[Optional[str]] = mapped_column(Text)
    annee: Mapped[Optional[int]] = mapped_column(Integer)
    url: Mapped[Optional[str]] = mapped_column(Text)
    type: Mapped[str] = mapped_column(Text, nullable=False)
    doi: Mapped[Optional[str]] = mapped_column(String(255))
    isbn: Mapped[Optional[str]] = mapped_column(String(13))
    date_publication: Mapped[Optional[date]] = mapped_column(Date)
    editeur: Mapped[Optional[str]] = mapped_column(String(255))
    langue: Mapped[Optional[str]] = mapped_column(String(10), server_default="fr")
    abstract: Mapped[Optional[str]] = mapped_column(Text)

    # Relations
    concepts: Mapped[List["Concept"]] = relationship("Concept", secondary=concepts_sources, back_populates="sources")

    __table_args__ = (
        CheckConstraint("type = ANY (ARRAY['livre', 'article', 'site_web', 'autre'])", name="sources_type_check"),
    )


class Tag(Base):
    __tablename__ = "tags"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)

    # Relations
    concepts: Mapped[List["Concept"]] = relationship("Concept", secondary=concept_tags, back_populates="tags")


class Type(Base):
    __tablename__ = "concept_types"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    requires_proof: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")

    # Relations
    concepts: Mapped[List["Concept"]] = relationship("Concept", back_populates="type")
    user_favorites: Mapped[List["UserFavorite"]] = relationship("UserFavorite", back_populates="type")


class ConceptMathematicien(Base):
    __tablename__ = "concept_mathematiciens"

    concept_id: Mapped[int] = mapped_column(ForeignKey("concepts.id", ondelete="CASCADE"), primary_key=True)
    mathematicien_id: Mapped[int] = mapped_column(ForeignKey("mathematiciens.id", ondelete="CASCADE"), primary_key=True)
    attribution_role: Mapped[str] = mapped_column(String(30), primary_key=True, server_default="auteur")
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")

    # Relations
    concept: Mapped["Concept"] = relationship("Concept", back_populates="mathematicien_links")
    mathematicien: Mapped["Mathematicien"] = relationship("Mathematicien", back_populates="concept_links")

    __table_args__ = (
        Index("idx_concept_mathematiciens_mathematicien_id", "mathematicien_id"),
        Index("idx_concept_mathematiciens_concept_order", "concept_id", "display_order"),
    )


class Concept(Base):
    __tablename__ = "concepts"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    nom: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    enonce: Mapped[str] = mapped_column(Text, nullable=False)
    demonstration: Mapped[Optional[str]] = mapped_column(Text)
    verification: Mapped[bool] = mapped_column(Boolean, server_default="false")
    date_modification: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.current_timestamp(), onupdate=func.current_timestamp()
    )
    category_id: Mapped[Optional[int]] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"))
    type_id: Mapped[int] = mapped_column(ForeignKey("concept_types.id", ondelete="RESTRICT"), server_default="1")
    origin_year: Mapped[Optional[int]] = mapped_column(Integer)
    year_precision: Mapped[str] = mapped_column(String(20), nullable=False, server_default="unknown")
    summary_intuitive: Mapped[Optional[str]] = mapped_column(Text)
    historical_context: Mapped[Optional[str]] = mapped_column(Text)
    search_vector: Mapped[Optional[Any]] = mapped_column(
        TSVECTOR,
        Computed(
            "setweight(to_tsvector('french', coalesce(nom, '')), 'A') || "
            "setweight(to_tsvector('french', coalesce(summary_intuitive, '')), 'B') || "
            "setweight(to_tsvector('french', coalesce(enonce, '')), 'C')",
            persisted=True,
        ),
    )

    # Relations
    mathematicien_links: Mapped[List["ConceptMathematicien"]] = relationship(
        "ConceptMathematicien",
        back_populates="concept",
        cascade="all, delete-orphan",
        order_by="ConceptMathematicien.display_order",
    )
    category: Mapped[Optional["Category"]] = relationship("Category", back_populates="concepts")
    type: Mapped["Type"] = relationship("Type", back_populates="concepts")
    aliases: Mapped[List["Alias"]] = relationship("Alias", back_populates="concept", cascade="all, delete-orphan")
    tags: Mapped[List["Tag"]] = relationship("Tag", secondary=concept_tags, back_populates="concepts")
    sources: Mapped[List["Source"]] = relationship("Source", secondary=concepts_sources, back_populates="concepts")
    foreign_names: Mapped[List["ForeignName"]] = relationship(
        "ForeignName", back_populates="concept", cascade="all, delete-orphan"
    )
    positions: Mapped[List["Position"]] = relationship(
        "Position", back_populates="concept", cascade="all, delete-orphan"
    )
    comments: Mapped[List["Comment"]] = relationship("Comment", back_populates="concept", cascade="all, delete-orphan")
    views: Mapped[List["ConceptView"]] = relationship(
        "ConceptView", back_populates="concept", cascade="all, delete-orphan"
    )
    versions: Mapped[List["ConceptVersion"]] = relationship(
        "ConceptVersion", back_populates="concept", cascade="all, delete-orphan"
    )
    contributions: Mapped[List["UserContribution"]] = relationship(
        "UserContribution", back_populates="concept", passive_deletes=True
    )
    user_favorites: Mapped[List["UserFavorite"]] = relationship(
        "UserFavorite", back_populates="concept", cascade="all, delete-orphan"
    )
    notifications: Mapped[List["Notification"]] = relationship(
        "Notification", back_populates="concept", cascade="all, delete-orphan"
    )
    drafts: Mapped[List["ConceptDraft"]] = relationship(
        "ConceptDraft", back_populates="concept", cascade="all, delete-orphan"
    )
    changesets: Mapped[List["Changeset"]] = relationship(
        "Changeset", back_populates="concept", cascade="all, delete-orphan"
    )
    formalization: Mapped[Optional["ConceptFormalization"]] = relationship(
        "ConceptFormalization", back_populates="concept", uselist=False, cascade="all, delete-orphan"
    )

    # Relations (Self-referencing through Relation table)
    outgoing_relations: Mapped[List["Relation"]] = relationship(
        "Relation", foreign_keys="[Relation.concept_source]", back_populates="source_concept"
    )
    incoming_relations: Mapped[List["Relation"]] = relationship(
        "Relation", foreign_keys="[Relation.concept_cible]", back_populates="target_concept"
    )

    __table_args__ = (
        CheckConstraint(
            "year_precision IN ('exact', 'circa', 'century', 'unknown')",
            name="chk_concepts_year_precision",
        ),
        Index("idx_concepts_date_modification", "date_modification"),
        Index("idx_concepts_category_id", "category_id"),
        Index("idx_concepts_type_id", "type_id"),
        Index("idx_concepts_search_vector", "search_vector", postgresql_using="gin"),
        Index("idx_concepts_nom_trgm", "nom", postgresql_using="gin", postgresql_ops={"nom": "gin_trgm_ops"}),
    )


class Alias(Base):
    __tablename__ = "aliases"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    concept_id: Mapped[int] = mapped_column(ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False)
    alias: Mapped[str] = mapped_column(Text, unique=True, nullable=False)

    # Relations
    concept: Mapped["Concept"] = relationship("Concept", back_populates="aliases")

    __table_args__ = (
        Index("idx_aliases_concept_id", "concept_id"),
        Index("idx_aliases_alias_trgm", "alias", postgresql_using="gin", postgresql_ops={"alias": "gin_trgm_ops"}),
    )


class ForeignName(Base):
    __tablename__ = "foreign_names"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    translated_name: Mapped[str] = mapped_column(Text, nullable=False)
    language_code: Mapped[str] = mapped_column(Text, nullable=False)
    concept_id: Mapped[int] = mapped_column(ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False)

    # Relations
    concept: Mapped["Concept"] = relationship("Concept", back_populates="foreign_names")

    __table_args__ = (
        Index("idx_foreign_names_language_code", "language_code"),
        Index("idx_foreign_names_concept_language", "concept_id", "language_code"),
    )


class Position(Base):
    __tablename__ = "positions"

    vue: Mapped[VueLayout] = mapped_column(Enum(VueLayout, native_enum=False, length=100), primary_key=True)
    concept_id: Mapped[int] = mapped_column(ForeignKey("concepts.id", ondelete="CASCADE"), primary_key=True)
    x: Mapped[float] = mapped_column(Float, nullable=False)
    y: Mapped[float] = mapped_column(Float, nullable=False)
    z: Mapped[float] = mapped_column(Float, nullable=False)

    # Relations
    concept: Mapped["Concept"] = relationship("Concept", back_populates="positions")

    __table_args__ = (
        CheckConstraint(
            "vue IN ('physique', 'arbre', 'timeline', 'domaines')",
            name="chk_positions_vue",
        ),
        Index("idx_positions_concept_id", "concept_id"),
    )


class Relation(Base):
    __tablename__ = "relations"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    concept_source: Mapped[int] = mapped_column(ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False)
    concept_cible: Mapped[int] = mapped_column(ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False)
    type_relation: Mapped[str] = mapped_column(Text, nullable=False)
    relation_nature: Mapped[str] = mapped_column(String(20), nullable=False, server_default="deductive")
    description: Mapped[Optional[str]] = mapped_column(Text)

    # Relations
    source_concept: Mapped["Concept"] = relationship(
        "Concept", foreign_keys=[concept_source], back_populates="outgoing_relations"
    )
    target_concept: Mapped["Concept"] = relationship(
        "Concept", foreign_keys=[concept_cible], back_populates="incoming_relations"
    )

    __table_args__ = (
        CheckConstraint(
            "type_relation = ANY (ARRAY['utilise', 'implication', 'equivalence', 'reciproque'])",
            name="relations_type_relation_check",
        ),
        CheckConstraint(
            "((type_relation = ANY (ARRAY['utilise', 'implication'])) AND relation_nature = 'deductive') "
            "OR ((type_relation = ANY (ARRAY['equivalence', 'reciproque'])) AND relation_nature = 'horizontal')",
            name="chk_relations_type_nature",
        ),
        CheckConstraint("concept_source <> concept_cible", name="chk_relations_no_self_loop"),
        UniqueConstraint("concept_source", "concept_cible", "type_relation", name="uq_relations_source_cible_type"),
        Index("idx_relations_cible", "concept_cible"),
        Index("idx_relations_source", "concept_source"),
    )


class User(Base):
    __tablename__ = "users"

    id: Mapped[PyUUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    role: Mapped[str] = mapped_column(String(20), server_default="user", nullable=False)
    last_login: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    preferred_language: Mapped[Optional[str]] = mapped_column(String(10), server_default="fr")
    avatar_url: Mapped[Optional[str]] = mapped_column(String(255))
    bio: Mapped[Optional[str]] = mapped_column(Text)

    # Relations
    comments: Mapped[List["Comment"]] = relationship("Comment", foreign_keys="[Comment.user_id]", back_populates="user")
    favorites: Mapped[List["UserFavorite"]] = relationship("UserFavorite", back_populates="user")
    contributions: Mapped[List["UserContribution"]] = relationship("UserContribution", back_populates="user")
    sessions: Mapped[List["UserSession"]] = relationship("UserSession", back_populates="user")
    reset_tokens: Mapped[List["PasswordResetToken"]] = relationship("PasswordResetToken", back_populates="user")
    modified_versions: Mapped[List["ConceptVersion"]] = relationship("ConceptVersion", back_populates="modifier")
    notifications: Mapped[List["Notification"]] = relationship(
        "Notification", foreign_keys="[Notification.user_id]", back_populates="user", cascade="all, delete-orphan"
    )
    drafts: Mapped[List["ConceptDraft"]] = relationship(
        "ConceptDraft",
        foreign_keys="[ConceptDraft.user_id]",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    mcp_tokens: Mapped[List["McpAgentToken"]] = relationship(
        "McpAgentToken", back_populates="user", cascade="all, delete-orphan"
    )
    changesets: Mapped[List["Changeset"]] = relationship("Changeset", back_populates="user")

    __table_args__ = (CheckConstraint("role = ANY (ARRAY['admin', 'user', 'moderator'])", name="users_role_check"),)


class Comment(Base):
    __tablename__ = "comments"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    concept_id: Mapped[int] = mapped_column(
        ForeignKey("concepts.id", onupdate="CASCADE", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[Optional[PyUUID]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    parent_id: Mapped[Optional[int]] = mapped_column(ForeignKey("comments.id", onupdate="CASCADE", ondelete="CASCADE"))
    is_deleted: Mapped[bool] = mapped_column(Boolean, server_default="false")
    field: Mapped[str] = mapped_column(Text, nullable=False)
    is_resolved: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    resolved_by: Mapped[Optional[PyUUID]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    # Relations
    concept: Mapped["Concept"] = relationship("Concept", back_populates="comments")
    user: Mapped[Optional["User"]] = relationship("User", foreign_keys=[user_id], back_populates="comments")
    resolver: Mapped[Optional["User"]] = relationship("User", foreign_keys=[resolved_by])
    parent: Mapped[Optional["Comment"]] = relationship("Comment", remote_side=[id], back_populates="children")
    children: Mapped[List["Comment"]] = relationship("Comment", back_populates="parent")

    __table_args__ = (
        CheckConstraint("(parent_id IS NULL) OR (parent_id <> id)", name="chk_parent_not_self"),
        CheckConstraint(
            "field IN ('general', 'nom', 'type', 'enonce', 'category', 'mathematicien', "
            "'demonstration', 'summary_intuitive', 'historical_context', 'alias', 'source', "
            "'relation', 'tag', 'Historique', 'foreign_names', 'lean_statement', 'lean_proof')",
            name="chk_comments_field",
        ),
        Index("idx_comments_concept_id", "concept_id"),
        Index("idx_comments_parent_id", "parent_id"),
        Index("idx_comments_user_id", "user_id"),
        Index("idx_comments_created_at", "created_at"),
        Index("idx_comments_resolved_by", "resolved_by"),
    )


class ConceptView(Base):
    __tablename__ = "concept_views"

    concept_id: Mapped[int] = mapped_column(ForeignKey("concepts.id", ondelete="CASCADE"), primary_key=True)
    view_date: Mapped[date] = mapped_column(Date, primary_key=True, server_default=text("CURRENT_DATE"))
    view_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    auth_view_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")

    # Relations
    concept: Mapped["Concept"] = relationship("Concept", back_populates="views")


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[PyUUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token_sha256: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    used: Mapped[bool] = mapped_column(Boolean, server_default="false")

    # Relations
    user: Mapped["User"] = relationship("User", back_populates="reset_tokens")

    __table_args__ = (
        Index("idx_password_reset_tokens_user_id", "user_id"),
        Index("idx_password_reset_tokens_expires_at", "expires_at"),
    )


class UserContribution(Base):
    __tablename__ = "user_contributions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[PyUUID]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    concept_id: Mapped[Optional[int]] = mapped_column(ForeignKey("concepts.id", ondelete="SET NULL"))
    action_type: Mapped[Optional[str]] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    details: Mapped[Optional[dict]] = mapped_column(JSONB)

    # Relations
    user: Mapped[Optional["User"]] = relationship("User", back_populates="contributions")
    concept: Mapped[Optional["Concept"]] = relationship("Concept", back_populates="contributions")

    __table_args__ = (
        Index("idx_user_contributions_created_at", "created_at"),
        Index("idx_user_contributions_user_id", "user_id"),
        Index("idx_user_contributions_concept_id", "concept_id"),
    )


class UserFavorite(Base):
    __tablename__ = "user_favorites"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[PyUUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    concept_id: Mapped[Optional[int]] = mapped_column(ForeignKey("concepts.id", ondelete="CASCADE"))
    category_id: Mapped[Optional[int]] = mapped_column(ForeignKey("categories.id", ondelete="CASCADE"))
    mathematicien_id: Mapped[Optional[int]] = mapped_column(ForeignKey("mathematiciens.id", ondelete="CASCADE"))
    type_id: Mapped[Optional[int]] = mapped_column(ForeignKey("concept_types.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    notify_on_change: Mapped[bool] = mapped_column(Boolean, server_default="false")

    # Relations
    user: Mapped["User"] = relationship("User", back_populates="favorites")
    concept: Mapped[Optional["Concept"]] = relationship("Concept", back_populates="user_favorites")
    category: Mapped[Optional["Category"]] = relationship("Category", back_populates="user_favorites")
    mathematicien: Mapped[Optional["Mathematicien"]] = relationship("Mathematicien", back_populates="user_favorites")
    type: Mapped[Optional["Type"]] = relationship("Type", back_populates="user_favorites")

    __table_args__ = (
        CheckConstraint(
            "(CASE WHEN concept_id IS NOT NULL THEN 1 ELSE 0 END + "
            "CASE WHEN category_id IS NOT NULL THEN 1 ELSE 0 END + "
            "CASE WHEN mathematicien_id IS NOT NULL THEN 1 ELSE 0 END + "
            "CASE WHEN type_id IS NOT NULL THEN 1 ELSE 0 END) = 1",
            name="chk_single_favorite_target",
        ),
        Index("idx_user_favorites_user_id", "user_id"),
        Index("idx_user_favorites_concept_id", "concept_id"),
        Index("idx_user_favorites_category_id", "category_id"),
        Index("idx_user_favorites_mathematicien_id", "mathematicien_id"),
        Index("idx_user_favorites_type_id", "type_id"),
        Index(
            "uq_user_favorites_concept",
            "user_id",
            "concept_id",
            unique=True,
            postgresql_where=text("concept_id IS NOT NULL"),
        ),
        Index(
            "uq_user_favorites_category",
            "user_id",
            "category_id",
            unique=True,
            postgresql_where=text("category_id IS NOT NULL"),
        ),
        Index(
            "uq_user_favorites_mathematicien",
            "user_id",
            "mathematicien_id",
            unique=True,
            postgresql_where=text("mathematicien_id IS NOT NULL"),
        ),
        Index(
            "uq_user_favorites_type",
            "user_id",
            "type_id",
            unique=True,
            postgresql_where=text("type_id IS NOT NULL"),
        ),
    )


class UserSession(Base):
    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[PyUUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    jti: Mapped[PyUUID] = mapped_column(unique=True, nullable=False, default=uuid.uuid4)
    token_sha256: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # Relations
    user: Mapped["User"] = relationship("User", back_populates="sessions")

    __table_args__ = (
        Index("idx_user_sessions_user_id", "user_id"),
        Index("idx_user_sessions_expires_at", "expires_at"),
    )


class McpAgentToken(Base):
    __tablename__ = "mcp_agent_tokens"

    id: Mapped[PyUUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[PyUUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    agent_name: Mapped[str] = mapped_column(String(100), nullable=False)
    token_prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    token_sha256: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    scopes: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[\"read\"]'::jsonb"))
    publication_mode: Mapped[str] = mapped_column(String(20), nullable=False, server_default="manual_review")
    rate_limit_per_hour: Mapped[int] = mapped_column(Integer, nullable=False, server_default="60")
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    # Relations
    user: Mapped["User"] = relationship("User", back_populates="mcp_tokens")
    changesets: Mapped[List["Changeset"]] = relationship("Changeset", back_populates="mcp_token")

    __table_args__ = (
        Index("idx_mcp_agent_tokens_user_id", "user_id"),
        Index("idx_mcp_agent_tokens_expires_at", "expires_at"),
    )


class Changeset(Base):
    __tablename__ = "changesets"

    id: Mapped[PyUUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    concept_id: Mapped[Optional[int]] = mapped_column(ForeignKey("concepts.id", ondelete="CASCADE"))
    user_id: Mapped[Optional[PyUUID]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    mcp_token_id: Mapped[Optional[PyUUID]] = mapped_column(ForeignKey("mcp_agent_tokens.id", ondelete="SET NULL"))
    edit_source: Mapped[str] = mapped_column(String(20), nullable=False)
    summary: Mapped[Optional[str]] = mapped_column(Text)
    is_rolled_back: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    rolled_back_by_changeset_id: Mapped[Optional[PyUUID]] = mapped_column(
        ForeignKey("changesets.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    # Relations
    concept: Mapped[Optional["Concept"]] = relationship("Concept", back_populates="changesets")
    user: Mapped[Optional["User"]] = relationship("User", back_populates="changesets")
    mcp_token: Mapped[Optional["McpAgentToken"]] = relationship("McpAgentToken", back_populates="changesets")
    versions: Mapped[List["ConceptVersion"]] = relationship("ConceptVersion", back_populates="changeset")
    entity_versions: Mapped[List["EntityVersion"]] = relationship("EntityVersion", back_populates="changeset")

    __table_args__ = (
        CheckConstraint("edit_source IN ('web', 'draft', 'mcp', 'rollback')", name="chk_changesets_edit_source"),
        Index("idx_changesets_concept_created", "concept_id", created_at.desc()),
        Index("idx_changesets_user_id", "user_id"),
        Index("idx_changesets_mcp_token_id", "mcp_token_id"),
    )


class ConceptVersion(Base):
    __tablename__ = "concept_versions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    concept_id: Mapped[int] = mapped_column(ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False)
    modified_by: Mapped[Optional[PyUUID]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    modified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    field_modified: Mapped[str] = mapped_column(String(50), nullable=False)
    old_value: Mapped[Optional[str]] = mapped_column(Text)
    new_value: Mapped[Optional[str]] = mapped_column(Text)
    version_number: Mapped[Optional[int]] = mapped_column(Integer)
    global_version: Mapped[Optional[int]] = mapped_column(Integer)
    is_rollback: Mapped[bool] = mapped_column(Boolean, server_default="false")
    note: Mapped[Optional[str]] = mapped_column(Text)
    changeset_id: Mapped[Optional[PyUUID]] = mapped_column(ForeignKey("changesets.id", ondelete="SET NULL"))
    mcp_token_id: Mapped[Optional[PyUUID]] = mapped_column(ForeignKey("mcp_agent_tokens.id", ondelete="SET NULL"))

    # Relations
    concept: Mapped["Concept"] = relationship("Concept", back_populates="versions")
    modifier: Mapped[Optional["User"]] = relationship("User", back_populates="modified_versions")
    changeset: Mapped[Optional["Changeset"]] = relationship("Changeset", back_populates="versions")

    __table_args__ = (
        Index("idx_concept_versions_concept_id", "concept_id"),
        Index("idx_concept_versions_modified_at", "modified_at"),
        Index("idx_concept_versions_modified_by", "modified_by"),
        Index("idx_concept_versions_changeset_id", "changeset_id"),
        Index("idx_concept_versions_mcp_token_id", "mcp_token_id"),
    )


class ApiMetricDaily(Base):
    __tablename__ = "api_metrics_daily"

    metric_date: Mapped[date] = mapped_column(Date, primary_key=True)
    method: Mapped[str] = mapped_column(String(10), primary_key=True)
    endpoint: Mapped[str] = mapped_column(String(255), primary_key=True)
    hits: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    error_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    total_duration_ms: Mapped[float] = mapped_column(Double, nullable=False, server_default="0.0")

    __table_args__ = (Index("idx_api_metrics_daily_date", metric_date.desc()),)


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[PyUUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    concept_id: Mapped[Optional[int]] = mapped_column(ForeignKey("concepts.id", ondelete="CASCADE"))
    event_type: Mapped[str] = mapped_column(String(50), nullable=False, server_default="concept_updated")
    actor_id: Mapped[Optional[PyUUID]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    event_metadata: Mapped[Optional[dict[str, Any]]] = mapped_column("metadata", JSONB)

    # Relations
    user: Mapped["User"] = relationship("User", foreign_keys=[user_id], back_populates="notifications")
    actor: Mapped[Optional["User"]] = relationship("User", foreign_keys=[actor_id])
    concept: Mapped[Optional["Concept"]] = relationship("Concept", back_populates="notifications")

    __table_args__ = (
        CheckConstraint(
            "event_type IN ('concept_updated', 'comment_added', 'comment_reply', 'comment_resolved', "
            "'draft_submitted', 'draft_approved', 'draft_rejected', "
            "'formalization_verified', 'formalization_failed', 'system')",
            name="chk_notifications_event_type",
        ),
        Index("idx_notifications_user_id_is_read", "user_id", "is_read"),
        Index(
            "idx_notifications_user_unread",
            "user_id",
            created_at.desc(),
            postgresql_where=text("is_read = false"),
        ),
        Index("idx_notifications_concept_id", "concept_id"),
        Index("idx_notifications_actor_id", "actor_id"),
    )


class ConceptDraft(Base):
    __tablename__ = "concept_drafts"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[PyUUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    concept_id: Mapped[Optional[int]] = mapped_column(ForeignKey("concepts.id", ondelete="CASCADE"))
    draft_data: Mapped[dict] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="draft")
    mcp_token_id: Mapped[Optional[PyUUID]] = mapped_column(ForeignKey("mcp_agent_tokens.id", ondelete="SET NULL"))
    agent_summary: Mapped[Optional[str]] = mapped_column(Text)
    base_global_version: Mapped[Optional[int]] = mapped_column(Integer)
    reviewed_by: Mapped[Optional[PyUUID]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # Relations
    user: Mapped["User"] = relationship("User", foreign_keys=[user_id], back_populates="drafts")
    reviewer: Mapped[Optional["User"]] = relationship("User", foreign_keys=[reviewed_by])
    concept: Mapped[Optional["Concept"]] = relationship("Concept", back_populates="drafts")

    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'pending_review', 'approved', 'rejected', 'superseded')",
            name="chk_concept_drafts_status",
        ),
        Index("idx_concept_drafts_user_id", "user_id"),
        Index("idx_concept_drafts_concept_id", "concept_id"),
        Index("idx_concept_drafts_user_status", "user_id", "status"),
        Index("idx_concept_drafts_concept_status", "concept_id", "status"),
        Index("idx_concept_drafts_mcp_token_id", "mcp_token_id"),
    )


class ConceptFormalization(Base):
    __tablename__ = "concept_formalizations"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    concept_id: Mapped[int] = mapped_column(ForeignKey("concepts.id", ondelete="CASCADE"), unique=True, nullable=False)
    maturity_level: Mapped[str] = mapped_column(String(30), nullable=False, server_default="none")
    mathlib_identifier: Mapped[Optional[str]] = mapped_column(String(255))
    doc_gen4_url: Mapped[Optional[str]] = mapped_column(Text)
    lean_toolchain: Mapped[Optional[str]] = mapped_column(String(100))
    mathlib_commit: Mapped[Optional[str]] = mapped_column(String(64))
    lean_code: Mapped[Optional[str]] = mapped_column(Text)
    source_sha256: Mapped[Optional[str]] = mapped_column(String(64))
    compiler_output: Mapped[Optional[str]] = mapped_column(Text)
    axioms_used: Mapped[Optional[list]] = mapped_column(JSONB)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    updated_by: Mapped[Optional[PyUUID]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    # Relations
    concept: Mapped["Concept"] = relationship("Concept", back_populates="formalization")
    updater: Mapped[Optional["User"]] = relationship("User", foreign_keys=[updated_by])

    __table_args__ = (
        CheckConstraint(
            "maturity_level IN ('none', 'mathlib_linked', 'statement_formalized', 'proof_pending', 'proof_verified', 'proof_failed')",
            name="chk_concept_formalizations_maturity_level",
        ),
        Index("idx_concept_formalizations_maturity_level", "maturity_level"),
        Index("idx_concept_formalizations_mathlib_identifier", "mathlib_identifier"),
    )


class EntityVersion(Base):
    __tablename__ = "entity_versions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    entity_type: Mapped[str] = mapped_column(String(30), nullable=False)
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False)
    changeset_id: Mapped[Optional[PyUUID]] = mapped_column(ForeignKey("changesets.id", ondelete="SET NULL"))
    modified_by: Mapped[Optional[PyUUID]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    modified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    field_modified: Mapped[str] = mapped_column(String(50), nullable=False)
    old_value: Mapped[Optional[str]] = mapped_column(Text)
    new_value: Mapped[Optional[str]] = mapped_column(Text)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    is_rollback: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    note: Mapped[Optional[str]] = mapped_column(Text)

    # Relations
    changeset: Mapped[Optional["Changeset"]] = relationship("Changeset", back_populates="entity_versions")
    modifier: Mapped[Optional["User"]] = relationship("User", foreign_keys=[modified_by])

    __table_args__ = (
        CheckConstraint(
            "entity_type IN ('mathematicien', 'category')",
            name="chk_entity_versions_entity_type",
        ),
        Index("idx_entity_versions_entity", "entity_type", "entity_id"),
        Index("idx_entity_versions_changeset_id", "changeset_id"),
        Index("idx_entity_versions_modified_by", "modified_by"),
        Index("idx_entity_versions_modified_at", "modified_at"),
    )
