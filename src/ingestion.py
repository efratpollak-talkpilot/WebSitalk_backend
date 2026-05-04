import json
import os

def stream_local_jsonl(file_path: str, default_client_id: str, sync_id: str):
    """
    קורא קובץ JSONL בצורה זורמת (Streaming),
    מחלץ את התוכן המרכזי (משדה context) ואת המטא-דאטה המורחב,
    ומשחרר אותם בזה אחר זה כדי למנוע קריסת זיכרון בעומסים כבדים.
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"[X] Error: Could not find the file at {file_path}")

    print(f"[*] Starting ingestion | Sync Version: {sync_id}")

    with open(file_path, 'r', encoding='utf-8') as file:
        for line_number, line in enumerate(file, start=1):
            line = line.strip()
            if not line:
                continue

            try:
                record = json.loads(line)

                if record.get("source_type") == "site_chrome":
                    continue

                content = record.get("context", "")

                if not content or not content.strip():
                    continue

                if "#" in content:
                    content = content[content.index("#"):]

                client_id = str(record.get("client_id", default_client_id))

                metadata = {
                    "client_id": client_id,
                    "sync_id": sync_id,
                    "url": record.get("url", ""),
                    "url_canonical": record.get("url_canonical", ""),
                    "source_type": record.get("source_type", "html"),
                    "source_url": record.get("source_url", ""),
                    "page_title": record.get("title", ""),
                    "h1": record.get("h1", ""),
                    "description": record.get("description", ""),
                    "breadcrumbs": record.get("breadcrumbs", ""),
                    "language": record.get("language", "he")
                }

                yield content, metadata

            except json.JSONDecodeError:
                print(f"[!] Warning: Corrupted JSON at line {line_number}. Skipping.")
                continue
