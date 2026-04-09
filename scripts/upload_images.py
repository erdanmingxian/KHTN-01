import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from KHTN01.config.settings import settings
from KHTN01.database.minio_client import MinioClient

def main():
    if not settings.MINIO_ENDPOINT:
        print("MINIO_ENDPOINT is not set in .env file.")
        return
        
    client = MinioClient(
        endpoint=settings.MINIO_ENDPOINT,
        access_key=settings.MINIO_ACCESS_KEY,
        secret_key=settings.MINIO_SECRET_KEY
    )
    
    images_dir = Path("data/raw/images").resolve()
    print(f"Uploading files from {images_dir} to MinIO...")
    client.upload_folder(str(images_dir), prefix="images/")
    print("Done")

if __name__ == "__main__":
    main()
