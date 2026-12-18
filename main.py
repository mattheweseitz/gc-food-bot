import os
import json
import base64
import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime, timedelta
import requests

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
    except Exception as e:
        print(f"ERROR: Google Sheets authentication failed - {e}")
        return None

    try:
        sheet_id = os.environ.get(GOOGLE_SHEET_ID_ENV_VAR) or DEFAULT_GOOGLE_SHEET_ID
        sheet = gc.open_by_key(sheet_id).sheet1
        data = sheet.get_all_records()
        print(f"Fetched {len(data)} rows from the configured spreadsheet.")
    except Exception as e:
        print(f"ERROR: Failed to open or read sheet - {e}")
        return None

    today = datetime.now().date()
    start_of_week = today - timedelta(days=today.weekday())  # Monday
    end_of_week = start_of_week + timedelta(days=6)          # Sunday

    for row in data:
        try:
            study_date = datetime.strptime(row['Date'], "%m/%d/%Y").date()
            if start_of_week <= study_date <= end_of_week:
                print(f"Found study scheduled for this week: {row}")
                return row
        except Exception as e:
            print(f"WARNING: Failed to parse date in row {row} - {e}")

    print("No Bible study scheduled for this week.")
    return None

def send_groupme_message(message):
    url = "https://api.groupme.com/v3/bots/post"
    payload = {
        "bot_id": GROUPME_BOT_ID,
        "text": message
    }
    try:
        response = requests.post(url, json=payload)
        if response.status_code == 202:
            print("Message sent to GroupMe successfully.")
        else:
            print(f"ERROR: GroupMe message failed - {response.status_code}, {response.text}")
    except Exception as e:
        print(f"ERROR: Exception while sending GroupMe message - {e}")

def main():
    today = datetime.now().weekday()
    print(f"Today is weekday #{today}")
    # Get the current day of the week (0 = Monday, 6 = Sunday)
    if datetime.now().weekday() == 0:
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
    main()
