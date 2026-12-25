"""Pure text rules shared by query understanding and job-ad ingestion.

Everything here is deterministic and dependency-free so it is easy to test and
easy to mirror in the browser demo (see `frontend/engine.js`).
"""

from __future__ import annotations

import re
from typing import Final, Optional

# canonical name -> regex. Word boundaries matter: "go" must not match "good",
# and "java" must not match "javascript".
TECH_PATTERNS: Final[dict[str, str]] = {
    "Python": r"\bpython\b",
    "TypeScript": r"\btypescript\b",
    "JavaScript": r"\bjavascript\b",
    "Java": r"\bjava\b(?!\s*script)",
    "Go": r"\bgolang\b|\bGo\b(?=\s*(?:,|/|\)|\.|\n|$|language|and\b|or\b))",
    "Rust": r"\brust\b",
    "C#": r"\bc#|\bcsharp\b",
    ".NET": r"\.net\b|\bdotnet\b",
    "C++": r"\bc\+\+",
    "PHP": r"\bphp\b",
    "Ruby": r"\bruby\b",
    "Kotlin": r"\bkotlin\b",
    "Swift": r"\bswift\b",
    "React": r"\breact(?:\.?js)?\b",
    "Angular": r"\bangular\b",
    "Vue": r"\bvue(?:\.?js)?\b",
    "Next.js": r"\bnext\.?js\b",
    "Node.js": r"\bnode(?:\.?js)?\b",
    "Django": r"\bdjango\b",
    "FastAPI": r"\bfastapi\b",
    "Flask": r"\bflask\b",
    "Spring": r"\bspring(?:\s?boot)?\b",
    "Kafka": r"\bkafka\b",
    "Kubernetes": r"\bkubernetes\b|\bk8s\b",
    "Docker": r"\bdocker\b",
    "Terraform": r"\bterraform\b",
    "AWS": r"\baws\b|\bamazon web services\b",
    "Azure": r"\bazure\b",
    "GCP": r"\bgcp\b|\bgoogle cloud\b",
    "PostgreSQL": r"\bpostgres(?:ql)?\b",
    "MySQL": r"\bmysql\b",
    "MongoDB": r"\bmongo(?:db)?\b",
    "Redis": r"\bredis\b",
    "GraphQL": r"\bgraphql\b",
    "SQL": r"\bsql\b",
    "SQL Server": r"\bsql server\b|\bmssql\b|\bmicrosoft sql\b",
    "DynamoDB": r"\bdynamodb\b",
    "Snowflake": r"\bsnowflake\b",
    "Supabase": r"\bsupabase\b",
    "Git": r"\bgit(?:hub|lab)?\b",
    "CI/CD": r"\bci\s?/\s?cd\b|\bcontinuous integration\b|\bgithub actions\b|\bjenkins\b|\bcircleci\b",
    "REST APIs": r"\brest(?:ful)?\b(?=[^.\n]{0,24}\bapis?\b)|\bapi (?:design|development)\b",
    "Microservices": r"\bmicro-?services?\b",
    "Automated testing": r"\b(?:unit|integration|automated|functional) test\w*|\btest automation\b|\bpytest\b|\bjest\b|\bselenium\b|\bcypress\b",
    "Agile": r"\bagile\b|\bscrum\b|\bkanban\b",
    "Linux": r"\blinux\b|\bunix\b",
    "Express": r"\bexpress(?:\.?js)?\b(?!ion)(?=\s*[,.;)\n]|\s+(?:and|api|server|backend)|$)",
    "HTML/CSS": r"\bhtml5?\b|\bcss3?\b|\btailwind\b",
    "Monitoring": r"\bobservability\b|\bdatadog\b|\bprometheus\b|\bgrafana\b|\bsentry\b",
    "Machine learning": r"\bmachine learning\b|\bpytorch\b|\btensorflow\b",
    "LLMs": r"\bllms?\b|\blarge language models?\b|\bgenerative ai\b|\bgen ?ai\b",
}

