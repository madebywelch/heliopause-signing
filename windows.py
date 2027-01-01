"""Run the two update trials on a fresh, disposable Windows desktop."""
import ctypes
import hashlib
import http.server
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time

kit = Path('kit').resolve()
number = int(os.environ['NUMBER'])
live = Path(os.environ['LOCALAPPDATA']) / 'Programs/Heliopause'
if os.name != 'nt' or live.exists():
    raise SystemExit('Use a fresh Windows account.')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def turn():
    try:
        return json.loads((home / 'launcher/turn.json').read_text())
    except (OSError, ValueError):
        return {}


def wait(label, test):
    for _ in range(600):
        if test():
            print(label, flush=True)
            return
        time.sleep(.1)
    raise RuntimeError((label, turn()))


def click():
    return subprocess.Popen([home / 'Heliopause.exe'])


def window():
    return ctypes.windll.user32.FindWindowW(None, 'Heliopause Launcher')


class Server(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path.startswith('/feed.json'):
            hits.append(1)
        super().do_GET()


hits = []
server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Server)
threading.Thread(target=server.serve_forever, daemon=True).start()
os.environ.update(HELIOPAUSE_KEY=(kit / 'release.pub').read_text().strip(),
                  HELIOPAUSE_FEED=f'http://127.0.0.1:{server.server_port}')
for crash in (True, False):
    os.chdir(kit / ('sample' if crash else 'real'))
    home = Path(tempfile.mkdtemp()) if crash else live
    home.mkdir(parents=True, exist_ok=True)
    os.environ['HELIOPAUSE_HOME'] = str(home)
    shutil.copy(kit / 'Heliopause.exe', home / 'Heliopause.exe')
    process = click()
    wait('Previous launcher installed the candidate',
         lambda: (turn().get('trial') or {}).get('number') == number)
    trial = turn()['trial']
    slot = home / 'launcher' / trial['place'] / trial['run']
    if digest(slot) != digest(Path('HeliopauseSetup.exe')):
        raise RuntimeError('Installed slot differs from the candidate')
    print('Installed SHA-256', digest(slot))
    process.terminate()
    process.wait(10)
    if crash:
        slot.with_suffix('.fault').write_text('crash')
    else:
        # The kit's feed is minutes old and newer than the public one. A player's launcher never saw it, so forget it.
        state = json.loads((home / 'state.json').read_text())
        state['serial'] = 0
        (home / 'state.json').write_text(json.dumps(state))
    click().wait(20)
    if crash:
        wait('Trial started', lambda: turn().get('stage') == 'Opened')
        time.sleep(4)
        before = len(hits)
        process = click()
        wait('Previous launcher back after crash',
             lambda: 3 in turn().get('fails', {}).values() and not turn().get('trial')
             and len(hits) > before and process.poll() is None and window())
        process.terminate()
        process.wait(10)
    else:
        wait('Candidate accepted public feed and showed its window',
             lambda: (turn().get('good') or {}).get('number') == number
             and turn().get('doubt') == 0 and window())
