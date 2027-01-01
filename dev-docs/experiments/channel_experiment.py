"""Throwaway test: which private channel works between plcc-rep and a program?

Delete this file before merging; the spec records its results.

Usage: python channel_experiment.py [LANG ...] [--carrier pipe|socket]
LANG is python, java, javascript, or haskell. The default is every one found.
"""
import os, secrets, shutil, signal, socket, subprocess, sys, tempfile, threading, time
from pathlib import Path

WIN = os.name == 'nt'
WORK = Path(__file__).resolve().parent / 'build'

PY = r'''
import os, sys
addr = sys.argv[1].split('|')
if addr[0] == 'die': sys.exit(4)
if addr[0] == 'pipe':
    r = open(addr[1], 'rb'); w = open(addr[2], 'wb')
else:
    import socket
    s = socket.create_connection(('127.0.0.1', int(addr[1])))
    r = s.makefile('rb'); w = s.makefile('wb')
def send(t): w.write(t.encode('utf-8') + b'\n'); w.flush()
if addr[0] == 'socket': send(addr[2])
send('ready')
for line in r:
    c = line.decode('utf-8').rstrip('\n')
    if c.startswith('echo '): send(c)
    elif c == 'print': print('7', end=''); sys.stdout.flush(); send('printed')
    elif c == 'read': send('read ' + sys.stdin.readline().strip())
    elif c == 'exit': sys.exit(3)
    elif c == 'busy':
        send('busy')
        while True: pass
'''

JS = r'''
const fs = require('fs'), net = require('net');
const addr = process.argv[2].split('|');
if (addr[0] === 'die') process.exit(4);
let sendRaw;
function send(t, then) {
  // Wait until everything the program printed has been written.
  process.stdout.write('', () => { sendRaw(t + '\n'); if (then) then(); });
}
function readLineSync() {
  const b = Buffer.alloc(1); let out = '';
  for (;;) {
    let n;
    try { n = fs.readSync(0, b, 0, 1); }
    catch (e) { if (e.code === 'EAGAIN') continue; if (e.code === 'EOF') return out; throw e; }
    if (n === 0 || b[0] === 10) return out.trim();
    out += b.toString('latin1');
  }
}
function handle(c) {
  if (c.startsWith('echo ')) send(c);
  else if (c === 'print') { process.stdout.write('7'); send('printed'); }
  else if (c === 'read') send('read ' + readLineSync());
  else if (c === 'exit') process.exit(3);
  else if (c === 'busy') send('busy', () => setTimeout(() => { for (;;); }, 50));
}
function feed(stream) {
  let parts = [];
  stream.on('data', (d) => {
    let i;
    while ((i = d.indexOf(10)) >= 0) {
      parts.push(d.subarray(0, i)); d = d.subarray(i + 1);
      const line = Buffer.concat(parts).toString('utf8'); parts = []; handle(line);
    }
    parts.push(d);
  });
  stream.on('end', () => process.exit(0));
  stream.on('error', () => process.exit(0));
}
if (addr[0] === 'pipe') {
  const r = fs.openSync(addr[1], 'r'), w = fs.openSync(addr[2], 'w');
  sendRaw = (t) => { let b = Buffer.from(t); while (b.length) b = b.subarray(fs.writeSync(w, b)); };
  feed(fs.createReadStream(null, { fd: r })); send('ready');
} else {
  const s = net.connect(Number(addr[1]), '127.0.0.1', () => { sendRaw(addr[2] + '\n'); send('ready'); });
  sendRaw = (t) => s.write(t); feed(s);
}
'''

JAVA = r'''
import java.io.*; import java.net.*; import java.nio.charset.StandardCharsets;
public class Child {
  static Writer w;
  static void send(String t) throws IOException { System.out.flush(); w.write(t + "\n"); w.flush(); }
  public static void main(String[] a) throws Exception {
    String[] addr = a[0].split("\\|");
    if (addr[0].equals("die")) System.exit(4);
    InputStream in; OutputStream out;
    if (addr[0].equals("pipe")) { in = new FileInputStream(addr[1]); out = new FileOutputStream(addr[2]); }
    else { Socket s = new Socket("127.0.0.1", Integer.parseInt(addr[1])); in = s.getInputStream(); out = s.getOutputStream(); }
    BufferedReader r = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8));
    w = new BufferedWriter(new OutputStreamWriter(out, StandardCharsets.UTF_8));
    if (addr[0].equals("socket")) send(addr[2]);
    send("ready");
    BufferedReader stdin = new BufferedReader(new InputStreamReader(System.in));
    String c;
    while ((c = r.readLine()) != null) {
      if (c.startsWith("echo ")) send(c);
      else if (c.equals("print")) { System.out.print("7"); send("printed"); }
      else if (c.equals("read")) { String l = stdin.readLine(); send("read " + (l == null ? "" : l.trim())); }
      else if (c.equals("exit")) System.exit(3);
      else if (c.equals("busy")) { send("busy"); long n = 0; while (true) n++; }
    }
  }
}
'''

