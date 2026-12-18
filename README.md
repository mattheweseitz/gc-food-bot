# GC Food Bot

This bot sends a weekly GroupMe attendance reminder using a Google Sheet.

## Google Sheets setup on Heroku

1. Enable the Google Sheets API in the bot's Google Cloud project.
2. Use a dedicated service account. Share the schedule spreadsheet with its service account email as a **Viewer**. The first tab is the schedule.
3. In the Heroku dashboard under **Settings → Config Vars**, set `GOOGLE_SHEET_ID` to the spreadsheet ID between `/d/` and `/edit` in its URL. Set `GOOGLE_CREDS_JSON` to the raw service account JSON, including the braces and JSON escaping. Keep the key out of source and terminal output.
4. Existing deployments can continue using `GOOGLE_CREDS_BASE64` and the default GC-Schedule spreadsheet during migration. The raw JSON variable takes precedence when set. After verifying the new configuration, remove the legacy variable. If the old key was exposed, revoke it in Google Cloud and use a replacement.

Review the spreadsheet's sharing settings if it contains private group information.
