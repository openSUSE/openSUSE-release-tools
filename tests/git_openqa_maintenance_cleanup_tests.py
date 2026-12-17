import json
import os
from dateutil.parser import isoparse
from unittest.mock import patch, MagicMock

import sys
import importlib.util

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

spec = importlib.util.spec_from_file_location("git_openqa_maintenance_cleanup", os.path.join(os.path.dirname(__file__), '..', 'git-openqa-maintenance-cleanup.py'))  # noqa
cleanup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cleanup)


def load_fixture(name):
    with open(os.path.join(os.path.dirname(__file__), 'fixtures', 'gitea', name)) as f:
        return json.load(f)


def test_plan_actions_3600_normal():
    timeline = load_fixture('timeline_3600.json')
    pr = {
        'number': 3600,
        'created_at': '2026-10-30T08:00:00Z',
        'head': {'sha': '32663c67b0948c1ded94e3396102d4d8d2a4113a2adca37eee04db01057e3b8b'},
        'base': {'label': 'leap-16.1', 'repo': {'full_name': 'products/PackageHub'}},
        '_expected_project': 'products/PackageHub',
        '_expected_branch': 'leap-16.1'
    }
    reviews = []
    now = isoparse('2026-12-10T12:00:00Z')
    actions = cleanup.plan_actions(pr, timeline, reviews, 'openqa-maintenance', 'qam-openqa-review', 7, now)
    assert actions == [318118]


def test_plan_actions_3600_too_recent():
    timeline = load_fixture('timeline_3600.json')
    pr = {
        'number': 3600,
        'created_at': '2026-10-30T08:00:00Z',
        'head': {'sha': '32663c67b0948c1ded94e3396102d4d8d2a4113a2adca37eee04db01057e3b8b'},
        'base': {'label': 'leap-16.1', 'repo': {'full_name': 'products/PackageHub'}},
        '_expected_project': 'products/PackageHub',
        '_expected_branch': 'leap-16.1'
    }
    reviews = []
    now = isoparse('2026-11-02T12:00:00Z')
    actions = cleanup.plan_actions(pr, timeline, reviews, 'openqa-maintenance', 'qam-openqa-review', 7, now)
    assert actions == 'too-recent'


def test_plan_actions_no_pull_push():
    timeline = [{'id': 318118, 'type': 'comment', 'created_at': '2026-10-30T09:51:36+01:00', 'body': 'openQA tests triggered: https://openqa.suse.de/tests/overview?build=%3Aproducts_PackageHub%3A3600%3Astgit&distri=opensuse&version=16.1', 'user': {'login': 'openqa-maintenance'}}]  # noqa
    pr = {
        'number': 3600,
        'created_at': '2026-10-25T08:00:00Z',
        'head': {'sha': 'dummy'},
        'base': {'label': 'leap-16.1', 'repo': {'full_name': 'products/PackageHub'}},
        '_expected_project': 'products/PackageHub',
        '_expected_branch': 'leap-16.1'
    }
    reviews = []
    now = isoparse('2026-12-10T12:00:00Z')
    actions = cleanup.plan_actions(pr, timeline, reviews, 'openqa-maintenance', 'qam-openqa-review', 7, now)
    assert actions == [318118]


def test_plan_actions_stale_comments_both_instances():
    timeline = [
        {'id': 1, 'type': 'pull_push', 'created_at': '2026-10-30T09:25:50Z'},
        {'id': 2, 'type': 'comment', 'created_at': '2026-10-30T09:51:36Z', 'body': 'openQA tests triggered: https://openqa.suse.de/tests/overview?blah', 'user': {'login': 'openqa-maintenance'}},  # noqa
        {'id': 3, 'type': 'comment', 'created_at': '2026-10-30T09:52:00Z', 'body': 'openQA tests triggered: https://openqa.opensuse.org/tests/overview?blah', 'user': {'login': 'openqa-maintenance'}}  # noqa
    ]
    pr = {
        'number': 3600,
        'created_at': '2026-10-30T08:00:00Z',
        'head': {'sha': 'dummy'},
        'base': {'label': 'leap-16.1', 'repo': {'full_name': 'products/PackageHub'}},
        '_expected_project': 'products/PackageHub',
        '_expected_branch': 'leap-16.1'
    }
    now = isoparse('2026-12-10T12:00:00Z')
    actions = cleanup.plan_actions(pr, timeline, [], 'openqa-maintenance', 'qam-openqa-review', 7, now)
    assert actions == [2, 3]


