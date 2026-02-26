import os
import time
import base64
import logging
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

logger = logging.getLogger("ecf_downloader")


class GmailClient:
    """Handles Gmail OAuth2 authentication, query building, and message fetching."""

    SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]

    def authenticate(self):
        """
        Authenticate with Gmail using OAuth2 and return the API service client.
        Required: credentials.json
        Auto-created on first run: token.json
        """
        creds = None
        if os.path.exists("token.json"):
            creds = Credentials.from_authorized_user_file("token.json", self.SCOPES)
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(
                    "credentials.json", self.SCOPES
                )
                creds = flow.run_local_server(port=0)
            with open("token.json", "w") as token:
                token.write(creds.to_json())
        return build("gmail", "v1", credentials=creds)

    def build_query(
        self,
        senders: list[str],
        subject: str = "",
        lookback_value: int = 30,
        lookback_unit: str = "minutes",
    ) -> str:
        """Build a Gmail search query filtered by sender, subject, and lookback window.
        lookback_unit accepts: minutes, hours, days."""
        unit_to_seconds = {"minutes": 60, "hours": 3600, "days": 86400}
        seconds = unit_to_seconds.get(lookback_unit, 60) * lookback_value
        since = int(time.time()) - seconds
        from_parts = " OR ".join(f"from:{s}" for s in senders)
        query = f"({from_parts}) after:{since}"
        if subject:
            query += f' subject:"{subject}"'
        return query

    def fetch_emails(self, service, query: str, max_results: int) -> list:
        """Fetch a list of Gmail messages matching the query."""
        results = (
            service.users()
            .messages()
            .list(userId="me", maxResults=max_results, q=query)
            .execute()
        )
        return results.get("messages", [])

    def get_message(self, service, message_id: str) -> dict:
        """Fetch the full content of a single Gmail message."""
        return (
            service.users()
            .messages()
            .get(userId="me", id=message_id, format="full")
            .execute()
        )

    def get_email_body(self, payload: dict) -> str:
        """Extract the HTML (preferred) or plain-text body from a Gmail message payload."""
        body = ""
        if "parts" in payload:
            for part in payload["parts"]:
                if part["mimeType"] == "text/html":
                    if "data" in part["body"]:
                        body = base64.urlsafe_b64decode(part["body"]["data"]).decode(
                            "utf-8"
                        )
                        break
                elif part["mimeType"] == "text/plain" and not body:
                    if "data" in part["body"]:
                        body = base64.urlsafe_b64decode(part["body"]["data"]).decode(
                            "utf-8"
                        )
        else:
            if "body" in payload and "data" in payload["body"]:
                body = base64.urlsafe_b64decode(payload["body"]["data"]).decode("utf-8")
        return body
