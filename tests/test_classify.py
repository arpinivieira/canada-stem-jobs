import unittest
from pathlib import Path

from stemjobs.classify import annual_salary, classify, hours_midpoint, tag_skills
from stemjobs.jobbank import parse_posting, parse_results

FIXTURES = Path(__file__).parent / 'fixtures'


class ClassifyTest(unittest.TestCase):
    def test_science_titles_land_in_their_fields(self):
        cases = {
            'chemist': ['chemistry-materials'],
            'Quality Control Analyst': ['physics-lab-qc'],
            'geotechnical engineer': ['engineering'],
            'environmental technician': ['environmental-earth'],
            'Research Coordinator': ['data-research'],
            'microbiologist': ['life-sciences'],
        }
        for title, expected in cases.items():
            with self.subTest(title=title):
                self.assertEqual(classify(title), expected)

    def test_a_title_can_be_in_two_fields(self):
        self.assertEqual(classify('biochemist'), ['chemistry-materials', 'life-sciences'])

    def test_software_trades_and_unrelated_jobs_are_left_out(self):
        for title in ['Senior Software Developer', 'data engineer', 'chemical plant operator', 'power engineer',
                      'restaurant manager', 'automotive service technician', 'IT support analyst']:
            with self.subTest(title=title):
                self.assertEqual(classify(title), [])


class SkillsTest(unittest.TestCase):
    def test_tags_techniques_without_partial_word_matches(self):
        tags = tag_skills('Experience with XRD, SEM and HPLC under GMP. Uses MS Excel.')
        for label in ['XRD', 'SEM / TEM', 'HPLC / UPLC', 'GMP / GLP', 'Excel']:
            self.assertIn(label, tags)
        self.assertNotIn('SEM / TEM', tag_skills('Starting next semester'))
        self.assertNotIn('Gas chromatography', tag_skills('A GCSE in science'))


class SalaryTest(unittest.TestCase):
    def test_annualises_hourly_with_posted_hours(self):
        self.assertEqual(annual_salary(40.0, 'HOUR', hours_midpoint('30 to 40 hours per week')), 72800)

    def test_other_units(self):
        self.assertEqual(annual_salary(5000, 'MONTH', None), 60000)
        self.assertEqual(annual_salary(85000, 'YEAR', None), 85000)
        self.assertIsNone(annual_salary(None, 'HOUR', None))


class JobBankParserTest(unittest.TestCase):
    def test_search_results(self):
        jobs = parse_results((FIXTURES / 'search_chemist.html').read_text(encoding='utf-8'))
        self.assertEqual(len(jobs), 14)
        first = jobs[0]
        self.assertEqual(first['id'], 'jobbank-50922309')
        self.assertEqual((first['city'], first['province']), ('Surrey', 'BC'))
        self.assertEqual(first['employer'], 'Cloverdale Paint Inc.')
        self.assertEqual(first['posted'], '2026-12-14')
        self.assertEqual(first['work_location'], 'on-site')

    def test_posting_page(self):
        d = parse_posting((FIXTURES / 'posting_chemist.html').read_text(encoding='utf-8'))
        self.assertEqual(d['salary_min'], 40.03)
        self.assertEqual(d['salary_unit'], 'HOUR')
        self.assertEqual(d['expires'], '2027-01-04')
        self.assertEqual(d['work_location'], 'on-site')
        self.assertIn('Polymers', d['description'])


if __name__ == '__main__':
    unittest.main()
