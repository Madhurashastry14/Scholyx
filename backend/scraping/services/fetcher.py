import time
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import requests
from django.conf import settings


class StopSource(Exception):
    """End this run on access restrictions or incompatible source markup."""


class Fetcher:
    agent = "ScholyxAcademic/1.0"

    def __init__(self, origin):
        self.origin = origin
        self.delay = max(3, float(getattr(settings, "SCHOLARSHIP_REQUEST_DELAY", 4)))
        self.last = None
        self.robots = RobotFileParser()
        response = self.request(origin + "/robots.txt")
        if response.status_code != 200 or "user-agent:" not in response.text.lower():
            raise StopSource("Unable to verify robots.txt")
        self.robots.parse(response.text.splitlines())
        self.delay = max(self.delay, self.robots.crawl_delay(self.agent) or 0)

    def allowed(self, url):
        parts = urlsplit(url)
        return (f"{parts.scheme}://{parts.netloc}" == self.origin
                and self.robots.can_fetch(self.agent, url))

    def wait(self):
        if self.last is not None:
            time.sleep(max(0, self.last + self.delay - time.monotonic()))
        self.last = time.monotonic()

    def request(self, url):
        for attempt in range(3):
            self.wait()
            try:
                response = requests.get(url, timeout=(8, 20), allow_redirects=False,
                                        headers={"User-Agent": self.agent})
            except (requests.ConnectionError, requests.Timeout):
                if attempt == 2:
                    raise
            else:
                if response.status_code in (401, 403, 429, 451) or "Retry-After" in response.headers:
                    retry = response.headers.get("Retry-After", "unspecified")
                    raise StopSource(f"HTTP {response.status_code}, stop. Retry-After {retry}")
                if response.status_code < 500 or attempt == 2:
                    response.raise_for_status()
                    return response
            time.sleep(2 ** attempt)

    def html(self, url, validate):
        for _ in range(4):
            validate(url)
            if not self.allowed(url):
                raise StopSource("Blocked by robots.txt or source policy")
            response = self.request(url)
            if response.is_redirect:
                url = urljoin(url, response.headers["Location"])
                continue
            if response.status_code != 200:
                raise StopSource("Unexpected response")
            return url, response.content
        raise StopSource("Too many redirects")
