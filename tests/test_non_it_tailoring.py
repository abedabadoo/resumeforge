"""Regression checks for tailoring outside information technology."""
import unittest

from resumeforge.models import Bullet, Profile, Role
from resumeforge.skills import choices, non_it_posting, select_skills


class NonITTailoringTests(unittest.TestCase):
    def setUp(self):
        self.profile = Profile(
            name="Example", contact="example@example.com",
            skills=["AWS", "Kubernetes", "Python", "Excel", "Customer service", "Electrical repairs"],
            roles=[Role(id="r", company="Example", title="Security Engineer", dates="2024–2026",
                        bullets=[Bullet(id="b", text="Maintained records and used Excel for reporting.")])],
        )

    def test_non_it_jobs_keep_only_relevant_source_skills(self):
        cases = (
            ("Studio Assistant\nResponsibilities\nProvide customer service and greet guests.", "Customer service"),
            ("Office Administrator\nRequired qualifications\nExperience with Excel.", "Excel"),
            ("Apartment Turnover Technician\nResponsibilities\nPerform electrical repairs.", "Electrical repairs"),
        )
        for posting, expected in cases:
            with self.subTest(posting=posting):
                self.assertTrue(non_it_posting(posting))
                self.assertIn(expected, select_skills(self.profile, [], posting, workflow_mode="quick-part-time"))
                self.assertNotIn("AWS", select_skills(self.profile, [], posting, workflow_mode="quick-part-time"))
                self.assertNotIn("Kubernetes", [item.label for item in choices(self.profile, [], posting, workflow_mode="quick-part-time")])

    def test_technical_and_blank_postings_retain_existing_path(self):
        self.assertFalse(non_it_posting("Cloud Security Engineer\nMaintain AWS and Kubernetes."))
        self.assertFalse(non_it_posting(""))
        self.assertEqual(select_skills(self.profile, [], ""), self.profile.skills)


if __name__ == "__main__":
    unittest.main()
