"""Import the public GoEmotions Reddit corpus into HeatWatch's SQLite database."""
import argparse
import csv
import io
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable
from urllib.request import Request, urlopen

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

from app.db import SessionLocal, init_db
from app.models import SocialPost


DATASET_ID = "google-goemotions"
EXPECTED_ANNOTATIONS = 211_225
EXPECTED_RAW_COMMENTS = 58_011
EXPECTED_COMMENTS = 54_263
SOURCE_REPOSITORY_REVISION = "5b381db4139c3cbf25cc9a698c5fe9754215fae2"
CONSENSUS_SPLITS = (
    ("train", 43_410),
    ("dev", 5_426),
    ("test", 5_427),
)
CONSENSUS_URL = (
    "https://raw.githubusercontent.com/google-research/google-research/"
    f"{SOURCE_REPOSITORY_REVISION}/goemotions/data"
)
SOURCE_FILES = (
    "https://storage.googleapis.com/gresearch/goemotions/data/full_dataset/goemotions_1.csv",
    "https://storage.googleapis.com/gresearch/goemotions/data/full_dataset/goemotions_2.csv",
    "https://storage.googleapis.com/gresearch/goemotions/data/full_dataset/goemotions_3.csv",
)
EMOTION_NAMES = (
    "admiration", "amusement", "anger", "annoyance", "approval", "caring",
    "confusion", "curiosity", "desire", "disappointment", "disapproval",
    "disgust", "embarrassment", "excitement", "fear", "gratitude", "grief",
    "joy", "love", "nervousness", "optimism", "pride", "realization", "relief",
    "remorse", "sadness", "surprise", "neutral",
)
REQUIRED_FIELDS = {
    "text", "id", "subreddit", "created_utc", "example_very_unclear",
    *EMOTION_NAMES,
}
LEGACY_SYNTHETIC_PLATFORMS = (
    "Platform A", "Platform B", "Forum", "Video Comments",
)


def read_source_rows(url: str) -> Iterable[dict[str, str]]:
    request = Request(url, headers={"User-Agent": "HeatWatch research dataset importer"})
    with urlopen(request, timeout=60) as response:
        reader = csv.DictReader(io.TextIOWrapper(response, encoding="utf-8", newline=""))
        if reader.fieldnames and reader.fieldnames[0].startswith("\ufeff"):
            reader.fieldnames[0] = reader.fieldnames[0].lstrip("\ufeff")
        missing = REQUIRED_FIELDS.difference(reader.fieldnames or ())
        if missing:
            raise ValueError(f"Unexpected GoEmotions fields in {url}: missing {sorted(missing)}")
        yield from reader


def read_consensus_labels() -> dict[str, set[str]]:
    consensus: dict[str, set[str]] = {}
    for split, expected_count in CONSENSUS_SPLITS:
        url = f"{CONSENSUS_URL}/{split}.tsv"
        request = Request(url, headers={"User-Agent": "HeatWatch research dataset importer"})
        with urlopen(request, timeout=60) as response:
            lines = io.TextIOWrapper(response, encoding="utf-8")
            split_labels = {}
            for line_number, fields in enumerate(csv.reader(lines, delimiter="\t"), start=1):
                if len(fields) != 3 or not fields[2]:
                    raise ValueError(f"Invalid GoEmotions {split}.tsv row {line_number}")
                try:
                    labels = {
                        EMOTION_NAMES[int(index)]
                        for index in fields[1].split(",")
                        if index
                    }
                except (IndexError, ValueError) as exc:
                    raise ValueError(
                        f"Invalid emotion label in GoEmotions {split}.tsv row {line_number}"
                    ) from exc
                split_labels[fields[2]] = labels
        if len(split_labels) != expected_count:
            raise ValueError(
                f"GoEmotions {split} split count mismatch: "
                f"expected {expected_count}, received {len(split_labels)}"
            )
        if consensus.keys() & split_labels.keys():
            raise ValueError(f"GoEmotions comment IDs overlap the {split} split")
        consensus.update(split_labels)
        print(f"Verified official {split} split: {len(split_labels)} distinct comment IDs")
    if len(consensus) != EXPECTED_COMMENTS:
        raise ValueError(
            f"Consensus split total mismatch: expected {EXPECTED_COMMENTS}, "
            f"received {len(consensus)}"
        )
    return consensus


