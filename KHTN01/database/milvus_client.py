from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from pymilvus import (
    Collection,
    CollectionSchema,
    DataType,
    FieldSchema,
    connections,
    utility,
)


class MilvusClient:
    """
    Milvus client cho JSONL mới.

    JSONL expected format mỗi record:
    {
        "id": "...",
        "book": "...",
        "chapter": "...",
        "lesson": "...",
        "page": 86,
        "text_chunk": "...",
        "entities": ["..."] or [{"name": "...", "type": "..."}],
        "triples": [
            {
                "subject": "...",
                "relation": "...",
                "property": "...",
                "properties": {...},
                "object": "..."
            }
        ],
        "link_images": [...],
        "source_row": 12
    }

    Thiết kế:
    - text: text gốc của chunk
    - search_text: text dùng để embed/search, có ghép entities + triples + context
    - metadata_json: lưu toàn bộ record để retriever dùng lại
    """

    def __init__(
        self,
        host: str = "localhost",
        port: int = 19530,
        collection_name: str = "KHTN01_vectors",
    ):
        self.collection_name = collection_name
        connections.connect(alias="default", host=host, port=str(port))

        if utility.has_collection(self.collection_name):
            self.collection = Collection(self.collection_name)
            self.collection.load()
        else:
            self.collection = None

    # ----------------------------
    # Schema / collection
    # ----------------------------
    def _create_collection(self, dim: int):
        fields = [
            FieldSchema(name="pk", dtype=DataType.INT64, is_primary=True, auto_id=True),
            FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=dim),
            FieldSchema(name="text", dtype=DataType.VARCHAR, max_length=5000),
            FieldSchema(name="search_text", dtype=DataType.VARCHAR, max_length=12000),
            FieldSchema(name="chunk_id", dtype=DataType.VARCHAR, max_length=64),
            FieldSchema(name="book", dtype=DataType.VARCHAR, max_length=256),
            FieldSchema(name="chapter", dtype=DataType.VARCHAR, max_length=256),
            FieldSchema(name="lesson", dtype=DataType.VARCHAR, max_length=256),
            FieldSchema(name="page", dtype=DataType.INT64),
            FieldSchema(name="source_row", dtype=DataType.INT64),
            FieldSchema(name="entities_json", dtype=DataType.VARCHAR, max_length=16000),
            FieldSchema(name="triples_json", dtype=DataType.VARCHAR, max_length=32000),
            FieldSchema(name="link_images_json", dtype=DataType.VARCHAR, max_length=8000),
            FieldSchema(name="metadata_json", dtype=DataType.VARCHAR, max_length=32000),
        ]

        schema = CollectionSchema(fields, description="KHTN01 Vector Store")
        collection = Collection(name=self.collection_name, schema=schema)

        index_params = {
            "metric_type": "COSINE",
            "index_type": "IVF_FLAT",
            "params": {"nlist": 1024},
        }

        collection.create_index(field_name="embedding", index_params=index_params)
        collection.load()
        self.collection = collection
        print("Milvus collection created:", self.collection_name)

    def drop_collection(self):
        if utility.has_collection(self.collection_name):
            utility.drop_collection(self.collection_name)
        self.collection = None

    def reset_collection(self):
        self.drop_collection()

    # ----------------------------
    # Normalization helpers
    # ----------------------------
    @staticmethod
    def _clean_text(value: Any) -> str:
        if value is None:
            return ""
        if isinstance(value, str):
            return value.strip()
        return str(value).strip()

    @staticmethod
    def _safe_int(value: Any, default: int = -1) -> int:
        try:
            if value is None:
                return default
            if isinstance(value, str) and not value.strip():
                return default
            return int(value)
        except Exception:
            return default

    @staticmethod
    def _json_dumps(value: Any) -> str:
        try:
            return json.dumps(value, ensure_ascii=False, default=str)
        except Exception:
            return json.dumps(str(value), ensure_ascii=False)

    @staticmethod
    def _normalize_entities(entities: Any) -> List[str]:
        if not entities:
            return []

        out: List[str] = []
        if isinstance(entities, list):
            for item in entities:
                if isinstance(item, dict):
                    name = item.get("name")
                else:
                    name = item
                if name is None:
                    continue
                text = str(name).strip()
                if text:
                    out.append(text)
        elif isinstance(entities, str):
            parts = [p.strip() for p in entities.split(";") if p.strip()]
            out.extend(parts)

        seen = set()
        result = []
        for x in out:
            key = x.lower()
            if key not in seen:
                seen.add(key)
                result.append(x)
        return result

    @staticmethod
    def _triple_to_text(triple: Dict[str, Any]) -> str:
        subject = triple.get("subject")
        relation = triple.get("relation")
        object_ = triple.get("object")
        props = triple.get("properties") or {}

        if isinstance(subject, dict):
            subject = subject.get("name")
        if isinstance(object_, dict):
            object_ = object_.get("name")

        s = str(subject).strip() if subject is not None else ""
        r = str(relation).strip() if relation is not None else ""
        o = str(object_).strip() if object_ is not None else ""

        if not s and not r and not o:
            return ""

        base = " ".join(part for part in [s, r, o] if part)
        if props and isinstance(props, dict):
            prop_bits = []
            for k, v in props.items():
                if v is None:
                    continue
                prop_bits.append(f"{k}={v}")
            if prop_bits:
                base += " | " + "; ".join(prop_bits)
        return base.strip()

    def _build_search_text(self, record: Dict[str, Any]) -> str:
        parts: List[str] = []

        text_chunk = self._clean_text(record.get("text_chunk"))
        if text_chunk:
            parts.append(text_chunk)

        entities = self._normalize_entities(record.get("entities"))
        if entities:
            parts.append("Entities: " + "; ".join(entities))

        triples = record.get("triples") or []
        if isinstance(triples, list) and triples:
            triple_texts = []
            for t in triples:
                if isinstance(t, dict):
                    tt = self._triple_to_text(t)
                    if tt:
                        triple_texts.append(tt)
            if triple_texts:
                parts.append("Triples: " + " || ".join(triple_texts))

        book = self._clean_text(record.get("book"))
        chapter = self._clean_text(record.get("chapter"))
        lesson = self._clean_text(record.get("lesson"))
        page = record.get("page")
        source_row = record.get("source_row")

        meta_bits = []
        if book:
            meta_bits.append(f"Book: {book}")
        if chapter:
            meta_bits.append(f"Chapter: {chapter}")
        if lesson:
            meta_bits.append(f"Lesson: {lesson}")
        if page not in (None, "", -1):
            meta_bits.append(f"Page: {page}")
        if source_row not in (None, "", -1):
            meta_bits.append(f"Source row: {source_row}")

        if meta_bits:
            parts.append("Context: " + " | ".join(meta_bits))

        return "\n".join(parts).strip()

    def _build_filter_expr(
        self,
        book: Optional[str] = None,
        chapter: Optional[str] = None,
        lesson: Optional[str] = None,
        page: Optional[int] = None,
    ) -> Optional[str]:
        clauses = []

        def q(s: str) -> str:
            return s.replace("\\", "\\\\").replace('"', '\\"')

        if book:
            clauses.append(f'book == "{q(book)}"')
        if chapter:
            clauses.append(f'chapter == "{q(chapter)}"')
        if lesson:
            clauses.append(f'lesson == "{q(lesson)}"')
        if page is not None and page != -1:
            clauses.append(f"page == {int(page)}")

        if not clauses:
            return None
        return " and ".join(clauses)

    # ----------------------------
    # Insert
    # ----------------------------
    def insert(
        self,
        embeddings: List[List[float]],
        texts: List[str],
        metadatas: List[Dict[str, Any]],
        search_texts: Optional[List[str]] = None,
    ):
        if not embeddings or not texts:
            raise ValueError("embeddings/texts required")

        n = len(embeddings)
        if len(texts) != n or len(metadatas) != n:
            raise ValueError("Length mismatch")

        if search_texts is not None and len(search_texts) != n:
            raise ValueError("search_texts length mismatch")

        dim = len(embeddings[0])

        if self.collection is None:
            self._create_collection(dim)

        chunk_ids = []
        books = []
        chapters = []
        lessons = []
        pages = []
        source_rows = []
        search_text_values = []
        entities_json_values = []
        triples_json_values = []
        link_images_json_values = []
        metadata_json_values = []

        for i, m in enumerate(metadatas):
            chunk_ids.append(self._clean_text(m.get("id")) or f"chunk_{i}")
            books.append(self._clean_text(m.get("book")))
            chapters.append(self._clean_text(m.get("chapter")))
            lessons.append(self._clean_text(m.get("lesson")))
            pages.append(self._safe_int(m.get("page"), default=-1))
            source_rows.append(self._safe_int(m.get("source_row"), default=-1))

            if search_texts is not None:
                search_text_values.append(search_texts[i])
            else:
                search_text_values.append(texts[i])

            entities_json_values.append(self._json_dumps(m.get("entities", [])))
            triples_json_values.append(self._json_dumps(m.get("triples", [])))
            link_images_json_values.append(self._json_dumps(m.get("link_images", [])))
            metadata_json_values.append(self._json_dumps(m))

        data = [
            embeddings,
            texts,
            search_text_values,
            chunk_ids,
            books,
            chapters,
            lessons,
            pages,
            source_rows,
            entities_json_values,
            triples_json_values,
            link_images_json_values,
            metadata_json_values,
        ]

        result = self.collection.insert(data)
        self.collection.flush()
        return result

    def insert_from_jsonl(self, jsonl_path, embed_fn):
        """
        Đọc JSONL mới và nạp vào Milvus.
        embed_fn: hàm nhận 1 string -> vector
        """
        texts = []
        embeddings = []
        metadatas = []
        search_texts = []

        with open(jsonl_path, "r", encoding="utf-8") as f:
            for line_no, line in enumerate(f, start=1):
                line = line.strip()
                if not line:
                    continue

                record = json.loads(line)
                text = self._clean_text(record.get("text_chunk"))
                if not text:
                    continue

                search_text = self._build_search_text(record)
                vector = embed_fn(search_text)

                if vector is None:
                    continue

                texts.append(text)
                embeddings.append(vector)
                metadatas.append(record)
                search_texts.append(search_text)

        return self.insert(
            embeddings=embeddings,
            texts=texts,
            metadatas=metadatas,
            search_texts=search_texts,
        )

    # ----------------------------
    # Search
    # ----------------------------
    def search(
        self,
        query_vector: List[float],
        top_k: int = 5,
        nprobe: int = 10,
        filter_expr: Optional[str] = None,
        book: Optional[str] = None,
        chapter: Optional[str] = None,
        lesson: Optional[str] = None,
        page: Optional[int] = None,
    ):
        if self.collection is None:
            # Lazy load if collection was created post-init
            if utility.has_collection(self.collection_name):
                self.collection = Collection(self.collection_name)
                self.collection.load()
            else:
                import logging
                logging.getLogger(__name__).warning(f"Milvus collection '{self.collection_name}' not found. Returning empty results.")
                return []

        auto_filter = self._build_filter_expr(book=book, chapter=chapter, lesson=lesson, page=page)
        expr = filter_expr or auto_filter

        search_params = {
            "metric_type": "COSINE",
            "params": {"nprobe": nprobe},
        }

        results = self.collection.search(
            data=[query_vector],
            anns_field="embedding",
            param=search_params,
            limit=top_k,
            expr=expr,
            output_fields=[
                "text",
                "search_text",
                "chunk_id",
                "book",
                "chapter",
                "lesson",
                "page",
                "source_row",
                "entities_json",
                "triples_json",
                "link_images_json",
                "metadata_json",
            ],
        )

        hits = []
        for hit in results[0]:
            try:
                entity = hit.entity
                meta_raw = entity.get("metadata_json")
                parsed_meta = json.loads(meta_raw) if meta_raw else {}
            except Exception:
                parsed_meta = {}

            try:
                entities_raw = entity.get("entities_json")
                entities_parsed = json.loads(entities_raw) if entities_raw else []
            except Exception:
                entities_parsed = []

            try:
                triples_raw = entity.get("triples_json")
                triples_parsed = json.loads(triples_raw) if triples_raw else []
            except Exception:
                triples_parsed = []

            try:
                links_raw = entity.get("link_images_json")
                links_parsed = json.loads(links_raw) if links_raw else []
            except Exception:
                links_parsed = []

            hits.append({
                "text": entity.get("text"),
                "search_text": entity.get("search_text"),
                "chunk_id": entity.get("chunk_id"),
                "book": entity.get("book"),
                "chapter": entity.get("chapter"),
                "lesson": entity.get("lesson"),
                "page": entity.get("page"),
                "source_row": entity.get("source_row"),
                "entities": entities_parsed,
                "triples": triples_parsed,
                "link_images": links_parsed,
                "metadata": parsed_meta,
                "score": getattr(hit, "distance", None),
            })

        return hits

    def count(self) -> int:
        if self.collection is None:
            return 0
        return self.collection.num_entities
