import argparse
import csv
import os
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import requests

SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"
VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"
DATA_FILE = Path(__file__).with_name("TamilNadu_YouTube_Data.csv")
DATABASE_FILE = Path(__file__).with_name("youtube_data.db")
REFRESH_INTERVAL_SECONDS = 60
BATCH_SIZE = 50
TARGET_YEAR = 2026


def load_api_key() -> str:
    api_key = os.getenv("YOUTUBE_API_KEY", "").strip()
    if api_key:
        return api_key

    env_file = Path(__file__).with_name(".env")
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue

            name, separator, value = line.partition("=")
            if separator and name.strip() == "YOUTUBE_API_KEY":
                value = value.strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                    value = value[1:-1]
                if value:
                    return value

    return ""


API_KEY = load_api_key()
SEARCH_KEYWORDS = [
    "Tamil Nadu trending",
    "Tamil viral videos",
    "Chennai trending",
    "Madurai trending",
    "Tamil Nadu news",
    "Tamil Trending"
]
DATA_COLUMNS = [
    "Video_ID",
    "Title",
    "Channel",
    "Published_Date",
    "Views",
    "Likes",
    "Comments",
    "Collected_Date",
]


def connect_database() -> sqlite3.Connection:
    connection = sqlite3.connect(DATABASE_FILE)
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS videos (
            Video_ID TEXT PRIMARY KEY,
            Title TEXT NOT NULL,
            Channel TEXT NOT NULL,
            Published_Date TEXT NOT NULL,
            Views INTEGER NOT NULL,
            Likes INTEGER NOT NULL,
            Comments INTEGER NOT NULL,
            Collected_Date TEXT NOT NULL
        )
        """
    )
    connection.commit()
    return connection


def read_csv_records() -> list[dict[str, object]]:
    with DATA_FILE.open("r", encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        missing_columns = set(DATA_COLUMNS) - set(reader.fieldnames or [])
        if missing_columns:
            missing = ", ".join(sorted(missing_columns))
            raise ValueError(f"{DATA_FILE} is missing required columns: {missing}")

        records = []
        for row in reader:
            records.append(
                {
                    "Video_ID": (row["Video_ID"] or "").strip(),
                    "Title": row["Title"] or "",
                    "Channel": row["Channel"] or "",
                    "Published_Date": row["Published_Date"] or "",
                    "Views": int(row["Views"] or 0),
                    "Likes": int(row["Likes"] or 0),
                    "Comments": int(row["Comments"] or 0),
                    "Collected_Date": row["Collected_Date"] or "",
                }
            )
    return [record for record in records if record["Video_ID"]]


def insert_records(
    connection: sqlite3.Connection, records: list[dict[str, object]]
) -> None:
    placeholders = ", ".join("?" for _ in DATA_COLUMNS)
    columns = ", ".join(DATA_COLUMNS)
    connection.executemany(
        f"INSERT OR REPLACE INTO videos ({columns}) VALUES ({placeholders})",
        [tuple(record[column] for column in DATA_COLUMNS) for record in records],
    )
    connection.commit()


def initialize_database() -> None:
    with closing(connect_database()) as connection:
        row_count = connection.execute("SELECT COUNT(*) FROM videos").fetchone()[0]
        if row_count == 0 and DATA_FILE.is_file():
            insert_records(connection, read_csv_records())


def export_database_to_csv() -> int:
    initialize_database()
    with closing(connect_database()) as connection:
        rows = connection.execute(
            f"SELECT {', '.join(DATA_COLUMNS)} FROM videos ORDER BY rowid"
        ).fetchall()

    with DATA_FILE.open("w", encoding="utf-8", newline="") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(DATA_COLUMNS)
        writer.writerows(rows)
    return len(rows)


def is_target_year(published_at: str) -> bool:
    try:
        published = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
    except ValueError:
        return False
    return published.year == TARGET_YEAR


def create_initial_dataset() -> int:
    video_ids = set()
    published_before = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    for keyword in SEARCH_KEYWORDS:
        response = requests.get(
            SEARCH_URL,
            params={
                "part": "snippet",
                "q": keyword,
                "type": "video",
                "regionCode": "IN",
                "relevanceLanguage": "ta",
                "maxResults": BATCH_SIZE,
                "publishedAfter": f"{TARGET_YEAR}-01-01T00:00:00Z",
                "publishedBefore": published_before,
                "key": API_KEY,
            },
            timeout=30,
        )
        response.raise_for_status()
        for item in response.json().get("items", []):
            video_id = item.get("id", {}).get("videoId")
            if video_id:
                video_ids.add(video_id)

    collected_at = datetime.now(timezone.utc).isoformat()
    videos = []
    video_ids = list(video_ids)
    for start in range(0, len(video_ids), BATCH_SIZE):
        response = requests.get(
            VIDEOS_URL,
            params={
                "part": "snippet,statistics",
                "id": ",".join(video_ids[start : start + BATCH_SIZE]),
                "key": API_KEY,
            },
            timeout=30,
        )
        response.raise_for_status()
        for item in response.json().get("items", []):
            snippet = item.get("snippet", {})
            statistics = item.get("statistics", {})
            published_at = snippet.get("publishedAt", "")
            if not is_target_year(published_at):
                continue
            videos.append(
                {
                    "Video_ID": item["id"],
                    "Title": snippet.get("title", ""),
                    "Channel": snippet.get("channelTitle", ""),
                    "Published_Date": published_at,
                    "Views": int(statistics.get("viewCount", 0)),
                    "Likes": int(statistics.get("likeCount", 0)),
                    "Comments": int(statistics.get("commentCount", 0)),
                    "Collected_Date": collected_at,
                }
            )

    if not videos:
        raise RuntimeError(
            "YouTube search returned no videos; the dataset CSV was not created."
        )

    with closing(connect_database()) as connection:
        insert_records(connection, videos)
    export_database_to_csv()
    return len(videos)


def refresh_dataset() -> int:
    initialize_database()
    if not API_KEY:
        raise RuntimeError(
            "Set YOUTUBE_API_KEY in the environment or in the .env file."
        )

    with closing(connect_database()) as connection:
        rows = connection.execute(
            f"SELECT {', '.join(DATA_COLUMNS)} FROM videos ORDER BY rowid"
        ).fetchall()

    if not rows:
        return create_initial_dataset()

    records = [dict(zip(DATA_COLUMNS, row)) for row in rows]
    records = [
        record for record in records if is_target_year(record["Published_Date"])
    ]
    if not records:
        return create_initial_dataset()

    video_ids = list(
        dict.fromkeys(
            record["Video_ID"].strip()
            for record in records
            if record["Video_ID"].strip()
        )
    )
    if not video_ids:
        raise ValueError(f"No video IDs were found in {DATABASE_FILE}.")

    refreshed_videos = {}
    for start in range(0, len(video_ids), BATCH_SIZE):
        params = {
            "part": "statistics",
            "id": ",".join(video_ids[start : start + BATCH_SIZE]),
            "key": API_KEY,
        }
        response = requests.get(VIDEOS_URL, params=params, timeout=30)
        response.raise_for_status()

        for item in response.json().get("items", []):
            statistics = item.get("statistics", {})
            refreshed_videos[item["id"]] = {
                column: int(statistics[field])
                for column, field in (
                    ("Views", "viewCount"),
                    ("Likes", "likeCount"),
                    ("Comments", "commentCount"),
                )
                if field in statistics
            }

    collected_at = datetime.now(timezone.utc).isoformat()
    with closing(connect_database()) as connection:
        with connection:
            for video_id, statistics in refreshed_videos.items():
                assignments = [f"{column} = ?" for column in statistics]
                values = list(statistics.values())
                assignments.append("Collected_Date = ?")
                values.extend((collected_at, video_id))
                connection.execute(
                    f"UPDATE videos SET {', '.join(assignments)} WHERE Video_ID = ?",
                    values,
                )

    export_database_to_csv()
    return len(refreshed_videos)


def main() -> None:
    parser = argparse.ArgumentParser(description="Collect and store YouTube data.")
    parser.add_argument(
        "--export",
        action="store_true",
        help="Export the SQLite database to the CSV file and exit.",
    )
    args = parser.parse_args()
    if args.export:
        exported_count = export_database_to_csv()
        print(f"Exported {exported_count} videos from {DATABASE_FILE} to {DATA_FILE}.")
        return

    print(f"Refreshing video statistics every {REFRESH_INTERVAL_SECONDS} seconds.")
    try:
        while True:
            cycle_started = time.monotonic()
            initialize_database()
            with closing(connect_database()) as connection:
                dataset_missing = (
                    connection.execute("SELECT COUNT(*) FROM videos").fetchone()[0]
                    == 0
                )
            refreshed_count = refresh_dataset()
            action = "created dataset with" if dataset_missing else "refreshed"
            print(
                f"{datetime.now(timezone.utc).isoformat()}: "
                f"{action} {refreshed_count} videos in {DATABASE_FILE} "
                f"and exported to {DATA_FILE}"
            )
            time.sleep(
                max(
                    0,
                    REFRESH_INTERVAL_SECONDS - (time.monotonic() - cycle_started),
                )
            )
    except KeyboardInterrupt:
        print("Dataset refresh stopped.")


if __name__ == "__main__":
    main()
