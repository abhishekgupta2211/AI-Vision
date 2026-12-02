"""Launch commands and the production front proxy keep the client address honest (security review ACI-01, ACI-08).

- Every uvicorn command line in the repository passes --no-proxy-headers: uvicorn otherwise rewrites the client address
  from X-Forwarded-For for connections from 127.0.0.1, which is where the Next dev server connects from. The app also
  defends itself (api/app.py ClientAddressMiddleware); the flag keeps the two from disagreeing. Detected forms: python
  -m uvicorn, a uvicorn executable (bare or with any path, with or without .exe) followed by a module:attr app, quoted
  argv arrays ("-m", "uvicorn") in any text file, argv lists in Python (also through a name bound to "uvicorn"), and
  JSON launch configurations (an argv array, or an object whose executable is uvicorn).
- An in-process uvicorn.run()/uvicorn.Config() outside test code passes proxy_headers=False for the same reason (tests
  keep uvicorn's default on purpose, to prove the app's own defence); so does run/Config imported from uvicorn, and a
  uvicorn.Server outside tests needs a Config with proxy_headers=False in the same file.
- infrastructure/caddy/Caddyfile.production.template overwrites X-Forwarded-For in every reverse_proxy, removes a
  client's X-Real-IP and Forwarded, trusts PROXY protocol only from 127.0.0.1 and never routes the internal API.
"""
from __future__ import annotations

import ast
import json
import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FLAG = "--no-proxy-headers"
TEXT_SUFFIXES = {".py", ".ps1", ".psm1", ".sh", ".cmd", ".bat", ".md", ".txt", ".toml", ".yaml", ".yml", ".json", ".ini", ".cfg"}

# Launchers owned by other work streams that do not pass the flag yet, keyed by (file, exact text of the launcher), so
# a NEW unflagged launcher in the same file is still caught. Each entry is removed once its owner adds the flag (a stale
# entry fails test_pending_entries_still_match_a_launcher); nothing else may be added here.
PENDING: dict[tuple[str, str], str] = {}
# Not product launchers: the Phase 0 spikes start a stand-in API (tests/spikes/standins/api_app.py) that has no rate
# limits, sessions or audit, and their evidence is frozen with the P0 close-out.
EXEMPT_PREFIXES = ("tests/spikes/",)
SELF = "tests/repo/test_launchers.py"


def _repo_files() -> list[str]:
    out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "--cached", "--others", "--exclude-standard"],
                         check=True, capture_output=True, text=True).stdout
    return sorted({p for p in out.splitlines() if Path(p).suffix.lower() in TEXT_SUFFIXES and (ROOT / p).is_file()})


def _logical_lines(text: str) -> list[tuple[int, int, str]]:
    """(first line number, start offset, text) per logical line: shell continuations (trailing \\, ` or ^) joined."""
    out, buf, start, start_off, off = [], "", 0, 0, 0
    for n, line in enumerate(text.splitlines(keepends=True), 1):
        body = line.rstrip("\r\n")
        if not buf:
            start, start_off = n, off
        off += len(line)
        stripped = body.rstrip()
        if stripped.endswith(("\\", "`", "^")):
            buf += stripped[:-1] + " "
            continue
        out.append((start, start_off, buf + body))
        buf = ""
    if buf:
        out.append((start, start_off, buf))
    return out


APP_SPEC = r"['\"]?[A-Za-z_][\w.]*:[A-Za-z_]\w*\b"
TEXT_COMMAND = re.compile(
    r"(?<![\w-])-m\s+uvicorn\b"                                                      # python -m uvicorn
    r"|(?:^|[\s&;|(`'\"=])(?:[^\s'\"`&;|()]*[/\\])?uvicorn(?:\.exe)?['\"]?\s(?:\S*\s)*?" + APP_SPEC +  # [path/]uvicorn[.exe] ... a:b
    r"|['\"]-m['\"]\s*,\s*['\"]uvicorn['\"]")                                         # "-m", "uvicorn" in an argv array
_OPEN, _CLOSE = "([", ")]"
SPAN_MAX = 4000


def _enclosing(text: str, pos: int) -> str | None:
    """The innermost (...) or [...] around pos (an argv array that spans lines), or None."""
    depth, i = 0, pos
    while i > 0 and pos - i < SPAN_MAX:
        i -= 1
        ch = text[i]
        if ch in _CLOSE:
            depth += 1
        elif ch in _OPEN:
            if depth == 0:
                break
            depth -= 1
    else:
        return None
    if text[i] not in _OPEN:
        return None
    depth, j = 0, i
    while j < len(text) and j - i < SPAN_MAX:
        ch = text[j]
        if ch in _OPEN:
            depth += 1
        elif ch in _CLOSE:
            depth -= 1
            if depth == 0:
                return text[i:j + 1]
        j += 1
    return None


