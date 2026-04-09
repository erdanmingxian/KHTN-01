from sentence_transformers import SentenceTransformer
from pathlib import Path
from KHTN01.database.milvus_client import MilvusClient
jsonl_path = Path("data/processed/khtn_lop4.jsonl").resolve()
# Load model (ph?i gi?ng lúc query)
model = SentenceTransformer("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")

def embed_fn(text: str):
    vec = model.encode(text)
    return vec.tolist() if hasattr(vec, "tolist") else list(vec)

if __name__ == "__main__":
    milvus = MilvusClient()

    # ?? n?u schema c? -> reset
    milvus.reset_collection()
    milvus.insert_from_jsonl(jsonl_path, embed_fn)

    print("DONE INGEST MILVUS")
