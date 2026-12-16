import json
from unittest.mock import Mock, patch

import requests
from django.core.exceptions import ValidationError
from django.core.management import call_command, CommandError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.contrib.auth.models import User

from scholarships.models import Scholarship
from .models import ScrapedScholarship, ScrapingRun
from .scrapers.buddy4study import (
    ORIGIN, LISTING, Buddy4Study, StopSource, extract, parse_listing, rendered_pages,
)
from .services.approval import decide

URL = ORIGIN + "/scholarship/fixture"
ROBOTS = "User-agent: *\nDisallow: /private/"
CARD = '<div class="Listing_categoriesCard__example"><a href="/scholarship/fixture">Test</a></div>'
NEXT = '<li class="rc-pagination-next" aria-disabled="false"><button aria-label="next page"></button></li>'


def response(content, status=200, **headers):
    result = requests.Response()
    result.status_code = status
    result._content = content.encode()
    result.headers.update(headers)
    result.encoding = "utf8"
    return result


def detail(award="₹50,000"):
    record = {"id": 12, "deadlineDate": "2099-10-01",
              "scholarshipProviders": [{"providerName": "Example"}]}
    data = {"props": {"pageProps": {"scholarship": {"scholarship": record}}}}
    return f"""
        <script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script>
        <h1>Fixture</h1><h6>Award</h6><p>{award}</p>
        <h5><b>Eligibility</b><span>Deadline Date: Closed</span></h5>
        <div><ul><li>be at least 18 years of age at the time of application</li>
        <li>minimum CGPA of 7</li><li>SC 60% or others 80%</li></ul></div>
        <h5>Documents</h5><div><ul><li>Transcript</li></ul></div>
        <a href="https://example.org/apply">Apply online link</a>
    """


@override_settings(BUDDY4STUDY_PUBLICATION_AUTHORIZED=False)
class SourceTests(TestCase):
    def setUp(self):
        self.get = self.enterContext(patch("scraping.services.fetcher.requests.get"))
        self.enterContext(patch("scraping.services.fetcher.time.sleep"))

    def test_listing(self):
        bad = CARD.replace("/scholarship/", "https://example.org/scholarship/")
        self.assertEqual(parse_listing(CARD + CARD + bad + NEXT), ([URL], True))
        self.assertEqual(parse_listing(CARD), ([URL], False))

    @patch("playwright.sync_api.sync_playwright")
    def test_pagination(self, playwright):
        browser = playwright.return_value.__enter__.return_value.chromium.launch.return_value
        page = browser.new_page.return_value
        page.goto.return_value.status = 200
        page.content.side_effect = [CARD + NEXT, CARD.replace("fixture", "second")]
        self.assertEqual(rendered_pages(Mock(), 2), [URL, ORIGIN + "/scholarship/second"])
        page.locator.return_value.click.assert_called_once()

    def test_fields(self):
        raw = extract(detail().encode(), URL)
        self.assertEqual(raw["amount"], "50000")
        self.assertEqual(raw["minimum_age"], "18")
        self.assertEqual(raw["minimum_cgpa"], "7")
        self.assertNotIn("minimum_percentage", raw)
        self.assertEqual(raw["required_documents"], ["Transcript"])
        self.assertEqual(raw["application_url"], "https://example.org/apply")
        self.assertEqual(raw["status"], "closed")
        self.assertNotIn("amount", extract(detail("₹50,000 per month"), URL))
        self.assertNotIn("official_website", raw)
        with self.assertRaises(StopSource):
            extract("<h1>Challenge</h1>", URL)

    def test_run(self):
        self.get.side_effect = [response(ROBOTS), response(CARD), response(detail())] * 3
        args = ["scrape_scholarships", "--source", "buddy4study"]
        call_command(*args, "--dry-run")
        self.assertFalse(ScrapingRun.objects.exists())
        self.assertFalse(ScrapedScholarship.objects.exists())
        call_command(*args)
        call_command(*args)
        row = ScrapedScholarship.objects.get()
        self.assertEqual(row.status, "PENDING")
        self.assertEqual(row.normalized_data["amount"], "50000")
        self.assertEqual(row.normalized_data["criteria_states"]["minimum_percentage"], "missing")
        self.assertTrue(row.warnings)
        self.assertEqual(ScrapingRun.objects.last().skipped, 1)
        user = User.objects.create_superuser("staff")
        self.client.force_login(user)
        page = self.client.get(reverse("admin:scraping_scrapedscholarship_change", args=[row.pk]))
        self.assertNotContains(page, "Approve and publish")
        with self.assertRaisesMessage(ValidationError, "Academic review only"):
            decide(row.pk, user,
                   {"revision": "1", "decision": "APPROVED", "verified": "on"})
        self.assertFalse(Scholarship.objects.exists())
        with self.settings(BUDDY4STUDY_PUBLICATION_AUTHORIZED=True):
            award = decide(row.pk, user, {
                "revision": "1", "decision": "APPROVED", "verified": "on",
                "notes": "Synthetic authorized test fixture", "amount": "50000",
                "name": "Fixture", "provider": "Example", "description": "Synthetic",
                "docs-TOTAL_FORMS": "1", "docs-INITIAL_FORMS": "1", "docs-0-name": "Transcript",
            }).published
        self.assertEqual(award.status, Scholarship.Status.ACTIVE)
        self.assertEqual(award.required_documents.get().name, "Transcript")

    def test_direct(self):
        self.get.side_effect = [response(ROBOTS), requests.Timeout(), response(detail())]
        call_command("scrape_scholarships", "--source", "buddy4study", "--url", URL)
        self.assertEqual(self.get.call_args.args[0], URL)
        self.assertEqual(ScrapedScholarship.objects.get().source_url, URL)

    def test_denied(self):
        self.get.side_effect = [response(ROBOTS), response("", 429, **{"Retry-After": "120"})]
        with self.assertRaisesMessage(CommandError, "Retry-After 120"):
            call_command("scrape_scholarships", "--source", "buddy4study", "--url", URL)
        self.assertEqual(self.get.call_count, 2)
        self.assertEqual(ScrapingRun.objects.get().status, "FAILED")

    def test_robots_and_redirect(self):
        self.get.side_effect = [response(ROBOTS.replace("/private/", "/scholarship/")),
                                response(ROBOTS), response("", 302, Location="https://example.org/")]
        with self.assertRaises(StopSource):
            Buddy4Study().fetch(URL)
        with self.assertRaises(StopSource):
            Buddy4Study().fetch(URL)
        self.assertEqual(self.get.call_count, 3)

    def test_limit_and_validation(self):
        for args in (["--url", LISTING], ["--limit", "6"], ["--url", URL + "?x=y"]):
            with self.assertRaises(CommandError):
                call_command("scrape_scholarships", "--source", "buddy4study", *args)
        self.get.assert_not_called()
