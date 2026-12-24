import unittest
from unittest.mock import patch

from lxml import etree as ET
from osc.core import Request

from osclib import origin
from osclib.memoize import memoize_session_reset

APIURL = 'https://api.example.org'
PROJECT = 'target'
PACKAGE = 'package1'
REVIEW_USER = 'origin-reviewer'


def request_action(request_id, project, state='accepted'):
    """A request as returned by OBS, which means its ID is a string."""
    request = Request()
    request.read(ET.fromstring(f"""
        <request id="{request_id}" creator="someone">
          <action type="submit">
            <source project="{project}" package="{PACKAGE}" rev="1"/>
            <target project="{PROJECT}" package="{PACKAGE}"/>
          </action>
          <state name="{state}" who="someone" when="2022-09-01T00:00:00"/>
          <review state="accepted" by_user="{REVIEW_USER}">
            <comment>origin: {project}</comment>
          </review>
        </request>"""))
    return request, request.actions[0]


class TestOriginRequestOrder(unittest.TestCase):
    """The newest request comes first, also if the IDs differ in length."""

    def setUp(self):
        memoize_session_reset()

        # As strings the order would be 975257, 1397867, 1005780.
        patcher = patch.object(origin, 'request_action_list_source', return_value=[
            request_action('975257', 'oldest'),
            request_action('1397867', 'newest'),
            request_action('1005780', 'middle'),
        ])
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_origin_find_fallback(self):
        origin_info = origin.origin_find_fallback(APIURL, PROJECT, PACKAGE, 'hash', REVIEW_USER)
        self.assertEqual(origin_info.project, 'newest')

    def test_origin_history(self):
        history = origin.origin_history(APIURL, PROJECT, PACKAGE, REVIEW_USER)
        self.assertEqual([entry['request'] for entry in history], ['1397867', '1005780', '975257'])

    @patch.object(origin, 'request_create_change_devel')
    @patch.object(origin, 'config_load', return_value={'origins': [], 'review-user': REVIEW_USER})
    @patch.object(origin, 'origin_find', return_value=None)
    def test_origin_update_devel(self, origin_find, config_load, request_create_change_devel):
        origin.origin_update(APIURL, PROJECT, PACKAGE)
        self.assertEqual(request_create_change_devel.call_args[0][1], 'newest')

    @patch.object(origin, 'request_create_submit')
    @patch.object(origin, 'project_remote_apiurl', return_value=(APIURL, 'origin'))
    def test_origin_update_pending(self, project_remote_apiurl, request_create_submit):
        policy = {'pending_submission_allowed_reviews_update': []}
        origin.origin_update_pending(APIURL, 'origin', PACKAGE, PROJECT, policy, True, 0)
        self.assertEqual(request_create_submit.call_args[0][1], 'newest')


class TestOriginUpdatable(unittest.TestCase):
    def setUp(self):
        memoize_session_reset()

    def test_consecutive_projects_without_automatic_updates(self):
        automatic_updates = {'a': False, 'b': False, 'c': True, 'd': False, 'e': False}

        def config_load(apiurl, project):
            return {'origins': [{'origin': {'automatic_updates': automatic_updates[project]}}]}

        with patch.object(origin, 'project_attributes_list', return_value=list(automatic_updates)), \
                patch.object(origin, 'config_load', config_load):
            self.assertEqual(origin.origin_updatable(APIURL), ['c'])
