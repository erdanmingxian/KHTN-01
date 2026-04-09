from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from neo4j import GraphDatabase
from KHTN01.config.settings import settings


class Neo4jClient:
    """
    Neo4j client theo schema ontology mới.

    Mục tiêu:
    - Node luôn có label chung :Entity để tương thích với code cũ
    - Đồng thời gắn label chuyên biệt: :Object, :Process, :Phenomenon, :Organism, :Location, :Chunk...
    - Relationship được canonical hóa theo ontology chuẩn
    - Relationship properties được lưu trực tiếp trên cạnh
    """

    ENTITY_TYPE_TO_LABEL = {
        "entity": "Entity",
        "object": "Object",
        "process": "Process",
        "phenomenon": "Phenomenon",
        "organism": "Organism",
        "species": "Species",
        "location": "Location",
        "chunk": "Chunk",
    }

    RELATION_CANONICAL_MAP = {
        # type_of
        "S_A": "IS_A",
        "TYPE_OF": "IS_A",
        "IS_A": "IS_A",
        "BELONGS_TO": "IS_A",
        "CLASS_OF": "IS_A",

        # part_of
        "PART_OF": "PART_OF",
        "COMPOSED_OF": "PART_OF",
        "HAS_PART": "PART_OF",
        "CONTAINS": "PART_OF",
        "INCLUDES": "PART_OF",

        # property
        "HAS_PROPERTY": "HAS_PROPERTY",
        "HAS_ATTRIBUTE": "HAS_PROPERTY",
        "HAS_VALUE": "HAS_PROPERTY",
        "PROVIDES": "HAS_PROPERTY",

        # cause
        "CAUSES": "CAUSES",
        "RESULTS_IN": "CAUSES",
        "LEADS_TO": "CAUSES",
        "TRIGGERS": "CAUSES",

        # requires
        "REQUIRES": "REQUIRES",
        "NEEDS": "REQUIRES",
        "DEPENDS_ON": "REQUIRES",

        # uses
        "USES": "USES",
        "APPLIES_TO": "USES",
        "USED_FOR": "USES",

        # compare
        "COMPARES_WITH": "COMPARES_WITH",
        "CONTRASTS_WITH": "COMPARES_WITH",
        "SIMILAR_TO": "COMPARES_WITH",
        "DIFFERS_FROM": "COMPARES_WITH",

        # location
        "OCCURS_IN": "OCCURS_IN",
        "LOCATED_IN": "OCCURS_IN",
        "FOUND_IN": "OCCURS_IN",
        "HAS_LOCATION": "OCCURS_IN",

        # affects
        "AFFECTS": "AFFECTS",
        "INFLUENCES": "AFFECTS",
        "IMPACTS": "AFFECTS",
    }

    SAFE_LABEL_RE = re.compile(r"^[A-Z][A-Za-z0-9_]*$")
    SAFE_RELATION_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")

    def __init__(self, uri: Optional[str] = None, user: Optional[str] = None, password: Optional[str] = None):
        self.uri = uri or settings.NEO4J_URI
        self.user = user or settings.NEO4J_USER
        self.password = password or settings.NEO4J_PASSWORD
        self.driver = GraphDatabase.driver(self.uri, auth=(self.user, self.password))

    def close(self):
        self.driver.close()

    # ----------------------------
    # Helpers
    # ----------------------------
    @staticmethod
    def _clean_text(value: Any) -> Optional[str]:
        if value is None:
            return None
        if isinstance(value, str):
            value = value.strip()
            return value if value else None
        return str(value).strip()

    @staticmethod
    def _safe_int(value: Any) -> Optional[int]:
        if value is None:
            return None
        try:
            if isinstance(value, str) and not value.strip():
                return None
            return int(value)
        except (TypeError, ValueError):
            return None

    @classmethod
    def _normalize_entity_type(cls, entity_type: Any) -> str:
        if entity_type is None:
            return "Entity"
        text = str(entity_type).strip().lower()
        if not text:
            return "Entity"
        return cls.ENTITY_TYPE_TO_LABEL.get(text, "Entity")

    @classmethod
    def _entity_labels(cls, entity_type: Any = None) -> str:
        """
        Trả về chuỗi label để nhét vào Cypher.
        Luôn có :Entity, và nếu có type hợp lệ thì thêm label chuyên biệt.
        """
        label = cls._normalize_entity_type(entity_type)
        if label == "Entity":
            return ":Entity"
        if not cls.SAFE_LABEL_RE.match(label):
            return ":Entity"
        return f":Entity:{label}"

    @classmethod
    def _normalize_relation(cls, rel: Any) -> str:
        rel = cls._clean_text(rel) or "RELATED_TO"
        rel = rel.upper().replace(" ", "_").replace("-", "_")
        rel = re.sub(r"[^\w\u00C0-\u1EF9]+", "_", rel)
        rel = re.sub(r"_+", "_", rel).strip("_")
        rel = cls.RELATION_CANONICAL_MAP.get(rel, rel)
        if not rel:
            return "RELATED_TO"
        if not cls.SAFE_RELATION_RE.match(rel):
            return "RELATED_TO"
        return rel

    @staticmethod
    def _unique_list(values: Iterable[Any]) -> list:
        seen = set()
        result = []
        for v in values:
            if v is None:
                continue
            s = str(v).strip()
            if not s:
                continue
            if s not in seen:
                seen.add(s)
                result.append(s)
        return result

    @staticmethod
    def _parse_property_text(value: Any) -> Dict[str, Any]:
        """
        Parse property field từ Excel/JSONL.
        Hỗ trợ:
        - key: value; key2: value2
        - key=value
        - text rời -> lưu raw
        """
        if value is None:
            return {}

        if isinstance(value, dict):
            out: Dict[str, Any] = {}
            for k, v in value.items():
                if v is None:
                    continue
                key = str(k).strip().lower().replace(" ", "_").replace("-", "_")
                key = re.sub(r"[^a-z0-9_]+", "_", key)
                key = re.sub(r"_+", "_", key).strip("_")
                if key:
                    out[key] = v
            return out

        text = str(value).strip()
        if not text:
            return {}

        props: Dict[str, Any] = {}
        raw_chunks: List[str] = []

        for chunk in re.split(r"[;\n]+", text):
            chunk = chunk.strip()
            if not chunk:
                continue

            if ":" in chunk:
                key, val = chunk.split(":", 1)
            elif "=" in chunk:
                key, val = chunk.split("=", 1)
            else:
                raw_chunks.append(chunk)
                continue

            key = key.strip().lower().replace(" ", "_").replace("-", "_")
            key = re.sub(r"[^a-z0-9_]+", "_", key)
            key = re.sub(r"_+", "_", key).strip("_")
            val = val.strip().strip('"').strip("'")

            if key and val:
                props[key] = val

        if raw_chunks:
            props["raw"] = "; ".join(raw_chunks)

        return props

    @staticmethod
    def _extract_entity_map(data: Dict[str, Any]) -> Dict[str, str]:
        """
        Tạo map name -> type từ top-level entities.
        Hỗ trợ cả:
        - ["gạo", "chất dinh dưỡng"]
        - [{"name": "gạo", "type": "object"}, ...]
        """
        entity_map: Dict[str, str] = {}
        entities = data.get("entities", []) or []

        if not isinstance(entities, list):
            return entity_map

        for item in entities:
            if isinstance(item, dict):
                name = item.get("name")
                etype = item.get("type")
                if name:
                    entity_map[str(name).strip()] = str(etype).strip().lower() if etype else "entity"
            else:
                name = str(item).strip()
                if name:
                    entity_map[name] = "entity"

        return entity_map

    def _entity_type_from_name(self, name: Optional[str], entity_map: Dict[str, str], fallback: str = "entity") -> str:
        if not name:
            return fallback
        return entity_map.get(name, fallback)

    def _relationship_set_props(self, triple: Dict[str, Any]) -> Dict[str, Any]:
        """
        Gom props từ field properties hoặc property.
        """
        rel_props = triple.get("properties")
        if isinstance(rel_props, dict) and rel_props:
            return rel_props

        return self._parse_property_text(triple.get("property"))

    # ----------------------------
    # Constraints / indexes
    # ----------------------------
    def create_constraints(self):
        """
        Tạo constraint để tránh merge nhầm.
        Hiện tại vẫn giữ unique theo name để tương thích với code cũ.
        Nếu sau này m muốn cho phép trùng name theo type, cần đổi sang composite key.
        """
        queries = [
            "CREATE CONSTRAINT book_name IF NOT EXISTS FOR (b:Book) REQUIRE b.name IS UNIQUE",
            "CREATE CONSTRAINT chapter_key IF NOT EXISTS FOR (c:Chapter) REQUIRE (c.book, c.name) IS UNIQUE",
            "CREATE CONSTRAINT lesson_key IF NOT EXISTS FOR (l:Lesson) REQUIRE (l.book, l.chapter, l.name) IS UNIQUE",
            "CREATE CONSTRAINT page_key IF NOT EXISTS FOR (p:Page) REQUIRE (p.book, p.number) IS UNIQUE",
            "CREATE CONSTRAINT chunk_id IF NOT EXISTS FOR (ch:Chunk) REQUIRE ch.id IS UNIQUE",
            "CREATE CONSTRAINT entity_name IF NOT EXISTS FOR (e:Entity) REQUIRE e.name IS UNIQUE",
        ]

        with self.driver.session() as session:
            for q in queries:
                session.run(q)

    def clear_database(self):
        """
        Xóa toàn bộ dữ liệu trong Neo4j.
        Coi chừng: Hành động này không thể hoàn tác.
        """
        query = "MATCH (n) DETACH DELETE n"
        with self.driver.session() as session:
            session.run(query)

    # ----------------------------
    # Core ingestion
    # ----------------------------
    def create_layered_structure(self, data: Dict[str, Any]):
        """
        Tạo cấu trúc:
        Book -> Chapter -> Lesson -> Page -> Chunk
        """
        book = self._clean_text(data.get("book"))
        chapter = self._clean_text(data.get("chapter"))
        lesson = self._clean_text(data.get("lesson"))
        page = self._safe_int(data.get("page"))
        chunk_id = self._clean_text(data.get("id"))
        text_chunk = self._clean_text(data.get("text_chunk"))
        link_images = self._unique_list(data.get("link_images", []))

        if not all([book, chapter, lesson, chunk_id]):
            return

        if page is None:
            page = -1

        query = """
        MERGE (b:Book {name: $book})
        SET b.updated_at = datetime()

        MERGE (c:Chapter {book: $book, name: $chapter})
        SET c.updated_at = datetime()
        MERGE (b)-[:HAS_CHAPTER]->(c)

        MERGE (l:Lesson {book: $book, chapter: $chapter, name: $lesson})
        SET l.updated_at = datetime()
        MERGE (c)-[:HAS_LESSON]->(l)

        MERGE (p:Page {book: $book, number: $page})
        SET p.updated_at = datetime()
        MERGE (l)-[:HAS_PAGE]->(p)

        MERGE (ch:Chunk {id: $chunk_id})
        SET ch.text = $text_chunk,
            ch.book = $book,
            ch.chapter = $chapter,
            ch.lesson = $lesson,
            ch.page = $page,
            ch.link_images = $link_images,
            ch.updated_at = datetime()
        MERGE (p)-[:HAS_CHUNK]->(ch)
        """

        with self.driver.session() as session:
            session.run(
                query,
                book=book,
                chapter=chapter,
                lesson=lesson,
                page=page,
                chunk_id=chunk_id,
                text_chunk=text_chunk,
                link_images=link_images,
            )

    def upsert_entities(self, data: Dict[str, Any]):
        """
        Tạo Entity node cho danh sách entities trong record.

        Hỗ trợ:
        - entities là list[str]
        - entities là list[{"name": ..., "type": ...}]
        """
        chunk_id = self._clean_text(data.get("id"))
        entities = data.get("entities", []) or []

        if not chunk_id or not entities:
            return

        entity_map = self._extract_entity_map(data)

        normalized_entities: List[Tuple[str, str]] = []
        seen = set()

        for item in entities:
            name = None
            etype = "entity"

            if isinstance(item, dict):
                name = self._clean_text(item.get("name"))
                etype = str(item.get("type") or "entity").strip().lower()
            else:
                name = self._clean_text(item)
                etype = entity_map.get(name, "entity")

            if not name:
                continue

            key = (name, etype)
            if key in seen:
                continue
            seen.add(key)
            normalized_entities.append((name, etype))

        if not normalized_entities:
            return

        with self.driver.session() as session:
            for name, etype in normalized_entities:
                labels = self._entity_labels(etype)
                # Dùng MERGE theo name bản sắc (:Entity) trước, sau đó SET label chuyên biệt để tránh lỗi constraint
                query = f"""
                MATCH (ch:Chunk {{id: $chunk_id}})
                MERGE (e:Entity {{name: $entity_name}})
                SET e.entity_type = $entity_type,
                    e.updated_at = datetime()
                WITH ch, e
                CALL apoc.util.validate(e IS NULL, 'Entity not found', [])
                SET e{labels}
                MERGE (e)-[:MENTIONED_IN]->(ch)
                """
                # Nếu không có APOC, ta dùng cách thủ công hơn:
                query_fallback = f"""
                MATCH (ch:Chunk {{id: $chunk_id}})
                MERGE (e:Entity {{name: $entity_name}})
                SET e.entity_type = $entity_type,
                    e.updated_at = datetime()
                MERGE (e)-[:MENTIONED_IN]->(ch)
                """
                # Để an toàn nhất, cứ SET label trực tiếp nếu label != ":Entity"
                if labels != ":Entity":
                    query_safe = f"""
                    MATCH (ch:Chunk {{id: $chunk_id}})
                    MERGE (e:Entity {{name: $entity_name}})
                    SET e.entity_type = $entity_type,
                        e.updated_at = datetime()
                    {"SET e" + labels if labels.startswith(":") else ""}
                    MERGE (e)-[:MENTIONED_IN]->(ch)
                    """
                else:
                    query_safe = query_fallback
                
                session.run(
                    query_safe,
                    chunk_id=chunk_id,
                    entity_name=name,
                    entity_type=etype,
                )

    def upsert_knowledge_triples(self, data: Dict[str, Any]):
        """
        Tạo relationship từ triples.

        Triple có thể có dạng:
        {
            "subject": "...",
            "relation": "...",
            "property": "...",
            "properties": {...},
            "object": "..."
        }

        Nếu subject/object là dict {name, type} cũng hỗ trợ.
        """
        chunk_id = self._clean_text(data.get("id"))
        triples = data.get("triples", []) or []

        if not chunk_id or not triples:
            return

        entity_map = self._extract_entity_map(data)

        with self.driver.session() as session:
            for triple in triples:
                if not isinstance(triple, dict):
                    continue

                raw_subject = triple.get("subject")
                raw_object = triple.get("object")
                raw_relation = triple.get("relation")

                subj_name = None
                subj_type = "entity"
                obj_name = None
                obj_type = "entity"

                if isinstance(raw_subject, dict):
                    subj_name = self._clean_text(raw_subject.get("name"))
                    subj_type = str(raw_subject.get("type") or "entity").strip().lower()
                else:
                    subj_name = self._clean_text(raw_subject)
                    subj_type = entity_map.get(subj_name, "entity")

                if isinstance(raw_object, dict):
                    obj_name = self._clean_text(raw_object.get("name"))
                    obj_type = str(raw_object.get("type") or "entity").strip().lower()
                else:
                    obj_name = self._clean_text(raw_object)
                    obj_type = entity_map.get(obj_name, "entity")

                if not subj_name or not obj_name:
                    continue

                relation = self._normalize_relation(raw_relation)
                relation_props = self._relationship_set_props(triple)

                subj_labels = self._entity_labels(subj_type)
                obj_labels = self._entity_labels(obj_type)

                # Gộp relationship: chỉ tạo 1 cạnh giữa 2 node, lưu list chunk_ids để tránh rác
                query = f"""
                MATCH (ch:Chunk {{id: $chunk_id}})
                MERGE (s:Entity {{name: $subj}})
                {"SET s" + subj_labels if subj_labels != ":Entity" else ""}
                MERGE (o:Entity {{name: $objn}})
                {"SET o" + obj_labels if obj_labels != ":Entity" else ""}
                
                MERGE (s)-[rel:`{relation}`]->(o)
                ON CREATE SET rel.chunk_ids = [$chunk_id],
                              rel.created_at = datetime()
                ON MATCH SET rel.chunk_ids = CASE 
                    WHEN $chunk_id IN rel.chunk_ids THEN rel.chunk_ids 
                    ELSE rel.chunk_ids + $chunk_id 
                END
                
                SET rel.updated_at = datetime(),
                    rel.raw_relation = $raw_relation
                SET rel += $rel_props
                MERGE (s)-[:MENTIONED_IN]->(ch)
                MERGE (o)-[:MENTIONED_IN]->(ch)
                """

                session.run(
                    query,
                    chunk_id=chunk_id,
                    subj=subj_name,
                    objn=obj_name,
                    raw_relation=self._clean_text(raw_relation) or relation,
                    rel_props=relation_props or {},
                )

    def upsert_knowledge_triple(
        self,
        subject: str,
        predicate: str,
        obj: str,
        chunk_id: str,
        properties: Optional[Dict[str, Any]] = None
    ):
        """
        Convenience method to upsert a single triple.
        """
        data = {
            "id": chunk_id,
            "triples": [{
                "subject": subject,
                "relation": predicate,
                "property": properties,
                "object": obj
            }]
        }
        self.upsert_knowledge_triples(data)

    def ingest_record(self, data: Dict[str, Any]):
        """
        Ingest 1 record JSONL:
        - tạo Book/Chapter/Lesson/Page/Chunk
        - tạo entities
        - tạo triples
        """
        self.create_layered_structure(data)
        self.upsert_entities(data)
        self.upsert_knowledge_triples(data)

    def ingest_jsonl(self, jsonl_path: Path):
        """
        Đọc file JSONL và ingest từng dòng.
        """
        jsonl_path = Path(jsonl_path)

        with jsonl_path.open("r", encoding="utf-8") as f:
            for line_no, line in enumerate(f, start=1):
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                    self.ingest_record(record)
                except Exception as e:
                    print(f"[WARN] Line {line_no} failed: {e}")

    # ----------------------------
    # Optional: refine / merge nodes
    # ----------------------------
    def refine_graph(self):
        """
        Khung cơ bản để gộp node trùng.
        """
        query = "MATCH (e:Entity) RETURN e.name AS name"

        with self.driver.session() as session:
            result = session.run(query)
            names = [r["name"] for r in result if r["name"]]
            return names
