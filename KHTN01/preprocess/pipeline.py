# KHTN01/preprocess/pipeline.py (chỉ phần cần thay)
import uuid
import logging
from pathlib import Path

from sentence_transformers import SentenceTransformer

from KHTN01.database.neo4j_client import Neo4jClient
from KHTN01.database.milvus_client import MilvusClient
from KHTN01.config.settings import settings
from KHTN01.preprocess.excel_parser import ExcelParser

logging.basicConfig(level=logging.INFO)

class ProcessingPipeline:
    def __init__(self):
        logging.info("Initializing pipeline components...")
        self.parser = ExcelParser()
        self.neo4j = Neo4jClient(uri=settings.NEO4J_URI, user=settings.NEO4J_USER, password=settings.NEO4J_PASSWORD)
        self.milvus = MilvusClient(host=settings.MILVUS_HOST, port=settings.MILVUS_PORT)
        # embedder local (SentenceTransformer). Import phía trên.
        self.embedder = SentenceTransformer("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")

    def run_ingestion(self, file_path: str, grade: int = None):
        records = self.parser.parse(file_path)
        logging.info(f"Total records extracted from excel: {len(records)}")

        file_name = Path(file_path).stem
        self.neo4j.driver.session().run("MERGE (b:Book {name: $name})", name=file_name)

        for record in records:
            # record already has an 'id' from Excel, but we can regenerate or keep it.
            # pipeline.py previously used a new uuid. Let's stick to that for consistency if needed, 
            # but ensure it's passed to all components.
            chunk_id = record.get("id") or str(uuid.uuid4())
            record["id"] = chunk_id
            if not record.get("book"):
                record["book"] = file_name
            
            text = record.get("text_chunk") or ""
            
            # 1. Embedding & Milvus
            if text:
                try:
                    import json
                    vec = self.embedder.encode(text)
                    vector = [float(x) for x in vec.tolist()]
                    link_images_json = json.dumps(record.get("link_images", []))
                    self.milvus.insert(
                        embeddings=[vector],
                        texts=[text],
                        metadatas=[{
                            "chunk_id": chunk_id, 
                            "book": file_name, 
                            "chapter": record.get("chapter"), 
                            "lesson": record.get("lesson"),
                            "link_images": link_images_json
                        }]
                    )
                except Exception as e:
                    logging.error(f"Embedding/Milvus failed for chunk {chunk_id}: {e}")

            # 2. Neo4j ingestion using the robust ingest_record method
            try:
                self.neo4j.ingest_record(record)
            except Exception as e:
                logging.error(f"Neo4j ingestion failed for record {chunk_id}: {e}")

        logging.info("Successfully finished ingestion.")
