from __future__ import annotations

from pathlib import Path
import logging
import os
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

logger = logging.getLogger(__name__)

DEFAULT_INTENT_ID2LABEL = {
    0: "definition",
    1: "cause",
    2: "compare",
    3: "location",
    4: "query",
    5: "identification",
    6: "solution",
}

DEFAULT_RELATION_SCHEMA: Dict[str, List[str]] = {
    "definition": ["IS_A", "HAS_PROPERTY", "RELATED_TO"],
    "type_of": ["IS_A"],
    "part_of": ["PART_OF"],
    "has_property": ["HAS_PROPERTY"],
    "causes": ["CAUSES"],
    "requires": ["REQUIRES"],
    "uses": ["USES"],
    "compares": ["COMPARES_WITH"],
    "location": ["OCCURS_IN"],
    "affects": ["AFFECTS"],
    "identification": ["IS_A", "DEFINITION", "NATURE", "CHARACTERISTIC"],
    "solution": ["METHOD", "STEPS", "REQUIRES", "USES", "PROCESS"],
    "query": [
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
}

ENTITY_KEYWORDS: Dict[str, List[str]] = {
    "phenomenon": [
        "mưa",
        "gió",
        "sấm",
        "sét",
        "nắng",
        "nhiệt độ",
        "hơi nước",
        "vòng tuần hoàn",
        "thời tiết",
        "mặt trời",
        "trái đất",
    ],
    "organism": [
        "con vật",
        "loài vật",
        "thực vật",
        "động vật",
        "cây",
        "hoa",
        "lá",
        "rễ",
        "thân",
        "vi khuẩn",
        "nấm",
        "sâu bọ",
        "chim",
    ],
    "object": [
        "không khí",
        "nước",
        "đất",
        "đá",
        "hỗn hợp",
        "dung dịch",
        "thực phẩm",
        "thức ăn",
        "đồ dùng",
        "gạo",
        "thịt bò",
        "thịt lợn",
        "thịt gà",
        "chất đạm",
        "chất béo",
        "chất bột đường",
        "chất dinh dưỡng",
        "năng lượng",
        "rau",
        "quả",
        "trứng",
        "sữa",
        "cá",
    ],
    "process": [
        "quang hợp",
        "trao đổi chất",
        "sinh sản",
        "hô hấp",
        "tiêu hóa",
        "nóng chảy",
        "đông đặc",
        "bay hơi",
        "ngưng tụ",
    ],
    "location": [
        "môi trường",
        "rừng",
        "biển",
        "sa mạc",
        "ao hồ",
        "sông",
    ],
}

ENTITY_TYPE_TO_LABEL = {
    "phenomenon": "Phenomenon",
    "organism": "Organism",
    "object": "Object",
    "process": "Process",
    "location": "Location",
}

DEFINITION_PATTERNS = [
    "là gì",
    "định nghĩa",
    "nghĩa là gì",
    "có nghĩa là gì",
    "thế nào",
]

TYPE_OF_PATTERNS = [
    "thuộc nhóm nào",
    "thuộc loại gì",
    "loại nào",
    "được xem là",
    "xếp vào",
    "là loại gì",
]

PART_OF_PATTERNS = [
    "bộ phận của",
    "cấu tạo từ",
    "bao gồm",
    "gồm những",
    "là thành phần của",
]

# Bỏ các mẫu quá rộng như "có gì", "cung cấp" để tránh route sai.
PROPERTY_PATTERNS = [
    "có tính chất",
    "có đặc điểm",
    "chứa",
    "thành phần",
    "tác dụng gì",
    "vai trò gì",
    "dùng để",
    "có bao nhiêu",
    "bao nhiêu",
]

CAUSE_PATTERNS = [
    "tại sao",
    "vì sao",
    "nguyên nhân",
    "do đâu",
    "lý do",
    "gây ra",
    "dẫn đến",
    "làm cho",
    "là do",
]

REQUIRE_PATTERNS = [
    "cần",
    "phụ thuộc vào",
    "xảy ra khi có",
    "điều kiện",
    "đòi hỏi",
]

USE_PATTERNS = [
    "dùng để",
    "ứng dụng vào",
    "phục vụ",
    "sử dụng để",
]

COMPARE_PATTERNS = [
    "so sánh",
    "khác nhau",
    "giống nhau",
    "phân biệt",
    "khác với",
    "giống với",
]

LOCATION_PATTERNS = [
    "ở đâu",
    "nơi nào",
    "chỗ nào",
    "thuộc đâu",
    "nằm ở đâu",
    "được tìm thấy ở",
]

AFFECT_PATTERNS = [
    "ảnh hưởng",
    "tác động",
    "chi phối",
    "làm thay đổi",
    "ảnh hưởng đến",
]
EATABLE_PATTERNS = [
    "có ăn được không",
    "ăn được không",
    "có thể ăn được không",
    "có ăn được",
    "có thể ăn",
]

DANGER_PATTERNS = [
    "nguy hiểm",
    "có hại",
    "gây hại",
    "độc",
    "chết",
    "tác hại",
    "ảnh hưởng xấu",
]

SAFETY_PATTERNS = [
    "an toàn",
    "lành tính",
    "không sao",
    "không có hại",
    "không độc",
]

IDENTIFICATION_PATTERNS = [
    "đây là cái gì",
    "đây là gì",
    "đây là con gì",
    "đây là cây gì",
    "đây là vật gì",
    "đây là bộ phận nào",
    "tên là gì",
    "gọi là gì",
    "nhận diện",
    "nhận dạng",
    "xác định đối tượng",
]

SOLUTION_PATTERNS = [
    "giải thế nào",
    "giải bài này",
    "giải bài tập",
    "cách giải",
    "hướng dẫn giải",
    "phương pháp giải",
    "quy trình giải",
    "các bước thực hiện",
    "làm sao để giải",
    "làm thế nào để giải",
    "làm bài này",
]

ANCHOR_BREAK_PATTERNS = sorted(
    set(
        DEFINITION_PATTERNS
        + TYPE_OF_PATTERNS
        + PART_OF_PATTERNS
        + PROPERTY_PATTERNS
        + CAUSE_PATTERNS
        + REQUIRE_PATTERNS
        + USE_PATTERNS
        + COMPARE_PATTERNS
        + LOCATION_PATTERNS
        + AFFECT_PATTERNS
        + EATABLE_PATTERNS
        + DANGER_PATTERNS
        + SAFETY_PATTERNS
        + ["cung cấp", "bao nhiêu"]
    ),
    key=len,
    reverse=True,
)
SAFE_RELATION_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
NUM_UNIT_RE = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*(%|kg|g|mg|l|ml|cm|mm|m|km|°c|c|ph|giờ|phút|ngày|tuần|tháng|năm)\b",
    re.IGNORECASE,
)


