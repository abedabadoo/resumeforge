"""Regression checks for model-free JobPilot profile import."""
import json
import unittest
from unittest.mock import patch

from resumeforge.importing import import_document
from resumeforge.models import ModelSettings, Profile
from resumeforge.profile_transfer import load_profile_json


def exported():
    return {
        "name": "Test Applicant", "phone": "555-0100", "email": "test@example.test",
        "location": "Example City", "linkedin": "https://linkedin.com/in/example",
        "experience": [
            {"company": "Current Company", "title": "Security Analyst",
             "start": "September 2026", "end": "Present", "location": "Example City",
             "facts": [{"id": "current01", "text": "Investigate security events."},
                       {"id": "current02", "text": "Analyze security logs."}]},
            {"company": "Previous Company", "title": "Engineer", "start": "July 2024",
             "end": "July 2026", "location": "Example City",
             "facts": [{"id": "previous01", "text": "Operate cloud infrastructure."}]},
        ],
        "skills": ["SIEM", "AWS"], "certifications": ["Security+"],
        "interests": ["Sewing", "Music"],
        "education": [{"institution": "Example College", "degree": "Bachelor's",
                       "start": "July 2017", "end": "May 2021", "gpa": "3.8"}],
        "source": "Applicant-supplied profile",
    }


def encoded(data):
    return json.dumps(data).encode("utf-8")


class ProfileTransferTests(unittest.TestCase):
    @patch("resumeforge.planning.call_json")
    def test_jobpilot_import_without_model(self, call):
        data = exported()
        result = import_document("jobpilot.json", encoded(data),
                                 ModelSettings(provider="ollama", model="test"))
        profile = Profile.model_validate(result["profile"])
        self.assertEqual([r.company for r in profile.roles],
                         ["Current Company", "Previous Company"])
        self.assertEqual(profile.roles[0].dates, "September 2026 - Present")
        self.assertEqual(profile.roles[0].location, "Example City")
        self.assertEqual(profile.roles[0].bullets[0].id, "current01")
        self.assertEqual(profile.evidence()["previous01"].text, "Operate cloud infrastructure.")
        self.assertEqual(profile.skills, data["skills"])
        self.assertEqual(profile.certifications, "Security+")
        self.assertEqual(profile.interests, "Sewing, Music")
        self.assertEqual(profile.education[0].detail, "GPA: 3.8")
        self.assertEqual(profile.source, data["source"])
        self.assertIn("test@example.test", profile.contact)
        self.assertEqual(profile, load_profile_json(encoded(data)))
        call.assert_not_called()

    def test_native_json_round_trip(self):
        profile = load_profile_json(encoded(exported()))
        self.assertEqual(load_profile_json(profile.model_dump_json().encode()), profile)

    def test_bad_input_and_duplicate_ids_rejected(self):
        data = exported()
        data["experience"][1]["facts"][0]["id"] = "current01"
        for content in (b"not json", b"[]", b"{}", encoded(data)):
            with self.subTest(content=content), self.assertRaises(ValueError):
                import_document("profile.json", content, ModelSettings())

    def test_oversize_json_rejected(self):
        with self.assertRaisesRegex(ValueError, "10 MiB"):
            import_document("profile.json", b"x" * (10 * 1024 * 1024 + 1), ModelSettings())


if __name__ == "__main__":
    unittest.main()
