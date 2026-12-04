import json
import re
import zlib
import zipfile
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from student.models import Skill


MAX_RESUME_BYTES = 10 * 1024 * 1024
MAX_DOCUMENT_TEXT = 100_000
MAX_PDF_PAGES = 30
MAX_DOCX_XML_BYTES = 10 * 1024 * 1024
GITHUB_TIMEOUT_SECONDS = 3
GITHUB_RESPONSE_BYTES = 2 * 1024 * 1024
TOKEN_PATTERN = re.compile(r"[a-z0-9][a-z0-9+#.]*", re.IGNORECASE)
GITHUB_USERNAME_PATTERN = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37})\Z")

STOP_WORDS = {
    "a", "about", "after", "all", "also", "an", "and", "any", "are", "as",
    "at", "be", "because", "been", "before", "being", "between", "both",
    "build", "building", "by", "can", "candidate", "clear", "collaborate",
    "collaborating", "contribute", "create", "day", "design", "develop",
    "development", "do", "each", "engineer", "engineering", "ensure", "etc",
    "every", "for", "from", "good", "great", "help", "including", "into",
    "intern", "internship", "in", "is", "it", "its", "job", "looking",
    "make", "more", "new", "of", "on", "one", "opportunity", "our", "or",
    "other", "own", "product", "provide", "role", "seeking", "should",
    "strong", "such", "support", "team", "that", "the", "their", "these",
    "this", "those", "to", "use", "using", "we", "well", "what", "when",
    "which", "who", "will", "with", "work", "working", "you", "your",
}


def _extract_docx_text(file_object):
    with zipfile.ZipFile(file_object) as document:
        info = document.getinfo("word/document.xml")
        if info.file_size > MAX_DOCX_XML_BYTES:
            return ""
        xml = document.read(info)
    root = ElementTree.fromstring(xml)
    text = " ".join(
        node.text or ""
        for node in root.iter(
            "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"
        )
    )
    return text[:MAX_DOCUMENT_TEXT]


def extract_resume_text(student):
    resume = student.resume
    if not resume:
        return "not_uploaded", ""
    try:
        if resume.size > MAX_RESUME_BYTES:
            return "too_large", ""
        suffix = Path(resume.name).suffix.lower()
        if suffix not in {".pdf", ".docx"}:
            return "unsupported_format", ""
        resume.open("rb")
        try:
            if suffix == ".pdf":
                reader = PdfReader(resume.file, strict=False)
                if reader.is_encrypted:
                    return "password_protected", ""
                parts = []
                char_count = 0
                for page in reader.pages[:MAX_PDF_PAGES]:
                    part = page.extract_text() or ""
                    parts.append(part[:MAX_DOCUMENT_TEXT - char_count])
                    char_count += len(part)
                    if char_count >= MAX_DOCUMENT_TEXT:
                        break
                text = "\n".join(parts)
            else:
                text = _extract_docx_text(resume.file)
        finally:
            resume.close()
    except (
        OSError,
        EOFError,
        ValueError,
        PdfReadError,
        zipfile.BadZipFile,
        zlib.error,
        KeyError,
        ElementTree.ParseError,
        RuntimeError,
    ):
        return "unreadable", ""
    if not text.strip():
        return "no_text", ""
    return "available", text


