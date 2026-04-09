from __future__ import annotations

from typing import List, Dict, Any, Optional, Sequence
import json
import logging
import os

from KHTN01.database.milvus_client import MilvusClient
from KHTN01.database.neo4j_client import Neo4jClient
from KHTN01.retriever.traversal import GraphTraversal
from KHTN01.retriever.analyzer import QueryAnalyzer
from KHTN01.retriever.template_router import CypherTemplateRouter, CypherQuery
from KHTN01.retriever.hybrid_ranker import HybridRanker
from KHTN01.preprocess.extractor import GeminiExtractor

logger = logging.getLogger(__name__)


class KHTN01Retriever:
    def __init__(
        self,
        milvus: MilvusClient,
        neo4j: Neo4jClient,
        extractor: Optional[GeminiExtractor] = None,
        **kwargs
    ):
        self.milvus = milvus
        self.neo4j = neo4j
        self.extractor = extractor or GeminiExtractor()

        analyzer_model_path = kwargs.pop("analyzer_model_path", None) or os.environ.get("PHOBERT_INTENT_MODEL_PATH")
        vncorenlp_dir = kwargs.pop("vncorenlp_dir", None) or os.environ.get("VNCORENLP_DIR")
        confidence_threshold = float(kwargs.pop("analysis_confidence_threshold", 0.55))
        download_segmenter = bool(kwargs.pop("download_segmenter", False))

        self.analyzer = QueryAnalyzer(
            intent_model_path=analyzer_model_path,
            vncorenlp_dir=vncorenlp_dir,
            confidence_threshold=confidence_threshold,
            download_segmenter=download_segmenter,
        )
        self.template_router = CypherTemplateRouter()
        self.traversal = GraphTraversal(neo4j)
        self.ranker = HybridRanker()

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

        seen = set()
        result = []
        for name in names:
            if name not in seen:
                seen.add(name)
                result.append(name)
        return result

    @staticmethod
    def _normalize_vector_score(raw_score: Any) -> float:
        """
        Chuẩn hoá nhẹ:
        - nếu là similarity nằm trong [0, 1] thì giữ nguyên
        - nếu là distance > 1 thì đổi sang điểm thuận chiều
        """
        try:
            score = float(raw_score)
        except Exception:
            return 0.0

        if score < 0:
            return 0.0

        if score <= 1.0:
            return score

        return 1.0 / (1.0 + score)

    def hybrid_search(self, question: str, image: Any = None, top_k: int = 5) -> List[Dict[str, Any]]:
        """
        Tìm kiếm lai (Hybrid Search) kết hợp Đồ thị (Neo4j) và Vector (Milvus).
        Hỗ trợ đa phương thức: Nếu có ảnh, dùng ảnh để làm giàu nội dung tìm kiếm.
        """


        # 2. Phân tích truy vấn (PhoBERT)
        analysis = self.analyzer.analyze_query(question)
        entities = self._normalize_entities(analysis.get("entities", []))

        # 3. Graph Traversal (Ưu tiên các quan hệ cốt lõi - đã tối ưu ở bước trước)
        graph_context = self.traversal.get_subgraph_context(entities)

        # 4. Graph Mode Search (Nếu cần)
        graph_results = []
        if analysis.get("mode") == "graph" or (image and entities):
            query_bundle = self.template_router.build_from_analysis(analysis)
            if query_bundle:
                graph_hits = self._run_cypher(query_bundle.cypher, query_bundle.params)
                if graph_hits:
                    graph_results = self._format_graph_hits(graph_hits, analysis, query_bundle, top_k=top_k)

        # 5. Vector Search
        qvec = self.extractor.get_embedding(question)
        if qvec is None:
            return graph_results[:top_k]

        vec_hits = self.milvus.search(qvec, top_k=top_k) or []

        candidates = []
        for hit in vec_hits:
            text = hit.get("text") or ""
            search_text = hit.get("search_text") or text
            metadata = hit.get("metadata") or {}

            raw_vector_score = hit.get("score")
            if raw_vector_score is None:
                raw_vector_score = hit.get("distance", 0.0)
            vector_score = self._normalize_vector_score(raw_vector_score)

            entity_coverage = self._compute_entity_coverage(search_text, entities)
            graph_score = self._compute_graph_connectivity(search_text, graph_context)

            # Re-ranking logic
            final_score = self.ranker.calculate_score(
                vector_sim=vector_score,
                graph_connectivity=graph_score,
                entity_coverage=entity_coverage
            )

            candidates.append({
                "score": final_score,
                "text": text or search_text,
                "metadata": metadata,
                "source": "hybrid",
                "analysis": analysis,
            })

        # 6. Combine & Rank
        combined = graph_results + candidates
        combined.sort(key=lambda x: x["score"], reverse=True)
        
        seen = set()
        final_candidates = []
        for c in combined:
            t_norm = c["text"].strip().lower()
            if t_norm not in seen:
                seen.add(t_norm)
                final_candidates.append(c)

        return final_candidates[:top_k]

    def _run_cypher(self, query: str, params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        params = params or {}

        for method_name in ("run_cypher", "execute_query", "query"):
            method = getattr(self.neo4j, method_name, None)
            if callable(method):
                try:
                    result = method(query, params=params)
                except TypeError:
                    try:
                        result = method(query, **params)
                    except TypeError:
                        result = method(query)
                return self._normalize_neo4j_result(result)

        driver = getattr(self.neo4j, "driver", None)
        if driver is not None:
            with driver.session() as session:
                rows = session.run(query, **params)
                return [dict(row) for row in rows]

        raise AttributeError(
            "Neo4j client does not expose run_cypher/execute_query/query or driver.session()."
        )

    @staticmethod
    def _normalize_neo4j_result(result: Any) -> List[Dict[str, Any]]:
        if result is None:
            return []

        if isinstance(result, list):
            normalized = []
            for item in result:
                if isinstance(item, dict):
                    normalized.append(item)
                else:
                    try:
                        normalized.append(dict(item))
                    except Exception:
                        normalized.append({"value": item})
            return normalized

        try:
            return [dict(row) for row in result]
        except Exception:
            return [{"value": result}]

    def _format_graph_hits(
        self,
        rows: List[Dict[str, Any]],
        analysis: Dict[str, Any],
        query_bundle: Optional[CypherQuery] = None,
        top_k: int = 5,
    ) -> List[Dict[str, Any]]:
        confidence = float(analysis.get("confidence") or 0.6)
        candidates = []
        seen_keys = set()

        for row in rows:
            text = self._extract_text_from_row(row)
            if not text:
                continue

            rel_props = row.get("relation_properties") or {}
            try:
                rel_props_key = json.dumps(rel_props, ensure_ascii=False, sort_keys=True, default=str)
            except Exception:
                rel_props_key = str(rel_props)

            key = (
                text.strip().lower(),
                str(row.get("relation") or "").strip().lower(),
                rel_props_key,
            )
            if key in seen_keys:
                continue
            seen_keys.add(key)

            # Trích xuất metadata nguồn từ row Neo4j để Generator trích dẫn được
            chunk_meta: Dict[str, Any] = {}
            for field in ("book", "chapter", "lesson", "page", "source_row", "link_images"):
                val = row.get(field)
                if val is not None and val not in ("", -1):
                    chunk_meta[field] = val

            # Nếu row có chunk_properties hoặc chunk_meta lồng nhau
            chunk_props = row.get("chunk_properties") or {}
            if isinstance(chunk_props, dict):
                for field in ("book", "chapter", "lesson", "page"):
                    if field not in chunk_meta and chunk_props.get(field) not in (None, "", -1):
                        chunk_meta[field] = chunk_props[field]

            candidates.append({
                "score": max(confidence, 0.5),
                "text": text,
                "metadata": {
                    **chunk_meta,
                    "source": "graph",
                    "analysis": analysis,
                    "template_id": query_bundle.template_id if query_bundle else None,
                    "cypher": query_bundle.cypher if query_bundle else None,
                    "row": row,
                },
            })

        candidates.sort(key=lambda x: x["score"], reverse=True)
        return candidates[:top_k]

    @staticmethod
    def _stringify(value: Any) -> str:
        if value is None:
            return ""
        if isinstance(value, (str, int, float, bool)):
            return str(value)
        if isinstance(value, list):
            return ", ".join(KHTN01Retriever._stringify(v) for v in value if v is not None)
        if isinstance(value, dict):
            try:
                return json.dumps(value, ensure_ascii=False)
            except Exception:
                return str(value)
        return str(value)

    def _extract_text_from_row(self, row: Dict[str, Any]) -> str:
        # Dựng base text từ subject-relation-object
        source_text = self._stringify(row.get("source_text") or row.get("entity_a") or row.get("subject"))
        target_text = self._stringify(row.get("target_text") or row.get("entity_b") or row.get("object"))
        relation = self._stringify(row.get("relation"))

        base_parts = []
        if source_text:
            base_parts.append(source_text)
        if relation:
            base_parts.append(f"có mối quan hệ '{relation}' với")
        if target_text:
            base_parts.append(target_text)
        
        base_text = " ".join(base_parts) if base_parts else ""

        # Lấy thêm các thuộc tính mở rộng (value, unit, condition, context...)
        rel_props_raw = row.get("relation_properties") or {}
        prop_parts = []
        
        # relation_properties có thể là list (từ collect trong Cypher) hoặc dict
        rel_props_list = rel_props_raw if isinstance(rel_props_raw, list) else [rel_props_raw]
        
        key_map = {
            "usage": "công dụng",
            "property": "tính chất",
            "condition": "điều kiện",
            "context": "ngữ cảnh",
            "purpose": "mục đích",
            "environment": "môi trường",
            "strength": "mức độ",
            "polarity": "chiều hướng",
            "value": "giá trị",
            "unit": "đơn vị",
            "reason": "nguyên nhân",
            "cause": "nguyên nhân",
            "effect": "kết quả",
            "danger": "nguy hiểm",
            "safety": "an toàn",
            "toxic": "độc tính"
        }

        for p in rel_props_list:
            if isinstance(p, dict):
                for k, v in p.items():
                    if v not in (None, "", [], {}):
                        v_str = self._stringify(v)
                        label = key_map.get(k, k)
                        prop_parts.append(f"{label} là {v_str}")
        
        prop_text = ", ".join(prop_parts)

        if base_text and prop_text:
            return f"{base_text} ({prop_text})"
        if base_text:
            return base_text
        if prop_text:
            return prop_text

        # Fallback về các field rác nếu không dựng được câu fact chuẩn
        preferred_keys = [
            "text",
            "answer",
            "definition",
            "name",
            "title",
            "value",
            "entity",
            "entity_a",
            "entity_b",
            "subject",
            "object",
            "anchor_text",
        ]
        for key in preferred_keys:
            if key in row and row[key] not in (None, "", [], {}):
                return self._stringify(row[key])

        parts = []
        for k, v in row.items():
            if k != "relation_properties" and v not in (None, "", [], {}):
                parts.append(f"{k}: {self._stringify(v)}")
        return " | ".join(parts) if parts else ""

    def _compute_entity_coverage(self, text: str, entities: Sequence[Any]) -> float:
        names = self._normalize_entities(entities)
        if not names:
            return 0.0

        text_lower = (text or "").lower()
        found = 0
        for name in names:
            if name.lower() in text_lower:
                found += 1
        return found / max(1, len(names))

    def _compute_graph_connectivity(self, text: str, graph_context: List[Dict[str, Any]]) -> float:
        if not graph_context:
            return 0.0

        text_lower = (text or "").lower()
        count = 0

        for fact in graph_context:
            subject = str(fact.get("subject") or "").lower()
            object_ = str(fact.get("object") or "").lower()
            relations = fact.get("path_relations") or []
            relation = str(fact.get("relation") or "").lower()

            hit = False
            if (subject and subject in text_lower) or (subject and text_lower in subject):
                hit = True
            if (object_ and object_ in text_lower) or (object_ and text_lower in object_):
                hit = True
            if (relation and relation in text_lower) or (relation and text_lower in relation):
                hit = True

            if not hit and isinstance(relations, list):
                for rel in relations:
                    rel_text = str(rel).lower()
                    if (rel_text and rel_text in text_lower) or (rel_text and text_lower in rel_text):
                        hit = True
                        break

            if hit:
                count += 1

        return count / max(1, len(graph_context))