HS_MAIN = r'''
import System.IO
import System.Environment
import System.Exit
import Data.List (isPrefixOf)
import Control.Concurrent (threadDelay)
@IMPORTS@

split :: String -> [String]
split s = case break (== '|') s of
  (x, _:rest) -> x : split rest
  (x, [])     -> [x]

main :: IO ()
main = do
  [arg] <- getArgs
  let addr = split arg
  case addr of
    ("die":_) -> exitWith (ExitFailure 4)
    _ -> return ()
  (r, w) <- connectTo addr
  mapM_ (\h -> hSetEncoding h utf8 >> hSetNewlineMode h noNewlineTranslation) [r, w]
  let send t = hFlush stdout >> hPutStrLn w t >> hFlush w
  case addr of
    ["socket", _, token] -> send token
    _ -> return ()
  send "ready"
  let loop = do
        eof <- hIsEOF r
        if eof then exitSuccess else do
          c <- hGetLine r
          handle c
          loop
      handle c
        | "echo " `isPrefixOf` c = send c
        | c == "print" = putStr "7" >> send "printed"
        | c == "read" = getLine >>= \l -> send ("read " ++ filter (/= '\r') l)
        | c == "exit" = exitWith (ExitFailure 3)
        | c == "busy" = send "busy" >> spin 0
        | otherwise = return ()
      spin :: Integer -> IO ()
      spin n = (if n `mod` 100000 == 0 then threadDelay 1 else return ()) >> spin (n + 1)
  loop

@CONNECT@
'''
HS_PIPE = ('', r'''
connectTo :: [String] -> IO (Handle, Handle)
connectTo ["pipe", a, b] = do
  r <- openFile a ReadMode
  w <- openFile b WriteMode
  return (r, w)
connectTo _ = error "bad address"
''')
HS_SOCKET = ('import Network.Socket', r'''
connectTo :: [String] -> IO (Handle, Handle)
connectTo ["socket", port, _] = do
  (ai:_) <- getAddrInfo (Just defaultHints { addrSocketType = Stream }) (Just "127.0.0.1") (Just port)
  s <- socket (addrFamily ai) (addrSocketType ai) (addrProtocol ai)
  connect s (addrAddress ai)
  setSocketOption s NoDelay 1
  h <- socketToHandle s ReadWriteMode
  return (h, h)
connectTo _ = error "bad address"
''')


def build(lang, carrier):
    """Return the command that runs this language's child."""
    WORK.mkdir(exist_ok=True)
    if lang == 'python':
        (WORK / 'child.py').write_text(PY, encoding='utf-8')
        return [sys.executable, str(WORK / 'child.py')]
    if lang == 'javascript':
        (WORK / 'child.js').write_text(JS, encoding='utf-8')
        return [shutil.which('node'), str(WORK / 'child.js')]
    if lang == 'java':
        (WORK / 'Child.java').write_text(JAVA, encoding='utf-8')
        subprocess.run([shutil.which('javac'), 'Child.java'], cwd=WORK, check=True)
        return [shutil.which('java'), '-cp', str(WORK), 'Child']
    d = WORK / f'hs-{carrier}'
    d.mkdir(exist_ok=True)
    imports, connect = HS_PIPE if carrier == 'pipe' else HS_SOCKET
    (d / 'Main.hs').write_text(HS_MAIN.replace('@IMPORTS@', imports).replace('@CONNECT@', connect), encoding='utf-8')
    dep = 'base' if carrier == 'pipe' else 'base, network'
    (d / 'child.cabal').write_text(
        'cabal-version: 3.0\nname: child\nversion: 0\n\nexecutable child\n  main-is: Main.hs\n'
        f'  build-depends: {dep}\n  default-language: Haskell2010\n', encoding='utf-8')
    (d / 'cabal.project').write_text('packages: .\n', encoding='utf-8')
    cabal = shutil.which('cabal')
    subprocess.run([cabal, 'build', '-v1'], cwd=d, check=True, stdout=sys.stderr)
    exe = subprocess.run([cabal, 'list-bin', 'child'], cwd=d, check=True, capture_output=True, text=True).stdout.strip()
    return [exe]