INDUSTRY_PATTERNS: Final[dict[str, str]] = {
    "energy": r"\brenewables?\b|\bsolar\b|\belectricity\b|\bbatter(?:y|ies)\b|\bclean energy\b|\benergy\b(?!\s+(?:and|to)\b)|\bev charg\w+",
    "defence": r"\bdefen[cs]e (?:force|industry|sector|capabilit\w+|project\w*|and)\b|\bdefen[cs]e\b(?!\s+in\b)|\bmilitary\b",
    "finance": r"\bfintech\b|\bfinance\b|\bfinancial services\b|\bbank(?:ing|s)?\b|\blending\b|\btrading\b",
    "health": r"\bhealth ?tech\b|\bhealth ?care\b|\bmedical\b|\bclinical\b",
    "education": r"\bedtech\b|\beducation(?:al)? (?:technology|sector|provider\w*)\b|\bstudent management\b",
    "e-commerce": r"\be-?commerce\b|\bcheckout\b|\bonline retail\b",
    "mining": r"\bmining\b",
}

CITIES: Final[dict[str, str]] = {
    "melbourne": "Melbourne",
    "sydney": "Sydney",
    "brisbane": "Brisbane",
    "perth": "Perth",
    "adelaide": "Adelaide",
    "canberra": "Canberra",
    "hobart": "Hobart",
    "darwin": "Darwin",
}
STATE_CITY: Final[dict[str, str]] = {
    "VIC": "Melbourne",
    "NSW": "Sydney",
    "QLD": "Brisbane",
    "WA": "Perth",
    "SA": "Adelaide",
    "ACT": "Canberra",
    "TAS": "Hobart",
    "NT": "Darwin",
}

LEVELS: Final[list[str]] = ["graduate", "junior", "mid", "senior"]

_CITIZEN = re.compile(
    r"australian citizens?\b(?! or permanent| and permanent|/)(?!.{0,60}perm)"
    r"|(?:must|need to) (?:be|hold) (?:an )?australian citizen"
    r"|(?:nv1|nv2|baseline|security) clearance"
    r"|hold (?:an? )?(?:australian )?(?:defence )?clearance",
    re.I | re.S,
)
_YEARS = re.compile(r"(\d{1,2})\s*(?:\+|plus)?\s*(?:[-–to]+\s*\d{1,2}\s*)?\+?\s*years?", re.I)


def find_tech(text: str) -> list[str]:
    out: list[str] = []
    for name, pattern in TECH_PATTERNS.items():
        # "Go" is case-sensitive; everything else is not.
        flags = 0 if name == "Go" else re.I
        if re.search(pattern, text, flags) or (name == "Go" and re.search(r"\bgolang\b", text, re.I)):
            out.append(name)
    return out


def find_industries(text: str) -> list[str]:
    return [k for k, p in INDUSTRY_PATTERNS.items() if re.search(p, text, re.I)]


def find_cities(text: str) -> list[str]:
    low = text.lower()
    return [v for k, v in CITIES.items() if re.search(rf"\b{k}\b", low)]


def job_city(location: str) -> Optional[str]:
    """'Box Hill VIC' -> 'Melbourne', 'Remote' -> None."""

    named = find_cities(location)
    if named:
        return named[0]
    m = re.search(r"\b(VIC|NSW|QLD|WA|SA|ACT|TAS|NT)\b", location)
    return STATE_CITY[m.group(1)] if m else None


def years_required(text: str) -> Optional[int]:
    """Smallest plausible 'N years' figure that is about experience."""

    vals = []
    for m in _YEARS.finditer(text):
        around = text[max(0, m.start() - 60) : m.end() + 60].lower()
        n = int(m.group(1))
        if re.search(r"\bexp(?:erience)?\b", around) and 0 < n <= 15:
            vals.append(n)
    return min(vals) if vals else None


def job_level(title: str, description: str) -> str:
    t = title.lower()
    if re.search(r"\bgrad(?:uate|udate)?s?\b|\bintern(?:ship)?\b|\bundergraduate\b", t):
        return "graduate"
    if re.search(r"\b(senior|sr|lead|principal|staff|head|manager)\b", t):
        return "senior"
    if re.search(r"\b(junior|jr|entry|associate)\b", t):
        return "junior"
    yrs = years_required(description)
    if yrs is None:
        return "mid"
    return "junior" if yrs <= 2 else "mid" if yrs <= 4 else "senior"


