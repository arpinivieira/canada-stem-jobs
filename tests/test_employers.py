import unittest

from stemjobs.employers import _canada_facet, parse_place, salary_from_text


class PlaceTest(unittest.TestCase):
    def test_formats_seen_on_career_sites(self):
        cases = {
            'Fort Saskatchewan (AB, CAN)': ('Fort Saskatchewan', 'AB'),
            'CA-AB-Christina Lake North': ('Christina Lake North', 'AB'),
            'Fort McMurray (Base Plant), AB, CAN': ('Fort McMurray (Base Plant)', 'AB'),
            'Calgary, Alberta, Canada': ('Calgary', 'AB'),
            'Sarnia, ON, CAN': ('Sarnia', 'ON'),
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(parse_place(text), expected)

    def test_unknown_place_has_no_province(self):
        self.assertEqual(parse_place('3 Locations')[1], None)


class SalaryTextTest(unittest.TestCase):
    def test_yearly_range_wins_over_biweekly(self):
        s = salary_from_text('Salary: $3,361.54 - $4,428.89 bi-weekly ($87,736 – $115,594/year)')
        self.assertEqual((s['salary_min'], s['salary_max'], s['salary_unit']), (87736, 115594, 'YEAR'))

    def test_hourly(self):
        self.assertEqual(salary_from_text('pays $32.50 per hour')['salary_unit'], 'HOUR')

    def test_no_salary(self):
        self.assertEqual(salary_from_text('Competitive pay and benefits'), {})


class WorkdayFacetTest(unittest.TestCase):
    def test_finds_nested_country_facet(self):
        facets = [{'facetParameter': 'locationMainGroup', 'values': [
            {'facetParameter': 'locationCountry', 'descriptor': 'Location Country', 'values': [
                {'descriptor': 'Canada', 'id': 'abc'}, {'descriptor': 'United States of America', 'id': 'us'}]}]}]
        self.assertEqual(_canada_facet(facets), {'locationCountry': ['abc']})


if __name__ == '__main__':
    unittest.main()
