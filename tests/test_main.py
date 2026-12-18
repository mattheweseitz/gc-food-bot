import unittest
from datetime import date
from unittest.mock import patch

import requests

import main


class ScheduleTests(unittest.TestCase):
    headers = ["Date", "Night", "Dinner", "Passage"]
    monday = date(2026, 12, 14)

    def test_missing_headers(self):
        with self.assertRaisesRegex(main.JobError, "Missing schedule columns"):
            main.select_study([["Date"]], self.monday)

    def test_chooses_earliest_date_in_monday_to_sunday_window(self):
        rows = [
            self.headers,
            ["12/13/2026", "Previous", "Soup", "Mark"],
            ["12/20/2026", "Sunday", "Soup", "Mark"],
            ["12/14/2026", "Monday", "Soup", "Mark"],
            ["12/21/2026", "Next", "Soup", "Mark"],
        ]
        self.assertEqual(main.select_study(rows, self.monday)["Night"], "Monday")

    def test_empty_week_skips(self):
        self.assertIsNone(main.select_study([self.headers], self.monday))

    def test_missing_details_in_selected_row_fail(self):
        rows = [self.headers, ["12/14/2026", "Monday"]]
        with self.assertRaisesRegex(main.JobError, "Missing study details"):
            main.select_study(rows, self.monday)


class DeliveryTests(unittest.TestCase):
    @patch("main.get_this_weeks_study")
    @patch("main.local_today", return_value=date(2026, 12, 15))
    def test_tuesday_skips_google_sheets(self, _today, read_schedule):
        main.main()
        read_schedule.assert_not_called()

    @patch("main.requests.post")
    def test_groupme_rejection_fails_the_job(self, post):
        post.return_value.status_code = 503
        with self.assertRaisesRegex(main.JobError, "HTTP 503"):
            main.send_groupme_message("test")
        self.assertEqual(post.call_args.kwargs["timeout"], (5, 15))

    @patch("main.requests.post", side_effect=requests.Timeout)
    def test_groupme_timeout_is_reported_as_unknown(self, _post):
        with self.assertRaisesRegex(main.JobError, "Delivery status may be unknown"):
            main.send_groupme_message("test")
