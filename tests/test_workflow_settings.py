import unittest
from resumeforge.models import ModelSettings


class WorkflowSettingsTests(unittest.TestCase):
    def test_legacy_settings_remain_professional(self):
        settings = ModelSettings.model_validate({"provider": "none"})
        self.assertEqual(settings.workflow_mode, "professional")

    def test_quick_mode_survives_round_trip(self):
        settings = ModelSettings(workflow_mode="quick-part-time")
        self.assertEqual(
            ModelSettings.model_validate(settings.model_dump()).workflow_mode,
            "quick-part-time",
        )

    def test_unknown_workflow_is_rejected(self):
        with self.assertRaises(ValueError):
            ModelSettings(workflow_mode="automatic")


class WorkflowMetadataTests(unittest.TestCase):
    def test_generic_heading_does_not_become_title(self):
        from resumeforge.workflow_support import posting_identity

        self.assertEqual(
            posting_identity(
                "Full job description\nStudio Associate - Evenings & Weekends\nSample Studio | Cincinnati, OH"
            ),
            ("Sample Studio", "Studio Associate - Evenings & Weekends"),
        )

    def test_jobpilot_heading_is_understood(self):
        from resumeforge.workflow_support import posting_identity

        self.assertEqual(
            posting_identity("Security Engineer at SampleCo\nRequired: AWS and Python"),
            ("SampleCo", "Security Engineer"),
        )

    def test_signature_changes_for_settings_and_source(self):
        from resumeforge.workflow_support import input_signature

        self.assertNotEqual(
            input_signature({"profile": {"roles": []}, "settings": {"model": "one"}}),
            input_signature({"profile": {"roles": []}, "settings": {"model": "two"}}),
        )


class ExplicitSkillsModeTests(unittest.TestCase):
    def test_professional_skills_do_not_switch_on_occupation_classifier(self):
        from unittest.mock import patch
        from resumeforge.models import Profile, Role, Bullet
        from resumeforge.skills import select_skills

        p = Profile(
            name="Example",
            contact="example@example.com",
            skills=["AWS"],
            roles=[
                Role(
                    id="r",
                    company="Example",
                    title="Engineer",
                    dates="2024",
                    bullets=[Bullet(id="b", text="Administered AWS infrastructure.")],
                )
            ],
        )
        with patch("resumeforge.skills.non_it_posting", return_value=True):
            self.assertIn(
                "AWS",
                select_skills(
                    p,
                    [],
                    "Unrecognized hybrid occupation",
                    workflow_mode="professional",
                ),
            )
            self.assertNotIn(
                "AWS",
                select_skills(
                    p,
                    [],
                    "Unrecognized hybrid occupation",
                    workflow_mode="quick-part-time",
                ),
            )


class BoundedModelCallTests(unittest.TestCase):
    def test_quick_request_does_not_retry_malformed_model_output(self):
        from unittest.mock import patch
        from resumeforge.models import Plan
        from resumeforge.planning import call_json

        settings = ModelSettings(provider="ollama", model="local-test")
        with patch(
            "resumeforge.planning._http",
            return_value={"message": {"content": "not JSON"}},
        ) as http:
            with self.assertRaises(RuntimeError):
                call_json(
                    settings,
                    "Write grounded content",
                    "{}",
                    Plan.model_json_schema(),
                    output_model=Plan,
                    max_attempts=1,
                )
            self.assertEqual(http.call_count, 1)
