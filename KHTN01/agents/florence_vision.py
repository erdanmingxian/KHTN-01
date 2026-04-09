import logging
import torch
from PIL import Image
from transformers import AutoModelForCausalLM, AutoProcessor

logger = logging.getLogger(__name__)

class FlorenceVisionAnalyzer:
    """
    Trình phân tích ảnh cục bộ sử dụng microsoft/Florence-2.
    Thực hiện 2 tác vụ liên tiếp: <MORE_DETAILED_CAPTION> và <OCR>
    """
    def __init__(self, model_id="microsoft/Florence-2-base"):
        self.model_id = model_id
        self.model = None
        self.processor = None
        self.is_loaded = False
        # Nếu có GPU, ưu tiên load lên cuda
        self.device = "cuda" if torch.cuda.is_available() else "cpu"

    def load_model(self):
        if self.is_loaded:
            return
        logger.info(f"Đang tải cấu hình thị giác {self.model_id} trên {self.device} (có thể tốn chút thời gian lần đầu)...")
        try:
            # Sửa lỗi thư viện transformers phiên bản mới do khuyết 'forced_bos_token_id'
            from transformers import PretrainedConfig, AutoConfig
            if not hasattr(PretrainedConfig, "forced_bos_token_id"):
                PretrainedConfig.forced_bos_token_id = None

            # 🛠️ Monkey-patch: Giả lập flash_attn để bypass check trong remote code của Florence-2
            import sys
            from types import ModuleType
            
            # Tạo module giả lập với đầy đủ các thuộc tính cơ bản
            mock_flash_attn = ModuleType("flash_attn")
            mock_flash_attn.__path__ = []
            sys.modules["flash_attn"] = mock_flash_attn
            sys.modules["flash_attn.flash_attn_interface"] = ModuleType("flash_attn.flash_attn_interface")
            sys.modules["flash_attn.ops"] = ModuleType("flash_attn.ops")
            sys.modules["flash_attn.ops.triton"] = ModuleType("flash_attn.ops.triton")

            config = AutoConfig.from_pretrained(self.model_id, trust_remote_code=True)
            config.attn_implementation = "eager"

            self.model = AutoModelForCausalLM.from_pretrained(
                self.model_id, 
                config=config,
                trust_remote_code=True,
                attn_implementation="eager"
            ).to(self.device).eval()
            
            self.processor = AutoProcessor.from_pretrained(
                self.model_id, 
                trust_remote_code=True
            )
            self.is_loaded = True
            logger.info("✅ Đã khởi tạo xong Florence-2 Vision Analyzer.")
        except Exception as e:
            logger.error(f"❌ Lỗi tải Florence-2: {e}")
            raise e

    def _run_task(self, image: Image.Image, task_prompt: str) -> str:
        if not self.is_loaded:
            self.load_model()
            
        # Nếu là chuỗi / path, tự động mở
        if not isinstance(image, Image.Image):
            image = Image.open(image)
            
        if image.mode != "RGB":
            image = image.convert("RGB")

        inputs = self.processor(text=task_prompt, images=image, return_tensors="pt")
        # Đưa tensor lên thiết bị tương ứng (GPU/CPU)
        inputs = {k: v.to(self.device) for k, v in inputs.items()}

        with torch.no_grad():
            generated_ids = self.model.generate(
                input_ids=inputs["input_ids"],
                pixel_values=inputs.get("pixel_values"),
                max_new_tokens=1024,
                num_beams=3
            )
            
        generated_text = self.processor.batch_decode(generated_ids, skip_special_tokens=False)[0]
        
        parsed_answer = self.processor.post_process_generation(
            generated_text, 
            task=task_prompt, 
            image_size=(image.width, image.height)
        )
        return str(parsed_answer.get(task_prompt, generated_text))

    def analyze(self, image: Image.Image) -> str:
        """
        Trích xuất mô tả chi tiết hình ảnh (Caption). Để tăng tốc, loại bỏ bước OCR riêng biệt.
        """
        try:
            if not self.is_loaded:
                self.load_model()
                
            logger.info("Florence: Đang trích xuất Caption...")
            caption_info = self._run_task(image, "<MORE_DETAILED_CAPTION>")
            
            result = f"- Nội dung và mô tả từ hình ảnh: {caption_info}\n"
            return result
            
        except Exception as e:
            logger.error(f"Lỗi khi xử lý ảnh bằng Florence-2: {e}")
            return "Không thể nhận diện hình ảnh do lỗi hệ thống cục bộ."
