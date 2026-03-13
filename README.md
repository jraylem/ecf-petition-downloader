# ECF Petition Downloader

Reads Gmail for PACER bankruptcy case filing notices, extracts the document link, downloads the petition PDF, and moves it to a destination folder.

---

## Project Structure

```
ecf-petition-downloader/
├── src/
│   ├── main.py              # Entry point — orchestrates the full pipeline
│   ├── gmail_client.py      # Gmail OAuth2 auth, query building, message fetching
│   ├── email_parser.py      # Extracts case name, case number, and ECF doc links
│   └── pacer_downloader.py  # Downloads PDFs from PACER, moves them to destination
├── config/
│   ├── config.yaml          # Active config (gitignored — copy from .example)
│   └── config.yaml.example  # Template to copy and edit
├── logs/                    # Auto-created on first run
├── downloaded_pdfs/         # Auto-created on first run to place PDF files downloaded
├── requirements.txt
├── credentials.json         # Gmail OAuth2 — download from Google Cloud Console (gitignored)
└── token.json               # Auto-generated on first run (gitignored)
```

> **Run all commands from the project root.** The script resolves `credentials.json`, `token.json`, and `config/config.yaml` relative to the working directory.

---

## Setup

### 1. Clone the repository

```bash
git clone https://github.com/your-org/ecf-petition-downloader.git
cd ecf-petition-downloader
```

### 2. Create a virtual environment

```bash
python -m venv .venv
source .venv/bin/activate        # macOS / Linux
.venv\Scripts\activate           # Windows
```

### 3. Install dependencies

> Make sure the virtual environment from step 2 is activated before running this.

```bash
pip install -r requirements.txt
```

### 4. Configure Gmail API credentials

**Windows:**
1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Enable the **Gmail API**: APIs & Services → Library → Gmail API → Enable
3. Create credentials: APIs & Services → Credentials → Create Credentials → OAuth client ID → Desktop app
4. Download the file and save it as `credentials.json` in the project root

**Linux:**
1. Follow steps 1 to 3 from the Windows instructions above
2. Once `credentials.json` is generated, transfer it to the Linux server via SFTP under the project root:
   ```bash
   sftp user@your-server
   put credentials.json /path/to/ecf-petition-downloader/credentials.json
   ```

### 5. Create `config/config.yaml`

```bash
cp config/config.yaml.example config/config.yaml
```

Then edit it:

```yaml
gmail:
  max_results: 50
  lookback:
    value: 5
    unit: minutes          # minutes | hours | days
  senders:
    - email: BKECF@flnb.uscourts.gov
      court: FLNB
    - email: FLSB_ECF_Notification@flsb.uscourts.gov
      court: FLSB
    - email: bnc@flmb.uscourts.gov
      court: FLMB
    - email: Courtmail@pawb.uscourts.gov
      court: PAWB
  subject: "Voluntary Petition"   # partial match — omit to match all senders

output:
  initial_folder: downloaded_pdfs          # staging folder — PDFs saved here first
  destination_folder: /path/to/destination # final folder — PDFs moved here after download

archive:
  lookback:
    value: 2
    unit: days                             # minutes | hours | days
  source_folder: /path/to/destination      # must match output.destination_folder
  target_folder: /path/to/archive          # where old files are moved
```

| Key | Description |
|-----|-------------|
| `lookback.value` + `unit` | How far back to search emails (`minutes`, `hours`, `days`) |
| `senders[].email` | Sender email address to filter by (including forwarding addresses) |
| `senders[].court` | Court region label used in the output filename (e.g. `FLNB`, `FLMB`) |
| `subject` | Partial subject match filter — remove the line to skip subject filtering |
| `initial_folder` | Local staging directory for downloaded PDFs |
| `destination_folder` | Final destination — can be a local path or a network/server path |
| `archive.lookback.value` + `unit` | Age threshold — files older than this are archived |
| `archive.source_folder` | Folder to scan for files to archive (should match `destination_folder`) |
| `archive.target_folder` | Folder where archived files are moved to |

### 6. Run (Windows / Linux)

```bash
python src/main.py
```