class Ended(Exception):
    """The child ended before it was ready."""


class PosixPipe:
    def __init__(self):
        self.dir = tempfile.mkdtemp(prefix='plcc-')
        self.a, self.b = os.path.join(self.dir, 'to'), os.path.join(self.dir, 'from')
        os.mkfifo(self.a, 0o600); os.mkfifo(self.b, 0o600)
        self.address = f'pipe|{self.a}|{self.b}'
        # Holding both ends means no open can block, and the child sees no early EOF.
        self.hold = os.open(self.a, os.O_RDWR)
        self.rfd = os.open(self.b, os.O_RDONLY | os.O_NONBLOCK)

    def connect(self, proc):
        buf = b''
        while not buf.endswith(b'\n'):
            try: d = os.read(self.rfd, 1)
            except BlockingIOError: d = b''
            if d: buf += d; continue
            if proc.poll() is not None: raise Ended
            time.sleep(0.005)
        # Now the child is the only reader, so writing to a dead child fails.
        wfd = os.open(self.a, os.O_WRONLY); os.close(self.hold)
        os.set_blocking(self.rfd, True)
        self.r, self.w = os.fdopen(self.rfd, 'rb'), os.fdopen(wfd, 'wb')
        return buf.decode().strip()

    def cleanup(self): shutil.rmtree(self.dir, ignore_errors=True)


class WindowsPipe:
    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self.k = k = ctypes.WinDLL('kernel32', use_last_error=True)
        self.ctypes = ctypes
        k.CreateNamedPipeW.restype = wintypes.HANDLE
        k.CreateNamedPipeW.argtypes = [wintypes.LPCWSTR] + [wintypes.DWORD] * 6 + [wintypes.LPVOID]
        k.ConnectNamedPipe.argtypes = [wintypes.HANDLE, wintypes.LPVOID]
        name = r'\\.\pipe\plcc-' + secrets.token_hex(8)
        self.a, self.b = name + '-to', name + '-from'
        FIRST, REJECT_REMOTE = 0x00080000, 0x8
        # Two-way (3): GHC asks for read access even to open a file for writing.
        self.ha = k.CreateNamedPipeW(self.a, 3 | FIRST, REJECT_REMOTE, 1, 65536, 65536, 0, None)
        self.hb = k.CreateNamedPipeW(self.b, 3 | FIRST, REJECT_REMOTE, 1, 65536, 65536, 0, None)
        if wintypes.HANDLE(-1).value in (self.ha, self.hb): raise ctypes.WinError(ctypes.get_last_error())
        self.address = f'pipe|{self.a}|{self.b}'

    def connect(self, proc):
        import msvcrt
        done = threading.Event(); died = []
        def watch():
            while not done.wait(0.02):
                if proc.poll() is not None:
                    died.append(1)
                    for path, mode in ((self.a, 'rb'), (self.b, 'wb')):   # release ConnectNamedPipe
                        try: open(path, mode, buffering=0).close()
                        except OSError: pass
                    return
        t = threading.Thread(target=watch, daemon=True); t.start()
        for h in (self.ha, self.hb):
            if not self.k.ConnectNamedPipe(h, None):
                e = self.ctypes.get_last_error()
                if e not in (535, 232): raise self.ctypes.WinError(e)   # already connected / closed
        done.set(); t.join()
        self.w = os.fdopen(msvcrt.open_osfhandle(self.ha, 0), 'wb')
        self.r = os.fdopen(msvcrt.open_osfhandle(self.hb, os.O_RDONLY), 'rb')
        line = b'' if died else self.r.readline()
        if not line: raise Ended
        return line.decode().strip()

    def cleanup(self): pass


class Socket:
    def __init__(self):
        self.srv = socket.socket(); self.srv.bind(('127.0.0.1', 0)); self.srv.listen(1)
        self.token = secrets.token_hex(16)
        self.address = f'socket|{self.srv.getsockname()[1]}|{self.token}'

    def connect(self, proc):
        self.srv.settimeout(0.05)
        while True:
            try: s, _ = self.srv.accept(); break
            except socket.timeout:
                if proc.poll() is not None: raise Ended
        s.settimeout(None); s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.r, self.w = s.makefile('rb'), s.makefile('wb'); s.close(); self.srv.close()
        assert self.r.readline().decode().strip() == self.token, 'wrong token'
        line = self.r.readline()
        if not line: raise Ended
        return line.decode().strip()

    def cleanup(self): pass


