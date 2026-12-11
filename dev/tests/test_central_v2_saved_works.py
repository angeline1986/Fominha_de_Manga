import unittest

from central_v2.backend.routes.saved_works import _validated


class SavedWorksUrlTests(unittest.TestCase):
    def test_comix_accepts_new_and_existing_domains(self):
        for host in ('comix.ws', 'www.comix.ws', 'comix.to', 'www.comix.to'):
            url = f'https://{host}/title/myd8y-rabbit-burrow'
            with self.subTest(host=host):
                self.assertEqual(_validated('Rabbit, Burrow!', url, 'comix'),
                                 ('Rabbit, Burrow!', url))

    def test_comix_rejects_unrelated_domain(self):
        with self.assertRaises(ValueError):
            _validated('Rabbit, Burrow!',
                       'https://other.example/title/myd8y-rabbit-burrow', 'comix')


if __name__ == '__main__':
    unittest.main()
