from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence


class GraphTraversal:
    def __init__(self, neo4j_client):
        self.db = neo4j_client

    @staticmethod
    def _normalize_entities(entities: Sequence[Any]) -> List[str]:
        names: List[str] = []

        for e in entities or []:
            if isinstance(e, dict):
                name = e.get("name")
            else:
                name = e

            if name is None:
                continue

            text = str(name).strip()
            if text:
                names.append(text)

        # unique giữ thứ tự
        seen = set()
        result = []
        for name in names:
            if name not in seen:
                seen.add(name)
                result.append(name)
        return result

    def get_subgraph_context(
        self,
        entities: Sequence[Any],
        limit_per_entity: int = 15,
        limit_overall: int = 30,
    ) -> List[Dict[str, Any]]:
        names = self._normalize_entities(entities)
        if not names:
            return []

        context: List[Dict[str, Any]] = []
        seen_triples = set()

        # Danh sách quan hệ ưu tiên (định nghĩa, tính chất cốt lõi)
        CORE_RELATIONS = ["IS_A", "HAS_PROPERTY", "NATURE", "CHARACTERISTIC", "DEFINITION", "CONTAINS", "PART_OF"]

        with self.db.driver.session() as session:
            # 1. Fetch neighborhood for each entity
            for name in names:
                # Query ưu tiên quan hệ cốt lõi
                query = """
                MATCH (n:Entity)
                WHERE toLower(n.name) CONTAINS toLower($name)
                MATCH (n)-[r]-(m:Entity)
                WHERE type(r) <> 'MENTIONED_IN'
                WITH n, r, m,
                     CASE WHEN type(r) IN $core_rels THEN 0 ELSE 1 END as priority
                RETURN
                    n.name AS subject,
                    type(r) AS relation,
                    properties(r) AS relation_properties,
                    m.name AS object,
                    n.id AS subject_id,
                    m.id AS object_id
                ORDER BY priority ASC
                LIMIT $limit
                """
                results = session.run(query, name=name, limit=limit_per_entity, core_rels=CORE_RELATIONS)
                for res in results:
                    row = dict(res)
                    triple_key = (row["subject"], row["relation"], row["object"])
                    if triple_key not in seen_triples:
                        context.append(row)
                        seen_triples.add(triple_key)

            # 2. Fetch paths between entities (if more than 1)
            if len(names) > 1:
                query = """
                MATCH p = (a:Entity)-[r*1..2]-(b:Entity)
                WHERE toLower(a.name) IN [n in $names | toLower(n)]
                  AND toLower(b.name) IN [n in $names | toLower(n)]
                  AND id(a) < id(b)
                  AND ALL(rel IN relationships(p) WHERE type(rel) <> 'MENTIONED_IN')
                RETURN
                    nodes(p)[0].name AS subject,
                    nodes(p)[-1].name AS object,
                    [rel IN relationships(p) | type(rel)] AS path_relations,
                    [rel IN relationships(p) | properties(rel)] AS path_relation_properties
                LIMIT $limit
                """
                results = session.run(query, names=names, limit=limit_overall)
                for res in results:
                    row = dict(res)
                    path_key = (row["subject"], str(row["path_relations"]), row["object"])
                    if path_key not in seen_triples:
                        context.append(row)
                        seen_triples.add(path_key)

        return context

    def get_related_facts(
        self,
        entity_name: str,
        relation_types: Optional[List[str]] = None,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        name = str(entity_name).strip()
        if not name:
            return []

        with self.db.driver.session() as session:
            if relation_types:
                relation_types = [str(r).strip().upper() for r in relation_types if str(r).strip()]
                query = """
                MATCH (a:Entity {name: $name})-[r]-(b:Entity)
                WHERE type(r) IN $relation_types
                  AND type(r) <> 'MENTIONED_IN'
                RETURN
                    a.name AS subject,
                    type(r) AS relation,
                    properties(r) AS relation_properties,
                    b.name AS object
                LIMIT $limit
                """
                result = session.run(query, name=name, relation_types=relation_types, limit=limit)
            else:
                query = """
                MATCH (a:Entity {name: $name})-[r]-(b:Entity)
                WHERE type(r) <> 'MENTIONED_IN'
                RETURN
                    a.name AS subject,
                    type(r) AS relation,
                    properties(r) AS relation_properties,
                    b.name AS object
                LIMIT $limit
                """
                result = session.run(query, name=name, limit=limit)

            return [dict(r) for r in result]

    def get_chunk_context(self, chunk_id: str) -> List[Dict[str, Any]]:
        chunk_id = str(chunk_id).strip()
        if not chunk_id:
            return []

        query = """
        MATCH (ch:Chunk {id: $chunk_id})
        OPTIONAL MATCH (e:Entity)-[:MENTIONED_IN]->(ch)
        OPTIONAL MATCH (s:Entity)-[r]-(o:Entity)
        WHERE type(r) <> 'MENTIONED_IN'
          AND (s)-[:MENTIONED_IN]->(ch)
        RETURN
            ch.id AS chunk_id,
            ch.text AS text_chunk,
            collect(DISTINCT e.name) AS entities,
            collect(DISTINCT {
                subject: s.name,
                relation: type(r),
                relation_properties: properties(r),
                object: o.name
            }) AS triples
        """

        with self.db.driver.session() as session:
            result = session.run(query, chunk_id=chunk_id)
            return [dict(r) for r in result]

    def get_entity_neighbors(self, entity_name: str, depth: int = 1, limit: int = 50) -> List[Dict[str, Any]]:
        name = str(entity_name).strip()
        if not name:
            return []

        depth = max(1, min(int(depth), 3))

        query = f"""
        MATCH p = (e:Entity {{name: $name}})-[r*1..{depth}]-(x:Entity)
        WHERE ALL(rel IN relationships(p) WHERE type(rel) <> 'MENTIONED_IN')
        RETURN
            [n IN nodes(p) | n.name] AS nodes,
            [rel IN relationships(p) | type(rel)] AS relations,
            [rel IN relationships(p) | properties(rel)] AS relation_properties
        LIMIT $limit
        """

        with self.db.driver.session() as session:
            result = session.run(query, name=name, limit=limit)
            return [dict(r) for r in result]
