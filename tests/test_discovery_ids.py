"""Course ids come from the path of the course URL, never from the host name."""

import unittest

from swinydl.discovery import extract_course_uuid, inspect_course


class CourseIdTests(unittest.TestCase):
    def test_a_host_name_with_a_hyphen_is_not_taken_as_the_course_id(self):
        url = "https://my-uni.echo360.org.au/section/1a2b3c4d-1111-2222-3333-444455556666/home"
        self.assertEqual(extract_course_uuid(url, True), "1a2b3c4d-1111-2222-3333-444455556666")

    def test_a_classic_id_is_the_last_path_segment(self):
        self.assertEqual(extract_course_uuid("https://my-uni.example.org/ess/portal/section/abc123", False), "abc123")

    def test_a_url_without_a_host_is_refused_with_a_clear_message(self):
        with self.assertRaises(ValueError) as caught:
            inspect_course("section/abc123", browser=None)
        self.assertIn("full course URL", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
