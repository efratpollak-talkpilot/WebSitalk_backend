import os
import sys
import ssl
import warnings

cert_path = r'C:\ProgramData\NetFree\CA\netfree-ca-bundle-curl.crt'
if os.path.exists(cert_path):
    os.environ['GRPC_DEFAULT_SSL_ROOTS_FILE_PATH'] = cert_path
os.environ["GOOGLE_API_USE_REST"] = "true"
os.environ['GRPC_PYTHON_DISABLE_ALPN'] = 'true'
os.environ['GRPC_SSL_CIPHER_SUITES'] = 'HIGH:!ECDHE-RSA-AES128-GCM-SHA256:!ECDHE-RSA-AES256-GCM-SHA384'
ssl._create_default_https_context = ssl._create_unverified_context
warnings.filterwarnings('ignore', message='Unverified HTTPS request')

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.embedding import search

SCORE_HIGH   = 0.05
SCORE_MEDIUM = 0.02

TEST_QUERIES = [
    "איך מגישים בקשה לרישיון עסק?",
    "פינוי אשפה וימי איסוף",
    "גני ילדים ורישום לגנים",
    "תשלום ארנונה אונליין",
    "בקשת היתר בנייה",
    "מרכזי ספורט ובריכות שחייה",
    "עזרה לאזרחים ותיקים",
    "תחבורה ציבורית ואוטובוסים",
]

RESULT_LIMIT = 3


def score_label(score: float) -> str:
    if score >= SCORE_HIGH:
        return "גבוה   ✅"
    if score >= SCORE_MEDIUM:
        return "בינוני ⚠️ "
    return "נמוך   ❌"


def run_tests():
    print("\n" + "=" * 70)
    print("   בדיקת רלוונטיות — Hybrid Search על Qdrant")
    print("=" * 70)

    summary = {"high": 0, "medium": 0, "low": 0, "total": 0}

    for query in TEST_QUERIES:
        print(f"\n🔍 שאילתה: {query}")
        print("-" * 70)

        try:
            hits = search(query, limit=RESULT_LIMIT)
        except Exception as e:
            print(f"   [שגיאה] {e}")
            continue

        if not hits:
            print("   אין תוצאות.")
            continue

        for i, hit in enumerate(hits, 1):
            score = hit.score
            label = score_label(score)
            text  = hit.payload.get("text", "")[:120].replace("\n", " ")
            url   = hit.payload.get("url", "אין URL")

            print(f"   [{i}] ציון: {score:.4f}  |  רלוונטיות: {label}")
            print(f"        טקסט: {text}...")
            print(f"        URL:  {url}")

            summary["total"] += 1
            if score >= SCORE_HIGH:
                summary["high"] += 1
            elif score >= SCORE_MEDIUM:
                summary["medium"] += 1
            else:
                summary["low"] += 1

    total = summary["total"]
    print("\n" + "=" * 70)
    print("   סיכום")
    print("=" * 70)
    if total:
        print(f"   סה\"כ תוצאות שנבדקו : {total}")
        print(f"   ✅ רלוונטיות גבוהה  : {summary['high']}  ({summary['high']/total*100:.0f}%)")
        print(f"   ⚠️  רלוונטיות בינונית: {summary['medium']}  ({summary['medium']/total*100:.0f}%)")
        print(f"   ❌ רלוונטיות נמוכה  : {summary['low']}  ({summary['low']/total*100:.0f}%)")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    run_tests()
