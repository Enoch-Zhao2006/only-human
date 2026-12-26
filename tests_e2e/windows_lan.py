"""Exercise an extracted Windows ZIP with its system browser as the actual host.

Run on a trusted LAN, using a visible interactive desktop with Chrome as the
default browser. No game Python imports, browser debugging, or direct commands
to the game API. All host actions go through the launcher and browser UI.
"""
import argparse
import hashlib
import os
from pathlib import Path
import re
import socket
import sys
import tempfile
import time
from urllib.parse import urlsplit
import zipfile

import psutil
import win32api
import win32con as wm
import win32gui as gui
import win32process
from pywinauto import Desktop
from playwright.sync_api import sync_playwright

TITLE = '全桌只有我是真人 · Only Human'
LAUNCHER = '全桌只有我是真人  ·  Only Human'
START = time.monotonic()


class Failure(Exception):
    """Safe diagnostic strings only. Never include invitations, URLs or player text."""


def log(*args):
    print(f'{time.monotonic()-START:5.1f}s', *args, flush=True)


def require(ok, message):
    if not ok:
        raise Failure(message)


def until(label, find, seconds=12):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        value = find()
        if value:
            return value
        time.sleep(.15)
    raise Failure('Timed out at ' + label)


def windows(test):
    matches = []

    def visit(hwnd, _):
        if gui.IsWindowVisible(hwnd) and test(hwnd):
            matches.append(hwnd)
    gui.EnumWindows(visit, None)
    return matches


def own_windows():
    return windows(lambda h: gui.GetClassName(h) == 'TkTopLevel'
                   and gui.GetWindowText(h) == LAUNCHER)


def pid_of(hwnd):
    return win32process.GetWindowThreadProcessId(hwnd)[1]


def verified_exe(archive, directory):
    sums = archive.with_name('SHA256SUMS.txt').read_text('ascii').split()
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    require(sums == [digest, archive.name], 'Checksum mismatch')
    with zipfile.ZipFile(archive) as package:
        for entry in package.namelist():
            path = (directory / entry).resolve()
            require(entry.startswith('OnlyHuman/') and path.is_relative_to(directory / 'OnlyHuman'),
                    'Unexpected ZIP path')
        require(package.testzip() is None, 'Corrupt archive')
        package.extractall(directory)
    exe = directory / 'OnlyHuman' / 'OnlyHuman.exe'
    require(exe.is_file(), 'Executable missing')
    log('Verified', archive.name, 'SHA256', digest)
    return exe


