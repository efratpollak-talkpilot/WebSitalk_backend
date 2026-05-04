import os
import uuid
import time

from dotenv import load_dotenv
import vertexai
from vertexai.language_models import TextEmbeddingInput, TextEmbeddingModel
from fastembed import SparseTextEmbedding
from qdrant_client import QdrantClient, models
from qdrant_client.http.models import Distance, VectorParams, SparseVectorParams, PointStruct

load_dotenv()
PROJECT_ID = os.getenv("GCP_PROJECT_ID")
QDRANT_URL = os.getenv("QDRANT_URL")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY")
COLLECTION_NAME = os.getenv("COLLECTION_NAME", "test_01")

if not PROJECT_ID or not QDRANT_URL:
    raise ValueError("[X] חסרים נתונים בקובץ ה-.env! ודאי ש-PROJECT_ID ו-QDRANT_URL מוגדרים.")

_dense_model = None
_sparse_model = None
_qdrant = None
_initialized = False


def _init_clients():
    global _dense_model, _sparse_model, _qdrant, _initialized
    if _initialized:
        return

    if not QDRANT_API_KEY:
        print("[*] עובד ללא API Key (מצב מקומי)")
    else:
        print("[*] עושה שימוש ב-API Key שסופק")

    print("[*] Initializing Vertex AI...")
    vertexai.init(
        project=PROJECT_ID,
        location="us-central1",
        api_transport="rest"
    )
    _dense_model = TextEmbeddingModel.from_pretrained("text-multilingual-embedding-002")

    print("[*] Loading FastEmbed Sparse Model (Local CPU)...")
    _sparse_model = SparseTextEmbedding(model_name="Qdrant/bm25")

    print("[*] Connecting to Qdrant Cloud...")
    _qdrant = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY, timeout=120)
    _initialized = True


def setup_qdrant_collection():
    """ מכין את מסד הנתונים בענן לקבלת וקטורים כפולים """
    _init_clients()

    if not _qdrant.collection_exists(COLLECTION_NAME):
        print(f"[*] Creating new Hybrid Collection '{COLLECTION_NAME}'...")
        _qdrant.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config={
                "dense": VectorParams(
                    size=768,
                    distance=Distance.COSINE
                )
            },
            sparse_vectors_config={
                "sparse": SparseVectorParams()
            }
        )

    for field in ("client_id", "sync_id"):
        _qdrant.create_payload_index(
            collection_name=COLLECTION_NAME,
            field_name=field,
            field_schema="keyword",
        )
    print(f"[*] Collection '{COLLECTION_NAME}' ready.")


def process_and_upload_batch(chunks: list, metadata_list: list) -> bool:
    """ מעבד מנה של טקסטים ומזריק אותם לענן. מחזיר True בהצלחה, False אם המנה נכשלה. """
    _init_clients()

    if not chunks:
        return True

    dense_vectors = []
    max_retries = 3
    for attempt in range(max_retries):
        try:
            inputs = [TextEmbeddingInput(chunk, "RETRIEVAL_DOCUMENT") for chunk in chunks]
            embeddings = _dense_model.get_embeddings(inputs)
            dense_vectors = [emb.values for emb in embeddings]
            break
        except Exception as e:
            print(f"[X] Vertex AI Error (ניסיון {attempt + 1} מתוך {max_retries}): {e}")
            if attempt < max_retries - 1:
                print("[*] ממתין 2 שניות ומנסה שוב...")
                time.sleep(2)
            else:
                print(f"[!] המנה נכשלה {max_retries} פעמים ברצף — מדלגים על {len(chunks)} צ'אנקים.")
                return False

    sparse_vectors = list(_sparse_model.embed(chunks))

    points = []
    for chunk, meta, dense, sparse in zip(chunks, metadata_list, dense_vectors, sparse_vectors):
        points.append(
            PointStruct(
                id=str(uuid.uuid4()),
                vector={
                    "dense": dense,
                    "sparse": {
                        "indices": sparse.indices.tolist(),
                        "values": sparse.values.tolist()
                    }
                },
                payload={"text": chunk, **meta}
            )
        )

    try:
        _qdrant.upsert(
            collection_name=COLLECTION_NAME,
            points=points
        )
    except Exception as e:
        print(f"[!] Qdrant upsert נכשל — מדלגים על המנה: {e}")
        return False
    return True


def delete_existing_customer_vectors(client_id: str, current_sync_id: str):
    """
    מוחק רק את הוקטורים הישנים של הלקוח (אלו שלא שייכים לסינכרון הנוכחי שהצליח).
    מבטיח אפס זמן השבתה (Zero Downtime).
    """
    _init_clients()

    print(f"[*] מנקה נתונים ישנים עבור לקוח: {client_id} (שומר רק את גרסה: {current_sync_id})...")

    try:
        _qdrant.delete(
            collection_name=COLLECTION_NAME,
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="client_id",
                            match=models.MatchValue(value=client_id),
                        )
                    ],
                    must_not=[
                        models.FieldCondition(
                            key="sync_id",
                            match=models.MatchValue(value=current_sync_id),
                        )
                    ]
                )
            ),
        )
        print(f"[V] ניקוי הסתיים. רק הנתונים מהסנכרון האחרון נשמרו.")
    except Exception as e:
        print(f"[X] שגיאה במחיקת נתונים ישנים: {e}")


def search(query: str, limit: int = 3) -> list:
    """מקבלת שאלה ומחזירה תוצאות חיפוש היברידי (RRF)."""
    _init_clients()

    inputs = [TextEmbeddingInput(query, "RETRIEVAL_QUERY")]
    dense_vec = _dense_model.get_embeddings(inputs)[0].values

    sparse_vec = list(_sparse_model.embed([query]))[0]

    results = _qdrant.query_points(
        collection_name=COLLECTION_NAME,
        prefetch=[
            models.Prefetch(query=dense_vec, using="dense", limit=limit),
            models.Prefetch(
                query=models.SparseVector(
                    indices=sparse_vec.indices.tolist(),
                    values=sparse_vec.values.tolist(),
                ),
                using="sparse",
                limit=limit,
            ),
        ],
        query=models.FusionQuery(fusion=models.Fusion.RRF),
        limit=limit,
    )
    return results.points
