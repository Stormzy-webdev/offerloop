"""Find the link to a job page in pasted advert text. Pure code, no Claude."""

from __future__ import annotations

import re

_URL = re.compile(r"https?://[^\s<>\"')\]]+", re.IGNORECASE)

# Hosts and paths that look like a job page. A careers page is any URL with a
# "careers", "jobs" or "vacanc" path part, or one of the well known job sites.
_JOB_SITES = ("linkedin.com/jobs", "pnet.co.za", "indeed.com", "careers24.com", "glassdoor.com", "jobmail.co.za",
              "greenhouse.io", "lever.co", "workable.com", "smartrecruiters.com", "bamboohr.com", "myworkdayjobs.com")
_JOB_PATH = re.compile(r"/(careers?|jobs?|vacanc\w*|positions?|openings?)(/|$|\?)", re.IGNORECASE)


def is_web_link(url: str) -> bool:
    """Only plain http(s) links are kept, so a link can never run script when clicked."""
    return bool(re.fullmatch(r"https?://[^\s]+", url.strip(), flags=re.IGNORECASE))


def find_advert_link(text: str) -> str:
    """The first link in the text that looks like a job page, or "" if there is none."""
    for match in _URL.finditer(text):
        url = match.group(0).rstrip(".,;:!?")
        lowered = url.lower()
        if any(site in lowered for site in _JOB_SITES) or _JOB_PATH.search(lowered):
            return url
    return ""
