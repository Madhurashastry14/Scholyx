import json
import os
from unittest import skipUnless
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command, CommandError
from django.db import connections
from django.test import TestCase, TransactionTestCase, skipUnlessDBFeature
from django.urls import reverse

from eligibility.services import check_percentage
from scholarships.models import Category, Course, Scholarship, State
from .models import ScrapedScholarship, ScrapingRun
from .services.approval import decide
from .services.importer import stage
from .services.normalizer import money, normalize


class ReviewTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("reviewer")
        self.category = Category.objects.create(name="Scheduled Caste", code="SC")
        self.state = State.objects.create(name="Karnataka", code="KARNATAKA")
        self.course = Course.objects.create(name="B.E./B.Tech", code="BE_BTECH")
        self.raw = dict(name="Synthetic 2099", provider="Test", amount="Rs. 50,000",
                        description="Fixture", deadline="31 December 2099",
                        minimum_percentage="60%", maximum_family_income="₹2.5 lakh",
                        category=["Scheduled Caste"], state="Karnataka",
                        course="Bachelor of Engineering", gender="any",
                        source_url="https://example.org/test/#details", external_id="one",
                        required_documents=["Proof"], application_url="/apply")
        self.post = dict(name="Synthetic 2099", provider="Test", description="Fixture",
                         amount="50000", minimum_percentage="60", category=[self.category.pk],
                         state=[self.state.pk], course=[self.course.pk], revision="1",
                         verified="on", notes="Checked all fields", decision="APPROVED")
        self.post.update({"docs-TOTAL_FORMS": "1", "docs-INITIAL_FORMS": "1",
                          "docs-0-name": "Proof", "docs-0-is_mandatory": "on"})

    def submit(self):
        stage("test", self.raw)
        return ScrapedScholarship.objects.get()

    def test_conversion(self):
        d = self.submit().normalized_data
        self.assertEqual(d["amount"], "50000")
        self.assertEqual(money("1.2 crore"), "12000000")
        self.assertEqual(money("1,20,000"), "120000")
        self.assertEqual(d["maximum_family_income"], "250000")
        self.assertEqual(d["minimum_percentage"], "60")
        self.assertEqual(d["deadline"], "2099-12-31")
        self.assertEqual(d["course"], [self.course.pk])
        self.assertEqual(d["category"], [self.category.pk])
        self.assertEqual(d["state"], [self.state.pk])
        self.assertEqual(d["application_url"], "https://example.org/apply")
        self.assertEqual(d["criteria_states"]["gender"], "unrestricted")
        self.assertEqual(d["criteria_states"]["pwd"], "missing")

    def test_ambiguous(self):
        raw = dict(self.raw, amount="500-1000", deadline="31/02/2099",
                   minimum_percentage="60% or 7 CGPA", maximum_family_income={"SC": 100})
        d, warnings = normalize(raw, raw["source_url"])
        self.assertNotIn("amount", d)
        self.assertNotIn("deadline", d)
        self.assertEqual(d["criteria_states"]["minimum_percentage"], "ambiguous")
        self.assertEqual(d["criteria_states"]["maximum_family_income"], "unsupported")
        self.assertTrue(warnings)

    def test_identity(self):
        row = self.submit()
        self.assertEqual(row.status, "PENDING")
        self.assertEqual(stage("test", dict(self.raw, source_url="https://example.org/test"))[0], "skipped")
        with self.assertRaises(ValidationError):
            stage("test", dict(self.raw, external_id="two"))
        stage("test", dict(self.raw, source_url="https://example.org/other", external_id="two"))
        self.assertIn("Possible duplicate", ScrapedScholarship.objects.exclude(pk=row.pk).get().warnings[-1])

    def test_review_and_publication(self):
        row = self.submit()
        self.assertEqual(self.client.get("/api/scholarships/").json()["count"], 0)
        url = reverse("admin:scraping_scrapedscholarship_change", args=[row.pk])
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(url), "Verify missing criteria")
        response = self.client.post(url, self.post)
        self.assertEqual(response.status_code, 302)
        award = decide(row.pk, self.admin, self.post).published
        self.assertEqual(Scholarship.objects.count(), 1)
        self.assertEqual(award.required_documents.get().name, "Proof")
        self.assertIn("Source: test (https://example.org/test)", award.description)
        self.assertEqual(award.course.get(), self.course)
        self.assertEqual(check_percentage(award, SimpleNamespace(percentage=59))["status"], "failed")
        self.assertEqual(self.client.get("/api/scholarships/?search=Synthetic&category=SC").json()["count"], 1)
        self.assertEqual(self.client.get(f"/api/scholarships/{award.pk}/").status_code, 200)

    def test_change_and_rejection(self):
        row = self.submit()
        award = decide(row.pk, self.admin, self.post).published
        self.assertEqual(self.submit().status, "APPROVED")
        self.raw["amount"] = 800
        self.assertEqual(self.submit().status, "PENDING")
        with self.assertRaises(ValidationError):
            decide(row.pk, self.admin, self.post)
        decide(row.pk, self.admin, dict(self.post, decision="REJECTED", revision="3"))
        award.refresh_from_db()
        self.assertEqual(award.amount, 50000)
        self.raw["amount"] = 900
        self.submit()
        updated = decide(row.pk, self.admin, dict(self.post, amount="900", revision="5"))
        self.assertEqual(updated.published.pk, award.pk)
        self.assertEqual(updated.published.amount, 900)

    def test_permissions_and_validation(self):
        row = self.submit()
        with self.assertRaises(PermissionDenied):
            decide(row.pk, User.objects.create_user("student"), self.post)
        for invalid in ({"verified": ""}, {"amount": ""}, {"notes": ""}, {"course": ["99999"]}):
            with self.assertRaises(ValidationError):
                decide(row.pk, self.admin, dict(self.post, **invalid))
        for i, status in enumerate(("NEEDS_CORRECTION", "REJECTED"), 1):
            result = decide(row.pk, self.admin, dict(self.post, decision=status, revision=str(i)))
            self.assertEqual(result.status, status)
            self.assertEqual(self.client.get("/api/scholarships/").json()["count"], 0)

    def test_atomic(self):
        row = self.submit()
        with patch.object(ScrapedScholarship, "save", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                decide(row.pk, self.admin, self.post)
        self.assertFalse(Scholarship.objects.exists())

    def test_command(self):
        with self.assertRaises(CommandError):
            call_command("scrape_scholarships", source="unknown")
        with TemporaryDirectory() as directory:
            path = Path(directory) / "input.jsonl"
            path.write_text(json.dumps(self.raw) + "\ninvalid", encoding="utf-8")
            args = ["scrape_scholarships", "--source", "test", "--file", str(path)]
            call_command(*args, "--dry-run", "--limit", "1")
            self.assertFalse(ScrapingRun.objects.exists())
            self.assertFalse(ScrapedScholarship.objects.exists())
            call_command(*args)
            self.assertEqual(ScrapingRun.objects.get().status, "PARTIAL")
            self.assertEqual(ScrapedScholarship.objects.count(), 1)

    def test_bad_url(self):
        for url in ("javascript:alert(1)", "https://user:pass@example.org/", "/relative"):
            with self.assertRaises(ValidationError):
                stage("test", dict(self.raw, source_url=url))


@skipUnlessDBFeature("has_select_for_update")
class ConcurrentReviewTests(TransactionTestCase):
    @skipUnless(os.getenv("SCHOLYX_REAL_MODELS"), "Opt-in local CPU integration")
    def test_real_search(self):
        from scholarships.embeddings import worker

        user = User.objects.create_superuser("indexer")
        stage("manual", {"source_url": "https://example.org/award"})
        row = ScrapedScholarship.objects.get()
        self.assertFalse(Scholarship.objects.exists())
        result = decide(row.pk, user, {
            "revision": "1", "verified": "on", "decision": "APPROVED",
            "notes": "Verified fixture", "name": "Tuition fee scholarship",
            "provider": "Test", "description": "Tuition fees for university students.",
            "amount": "100", "docs-TOTAL_FORMS": "0", "docs-INITIAL_FORMS": "0",
        })
        worker.submit(lambda: None).result(timeout=420)
        self.assertEqual(self.client.get("/api/scholarships/?search=Tuition").json()["count"], 1)
        data = self.client.post("/api/scholarships/nlp-search/", {"query": "college expenses"},
                                content_type="application/json").json()
        self.assertEqual(data.get("search_mode"), "hybrid", data)
        self.assertEqual([item["id"] for item in data["results"]], [result.published_id], data)

    def test_two_approvals(self):
        user = User.objects.create_superuser("reviewer")
        stage("manual", {"source_url": "https://example.org/concurrency"})
        pk = ScrapedScholarship.objects.get().pk
        barrier = Barrier(2)

        def approve():
            try:
                reviewer = User.objects.get(pk=user.pk)
                barrier.wait(timeout=10)
                return decide(pk, reviewer, {
                    "revision": "1", "verified": "on", "decision": "APPROVED",
                    "notes": "Verified fixture", "name": "Concurrent fixture",
                    "provider": "Test", "description": "Test", "amount": "100",
                    "docs-TOTAL_FORMS": "0", "docs-INITIAL_FORMS": "0",
                }).published_id
            finally:
                connections.close_all()

        with patch("scholarships.index_signals.worker.submit"), ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(approve) for _ in range(2)]
            ids = [future.result() for future in futures]
        self.assertEqual(ids, [Scholarship.objects.get().pk] * 2)
