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
