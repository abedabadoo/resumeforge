"""Regressions from job-specific resume reviews."""
import unittest
from pathlib import Path
import tempfile

from pypdf import PdfReader
from resumeforge.models import Candidate, Keyword, Plan, Profile, Template
from resumeforge.layout import Typesetter
from resumeforge.inspiration import _story_choices, _supports_adjacent_priority, printable_plan


def candidate(id_, text, role='recent', **kwargs):
    return Candidate(id=id_, slot_id=id_, role_id=role, text=text, **kwargs)


def profile():
    return Profile.model_validate({
        'name': 'Test Candidate', 'contact': 'test@example.com',
        'interests': 'Automotive tinkering, sewing, Chicago sports',
        'roles': [{'id': 'recent', 'company': 'Current SOC', 'title': 'Analyst',
                   'dates': '2026 - Present', 'bullets': [
                       {'id': f'soc{i}', 'text': 'Monitor security alerts and investigate suspicious activity across customer environments.'}
                       for i in range(8)]},
                  {'id': 'older', 'company': 'Previous Employer', 'title': 'Engineer',
                   'dates': '2023 - 2026', 'bullets': [
                       {'id': 'audit', 'text': 'Led ISO 27001 audits and remediated security controls with evidence for 30 access reviews.'},
                       {'id': 'bounty', 'text': 'Owned the bug bounty program for 200 submissions and reduced remediation turnaround to one week.'},
                       {'id': 'iac', 'text': 'Built Terraform infrastructure modules and GitOps deployments for Kubernetes production services.'},
                       {'id': 'ops', 'text': 'Built Datadog monitoring, alerting, runbooks and on-call workflows to restore production services.'}]}]})


def plan_for(p, terms):
    return Plan(keywords=[Keyword(term=t, weight=5) for t in terms], candidates=[
        candidate(b.id, b.text, r.id) for r in p.roles for b in r.bullets])


class PrioritySelectionTests(unittest.TestCase):
    def test_compliance_ownership_beats_an_assistant_that_mentions_compliance(self):
        from resumeforge.content_selection import requirement_strength
        audit = 'Drove the annual ISO/IEC 27001 internal audit across 127 controls to zero nonconformities.'
        assistant = 'Built a security assistant for natural language compliance queries.'
        self.assertGreater(requirement_strength(audit, 'Security compliance'),
                           requirement_strength(assistant, 'Security compliance'))
        self.assertGreater(requirement_strength(audit, 'Audit evidence'), 0)
        self.assertLess(requirement_strength(audit, 'CMMC'), 1)

    def test_equal_height_alternatives_keep_distinct_requirement_coverage(self):
        p = profile()
        p.roles = p.roles[:1]
        options = [candidate('a_tf', 'Built Terraform modules for 20 production services.'),
                   candidate('a_k8s', 'Built Kubernetes systems for 20 production services.'),
                   candidate('b_tf', 'Shipped Terraform modules for 20 production services.')]
        options[0].slot_id = options[1].slot_id = 'a'
        options[2].slot_id = 'b'
        selected = Typesetter().fit(p, Plan(candidates=options,
            keywords=[Keyword(term='Terraform', weight=5), Keyword(term='Kubernetes', weight=5)]), [])
        self.assertEqual({c.id for c in selected.selected}, {'a_k8s', 'b_tf'})

    def test_mixed_alternatives_still_require_mandatory_tools(self):
        term = 'Terraform and GitOps on AWS or Azure'
        self.assertFalse(_supports_adjacent_priority('Managed AWS resources for 20 services.', term, []))
        self.assertTrue(_supports_adjacent_priority('Built Terraform and GitOps releases on AWS for 20 services.', term, []))

    def test_long_relevant_fact_beats_more_short_unrelated_bullets(self):
        p = profile().model_copy(deep=True)
        p.roles = p.roles[:1]
        p.roles[0].bullets[0].text = (
            'Owned the bug bounty program for 200 submissions, investigated reproducible security defects, '
            'coordinated engineering remediation, verified fixes against original reports and documented '
            'the remaining risk for product owners while reducing median turnaround from four weeks '
            'to one week through structured triage, clear escalation criteria and automated tracking.')
        selected = Typesetter(Template(margin_bottom=485)).fit(
            p, plan_for(p, ['Bug bounty triage']), [])
        self.assertTrue(selected.feasible)
        self.assertIn('soc0', [c.id for c in selected.selected])

    def test_interests_survive_tailored_pdf(self):
        p = profile()
        typesetter = Typesetter()
        selected = typesetter.fit(p, plan_for(p, ['incident response']), ['Python'])
        with tempfile.TemporaryDirectory() as folder:
            report = typesetter.render(selected, Path(folder) / 'resume.pdf')
            text = PdfReader(Path(folder) / 'resume.pdf').pages[0].extract_text()
        self.assertIn('Interests:', text)
        self.assertIn(p.interests, text)
        self.assertTrue(report['geometry_passed'])
        self.assertEqual(report['template'], Template().model_dump())

    def test_older_job_evidence_beats_repetitive_soc_duties(self):
        p = profile()
        # A restricted content budget exposes the selection tradeoff without
        # changing the production template.
        template = Template(margin_bottom=300)
        for terms, wanted in [(['Bug bounty triage'], 'bounty'),
                              (['ISO 27001', 'access reviews'], 'audit'),
                              (['Terraform', 'Kubernetes', 'GitOps', 'observability'], 'iac')]:
            with self.subTest(terms=terms):
                selected = Typesetter(template).fit(p, plan_for(p, terms), [])
                self.assertTrue(selected.feasible)
                self.assertIn(wanted, [c.id for c in selected.selected])

    def test_generated_infrastructure_story_must_name_requested_tools(self):
        term = 'Infrastructure-as-Code with Terraform and GitOps'
        self.assertFalse(_supports_adjacent_priority(
            'Built Python infrastructure automation code for 20 security investigations.', term, []))
        self.assertTrue(_supports_adjacent_priority(
            'Built Terraform modules and GitOps deployments for 20 production services.', term, []))

    def test_alternative_languages_do_not_consume_other_priority_slots(self):
        terms = ['Scripting in Python, Go, Bash, PowerShell, or equivalent',
                 'Infrastructure-as-Code with Terraform and GitOps',
                 'Terraform', 'Kubernetes', 'GitOps', 'Monitoring and alerting']
        choices = _story_choices([Keyword(term=t) for t in terms], 4, use_offline_examples=False)
        targets = [term for term, _ in choices]
        self.assertIn('Kubernetes', targets)
        self.assertNotIn('Terraform', targets)
        self.assertEqual(len(targets), 4)

    def test_draft_alternative_does_not_force_out_strong_original(self):
        source = candidate('bounty', 'Owned bug bounty triage for 200 security reports.')
        example = source.model_copy(update={'id': 'idea:one', 'origin': 'model-example',
                                           'text': 'Built Python scripts for 20 daily reports.'})
        printable, required = printable_plan(Plan(candidates=[source, example]))
        self.assertIn(source, printable.candidates)
        self.assertFalse(required)


if __name__ == '__main__':
    unittest.main()
