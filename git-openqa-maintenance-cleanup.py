import argparse
import json
import logging
import os
import re

from datetime import datetime, timedelta, timezone
from dateutil.parser import isoparse
from urllib.parse import urlparse

from plat.gitea import API, PullRequestAPI


def get_token():
    token_file = os.environ.get('GITEA_TOKEN_FILE')
    if token_file and os.path.exists(token_file):
        with open(token_file, 'r') as f:
            return f.read().strip()
    return os.environ.get('GITEA_TOKEN')


def plan_actions(pr, timeline, reviews, myself, reviewer, older_than, now):
    if pr.get('base', {}).get('label') != pr.get('_expected_branch') or \
       pr.get('base', {}).get('repo', {}).get('full_name') != pr.get('_expected_project'):
        return 'wrong-target'

    timeline = sorted(timeline, key=lambda x: x.get('id', 0))

    last_push_time = isoparse(pr['created_at'])
    for event in timeline:
        if event.get('type') == 'pull_push':
            last_push_time = isoparse(event['created_at'])

    if now - last_push_time < timedelta(days=older_than):
        return 'too-recent'

    reviewer_reviews = [r for r in reviews if r.get('user', {}).get('login') == reviewer]
    reviewer_reviews = sorted(reviewer_reviews, key=lambda x: x.get('id', 0))
    if reviewer_reviews:
        newest_review = reviewer_reviews[-1]
        if newest_review.get('state') == 'APPROVED' and \
           not newest_review.get('dismissed', False) and \
           newest_review.get('commit_id') == pr.get('head', {}).get('sha'):
            return 'already-approved'

    candidates = []
    overview_re = re.compile(r'https?://\S+/tests/overview\?\S+')
    for event in timeline:
        if event.get('type') == 'comment' and \
           event.get('user', {}).get('login') == myself and \
           isoparse(event['created_at']) > last_push_time and \
           overview_re.search(event.get('body', '')):
            candidates.append(event)

    if not candidates:
        return 'no-bot-comments'

    return [c['id'] for c in candidates]


def log_record(fmt, record):
    if fmt == 'json':
        print(json.dumps(record))
    else:
        print(' '.join(f'{k}={v}' for k, v in record.items()))


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--myself', default='openqa-maintenance')
    parser.add_argument('--reviewer', default='qam-openqa-review')
    parser.add_argument('--project', required=True)
    parser.add_argument('--branch', required=True)
    parser.add_argument('--pr-id', type=int)
    parser.add_argument('--gitea', default='https://src.opensuse.org')
    parser.add_argument('--older-than', type=int, default=7)
    parser.add_argument('--no-dry-run', action='store_true')
    parser.add_argument('--log-format', choices=['text', 'json'], default='text')
    parser.add_argument('--verbose', action='store_true')
    args = parser.parse_args(argv)

    if args.verbose:
        logging.basicConfig(level=logging.DEBUG)
    else:
        logging.basicConfig(level=logging.INFO)

    token = get_token()
    api = API(args.gitea, token=token)
    pr_api = PullRequestAPI(api)

    try:
        user_info = api.get('user').json()
        logging.info(f"Logged in as {user_info.get('login')}")
    except Exception as e:
        logging.warning(f"Failed to get user info: {e}")

    owner, repo = args.project.split('/', 1)

    if args.pr_id:
        pulls = [pr_api.get_pull(owner, repo, args.pr_id)]
        args.older_than = 0
    else:
        pulls = list(pr_api.list_open_pulls(owner, repo, args.branch))

    now = datetime.now(timezone.utc)
    overview_re = re.compile(r'(https?://\S+)/tests/overview\?\S+')

    for pr in pulls:
        pr['_expected_project'] = args.project
        pr['_expected_branch'] = args.branch

        pr_id = pr['number']
        timeline = list(pr_api.get_timeline(owner, repo, pr_id))
        reviews = list(pr_api.get_reviews(owner, repo, pr_id))

        actions = plan_actions(pr, timeline, reviews, args.myself, args.reviewer, args.older_than, now)

        if isinstance(actions, str):
            log_record(args.log_format, {
                'pr': pr_id,
                'project': args.project,
                'action': 'skip',
                'dry_run': not args.no_dry_run,
                'reason': actions
            })
            continue

        comment_ids = actions

        # Request review
        try:
            if not args.no_dry_run:
                pass
            else:
                pr_api.request_reviewers(owner, repo, pr_id, [args.reviewer])
            log_record(args.log_format, {
                'pr': pr_id,
                'project': args.project,
                'action': 'request_review',
                'dry_run': not args.no_dry_run,
                'reason': ''
            })
        except Exception as e:
            logging.error(f"Failed to request review for PR {pr_id}: {e}")
            log_record(args.log_format, {
                'pr': pr_id,
                'project': args.project,
                'action': 'error',
                'dry_run': not args.no_dry_run,
                'reason': str(e)
            })
            continue

        # Delete comments
        for cid in comment_ids:
            event = next((e for e in timeline if e.get('id') == cid), None)
            instance = ''
            if event:
                match = overview_re.search(event.get('body', ''))
                if match:
                    parsed_url = urlparse(match.group(1))
                    instance = parsed_url.netloc

            try:
                if not args.no_dry_run:
                    pass
                else:
                    pr_api.delete_comment(owner, repo, cid)
                log_record(args.log_format, {
                    'pr': pr_id,
                    'project': args.project,
                    'action': 'delete_comment',
                    'dry_run': not args.no_dry_run,
                    'reason': '',
                    'comment_id': cid,
                    'comment_created_at': event.get('created_at', '') if event else '',
                    'comment_url': f"{args.gitea}/{args.project}/pulls/{pr_id}#issuecomment-{cid}",
                    'instance': instance
                })
            except Exception as e:
                logging.error(f"Failed to delete comment {cid} for PR {pr_id}: {e}")
                remaining_ids = [i for i in comment_ids if i >= cid]
                log_record(args.log_format, {
                    'pr': pr_id,
                    'project': args.project,
                    'action': 'error',
                    'dry_run': not args.no_dry_run,
                    'reason': f"Remaining ids: {remaining_ids}"
                })
                break


if __name__ == "__main__":
    main()
