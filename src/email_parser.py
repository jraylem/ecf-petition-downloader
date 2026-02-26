import re
import logging
from bs4 import BeautifulSoup

logger = logging.getLogger("ecf_downloader")


class EmailParser:
    """Parses PACER bankruptcy notice emails to extract document links and case info."""

    def extract_ecf_links(self, html_content: str) -> list[str]:
        """
        Extract PACER ECF document links from a bankruptcy notice email.

        Primary target: the <a> in the <td> immediately after the <td> containing
        "Document Number:" — matches the known PACER HTML table structure:
            <tr>
                <td><strong>Document Number:</strong></td>
                <td><a href="https://ecf...doc1/...">1</a></td>
            </tr>

        Fallback: any uscourts.gov /doc1/ link or plain .pdf URL.
        """
        doc_links = []
        soup = BeautifulSoup(html_content, "html.parser")

        # Primary: find the <td> containing "Document Number:", then get the
        # link from the next sibling <td> in the same table row.
        # Note: modify it in-case the html format of the email is changed
        for td in soup.find_all("td"):
            if re.search(r"Document Number", td.get_text(), re.I):
                next_td = td.find_next_sibling("td")
                if next_td:
                    anchor = next_td.find("a", href=True)
                    if anchor and anchor.get("href", "").startswith("http"):
                        doc_links.append(anchor["href"])

        return list(dict.fromkeys(doc_links))

    def extract_case_name(self, html_content: str) -> str:
        """
        Extract the debtor's name from the 'Case Name:' field in a PACER notice email.
        Returns an empty string if not found.
        """
        soup = BeautifulSoup(html_content, "html.parser")

        # HTML table layout: <td>Case Name:</td><td>Nicholas Earl Sampson</td>
        for text_node in soup.find_all(string=re.compile(r"Case Name", re.I)):
            parent = text_node.parent
            next_td = parent.find_next_sibling()
            if next_td and next_td.get_text(strip=True):
                return next_td.get_text(strip=True)
            # Inline layout: the name might follow in the same element after a tab/colon
            full_text = parent.get_text()
            match = re.search(r"Case Name[:\s\t]+(.+)", full_text, re.I)
            if match:
                return match.group(1).strip()

        # Plain-text fallback (tab-separated format in the email body)
        plain = soup.get_text()
        match = re.search(r"Case Name[:\s\t]+(.+)", plain, re.I)
        if match:
            return match.group(1).strip()

        return ""

    def extract_case_number(self, html_content: str) -> str:
        """
        Extract the case number from the 'Case Number:' field in a PACER notice email.
        Returns an empty string if not found.
        """
        soup = BeautifulSoup(html_content, "html.parser")

        # HTML table layout: <td>Case Number:</td><td>8:26-bk-01330</td>
        for text_node in soup.find_all(string=re.compile(r"Case Number", re.I)):
            parent = text_node.parent
            next_td = parent.find_next_sibling()
            if next_td and next_td.get_text(strip=True):
                return next_td.get_text(strip=True)
            # Inline layout
            full_text = parent.get_text()
            match = re.search(r"Case Number[:\s\t]+(.+)", full_text, re.I)
            if match:
                return match.group(1).strip()

        # Plain-text fallback
        plain = soup.get_text()
        match = re.search(r"Case Number[:\s\t]+(.+)", plain, re.I)
        if match:
            return match.group(1).strip()

        return ""
