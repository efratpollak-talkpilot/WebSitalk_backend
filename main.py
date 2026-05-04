import os
import ssl
import warnings
import time

cert_path = r'C:\ProgramData\NetFree\CA\netfree-ca-bundle-curl.crt'

if os.path.exists(cert_path):
    os.environ['GRPC_DEFAULT_SSL_ROOTS_FILE_PATH'] = cert_path
    print(f"[*] תעודת נטפרי זוהתה בנתיב: {cert_path}")
else:
    print(f"[!] שגיאה: התעודה לא נמצאה! בדקי את הנתיב ב-ProgramData")

os.environ["GOOGLE_API_USE_REST"] = "true"
os.environ['GRPC_PYTHON_DISABLE_ALPN'] = 'true'
os.environ['GRPC_SSL_CIPHER_SUITES'] = 'HIGH:!ECDHE-RSA-AES128-GCM-SHA256:!ECDHE-RSA-AES256-GCM-SHA384'

ssl._create_default_https_context = ssl._create_unverified_context
warnings.filterwarnings('ignore', message='Unverified HTTPS request')

from src.ingestion import stream_local_jsonl
from src.chunking import get_chunks
from src.embedding import setup_qdrant_collection, process_and_upload_batch, delete_existing_customer_vectors
from src.status import start_ingest, finish_ingest_success, finish_ingest_failed

FILE_NAME = "data/clalit_1.jsonl"
CLIENT_ID = "clalit_test1"
BATCH_SIZE = 25


def main():
    print("[*] מתחילים תהליך אינדוקס מלא על כל הקובץ (Hybrid Search)...\n")

    sync_id = f"sync_{int(time.time())}"

    try:
        start_ingest(CLIENT_ID, sync_id)
    except RuntimeError as e:
        print(str(e))
        return

    try:
        setup_qdrant_collection()

        total_chunks_uploaded = 0
        total_chunks_skipped = 0
        batch_chunks = []
        batch_metadata = []

        for content, metadata in stream_local_jsonl(FILE_NAME, CLIENT_ID, sync_id):
            chunks = get_chunks(content, metadata)

            for chunk_data in chunks:
                chunk_text = chunk_data["text"].strip()
                if not chunk_text:
                    continue

                batch_chunks.append(chunk_text)
                batch_metadata.append(chunk_data["metadata"])

                if len(batch_chunks) >= BATCH_SIZE:
                    success = process_and_upload_batch(batch_chunks, batch_metadata)
                    if success:
                        total_chunks_uploaded += len(batch_chunks)
                        print(f"[V] הוזרקו {total_chunks_uploaded} מקטעים ל-Qdrant...")
                    else:
                        total_chunks_skipped += len(batch_chunks)
                        print(f"[!] מנה של {len(batch_chunks)} צ'אנקים דולגה (skipped: {total_chunks_skipped} סה\"כ)")
                    batch_chunks = []
                    batch_metadata = []

        if batch_chunks:
            success = process_and_upload_batch(batch_chunks, batch_metadata)
            if success:
                total_chunks_uploaded += len(batch_chunks)
            else:
                total_chunks_skipped += len(batch_chunks)

        if total_chunks_uploaded > 0:
            print(f"[*] אינדוקס הסתיים בהצלחה. מתחיל ניקוי גרסאות ישנות...")
            delete_existing_customer_vectors(CLIENT_ID, sync_id)

    except Exception as e:
        try:
            finish_ingest_failed(CLIENT_ID, str(e))
        except Exception:
            pass
        raise

    if total_chunks_uploaded == 0:
        finish_ingest_failed(
            CLIENT_ID,
            f"כל {total_chunks_skipped} הצ'אנקים נכשלו. בדקי את חיבור Vertex AI ונסי שוב."
        )
    else:
        finish_ingest_success(CLIENT_ID, total_chunks_uploaded, total_chunks_skipped)


if __name__ == "__main__":
    main()
