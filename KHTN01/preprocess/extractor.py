import os
import logging
from typing import List, Any, Optional
from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)


class GeminiExtractor:
    def __init__(self, api_key: str = None, model_name: str = None, gen_model_name: str = "gemini-1.5-flash"):
        self.model_name = model_name or "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
        self.gen_model_name = gen_model_name
        self.api_key = api_key or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        
        # 1. Khởi tạo Local Text Embedder
        try:
            logger.info(f"Extractor: Đang tải mô hình local {self.model_name}...")
            self._local_embedder = SentenceTransformer(self.model_name)
            logger.info("Extractor: Đã cấu hình dùng Local Embedding thành công.")
        except Exception as e:
            logger.error(f"Không thể tải mô hình local: {e}")
            # RuntimeError ở đây có thể gây crash hệ thống, nên ta để fallback log
            self._local_embedder = None

        # 2. Không khởi tạo Gemini Client cho Vision tasks nữa
        self._gemini_model = None

    def get_embedding(self, text: str) -> List[float]:
        if not text or not text.strip():
            return [0.0] * 384
        if self._local_embedder is None:
            return [0.0] * 384
        try:
            vec = self._local_embedder.encode(text)
            return [float(x) for x in vec.tolist()]
        except Exception as e:
            logger.error(f"Lỗi khi tạo embedding local: {e}")
            return [0.0] * 384
