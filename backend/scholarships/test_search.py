import os
from unittest import skipUnless
from unittest.mock import patch

import numpy as np
from django.core.cache import cache
from django.test import SimpleTestCase
from rest_framework.test import APITestCase

from . import embeddings
from .models import Branch, Category, Course, District, Scholarship, State
from .nlp import Clarify, Unavailable, parse
from .option_catalog import district_rows


def vectors(texts):
    result = np.zeros((len(texts), 384), dtype="<f4")
    for i, text in enumerate(texts):
        result[i, int("fees" in text)] = 1
    return result


class SearchTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.course = Course.objects.create(code="engg", name="Engineering")
        Course.objects.create(code="PUC", name="Pre-University Course")
        Branch.objects.create(code="CS", name="Computer Science")
        Category.objects.create(code="OBC", name="OBC")
        State.objects.create(code="KA", name="Karnataka")
        cls.award = Scholarship.objects.create(name="A", provider="Trust", status="active",
            amount=50000, minimum_percentage=80, maximum_family_income=200000,
            gender="female", year_of_study=["2", "3"], description="fees")
        cls.award.course.add(cls.course)
        Scholarship.objects.create(name="B", provider="Fund", status="active", amount=30000)
        Scholarship.objects.create(name="C", provider="Fund", status="draft", amount=90000)

    def setUp(self):
        import spacy
        cache.clear()
        model = patch("scholarships.nlp.language", return_value=spacy.blank("en"))
        model.start()
        self.addCleanup(model.stop)

    def search(self, query, **kwargs):
        return self.client.post("/api/scholarships/nlp-search/", {"query": query, **kwargs}, format="json")

    def test_entities(self):
        for term in ("BE", "BTech", "B.Tech", "engineering"):
            self.assertEqual(parse(term).filters, {"course": "engg"})
        for term in ("12th", "pre-university", "PUC"):
            self.assertEqual(parse(term).filters["course"], "PUC")
        for term in ("CS", "CSE", "computer science engineering"):
            self.assertEqual(parse(term).filters, {"branch": "CS"})
        self.assertEqual(parse("third-year female OBC minority students with disabilities in Karnataka").filters,
            dict(year_of_study="3", gender="female", category="OBC", minority=True, pwd=True, state="KA"))

    def test_district(self):
        rows = district_rows()
        pair = next((a,b) for a in rows for b in rows if a["name"] == b["name"] and a["state"] != b["state"])
        for row in pair:
            District.objects.create(code=row["code"], name=row["name"])
        a = pair[0]
        State.objects.get_or_create(name=a["state"], defaults={"code": "XX"})
        with self.assertRaises(Clarify):
            parse(a["name"])
        self.assertEqual(parse(a["name"] + " in " + a["state"]).filters["district"], a["code"])

    def test_money(self):
        for term in ("₹50,000", "Rs. 50000", "50k", "50 thousand"):
            self.assertEqual(parse(term).filters["amount"], [("exact", 50000)])
        self.assertEqual(parse("at least 50k with family income below 2,00,000").filters,
            {"amount": [("gte", 50000)], "maximum_family_income": [("lt", 200000)]})
        self.assertEqual(parse("between 1 and 2 lakhs").filters["amount"], [("range", [100000, 200000])])

    def test_intent(self):
        self.assertEqual(parse("I scored 85% and my income is 1.5 lakhs").attributes,
                         dict(percentage=85, family_income=150000))
        self.assertEqual(parse("8.5 CGPA").attributes["cgpa"], 8.5)
        self.assertEqual(parse("age 18 years and 85%").attributes, {"age": 18, "percentage": 85})
        self.assertEqual(parse("18 years").attributes["age"], 18)
        self.assertEqual(parse("requiring a minimum of 85%").filters["minimum_percentage"], [("gte", 85)])
        self.assertEqual(len(parse("deadlines next month").filters["deadline"]), 2)

    def test_validation(self):
        for term in ("", " ", 12, "x"*401, "not female", "female male", "102%", "before tomorrow",
                     "above 60k and below 30k", "under 50k and at least 50k"):
            self.assertEqual(self.search(term).status_code, 400, term)
        self.assertEqual(self.search("engineering", filters={"course": "PUC"}).status_code, 400)
        self.assertEqual(self.search("engineering", filters={"amount__gt": 0}).status_code, 400)

    def test_automatic_search(self):
        for term in ("Trus", "Trust", "fees"):
            result = self.search(term, automatic=True)
            self.assertEqual(result.data["search_mode"], "keyword")
            self.assertEqual(result.data["count"], 1)
        self.assertEqual(self.search("engineering", automatic=True).data["search_mode"], "structured")
        self.assertEqual(self.search("above 50k", automatic=True).data["count"], 0)
        self.assertEqual(self.search("not female", automatic=True).status_code, 400)
        self.assertEqual(self.search("fees", automatic=True, filters={"min_amount": 60000}).data["count"], 0)

    def test_filters(self):
        for query, count in [
            ("female engineering students", 2), ("male engineering students", 1),
            ("third year engineering at least 50k", 1), ("above 50k", 0),
            ("at most 30k", 1), ("between 30k and 50k", 2), ("under 30k", 0),
            ("between 30k and 50k for engineering students", 2),
            ("I scored 79%", 1), ("I scored 80%", 2), ("family income is 2 lakh", 2),
            ("family income is 3 lakh", 1), ("minimum 80%", 1),
        ]:
            response = self.search(query)
            self.assertEqual(response.data.get("count"), count, (query, response.data))

    def test_combined_sentence(self):
        result = self.search("I am a third-year engineering student with 85% marks and a family income of 1.5 lakh.")
        self.assertEqual(result.data["count"], 2)
        self.assertEqual(result.data["search_mode"], "structured")
        self.assertTrue(result.data["warnings"])
        self.assertEqual(self.search("Trust", filters={"min_amount": 51000}).data["count"], 0)
        self.assertEqual(self.search("below 50k", filters={"min_amount": 50000}).status_code, 400)
        self.assertEqual(self.search("deadline before 2027-01-01").data["count"], 0)

    @patch("scholarships.index_signals.worker.submit")
    def test_refresh_after_commit(self, submit):
        with self.captureOnCommitCallbacks(execute=True):
            self.award.save()
            self.award.course.clear()
            submit.assert_not_called()
        self.assertEqual(submit.call_count, 2)

    def test_pagination_and_fallback(self):
        self.assertEqual(self.search("engineering", page_size=1).data["next"], 2)
        self.assertEqual(self.search("engineering", page_size=1, page=2).data["previous"], 1)
        self.assertEqual(self.search("fees").data["search_mode"], "degraded")
        with patch("scholarships.nlp.language", side_effect=Unavailable):
            self.assertEqual(self.search("above 50k").status_code, 503)
            self.assertEqual(self.client.get("/api/scholarships/?search=Trust").data["count"], 1)

    @patch("scholarships.embeddings.encode", side_effect=vectors)
    def test_index(self, encode):
        self.assertEqual(embeddings.rebuild(), 3)
        self.assertEqual(embeddings.rebuild(), 0)
        self.assertEqual(self.search("fees").data["results"][0]["name"], "A")
        # Mock a semantic paraphrase with no lexical overlap.
        encode.side_effect = lambda texts: vectors(["fees"] * len(texts))
        self.assertEqual(self.search("tuition").data["results"][0]["name"], "A")
        self.assertEqual(self.search("fees below 40k").data["count"], 0)
        encode.side_effect = OSError
        self.assertEqual(self.search("fees").data["search_mode"], "degraded")
        self.award.description = "tuition"
        self.award.save()
        encode.side_effect = vectors
        self.assertEqual(self.search("tuition").data["search_mode"], "degraded")
        self.assertEqual(embeddings.rebuild(), 1)
        self.award.delete()
        self.assertEqual(embeddings.ScholarshipEmbedding.objects.count(), 2)


@skipUnless(os.getenv("SCHOLYX_REAL_MODELS"), "Opt-in local CPU integration")
class RealModels(SimpleTestCase):
    def test_inference(self):
        from .nlp import language
        self.assertEqual(language()("students")[0].lemma_, "student")
        vectors = embeddings.encode(["tuition support", "education fee assistance", "ocean waves"])
        self.assertEqual(vectors.shape, (3, 384))
        self.assertGreater(vectors[0] @ vectors[1], vectors[0] @ vectors[2])
