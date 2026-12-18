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



class NewSourcesTest(unittest.TestCase):
    def test_canada_prefix_and_bare_province(self):
        from stemjobs.employers import parse_place
        self.assertEqual(parse_place('Canada - Edmonton, AB'), ('Edmonton', 'AB'))
        self.assertEqual(parse_place('Canada - Laval, QB'), ('Laval', 'QC'))
        self.assertEqual(parse_place('AB'), (None, 'AB'))

    def test_xml_feed(self):
        from datetime import date
        from stemjobs import employers as e
        xml = """<source><job><referencenumber><![CDATA[7]]></referencenumber>
<title><![CDATA[Research Scientist, Materials]]></title><company><![CDATA[InnoTech Alberta]]></company>
<url><![CDATA[https://example.com/jobs/7]]></url><date><![CDATA[2026-12-01]]></date>
<city><![CDATA[AB]]></city><country><![CDATA[CA]]></country>
<description><![CDATA[<p>Location: Edmonton</p><p>Work Model: Hybrid</p><p>Salary $80,000 - $95,000 per year</p>]]></description>
</job></source>"""
        e._FEEDS['feed'] = None
        e._FEEDS.pop('feed')
        orig = e._request
        e._request = lambda url, data=None: xml
        try:
            jobs = e.xmlfeed_jobs({'slug': 'ai', 'name': 'Alberta Innovates', 'url': 'feed'}, date(2026, 12, 18))
            self.assertEqual(jobs[0]['employer'], 'InnoTech Alberta')
            self.assertEqual((jobs[0]['city'], jobs[0]['province']), ('Edmonton', 'AB'))
            d = e.xmlfeed_details(jobs[0])
            self.assertEqual(d['work_location'], 'hybrid')
            self.assertEqual(d['salary_min'], 80000)
        finally:
            e._request = orig
            e._FEEDS.pop('feed', None)


if __name__ == '__main__':
    unittest.main()