class Launcher:
    def __init__(self, exe):
        require(not own_windows(), 'Close existing game before this interactive test')
        os.startfile(str(exe), cwd=str(exe.parent.parent))
        self.hwnd = until('desktop window', own_windows)[0]
        self.app = psutil.Process(pid_of(self.hwnd))
        require(Path(self.app.exe()) == exe, 'Unexpected game process')
        self.handle = win32api.OpenProcess(wm.SYNCHRONIZE | 0x1000, False, self.app.pid)
        self.addresses = []

    def check(self):
        code = win32process.GetExitCodeProcess(self.handle)
        require(code == 259, f'Game exited before cleanup, exit code {code}')
        require(gui.IsWindow(self.hwnd) and pid_of(self.hwnd) == self.app.pid,
                'Launcher window disappeared while game process was running')

    def buttons(self):
        self.check()
        boxes = []

        def child(h, _):
            if gui.GetClassName(h) == 'Button' and gui.IsWindowVisible(h):
                x, y, r, b = gui.GetWindowRect(h)
                point = gui.ScreenToClient(self.hwnd, ((x+r)//2, (y+b)//2))
                boxes.append(point)
        gui.EnumChildWindows(self.hwnd, child, None)
        return boxes

    def page(self, count, x, y):
        w, h = gui.GetClientRect(self.hwnd)[2:]
        boxes = self.buttons()
        return len(boxes) == count and any(abs(px-x*w/644) < 6 and abs(py-y*h/554) < 6
                                           for px, py in boxes)

    def activate(self, count, x, y):
        window = self.hwnd
        until('launcher page', lambda: self.page(count, x, y))
        flags = wm.SWP_NOMOVE | wm.SWP_NOSIZE
        original = gui.GetCursorPos()
        point = None
        gui.SetWindowPos(window, wm.HWND_TOPMOST, 0, 0, 0, 0, flags)
        try:
            gui.ShowWindow(window, wm.SW_RESTORE)

            def uncovered():
                if not self.page(count, x, y):
                    return
                w, h = gui.GetClientRect(window)[2:]
                point = gui.ClientToScreen(window, (round(x*w/644), round(y*h/554)))
                target = gui.WindowFromPoint(point)
                if (target and pid_of(target) == self.app.pid and gui.GetClassName(target) == 'Button'
                        and gui.IsChild(window, target)):
                    return point, target

            time.sleep(.35)
            hit = uncovered()
            if not hit:
                # Never click an overlapping window. Only the native launcher
                # gets these messages. Both validated views use the second
                # focusable widget. The next view is checked before any input.
                require(self.page(count, x, y), 'Unexpected launcher page')
                owner = gui.GetWindow(window, wm.GW_CHILD)
                require(owner and pid_of(owner) == self.app.pid, 'No launcher control')
                log('Pointer unavailable, using scoped launcher keys')
                for key in (wm.VK_TAB, wm.VK_TAB, wm.VK_SPACE):
                    require(self.page(count, x, y), 'Launcher changed before keypress')
                    bits = (win32api.MapVirtualKey(key, 0) << 16) | 1
                    gui.PostMessage(owner, wm.WM_KEYDOWN, key, bits)
                    time.sleep(.025)
                    gui.PostMessage(owner, wm.WM_KEYUP, key, bits | 0xc0000000)
                    time.sleep(.055)
                time.sleep(.43)
                return
            point, target = hit
            win32api.SetCursorPos(point)
            time.sleep(.12)
            require(self.page(count, x, y) and gui.GetCursorPos() == point
                    and gui.WindowFromPoint(point) == target, 'Pointer or launcher moved')
            win32api.mouse_event(wm.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
            win32api.mouse_event(wm.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
            time.sleep(.12)
        finally:
            if point and gui.GetCursorPos() == point:
                win32api.SetCursorPos(original)
            if gui.IsWindow(window) and pid_of(window) == self.app.pid:
                gui.SetWindowPos(window, wm.HWND_NOTOPMOST, 0, 0, 0, 0, flags)

    def open_lan(self):
        time.sleep(.5)
        self.activate(5, 465, 312)
        until('LAN adapter picker', lambda: self.page(3, 320, 376))
        self.activate(3, 320, 376)
        until('LAN room controls', lambda: self.page(7, 320, 260))

        def listeners():
            self.check()
            addresses = [tuple(c.laddr) for c in self.app.net_connections(kind='tcp4')
                         if c.status == 'LISTEN']
            if len(addresses) == 2:
                return addresses
        self.addresses = until('both listeners', listeners)
        host = next((a for a in self.addresses if a[0] == '127.0.0.1'), None)
        require(host and host[1] != 8876, 'No alternate loopback listener')
        self.host = f'http://127.0.0.1:{host[1]}/'
        self.lan = next(a for a in self.addresses if a != host)
        require(self.lan[0] not in ('127.0.0.1', '0.0.0.0'), 'No separate LAN guest service')
        log('Launcher reached LAN room, both listeners active, alternate port selected')

    def close(self):
        self.check()
        gui.PostMessage(self.hwnd, wm.WM_CLOSE, 0, 0)

        def stopped():
            if win32process.GetExitCodeProcess(self.handle) != 259:
                return True
            for dialog in windows(lambda h: pid_of(h) == self.app.pid and gui.GetClassName(h) == '#32770'):
                if gui.GetWindowText(dialog) == '结束对局？':
                    gui.PostMessage(dialog, wm.WM_COMMAND, wm.IDYES, 0)
        until('game exit', stopped)
        code = win32process.GetExitCodeProcess(self.handle)
        self.handle.Close()
        require(code == 0, f'Unexpected exit code {code}')
        for address in self.addresses:
            with socket.socket() as test:
                test.settimeout(1)
                require(test.connect_ex(address) != 0, 'Game port still open')
        log('Game exited with code 0, verified closed listeners', len(self.addresses))


class HostUI:
    def __init__(self, launcher):
        self.launcher = launcher
        self.desktop = Desktop(backend='uia')
        self.window = None
        self.restored = set()
        self.last = 'no game window'

    def document(self):
        """Never keep a Document or control across actions or round changes."""
        self.launcher.check()
        self.last = 'game tab not selected'
        for h in windows(lambda w: TITLE in gui.GetWindowText(w)
                         and gui.GetClassName(w).startswith('Chrome_WidgetWin')):
            if self.window is not None and h != self.window:
                continue
            if gui.IsIconic(h):
                gui.ShowWindow(h, wm.SW_RESTORE)
                log('Restored minimized game browser')
            wrapper = self.desktop.window(handle=h).wrapper_object()
            self.last = 'browser withholding accessibility tree'
            docs = wrapper.descendants(control_type='Document')
            if not docs and h not in self.restored and TITLE in gui.GetWindowText(h):
                self.restored.add(h)
                gui.SetWindowPos(h, wm.HWND_TOP, 0, 0, 0, 0, wm.SWP_NOMOVE | wm.SWP_NOSIZE)
                continue
            for doc in docs:
                try:
                    url = doc.iface_value.CurrentValue
                except Exception:
                    continue
                if url.startswith(self.launcher.host) and TITLE in gui.GetWindowText(h):
                    self.window = h
                    self.last = 'matching document, waiting for control'
                    return doc

    def find(self, label, query):
        def lookup():
            doc = self.document()
            return query(doc) if doc else None
        try:
            return until(label, lookup)
        except Failure as exc:
            raise Failure(f'{exc} ({self.last})') from None

    def button(self, pattern):
        return self.find('host button ' + pattern, lambda doc: next(
            (b for b in doc.descendants(control_type='Button')
             if re.search(pattern, b.window_text()) and b.is_enabled()), None))

    def press(self, pattern):
        self.button(pattern).invoke()

    def invite(self, previous=None):
        def links(doc):
            for item in doc.descendants(control_type='Text'):
                value = item.window_text()
                if not value.startswith('http://') or '#invite=' not in value or value == previous:
                    continue
                addr = urlsplit(value)
                require((addr.hostname, addr.port) == self.launcher.lan, 'Not the game LAN listener')
                return value
        return self.find('LAN invitation', links)

    def speak(self, text):
        def input_box(doc):
            return next((e for e in doc.descendants(control_type='Edit')
                         if e.is_enabled() and e.element_info.name == '本轮发言'), None)
        edit = self.find('host speech input', input_box)
        edit.iface_value.SetValue(text)
        start = time.monotonic()

        def readback():
            latest = self.document()
            if not latest:
                return False
            active = input_box(latest)
            if not active:
                return False
            return active.iface_value.CurrentValue == text
        until('host input readback', readback, 6)
        log('Host text confirmed after', round(time.monotonic()-start, 3), 'seconds')
        self.press('提交发言')

    def close_tab(self):
        # Never send a global Ctrl+W. Only close our exact, selected host tab.
        if not self.window or not self.document():
            return
        wrapper = self.desktop.window(handle=self.window).wrapper_object()
        for tab in wrapper.descendants(control_type='TabItem'):
            if TITLE in tab.window_text() and tab.iface_selection_item.CurrentIsSelected:
                controls = tab.descendants(control_type='Button')
                if (len(controls) == 1 and re.search('关闭|Close', controls[0].window_text())
                        and self.document()):
                    controls[0].invoke()
                    return


def switch_during_submit(host, player):
    """Controlled comparison only. The cached document is never used for input."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread
    import uuid

    title = 'OnlyHumanTest-' + uuid.uuid4().hex[:12]

    class Blank(BaseHTTPRequestHandler):
        def do_GET(self):
            body = ('<title>' + title + '</title><p>Only Human LAN test. '
                    'This tab closes automatically after the second round starts.</p>').encode('ascii')
            self.send_response(200)
            self.send_header('Content-Type', 'text/html')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    cached = host.find('host before tab change', lambda doc: doc)
    with ThreadingHTTPServer(('127.0.0.1', 0), Blank) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        url = f'http://127.0.0.1:{server.server_port}/'
        try:
            os.startfile(url)
            until('temporary test tab', lambda: title in gui.GetWindowText(host.window))
            time.sleep(.8)
            player.click('#send')
            phase(player, 'speak', 3, 'state.waiting===2 && state.hostOnline')
            end = time.monotonic() + 10
            samples = fields = 0
            while time.monotonic() < end:
                require(title in gui.GetWindowText(host.window), 'Unexpected tab change')
                host.launcher.check()
                samples += 1
                try:
                    fields += bool(cached.descendants(control_type='Edit'))
                except Exception:
                    # A detached accessibility object also counts as unavailable.
                    pass
                time.sleep(.24)
            log('Round 2 running. Old host control visible in', fields, 'of', samples, 'checks')
            phase(player, 'speak', 3, 'state.waiting===2 && state.hostOnline')
        finally:
            server.shutdown()
            if title in gui.GetWindowText(host.window):
                root = host.desktop.window(handle=host.window).wrapper_object()
                for tab in root.descendants(control_type='TabItem'):
                    if title in tab.window_text() and tab.iface_selection_item.CurrentIsSelected:
                        buttons = tab.descendants(control_type='Button')
                        if len(buttons) == 1 and re.search('关闭|Close', buttons[0].window_text()):
                            buttons[0].invoke()
                            break
    host.button('提交发言')
    log('Reacquired the actual host tab and second-round form')


def phase(page, stage, serial, extra='true', seconds=12):
    """Read only the isolated client's normal UI state, never its credential."""
    def matches():
        return page.evaluate("""([stage, serial]) =>
            typeof state !== 'undefined' && state && state.stage === stage &&
            state.serial === serial && (""" + extra + ')', [stage, serial])
    try:
        until(f'guest {stage} #{serial} {extra}', matches, seconds)
    except Failure as error:
        view = page.evaluate('''() => typeof state === "undefined" || !state ? null :
            [state.stage, state.serial, state.sent, state.waiting, state.hostOnline]''')
        raise Failure(f'{error}, guest stage/serial/sent/waiting/hostOnline={view}') from None


def game(host, browser, options):
    play = host.invite()
    host.press('观众邀请')
    watch = host.invite(previous=play)
    clients = []
    for url in (play, watch):
        client = browser.new_page(is_mobile=True, has_touch=True, viewport={'width':375, 'height':812})
        client.set_default_timeout(15000)
        client.goto(url)
        client.click('#enter')
        client.wait_for_selector('.seating')
        clients.append(client)
    player, fan = clients
    phase(player, 'lobby', 1, 'state.n===2 && state.online===2 && !state.watch && state.observers===1')
    phase(fan, 'lobby', 1, 'state.watch')
    host.press('随机入座')
    log('Both roles joined, host started via default browser')
    turns = [('先给室友发个消息', '我就当没看见'), ('那我先回宿舍', '你别走啊')]
    for serial, (mine, theirs) in enumerate(turns, start=2):
        phase(player, 'speak', serial, '!state.sent && state.waiting===2')
        phase(fan, 'speak', serial)
        player.wait_for_selector('#words')
        if serial == 2:
            identity = player.inner_text('.who b')
            player.reload()
            player.wait_for_selector('#words')
            require(player.inner_text('.who b') == identity, 'Seat changed on refresh')
        host.speak(mine)
        # A successful UI Automation Invoke alone does not prove acceptance.
        for page in clients:
            phase(page, 'speak', serial, '!state.sent && state.waiting===1')
            require(mine not in page.inner_text('body'), 'Sealed speech disclosed')
        log('Host speech acknowledged independently, round', serial - 1)
        player.fill('#words', theirs)
        if options.minimize and serial == 2:
            require(host.document(), 'Host tab unavailable for recovery test')
            gui.ShowWindow(host.window, wm.SW_MINIMIZE)
            log('Minimized tested host between rounds')
        if options.switch_tab and serial == 2:
            switch_during_submit(host, player)
        else:
            player.click('#send')
        for page in clients:
            phase(page, 'speak' if serial == 2 else 'vote', serial + 1)
            require(page.locator('.line').count() == 6*(serial-1), 'Incorrect number of revealed lines')
            transcript = page.inner_text('#log')
            require(mine in transcript and theirs in transcript, 'Spoken line missing')
        if options.minimize and serial == 2:
            time.sleep(9)
            host.launcher.check()
            phase(player, 'speak', 3, 'state.hostOnline && state.waiting===2')
            log('Second round still running after 9 seconds')
    host.button('水豚|海豹|狐狸|黑猫|企鹅|兔子').iface_toggle.Toggle()
    host.press('确认投票')
    phase(player, 'vote', 4, 'state.waiting===1 && !state.sent')
    player.locator('[data-pick]:enabled').first.click()
    player.click('#vote')
    phase(fan, 'vote', 4, 'state.waiting===0 && state.audienceWaiting===1')
    fan.locator('[data-pick]').last.click()
    fan.locator('[data-star]').first.click()
    fan.click('#vote')
    for page in clients:
        phase(page, 'end', 5)
        page.wait_for_selector('.verdict')
        require(page.locator('.voter').count() == 6 and page.locator('.score.human').count() == 2,
                'Incomplete verdict')
        require(page.evaluate("""() => state.result.counts.reduce((a,b)=>a+b,0)===6 &&
            state.result.stars.reduce((a,b)=>a+b,0)===1 &&
            state.result.votes.every(([target])=>target!==null)"""), 'Missing ballots or audience star')
    log('Two rounds, 12 lines, 6 counted ballots, 2 humans, 1 audience star')
    host.press('再来一局')
    for page in clients:
        phase(page, 'lobby', 6)
    host.press('随机入座')
    for page in clients:
        phase(page, 'speak', 7, 'state.game===2 && state.history.length===0')
    player.wait_for_selector('#words')
    log('Rematch confirmed by both guest sessions')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path, help='Trusted Windows ZIP alongside SHA256SUMS.txt')
    parser.add_argument('--lan', action='store_true', required=True,
                        help='Allow binding the first LAN interface selected by the actual launcher')
    stress = parser.add_mutually_exclusive_group()
    stress.add_argument('--minimize', action='store_true', help='Minimize the host between rounds')
    stress.add_argument('--switch-tab', action='store_true', help='Open a temporary loopback test tab')
    args = parser.parse_args()
    require(sys.platform == 'win32', 'Windows only')
    with tempfile.TemporaryDirectory(prefix='游戏 测试 ') as tmp, socket.socket() as busy:
        exe = verified_exe(args.archive.resolve(), Path(tmp).resolve())
        busy.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            busy.bind(('127.0.0.1', 8876))
            busy.listen()
        except OSError as exc:
            if exc.winerror not in (10048, 10013):
                raise
        launcher = Launcher(exe)
        try:
            launcher.open_lan()
            host = HostUI(launcher)
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(channel='chrome', args=['--no-proxy-server'])
                    try:
                        game(host, browser, args)
                    finally:
                        browser.close()
            finally:
                if host.window:
                    host.close_tab()
        finally:
            launcher.close()
    log('PASS')


if __name__ == '__main__':
    try:
        main()
    except Failure as error:
        log('FAIL', error)
        sys.exit(1)
    except Exception as error:
        # Tracebacks from browser tools can contain the full invitation.
        import traceback
        frames = traceback.extract_tb(error.__traceback__)
        log('FAIL', type(error).__name__, 'driver lines',
            [f.lineno for f in frames if f.filename == __file__])
        sys.exit(1)
