from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

SAFE_ENTITY_LABELS = {
    "Entity",
    "Process",
    "Phenomenon",
    "Object",
    "Organism",
    "Species",
    "Location",
    "Chunk",
}

DEFAULT_RELATION_SCHEMA: Dict[str, List[str]] = {
    "T_DEFINITION": ["IS_A", "HAS_PROPERTY", "RELATED_TO"],
    "T_TYPE_OF": ["IS_A"],
    "T_PART_OF": ["PART_OF"],
    "T_HAS_PROPERTY": ["HAS_PROPERTY"],
    "T_CAUSED_BY": ["CAUSES"],
    "T_REQUIRES": ["REQUIRES"],
    "T_USES": ["USES"],
    "T_COMPARE": ["COMPARES_WITH"],
    "T_LOCATION_OF": ["OCCURS_IN"],
    "T_AFFECTS": ["AFFECTS"],
    "T_QUERY": [
        "RELATED_TO",
        "IS_A",
        "PART_OF",
        "HAS_PROPERTY",
        "CAUSES",
        "REQUIRES",
        "USES",
        "COMPARES_WITH",
        "OCCURS_IN",
        "AFFECTS",
    ],
    "T_DANGER": ["HAS_PROPERTY", "AFFECTS", "RELATED_TO"],
    "T_SAFETY": ["HAS_PROPERTY", "RELATED_TO"],
}

SAFE_RELATION_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")

# Chỉ filter bằng property nào thật sự an toàn và có khả năng tồn tại trên relationship.
# Các key như condition/context/purpose/environment thường là suy luận từ câu hỏi, không nên
# đem đi ép lên Neo4j nếu bạn chưa chắc graph có lưu chúng.
SAFE_RELATION_PROPERTY_KEYS = {
    "value",
    "unit",
    "strength",
    "polarity",
}

IGNORE_RELATION_PROPERTY_VALUES = {
    "",
    "unknown",
    "unknown_question_value",
    "n/a",
    "na",
    "none",
}


def normalize_label(label: Optional[str]) -> str:
    if not label:
        return "Entity"

    label = str(label).strip()
    if not label:
        return "Entity"

    lowered = label.lower()
    mapping = {
        "entity": "Entity",
        "process": "Process",
        "phenomenon": "Phenomenon",
        "object": "Object",
        "organism": "Organism",
        "species": "Species",
        "location": "Location",
        "chunk": "Chunk",
    }
    normalized = mapping.get(lowered, label[:1].upper() + label[1:])

    if normalized not in SAFE_ENTITY_LABELS:
        return "Entity"
    return normalized