def aggregate_rows(
    rows: Iterable[dict[str, str]],
    include_ids: set[str] | None = None,
) -> tuple[list[dict], int]:
    comments: dict[str, dict] = {}
    annotation_rows = 0

    for row in rows:
        annotation_rows += 1
        source_id = (row.get("id") or "").strip()
        if include_ids is not None and source_id not in include_ids:
            continue
        text = row.get("text")
        if not source_id or text is None:
            raise ValueError("GoEmotions row is missing a source id or text")
        timestamp_value = row.get("created_utc")
        if not timestamp_value:
            raise ValueError(f"GoEmotions comment {source_id} has no source timestamp")
        timestamp = datetime.fromtimestamp(float(timestamp_value), timezone.utc).replace(tzinfo=None)
        comment = comments.get(source_id)
        if comment is None:
            comment = {
                "source_id": source_id,
                "text": text,
                "timestamp": timestamp,
                "subreddit": (row.get("subreddit") or "").strip() or None,
                "annotation_votes": Counter(),
                "annotation_count": 0,
                "unclear_annotation_count": 0,
            }
            comments[source_id] = comment
        elif comment["text"] != text or comment["timestamp"] != timestamp:
            raise ValueError(f"Inconsistent source fields for GoEmotions comment {source_id}")

        comment["annotation_count"] += 1
        if row.get("example_very_unclear", "0").strip() in {"1", "true", "True"}:
            comment["unclear_annotation_count"] += 1
        for emotion in EMOTION_NAMES:
            if row[emotion].strip() == "1":
                comment["annotation_votes"][emotion] += 1
            elif row[emotion].strip() != "0":
                raise ValueError(f"Invalid {emotion!r} annotation for comment {source_id}")

    output = []
    analyzer = SentimentIntensityAnalyzer()
    for comment in comments.values():
        votes = dict(comment["annotation_votes"])
        labels = [emotion for emotion in EMOTION_NAMES if votes.get(emotion, 0) >= 2]
        compound = analyzer.polarity_scores(comment["text"])["compound"]
        sentiment = "positive" if compound >= 0.05 else "negative" if compound <= -0.05 else "neutral"
        output.append({
            "timestamp": comment["timestamp"],
            "platform": "Reddit",
            "account_handle": None,
            "text": comment["text"],
            "region": None,
            "language": "en",
            "sentiment": sentiment,
            "emotion": None,
            "topic": None,
            "likes": None,
            "shares": None,
            "replies": None,
            "hashtags": None,
            "is_misinformation": None,
            "flagged_reason": None,
            "source_id": comment["source_id"],
            "source_dataset": DATASET_ID,
            "source_version": SOURCE_REPOSITORY_REVISION,
            "subreddit": comment["subreddit"],
            "source_labels": labels,
            "annotation_votes": votes,
            "annotation_count": comment["annotation_count"],
            "unclear_annotation_count": comment["unclear_annotation_count"],
            "sentiment_score": compound,
        })
    return output, annotation_rows


def import_dataset() -> tuple[int, int, int]:
    consensus_labels = read_consensus_labels()
    raw_source_ids: set[str] = set()

    def source_rows():
        for file_number, source_url in enumerate(SOURCE_FILES, start=1):
            rows_read = 0
            for row in read_source_rows(source_url):
                rows_read += 1
                raw_source_ids.add((row.get("id") or "").strip())
                yield row
            print(f"Read GoEmotions source file {file_number}: {rows_read} annotation rows")

    comments, annotation_rows = aggregate_rows(source_rows(), set(consensus_labels))

    if (
        annotation_rows != EXPECTED_ANNOTATIONS
        or len(raw_source_ids) != EXPECTED_RAW_COMMENTS
        or len(comments) != EXPECTED_COMMENTS
    ):
        raise ValueError(
            "GoEmotions source count mismatch: "
            f"expected {EXPECTED_ANNOTATIONS} annotation rows / "
            f"{EXPECTED_RAW_COMMENTS} raw IDs / {EXPECTED_COMMENTS} consensus comments, "
            f"received {annotation_rows} / {len(raw_source_ids)} / {len(comments)}"
        )
    for comment in comments:
        expected_labels = consensus_labels[comment["source_id"]]
        if set(comment["source_labels"]) != expected_labels:
            raise ValueError(
                f"Rater aggregation does not match published labels for "
                f"GoEmotions comment {comment['source_id']}"
            )
    included_annotation_rows = sum(post["annotation_count"] for post in comments)

    init_db()
    session = SessionLocal()
    try:
        session.query(SocialPost).filter(
            SocialPost.source_dataset == DATASET_ID
        ).delete(synchronize_session=False)
        removed_legacy = session.query(SocialPost).filter(
            SocialPost.source_dataset.is_(None),
            SocialPost.platform.in_(LEGACY_SYNTHETIC_PLATFORMS),
        ).delete(synchronize_session=False)
        session.bulk_insert_mappings(SocialPost, comments, render_nulls=True)
        session.commit()
        imported_count = session.query(SocialPost).filter(
            SocialPost.source_dataset == DATASET_ID
        ).count()
        unique_source_ids = session.query(SocialPost.source_id).filter(
            SocialPost.source_dataset == DATASET_ID
        ).distinct().count()
        print(
            f"Imported {imported_count} consensus GoEmotions comments with "
            f"{included_annotation_rows} retained source annotation rows "
            f"(source total: {annotation_rows} rows / {len(raw_source_ids)} raw IDs); "
            f"verified {unique_source_ids} unique source IDs; "
            f"{removed_legacy} legacy synthetic posts removed."
        )
        if imported_count != EXPECTED_COMMENTS or unique_source_ids != EXPECTED_COMMENTS:
            raise RuntimeError(
                f"Post-import verification failed: {imported_count} records, "
                f"{unique_source_ids} unique source ids"
            )
        return included_annotation_rows, imported_count, unique_source_ids
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    import_dataset()


if __name__ == "__main__":
    main()
