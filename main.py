import os
import json
import base64
import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime, timedelta
import requests
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from delivery_state import DeliveryState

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


def get_this_weeks_study(today):
    try:
        credentials = get_google_credentials()
        gc = gspread.authorize(credentials)
        print("Successfully authenticated with Google Sheets.")
    except Exception:
        raise JobError("Google Sheets authentication failed. Check the service account configuration.") from None

    try:
        sheet_id = os.environ.get(GOOGLE_SHEET_ID_ENV_VAR) or DEFAULT_GOOGLE_SHEET_ID
        sheet = gc.open_by_key(sheet_id).sheet1
        data = sheet.get_all_values()
    except Exception:
        raise JobError("Google Sheets read failed. Check spreadsheet access and API availability.") from None

    return select_study(data, today)


def select_study(values, today):
    """Return the earliest study in the Monday-Sunday window."""
    required = {"Date", "Night", "Dinner", "Passage"}
    headers = [value.strip() for value in values[0]] if values else []
    missing = required.difference(headers)
    if missing:
        raise JobError(f"Missing schedule columns: {', '.join(sorted(missing))}.")
    if any(headers.count(name) > 1 for name in required):
        raise JobError("The schedule contains duplicate required columns.")

    start_of_week = today - timedelta(days=today.weekday())
    end_of_week = start_of_week + timedelta(days=6)
    matches = []
    for row_number, cells in enumerate(values[1:], start=2):
        if not any(cell.strip() for cell in cells):
            continue
        row = dict(zip(headers, cells))
        try:
            study_date = datetime.strptime(row.get("Date", "").strip(), "%m/%d/%Y").date()
        except ValueError:
            print(f"WARNING: Invalid date in spreadsheet row {row_number}.")
            continue
        if start_of_week <= study_date <= end_of_week:
            row["Date"] = row["Date"].strip()
            matches.append((study_date, row_number, row))

    if not matches:
        print("No Bible study scheduled for this week.")
        return None

    _, row_number, row = min(matches, key=lambda match: match[:2])
    if len(matches) > 1:
        print(f"WARNING: Multiple studies this week. Using spreadsheet row {row_number}.")
    if not all(row.get(field, "").strip() for field in ("Night", "Dinner", "Passage")):
        raise JobError(f"Missing study details in spreadsheet row {row_number}.")
    return row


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


def local_today():
    timezone_name = os.getenv("BOT_TIMEZONE")
    if not timezone_name:
        return datetime.now().date()
    try:
        return datetime.now(ZoneInfo(timezone_name)).date()
    except ZoneInfoNotFoundError:
        raise JobError("Set BOT_TIMEZONE to a valid IANA time zone.") from None


def main():
    today = local_today()
    if today.weekday() != 0:
        print(f"Bypassing GC bot because today is {today:%A}.")
        return

    if not GROUPME_BOT_ID or not GROUPME_BOT_ID.strip():
        raise JobError("Missing GROUPME_BOT_ID.")
    details = get_this_weeks_study(today)
    if not details:
        print("No details found for this week. Exiting.")
        return

    msg = MESSAGE + (
        f"📅 Study is on *{details['Night']}* ({details['Date']})\n"
        f"🍽 Dinner: {details['Dinner']}\n"
        f"📜 Passage: {details['Passage']}\n\n"
        "See you there!"
    )

    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        send_groupme_message(msg)
        return

    study_date = datetime.strptime(details["Date"], "%m/%d/%Y").date()
    try:
        with DeliveryState(database_url) as delivery:
            status = delivery.reserve(study_date)
            if status == "sent":
                print(f"Reminder already sent for {study_date}.")
                return
            if status == "pending":
                raise JobError(f"Delivery for {study_date} is pending review.")
            send_groupme_message(msg)
            delivery.mark_sent(study_date)
    except DeliveryState.Error:
        raise JobError("Delivery state database failed. Check the reservation before retrying.") from None


if __name__ == "__main__":
    try:
        main()
    except JobError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
