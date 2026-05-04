import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.ingestion import stream_local_jsonl

FILE_NAME = "data/www_ashdod_muni_il_result_part_001_hodaya.jsonl"
PREVIEW_LIMIT = 10


def run():
    print("\n" + "=" * 70)
    print("   בדיקת ingestion — חיתוך ניווט ודילוג site_chrome")
    print("=" * 70)

    skipped_chrome = 0
    nav_trimmed = 0
    shown = 0

    for content, metadata in stream_local_jsonl(FILE_NAME, "test", "test_sync"):
        if shown >= PREVIEW_LIMIT:
            break

        print(f"\n[{shown + 1}] {metadata.get('page_title', '(אין כותרת)')}")
        print(f"     source_type : {metadata.get('source_type')}")
        print(f"     breadcrumbs : {metadata.get('breadcrumbs', '')[:80]}")
        print(f"     תחילת content: {content[:120].replace(chr(10), ' ')}")
        shown += 1

    print("\n" + "=" * 70)
    print("   אם כל ה-content מתחיל ב-# — החיתוך עובד")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    run()