def make(carrier):
    return Socket() if carrier == 'socket' else WindowsPipe() if WIN else PosixPipe()


class Session:
    def __init__(self, cmd, carrier, **kw):
        self.ch = make(carrier)
        kw.setdefault('stderr', subprocess.DEVNULL); kw.setdefault('stdin', subprocess.DEVNULL)
        self.proc = subprocess.Popen(cmd + [self.ch.address], **kw)
        first = self.ch.connect(self.proc)
        assert first == 'ready', first

    def ask(self, text):
        self.ch.w.write(text.encode('utf-8') + b'\n'); self.ch.w.flush()
        return self.ch.r.readline().decode('utf-8').rstrip('\r\n')

    def close(self):
        for f in (self.ch.w, self.ch.r):
            try: f.close()
            except OSError: pass
        try: return self.proc.wait(10)
        finally: self.ch.cleanup()


def t_echo(cmd, c):
    s = Session(cmd, c)
    for text in ('echo hello', 'echo caf\u00e9 \u03bb \U0001f600', 'echo ' + 'x' * 1_000_000):
        got = s.ask(text)
        assert got == text, f'sent {len(text)} characters, got {len(got)}: {got[:40]!r}'
    assert s.close() == 0, 'nonzero status after the channel closed'

def t_speed(cmd, c):
    s = Session(cmd, c); t = time.time()
    for _ in range(100): s.ask('echo x')
    ms = (time.time() - t) * 10; s.close()
    return f'{ms:.2f} ms a round trip'

def t_read(cmd, c):
    s = Session(cmd, c, stdin=subprocess.PIPE)
    s.proc.stdin.write(b'from stdin\n'); s.proc.stdin.flush()
    got = s.ask('read'); assert got == 'read from stdin', repr(got)
    s.proc.stdin.close(); s.close()

def t_order_file(cmd, c):
    with tempfile.TemporaryFile() as f:
        s = Session(cmd, c, stdout=f)
        for _ in range(50):
            assert s.ask('print') == 'printed'; os.write(f.fileno(), b'|')
        s.close(); f.seek(0); got = f.read()
    assert got == b'7|' * 50, got[:60]

def t_order_pipe(cmd, c):
    r, w = os.pipe(); s = Session(cmd, c, stdout=w)
    for _ in range(50):
        assert s.ask('print') == 'printed'; os.write(w, b'|')
    s.close(); os.close(w); got = b''
    while d := os.read(r, 4096): got += d
    os.close(r); assert got == b'7|' * 50, got[:60]

def t_exit(cmd, c):
    s = Session(cmd, c)
    try: got = s.ask('exit')
    except OSError: got = ''
    assert got == '', got
    st = s.close(); assert st == 3, f'status {st}'