def job_work_mode(location: str, description: str) -> str:
    if re.search(r"\bremote\b", location, re.I) or re.search(
        r"\b(?:fully|100%) remote\b|\bremote[- ]first\b|\bwork from anywhere\b", description, re.I
    ):
        return "remote"
    if re.search(
        r"\bhybrid (?:work|role|model|arrangement|environment|flex|office|team|position|setup)\w*|\bhybrid\b(?=[^.\n]{0,40}\b(?:days?|office|home)\b)"
        r"|\bwork(?:ing)? from home\b|\bwfh\b|\bflexible work(?:ing)?\b",
        description,
        re.I,
    ):
        return "hybrid"
    return "unstated"


def citizens_only(text: str) -> bool:
    return bool(_CITIZEN.search(text))


# --------------------------------------------------------------------------- #
# Query understanding
# --------------------------------------------------------------------------- #

NEGATION: Final[str] = (
    r"\b(?:avoid(?:ing)?|no|not|without|except|excluding|don'?t want|nothing in)\s+"
    r"((?:(?!\bbut\b|\bwith\b|\bi'?m\b)[^,.;\n])+)"
)
QUERY_LEVELS: Final[list[tuple[str, str]]] = [
    (r"\bgrad(?:uate)?\b|\bintern(?:ship)?\b|\bentry[- ]level\b|\bfinal[- ]year\b", "graduate"),
    (r"\bjunior\b|\bjr\b", "junior"),
    (r"\bmid(?:[- ]level)?\b|\bintermediate\b", "mid"),
    (r"\bsenior\b|\blead\b|\bprincipal\b|\bstaff engineer\b", "senior"),
]
QUERY_REMOTE: Final[str] = r"\bremote\b|\bfrom home\b|\bwfh\b"
QUERY_HYBRID: Final[str] = r"\bhybrid\b|\bdays?\b[^,.]{0,20}\b(?:remote|home)\b|\bsome\b[^,.]{0,12}\bremote\b"
QUERY_NON_CITIZEN: Final[str] = (
    r"\bnot (?:an? )?(?:australian )?citizen\b|\bnon[- ]citizen\b|\bvisa\b|\bno (?:security )?clearance\b"
)
QUERY_INDUSTRIES: Final[dict[str, str]] = {
    "energy": r"\benergy\b|\brenewables?\b|\bsolar\b|\bclimate\b|\bclean ?tech\b",
    "defence": r"\bdefen[cs]e\b|\bmilitary\b|\bweapons?\b",
    "finance": r"\bfinance\b|\bfintech\b|\bfinancial\b|\bbank(?:ing|s)?\b|\btrading\b",
    "health": r"\bhealth\s?(?:tech|care)?\b|\bmedical\b",
    "education": r"\beducation\b|\bed ?tech\b",
    "e-commerce": r"\be-?commerce\b|\bretail\b|\bonline (?:shop|store)s?\b",
    "mining": r"\bmining\b",
}


def parse_query(text: str) -> dict:
    """Turn a plain-English request into structured search criteria."""

    text = text.replace("\u2019", "'")
    non_citizen = bool(re.search(QUERY_NON_CITIZEN, text, re.I))
    negated = " ; ".join(m.group(1) for m in re.finditer(NEGATION, text, re.I))
    wanted = re.sub(NEGATION, " ", text, flags=re.I)

    def industries(part: str) -> list[str]:
        return [k for k, p in QUERY_INDUSTRIES.items() if re.search(p, part, re.I)]

    mode = None
    if re.search(QUERY_HYBRID, wanted, re.I):
        mode = "hybrid"
    elif re.search(QUERY_REMOTE, wanted, re.I):
        mode = "remote"
    avoid = [lv for p, lv in QUERY_LEVELS if re.search(p, negated, re.I)]
    levels = [lv for p, lv in QUERY_LEVELS if re.search(p, wanted, re.I)]
    if set(levels) & {"graduate", "junior"}:  # both mean "at the start of a career"
        levels = [lv for lv in LEVELS if (lv in levels or lv in ("graduate", "junior")) and lv not in avoid]
    return {
        "levels": levels,
        "tech": find_tech(wanted),
        "cities": find_cities(wanted),
        "mode": mode,
        "industries": industries(wanted),
        "avoid_industries": industries(negated),
        "avoid_tech": find_tech(negated),
        "avoid_levels": avoid,
        "hide_citizens_only": non_citizen,
    }