@dataclass
class SemanticParseResult:
    intent: str
    relation: str
    template_id: Optional[str]
    slots: Dict[str, Any]
    entities: List[Dict[str, Any]]
    confidence: float
    mode: str
    original_query: str


class VietnameseWordSegmenter:
    def __init__(
        self,
        vncorenlp_dir: Optional[str] = None,
        download_if_missing: bool = False,
    ):
        self.available = False
        self.annotator = None

        try:
            import py_vncorenlp  # type: ignore

            if vncorenlp_dir:
                if download_if_missing and not os.path.exists(vncorenlp_dir):
                    logger.info("Downloading VnCoreNLP model to %s", vncorenlp_dir)
                    py_vncorenlp.download_model(save_dir=vncorenlp_dir)

                if os.path.exists(vncorenlp_dir):
                    self.annotator = py_vncorenlp.VnCoreNLP(
                        annotators=["wseg"],
                        save_dir=vncorenlp_dir,
                    )
                    self.available = True
                    logger.info("VnCoreNLP segmenter loaded from %s", vncorenlp_dir)
                else:
                    logger.warning(
                        "vncorenlp_dir does not exist: %s. Falling back to raw text.",
                        vncorenlp_dir,
                    )
            else:
                logger.warning("vncorenlp_dir not provided. Falling back to raw text.")
        except Exception as exc:
            logger.warning("Could not initialize VnCoreNLP segmenter: %s", exc)

    @staticmethod
    def _flatten_output(output: Any) -> str:
        if output is None:
            return ""
        if isinstance(output, str):
            return output
        if isinstance(output, list):
            tokens: List[str] = []
            for item in output:
                if isinstance(item, list):
                    tokens.extend(str(x) for x in item)
                else:
                    tokens.append(str(item))
            return " ".join(tokens)
        return str(output)

    def segment(self, text: str) -> str:
        if not self.available or self.annotator is None:
            return text

        try:
            segmented = self.annotator.word_segment(text)
            return self._flatten_output(segmented)
        except Exception as exc:
            logger.warning("Segmentation failed, fallback to raw text: %s", exc)
            return text