def _github_profile_text(profile_url):
    if not profile_url:
        return "not_provided", "", 0
    parsed = urlparse(profile_url)
    path_parts = [part for part in parsed.path.split("/") if part]
    if (
        parsed.scheme not in {"http", "https"}
        or parsed.hostname not in {"github.com", "www.github.com"}
        or not path_parts
        or not GITHUB_USERNAME_PATTERN.fullmatch(path_parts[0])
    ):
        return "invalid_url", "", 0

    username = path_parts[0]
    request = Request(
        f"https://api.github.com/users/{username}/repos?sort=updated&per_page=100",
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "Startly-Resume-Matcher",
        },
    )
    try:
        with urlopen(request, timeout=GITHUB_TIMEOUT_SECONDS) as response:
            payload = response.read(GITHUB_RESPONSE_BYTES + 1)
            if response.status != 200 or len(payload) > GITHUB_RESPONSE_BYTES:
                return "inaccessible", "", 0
        repositories = json.loads(payload)
    except (
        HTTPError,
        URLError,
        TimeoutError,
        OSError,
        json.JSONDecodeError,
        UnicodeDecodeError,
    ):
        return "inaccessible", "", 0

    if not isinstance(repositories, list):
        return "inaccessible", "", 0
    fragments = []
    for repository in repositories:
        if not isinstance(repository, dict) or repository.get("fork"):
            continue
        fragments.extend(
            str(value)
            for value in (
                repository.get("name"),
                repository.get("description"),
                repository.get("language"),
                " ".join(repository.get("topics") or []),
            )
            if value
        )
    return "available", " ".join(fragments)[:MAX_DOCUMENT_TEXT], len(repositories)


def _normalise_text(text):
    return " ".join(TOKEN_PATTERN.findall((text or "").lower()))


def _contains_term(text, term):
    normalised_text = _normalise_text(text)
    normalised_term = _normalise_text(term)
    if not normalised_text or not normalised_term:
        return False
    return re.search(
        rf"(?<![a-z0-9]){re.escape(normalised_term)}(?![a-z0-9])",
        normalised_text,
    ) is not None


def _description_keywords(text):
    return list(dict.fromkeys(
        token
        for token in TOKEN_PATTERN.findall((text or "").lower())
        if len(token) > 2 and token not in STOP_WORDS and not token.isdigit()
    ))[:30]


def calculate_student_job_match(job, student):
    resume_status, resume_text = extract_resume_text(student)
    github_status, github_text, github_repo_count = _github_profile_text(
        student.github_url
    )
    profile_text = " ".join(
        [
            student.bio,
            student.course,
            student.college,
            " ".join(student.projects.values_list("title", flat=True)),
        ]
    )
    listed_skills = list(
        student.student_skills.select_related("skill").values_list(
            "skill__name", flat=True
        )
    )
    available_text = " ".join(
        [profile_text, " ".join(listed_skills), resume_text, github_text]
    )
    job_text = f"{job.title} {job.description}"
    required_skills = list(
        job.job_skills.select_related("skill").values_list(
            "skill__name", flat=True
        )
    )
    description_skills = [
        skill_name
        for skill_name in Skill.objects.order_by("name").values_list("name", flat=True)
        if _contains_term(job_text, skill_name)
        and skill_name.casefold() not in {name.casefold() for name in required_skills}
    ]
    description_terms = description_skills or _description_keywords(job.description)

    matched_required = [
        skill for skill in required_skills if _contains_term(available_text, skill)
    ]
    matched_description = [
        term for term in description_terms if _contains_term(available_text, term)
    ]
    missing_required = [
        skill for skill in required_skills if skill not in matched_required
    ]

    weighted_scores = []
    if required_skills:
        weighted_scores.append((0.75, len(matched_required) / len(required_skills)))
    if description_terms:
        weighted_scores.append(
            (0.25, len(matched_description) / len(description_terms))
        )
    if weighted_scores:
        total_weight = sum(weight for weight, _ in weighted_scores)
        score = round(
            10 * sum(weight * value for weight, value in weighted_scores) / total_weight,
            1,
        )
    else:
        score = 0

    matched_terms = list(dict.fromkeys(matched_required + matched_description))
    return {
        "job_id": job.id,
        "job_title": job.title,
        "student_id": student.id,
        "score": score,
        "matched_skills": matched_terms[:5],
        "missing_skills": missing_required[:5],
        "required_skills_count": len(required_skills),
        "description_keywords_count": len(description_terms),
        "sources": {
            "profile": "available",
            "listed_skills": len(listed_skills),
            "resume": resume_status,
            "github": github_status,
            "github_repositories": github_repo_count,
        },
        "message": (
            "No job skills or useful description keywords are available to compare."
            if not weighted_scores
            else ""
        ),
    }