def test_plan_actions_ignored_comments():
    timeline = [
        {'id': 1, 'type': 'comment', 'created_at': '2026-10-30T08:25:50Z', 'body': 'openQA tests triggered: https://openqa.suse.de/tests/overview?blah', 'user': {'login': 'openqa-maintenance'}}, # Before push  # noqa
        {'id': 2, 'type': 'pull_push', 'created_at': '2026-10-30T09:25:50Z'},
        {'id': 3, 'type': 'comment', 'created_at': '2026-10-30T09:52:00Z', 'body': 'Just a normal comment', 'user': {'login': 'openqa-maintenance'}}, # Non-openQA comment  # noqa
        {'id': 4, 'type': 'comment', 'created_at': '2026-10-30T09:53:00Z', 'body': 'openQA tests triggered: https://openqa.suse.de/tests/overview?blah', 'user': {'login': 'other-bot'}} # Other user  # noqa
    ]
    pr = {
        'number': 3600,
        'created_at': '2026-10-30T08:00:00Z',
        'head': {'sha': 'dummy'},
        'base': {'label': 'leap-16.1', 'repo': {'full_name': 'products/PackageHub'}},
        '_expected_project': 'products/PackageHub',
        '_expected_branch': 'leap-16.1'
    }
    now = isoparse('2026-12-10T12:00:00Z')
    actions = cleanup.plan_actions(pr, timeline, [], 'openqa-maintenance', 'qam-openqa-review', 7, now)
    assert actions == 'no-bot-comments'


def test_plan_actions_approved():
    timeline = [{'id': 1, 'type': 'pull_push', 'created_at': '2026-10-30T09:25:50Z'}]
    pr = {
        'number': 3600,
        'created_at': '2026-10-30T08:00:00Z',
        'head': {'sha': 'headsha'},
        'base': {'label': 'leap-16.1', 'repo': {'full_name': 'products/PackageHub'}},
        '_expected_project': 'products/PackageHub',
        '_expected_branch': 'leap-16.1'
    }
    reviews = [
        {'id': 100, 'state': 'APPROVED', 'dismissed': False, 'commit_id': 'headsha', 'user': {'login': 'qam-openqa-review'}}
    ]
    now = isoparse('2026-12-10T12:00:00Z')
    actions = cleanup.plan_actions(pr, timeline, reviews, 'openqa-maintenance', 'qam-openqa-review', 7, now)
    assert actions == 'already-approved'


def test_plan_actions_old_approved_then_request_changes():
    timeline = [
        {'id': 1, 'type': 'pull_push', 'created_at': '2026-10-30T09:25:50Z'},
        {'id': 2, 'type': 'comment', 'created_at': '2026-10-30T09:51:36Z', 'body': 'openQA tests triggered: https://openqa.suse.de/tests/overview?blah', 'user': {'login': 'openqa-maintenance'}}  # noqa
    ]
    pr = {
        'number': 3600,
        'created_at': '2026-10-30T08:00:00Z',
        'head': {'sha': 'headsha'},
        'base': {'label': 'leap-16.1', 'repo': {'full_name': 'products/PackageHub'}},
        '_expected_project': 'products/PackageHub',
        '_expected_branch': 'leap-16.1'
    }
    reviews = [
        {'id': 100, 'state': 'APPROVED', 'dismissed': False, 'commit_id': 'oldsha', 'user': {'login': 'qam-openqa-review'}},
        {'id': 101, 'state': 'REQUEST_CHANGES', 'dismissed': True, 'commit_id': 'headsha', 'user': {'login': 'qam-openqa-review'}}
    ]
    now = isoparse('2026-12-10T12:00:00Z')
    actions = cleanup.plan_actions(pr, timeline, reviews, 'openqa-maintenance', 'qam-openqa-review', 7, now)
    assert actions == [2]


def test_executor_dry_run(capsys):
    with patch('plat.gitea.API.request') as mock_request, patch.object(cleanup, 'datetime') as mock_datetime, patch.object(cleanup, 'get_token', return_value='dummy'):  # noqa
        mock_datetime.now.return_value = isoparse('2026-12-10T12:00:00Z')

        mock_request.side_effect = lambda method, path, **kw: MagicMock(
            json=lambda: (
                {'login': 'bot'} if path == 'user' else
                {'number': 3600, 'created_at': '2026-10-30T08:00:00Z', 'head': {'sha': '32663c67b0948c1ded94e3396102d4d8d2a4113a2adca37eee04db01057e3b8b'}, 'base': {'label': 'leap-16.1', 'repo': {'full_name': 'products/PackageHub'}}} if path.startswith('repos/products/PackageHub/pulls/3600') and not path.endswith('reviews') else  # noqa
                load_fixture('timeline_3600.json') if path.endswith('timeline') else
                [] if path.endswith('reviews') else
                []
            )
        )

        cleanup.main(['--project', 'products/PackageHub', '--branch', 'leap-16.1', '--pr-id', '3600', '--log-format', 'json'])

        # Assert only GET requests
        for call in mock_request.call_args_list:
            assert call[0][0] == 'GET'

        out = capsys.readouterr().out
        logs = [json.loads(line) for line in out.strip().split('\n') if line]
        assert len(logs) == 2
        assert logs[0]['action'] == 'request_review'
        assert logs[0]['dry_run'] is True
        assert logs[1]['action'] == 'delete_comment'
        assert logs[1]['comment_id'] == 318118
        assert logs[1]['instance'] == 'openqa.suse.de'
        assert logs[1]['dry_run'] is True


