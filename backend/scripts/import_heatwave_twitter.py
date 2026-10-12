"""Import local heatwave-keyword Twitter workbooks into SQLite."""
import argparse
import hashlib
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

import pandas as pd
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

BACKEND_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_ROOT.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.db import SessionLocal, init_db
from app.models import SocialPost


DATASET_ID = "heatwave-twitter-search"
DATASET_VERSION = "local-List-workbooks"
EXPECTED_COLUMNS = ["Unnamed: 0", 0, 1]
SEARCH_DIRECTORIES = {"heat wave india", "heatwave india"}
URL_PATTERN = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)


def _canonical_text(value: str) -> str:
    return " ".join(unicodedata.normalize("NFC", value).split())


def _record_key(timestamp, text: str) -> str:
    key_material = f"{timestamp.isoformat()}\0{text.casefold()}"
    return hashlib.sha256(key_material.encode("utf-8")).hexdigest()


def load_tweets(data_root: Path) -> tuple[list[dict], dict[str, int]]:
    list_root = data_root / "List"
    files = sorted(list_root.rglob("*.xlsx"))
    if not files:
        raise FileNotFoundError(f"No Excel workbooks found under {list_root}")

    records: dict[str, dict] = {}
    stats = Counter(files=len(files), source_rows=0, missing_text=0, invalid_timestamp=0, duplicates=0)

    for path in files:
        relative_path = path.relative_to(data_root).as_posix()
        if path.parent.name not in SEARCH_DIRECTORIES:
            raise ValueError(f"Unexpected Twitter search folder: {relative_path}")
        frame = pd.read_excel(path)
        if list(frame.columns) != EXPECTED_COLUMNS:
            raise ValueError(
                f"Unexpected columns in {relative_path}: {list(frame.columns)!r}"
            )
        stats["source_rows"] += len(frame)
        timestamps = pd.to_datetime(frame.iloc[:, 1], errors="coerce")
        for raw_timestamp, raw_text in zip(timestamps, frame.iloc[:, 2]):
            if pd.isna(raw_timestamp):
                stats["invalid_timestamp"] += 1
                continue
            if pd.isna(raw_text) or not isinstance(raw_text, str) or not raw_text.strip():
                stats["missing_text"] += 1
                continue

            timestamp = raw_timestamp.to_pydatetime()
            text = _canonical_text(raw_text)
            key = _record_key(timestamp, text)
            existing = records.get(key)
            if existing:
                existing["source_files"].add(relative_path)
                stats["duplicates"] += 1
                continue
            records[key] = {
                "timestamp": timestamp,
                "text": text,
                "source_id": f"sha256:{key}",
                "source_files": {relative_path},
            }

    analyzer = SentimentIntensityAnalyzer()
    output = []
    for record in records.values():
        score = analyzer.polarity_scores(record["text"])["compound"]
        sentiment = "positive" if score >= 0.05 else "negative" if score <= -0.05 else "neutral"
        output.append({
            "timestamp": record["timestamp"],
            "platform": "Twitter",
            "account_handle": None,
            "text": record["text"],
            "region": None,
            "language": None,
            "sentiment": sentiment,
            "emotion": None,
            "topic": None,
            "likes": None,
            "shares": None,
            "replies": None,
            "hashtags": None,
            "is_misinformation": None,
            "flagged_reason": None,
            "source_id": record["source_id"],
            "source_dataset": DATASET_ID,
            "source_version": DATASET_VERSION,
            "source_files": sorted(record["source_files"]),
            "subreddit": None,
            "source_labels": None,
            "annotation_votes": None,
            "annotation_count": None,
            "unclear_annotation_count": None,
            "sentiment_score": score,
        })
    stats["imported"] = len(output)
    return output, dict(stats)


def import_dataset(data_root: Path) -> dict[str, int]:
    posts, stats = load_tweets(data_root)
    init_db()
    session = SessionLocal()
    try:
        stats["replaced_previous_import"] = session.query(SocialPost).filter(
            SocialPost.source_dataset == DATASET_ID
        ).delete(synchronize_session=False)
        session.bulk_insert_mappings(SocialPost, posts, render_nulls=True)
        session.commit()

        imported = session.query(SocialPost).filter(
            SocialPost.source_dataset == DATASET_ID
        ).count()
        unique_ids = session.query(SocialPost.source_id).filter(
            SocialPost.source_dataset == DATASET_ID
        ).distinct().count()
        if imported != len(posts) or unique_ids != len(posts):
            raise RuntimeError(
                f"Import verification failed: expected {len(posts)} rows and unique keys, "
                f"found {imported} rows and {unique_ids} unique keys"
            )
        stats["verified_unique_records"] = unique_ids
        return stats
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=PROJECT_ROOT / "data" / "social" / "Twitter",
        help="Directory containing the List and Count folders",
    )
    args = parser.parse_args()
    stats = import_dataset(args.data_dir)
    print(
        "Import complete: "
        f"{stats['files']} List workbooks, {stats['source_rows']} source rows, "
        f"{stats['missing_text']} missing-text rows skipped, "
        f"{stats['invalid_timestamp']} invalid-timestamp rows skipped, "
        f"{stats['duplicates']} duplicate rows removed; "
        f"{stats['imported']} records imported and verified "
        f"({stats['replaced_previous_import']} previous import rows replaced)."
    )


if __name__ == "__main__":
    main()
