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
