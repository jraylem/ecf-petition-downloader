import os
import re
import logging
import yaml

from gmail_client import GmailClient
from email_parser import EmailParser
from pacer_downloader import PacerDownloader
from archiver import Archiver

CONFIG_FILE = "config/config.yaml"
LOGS_DIR = "logs"


def setup_logging() -> logging.Logger:
    """Configure logging to write to both console and a daily log file in logs/."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    log_filename = os.path.join(LOGS_DIR, "ecf_file_downloader.log")

    logger = logging.getLogger("ecf_downloader")
    logger.setLevel(logging.DEBUG)

    formatter = logging.Formatter(
        fmt="%(asctime)s  %(levelname)-8s  %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # File handler — full detail, appends to today's log file
    file_handler = logging.FileHandler(log_filename, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)

    # Console handler — same detail shown in the terminal
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    return logger


def load_config(path: str = CONFIG_FILE) -> dict:
    """Load configuration from the YAML file."""
    with open(path, "r") as f:
        return yaml.safe_load(f)


def process_emails(
    service,
    query: str,
    max_results: int,
    gmail: GmailClient,
    parser: EmailParser,
    downloader: PacerDownloader,
    sender_region: dict,
):
    """Fetch matching Gmail messages, extract ECF document links, and download each PDF."""
    logger = logging.getLogger("ecf_downloader")

    logger.info(f"Query: {query}")
    logger.info(f"Fetching up to {max_results} emails...")

    messages = gmail.fetch_emails(service, query, max_results)

    if not messages:
        logger.info("No matching emails found.")
        return

    logger.info(f"Found {len(messages)} email(s). Processing...")

    total_links = 0
    total_saved = 0

    for idx, message in enumerate(messages, 1):
        try:
            msg = gmail.get_message(service, message["id"])
            headers = msg["payload"]["headers"]
            subject = next(
                (h["value"] for h in headers if h["name"] == "Subject"), "No Subject"
            )
            sender = next((h["value"] for h in headers if h["name"] == "From"), "")
            match = re.search(r"[\w.+-]+@[\w.-]+\.\w+", sender)
            sender_email = match.group(0) if match else sender

            logger.info(f"[{idx}/{len(messages)}] {subject}")
            logger.info(f"  From: {sender_email}")

            body = gmail.get_email_body(msg["payload"])
            links = parser.extract_ecf_links(body)
            case_name = parser.extract_case_name(body)
            case_number = parser.extract_case_number(body)
            court_region = sender_region[sender_email]

            if case_name:
                logger.info(f"  Case Name: {case_name}")
            if case_number:
                logger.info(f"  Case Number: {case_number}")

            if links:
                logger.info(f"  Found {len(links)} document link(s)")
                total_links += len(links)
                for link in links:
                    if downloader.download_document(
                        link, case_name, case_number, court_region
                    ):
                        total_saved += 1
            else:
                logger.warning("  No document links found")

        except Exception as e:
            logger.error(f"  Error processing message: {e}")

    logger.info("=" * 50)
    logger.info("Summary:")
    logger.info(f"  Document links found : {total_links}")
    logger.info(f"  Successfully saved   : {total_saved}")
    logger.info("=" * 50)


def main():
    logger = setup_logging()
    logger.info("Voluntary Petition PDF Downloader from e-mails in Gmail")
    logger.info("=" * 50)

    config = load_config()
    max_results = config["gmail"]["max_results"]
    lookback = config["gmail"].get("lookback", {})
    lookback_value = lookback.get("value", 30)
    lookback_unit = lookback.get("unit", "minutes")
    senders = [s["email"] for s in config["gmail"]["senders"]]
    sender_region = {s["email"]: s["court"] for s in config["gmail"]["senders"]}
    subject = config["gmail"].get("subject", "")
    output_folder = config["output"]["initial_folder"]
    destination_folder = config["output"]["destination_folder"]

    gmail = GmailClient()
    parser = EmailParser()
    downloader = PacerDownloader(output_folder, destination_folder)

    query = gmail.build_query(senders, subject, lookback_value, lookback_unit)

    try:
        service = gmail.authenticate()
        logger.info("Authenticated with Gmail.")
    except Exception as e:
        logger.error(f"Authentication failed: {e}")
        return

    # process all emails and download the pdf if existing
    process_emails(
        service, query, max_results, gmail, parser, downloader, sender_region
    )

    # move all files from the source directory - downloaded_pdf to the destination directory
    downloader.move_all_files_simple(output_folder, destination_folder)

    # archive files from destination folder based on archive config lookback
    archive_config = config.get("archive", {})
    archive_lookback = archive_config.get("lookback", {})
    Archiver(
        source_folder=archive_config.get("source_folder", ""),
        target_folder=archive_config.get("target_folder", ""),
        lookback_value=archive_lookback.get("value", 2),
        lookback_unit=archive_lookback.get("unit", "days"),
    ).archive_files()


if __name__ == "__main__":
    main()