def normalize_relation_type(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    text = text.upper().replace(" ", "_").replace("-", "_")
    text = re.sub(r"[^A-Z0-9_]", "", text)
    if not text:
        return None
    if not SAFE_RELATION_RE.match(text):
        return None
    return text


@dataclass
class CypherQuery:
    template_id: str
    cypher: str
    params: Dict[str, Any]


class CypherTemplateRouter:
    """
    Build safe Cypher from semantic parse output.
    """

    def __init__(
        self,
        relation_schema: Optional[Dict[str, List[str]]] = None,
        max_results: int = 10,
    ):
        self.relation_schema = relation_schema or DEFAULT_RELATION_SCHEMA
        self.max_results = max_results

        self.templates = {
            "T_DEFINITION": self._build_definition_query,
            "T_TYPE_OF": self._build_type_of_query,
            "T_PART_OF": self._build_part_of_query,
            "T_HAS_PROPERTY": self._build_has_property_query,
            "T_CAUSED_BY": self._build_caused_by_query,
            "T_REQUIRES": self._build_requires_query,
            "T_USES": self._build_uses_query,
            "T_COMPARE": self._build_compare_query,
            "T_LOCATION_OF": self._build_location_of_query,
            "T_AFFECTS": self._build_affects_query,
            "T_DANGER": self._build_has_property_query,
            "T_SAFETY": self._build_has_property_query,
            "T_QUERY": self._build_generic_query,
            "T_PERFORMS": self._build_generic_query,
        }

    def _template_for_intent(self, intent: str) -> str:
        mapping = {
            "definition": "T_DEFINITION",
            "type_of": "T_TYPE_OF",
            "part_of": "T_PART_OF",
            "has_property": "T_HAS_PROPERTY",
            "cause": "T_CAUSED_BY",
            "causes": "T_CAUSED_BY",
            "requires": "T_REQUIRES",
            "uses": "T_USES",
            "compare": "T_COMPARE",
            "compares": "T_COMPARE",
            "location": "T_LOCATION_OF",
            "affects": "T_AFFECTS",
            "danger": "T_DANGER",
            "safety": "T_SAFETY",
            "query": "T_QUERY",
        }
        return mapping.get((intent or "").strip().lower(), "T_QUERY")

    def build_from_analysis(self, analysis: Dict[str, Any]) -> Optional[CypherQuery]:
        template_id = analysis.get("template_id")
        if not template_id:
            template_id = self._template_for_intent(
                analysis.get("intent")
                or analysis.get("semantic_intent")
                or analysis.get("model_intent")
                or "query"
            )

        slots = analysis.get("slots", {}) or {}

        if "relation_candidates" not in slots and analysis.get("relation_candidates"):
            slots["relation_candidates"] = analysis["relation_candidates"]
        if "relation" not in slots and analysis.get("relation"):
            slots["relation"] = analysis["relation"]
        if "relation_properties" not in slots and analysis.get("relation_properties"):
            slots["relation_properties"] = analysis["relation_properties"]

        return self.build(template_id, slots)

    def build(self, template_id: Optional[str], slots: Dict[str, Any]) -> Optional[CypherQuery]:
        if not template_id:
            return None

        builder = self.templates.get(template_id)
        if not builder:
            return None

        return builder(slots)

    def _unique_keep_order(self, items: List[str]) -> List[str]:
        seen = set()
        out: List[str] = []
        for item in items:
            if not item:
                continue
            key = item.upper().strip()
            if key and key not in seen:
                seen.add(key)
                out.append(key)
        return out

    def _relation_types_from_slots(self, slots: Dict[str, Any], template_id: str) -> List[str]:
        candidates: List[str] = []

        raw_candidates = slots.get("relation_candidates") or []
        if isinstance(raw_candidates, str):
            raw_candidates = [raw_candidates]
        if isinstance(raw_candidates, list):
            for item in raw_candidates:
                norm = normalize_relation_type(item)
                if norm:
                    candidates.append(norm)

        primary_relation = normalize_relation_type(slots.get("relation"))
        if primary_relation:
            candidates.append(primary_relation)

        schema_relations = self.relation_schema.get(template_id, [])
        for item in schema_relations:
            norm = normalize_relation_type(item)
            if norm:
                candidates.append(norm)

        semantic_key = str(slots.get("intent") or slots.get("semantic_intent") or "").lower().strip()
        semantic_template = self._template_for_intent(semantic_key)
        if semantic_template in self.relation_schema:
            for item in self.relation_schema.get(semantic_template, []):
                norm = normalize_relation_type(item)
                if norm:
                    candidates.append(norm)

        return self._unique_keep_order(candidates)

    def _property_filters(self, relation_properties: Optional[Dict[str, Any]]) -> Tuple[str, Dict[str, Any]]:
        """
        Chỉ giữ một số property thật sự an toàn.
        Dùng exact match thay vì CONTAINS để tránh lọc quá rộng.
        """
        if not relation_properties:
            return "", {}

        clauses: List[str] = []
        params: Dict[str, Any] = {}

        for key, value in relation_properties.items():
            if key not in SAFE_RELATION_PROPERTY_KEYS:
                continue
            if value is None:
                continue
            if isinstance(value, (dict, list, tuple, set)):
                continue

            text = str(value).strip()
            if not text:
                continue

            normalized_text = text.lower()
            if normalized_text in IGNORE_RELATION_PROPERTY_VALUES:
                continue

            param_name = f"prop_{key}"
            params[param_name] = text
            clauses.append(
                f"toLower(coalesce(toString(r.{key}), '')) = toLower(${param_name})"
            )

        if not clauses:
            return "", {}

        return " AND ".join(clauses), params

    def _where_clause(
        self,
        relation_types: List[str],
        relation_properties: Optional[Dict[str, Any]] = None,
    ) -> Tuple[str, Dict[str, Any]]:
        clauses: List[str] = ["type(r) <> 'MENTIONED_IN'"]
        params: Dict[str, Any] = {}

        if relation_types:
            clauses.append("type(r) IN $relation_types")
            params["relation_types"] = relation_types

        prop_clause, prop_params = self._property_filters(relation_properties)
        if prop_clause:
            clauses.append(prop_clause)
            params.update(prop_params)

        return "WHERE " + " AND ".join(clauses), params

    def _base_params(
        self,
        entity: Optional[str],
        relation_types: List[str],
        relation_properties: Optional[Dict[str, Any]] = None,
        entity2: Optional[str] = None,
    ) -> Dict[str, Any]:
        params: Dict[str, Any] = {}

        if entity is not None:
            params["entity"] = entity
        if entity2 is not None:
            params["entity2"] = entity2
        if relation_types:
            params["relation_types"] = relation_types

        if relation_properties:
            for key, value in relation_properties.items():
                if key not in SAFE_RELATION_PROPERTY_KEYS:
                    continue
                if value is None:
                    continue
                if isinstance(value, (dict, list, tuple, set)):
                    continue
                text = str(value).strip()
                if not text:
                    continue
                if text.lower() in IGNORE_RELATION_PROPERTY_VALUES:
                    continue
                params[f"prop_{key}"] = text

        return params

    def _build_relation_query(
        self,
        slots: Dict[str, Any],
        template_id: str,
        schema_key: str,
    ) -> Optional[CypherQuery]:
        entity = slots.get("entity")
        if not entity:
            return None

        relation_types = self._relation_types_from_slots(slots, schema_key)
        relation_properties = slots.get("relation_properties") or {}
        where_clause, extra_params = self._where_clause(relation_types, relation_properties)

        cypher = f"""
        MATCH (n:Entity)
        WHERE toLower(coalesce(n.name, '')) CONTAINS toLower($entity)
        OPTIONAL MATCH (n)-[r]-(m:Entity)
        {where_clause}
        RETURN
            n.name AS anchor_text,
            n.name AS entity,
            type(r) AS relation,
            properties(r) AS relation_properties,
            startNode(r).name AS source_text,
            endNode(r).name AS target_text,
            labels(n) AS labels,
            labels(m) AS related_labels
        ORDER BY relation, target_text
        LIMIT {self.max_results}
        """.strip()

        params = self._base_params(entity, relation_types, relation_properties)
        params.update(extra_params)

        return CypherQuery(
            template_id=template_id,
            cypher=cypher,
            params=params,
        )

    def _build_definition_query(self, slots: Dict[str, Any]) -> Optional[CypherQuery]:
        return self._build_relation_query(slots, "T_DEFINITION", "T_DEFINITION")

    def _build_type_of_query(self, slots: Dict[str, Any]) -> Optional[CypherQuery]:
        return self._build_relation_query(slots, "T_TYPE_OF", "T_TYPE_OF")

    def _build_part_of_query(self, slots: Dict[str, Any]) -> Optional[CypherQuery]:
        return self._build_relation_query(slots, "T_PART_OF", "T_PART_OF")

    def _build_has_property_query(self, slots: Dict[str, Any]) -> Optional[CypherQuery]:
        return self._build_relation_query(slots, "T_HAS_PROPERTY", "T_HAS_PROPERTY")

    def _build_caused_by_query(self, slots: Dict[str, Any]) -> Optional[CypherQuery]:
        entity = slots.get("entity")
        if not entity:
            return None

        relation_types = self._relation_types_from_slots(slots, "T_CAUSED_BY")
        
        rel_constraint = ""
        if relation_types:
            types_str = "|".join(relation_types)
            rel_constraint = f":{types_str}"
            
        cypher = f"""
        MATCH path = (n:Entity)-[{rel_constraint}*1..3]-(m:Entity)
        WHERE toLower(coalesce(n.name, '')) CONTAINS toLower($entity)
          AND all(rel in relationships(path) WHERE type(rel) <> 'MENTIONED_IN')
        RETURN
            n.name AS entity,
            [node in nodes(path) | coalesce(node.name, '')] AS path_nodes,
            [rel in relationships(path) | type(rel)] AS path_rels,
            [rel in relationships(path) | coalesce(properties(rel), {{}})] AS path_props,
            length(path) AS hop_count
        ORDER BY hop_count ASC
        LIMIT {self.max_results}
        """.strip()

        params = self._base_params(entity, relation_types, None)
        return CypherQuery(
            template_id="T_CAUSED_BY",
            cypher=cypher,
            params=params,
        )


    def _build_requires_query(self, slots: Dict[str, Any]) -> Optional[CypherQuery]:
        return self._build_relation_query(slots, "T_REQUIRES", "T_REQUIRES")

    def _build_uses_query(self, slots: Dict[str, Any]) -> Optional[CypherQuery]:
        return self._build_relation_query(slots, "T_USES", "T_USES")

    def _build_location_of_query(self, slots: Dict[str, Any]) -> Optional[CypherQuery]:
        return self._build_relation_query(slots, "T_LOCATION_OF", "T_LOCATION_OF")

    def _build_affects_query(self, slots: Dict[str, Any]) -> Optional[CypherQuery]:
        return self._build_relation_query(slots, "T_AFFECTS", "T_AFFECTS")

    def _build_compare_query(self, slots: Dict[str, Any]) -> Optional[CypherQuery]:
        entity1 = slots.get("entity")
        entity2 = slots.get("entity2")
        if not entity1:
            return None

        relation_types = self._relation_types_from_slots(slots, "T_COMPARE")
        relation_properties = slots.get("relation_properties") or {}
        where_clause, extra_params = self._where_clause(relation_types, relation_properties)

        if entity2:
            cypher = f"""
            MATCH (a:Entity)
            WHERE toLower(coalesce(a.name, '')) CONTAINS toLower($entity)
            OPTIONAL MATCH (a)-[r1]-(na:Entity)
            WHERE type(r1) <> 'MENTIONED_IN'
              AND (size($relation_types) = 0 OR type(r1) IN $relation_types)

            WITH a,
                 collect(DISTINCT type(r1)) AS relations_a,
                 collect(DISTINCT properties(r1)) AS relation_properties_a,
                 collect(DISTINCT na.name) AS neighbors_a

            MATCH (b:Entity)
            WHERE toLower(coalesce(b.name, '')) CONTAINS toLower($entity2)
            OPTIONAL MATCH (b)-[r2]-(nb:Entity)
            WHERE type(r2) <> 'MENTIONED_IN'
              AND (size($relation_types) = 0 OR type(r2) IN $relation_types)

            WITH a, relations_a, relation_properties_a, neighbors_a,
                 b,
                 collect(DISTINCT type(r2)) AS relations_b,
                 collect(DISTINCT properties(r2)) AS relation_properties_b,
                 collect(DISTINCT nb.name) AS neighbors_b

            RETURN
                a.name AS text_a,
                b.name AS text_b,
                a.name AS entity_a,
                b.name AS entity_b,
                relations_a,
                relations_b,
                relation_properties_a,
                relation_properties_b,
                neighbors_a,
                neighbors_b,
                labels(a) AS labels_a,
                labels(b) AS labels_b
            LIMIT 1
            """.strip()

            params = self._base_params(entity1, relation_types, relation_properties, entity2=entity2)
            return CypherQuery(
                template_id="T_COMPARE",
                cypher=cypher,
                params=params,
            )

        cypher = f"""
        MATCH (n:Entity)
        WHERE toLower(coalesce(n.name, '')) CONTAINS toLower($entity)
        OPTIONAL MATCH (n)-[r]-(m:Entity)
        {where_clause}
        RETURN
            n.name AS text,
            n.name AS entity,
            collect(DISTINCT type(r)) AS relations,
            collect(DISTINCT properties(r)) AS relation_properties,
            collect(DISTINCT m.name) AS neighbors,
            labels(n) AS labels
        LIMIT {self.max_results}
        """.strip()

        params = self._base_params(entity1, relation_types, relation_properties)
        params.update(extra_params)

        return CypherQuery(
            template_id="T_COMPARE",
            cypher=cypher,
            params=params,
        )

    def _build_generic_query(self, slots: Dict[str, Any]) -> Optional[CypherQuery]:
        entity = slots.get("entity")
        if not entity:
            return None

        relation_types = self._relation_types_from_slots(slots, "T_QUERY")
        relation_properties = slots.get("relation_properties") or {}

        # Nếu chỉ là query chung thì đừng ép type(r)
        if not relation_types or relation_types == ["RELATED_TO"]:
            cypher = f"""
            MATCH (n:Entity)
            WHERE toLower(coalesce(n.name, '')) CONTAINS toLower($entity)
               OR toLower(coalesce(n.name, '')) = toLower($entity)
            OPTIONAL MATCH (n)-[r]-(m:Entity)
            WHERE type(r) <> 'MENTIONED_IN'
            RETURN
                n.name AS text,
                n.name AS entity,
                collect(DISTINCT type(r)) AS relations,
                collect(DISTINCT m.name) AS neighbors,
                labels(n) AS labels
            LIMIT {self.max_results}
            """.strip()

            return CypherQuery(
                template_id="T_QUERY",
                cypher=cypher,
                params={"entity": entity},
            )

        where_clause, extra_params = self._where_clause(relation_types, relation_properties)

        cypher = f"""
        MATCH (n:Entity)
        WHERE toLower(coalesce(n.name, '')) CONTAINS toLower($entity)
           OR toLower(coalesce(n.name, '')) = toLower($entity)
        OPTIONAL MATCH (n)-[r]-(m:Entity)
        {where_clause}
        RETURN
            n.name AS text,
            n.name AS entity,
            collect(DISTINCT type(r)) AS relations,
            collect(DISTINCT properties(r)) AS relation_properties,
            collect(DISTINCT m.name) AS neighbors,
            labels(n) AS labels
        LIMIT {self.max_results}
        """.strip()

        params = self._base_params(entity, relation_types, relation_properties)
        params.update(extra_params)

        return CypherQuery(
            template_id="T_QUERY",
            cypher=cypher,
            params=params,
        )
