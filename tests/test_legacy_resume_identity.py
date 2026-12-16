import copy
import hashlib
import json

import pytest

from resumeforge.workflow_support import input_signature, resume_signature_matches


@pytest.mark.parametrize("version", ["0.4.8", "0.4.9", "0.4.10"])
def test_previous_checked_inputs_survive_an_engine_update(version):
    draft = {
        "profile": {"name": "Jordan", "roles": [{"company": "Example"}]},
        "settings": {"provider": "none", "workflow_mode": "professional"},
        "job_description": "Monitor cloud services and investigate alerts.",
        "keywords": "Incident response",
        "edit_request": "Prioritize relevant accomplishments.",
        "job_company": "Example Games",
        "job_title": "Operations Specialist",
        "applicant_preferences": {"availability": "Evenings"},
    }
    legacy = hashlib.sha256(
        json.dumps({**draft, "engine_version": version}, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()
    assert resume_signature_matches(legacy, draft)
    assert resume_signature_matches(input_signature(draft), draft)

    for field, value in (
        ("profile", {"name": "Another applicant"}),
        ("settings", {"provider": "none", "workflow_mode": "quick-part-time"}),
        ("job_description", "A different posting"),
        ("keywords", "Different priorities"),
        ("edit_request", "Different editing instructions"),
    ):
        changed = copy.deepcopy(draft)
        changed[field] = value
        assert not resume_signature_matches(legacy, changed), field
