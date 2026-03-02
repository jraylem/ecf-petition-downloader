import re
import logging
import pdfplumber

logger = logging.getLogger("ecf_downloader")

# placed to supress noise for "Could not get FontBBox from font descriptor because None cannot be parsed as 4 floats"
logging.getLogger("pdfminer").setLevel(logging.ERROR)


class PdfParser:
    """
    Extracts structured data from a bankruptcy petition PDF (Form B101).

    Used by PacerDownloader after a PDF is saved to disk to extract the SSN
    last four digits before the final filename is built.

    Return value convention for extract_ssn_last_four():
        SS_{digits}   — SSN last four successfully extracted (e.g. SS_1879)
        SS_NONE       — PDF is text-based but SSN pattern was not found
        SS_SCANNED    — No text could be extracted; PDF is likely a scanned image
                        (OCR support planned — see development notes in the method)

    Supported SSN formats on Form B101:
        Primary  : xxx-xx-1879      (standard hyphens, no spaces)
        Fallback : xxx – xx – 9 8 2 3  (em dashes, spaces between digits)
    """

    # Primary: standard masked SSN — xxx-xx-1879 | XXX-XX-1879 | ***-**-1879
    SSN_PATTERN = re.compile(r"[xX*]{3}-[xX*]{2}-(\d{4})")
    # Fallback: em dashes and spaces between digits — xxx – xx – 9 8 2 3
    SSN_PATTERN_ALT = re.compile(r"[xX*]{3}\s*–\s*[xX*]{2}\s*–\s*(\d\s?\d\s?\d\s?\d)")

    def extract_text(self, pdf_path: str) -> str:
        """Extract all text from a PDF file, page by page."""
        full_text = []
        try:
            with pdfplumber.open(pdf_path) as pdf:
                for page in pdf.pages:
                    text = page.extract_text()
                    if text:
                        full_text.append(text)
        except Exception as e:
            logger.error(f"Failed to extract text from {pdf_path}: {e}")
        return "\n".join(full_text)

    def extract_ssn_last_four(self, pdf_path: str) -> str:
        """
        Extract the last four digits of the SSN from a bankruptcy petition PDF.
        Returns the SS + 4-digit string (e.g. 'SS_1879') or SS_SCANNED/SS_NONE if not found.
        """
        text = self.extract_text(pdf_path)
        if not text:
            logger.warning(f"No text extracted from {pdf_path} — may be a scanned PDF")
            # for future development regarding scan documents - development in progress under Marwin's OCR - check v 2.2 Fixes Mega
            return "SS_SCANNED"

        match = self.SSN_PATTERN.search(text)
        if match:
            last_four = match.group(1)
            logger.info(f"  SSN Last Four: {last_four}")
            return "SS_" + last_four

        # Fallback: em dash format with spaces between digits (e.g. xxx – xx – 9 8 2 3)
        match_alt = self.SSN_PATTERN_ALT.search(text)
        if match_alt:
            last_four = match_alt.group(1).replace(" ", "")
            logger.info(f"  SSN Last Four (alt format): {last_four}")
            return "SS_" + last_four

        logger.warning(f"SSN not found in {pdf_path}")
        return "SS_NONE"
