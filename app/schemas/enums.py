from enum import Enum


class VueLayout(str, Enum):
    physique = "physique"
    grille = "grille"
    arbre = "arbre"
    timeline = "timeline"
    domaines = "domaines"


class YearPrecision(str, Enum):
    exact = "exact"
    circa = "circa"
    century = "century"
    unknown = "unknown"
