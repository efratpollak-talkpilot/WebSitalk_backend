import os
import google.oauth2.service_account
import google.cloud.firestore
from google.cloud.firestore_v1.services.firestore.transports.rest import FirestoreRestTransport
from google.cloud.firestore_v1.services.firestore import FirestoreClient as GapicFirestoreClient
from google.cloud.firestore import transactional, SERVER_TIMESTAMP


class _RestFirestoreClient(google.cloud.firestore.Client):
    """
    Client שמאלץ שימוש ב-REST במקום gRPC.
    נדרש בסביבת נטפרי שחוסמת חיבורי gRPC (שגיאת ALPN).
    """
    @property
    def _firestore_api(self):
        if self._firestore_api_internal is None:
            transport = FirestoreRestTransport(
                host="firestore.googleapis.com",
                credentials=self._credentials,
            )
            self._firestore_api_internal = GapicFirestoreClient(transport=transport)
        return self._firestore_api_internal


_db = None

def _get_db():
    global _db
    if _db is None:
        cred_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "./google-service-account.json")
        project_id = os.getenv("GCP_PROJECT_ID", "talkpilotbucket")
        credentials = google.oauth2.service_account.Credentials.from_service_account_file(
            cred_path,
            scopes=[
                "https://www.googleapis.com/auth/datastore",
                "https://www.googleapis.com/auth/cloud-platform",
            ],
        )
        _db = _RestFirestoreClient(project=project_id, credentials=credentials)
    return _db


def start_ingest(client_id: str, sync_id: str):
    """
    Concurrency guard: אם כבר רץ ingest לאותו לקוח — זורק RuntimeError.
    אחרת מגדיר סטטוס Ingesting בצורה אטומית (transaction).
    """
    db = _get_db()
    doc_ref = db.collection("ingest_status").document(client_id)

    @transactional
    def _update(transaction, ref):
        snapshot = ref.get(transaction=transaction)
        if snapshot.exists and snapshot.to_dict().get("status") == "Ingesting":
            raise RuntimeError(
                f"[X] נדחה: ingest כבר רץ עבור לקוח '{client_id}'. אי אפשר להריץ שני ingest במקביל."
            )
        transaction.set(ref, {
            "status": "Ingesting",
            "sync_id": sync_id,
            "started_at": SERVER_TIMESTAMP,
            "last_ingest_at": None,
            "total_chunks": 0,
            "skipped_chunks": 0,
            "error_message": None,
        })

    _update(db.transaction(), doc_ref)
    print(f"[*] Firestore: סטטוס → Ingesting (לקוח: {client_id})")


def finish_ingest_success(client_id: str, total_chunks: int, skipped_chunks: int):
    db = _get_db()
    db.collection("ingest_status").document(client_id).update({
        "status": "Ready",
        "last_ingest_at": SERVER_TIMESTAMP,
        "total_chunks": total_chunks,
        "skipped_chunks": skipped_chunks,
        "error_message": None,
    })
    if skipped_chunks > 0:
        print(
            f"[!] Firestore: סטטוס → Ready | "
            f"{total_chunks} צ'אנקים הועלו, {skipped_chunks} דולגו (partial failure)"
        )
    else:
        print(f"[V] Firestore: סטטוס → Ready | {total_chunks} צ'אנקים הועלו בהצלחה")


def finish_ingest_failed(client_id: str, error_message: str):
    db = _get_db()
    db.collection("ingest_status").document(client_id).update({
        "status": "Failed",
        "last_ingest_at": SERVER_TIMESTAMP,
        "error_message": error_message,
    })
    print(f"[X] Firestore: סטטוס → Failed | סיבה: {error_message}")
    print(f"[*] כדי לנסות שוב — הרצי את main.py מחדש (הסטטוס Failed מאפשר retry)")

