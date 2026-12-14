from enum import Enum


class VueLayout(str, Enum):
    physique = "physique"
    arbre = "arbre"
    timeline = "timeline"
    domaines = "domaines"


class RelationNature(str, Enum):
    deductive = "deductive"
    horizontal = "horizontal"


class YearPrecision(str, Enum):
    exact = "exact"
    circa = "circa"
    century = "century"
    unknown = "unknown"


class FormalizationMaturityLevel(str, Enum):
    none = "none"
    mathlib_linked = "mathlib_linked"
    statement_formalized = "statement_formalized"
    proof_pending = "proof_pending"
    proof_verified = "proof_verified"
    proof_failed = "proof_failed"


class EntityVersionType(str, Enum):
    mathematicien = "mathematicien"
    category = "category"


class NotificationEventType(str, Enum):
    concept_updated = "concept_updated"
    comment_added = "comment_added"
    comment_reply = "comment_reply"
    comment_resolved = "comment_resolved"
    draft_submitted = "draft_submitted"
    draft_approved = "draft_approved"
    draft_rejected = "draft_rejected"
    formalization_verified = "formalization_verified"
    formalization_failed = "formalization_failed"
    system = "system"


class CommentField(str, Enum):
    general = "general"
    nom = "nom"
    type = "type"
    enonce = "enonce"
    category = "category"
    mathematicien = "mathematicien"
    demonstration = "demonstration"
    summary_intuitive = "summary_intuitive"
    historical_context = "historical_context"
    alias = "alias"
    source = "source"
    relation = "relation"
    tag = "tag"
    Historique = "Historique"
    foreign_names = "foreign_names"
    lean_statement = "lean_statement"
    lean_proof = "lean_proof"
