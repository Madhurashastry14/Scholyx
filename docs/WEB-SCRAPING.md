# Scholarship intake and review

## Source decision, 16 December 2026

Use live intake only for permitted local academic testing. [Robots.txt](https://www.buddy4study.com/robots.txt)
lists /media-url/* and /UID/* as disallowed. That file does not grant reuse rights.
The [terms](https://www.buddy4study.com/terms-and-conditions) limit use of services
and content to personal, non-commercial purposes and require written permission for
commercial use. Publishing to Scholyx falls outside the personal-use grant.
No public feed licensed for this use was verified. Use the
[partnership channel](https://www.buddy4study.com/become-a-partner) to request a
feed with written rights for collection, retention, summaries, attribution and publication.

Requests returned HTML for the homepage and terms. The terms HTML included Next.js
scripts and a heading. Playwright rendered the policy body. The homepage advertised
[/scholarships](https://www.buddy4study.com/scholarships) as the search target.
Public search identified [NIC](https://www.buddy4study.com/scholarship/nic-winter-internship)
and [Mitacs](https://www.buddy4study.com/scholarship/mitacs-globalink-research-internship-2027)
detail examples and a [programme page](https://www.buddy4study.com/page/buddy4study-scholarship-support-programme).
Requests returned no links in the initial listing. Chromium renders the listing.
The adapter looks for scholarship links inside Listing_categoriesCard elements,
deduplicates canonical paths and uses the enabled rc-pagination-next button if
needed. Only /scholarship/ detail paths are supported. Both supplied samples had
server-rendered headings, sibling sections and script#__NEXT_DATA__ with
props.pageProps.scholarship.scholarship. No downloaded pages are shipped.

Use a private local database. Source terms do not expressly authorize all
academic projects. Confirm that your use is covered before running. Publishing
Buddy4Study records is blocked by default, including via the file importer.
Only after securing applicable rights may a deployment set
BUDDY4STUDY_PUBLICATION_AUTHORIZED=1 and restart Django. Every publication still
requires administrator review. Both supplied examples were closed at inspection.

## Installation and operation

From backend, activate the project virtual environment and configure the existing
MySQL settings. Requests, BeautifulSoup4, lxml and Playwright are pinned.

```sh
python -m pip install -r requirements.txt
python -m playwright install chromium
python manage.py check
python manage.py migrate scraping
python manage.py scrape_scholarships --source buddy4study --limit 5 --dry-run
python manage.py scrape_scholarships --source buddy4study --limit 5
python manage.py scrape_scholarships --source buddy4study --url https://www.buddy4study.com/scholarship/nic-winter-internship --dry-run
python manage.py scrape_scholarships --source manual --file authorized.jsonl --dry-run
python manage.py scrape_scholarships --source manual --file authorized.jsonl --limit 10
python manage.py test scraping eligibility scholarships.tests --keepdb
```

Use a dedicated test database. No job runs on startup. The source slug identifies
the supplier. It does not confer permission. A live run defaults to and caps at
five details. A direct URL skips Chromium. The fetcher reads robots.txt first,
spaces page requests by four seconds (Django setting SCHOLARSHIP_REQUEST_DELAY,
minimum three), checks redirect targets and retries transient network and server
errors twice. Access restrictions and Retry-After stop the run. Observe any
specified wait before restarting. Browser scripts and assets load normally.
Dry runs need migrated tables for comparisons and never save proposals or run logs.

The adapter reads provider names, IDs and deadlines from page data, award summaries
from the Award heading, eligibility and documents from section siblings and
application URLs from labeled links. It leaves variable amounts, descriptions
and missing official sites for review. Only simple standalone criteria map
automatically. Check all eligibility text before approval. Do not publish
conditional requirements as flat thresholds or monthly stipends as total amounts.

The existing on-commit worker indexes approvals asynchronously. Enable
SCHOLYX_REAL_MODELS=1 to run the opt-in CPU integration test with locally cached
models. The test drains the worker before teardown and checks keyword and hybrid
search. Inspect the logged exception if indexing fails. After resolving it, run
`python manage.py rebuild_scholarship_embeddings` to repair stale vectors.

## Authorized manual input
Only supply independently verified, rights-cleared data. Exclude applicant information,
private URLs, credentials and unlicensed source text. The source URL becomes public.

Use UTF-8 JSON Lines, one object per line, maximum 64 KiB per line.
The default limit is ten lines, including malformed lines. Larger inputs need a
larger limit or separate files. This synthetic example illustrates the format.

```json
{"source_url":"https://example.org/award/2099","external_id":"example-2099","name":"Synthetic award 2099","provider":"Example","description":"Test fixture only","amount":"Rs. 50,000","deadline":"31 December 2099","minimum_percentage":"60%","category":["SC"],"required_documents":[{"name":"Proof","is_mandatory":true}]}
```

- Only source_url is mandatory for staging. Supply a stable external_id and distinct
  URLs and IDs per edition. Use an edition in the name where necessary.
- Publication needs name, provider, a concise description and a positive fixed amount.
  Verify deadline manually if missing. Past dates block activation. Relative
  official_website and application_url resolve against source_url.
- Use minimum_percentage, minimum_cgpa, maximum_family_income, minimum_age,
  maximum_age, gender, category, state, district, course, branch, year_of_study,
  pwd and minority. Use Scholyx lookup codes or exact names, preferably arrays.
  Populate existing catalog records first. Scheduled Caste and Scheduled Tribe map
  to SC and ST. Bachelor of Engineering maps to BE_BTECH. Confirm that this combined
  option is appropriate before publishing. Do not broaden a BE-only restriction.
- Dates accept ISO, day/month/year, day-month-year and day followed by English month
  and year. Amounts and income accept INR, Rs., ₹, lakh and crore. Ranges and
  conditional limits require review. CGPA is independent of percentage.
- Use any or unrestricted for explicitly unrestricted criteria. Omitted criteria
  are missing. Invalid or conditional values are ambiguous or unsupported.
  Free-form eligibility_text is for manual inspection only. Benefits (benefits),
  application_procedure and source status remain in the raw submission. Include
  permitted factual details in the corrected description when applicable.
- required_documents accepts names or objects with name, description and
  is_mandatory. The form supports up to 30 documents, with three extra rows.
  Supply larger sets in the input file.

## Storage and review

The command calls services/importer.py and services/normalizer.py. ScrapedScholarship
holds raw input, normalized values, warnings, review metadata and a production link.
A canonical URL digest is unique across sources. Source plus non-null external ID
is unique. Conflicting identities fail. Name/provider matches warn without merging.
An exact production name/provider match blocks duplicate publication. JSON hash
changes replace the staged proposal and clear its review, including notes. Keep
external audit records if historical versions are needed. Unchanged submissions
only refresh last seen. Missing rows never cause removal.

ScrapingRun records counts, times, status and up to 50 errors. Inspect it under
Django Admin. Invalid rows are logged by line and skipped. Corrections counts rows
with warnings. Dry runs compare each row against existing database state without
writing history or simulating earlier lines in the same batch.

1. Sign in to /admin/ as active staff with scraping.change_scrapedscholarship
   and scraping.review_scholarship, or as a superuser. Open Scraped scholarships.
2. Compare the source, original submission, normalized fields and warnings.
   For updates compare the linked award. The proposal replaces all fields and
   documents on approval. Reapply any previous manual corrections that still apply.
3. Correct the ordinary form fields and document rows. Blank eligibility values
   become unrestricted. Explain warning resolutions in notes and verify all criteria.
   If rules cannot be represented faithfully, choose Needs correction or Reject.
   These decisions store notes only. They do not apply edits or change published data.
4. Approve and publish calls services/approval.py. An atomic transaction locks the
   staging row, checks its revision, validates the Scholyx form and documents,
   saves the active scholarship with attribution, and synchronizes relationships.
   Updates keep the production ID and application links. The existing search index
   signals and APIs handle active records. No public endpoint reads staging.

## Extending intake

For another authorized provider, convert its licensed export into the input format
and use a distinct source slug. For live access first verify terms, domain,
redirect policy, rate limits and allowed retention. Inspect permitted samples,
then add a provider adapter using services/fetcher.py with timeouts, bounded retries,
Retry-After handling, delays and stop conditions. Test discovery, pagination,
redirects, HTTP failures and parsing offline before enabling any network command.
There is no automatic schedule.