class QueryAnalyzer:
    def __init__(
        self,
        intent_model_path: Optional[str] = None,
        entity_model_path: Optional[str] = None,
        segmenter: Optional[VietnameseWordSegmenter] = None,
        intent_id2label: Optional[Dict[int, str]] = None,
        confidence_threshold: float = 0.50,
        vncorenlp_dir: Optional[str] = None,
        download_segmenter: bool = False,
        relation_schema: Optional[Dict[str, List[str]]] = None,
    ):
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.confidence_threshold = confidence_threshold
        self.entity_model_path = entity_model_path
        self.relation_schema = relation_schema or DEFAULT_RELATION_SCHEMA

        self.segmenter = segmenter or VietnameseWordSegmenter(
            vncorenlp_dir=vncorenlp_dir,
            download_if_missing=download_segmenter,
        )

        self.intent_tokenizer = None
        self.intent_model = None

        project_root = Path(__file__).resolve().parents[2]
        default_model_path = project_root / "phobert_intent_model"

        raw_model_path = intent_model_path or os.environ.get("PHOBERT_INTENT_MODEL_PATH")
        model_path = Path(raw_model_path).expanduser().resolve() if raw_model_path else default_model_path

        if model_path.exists():
            try:
                self.intent_tokenizer = AutoTokenizer.from_pretrained(str(model_path))
                self.intent_model = AutoModelForSequenceClassification.from_pretrained(str(model_path)).to(self.device)
                self.intent_model.eval()

                config_id2label = getattr(self.intent_model.config, "id2label", None)
                if config_id2label:
                    normalized = {}
                    for k, v in config_id2label.items():
                        try:
                            normalized[int(k)] = v
                        except Exception:
                            normalized[k] = v
                    self.intent_id2label = normalized
                else:
                    self.intent_id2label = intent_id2label or DEFAULT_INTENT_ID2LABEL

                logger.info("Loaded PhoBERT intent model from %s", model_path)
            except Exception as exc:
                logger.warning("Could not load intent model '%s'. Fallback to rules. %s", model_path, exc)
                self.intent_id2label = intent_id2label or DEFAULT_INTENT_ID2LABEL
        else:
            logger.warning("Intent model path does not exist: %s. Fallback to rules.", model_path)
            self.intent_id2label = intent_id2label or DEFAULT_INTENT_ID2LABEL

    def preprocess_text(self, text: str) -> str:
        return self.segmenter.segment(text)

    @staticmethod
    def _contains_any(text: str, patterns: List[str]) -> bool:
        low = text.lower()
        return any(p in low for p in patterns)

    @staticmethod
    def _unique_keep_order(items: List[str]) -> List[str]:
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

    @staticmethod
    def _normalize_relation_type(value: Any) -> Optional[str]:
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
    @staticmethod
    def _cleanup_anchor_candidate(candidate: str) -> str:
        text = re.sub(r"\s+", " ", candidate).strip(" \t\r\n,.;:!?？")
        if not text:
            return ""

        trailing_noise = re.compile(
            r"\s+(?:cung cấp|có|được|là|ở|thì|nào|gì|đó|ăn|dùng|sử dụng)$",
            re.IGNORECASE,
        )

        prev = None
        while text and prev != text:
            prev = text
            text = trailing_noise.sub("", text).strip(" \t\r\n,.;:!?？")

        return text
    def _rule_based_intent(self, query: str) -> Dict[str, Any]:
        low = query.lower()

        if self._contains_any(low, COMPARE_PATTERNS):
            return {"intent": "compare", "confidence": 0.72}
        if self._contains_any(low, CAUSE_PATTERNS):
            return {"intent": "cause", "confidence": 0.75}
        if self._contains_any(low, LOCATION_PATTERNS):
            return {"intent": "location", "confidence": 0.72}
        if self._contains_any(low, REQUIRE_PATTERNS):
            return {"intent": "requires", "confidence": 0.72}
        if self._contains_any(low, USE_PATTERNS):
            return {"intent": "uses", "confidence": 0.72}
        if self._contains_any(low, AFFECT_PATTERNS):
            return {"intent": "affects", "confidence": 0.72}
        if self._contains_any(low, PART_OF_PATTERNS):
            return {"intent": "part_of", "confidence": 0.74}
        if self._contains_any(low, TYPE_OF_PATTERNS):
            return {"intent": "type_of", "confidence": 0.74}
        if self._contains_any(low, PROPERTY_PATTERNS):
            return {"intent": "has_property", "confidence": 0.73}
        if self._contains_any(low, DANGER_PATTERNS):
            return {"intent": "danger", "confidence": 0.80}
        if self._contains_any(low, SAFETY_PATTERNS):
            return {"intent": "safety", "confidence": 0.80}
        if self._contains_any(low, IDENTIFICATION_PATTERNS):
            return {"intent": "identification", "confidence": 0.75}
        if self._contains_any(low, SOLUTION_PATTERNS):
            return {"intent": "solution", "confidence": 0.75}
        if self._contains_any(low, DEFINITION_PATTERNS):
            return {"intent": "definition", "confidence": 0.70}

        return {"intent": "query", "confidence": 0.50}

    @torch.no_grad()
    def predict_intent(self, query: str) -> Dict[str, Any]:
        if self.intent_model is None or self.intent_tokenizer is None:
            return self._rule_based_intent(query)

        text = self.preprocess_text(query)
        inputs = self.intent_tokenizer(
            text,
            return_tensors="pt",
            truncation=True,
            max_length=256,
            padding=True,
        ).to(self.device)

        outputs = self.intent_model(**inputs)
        probs = torch.softmax(outputs.logits, dim=-1)
        pred_id = int(torch.argmax(probs, dim=-1).item())
        confidence = float(torch.max(probs).item())
        intent = self.intent_id2label.get(pred_id, "query")
        return {"intent": intent, "confidence": confidence}

    def _extract_anchor_entity(self, query: str) -> Optional[str]:
        low = query.lower()
        markers = sorted(set(ANCHOR_BREAK_PATTERNS), key=len, reverse=True)

        best: Optional[str] = None
        best_idx: Optional[int] = None

        for marker in markers:
            idx = low.find(marker)
            if idx > 0:
                cand = self._cleanup_anchor_candidate(query[:idx])
                cand = re.sub(
                    r"^(các|những|một|the|của|là|có|có phải|như|và)\s+",
                    "",
                    cand,
                    flags=re.IGNORECASE,
                )
                if len(cand) >= 2:
                    if best_idx is None or idx < best_idx:
                        best = cand
                        best_idx = idx

        return best

    def _match_keyword_entities(self, query: str) -> List[Dict[str, Any]]:
        entities: List[Dict[str, Any]] = []
        seen = set()
        low = query.lower()

        for entity_type, phrases in ENTITY_KEYWORDS.items():
            for phrase in sorted(phrases, key=len, reverse=True):
                phrase_low = phrase.lower()
                if phrase_low in low and phrase_low not in seen:
                    entities.append({"name": phrase, "type": entity_type})
                    seen.add(phrase_low)

        return entities

    def extract_entities_rule(self, query: str) -> List[Dict[str, Any]]:
        entities: List[Dict[str, Any]] = []
        seen = set()

        anchor = self._extract_anchor_entity(query)
        if anchor:
            anchor_norm = anchor.lower().strip()
            guessed_type = "object"
            for t, phrases in ENTITY_KEYWORDS.items():
                if any(anchor_norm == p.lower() for p in phrases):
                    guessed_type = t
                    break

            entities.append({"name": anchor, "type": guessed_type})
            seen.add(anchor_norm)

        for ent in self._match_keyword_entities(query):
            name_norm = ent["name"].lower().strip()
            if name_norm in seen:
                continue
            seen.add(name_norm)
            entities.append(ent)

        return entities

    def _schema_relations_for_intent(self, intent: str) -> List[str]:
        raw = self.relation_schema.get(intent, [])
        normalized = [self._normalize_relation_type(x) for x in raw]
        return self._unique_keep_order([x for x in normalized if x])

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
            "identification": "T_DEFINITION",
            "solution": "T_QUERY",
            "edible": "T_QUERY",
            "danger": "T_HAS_PROPERTY",
            "safety": "T_HAS_PROPERTY",
            "query": "T_QUERY",
        }
        return mapping.get(intent, "T_QUERY")

    def _normalize_semantic_intent(self, intent: str) -> str:
        low = (intent or "").strip().lower()
        alias = {
            "definition": "definition",
            "type_of": "type_of",
            "part_of": "part_of",
            "has_property": "has_property",
            "cause": "causes",
            "causes": "causes",
            "requires": "requires",
            "uses": "uses",
            "compare": "compares",
            "compares": "compares",
            "location": "location",
            "affects": "affects",
            "identification": "identification",
            "solution": "solution",
            "edible": "T_QUERY",
            "query": "query",
        }
        return alias.get(low, "query")

    def _rule_based_semantic(self, query: str) -> Dict[str, Any]:
        low = query.lower()

        if self._contains_any(low, EATABLE_PATTERNS):
            semantic_intent = "edible"
        elif self._contains_any(low, TYPE_OF_PATTERNS):
            semantic_intent = "type_of"
        elif self._contains_any(low, PART_OF_PATTERNS):
            semantic_intent = "part_of"
        elif self._contains_any(low, PROPERTY_PATTERNS):
            semantic_intent = "has_property"
        elif self._contains_any(low, CAUSE_PATTERNS):
            semantic_intent = "causes"
        elif self._contains_any(low, REQUIRE_PATTERNS):
            semantic_intent = "requires"
        elif self._contains_any(low, USE_PATTERNS):
            semantic_intent = "uses"
        elif self._contains_any(low, COMPARE_PATTERNS):
            semantic_intent = "compares"
        elif self._contains_any(low, LOCATION_PATTERNS):
            semantic_intent = "location"
        elif self._contains_any(low, AFFECT_PATTERNS):
            semantic_intent = "affects"
        elif self._contains_any(low, DEFINITION_PATTERNS):
            semantic_intent = "definition"
        elif self._contains_any(low, DANGER_PATTERNS):
            semantic_intent = "danger"
        elif self._contains_any(low, SAFETY_PATTERNS):
            semantic_intent = "safety"
        else:
            semantic_intent = "query"

        relation_candidates = self._schema_relations_for_intent(semantic_intent)
        if not relation_candidates:
            relation_candidates = self._schema_relations_for_intent("query") or ["RELATED_TO"]

        relation = relation_candidates[0]
        template_id = self._template_for_intent(semantic_intent)

        confidence_map = {
            "type_of": 0.80,
            "part_of": 0.80,
            "has_property": 0.76,
            "causes": 0.80,
            "requires": 0.77,
            "uses": 0.77,
            "compares": 0.76,
            "location": 0.74,
            "affects": 0.78,
            "edible": 0.60,
            "definition": 0.72,
            "query": 0.50,
        }
        confidence = confidence_map.get(semantic_intent, 0.50)

        return {
            "semantic_intent": semantic_intent,
            "relation": relation,
            "relation_candidates": relation_candidates,
            "template_id": template_id,
            "confidence": confidence,
            "source": "rule",
        }

    def extract_relation_properties(self, query: str, semantic_intent: str) -> Dict[str, Any]:
        low = query.lower()
        props: Dict[str, Any] = {}

        # Những property này chỉ là gợi ý ngữ nghĩa; router sẽ lọc tiếp.
        for marker in ["nếu", "khi", "trong trường hợp", "trong điều kiện", "vào", "ở", "trong"]:
            if marker in low:
                tail = low.split(marker, 1)[1].strip(" \t\r\n,.;:!?")
                if tail:
                    key = "condition" if semantic_intent in {"requires", "causes"} else "context"
                    props[key] = tail[:120]
                break

        if semantic_intent in {"causes", "affects"}:
            if any(w in low for w in ["nghiêm trọng", "mạnh", "rõ rệt", "lớn", "cao"]):
                props["strength"] = "high"
            elif any(w in low for w in ["nhẹ", "ít", "yếu"]):
                props["strength"] = "low"

            if "không" in low or "chẳng" in low:
                props["polarity"] = "negative"
            elif any(w in low for w in ["gây", "dẫn đến", "làm cho", "ảnh hưởng", "tác động"]):
                props["polarity"] = "positive"

        if semantic_intent == "has_property":
            num_unit = NUM_UNIT_RE.search(query)
            if num_unit:
                props["value"] = num_unit.group(1).replace(",", ".")
                props["unit"] = num_unit.group(2)

        if semantic_intent == "requires":
            if any(w in low for w in ["môi trường", "điều kiện", "nhiệt độ", "ánh sáng", "nước"]):
                props["environment"] = next(
                    (w for w in ["môi trường", "điều kiện", "nhiệt độ", "ánh sáng", "nước"] if w in low),
                    None,
                )
            if "ngoại trừ" in low or "trừ khi" in low:
                props["exception"] = (
                    low.split("ngoại trừ", 1)[-1].strip()
                    if "ngoại trừ" in low
                    else low.split("trừ khi", 1)[-1].strip()
                )

        if semantic_intent == "uses":
            if "để" in low:
                props["purpose"] = low.split("để", 1)[1].strip(" \t\r\n,.;:!?")[:120]

        return {k: v for k, v in props.items() if v not in (None, "", [])}

    def build_semantic_parse(self, query: str) -> Dict[str, Any]:
        model_intent_info = self.predict_intent(query)
        entities = self.extract_entities_rule(query)
        rule_info = self._rule_based_semantic(query)

        model_semantic = self._normalize_semantic_intent(model_intent_info["intent"])
        model_conf = float(model_intent_info["confidence"] or 0.0)
        rule_semantic = rule_info["semantic_intent"]
        rule_conf = float(rule_info["confidence"] or 0.0)

        # Quy tắc mới:
        # - Nếu rule ra intent cụ thể và đủ tự tin, ưu tiên rule
        # - Nếu rule chỉ là query, nhưng model đủ tự tin, ưu tiên model
        # - Nếu cả hai đều yếu, vẫn giữ intent cụ thể hơn
        if rule_semantic != "query" and (rule_conf >= self.confidence_threshold or model_conf < self.confidence_threshold):
            semantic_intent = rule_semantic
            relation = rule_info["relation"]
            relation_candidates = rule_info["relation_candidates"]
            template_id = rule_info["template_id"]
            relation_confidence = rule_conf
            relation_source = rule_info["source"]
        else:
            semantic_intent = model_semantic
            relation_candidates = (
                self._schema_relations_for_intent(semantic_intent)
                or self._schema_relations_for_intent("query")
                or ["RELATED_TO"]
            )
            relation_candidates = self._unique_keep_order(relation_candidates)
            relation = relation_candidates[0]
            template_id = self._template_for_intent(semantic_intent)
            relation_confidence = model_conf
            relation_source = "model"

        # Nếu model rất tự tin và rule quá yếu, cho model thắng.
        if semantic_intent != "query" and model_conf >= self.confidence_threshold + 0.15 and rule_conf < self.confidence_threshold:
            semantic_intent = model_semantic
            relation_candidates = (
                self._schema_relations_for_intent(semantic_intent)
                or self._schema_relations_for_intent("query")
                or ["RELATED_TO"]
            )
            relation_candidates = self._unique_keep_order(relation_candidates)
            relation = relation_candidates[0]
            template_id = self._template_for_intent(semantic_intent)
            relation_confidence = model_conf
            relation_source = "model"

        relation_properties = self.extract_relation_properties(query, semantic_intent)

        slots: Dict[str, Any] = {
            "intent": semantic_intent,
            "model_intent": model_intent_info["intent"],
            "relation": relation,
            "relation_candidates": relation_candidates,
            "relation_confidence": relation_confidence,
            "relation_source": relation_source,
            "template_id": template_id,
            "relation_properties": relation_properties,
        }

        if entities:
            top_entity = entities[0]
            slots["entity"] = top_entity["name"]
            slots["target_type"] = ENTITY_TYPE_TO_LABEL.get(top_entity.get("type", "object"), "Entity")

        if len(entities) >= 2:
            slots["entity2"] = entities[1]["name"]

        combined_confidence = max(model_conf, relation_confidence)

        # Chỉ vào graph khi có template + entity + confidence đủ
        mode = "hybrid"
        if template_id and slots.get("entity") and combined_confidence >= self.confidence_threshold:
            mode = "graph"

        return {
            "intent": semantic_intent,
            "model_intent": model_intent_info["intent"],
            "relation": relation,
            "relation_candidates": relation_candidates,
            "relation_confidence": relation_confidence,
            "relation_source": relation_source,
            "template_id": template_id,
            "slots": slots,
            "entities": entities,
            "confidence": model_conf,
            "mode": mode,
            "original_query": query,
        }

    def analyze_query(self, query: str) -> Dict[str, Any]:
        return self.build_semantic_parse(query)
