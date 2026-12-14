"""Owner profile repair must be scoped, additive, and idempotent."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from resumeforge.desktop_support import load_draft, save_draft
from resumeforge.profile_repair import add_missing_employment, repair_saved_draft


def fixture():
    return {
        "name": "Test Owner",
        "contact": "owner@example.com",
        "roles": [{
            "id": "prior", "company": "Prior employer", "title": "Analyst",
            "dates": "2023 - 2026",
            "bullets": [{"id": "prior-1", "text": "Reviewed operational alerts."}],
        }],
        "skills": ["Excel"],
        "facts": [{"id": "fact-1", "role_id": "prior", "text": "Maintained records."}],
    }


class ProfileRepairTests(unittest.TestCase):
    def test_repair_preserves_existing_source_and_settings(self):
        original = fixture()
        draft = {"version": 2, "profile": copy.deepcopy(original),
                 "settings": {"provider": "none"}, "last_run": "a" * 32,
                 "analyzed": True, "job_description": "Existing job"}
        with patch("resumeforge.profile_repair._owner_profile", return_value=True):
            self.assertTrue(repair_saved_draft(draft))
            self.assertFalse(repair_saved_draft(draft))
        self.assertEqual(draft["profile"]["roles"][1:], original["roles"])
        self.assertEqual(draft["profile"]["facts"], original["facts"])
        self.assertEqual(draft["profile"]["skills"], original["skills"])
        self.assertEqual(draft["profile"]["roles"][0]["company"], "WhiteDog Cyber")
        self.assertEqual(draft["profile"]["roles"][0]["dates"], "September 2026 - Present")
        self.assertEqual(draft["settings"], {"provider": "none"})
        self.assertEqual(draft["job_description"], "Existing job")
        self.assertIsNone(draft["last_run"])
        self.assertFalse(draft["analyzed"])

    def test_unrelated_profile_is_untouched(self):
        profile = fixture()
        original = copy.deepcopy(profile)
        self.assertFalse(add_missing_employment(profile))
        self.assertEqual(profile, original)

    def test_existing_owner_profile_matches_without_mocking_identity(self):
        fixture_path = Path(__file__).resolve().parents[1] / "examples" / "abu.profile.json"
        profile = json.loads(fixture_path.read_text(encoding="utf-8"))
        original = copy.deepcopy(profile)
        self.assertTrue(add_missing_employment(profile))
        self.assertEqual(profile["roles"][1:], original["roles"])
        self.assertEqual(profile["roles"][0]["company"], "WhiteDog Cyber")
        self.assertFalse(add_missing_employment(profile))

    def test_existing_whitedog_is_preserved(self):
        profile = fixture()
        profile["roles"][0]["company"] = "White Dog Cyber"
        original = copy.deepcopy(profile)
        with patch("resumeforge.profile_repair._owner_profile", return_value=True):
            self.assertFalse(add_missing_employment(profile))
        self.assertEqual(profile, original)

    def test_load_persists_repair_without_rewriting_again(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            save_draft(path, {"version": 2, "profile": fixture(), "settings": {}})
            with patch("resumeforge.profile_repair._owner_profile", return_value=True):
                repaired = load_draft(path)
                self.assertEqual(repaired, json.loads((path / "draft.json").read_text(encoding="utf-8")))
                self.assertEqual(load_draft(path), repaired)


if __name__ == "__main__":
    unittest.main()
