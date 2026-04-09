#minio_client.py
import logging
from pathlib import Path
from minio import Minio

logger = logging.getLogger(__name__)

class MinioClient:
    def __init__(self, endpoint, access_key, secret_key):
        self.client = Minio(endpoint, access_key=access_key, secret_key=secret_key, secure=False)
        self.bucket = "multimodal-resources"
        if not self.client.bucket_exists(self.bucket):
            self.client.make_bucket(self.bucket)

    def get_url(self, object_name):
        # Trả về link ảnh minh họa cho node tri thức
        try:
            return self.client.presigned_get_object(self.bucket, object_name)
        except Exception as e:
            logger.warning(f"Failed to get MinIo URL for {object_name}: {e}")
            return None

    def upload_image(self, local_path, object_name):
        self.client.fput_object(self.bucket, object_name, local_path)
        logger.info(f"Uploaded {local_path} to {self.bucket}/{object_name}")

    def upload_folder(self, folder_path, prefix="images/"):
        folder = Path(folder_path)
        if not folder.exists() or not folder.is_dir():
            logger.warning(f"Folder {folder_path} doesn't exist or is not a directory.")
            return

        cnt = 0
        for file in folder.rglob("*"):
            if file.is_file() and file.suffix.lower() in [".jpg", ".jpeg", ".png", ".webp"]:
                object_name = f"{prefix}{file.name}"
                self.upload_image(str(file), object_name)
                cnt += 1
        logger.info(f"Uploaded {cnt} files from {folder_path} to MinIO bucket {self.bucket} with prefix '{prefix}'.")
