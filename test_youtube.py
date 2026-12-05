import csv
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import youtube


class DatabaseExportTests(unittest.TestCase):
    def test_imports_existing_csv_and_exports_database_updates(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            data_file = Path(temp_dir) / "videos.csv"
            database_file = Path(temp_dir) / "videos.db"
            original_record = {
                "Video_ID": "video-1",
                "Title": "தமிழ் video",
                "Channel": "Channel",
                "Published_Date": "2026-01-01T00:00:00Z",
                "Views": "100",
                "Likes": "10",
                "Comments": "2",
                "Collected_Date": "2026-01-02T00:00:00+00:00",
            }
            with data_file.open("w", encoding="utf-8", newline="") as csv_file:
                writer = csv.DictWriter(csv_file, fieldnames=youtube.DATA_COLUMNS)
                writer.writeheader()
                writer.writerow(original_record)

            with (
                patch.object(youtube, "DATA_FILE", data_file),
                patch.object(youtube, "DATABASE_FILE", database_file),
            ):
                youtube.initialize_database()
                with closing(youtube.connect_database()) as connection:
                    connection.execute(
                        "UPDATE videos SET Views = ? WHERE Video_ID = ?",
                        (200, "video-1"),
                    )
                    connection.commit()

                self.assertEqual(youtube.export_database_to_csv(), 1)

            with data_file.open(encoding="utf-8", newline="") as csv_file:
                exported = next(csv.DictReader(csv_file))
            self.assertEqual(exported["Title"], original_record["Title"])
            self.assertEqual(exported["Views"], "200")


if __name__ == "__main__":
    unittest.main()
