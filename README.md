# YouTube Trending Video Analysis

A small Python data-collection project that gathers Tamil and Tamil Nadu-related YouTube videos, stores them in SQLite, and periodically exports the latest data to CSV.

## What it does

- Searches YouTube for Tamil Nadu and Tamil trending-video keywords in India.
- Collects videos published during the target year configured in `youtube.py` (currently `2026`).
- Stores video details and statistics in `youtube_data.db`.
- Exports the latest video details and statistics to `TamilNadu_YouTube_Data.csv`.
- Refreshes statistics for the saved videos every 60 seconds while the script is running.
- Imports the existing CSV into SQLite the first time it runs, if the database is empty.

The repository includes a CSV dataset collected previously, along with two project screenshots.

## Requirements

- Python 3
- A YouTube Data API v3 API key
- The Python package `requests` (SQLite support is included with Python)

Install the packages:

```powershell
python -m pip install requests
```

## Configure the API key

Create an API key in the Google Cloud Console with the YouTube Data API v3 enabled. Set it in your PowerShell session:

```powershell
$env:YOUTUBE_API_KEY = "your_api_key_here"
```

Alternatively, create a `.env` file next to `youtube.py` with:

```text
YOUTUBE_API_KEY=your_api_key_here
```

The `.env` file is excluded from Git. Do not commit or share your API key.

## Run

From the project directory:

```powershell
python youtube.py
```

The script continues refreshing until stopped with `Ctrl+C`. It prints a timestamp and the number of videos processed after each refresh.

The SQLite database is the main data store. Each video is identified by its `Video_ID`, so a new refresh updates its saved statistics instead of creating duplicate rows. The CSV is regenerated from the database after each refresh. To export the database to CSV without calling the YouTube API, run:

```powershell
python youtube.py --export
```

## Dataset

`TamilNadu_YouTube_Data.csv` contains these columns:

| Column | Description |
| --- | --- |
| `Video_ID` | YouTube video ID |
| `Title` | Video title |
| `Channel` | Channel name |
| `Published_Date` | Video publication time in UTC |
| `Views` | View count |
| `Likes` | Like count |
| `Comments` | Comment count |
| `Collected_Date` | Time the statistics were last collected, in UTC |

YouTube API quota limits apply. Statistics can change between refreshes, and a video may not appear in search results for every configured keyword.
