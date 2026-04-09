# engine.py
import json
import logging
import time
from typing import Any

from KHTN01.retriever.retriever import KHTN01Retriever
from KHTN01.agents.generator import GeminiGenerator
from KHTN01.config.settings import settings

logger = logging.getLogger(__name__)


class KHTN01Engine:
    def __init__(
        self,
        retriever: KHTN01Retriever,
        generator: GeminiGenerator,
        verifier: Any,
        analyzer: Any = None,
        traversal: Any = None,
        embedder: Any = None,
        milvus: Any = None,
        ranker: Any = None,
        vision_analyzer: Any = None,
    ) -> None:
        self.retriever = retriever
        self.generator = generator
        self.verifier = verifier
        self.analyzer = analyzer
        self.traversal = traversal
        self.embedder = embedder
        self.milvus = milvus
        self.ranker = ranker
        self.vision_analyzer = vision_analyzer

    def answer_question(self, question: str, image: Any = None) -> str:
        """
        Pipeline chính: hybrid_search -> generate -> verify -> append images.
        Hỗ trợ đầu vào đa phương thức (văn bản + hình ảnh).
        """
        t0 = time.perf_counter()
        
        # ── 0. Xử lý ban đầu cho trường hợp có ảnh đính kèm ─────────────────────
        original_question = question
        if image:
            if hasattr(self, 'vision_analyzer') and self.vision_analyzer:
                logger.info("Chỉ có ảnh hoặc có kèm ảnh, đang dùng cục bộ phân tích qua Florence-2...")
                try:
                    vision_text = self.vision_analyzer.analyze(image)
                    if not question.strip():
                        question = f"Mô tả và giải thích nội dung bức ảnh này dựa trên các chi tiết sau:\n{vision_text}"
                    else:
                        question = f"{question}\n\n[Thông tin nhận diện thêm từ hình ảnh do Florence-2 cung cấp: {vision_text}]"
                except Exception as e:
                    logger.warning(f"Lỗi khi xử lý ảnh qua Florence-2: {e}")
            else:
                if not question.strip():
                    question = "Mô tả nội dung khoa học trong hình ảnh này."
            
            # Đặt None để quy trình retrieval / generation dưới không cần truyền pixel map nữa
            # vì ta đã convert ra dense text an toàn.
            image = None

        # ── 1. Retrieval ────────────────────────────────────────────────────
        context = self.retriever.hybrid_search(question, image=image)
        t1 = time.perf_counter()
        logger.info("Retrieval: %.2fs, %d chunks", t1 - t0, len(context))

        if not context:
            # Nếu không tìm thấy context
            return "Không có dữ liệu."
        else:
            # ── 2. Generation ───────────────────────────────────────────────────
            try:
                # Chỉ truyền context
                answer = self.generator.generate(question, context)
            except Exception as e:
                logger.warning("Generation (Gemini) failed: %s. Dùng fallback context.", e)
                answer = None

        t2 = time.perf_counter()
        logger.info("Generation: %.2fs", t2 - t1)

        if not answer:
            answer = self._format_context_answer(question, context)
            is_valid = True
        else:
            # ── 3. Verification ─────────────────────────────────────────────────
            is_valid = True
            if self.verifier:
                try:
                    is_valid = self.verifier.verify(answer, context)
                except Exception as e:
                    logger.warning("Verifier lỗi, bỏ qua: %s", e)
                    is_valid = True

            if not is_valid:
                logger.warning("Câu trả lời không vượt qua verify, dùng fallback context.")
                answer = self._format_context_answer(question, context)

        t3 = time.perf_counter()
        logger.info("Total pipeline: %.2fs", t3 - t0)

        # ── 4. Collect images & format sources ──────────────────────────────
        images = self._collect_images(context[:3]) 
        if len(images) > 3:
            images = images[:3]

        source_list = self._extract_sources(context)

        # Build final response
        final_answer = "### 📝 Nội dung trả lời:\n\n"
        
        # Nếu là câu hỏi tự trích xuất từ ảnh, thông báo cho người dùng
        if image and not original_question.strip():
            final_answer += f"> *Hệ thống nhận diện nội dung câu hỏi: **{question}***\n\n"
            
        final_answer += answer
        
        if images:
            final_answer += "\n\n---\n**📸 Minh họa từ sách giáo khoa:**\n\n"
            for img in images:
                final_answer += f"![Ảnh minh họa]({img})\n\n"

        if source_list:
            final_answer += "\n---\n### 📚 Nguồn tham khảo:\n"
            for src in source_list:
                final_answer += f"- {src}\n"

        return final_answer

    def _extract_sources(self, context: list[dict[str, Any]]) -> list[str]:
        """Trích xuất và chuẩn hóa danh sách nguồn từ context."""
        sources = []
        seen = set()
        for c in context:
            md = c.get("metadata") or {}
            book = md.get("book") or c.get("book")
            page = md.get("page") or c.get("page")
            chapter = md.get("chapter") or c.get("chapter")
            lesson = md.get("lesson") or c.get("lesson")

            parts = []
            if book: parts.append(f"Sách: {book}")
            if chapter and chapter not in (None, -1, ""): parts.append(f"Chương {chapter}")
            if lesson and lesson not in (None, -1, ""): parts.append(f"Bài {lesson}")
            if page and page not in (None, -1, ""): parts.append(f"Trang {page}")
            
            if parts:
                s_str = " | ".join(parts)
                if s_str not in seen:
                    sources.append(s_str)
                    seen.add(s_str)
        return sources[:5] # Tối đa 5 nguồn

    def _collect_images(self, context: list[dict[str, Any]]) -> list[str]:
        """
        Thu thập URL ảnh từ context.
        Hỗ trợ cả 2 dạng lưu trữ:
          - metadata["link_images"]  → list đã parse
          - metadata["link_images_json"] → string JSON
          - chunk["link_images"] → list trực tiếp
          - metadata["row"]["link_images"] → lồng trong row (đặc thù Neo4j)
        """
        if not settings.MINIO_ENDPOINT:
            return []

        try:
            from KHTN01.database.minio_client import MinioClient
            minio_client = MinioClient(
                endpoint=settings.MINIO_ENDPOINT,
                access_key=settings.MINIO_ACCESS_KEY,
                secret_key=settings.MINIO_SECRET_KEY,
            )
        except Exception as e:
            logger.warning("Không khởi tạo được MinIO client: %s", e)
            return []

        images: list[str] = []
        seen: set[str] = set()

        # Chỉ lấy ảnh từ 3 chunks đầu tiên để đảm bảo tính liên quan cao nhất
        # (Top-k kết quả thường chứa thông tin cốt lõi của câu trả lời)
        relevant_context = context[:3]
        
        logger.info("Collecting images from %d most relevant chunks", len(relevant_context))

        for c in relevant_context:
            md = c.get("metadata") or {}

            # Lấy thông tin JSON thô hoặc object
            raw_images = (
                c.get("link_images")
                or md.get("link_images")
                or md.get("link_images_json")
                or md.get("row", {}).get("link_images")
                or c.get("metadata", {}).get("link_images")
            )

            if isinstance(raw_images, str):
                try:
                    raw_images = json.loads(raw_images)
                except Exception:
                    # Nếu parse lỗi hoặc không phải json, thử gom thành mảng chứa 1 phần tử
                    # (trường hợp path thuần tuý không phải json)
                    raw_images = [raw_images] if raw_images.strip() else []

            link_images = raw_images

            if not link_images or not isinstance(link_images, (list, tuple)):
                continue

            for link in link_images:
                if not link:
                    continue
                link_str = str(link).strip()
                if not link_str or link_str in seen:
                    continue
                    
                # Fix: MinIO lưu với prefix 'images/' theo như script upload_images.py
                if not link_str.startswith("images/"):
                    link_str = f"images/{link_str}"

                try:
                    url = minio_client.get_url(link_str)
                    if url:
                        images.append(url)
                        seen.add(link_str)
                        logger.info("Added image URL: %s", link_str)
                except Exception as e:
                    logger.warning("Không lấy được URL ảnh '%s': %s", link_str, e)

        if not images:
            logger.info("No relevant images found in top context.")
            
        return images

    def _format_context_answer(self, question: str, context: list[dict[str, Any]]) -> str:
        """Fallback: định dạng context thô khi LLM không trả lời được."""
        lines = []
        
        # Nếu có context, dòng đầu tiên sẽ lấy nội dung tốt nhất để "trả lời trực tiếp"
        if context:
            best_chunk_text = (context[0].get("text") or "").strip()
            lines.append(f"**Trả lời:** {best_chunk_text}")
            lines.append("")
            lines.append("**Các thông tin liên quan khác từ sách giáo khoa:**")
        else:
            lines.append("**Trả lời:** Không có dữ liệu.")
            lines.append("")

        top_context: list[dict[str, Any]] = list(context)[:5]
        for i, c in enumerate(top_context, start=1):
            text = (c.get("text") or "").strip()
            md: dict[str, Any] = c.get("metadata") or {}

            page    = md.get("page")    or c.get("page")
            chapter = md.get("chapter") or c.get("chapter")
            lesson  = md.get("lesson")  or c.get("lesson")
            book    = md.get("book")    or c.get("book")

            source_parts: list[str] = []
            if book:    source_parts.append(f"Sách: {book}")
            if chapter: source_parts.append(f"Chương {chapter}")
            if lesson:  source_parts.append(f"Bài {lesson}")
            if page not in (None, -1, ""):
                source_parts.append(f"Trang {page}")

            source = " | ".join(source_parts) if source_parts else "Nguồn không rõ"
            lines.append(f"{i}. **[{source}]** {text}")

        return "\n".join(lines)

    # ── Legacy hybrid_search (giữ để tương thích) ─────────────────────────
    def hybrid_search(self, question: str) -> list[tuple[float, str, Any]]:
        analysis: dict[str, Any] = self.analyzer.analyze_query(question)
        entities: list[dict[str, Any]] = analysis["entities"]

        graph_context: list[dict[str, Any]] = self.traversal.get_subgraph_context(entities)

        qvec = self.embedder.encode(question)
        vector_results = self.milvus.search(qvec)

        candidates: list[tuple[float, str, Any]] = []

        for r in vector_results[0]:
            text: str = r.entity.get("text") or ""
            meta: Any = r.entity.get("metadata")
            vector_sim: float = r.distance

            entity_coverage = self.compute_entity_coverage(text, entities)
            graph_score = self.compute_graph_connectivity(text, graph_context)

            score: float = self.ranker.calculate_score(
                vector_sim, graph_score, entity_coverage,
            )
            candidates.append((score, text, meta))

        candidates.sort(reverse=True)
        return candidates[:5]

    def compute_entity_coverage(self, text: str, entities: list[dict[str, Any]]) -> float:
        count = sum(1 for e in entities if e["name"].lower() in text.lower())
        return count / max(len(entities), 1)

    def compute_graph_connectivity(self, text: str, graph_context: list[dict[str, Any]]) -> float:
        score = sum(
            1 for fact in graph_context
            if (fact.get("subject") or "").lower() in text.lower()
        )
        return score / max(len(graph_context), 1)
