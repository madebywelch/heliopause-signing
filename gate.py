"""Only runs on fresh runners with the workflow repository checked out."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import sys
import time
from urllib.request import Request, urlopen

repo = 'madebywelch/heliopause-signing'
game = 'madebywelch/heliopause'
env = os.environ
exe = 'HeliopauseSetup.exe'
baseline = '4a00bae144a0daa60098d01f8c5a5bbda80e2779'
previous = 'd3c0cbf4da36d10c8589d5f87b76d0dcd011f2a9'


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def api(path, body=None, project=repo, method=None):
    req = Request(f'https://api.github.com/repos/{project}/{path}'.rstrip('/'),
                  headers={'Authorization': 'Bearer ' + env['GH_TOKEN'],
                           'Content-Type': 'application/json'},
                  data=json.dumps(body).encode() if body else None, method=method)
    with urlopen(req, timeout=30) as response:
        return json.load(response)


def sha(value):
    require(re.fullmatch('[0-9a-f]{40}', value), 'Invalid commit')
    return value


def source(commit, name):
    url = f'https://raw.githubusercontent.com/{game}/{sha(commit)}/Tools/Updater/{name}'
    with urlopen(url, timeout=30) as response:
        return response.read().decode()


def version(commit):
    manifest = source(commit, 'Cargo.toml')
    return int(re.search(r'^version = "([1-9][0-9]{0,8})\.\d+\.\d+"$', manifest, re.M)[1])


def output(**values):
    with open(env['GITHUB_OUTPUT'], 'a') as stream:
        for key, value in values.items():
            print(f'{key}={value}', file=stream)


def ready():
    # Leave room for the entire 20-minute signing job after reservation.
    last = datetime.datetime.fromisoformat('2026-12-31T15:10:31+00:00').timestamp()
    for ref in api('git/matching-refs/tags/attempt-'):
        last = max(last, int(ref['ref'].split('-')[-1]))
    return time.time() - last >= 25 * 3600


def plan():
    require(api('')['visibility'] == 'public', 'Public repository required')
    commit = sha(api('commits/main', project=game)['sha'])
    number = version(commit)
    live = env['LIVE'] == 'true'
    if not live and number == 6:
        base = previous
    else:
        releases = api('releases?per_page=1')
        base = baseline
        if releases:
            release = releases[0]
            require(not release['draft'] and not release['prerelease'], 'Unfinished release')
            base = sha(release['body'].strip())
            require(release['tag_name'] == f'windows-{version(base)}', 'Bad release record')
    old = version(base)
    if number == old:
        return
    require(number == old + 1 and (not live or number >= 7), 'Unexpected version')
    if live and (api(f'git/matching-refs/tags/review-{number}-') or not ready()):
        return
    if 'SOURCE_DATE_EPOCH' not in source(commit, 'build.rs'):
        print('This source stamps the minute of its build, so the trial would find the public feed too old. Waits for a newer one.')
        return
    # The launcher refuses feeds older than itself. The public feed is newer than its source, but rarely newer than this build.
    newest = api('commits?path=Tools/Updater&per_page=1', project=game)[0]['commit']['committer']['date']
    made = int(datetime.datetime.fromisoformat(newest.replace('Z', '+00:00')).timestamp())
    output(number=number, commit=commit, base=base, made=made)


def check(path, signed=False):
    data = Path(path).read_bytes()
    require(64 <= len(data) <= 64 << 20, 'Wrong file size')
    pe = struct.unpack_from('<I', data, 60)[0]
    optional = pe + 24
    cert = optional + 144
    require(data[pe:pe+6] == b'PE\0\0\x64\x86' and data[optional:optional+2] == b'\x0b\x02'
            and len(data) >= cert + 8 and (data[cert:cert+8] != bytes(8)) == signed,
            'Wrong PE architecture or certificate table')
    with urlopen(f'https://raw.githubusercontent.com/{game}/{baseline}/Tools/Updater/release.pub',
                 timeout=30) as response:
        public = response.read()
    require(hashlib.sha256(public).hexdigest() ==
            '56265e1b708ae01adcd6577cee6fa6ed2ae71acb0fa2890e9a4bcb36f0f45769',
            'Release keys changed')
    if signed:
        start, size = struct.unpack_from('<II', data, cert)
        require(start >= cert + 8 and start + size == len(data), 'Unexpected signature layout')
        original = bytearray(data[:start])
        # LLVM emits a zero PE checksum and aligns the image to eight bytes.
        original[optional+64:optional+68] = bytes(4)
        original[cert:cert+8] = bytes(8)
        require(hashlib.sha256(original).hexdigest() == env['TESTED'], 'Signed image changed')
    keys = public.split()
    marker = f"HELIOPAUSE LAUNCHER {env['NUMBER']} REAL;".encode()
    require(data.startswith(b'MZ') and len(keys) == 2 and
            all(item in data for item in [marker, b'https://dl.playheliopause.com', *keys]),
            'Wrong Windows launcher, keys or address')
    return hashlib.sha256(data).hexdigest()


def tag(name):
    api('git/refs', {'ref': 'refs/tags/' + name, 'sha': env['GITHUB_SHA']})


def changes(commit):
    tree = api(f'contents/Tools?ref={sha(commit)}', project=game)
    folder = next(row for row in tree if row['name'] == 'Updater')
    files = api(f"git/trees/{sha(folder['sha'])}?recursive=1", project=game)
    require(not files['truncated'], 'Incomplete diff')
    return {row['path']: (row['sha'], row['mode']) for row in files['tree']
            if row['type'] != 'tree'}


def slack(message, stop=False):
    run = f"https://github.com/{repo}/actions/runs/{env['GITHUB_RUN_ID']}"
    blocks = [{'type': 'section', 'text': {'type': 'plain_text', 'text': message}},
              {'type': 'actions', 'elements': [{
                  'type': 'button', 'text': {'type': 'plain_text', 'text': 'Stop' if stop else 'Run'},
                  'url': run}]}]
    if stop:
        blocks[1]['elements'].append({
            'type': 'button', 'text': {'type': 'plain_text', 'text': 'Source diff'},
            'url': f"https://github.com/{game}/compare/{env['BASE']}...{env['COMMIT']}"})
    request = Request(env['SLACK'], data=json.dumps({'text': 'Windows launcher', 'blocks': blocks}).encode(),
                      headers={'Content-Type': 'application/json'})
    with urlopen(request, timeout=15) as response:
        require(response.read().strip() == b'ok', 'Slack refused notice')


def announce():
    before, after = changes(env['BASE']), changes(env['COMMIT'])
    paths = sorted(p for p in before.keys() | after.keys() if before.get(p) != after.get(p))
    summary = '\n'.join(('+' if p not in before else '-' if p not in after else 'M')
                        + ' ' + ascii(p) for p in paths)
    digest = env['TESTED']
    require(re.fullmatch('[0-9a-f]{64}', digest), 'Missing digest')
    live = env['LIVE'] == 'true'
    if live:
        tag(f"review-{env['NUMBER']}-{env['GITHUB_RUN_ID']}")
    label = 'Cancel this run within two hours to stop signing.' if live else 'Dry run only.'
    slack(f"Windows launcher {env['NUMBER']}  {env['COMMIT']}\n{label}\n"
          f"Unsigned SHA256 {digest}\nTools/Updater ({len(paths)} files)\n"
          + summary[:2200] + ('\nSee full diff' if len(summary) > 2200 else ''), True)
    output(sent=int(time.time()))


def validate():
    require(check('kit/real/' + exe) == env['TESTED'], 'Different Windows trial')


def reserve():
    require(time.time() - int(env['SENT']) >= 7200, 'Signing environment did not wait two hours')
    require(env['GITHUB_RUN_ATTEMPT'] == '1' and ready(), 'Retry or daily limit')
    require(api('commits/main')['sha'] == env['GITHUB_SHA'], 'Workflow changed')
    current = sha(api('commits/main', project=game)['sha'])
    require(changes(current) == changes(env['COMMIT']), 'Updater changed during review')
    require(version(env['COMMIT']) == int(env['NUMBER']), 'Wrong source')
    require(check('kit/real/' + exe) == env['TESTED'], 'Candidate changed')
    tag(f'attempt-{int(time.time())}')


def publish():
    path = Path('kit/real') / exe
    digest = check(path, signed=True)
    require(digest != env['TESTED'], 'Unsigned file')
    Path('SHA256SUMS').write_bytes(f'{digest}  {exe}\n'.encode())
    tag_name = 'windows-' + env['NUMBER']
    draft = api('releases', {'tag_name': tag_name, 'target_commitish': env['GITHUB_SHA'],
                             'name': tag_name, 'body': sha(env['COMMIT']), 'draft': True})
    release_id = int(draft['id'])
    for file in (path, Path('SHA256SUMS')):
        url = f'https://uploads.github.com/repos/{repo}/releases/{release_id}/assets?name={file.name}'
        data = file.read_bytes()
        request = Request(url, data=data, headers={'Authorization': 'Bearer ' + env['GH_TOKEN'],
                                                  'Content-Type': 'application/octet-stream'})
        with urlopen(request, timeout=90) as response:
            asset = json.load(response)
        require(asset['digest'] == 'sha256:' + hashlib.sha256(data).hexdigest(), 'Upload changed')
    api(f'releases/{release_id}', {'draft': False}, method='PATCH')


def broken(run):
    jobs = api(f'actions/runs/{run}/jobs?per_page=100')['jobs']
    return sorted(f"{job['name']}: " + next((step['name'] for step in job['steps'] if step['conclusion'] == 'failure'),
                                             'did not finish')
                  for job in jobs if job['conclusion'] in ('failure', 'timed_out'))


def failure():
    now = broken(env['GITHUB_RUN_ID'])
    past = [run for run in api('actions/workflows/windows.yml/runs?status=completed&per_page=5')['workflow_runs']
            if run['id'] < int(env['GITHUB_RUN_ID'])]
    if past and past[0]['conclusion'] == 'failure' and broken(past[0]['id']) == now:
        print('Same failure as the run before, already reported', now)
        return
    slack(f"Windows launcher {env['NUMBER'] or ''} was not released. Players keep the one they have.\n"
          + '\n'.join(now)[:1500] + '\nThe next try runs by itself within the hour. Repeats of this failure stay silent.')


if __name__ == '__main__':
    {'plan': plan, 'validate': validate, 'announce': announce, 'reserve': reserve, 'publish': publish,
     'failure': failure}[sys.argv[1]]()