**Windows — First run:** A browser window opens for Gmail OAuth. After approval, `token.json` is generated in the project root and reused automatically on all future runs.

**Linux server — First run:** No browser is available on a headless server. Instead:
1. Complete the OAuth flow on your **Windows machine** first (run step 6 there) to generate `token.json`
2. Transfer `token.json` to the server via SFTP, placing it in the project root:
   ```bash
   sftp user@your-server
   put token.json /path/to/ecf-petition-downloader/token.json
   ```
3. The server will use and auto-refresh `token.json` from that point — no browser needed again

### 7. Run via Cron (Linux / Server)

> **Important:** OAuth requires an interactive browser on first run. Complete step 6 manually at least once on Windows before setting up cron — `token.json` must already exist on the server.

Open the crontab editor:

```bash
crontab -e
```

Add an entry. Example — run every 5 minutes:

```cron
*/5 * * * * cd /path/to/ecf-petition-downloader && /path/to/.venv/bin/python src/main.py >> logs/cron.log 2>&1
```

Key points:
- Use **absolute paths** for both the project directory and the Python binary — cron runs with a minimal environment
- The `cd` ensures the script resolves `credentials.json`, `token.json`, and `config/config.yaml` from the project root
- `>> logs/cron.log 2>&1` appends both stdout and stderr to a cron-specific log file

To find the absolute path to the venv Python:

```bash
which python  # while .venv is activated
# or
realpath .venv/bin/python
```

To verify the cron job is running:

```bash
tail -f logs/cron.log
```

---

## How It Works

1. **Query** — builds a Gmail search filtered by sender list, subject, and lookback window
2. **Parse** — for each matching email, extracts:
   - Case Name (e.g. `John Doe`)
   - Case Number (e.g. `8:26-bk-01330`)
   - Sender email address — resolved to a court region label (e.g. `FLMB`) via `config.yaml`
   - Document link — the `<a href>` behind `Document Number: 1` in the email body
3. **Download** — fetches the PACER URL; if it returns an HTML viewer page, locates the embedded PDF and fetches that instead
4. **Extract SSN** — saves the PDF to a temp file, then `PdfParser` extracts the SSN last four from the PDF text. Supported formats: `xxx-xx-1879` (standard) and `xxx – xx – 9 8 2 3` (em dashes). Returns `SS_{digits}`, `SS_NONE`, or `SS_SCANNED`
5. **Save** — renames the temp file to `Bankruptcy_Petition_{CaseName}_{CaseNumber}_{SSN}_{CourtRegion}.pdf` and writes it to `initial_folder`
6. **Move** — moves all files from `initial_folder` to `destination_folder`
7. **Archive** — scans `archive.source_folder` for eligible petition PDFs whose modification time exceeds the `archive.lookback` period and moves them to `archive.target_folder`

### Email HTML structure targeted

```html
<tr>
  <td><strong>Document Number:</strong></td>
  <td><a href="https://ecf.flmb.uscourts.gov/doc1/...">1</a></td>
</tr>
```

---

## Output

```
downloaded_pdfs/Bankruptcy_Petition_John_Doe_8_26-bk-01330_SS_1879_FLMB.pdf
  → /path/to/destination/Bankruptcy_Petition_John_Doe_8_26-bk-01330_SS_1879_FLMB.pdf
```

Logs are written to `logs/ecf_file_downloader.log`.

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `credentials.json` not found | Download it from Google Cloud Console and place it in the project root |
| Authentication error | Delete `token.json` and re-run to force re-authentication |
| No emails found | Widen `lookback`, remove the `subject` filter, or add forwarding addresses to `senders` |
| PDF not found for a case | PACER link may have expired, or the HTML viewer structure changed |
| Files not moved | Verify `destination_folder` exists and the path is accessible from this machine |
| No files archived | Check that `archive.source_folder` matches `output.destination_folder` and that files are older than the `archive.lookback` period |
| Archive target not found | `archive.target_folder` is created automatically — verify the parent path exists and is writable |

---

## Security

- Gmail access is **read-only** — emails are never modified or deleted
- `credentials.json`, `token.json`, and `config/config.yaml` are gitignored
- PACER document links contain one-time access — treat them as sensitive
