# BÁO CÁO KỸ THUẬT & HƯỚNG DẪN VẬN HÀNH: HỆ THỐNG TRÍ TUỆ NHÂN TẠO KHTN01

## 1. Tổng quan hệ thống (System Overview)
Hệ thống **KHTN01** là một nền tảng thực nghiệm ứng dụng công nghệ **Retrieval-Augmented Generation (RAG)** đa tầng. Mục tiêu cốt lõi là hỗ trợ giáo dục môn Khoa học Tự nhiên thông qua việc kết hợp giữa **Đồ thị tri thức (Knowledge Graph)** và **Cơ sở dữ liệu Vector** để cung cấp câu trả lời chính xác, có căn cứ và hỗ trợ đa phương thức (văn bản & hình ảnh).

## 2. Kiến trúc kỹ thuật (Technical Architecture)
Hệ thống được xây dựng trên kiến trúc module hóa bền vững, đảm bảo khả năng mở rộng:

- **Lớp Lưu trữ Tri thức (Knowledge Representation)**:
    - **Graph Database (Neo4j)**: Lưu trữ cấu trúc Ontology, các mối quan hệ thực thể (Entities/Relations) của chương trình học KHTN.
    - **Vector Database (Milvus)**: Lưu trữ các đoạn tri thức dưới dạng bản nhúng (Embeddings) phục vụ tìm kiếm ngữ nghĩa nâng cao.
- **Lớp Quản lý Đa phương thức (Multimodal Management)**:
    - **Object Storage (MinIO)**: Kho lưu trữ tập trung cho các tài nguyên hình ảnh, sơ đồ minh họa phục vụ phản hồi trực quan.
- **Lớp Suy luận Trí tuệ (Inference Engine)**:
    - **Cốt lõi LLM**: Sử dụng **Gemini 1.5 Flash** để thực hiện suy luận và tổng hợp câu trả lời dựa trên ngữ cảnh được cung cấp.
    - **Module Thị giác máy tính**: Tích hợp **Florence-2** để phân tích và trích xuất thông tin từ hình ảnh do người dùng tải lên.

## 3. Phương pháp luận & Quy trình xử lý (Methodology & Pipeline)
Quy trình xử lý truy vấn của KHTN01 tuân thủ mô hình RAG nâng cao:
1. **Phân tích truy vấn (Query Analysis)**: Định danh thực thể và xác định ý định người dùng.
2. **Truy xuất hỗn hợp (Hybrid Retrieval)**: Đồng bộ hóa việc tìm kiếm trên Đồ thị (Graph Traversal) và Kho vector (Semantic Search) để thu thập ngữ cảnh toàn diện nhất.
3. **Phối hợp đa phương thức (Multimodal Fusion)**: Kết hợp thông tin từ văn bản và hình ảnh tải lên để làm giàu ngữ cảnh đầu vào cho LLM.
4. **Tạo phản hồi (Generation)**: LLM tổng hợp câu trả lời cuối cùng, loại bỏ hiện tượng "ảo giác" (hallucination) bằng cách chỉ dựa trên dữ liệu đã được truy xuất.

## 4. Triển khai và Cài đặt (Deployment & Installation)

### 4.1. Yêu cầu môi trường
- **Ngôn ngữ**: Python 3.10 hoặc cao hơn.
- **Hạ tầng**: Docker Desktop (đối với môi trường Windows) để quản lý các dịch vụ DB.

### 4.2. Thiết lập môi trường ảo và cấu hình
```powershell
# 1. Tạo và kích hoạt môi trường ảo
python -m venv .venv
.venv\Scripts\activate

# 2. Cài đặt các thư viện cần thiết
pip install -r requirements.txt

# 3. Cấu hình biến môi trường
# Copy tệp .env.example thành .env và điền GEMINI_API_KEY của bạn vào
copy .env.example .env
```

### 4.3. Cài đặt Mô hình AI & Công cụ ngôn ngữ (Bắt buộc)
Do giới hạn dung lượng của GitHub, các tệp mô hình nặng đã bị chặn. Bạn cần tải và đặt chúng vào đúng vị trí như sau:

#### 1. Mô hình Phân loại Ý định (PhoBERT)
Tạo thư mục `phobert_intent_model/` ở thư mục gốc và bỏ các tệp sau vào:
- `model.safetensors` (Quan trọng nhất)
- `config.json`
- `vocab.txt`
- `bpe.codes`
- `tokenizer_config.json`
- `id2label.json` / `label2id.json`

#### 2. Công cụ Tách từ (VnCoreNLP)
Đảm bảo thư mục `vendor/vncorenlp/` có đầy đủ:
- `VnCoreNLP-1.2.jar`
- Thư mục `models/` (chứa các tệp wordsegmenter, postagger, ner, dep)

> [!TIP]
> **Link tải trọn bộ Model (Khuyên dùng)**: [Dán link Google Drive của bạn vào đây để người dùng dễ tải]

### 4.4. Khởi chạy hạ tầng Database (Docker)
```powershell
cd Docker
docker-compose up -d
```
*Ghi chú: Lệnh này kích hoạt đồng thời Neo4j, Milvus, MinIO và Redis.*

## 5. Quy trình nạp dữ liệu (Data Ingestion Pipeline)
Để hệ thống có thể hoạt động, cần thực hiện nạp dữ liệu từ Excel vào các kho tri thức:
1. **Khởi động Docker**: Đảm bảo các dịch vụ Neo4j, Milvus, MinIO đang chạy.
2. **Nạp dữ liệu tổng hợp**: 
   ```powershell
   python scripts/reingest_data.py
   ```
   *(Lệnh này sẽ tự động cập nhật tệp JSONL, nạp dữ liệu vào Neo4j và Milvus cùng một lúc).*

3. **Nạp hình ảnh (nếu cần)**: `python scripts/upload_images.py` (Lưu trữ ảnh vào MinIO).

## 6. Vận hành thực nghiệm (Operation)
Khởi chạy giao diện tương tác người dùng:
```powershell
streamlit run app.py
```
- **Tương tác văn bản**: Truy vấn các kiến thức khoa học trong phạm vi dữ liệu đã nạp.
- **Tương tác hình ảnh**: Tải lên hình ảnh bài tập/sơ đồ để nhận giải thích chi tiết từ hệ thống.

---
*Tài liệu này phục vụ cho mục đích nghiên cứu và vận hành hệ thống KHTN01.*