# --------------------------------------------------------------------------- #
# Ranking
# --------------------------------------------------------------------------- #

WEIGHTS: Final[dict[str, float]] = {
    "meaning": 0.40,
    "skills": 0.20,
    "level": 0.20,
    "industry": 0.12,
    "mode": 0.08,
}
LEVEL_FIT: Final[list[float]] = [1.0, 0.6, 0.15, 0.0]


def level_unstated(job: dict) -> bool:
    """'mid' is also the guess when neither the title nor the ad gives any clue."""

    return job["level"] == "mid" and job.get("years") is None


def wrong_level(job: dict, want: dict) -> bool:
    return bool(want["levels"]) and job["level"] not in want["levels"]


def is_excluded(job: dict, want: dict) -> bool:
    """Hard rules: wrong city, something the person said to avoid, or citizens-only."""

    if want["cities"] and job["mode"] != "remote" and job["city"] not in want["cities"]:
        return True
    if want["hide_citizens_only"] and job["citizens_only"]:
        return True
    if set(want["avoid_industries"]) & set(job["industries"]):
        return True
    if job["level"] in want["avoid_levels"]:
        return True
    title_tech = set(find_tech(job["title"]))
    return bool(set(want["avoid_tech"]) & title_tech)


def score_job(job: dict, want: dict, similarity: float) -> dict:
    """Weighted average over only the things the person actually asked for."""

    parts = {"meaning": max(0.0, min(1.0, (similarity - 0.10) / 0.50))}
    if want["tech"]:
        parts["skills"] = len(set(want["tech"]) & set(job["tech"])) / len(want["tech"])
    if want["levels"]:
        gap = min(abs(LEVELS.index(job["level"]) - LEVELS.index(lv)) for lv in want["levels"])
        parts["level"] = LEVEL_FIT[gap]
    if want["industries"]:
        parts["industry"] = 1.0 if set(want["industries"]) & set(job["industries"]) else 0.0
    if want["mode"]:
        fit = {"remote": {"remote": 1.0, "hybrid": 0.5}, "hybrid": {"remote": 1.0, "hybrid": 1.0}}
        parts["mode"] = fit[want["mode"]].get(job["mode"], 0.3)
    total = sum(WEIGHTS[k] for k in parts)
    score = sum(WEIGHTS[k] * v for k, v in parts.items()) / total
    return {"score": round(score, 4), "parts": {k: round(v, 3) for k, v in parts.items()}}


def explain(job: dict, want: dict, parts: dict) -> dict:
    """Plain-English reasons for and against, built only from facts in the ad."""

    good: list[str] = []
    check: list[str] = []
    hits = [t for t in want["tech"] if t in job["tech"]]
    miss = [t for t in want["tech"] if t not in job["tech"]]
    if hits:
        good.append("asks for " + ", ".join(hits))
    if miss:
        check.append("ad doesn't mention " + ", ".join(miss))
    if "level" in parts:
        if parts["level"] == 1.0:
            good.append(f"{job['level']} level")
        elif level_unstated(job):
            check.append("ad doesn't say how much experience it wants")
        else:
            check.append(f"looks like a {job['level']}-level role")
        if job.get("years") and set(want["levels"]) & {"graduate", "junior"}:
            check.append(f"asks for {job['years']} {'year' if job['years'] == 1 else 'years'} of experience")
    if want["cities"]:
        if job["city"] in want["cities"]:
            good.append(f"in {job['city']}")
        elif job["mode"] == "remote":
            good.append("remote, so location is open")
    if want["mode"]:
        if job["mode"] in ("remote", "hybrid"):
            good.append(f"{job['mode']} work")
        else:
            check.append("ad doesn't say if you can work from home")
    ind = [i for i in want["industries"] if i in job["industries"]]
    if ind:
        good.append(", ".join(ind) + " sector")
    if parts["meaning"] >= 0.6:
        good.append("very close to what you described")
    if job["citizens_only"]:
        check.append("citizens or security clearance only")
    return {"good": good, "check": check}
