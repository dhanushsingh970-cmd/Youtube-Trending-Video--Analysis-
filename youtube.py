import os
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"
VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"
DATA_FILE = Path(__file__).with_name("TamilNadu_YouTube_Data.csv")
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

    pd.DataFrame(videos, columns=DATA_COLUMNS).to_csv(DATA_FILE, index=False)
    return len(videos)


def refresh_dataset() -> int:
    if not API_KEY:
        raise RuntimeError(
            "Set YOUTUBE_API_KEY in the environment or in the .env file."
        )

    if not DATA_FILE.exists():
        return create_initial_dataset()

    df = pd.read_csv(DATA_FILE, dtype={"Video_ID": "string"})
    if "Video_ID" not in df.columns:
        raise ValueError(f"{DATA_FILE} must contain a Video_ID column.")
    if "Published_Date" not in df.columns:
        raise ValueError(f"{DATA_FILE} must contain a Published_Date column.")

    published_years = pd.to_datetime(
        df["Published_Date"], utc=True, errors="coerce"
    ).dt.year
    df = df.loc[published_years == TARGET_YEAR].copy()
    if df.empty:
        return create_initial_dataset()

    video_ids = list(
        dict.fromkeys(
            video_id.strip()
            for video_id in df["Video_ID"].dropna().astype(str)
            if video_id.strip()
        )
    )
    if not video_ids:
        raise ValueError(f"No video IDs were found in {DATA_FILE}.")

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

    for column in ("Views", "Likes", "Comments", "Collected_Date"):
        if column not in df.columns:
            df[column] = pd.NA

    collected_at = datetime.now(timezone.utc).isoformat()
    video_id_column = df["Video_ID"].astype("string").str.strip()
    for video_id, statistics in refreshed_videos.items():
        rows = video_id_column == video_id
        for column, value in statistics.items():
            df.loc[rows, column] = value
        df.loc[rows, "Collected_Date"] = collected_at

    df.to_csv(DATA_FILE, index=False)
    return len(refreshed_videos)


def main() -> None:
    print(f"Refreshing video statistics every {REFRESH_INTERVAL_SECONDS} seconds.")
    try:
        while True:
            cycle_started = time.monotonic()
            dataset_missing = not DATA_FILE.exists()
            refreshed_count = refresh_dataset()
            action = "created dataset with" if dataset_missing else "refreshed"
            print(
                f"{datetime.now(timezone.utc).isoformat()}: "
                f"{action} {refreshed_count} videos in {DATA_FILE}"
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
