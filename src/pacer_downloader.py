import os
import shutil
import re
import logging
import requests
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from pdf_parser import PdfParser

logger = logging.getLogger("ecf_downloader")


class PacerDownloader:
    """Downloads PACER ECF documents and saves them as PDFs."""

    HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/pdf,*/*",
    }

    def __init__(self, output_folder: str, destination_folder: str):
        self.output_folder = output_folder
        self.destination_folder = destination_folder

    def build_filename(
        self, case_name: str = "", case_number: str = "", ssn: str = "", court_region: str =""
    ) -> str:
        """Build the output PDF filename from the case name, case number, SSN last four and court region.
        Replaces ':' with '_' in the case number to produce a safe filename
        (e.g. 8:26-bk-01330 → 8_26-bk-01330).
        Output: Bankruptcy_Petition_{safe_name}_{safe_case_number}_{ssn}_{court_region}.pdf
        """
        safe_case_number = case_number.replace(":", "_")

        if case_name:
            safe_name = re.sub(r"[^\w\s-]", "", case_name).strip()
            safe_name = re.sub(r"\s+", "_", safe_name)
            return f"Bankruptcy_Petition_{safe_name}_{safe_case_number}_{ssn}_{court_region}.pdf"

        return f"Bankruptcy_Petition_{safe_case_number}_{ssn}.pdf"

    def find_pdf_url_in_html(self, html: str, base_url: str) -> str | None:
        """Locate the actual PDF URL inside a PACER HTML viewer page."""
        soup = BeautifulSoup(html, "html.parser")

        # responsible on getting the PDF url and return it for PDF download once detected
        for tag in soup.find_all(["iframe", "embed", "object"]):
            src = tag.get("src") or tag.get("data", "")
            if src:
                return urljoin(base_url, src)

        for a in soup.find_all("a", href=True):
            href = a["href"]
            if "uscourts.gov" in href and "/doc1/" in href:
                return urljoin(base_url, href)
            if href.lower().endswith(".pdf"):
                return urljoin(base_url, href)

        return None

    def download_document(
        self, url: str, case_name: str = "", case_number: str = "", court_region: str =""
    ) -> bool:
        """
        Download a PACER ECF document and save it as a PDF.
        Handles PACER's HTML viewer page by extracting the embedded PDF URL first.
        """
        os.makedirs(self.output_folder, exist_ok=True)

        session = requests.Session()
        session.headers.update(self.HEADERS)

        logger.info(f"Fetching: {url}")
        try:
            resp = session.get(url, timeout=60, allow_redirects=True)
            resp.raise_for_status()
        except Exception as e:
            logger.error(f"Error fetching URL: {e}")
            return False

        content_type = resp.headers.get("Content-Type", "")

        if "pdf" in content_type.lower() or resp.content.startswith(b"%PDF"):
            pdf_bytes = resp.content
        else:
            logger.info("Got HTML viewer page, looking for embedded PDF...")
            pdf_url = self.find_pdf_url_in_html(resp.text, resp.url)
            if not pdf_url:
                logger.warning(
                    f"PDF not found for: {case_name} (Case No. {case_number})"
                )
                return False

            logger.info(f"Found PDF URL: {pdf_url}")
            try:
                pdf_resp = session.get(pdf_url, timeout=60, allow_redirects=True)
                pdf_resp.raise_for_status()
                pdf_bytes = pdf_resp.content
            except Exception as e:
                logger.error(f"Error downloading PDF: {e}")
                return False

        # Save to a temp path first so PdfParser can extract the SSN from the file
        temp_path = os.path.join(self.output_folder, "_temp_petition.pdf")
        with open(temp_path, "wb") as f:
            f.write(pdf_bytes)

        ssn = PdfParser().extract_ssn_last_four(temp_path)
        logger.info(f"  SSN extracted: {ssn}")

        filename = self.build_filename(case_name, case_number, ssn, court_region)
        output_path = os.path.join(self.output_folder, filename)
        os.rename(temp_path, output_path)

        size_kb = len(pdf_bytes) / 1024
        logger.info(f"Saved: {output_path}  ({size_kb:.1f} KB)")
        return True

    def move_all_files_simple(self, source_dir, destination_dir):
        # Create destination if it doesn't exist
        os.makedirs(destination_dir, exist_ok=True)

        # Get all items in source directory
        items = os.listdir(source_dir)

        moved_count = 0
        for item in items:
            source_path = os.path.join(source_dir, item)

            # Only move files, not directories
            if os.path.isfile(source_path):
                destination_path = os.path.join(destination_dir, item)
                shutil.move(source_path, destination_path)
                logger.info(f"  Moved: {item} to {destination_dir}")
                moved_count += 1

        if moved_count == 0:
            logger.warning(
                f"  No files existing in {source_dir} - nothing to move to {destination_dir}"
            )
        else:
            logger.info("=" * 50)
            logger.info(f"  Total files moved: {moved_count} to {destination_dir}")

        return moved_count