def t_die(cmd, c):
    ch = make(c); p = subprocess.Popen(cmd + ['die'], stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try: ch.connect(p); raise AssertionError('connected')
    except Ended: pass
    finally: ch.cleanup()
    assert p.wait() == 4

def alive(pid):
    if WIN:
        import ctypes
        k = ctypes.WinDLL('kernel32'); k.OpenProcess.restype = ctypes.c_void_p
        h = k.OpenProcess(0x1000, False, pid)
        if not h: return False
        code = ctypes.c_ulong(); k.GetExitCodeProcess(ctypes.c_void_p(h), ctypes.byref(code))
        k.CloseHandle(ctypes.c_void_p(h)); return code.value == 259
    try: os.kill(pid, 0)
    except ProcessLookupError: return False
    try: return Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()[0] != 'Z'
    except OSError: return True

def gone(pid, what):
    for _ in range(100):
        if not alive(pid): return
        time.sleep(0.05)
    os.kill(pid, signal.SIGTERM); raise AssertionError(f'{what}: the program kept running')

def holder(cmd, c, mode):
    return [sys.executable, str(Path(__file__).resolve()), '--hold', c, mode, *cmd]

def t_parent_killed(cmd, c):
    p = subprocess.Popen(holder(cmd, c, 'idle'), stdout=subprocess.PIPE, stdin=subprocess.DEVNULL)
    pid = int(p.stdout.readline()); p.kill(); p.wait(); gone(pid, 'parent killed')

def ctrl_c(cmd, c, mode):
    if WIN:
        out = WORK / 'pid.txt'; out.unlink(missing_ok=True)
        p = subprocess.Popen(holder(cmd, c, mode + '-win'), creationflags=subprocess.CREATE_NEW_CONSOLE)
        st = p.wait(15); pid = int(out.read_text())
    else:
        import pty
        m, sl = pty.openpty()
        def tty():
            os.setsid(); import fcntl, termios; fcntl.ioctl(0, termios.TIOCSCTTY, 0)
        p = subprocess.Popen(holder(cmd, c, mode), stdin=sl, stdout=subprocess.PIPE, preexec_fn=tty)
        os.close(sl); seen = []
        def drain():   # macOS: a program cannot finish exiting until its terminal output is read
            while True:
                try: d = os.read(m, 1024)
                except OSError: return
                if not d: return
                seen.append(d)
        threading.Thread(target=drain, daemon=True).start()
        pid = int(p.stdout.readline()); time.sleep(0.3); os.write(m, b'\x03')
        try: st = p.wait(15)
        except subprocess.TimeoutExpired:
            ps = subprocess.run(['ps', '-o', 'pid,ppid,pgid,tpgid,stat,command', '-p', f'{p.pid},{pid}'],
                                capture_output=True, text=True).stdout
            p.kill(); raise AssertionError(f'stuck; terminal showed {b"".join(seen)!r}\n{ps}')
    assert st == 130, f'status {st}'
    gone(pid, '^C')

def t_ctrl_c_idle(cmd, c): ctrl_c(cmd, c, 'idle')
def t_ctrl_c_busy(cmd, c): ctrl_c(cmd, c, 'busy')

def hold():
    c, mode, cmd = sys.argv[2], sys.argv[3], sys.argv[4:]
    try:
        kw = {}
        if mode.endswith('-win'):
            import ctypes
            k = ctypes.WinDLL('kernel32'); k.SetConsoleCtrlHandler(None, False)
        s = Session(cmd, c, stdin=None, **kw)
        if mode.startswith('busy'): assert s.ask('busy') == 'busy'
        if mode.endswith('-win'):
            (WORK / 'pid.txt').write_text(str(s.proc.pid))
            threading.Timer(0.5, lambda: k.GenerateConsoleCtrlEvent(0, 0)).start()
        else: print(s.proc.pid, flush=True)
        for _ in range(200): time.sleep(0.1)
        sys.exit(99)
    except KeyboardInterrupt: sys.exit(130)


TESTS = [t_echo, t_speed, t_read, t_order_file, t_order_pipe, t_exit, t_die,
         t_parent_killed, t_ctrl_c_idle, t_ctrl_c_busy]

def main():
    sys.stdout.reconfigure(errors='backslashreplace')
    args = sys.argv[1:]; carriers = ['pipe', 'socket']
    if '--carrier' in args:
        i = args.index('--carrier'); carriers = [args[i + 1]]; del args[i:i + 2]
    tests = TESTS
    if '--only' in args:
        i = args.index('--only'); tests = [t for t in TESTS if args[i + 1] in t.__name__]; del args[i:i + 2]
    need = {'python': 'python3', 'java': 'javac', 'javascript': 'node', 'haskell': 'cabal'}
    langs = args or [l for l, t in need.items() if l == 'python' or shutil.which(t)]
    for l in need:
        if l not in langs: print(f'SKIPPED {l}')
    print(sys.platform, sys.version.split()[0]); bad = 0
    for lang in langs:
        for c in carriers:
            try: cmd = build(lang, c)
            except Exception as e: print(f'FAIL {lang} {c} build: {e!r}'); bad += 1; continue
            for t in tests:
                box = []
                def go():
                    try: box.append(('PASS', t(cmd, c) or ''))
                    except BaseException as e: box.append(('FAIL', repr(e)))
                th = threading.Thread(target=go, daemon=True); th.start(); th.join(20)
                res, note = box[0] if box else ('HANG', '')
                bad += res != 'PASS'
                print(f'{res} {lang:10} {c:6} {t.__name__[2:]:13} {note}', flush=True)
    print('ALL PASS' if not bad else f'{bad} PROBLEMS'); sys.stdout.flush(); os._exit(bool(bad))

if __name__ == '__main__':
    hold() if sys.argv[1:2] == ['--hold'] else main()
