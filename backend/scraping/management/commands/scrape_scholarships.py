import json
import logging
import time
from contextlib import nullcontext
from itertools import islice
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_slug
from django.utils import timezone

from scholarships.admin_import import MAX_JSON_BYTES, reject_constant, unique_keys
from scraping.models import ScrapingRun
from scraping.services.importer import stage
from scraping.scrapers.buddy4study import Buddy4Study, detail_url
from scraping.services.fetcher import StopSource

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Stage authorized JSON Lines or inspect up to five public Buddy4Study awards locally."

    def add_arguments(self, parser):
        parser.add_argument("--source", required=True)
        parser.add_argument("--file", type=Path)
        parser.add_argument("--limit", type=int)
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument("--url")

    def handle(self, *args, **options):
        source = options["source"].lower()
        try:
            validate_slug(source)
        except ValidationError as exc:
            raise CommandError("Invalid source slug") from exc
        live = not options["file"]
        limit = options["limit"] if options["limit"] is not None else (5 if live else 10)
        if len(source) > 80 or limit < 1:
            raise CommandError("Use a source up to 80 characters and a positive limit.")
        if (live and source != "buddy4study") or (not live and options["url"]):
            raise CommandError("Use --file for manual imports or --source buddy4study for live URLs.")
        if live and limit > 5:
            raise CommandError("Academic runs are limited to five details.")
        if options["url"]:
            try:
                detail_url(options["url"])
            except StopSource as exc:
                raise CommandError(str(exc)) from exc
        dry = options["dry_run"]
        start = time.monotonic()
        run = ScrapingRun(source=source)
        if not dry:
            run.save()
        errors = []
        run.status = run.Status.FAILED
        try:
            if live:
                scraper = Buddy4Study()
                urls = [options["url"]] if options["url"] else scraper.discover(limit)
                source_stream = nullcontext(urls)
            else:
                source_stream = options["file"].open("rb")
            with source_stream as stream:
                for number, line in enumerate(islice(stream, limit), 1):
                    run.discovered += 1
                    try:
                        if live:
                            raw = scraper.fetch(line)
                            self.stdout.write(f"{line} - {', '.join(sorted(raw))}")
                        else:
                            if len(line) > MAX_JSON_BYTES:
                                raise ValueError("Oversized record")
                            raw = json.loads(line.decode("utf-8-sig"), parse_constant=reject_constant,
                                             object_pairs_hook=unique_keys)
                        action, warnings = stage(source, raw, dry)
                    except StopSource:
                        raise
                    except Exception as exc:
                        run.failed += 1
                        reason = exc.messages[0] if isinstance(exc, ValidationError) else type(exc).__name__
                        errors.append(f"Line {number}: {reason}")
                        logger.warning("source=%s line=%d error=%s", source, number, reason)
                        continue
                    run.processed += 1
                    setattr(run, action, getattr(run, action) + 1)
                    run.corrections += int(warnings)
            if not run.discovered:
                errors.append("Empty input")
            elif run.processed:
                run.status = run.Status.PARTIAL if errors else run.Status.SUCCESS
        except Exception as exc:
            run.failed += 1
            if run.processed:
                run.status = run.Status.PARTIAL
            reason = str(exc) if isinstance(exc, StopSource) else f"{type(exc).__name__}: {str(exc)[:200]}"
            errors.append(reason)
            logger.error("source=%s stopped=%s", source, reason)
            raise CommandError(reason) from exc
        finally:
            run.completed = timezone.now()
            run.error_summary = "\n".join(errors[:50])
            if not dry:
                run.save()
            fields = ("discovered", "processed", "created", "updated", "skipped", "corrections", "failed")
            counts = " ".join(f"{field}={getattr(run, field)}" for field in fields)
            prefix = "Dry run (projected) " if dry else ""
            self.stdout.write(f"{prefix}{run.status} {counts} elapsed={time.monotonic()-start:.2f}s")
        if run.status == run.Status.FAILED:
            raise CommandError("No usable records")
