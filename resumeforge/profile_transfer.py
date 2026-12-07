"""Convert an exported JobPilot profile into ResumeForge's source schema locally."""
from __future__ import annotations

import hashlib
import json

from .models import Profile


def _string(value):
    if not isinstance(value, str):
        raise ValueError("Profile text fields must be strings.")
    return value.strip()


def _list(value):
    if not isinstance(value, list):
        raise ValueError("Profile list fields must be arrays.")
    return value


def _object(value):
    if not isinstance(value, dict):
        raise ValueError("Profile entries must be objects.")
    return value


def _joined(value):
    if isinstance(value, str):
        return value.strip()
    return ", ".join(_string(item) for item in _list(value) if _string(item))


def _dates(row):
    return " - ".join(filter(None, (_string(row.get("start", "")),
                                    _string(row.get("end", "")))))


def load_profile_json(content: bytes) -> Profile:
    """Validate native JSON or deterministically translate a JobPilot export."""
    try:
        data = _object(json.loads(content.decode("utf-8-sig")))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("Choose a valid UTF-8 profile JSON file.") from exc
    if "roles" in data:
        return Profile.model_validate(data)
    if "experience" not in data:
        raise ValueError("JSON must contain ResumeForge roles or JobPilot experience.")
    roles = []
    for entry in _list(data["experience"]):
        row = _object(entry)
        company, title = _string(row.get("company", "")), _string(row.get("title", ""))
        start = _string(row.get("start", ""))
        if not company or not title or not start:
            raise ValueError("Each experience needs an employer, title and start date.")
        identity = json.dumps([company, title, start], ensure_ascii=False)
        role_id = "jobpilot-" + hashlib.sha256(identity.encode("utf-8")).hexdigest()[:24]
        bullets = []
        for entry in _list(row.get("facts", [])):
            fact = _object(entry)
            fact_id, fact_text = _string(fact.get("id", "")), _string(fact.get("text", ""))
            if not fact_id or not fact_text:
                raise ValueError("Each experience fact needs a nonempty ID and text.")
            bullets.append({"id": fact_id, "text": fact_text})
        roles.append({"id": role_id, "company": company, "title": title,
                      "dates": _dates(row), "location": _string(row.get("location", "")),
                      "bullets": bullets})
    education = []
    for entry in _list(data.get("education", [])):
        row = _object(entry)
        gpa = _string(row.get("gpa", ""))
        education.append({"institution": _string(row.get("institution", "")),
                          "degree": _string(row.get("degree", "")), "dates": _dates(row),
                          "detail": _string(row.get("detail", "")) or (f"GPA: {gpa}" if gpa else "")})
    contact = " | ".join(filter(None, (_string(data.get(key, ""))
                                       for key in ("phone", "email", "location", "linkedin"))))
    name = _string(data.get("name", "")) or " ".join(filter(None, (
        _string(data.get("first_name", "")), _string(data.get("last_name", "")))))
    return Profile.model_validate({
        "name": name, "contact": contact, "roles": roles,
        "skills": _list(data.get("skills", [])), "education": education,
        "certifications": _joined(data.get("certifications", [])),
        "interests": _joined(data.get("interests", [])),
        "source": _string(data.get("source", "")) or "JobPilot profile export",
        "source_sha256": hashlib.sha256(content).hexdigest(),
    })
