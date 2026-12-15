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
        "roles": [
            {
                "id": "prior",
                "company": "Prior employer",
                "title": "Analyst",
                "dates": "2023 - 2026",
                "bullets": [{"id": "prior-1", "text": "Reviewed operational alerts."}],
            }
        ],
        "skills": ["Excel"],
        "facts": [{"id": "fact-1", "role_id": "prior", "text": "Maintained records."}],
    }


class ProfileRepairTests(unittest.TestCase):
    def test_repair_preserves_existing_source_and_settings(self):
        original = fixture()
        draft = {
            "version": 2,
            "profile": copy.deepcopy(original),
            "settings": {"provider": "none"},
            "last_run": "a" * 32,
            "analyzed": True,
            "job_description": "Existing job",
        }
        with patch("resumeforge.profile_repair._owner_profile", return_value=True):
            self.assertTrue(repair_saved_draft(draft))
            self.assertFalse(repair_saved_draft(draft))
        self.assertEqual(draft["profile"]["roles"][1:], original["roles"])
        self.assertEqual(draft["profile"]["facts"], original["facts"])
        self.assertEqual(draft["profile"]["skills"], original["skills"])
        self.assertEqual(draft["profile"]["roles"][0]["company"], "WhiteDog Cyber")
        self.assertEqual(
            draft["profile"]["roles"][0]["dates"], "September 2026 - Present"
        )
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
        fixture_path = (
            Path(__file__).resolve().parents[1] / "examples" / "abu.profile.json"
        )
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
                self.assertEqual(
                    repaired,
                    json.loads((path / "draft.json").read_text(encoding="utf-8")),
                )
                self.assertEqual(load_draft(path), repaired)


class ProfileLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name)

    def test_repair_marker_preserves_intentional_deletion(self):
        draft = {"version": 2, "profile": fixture(), "settings": {}}
        with patch("resumeforge.profile_repair._owner_profile", return_value=True):
            assert repair_saved_draft(draft)
            draft["profile"]["roles"] = draft["profile"]["roles"][1:]
            assert not repair_saved_draft(draft)
        assert len(draft["profile"]["roles"]) == 1

    def test_save_preserves_migration_marker_and_canonical_source(self):
        tmp_path = self.path
        draft = {"version": 2, "profile": fixture(), "settings": {}}
        with patch("resumeforge.profile_repair._owner_profile", return_value=True):
            save_draft(tmp_path, draft)
            loaded = load_draft(tmp_path)
            snapshot = {"version": 2, "profile": loaded["profile"], "settings": {}}
            snapshot["profile"]["roles"] = snapshot["profile"]["roles"][1:]
            save_draft(tmp_path, snapshot)
            assert len(load_draft(tmp_path)["profile"]["roles"]) == 1
        canonical = json.loads((tmp_path / "source-profile.json").read_text())
        assert canonical["profile"] == snapshot["profile"]
        assert canonical["revision"]

    def test_derived_save_cannot_replace_canonical_source(self):
        tmp_path = self.path
        draft = {
            "version": 2,
            "profile": fixture(),
            "settings": {},
            "profile_sync": {
                "version": 1,
                "source_path": "/master/source-profile.json",
            },
        }
        save_draft(tmp_path, draft)
        save_draft(tmp_path, {"version": 2, "profile": fixture(), "settings": {}})
        assert load_draft(tmp_path)["profile_sync"] == draft["profile_sync"]
        assert not (tmp_path / "source-profile.json").exists()
        save_draft(
            tmp_path,
            {"version": 2, "profile": fixture(), "settings": {}, "profile_sync": {}},
        )
        assert load_draft(tmp_path)["profile_sync"] == draft["profile_sync"]
        assert not (tmp_path / "source-profile.json").exists()

    def test_invalid_source_save_keeps_previous_draft(self):
        tmp_path = self.path
        save_draft(tmp_path, {"version": 2, "profile": fixture(), "settings": {}})
        before = (tmp_path / "draft.json").read_bytes()
        with self.assertRaises(ValueError):
            save_draft(
                tmp_path,
                {"version": 2, "profile": {"name": "Incomplete"}, "settings": {}},
            )
        assert (tmp_path / "draft.json").read_bytes() == before

    def test_concurrent_editor_stale_snapshot_cannot_overwrite_changes(self):
        tmp_path = self.path
        save_draft(tmp_path, {"version": 2, "profile": fixture(), "settings": {}})
        first = load_draft(tmp_path)
        second = load_draft(tmp_path)
        first["edit_request"] = "First editor's verified changes"
        save_draft(tmp_path, first)
        second["edit_request"] = "Second editor's old snapshot"
        with self.assertRaisesRegex(ValueError, "changed.*another|another.*changed"):
            save_draft(tmp_path, second)
        assert load_draft(tmp_path)["edit_request"] == first["edit_request"]
        # A successful editor can continue saving its updated revision.
        first["edit_request"] = "A subsequent change"
        save_draft(tmp_path, first)
        assert load_draft(tmp_path)["edit_request"] == "A subsequent change"

    def test_busy_workspace_cannot_be_overwritten(self):
        from resumeforge.desktop_support import _workspace_lock

        save_draft(self.path, {"version": 2, "profile": fixture(), "settings": {}})
        before = (self.path / "draft.json").read_bytes()
        with _workspace_lock(self.path):
            with self.assertRaisesRegex(ValueError, "Another application"):
                save_draft(
                    self.path, {"version": 2, "profile": fixture(), "settings": {}}
                )
        assert (self.path / "draft.json").read_bytes() == before

    def test_interrupted_atomic_replace_keeps_saved_profile(self):
        save_draft(self.path, {"version": 2, "profile": fixture(), "settings": {}})
        before = (self.path / "draft.json").read_bytes()
        update = load_draft(self.path)
        update["profile"]["skills"] = ["A verified new skill"]
        with patch(
            "resumeforge.desktop_support.os.replace",
            side_effect=OSError("Interrupted save"),
        ):
            with self.assertRaisesRegex(OSError, "Interrupted save"):
                save_draft(self.path, update)
        assert (self.path / "draft.json").read_bytes() == before
        assert not list(self.path.glob(".resumeforge-*"))

    def test_same_source_conflict_keeps_newly_reviewed_local_run(self):
        from resumeforge.profile_sync import inherit_source

        master = {"profile": fixture(), "settings": {"workflow_mode": "professional"}}
        draft = copy.deepcopy(master)
        inherit_source(draft, master, self.path)
        draft["profile"]["roles"][0]["bullets"][0]["text"] = "Intentional local edit."
        master["profile"]["skills"] = ["A verified source change"]
        master["profile"]["roles"][0]["bullets"][0]["text"] = (
            "A conflicting verified source edit."
        )
        inherit_source(draft, master, self.path)
        assert draft["last_run"] is None
        draft.update(last_run="b" * 32, analyzed=True)
        assert not inherit_source(draft, master, self.path)
        assert draft["last_run"] == "b" * 32
        assert draft["analyzed"] is True
        assert draft["profile_sync"]["status"] == "conflict"
        assert draft["profile_sync"]["notice"]
        master["profile"]["skills"].append("A later source change")
        inherit_source(draft, master, self.path)
        assert draft["last_run"] is None

    def test_role_merge_keeps_local_wording_and_adds_new_employer(self):
        from resumeforge.profile_sync import inherit_source
        import copy

        master = {"profile": fixture(), "settings": {}}
        draft = copy.deepcopy(master)
        inherit_source(draft, master, self.path)
        draft["profile"]["roles"][0]["bullets"][0]["text"] = "Local verified detail."
        new = copy.deepcopy(master["profile"]["roles"][0])
        new["id"] = "new-role"
        new["company"] = "Another Example Employer"
        for i, bullet in enumerate(new["bullets"]):
            bullet["id"] = "new-role-" + str(i)
        master["profile"]["roles"].insert(0, new)
        master["profile"]["roles"][1]["bullets"].append(
            {"id": "new-proof", "text": "Additional verified source evidence."}
        )
        inherit_source(draft, master, self.path)
        assert draft["profile"]["roles"][0]["company"] == "Another Example Employer"
        old = draft["profile"]["roles"][1]
        assert old["bullets"][0]["text"] == "Local verified detail."
        assert any(b["id"] == "new-proof" for b in old["bullets"])


if __name__ == "__main__":
    unittest.main()
