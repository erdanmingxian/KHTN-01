#hybrid_ranker.py
from KHTN01.config.settings import settings
class HybridRanker:

    def calculate_score(self, vector_sim, graph_connectivity, entity_coverage):

        score = (
            settings.ALPHA * graph_connectivity +
            settings.BETA * entity_coverage +
            (1 - settings.ALPHA - settings.BETA) * vector_sim
        )
        return score