def _text_offenders(rel: str, text: str) -> list[tuple[str, int, str]]:
    found = []
    for n, off, line in _logical_lines(text):
        m = TEXT_COMMAND.search(line)
        if not m or FLAG in line:
            continue
        span = _enclosing(text, off + min(m.start(), len(line))) if '"-m"' in m.group(0) or "'-m'" in m.group(0) else None
        if span is not None and FLAG in span:
            continue
        found.append((rel, n, line.strip()))
    return found


def _strings(node, names: dict[str, str]) -> list[str | None]:
    out = []
    for e in node.elts:
        if isinstance(e, ast.Constant) and isinstance(e.value, str):
            out.append(e.value)
        elif isinstance(e, ast.Name) and e.id in names:
            out.append(names[e.id])
        else:
            out.append(None)
    return out


def _is_test_code(rel: str) -> bool:
    return any(part == "tests" or part.startswith("tests_") for part in Path(rel).parts[:-1])


def _is_uvicorn_exe(value: str | None) -> bool:
    return isinstance(value, str) and re.split(r"[/\\]", value.strip())[-1].lower() in ("uvicorn", "uvicorn.exe")


_APP_ARG = re.compile(r"^[A-Za-z_][\w.]*:[A-Za-z_]\w*$")
EXE_KEYS = re.compile(r"(?i)exec|command|program|runtime|cmd")  # JSON keys that name what is launched


def _argv_offends(items: list[str | None]) -> bool:
    """An argv that runs uvicorn: "-m", "uvicorn" anywhere, or a uvicorn executable first followed by a module:attr app
    (so a tuple of logger names such as ("uvicorn", "uvicorn.error") is not one), and no flag."""
    module = any(a == "-m" and b == "uvicorn" for a, b in zip(items, items[1:]))
    exe = bool(items) and _is_uvicorn_exe(items[0]) and any(isinstance(i, str) and _APP_ARG.match(i) for i in items[1:])
    return (module or exe) and FLAG not in items


