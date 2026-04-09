import logging
import os
import sys
from pathlib import Path

# Add project root to sys.path
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

from KHTN01.preprocess.pipeline import ProcessingPipeline
from KHTN01.database.neo4j_client import Neo4jClient
from KHTN01.database.milvus_client import MilvusClient
from KHTN01.preprocess.excel_parser import parse_excel_to_jsonl

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def main():
    try:
        # 1. Check Connectivity
        print("Step 0: Checking database connectivity...")
        neo4j = Neo4jClient()
        try:
            neo4j.driver.verify_connectivity()
            print("Neo4j connectivity verified.")
        except Exception as e:
            print(f"ERROR: Cannot connect to Neo4j: {e}")
            print("Please ensure Neo4j is running (check Docker containers).")
            return

        milvus = MilvusClient()
        # Milvus check could be added here if needed

        # 2. Clear Neo4j
        print("Step 1: Clearing Neo4j database...")
        if hasattr(neo4j, 'clear_database'):
            neo4j.clear_database()
            print("Neo4j database cleared.")
        else:
            print("WARNING: Neo4jClient DOES NOT HAVE clear_database method!")
        
        # 3. Reset Milvus
        logger.info("Step 2: Resetting Milvus collection...")
        milvus.reset_collection()
        logger.info("Milvus collection reset.")
        
        # 4. Update JSONL intermediate file
        logger.info("Step 3: Updating intermediate JSONL file...")
        jsonl_output = Path("data/processed/khtn_lop4.jsonl").resolve()
        parse_excel_to_jsonl(Path("data/raw/khtn_lop4.xlsx").resolve(), jsonl_output)
        logger.info(f"JSONL file updated at {jsonl_output}")

        # 5. Run Ingestion Pipeline
        logger.info("Step 4: Starting ingestion pipeline for khtn_lop4.xlsx...")
        pipeline = ProcessingPipeline()
        pipeline.run_ingestion("data/raw/khtn_lop4.xlsx")
        logger.info("Successfully finished re-ingestion.")
        
        neo4j.close()

    except Exception as e:
        logger.error(f"An error occurred during re-ingestion: {e}", exc_info=True)
        sys.exit(1)

if __name__ == "__main__":
    main()
