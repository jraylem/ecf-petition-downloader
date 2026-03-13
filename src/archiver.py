import os
import re
import shutil
import time
import logging

logger = logging.getLogger("ecf_downloader")

class Archiver:
    """Moves eligible petition PDFs from source_folder to target_folder
    once their modification time exceeds the configured lookback period."""

    # File patterns eligible for archiving.
    # Add new patterns to this list as the filename format evolves.
    ARCHIVE_PATTERNS = [
        re.compile(
            r"^Bankruptcy_Petition_[\w]+"   # case name (underscored)
            r"_[\w\-]+"                      # case number (e.g. 8_26-bk-01330)
            r"_SS_[\w]+"                     # SSN segment (e.g. SS_1879, SS_NONE, SS_SCANNED)
            r"_[A-Z]+"                       # court region (e.g. FLMB, FLNB)
            r"\.pdf$",
            re.IGNORECASE,
        )
    ]

    UNIT_TO_SECONDS = {
        "minutes": 60,
        "hours": 3600,
        "days": 86400,
    }

    def __init__(
        self,
        source_folder: str,
        target_folder: str,
        lookback_value: int = 2,
        lookback_unit: str = "days",
    ):
        self.source_folder = source_folder
        self.target_folder = target_folder
        self.lookback_value = lookback_value
        self.lookback_unit = lookback_unit

    def is_eligible_filename(self, filename: str) -> bool:
        """Return True if the filename matches any pattern in ARCHIVE_PATTERNS."""
        return any(pattern.match(filename) for pattern in self.ARCHIVE_PATTERNS)

    def is_past_lookback(self, file_path: str) -> bool:
        """Return True if the file's last modification time is older than the lookback period."""
        seconds = self.UNIT_TO_SECONDS.get(self.lookback_unit, 86400) * self.lookback_value
        cutoff = time.time() - seconds
        return os.path.getmtime(file_path) <= cutoff

    def archive_files(self) -> int:
        """
        Move eligible PDF files from source_folder to target_folder
        if their modification time is older than the lookback period.

        Returns the number of files archived.
        """
        if not os.path.exists(self.source_folder):
            logger.warning(f"Source folder not found: {self.source_folder}")
            return 0

        os.makedirs(self.target_folder, exist_ok=True)

        archived_count = 0
        skipped_count = 0

        for filename in os.listdir(self.source_folder):
            if not self.is_eligible_filename(filename):
                continue

            file_path = os.path.join(self.source_folder, filename)

            if not os.path.isfile(file_path):
                continue

            if self.is_past_lookback(file_path):
                destination_path = os.path.join(self.target_folder, filename)
                shutil.move(file_path, destination_path)
                logger.info(f"  Archived: {filename} → {self.target_folder}")
                archived_count += 1
            else:
                skipped_count += 1

        logger.info("=" * 50)
        logger.info(f"  Archived : {archived_count} file(s)")
        logger.info(f"  Skipped  : {skipped_count} file(s) (within lookback window)")
        logger.info("=" * 50)

        return archived_count
