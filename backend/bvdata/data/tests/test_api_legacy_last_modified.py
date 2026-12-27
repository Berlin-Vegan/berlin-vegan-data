from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse

from bvdata.data.models import LocationTypeChoices
from bvdata.data.tests.factories import BaseLocationFactory

MORNING = datetime(2026, 12, 27, 8, 0, 0, 500, tzinfo=timezone.utc)
MORNING_HEADER = "Sun, 27 Dec 2026 08:00:00 GMT"
NOON = MORNING + timedelta(hours=4)
NOON_HEADER = "Sun, 27 Dec 2026 12:00:00 GMT"


class TestLastModified(TestCase):
    url = reverse("data:api-gastro-legacy")

    def setUp(self) -> None:
        self.location = BaseLocationFactory(
            type=LocationTypeChoices.GASTRO, closed=None, is_submission=False
        )

    def get(self, now, since=None, url=None):
        headers = {"If-Modified-Since": since} if since else {}
        with patch("bvdata.data.models.timezone.now", return_value=now):
            return self.client.get(url or self.url, headers=headers)

    def test_date_stays_while_nothing_changes(self) -> None:
        self.assertEqual(self.get(MORNING)["Last-Modified"], MORNING_HEADER)
        self.assertEqual(self.get(NOON)["Last-Modified"], MORNING_HEADER)

    def test_unchanged_content_is_not_sent_again(self) -> None:
        self.get(MORNING)
        response = self.get(NOON, since=MORNING_HEADER)
        self.assertEqual(response.status_code, 304)
        self.assertEqual(response.content, b"")
        self.assertEqual(response["Last-Modified"], MORNING_HEADER)

    def test_edited_location_is_sent(self) -> None:
        self.get(MORNING)
        self.location.name = "New Name"
        self.location.save()
        response = self.get(NOON, since=MORNING_HEADER)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Last-Modified"], NOON_HEADER)
        self.assertEqual(response.json()[0]["name"], "New Name")

    def test_deleted_location_changes_the_date(self) -> None:
        self.get(MORNING)
        self.location.delete()
        response = self.get(NOON, since=MORNING_HEADER)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_two_changes_within_a_second_get_different_dates(self) -> None:
        first = self.get(MORNING)["Last-Modified"]
        self.location.delete()
        response = self.get(MORNING, since=first)
        self.assertEqual(response.status_code, 200)
        self.assertNotEqual(response["Last-Modified"], first)

    def test_both_files_have_their_own_date(self) -> None:
        shopping = reverse("data:api-shopping-legacy")
        self.get(MORNING)
        self.assertEqual(self.get(NOON, url=shopping)["Last-Modified"], NOON_HEADER)
        self.assertEqual(self.get(NOON)["Last-Modified"], MORNING_HEADER)
