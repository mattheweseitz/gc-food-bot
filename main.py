import os
import json
import base64
import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime, timedelta
import requests
import sys

# Configuration
GOOGLE_CREDS_ENV_VAR = "GOOGLE_CREDS_JSON"
GOOGLE_SHEET_ID_ENV_VAR = "GOOGLE_SHEET_ID"
DEFAULT_GOOGLE_SHEET_ID = "1AHqHIE94mWCxdjJEJgV3Kf1zbDW4xcjivPI3QmA48s0"
GROUPME_BOT_ID = os.getenv("GROUPME_BOT_ID")
MESSAGE = (
    "This is your friendly Forest Ridge Bot asking you to please give a thumbs "
    "up if you're coming this week and post below if you can bring anything!\n\n"
)

SCOPES = ["https://www.googleapis.com/auth/spreadsheets.readonly"]

class JobError(Exception):
    """An operational error safe to report in job logs."""


def get_google_credentials():
    raw_credentials = os.environ.get(GOOGLE_CREDS_ENV_VAR)
    try:
        if not raw_credentials:
            legacy_credentials = os.environ.get("GOOGLE_CREDS_BASE64")
            if not legacy_credentials:
                raise ValueError("Missing Google Sheets credentials.")
            raw_credentials = base64.b64decode(legacy_credentials).decode("utf-8")
        return Credentials.from_service_account_info(
            json.loads(raw_credentials), scopes=SCOPES
        )
    except (TypeError, ValueError):
        raise ValueError("Missing or invalid Google Sheets credentials.") from None


def get_this_weeks_study():
    try:
        credentials = get_google_credentials()
        gc = gspread.authorize(credentials)
        print("Successfully authenticated with Google Sheets.")
    except Exception:
        raise JobError("Google Sheets authentication failed. Check the service account configuration.") from None

    try:
        sheet_id = os.environ.get(GOOGLE_SHEET_ID_ENV_VAR) or DEFAULT_GOOGLE_SHEET_ID
        sheet = gc.open_by_key(sheet_id).sheet1
        data = sheet.get_all_records()
        print(f"Fetched {len(data)} rows from the configured spreadsheet.")
    except Exception:
        raise JobError("Google Sheets read failed. Check spreadsheet access and API availability.") from None

    today = datetime.now().date()
    start_of_week = today - timedelta(days=today.weekday())  # Monday
    end_of_week = start_of_week + timedelta(days=6)          # Sunday

    for row_number, row in enumerate(data, start=2):
        try:
            study_date = datetime.strptime(row["Date"], "%m/%d/%Y").date()
        except (KeyError, TypeError, ValueError):
            print(f"WARNING: Invalid date in spreadsheet row {row_number}.")
            continue
        if start_of_week <= study_date <= end_of_week:
            print(f"Found a study in spreadsheet row {row_number}.")
            return row

    print("No Bible study scheduled for this week.")
    return None

def send_groupme_message(message):
    url = "https://api.groupme.com/v3/bots/post"
    payload = {
        "bot_id": GROUPME_BOT_ID,
        "text": message
    }
    try:
        response = requests.post(
            url, json=payload, timeout=(5, 15), allow_redirects=False
        )
    except requests.RequestException:
        raise JobError("GroupMe request failed. Delivery status may be unknown.") from None

    if response.status_code != 202:
        raise JobError(f"GroupMe returned HTTP {response.status_code}.")
    print("Message sent to GroupMe successfully.")


def main():
    today = datetime.now().weekday()
    print(f"Today is weekday #{today}")
    # Get the current day of the week (0 = Monday, 6 = Sunday)
    if datetime.now().weekday() == 0:
        if not GROUPME_BOT_ID or not GROUPME_BOT_ID.strip():
            raise JobError("Missing GROUPME_BOT_ID.")
        print("Starting Bible Study Notifier...")
        details = get_this_weeks_study()
        if not details:
            print("No details found for this week. Exiting.")
            return

        msg = MESSAGE + (
            f"📅 Study is on *{details['Night']}* ({details['Date']})\n"
            f"🍽 Dinner: {details['Dinner']}\n"
            f"📜 Passage: {details['Passage']}\n\n"
            f"See you there!"
        )

        send_groupme_message(msg)
    else:
        today = datetime.now()
        print(f"Bypassing GC bot because today is {today.strftime('%A')}")

if __name__ == "__main__":
    try:
        main()
    except JobError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