def _python_offenders(rel: str, text: str) -> list[tuple[str, int, str]]:
    """argv lists such as [PY, "-m", "uvicorn", ...] (also with the module in a name bound to "uvicorn") without the
    flag, and in-process uvicorn servers without proxy_headers=False outside test code."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    names = {t.id: n.value.value for n in ast.walk(tree) if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant)
             and isinstance(n.value.value, str) for t in n.targets if isinstance(t, ast.Name)}
    imported = {}  # local name -> uvicorn attribute, for `from uvicorn import run, Config as C, Server`
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom) and n.module == "uvicorn":
            imported.update({a.asname or a.name: a.name for a in n.names})
    found, servers, compliant_config = [], [], False
    test_code = _is_test_code(rel)
    for node in ast.walk(tree):
        if isinstance(node, (ast.List, ast.Tuple)):
            if _argv_offends(_strings(node, names)):
                found.append((rel, node.lineno, ast.get_source_segment(text, node) or ""))
        elif isinstance(node, ast.Call) and not test_code:
            f = node.func
            attr = (f.attr if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id == "uvicorn"
                    else imported.get(f.id) if isinstance(f, ast.Name) else None)
            if attr in ("run", "Config"):
                off = {k.arg: k.value for k in node.keywords}.get("proxy_headers")
                if isinstance(off, ast.Constant) and off.value is False:
                    compliant_config = compliant_config or attr == "Config"
                else:
                    found.append((rel, node.lineno, f"in-process uvicorn.{attr} without proxy_headers=False"))
            elif attr == "Server":
                servers.append(node.lineno)
    if not compliant_config:
        found += [(rel, n, "uvicorn.Server without a uvicorn.Config(proxy_headers=False) in this file") for n in servers]
    return found


def _json_offenders(rel: str, text: str) -> list[tuple[str, int, str]]:
    """JSON launch configurations: an argv array that runs uvicorn, or an object whose executable is uvicorn, without
    the flag in its argument arrays (a file that is not plain JSON, such as JSON with comments, is left to the text
    detector)."""
    try:
        data = json.loads(text)
    except ValueError:
        return []
    found, stack = [], [data]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            if any(_is_uvicorn_exe(v) for k, v in node.items() if EXE_KEYS.search(str(k))):
                arrays = [v for v in node.values() if isinstance(v, list)]
                if not any(FLAG in a for a in arrays):
                    found.append((rel, 0, json.dumps(node)[:200]))
            stack.extend(node.values())
        elif isinstance(node, list):
            if _argv_offends([v if isinstance(v, str) else None for v in node]):
                found.append((rel, 0, json.dumps(node)[:200]))
            stack.extend(node)
    return found


def _file_offenders(rel: str, text: str) -> list[tuple[str, int, str]]:
    hits = _text_offenders(rel, text)
    if rel.endswith(".py"):
        hits += _python_offenders(rel, text)
    if rel.endswith(".json"):
        hits += _json_offenders(rel, text)
    return hits


def _offenders() -> list[tuple[str, int, str]]:
    found = []
    for rel in _repo_files():
        if rel.startswith(EXEMPT_PREFIXES) or rel == SELF:
            continue
        text = (ROOT / rel).read_text(encoding="utf-8", errors="ignore")
        if "uvicorn" in text:
            found += _file_offenders(rel, text)
    return found


def _pending_key(offender: tuple[str, int, str]):
    rel, _, line = offender
    return next((key for key in PENDING if key[0] == rel and key[1] in line), None)


def test_every_uvicorn_command_line_disables_proxy_headers() -> None:
    offenders = [f"{rel}:{n}: {line[:160]}" for rel, n, line in _offenders() if _pending_key((rel, n, line)) is None]
    assert not offenders, f"uvicorn launched without {FLAG}: {offenders}"


def test_pending_entries_still_match_a_launcher() -> None:
    """A PENDING entry whose launcher was fixed (or moved) must be removed, so the list cannot quietly exempt a new one."""
    used = {_pending_key(o) for o in _offenders()}
    stale = [key for key in PENDING if key not in used]
    assert not stale, f"remove these PENDING entries, their launchers no longer offend: {stale}"


def _lines(hits) -> list[str]:
    return [f"{rel}:{n}" for rel, n, _ in hits]


def test_the_launcher_check_finds_what_it_must() -> None:
    """The detectors themselves: argv lists, shell lines with continuations, path-prefixed executables, quoted argv
    arrays in JSON and PowerShell, JSON launch objects, and in-process servers."""
    py = _python_offenders
    assert _lines(py("scripts/x.py", 'cmd = [PY, "-m", "uvicorn", "--factory", "a:b"]\n')) == ["scripts/x.py:1"]
    assert py("scripts/x.py", f'cmd = [PY, "-m", "uvicorn", "a:b", "{FLAG}"]\n') == []
    assert _lines(py("scripts/x.py", 'MOD = "uvicorn"\ncmd = [PY, "-m", MOD, "a:b"]\n')) == ["scripts/x.py:2"]
    assert _lines(py("scripts/x.py", 'cmd = [".venv/bin/uvicorn", "a:b"]\n')) == ["scripts/x.py:1"]
    assert py("backend/tests/x.py", 'names = ("uvicorn", "uvicorn.error", "uvicorn.access")\n') == []   # not an argv
    assert py("backend/x.py", "import uvicorn\nuvicorn.run(app, host='127.0.0.1')\n")
    assert not py("backend/x.py", "import uvicorn\nuvicorn.run(app, proxy_headers=False)\n")
    assert not py("backend/tests/x.py", "import uvicorn\nuvicorn.Config(app, proxy_headers=True)\n")
    assert py("backend/x.py", "from uvicorn import run\nrun(app)\n")
    assert py("backend/x.py", "from uvicorn import Config as C\nC(app, port=1)\n")
    assert not py("backend/x.py", "from uvicorn import run\nrun(app, proxy_headers=False)\n")
    assert py("backend/x.py", "import uvicorn\nuvicorn.Server(cfg)\n")
    assert not py("backend/x.py", "import uvicorn\ncfg = uvicorn.Config(app, proxy_headers=False)\nuvicorn.Server(cfg)\n")
    txt = _text_offenders
    assert _lines(txt("README.md", "python \\\n  -m uvicorn --factory a:b --port 8000\n")) == ["README.md:1"]
    assert txt("README.md", f"python \\\n  -m uvicorn --factory a:b \\\n  {FLAG}\n") == []
    assert _lines(txt("run.ps1", "uvicorn api.app:app --port 8000\n")) == ["run.ps1:1"]
    assert _lines(txt("run.ps1", "& .local/.venv/Scripts/uvicorn.exe --factory aivision_backend.api.app:create_app\n")) == ["run.ps1:1"]
    assert _lines(txt("run.sh", ".local/.venv/bin/uvicorn a.b:create_app --port 1\n")) == ["run.sh:1"]
    assert _lines(txt("x.ps1", '$argv = @("-m","uvicorn","--factory","a:b")\n')) == ["x.ps1:1"]
    assert _lines(txt("x.ps1", '$argv = @(\n  "-m", "uvicorn",\n  "--factory", "a:b"\n)\n')) == ["x.ps1:2"]
    assert txt("x.ps1", f'$argv = @(\n  "-m", "uvicorn",\n  "{FLAG}"\n)\n') == []
    assert txt("notes.md", "One uvicorn worker, no --reload.\n") == []
    assert txt("notes.md", "uvicorn listens at http://127.0.0.1:8000 by default.\n") == []
    launch = json.dumps({"configurations": [{"name": "api", "runtimeExecutable": "python",
                                             "runtimeArgs": ["-m", "uvicorn", "--factory", "a:b"], "port": 8000}]}, indent=2)
    assert _file_offenders(".claude/launch.json", launch)                                    # text and JSON detectors
    exe_obj = json.dumps({"configurations": [{"runtimeExecutable": ".venv/Scripts/uvicorn.exe", "runtimeArgs": ["a:b"]}]})
    assert _json_offenders("launch.json", exe_obj)
    assert _json_offenders("deps.json", json.dumps([{"name": "uvicorn", "version": "0.54.0"}, {"server": "uvicorn"}])) == []
    fixed = json.dumps({"configurations": [{"runtimeExecutable": "uvicorn", "runtimeArgs": ["a:b", FLAG]},
                                           {"runtimeArgs": ["-m", "uvicorn", "a:b", FLAG]}]})
    assert _file_offenders("launch.json", fixed) == []
    # PENDING is keyed by text: a second, new launcher in a pending file is still an offender
    rel = "tests/e2e/test_web_events.py"
    new = (rel, 999, '[str(PY), "-m", "uvicorn", "--factory", "some.other:create_app"]')
    assert _pending_key(new) is None


# --- production front proxy -------------------------------------------------------------------------------------------

CADDY = ROOT / "infrastructure" / "caddy" / "Caddyfile.production.template"


def _blocks(text: str, keyword: str) -> list[str]:
    """Bodies of `keyword ... { ... }` blocks (brace matched)."""
    out = []
    for m in re.finditer(rf"^\s*{keyword}\b[^\n{{]*\{{", text, re.M):
        depth, i = 1, m.end()
        while depth and i < len(text):
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            i += 1
        out.append(text[m.end():i - 1])
    return out


def _caddy_text() -> str:
    return "\n".join(line.split("#", 1)[0] for line in CADDY.read_text(encoding="utf-8").splitlines())


def test_caddy_template_overwrites_forwarded_for_in_every_proxy() -> None:
    text = _caddy_text()
    proxies = _blocks(text, "reverse_proxy")
    assert len(proxies) >= 2, "expected the API and web upstreams"
    for body in proxies:
        lines = {" ".join(line.split()) for line in body.splitlines() if line.strip()}
        assert "header_up X-Forwarded-For {remote_host}" in lines, body
        assert {"header_up -X-Real-IP", "header_up -Forwarded"} <= lines, body
    upstreams = set(re.findall(r"reverse_proxy\s+(\S+)", text))
    assert upstreams == {"127.0.0.1:8000", "127.0.0.1:3100"}, upstreams  # the internal API (8001) is never routed
    assert "8001" not in text and re.search(r"handle /internal/\*\s*\{\s*respond 404", text)
    pp = _blocks(text, "proxy_protocol")
    assert len(pp) == 1 and " ".join(pp[0].split()).count("allow 127.0.0.1/32") == 1 and "0.0.0.0/0" not in pp[0]


def test_caddy_template_is_valid_for_the_pinned_caddy(tmp_path) -> None:
    """Runs the pinned Caddy from .tools (no download) on a filled-in copy; skipped where the tool is not installed."""
    exe = ROOT / ".tools" / "caddy-2.11.9" / ("caddy.exe" if os.name == "nt" else "caddy")
    if not exe.exists():
        pytest.skip("pinned Caddy is not installed in .tools")
    env = {**os.environ, "AIV_APP_HOST": "app.example.com", "AIV_API_HOST": "api.example.com", "AIV_ACME_EMAIL": "ops@example.com",
           "XDG_DATA_HOME": str(tmp_path / "data"), "XDG_CONFIG_HOME": str(tmp_path / "config"), "HOME": str(tmp_path),
           "APPDATA": str(tmp_path / "appdata")}
    r = subprocess.run([str(exe), "adapt", "--adapter", "caddyfile", "--config", str(CADDY), "--validate"], env=env,
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-2000:]
    assert '"X-Forwarded-For":["{http.request.remote.host}"]' in r.stdout.replace(" ", "")
