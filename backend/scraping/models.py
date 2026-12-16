from django.conf import settings
from django.db import models


class ScrapedScholarship(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING"
        APPROVED = "APPROVED"
        REJECTED = "REJECTED"
        NEEDS_CORRECTION = "NEEDS_CORRECTION"

    source = models.SlugField(max_length=80)
    source_url = models.URLField(max_length=2048)
    url_hash = models.CharField(max_length=64, unique=True)
    external_id = models.CharField(max_length=180, null=True, blank=True)
    name = models.CharField(max_length=255)
    provider = models.CharField(max_length=255)
    identity_hash = models.CharField(max_length=64, db_index=True)
    raw_data = models.JSONField()
    normalized_data = models.JSONField()
    warnings = models.JSONField(default=list)
    content_hash = models.CharField(max_length=64)
    status = models.CharField(max_length=20, choices=Status, default=Status.PENDING, editable=False)
    first_scraped = models.DateTimeField(auto_now_add=True)
    last_scraped = models.DateTimeField(auto_now=True, db_index=True)
    reviewed_at = models.DateTimeField(null=True, editable=False)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    notes = models.TextField(blank=True)
    published = models.OneToOneField("scholarships.Scholarship", null=True, on_delete=models.PROTECT)
    revision = models.PositiveIntegerField(default=1)

    class Meta:
        permissions = [("review_scholarship", "Can decide scholarship submissions")]
        constraints = [
            models.UniqueConstraint(fields=["source", "external_id"], name="unique_provider_id"),
        ]
        indexes = [models.Index(fields=["status", "source"])]

    def __str__(self):
        return self.name or self.source_url


class ScrapingRun(models.Model):
    class Status(models.TextChoices):
        RUNNING = "RUNNING"
        SUCCESS = "SUCCESS"
        PARTIAL = "PARTIAL"
        FAILED = "FAILED"

    source = models.SlugField(max_length=80, db_index=True)
    started = models.DateTimeField(auto_now_add=True)
    completed = models.DateTimeField(null=True)
    status = models.CharField(max_length=12, choices=Status, default=Status.RUNNING)
    discovered = models.PositiveIntegerField(default=0)
    processed = models.PositiveIntegerField(default=0)
    created = models.PositiveIntegerField(default=0)
    updated = models.PositiveIntegerField(default=0)
    skipped = models.PositiveIntegerField(default=0)
    corrections = models.PositiveIntegerField(default=0)
    failed = models.PositiveIntegerField(default=0)
    error_summary = models.TextField(blank=True)

    def __str__(self):
        return f"{self.source} ({self.status})"
