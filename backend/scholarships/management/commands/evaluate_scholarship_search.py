"""Read-only benchmark of the reviewed local catalog. Never seed production data."""
import json
from statistics import mean
from time import perf_counter

from django.core.management.base import BaseCommand, CommandError
from rest_framework.test import APIRequestFactory

from scholarships.models import Scholarship
from scholarships.views import NaturalSearchView, ScholarshipListView

# Query, relevant IDs, expected interpreted labels (None means clarify).
CASES = [
    ("financial help for poor engineering students", {5, 8}, {"course": "B.E./B.Tech"}),
    ("HDFC Bank", {5, 6, 7}, {"provider": "HDFC Bank"}),
    ("engineering scholarships offering at least 50k", {5, 8, 20},
     {"course": "B.E./B.Tech", "amount": [["gte", 50000]]}),
    ("more than Rs. 26000", {5, 8, 20}, {"amount": [["gt", 26000]]}),
    ("assistance for children of commercial vehicle drivers", {16, 17}, {}),
    ("above 2 lakh", set(), {"amount": [["gt", 200000]]}),
    ("not engineering", set(), None),
]


class BenchmarkSearch(NaturalSearchView):
    throttle_classes = []


class Command(BaseCommand):
    help = "Compare standard and hybrid search on the documented catalog snapshot."

    def handle(self, *args, **options):
        if set(Scholarship.objects.filter(status="active").values_list("pk", flat=True)) != set(range(5, 21)) | {22}:
            raise CommandError("Catalog IDs changed. Review CASES before measuring.")
        factory = APIRequestFactory()
        for name, view in (("standard", ScholarshipListView), ("hybrid", BenchmarkSearch)):
            results = []
            tp = fp = fn = 0
            times = []
            for query, relevant, expected in [CASES[0]] + CASES:
                req = (factory.get("/", {"search": query}, HTTP_HOST="localhost") if name == "standard"
                       else factory.post("/", {"query": query}, format="json", HTTP_HOST="localhost"))
                start = perf_counter()
                response = view.as_view()(req)
                response.render()
                times.append((perf_counter()-start)*1000)
                if len(times) == 1:
                    continue
                if expected is None:
                    self.stdout.write(f"{name} clarification HTTP {response.status_code}")
                    continue
                if response.status_code != 200 or response.data.get("search_mode") == "degraded":
                    raise CommandError(f"Unexpected response for benchmark case {len(times)-1}")
                data = json.loads(response.content)
                ids = [r["id"] for r in data["results"][:3]]
                if relevant:
                    hits = [i for i, pk in enumerate(ids, 1) if pk in relevant]
                    results.append((len(hits)/3, len(hits)/len(relevant), 1/hits[0] if hits else 0))
                else:
                    self.stdout.write(f"{name} empty correct={data['count']==0}")
                actual = data.get("interpreted_filters", {})
                correct = sum(k in actual and actual[k] == v for k, v in expected.items())
                tp += correct
                fp += len(actual)-correct
                fn += len(expected)-correct
            p, r, mrr = map(mean, zip(*results))
            self.stdout.write(f"{name} P@3={p:.3f} R@3={r:.3f} MRR@3={mrr:.3f} "
                              f"first={times[0]:.1f}ms repeat={times[1]:.1f}ms warm mean={mean(times[1:]):.1f}ms")
            if name == "hybrid":
                self.stdout.write(f"fields P={tp/max(tp+fp,1):.3f} R={tp/max(tp+fn,1):.3f} "
                                  f"F1={2*tp/max(2*tp+fp+fn,1):.3f}")
