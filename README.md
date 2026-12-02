# YouTube Trending Video Analysis

A small Python data-collection project that gathers Tamil and Tamil Nadu-related YouTube videos and periodically refreshes their view, like, and comment counts using the YouTube Data API v3.

## What it does

- Searches YouTube for Tamil Nadu and Tamil trending-video keywords in India.
- Collects videos published during the target year configured in `youtube.py` (currently `2026`).
- Saves video details and statistics to `TamilNadu_YouTube_Data.csv`.
- Refreshes statistics for the saved videos every 60 seconds while the script is running.
- Creates the CSV from search results if it does not already exist.

The repository includes a CSV dataset collected previously, along with two project screenshots.

## Requirements

- Python 3
- A YouTube Data API v3 API key
- The Python packages `pandas` and `requests`

Install the packages:

```powershell
python -m pip install pandas requests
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
