import os
import sys
import logging
from pathlib import Path
from PIL import Image

# Thêm đường dẫn project_root vào sys.path để có thể import các module
project_root = Path(__file__).resolve().parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from KHTN01.retriever.retriever import KHTN01Retriever
from KHTN01.database.neo4j_client import Neo4jClient
from KHTN01.database.milvus_client import MilvusClient
from KHTN01.config.settings import settings
from KHTN01.preprocess.extractor import GeminiExtractor
from KHTN01.agents.generator import GeminiGenerator
from KHTN01.agents.engine import KHTN01Engine

# Cấu hình logging
logging.basicConfig(level=logging.WARNING)
logger = logging.getLogger("KHTN01")
logger.setLevel(logging.INFO)

class SystemCore:
    """
    Lớp xử lý chính của hệ thống.
    Đóng vai trò là File xử lý trung tâm (Core processing file) tách biệt với giao diện.
    Áp dụng Singleton pattern để đảm bảo chỉ load model một lần.
    """
    _instance = None

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self):
        logger.info("Đang khởi tạo KHTN01 System Core...")
        try:
            self.neo4j_client = Neo4jClient(settings.NEO4J_URI, settings.NEO4J_USER, settings.NEO4J_PASSWORD)
            self.milvus_client = MilvusClient(settings.MILVUS_HOST, settings.MILVUS_PORT)
            self.extractor = GeminiExtractor()
            
            BASE_DIR = project_root
            VNCORENLP_DIR = BASE_DIR / "vendor" / "vncorenlp"
            INTENT_MODEL_DIR = BASE_DIR / "phobert_intent_model"

            self.retriever = KHTN01Retriever(
                milvus=self.milvus_client,
                neo4j=self.neo4j_client,
                extractor=self.extractor,
                analyzer_model_path=str(INTENT_MODEL_DIR) if INTENT_MODEL_DIR.exists() else None,
                vncorenlp_dir=str(VNCORENLP_DIR) if VNCORENLP_DIR.exists() else None,
            )

            self.llm = GeminiGenerator(
                api_key=settings.GEMINI_API_KEY,
                model_name=settings.GENERATIVE_MODEL,
            )

            # Khởi tạo mô hình chạy cục bộ Florence-2
            from KHTN01.agents.florence_vision import FlorenceVisionAnalyzer
            self.vision_analyzer = FlorenceVisionAnalyzer("microsoft/Florence-2-base")

            self.engine = KHTN01Engine(
                retriever=self.retriever,
                generator=self.llm,
                verifier=None, # Verifier có thể tích hợp sau nếu cần
                vision_analyzer=self.vision_analyzer
            )
            logger.info("✅ KHTN01 System Core đã khởi tạo thành công!")
        except Exception as e:
            logger.error(f"❌ Lỗi khởi tạo System Core: {e}")
            raise e

    def process_query(self, query: str, image: Image.Image = None) -> str:
        """
        Hàm xử lý câu hỏi chính yếu từ bất kì giao diện nào.
        """
        return self.engine.answer_question(query, image=image)

# Hàm helper thuận tiện để gọi từ Streamlit hoặc bất kỳ Frontend/Giao diện nào khác.
def get_system_response(query: str, image: Image.Image = None) -> str:
    """
    Điểm truy cập (Entrypoint) xử lý nghiệp vụ cho UI.
    Tất cả logic hệ thống nằm ở đây để UI (Streamlit, React, CLI...)
    chỉ việc gọi hàm này để nhận kết quả.
    """
    core = SystemCore.get_instance()
    return core.process_query(query, image=image)
