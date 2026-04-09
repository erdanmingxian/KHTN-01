from __future__ import annotations

import os
import logging
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

_genai = None
try:
    import google.generativeai as genai  # official / older package
    _genai = genai
except Exception:
    try:
        from google import genai  # newer package
        _genai = genai
    except Exception:
        genai = None
        _genai = None


class GeminiGenerator:
    """
    Flexible wrapper for Google Gemini.

    Supports:
    - google.generativeai (GenerativeModel + configure)
    - google.genai (Client + models.generate_content)
    """

    def __init__(self, api_key: Optional[str] = None, model_name: Optional[str] = None):
        self.model_name = model_name or os.getenv("GENERATIVE_MODEL", "gemini-1.5-flash")
        self.api_key = api_key or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")

        self._client = None
        self._model = None

        if not self.api_key:
            logger.warning("Missing Gemini API key. Set GEMINI_API_KEY (or GOOGLE_API_KEY) in environment.")
        elif _genai is None:
            logger.warning("Google Generative AI client not found. Install either 'google-generativeai' or 'google-genai'.")
        else:
            os.environ.setdefault("GEMINI_API_KEY", self.api_key)
            os.environ.setdefault("GOOGLE_API_KEY", self.api_key)
            os.environ.setdefault("GENAI_API_KEY", self.api_key)

        try:
            if hasattr(_genai, "configure"):
                _genai.configure(api_key=self.api_key)
                logger.info("Configured google.generativeai via configure()")
                try:
                    if hasattr(_genai, "GenerativeModel"):
                        self._model = _genai.GenerativeModel(self.model_name)
                        logger.info("Using GenerativeModel: %s", self.model_name)
                except Exception as exc:
                    logger.warning("Could not init GenerativeModel: %s", exc)

            elif hasattr(_genai, "Client"):
                try:
                    self._client = _genai.Client(api_key=self.api_key)
                    logger.info("Initialized google.genai Client")
                except Exception as exc:
                    logger.warning("Could not init google.genai Client: %s", exc)
                    self._client = None
            else:
                logger.warning("Detected genai package, but no known configure/client API.")
        except Exception as exc:
            logger.warning("Error while configuring Gemini client: %s", exc)

    def _call_model(self, contents: Any) -> str:
        """
        Calls Gemini with the given contents (can be a string or a list of parts).
        """
        try:
            if self._model is not None:
                # google.generativeai handles strings and lists of [text, PIL.Image/blob]
                response = self._model.generate_content(contents)
                text = getattr(response, "text", None)
                return (text or "").strip()

            if self._client is not None and hasattr(self._client, "models"):
                # google.genai handles strings or list of contents
                response = self._client.models.generate_content(
                    model=self.model_name,
                    contents=contents,
                )
                text = getattr(response, "text", None)
                return (text or "").strip()

            # Fallback (newer/unknown version)
            from google import genai as fallback_genai  # type: ignore
            client = fallback_genai.Client(api_key=self.api_key)
            response = client.models.generate_content(
                model=self.model_name,
                contents=contents,
            )
            text = getattr(response, "text", None)
            return (text or "").strip()

        except Exception as exc:
            logger.error("Gemini call failed: %s", exc)
            raise RuntimeError("Gemini generation failed") from exc

    @staticmethod
    def _build_context_block(context_chunks: List[Dict[str, Any]]) -> str:
        """
        Xây context block phong phú: text chunk + triples liên quan.
        """
        context_parts: List[str] = []

        for i, c in enumerate(context_chunks[:8], start=1):
            if not isinstance(c, dict):
                if isinstance(c, (list, tuple)) and len(c) >= 2:
                    context_parts.append(f"[{i}] {str(c[1])[:600]}")
                else:
                    context_parts.append(f"[{i}] {str(c)[:600]}")
                continue

            # ── Lấy text chính ───────────────────────────────────────────
            txt = (c.get("text") or c.get("content") or "").strip()
            txt = txt[:600]

            # ── Lấy metadata nguồn ───────────────────────────────────────
            md = c.get("metadata") or {}
            source_parts = []
            book    = md.get("book")    or c.get("book", "")
            chapter = md.get("chapter") or c.get("chapter", "")
            lesson  = md.get("lesson")  or c.get("lesson", "")
            page    = md.get("page")    or c.get("page")

            if book:    source_parts.append(f"Sách: {book}")
            if chapter not in ("", None, -1): source_parts.append(f"Chương {chapter}")
            if lesson  not in ("", None, -1): source_parts.append(f"Bài {lesson}")
            if page    not in ("", None, -1): source_parts.append(f"Trang {page}")

            source_str = " | ".join(source_parts) if source_parts else ""

            # ── Lấy triples để bổ sung ngữ nghĩa ────────────────────────
            triples_raw = (
                c.get("triples")
                or md.get("triples")
                or []
            )
            triple_parts: List[str] = []
            if isinstance(triples_raw, list):
                for t in triples_raw[:5]:  # tối đa 5 triple mỗi chunk
                    if not isinstance(t, dict):
                        continue
                    s = str(t.get("subject") or "").strip()
                    r = str(t.get("relation") or "").strip()
                    o = str(t.get("object")   or "").strip()
                    if s and r and o:
                        # Thêm property nếu có
                        prop = t.get("property") or ""
                        props_dict = t.get("properties") or {}
                        extra = ""
                        if prop:
                            extra = f" [{prop}]"
                        elif isinstance(props_dict, dict) and props_dict:
                            extra = " [" + "; ".join(f"{k}={v}" for k, v in props_dict.items() if v) + "]"
                        triple_parts.append(f"• {s} —[{r}]→ {o}{extra}")

            # ── Gộp thành block ──────────────────────────────────────────
            lines_for_chunk: List[str] = []
            header = f"[{source_str}]" if source_str else f"[Đoạn {i}]"
            if txt:
                lines_for_chunk.append(f"{header} {txt}")
            if triple_parts:
                lines_for_chunk.append("  Quan hệ liên quan:")
                lines_for_chunk.extend(f"  {tp}" for tp in triple_parts)

            if lines_for_chunk:
                context_parts.append("\n".join(lines_for_chunk))

        return "\n\n".join(context_parts)

    def generate(self, question: str, context_chunks: List[Dict[str, Any]] = None, image: Any = None) -> str:
        """
        Build a grounded prompt from question + context_chunks (+ image) and call Gemini.
        """
        context_chunks = context_chunks or []
        context_block = self._build_context_block(context_chunks)

        prompt = f"""Bạn là một giáo viên AI chuyên về Khoa học Tự nhiên. 
Nhiệm vụ của bạn là giải thích bài học cho học sinh một cách dễ hiểu, sinh động và chính xác dựa trên SGK.

{f"## Ngữ cảnh từ sách giáo khoa (Dữ liệu gốc): \n{context_block}" if context_block else ""}

## Câu hỏi/Yêu cầu:
{question}

## Quy tắc trả lời:
1. **TRẢ LỜI TRỰC TIẾP TRỌNG TÂM**: Bạn phải đưa ra câu trả lời thật sự trước tiên. Ví dụ, nếu câu hỏi là "nước có hình dạng gì", câu đầu tiên của bạn phải khẳng định hình dạng của nước dựa theo kiến thức SGK. 
2. **NẾU KHÔNG CÓ DỮ LIỆU**: Nếu dữ liệu gốc không có thông tin để trả lời chính xác, hãy viết rõ ngay ở câu đầu tiên: "Không có dữ liệu trong các bài học hiện tại để trả lời trực tiếp câu hỏi này." Sau đó mới được phép đưa ra những thông tin liên quan hoặc liên kết lấy từ ngữ cảnh.
3. **XÂU CHUỖI THÔNG TIN**: Nếu có dữ liệu, hãy tìm và liên kết các thông tin lại với nhau một cách logic rồi mới đưa ra câu trả lời chính xác nhất. Không liệt kê trích dẫn thô.
4. **DỰA HOÀN TOÀN VÀO NGỮ CẢNH TRÊN**: Tuyệt đối không dùng kiến thức ngoài lề nếu nó mâu thuẫn hoặc không có trong dữ liệu gốc. Nếu có hình ảnh đính kèm, ưu tiên kết hợp thông tin bạn quan sát được từ ảnh với tài liệu tham chiếu. 
5. **TRÌNH BÀY**: Dùng đúng thuật ngữ. Dùng gạch đầu dòng cho các ý chính. In đậm **các từ khóa quan trọng**.

Câu trả lời:"""

        return self._call_model(prompt)

    def refine(self, previous_answer: str) -> str:
        prompt = f"""Câu trả lời trước đó là:
{previous_answer}

Hãy viết lại ngắn gọn, rõ ràng hơn, dùng gạch đầu dòng nếu cần.
Nếu không có đủ bằng chứng, hãy trả lời: "Không có dữ liệu tham chiếu".
"""
        return self._call_model(prompt)