def test_executor_no_dry_run(capsys):
    with patch('plat.gitea.API.request') as mock_request, patch.object(cleanup, 'datetime') as mock_datetime, patch.object(cleanup, 'get_token', return_value='dummy'):  # noqa
        mock_datetime.now.return_value = isoparse('2026-12-10T12:00:00Z')

        mock_request.side_effect = lambda method, path, **kw: MagicMock(
            json=lambda: (
                {'login': 'bot'} if path == 'user' else
                {'number': 3600, 'created_at': '2026-10-30T08:00:00Z', 'head': {'sha': '32663c67b0948c1ded94e3396102d4d8d2a4113a2adca37eee04db01057e3b8b'}, 'base': {'label': 'leap-16.1', 'repo': {'full_name': 'products/PackageHub'}}} if path.startswith('repos/products/PackageHub/pulls/3600') and not path.endswith('reviews') else  # noqa
                load_fixture('timeline_3600.json') if path.endswith('timeline') else
                [] if path.endswith('reviews') else
                []
            )
        )

        cleanup.main(['--project', 'products/PackageHub', '--branch', 'leap-16.1', '--pr-id', '3600', '--no-dry-run'])

        # Assert post and delete
        post_calls = [c for c in mock_request.call_args_list if c[0][0] == 'POST']
        delete_calls = [c for c in mock_request.call_args_list if c[0][0] == 'DELETE']

        assert len(post_calls) == 1
        assert post_calls[0][0][1] == 'repos/products/PackageHub/pulls/3600/requested_reviewers'
        assert post_calls[0][1]['json'] == {'reviewers': ['qam-openqa-review']}

        assert len(delete_calls) == 1
        assert delete_calls[0][0][1] == 'repos/products/PackageHub/issues/comments/318118'


def test_executor_delete_error(capsys):
    with patch('plat.gitea.API.request') as mock_request, patch.object(cleanup, 'datetime') as mock_datetime, patch.object(cleanup, 'get_token', return_value='dummy'):  # noqa
        mock_datetime.now.return_value = isoparse('2026-12-10T12:00:00Z')

        def side_effect(method, path, **kw):
            if method == 'DELETE':
                raise Exception("Delete failed")
            return MagicMock(
                json=lambda: (
                    {'login': 'bot'} if path == 'user' else
                    {'number': 3600, 'created_at': '2026-10-30T08:00:00Z', 'head': {'sha': '32663c67b0948c1ded94e3396102d4d8d2a4113a2adca37eee04db01057e3b8b'}, 'base': {'label': 'leap-16.1', 'repo': {'full_name': 'products/PackageHub'}}} if path.startswith('repos/products/PackageHub/pulls/3600') and not path.endswith('reviews') else  # noqa
                    load_fixture('timeline_3600.json') if path.endswith('timeline') else
                    [] if path.endswith('reviews') else
                    []
                )
            )
        mock_request.side_effect = side_effect

        cleanup.main(['--project', 'products/PackageHub', '--branch', 'leap-16.1', '--pr-id', '3600', '--no-dry-run', '--log-format', 'json'])  # noqa

        out = capsys.readouterr().out
        logs = [json.loads(line) for line in out.strip().split('\n') if line]
        assert logs[-1]['action'] == 'error'
        assert 'Remaining ids' in logs[-1]['reason']


def test_get_paged_stop_conditions():
    import plat.gitea
    api = plat.gitea.API('http://dummy', token='dummy')

    # 1. empty page stops
    with patch.object(api, 'get') as mock_get:
        mock_get.return_value = MagicMock(json=lambda: [])
        res = list(api.get_paged('path'))
        assert len(res) == 0
        assert mock_get.call_count == 1

    # 2. short page stops
    with patch.object(api, 'get') as mock_get:
        mock_get.return_value = MagicMock(json=lambda: [{'a': 1}])
        res = list(api.get_paged('path', limit=2))
        assert len(res) == 1
        assert mock_get.call_count == 1

    # 3. params passed
    with patch.object(api, 'get') as mock_get:
        mock_get.side_effect = [
            MagicMock(json=lambda: [{'a': 1}, {'a': 2}]),
            MagicMock(json=lambda: [])
        ]
        res = list(api.get_paged('path', params={'x': 'y'}, limit=2))
        assert len(res) == 2
        assert mock_get.call_count == 2
        mock_get.assert_any_call('path', params={'x': 'y', 'limit': 2, 'page': 1})
