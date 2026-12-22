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


class RemoteAbroadTest(unittest.TestCase):
    def test_remote_places_have_no_city(self):
        from stemjobs.employers import parse_place
        self.assertEqual(parse_place('Canada-Ontario-Remote'), (None, 'ON'))
        self.assertEqual(parse_place('Remote - Canada'), (None, None))

    def test_greenhouse_keeps_only_postings_open_to_canada(self):
        import json
        from datetime import date
        from unittest import mock
        from stemjobs import employers as e
        post = lambda n, place: {'id': n, 'title': 'Scientist', 'absolute_url': 'u', 'location': {'name': place},
                                 'first_published': '2026-12-01T00:00:00-05:00'}
        body = json.dumps({'jobs': [post(1, 'Remote - Canada'), post(2, 'Remote - USA'),
                                    post(3, 'Salt Lake City, Utah; Toronto, Ontario')]})
        with mock.patch.object(e, '_request', lambda url, data=None: body):
            jobs = e.greenhouse_jobs({'slug': 'x', 'name': 'X', 'board': 'x'}, date(2026, 12, 21))
        self.assertEqual([j['id'] for j in jobs], ['x-1', 'x-3'])
        self.assertEqual(jobs[0]['work_location'], 'remote')
        self.assertEqual((jobs[1]['city'], jobs[1]['province']), ('Toronto', 'ON'))

    def test_workday_details_prefer_the_canadian_place(self):
        import json
        from unittest import mock
        from stemjobs import employers as e
        body = json.dumps({'jobPostingInfo': {'jobDescription': 'x', 'location': 'US-NC-Remote',
                                              'additionalLocations': ['Canada-Ontario-Remote']}})
        with mock.patch.object(e, '_request', lambda url, data=None: body):
            d = e.workday_details({'api_url': 'u'})
        self.assertEqual((d['province'], d['work_location']), ('ON', 'remote'))

    def test_sitemap_keeps_canadian_jobs(self):
        from datetime import date
        from unittest import mock
        from stemjobs import employers as e
        base = 'https://x.example/job/'
        xml = ''.join(f'<url><loc>{base}{u}</loc></url>' for u in
                      ('Canada-Ontario-Remote/Global-Study-Manager_R1', 'Poland-Remote/Biostatistician_R2'))
        with mock.patch.object(e, '_request', lambda url, data=None: xml):
            jobs = e.sitemap_jobs({'slug': 'x', 'name': 'X', 'url': 'u'}, date(2026, 12, 21))
        self.assertEqual([(j['id'], j['title'], j['province'], j['work_location']) for j in jobs],
                         [('x-R1', 'Global Study Manager', 'ON', 'remote')])
        page = '<script type="application/ld+json">{"title":"Global Study Manager","datePosted":"2026-12-01","description":"Hi"}</script>'
        with mock.patch.object(e, '_request', lambda url, data=None, accept=None: page):
            self.assertEqual(e.sitemap_details(jobs[0])['posted'], '2026-12-01')

    def test_new_title_rules(self):
        from stemjobs.classify import classify
        self.assertTrue(classify('Statistical Programmer'))
        self.assertTrue(classify('Principal Medical Writer'))
        self.assertFalse(classify('DevSecOps Engineer'))
        self.assertFalse(classify('Programmer Analyst'))


if __name__ == '__main__':
    unittest.main()
