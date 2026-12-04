#!/usr/bin/env python3
"""Open the pinned WordPress site's dashboard, logged in, through a one-use ticket (D07 T02 section 2).

Installed by the Conclave-SDK WordPress kit. It makes a token of 64 lower-case hex characters and its SHA-256 digest,
stores only the digest on the site (one option, 60 seconds, the one WordPress user the pin names) through the pinned
SSH connection, and opens `<site url>/?conclave_ticket=<token>`, which the ticket login plugin
(`tools/ticket-login/conclave-ticket-login.php`) redeems once upon reaching WordPress. The opener never puts the token
in an argument, local output or local log, writing it only to the browser's private redirect page; over HTTPS the
browser redeems `?conclave_ticket=<token>`, which web-server or proxy access logs may record, so security rests on
one-use consumption upon reaching WordPress and the 60-second expiry. When the browser cannot be started the ticket is
removed again; `--check` stores a ticket, removes it again and opens nothing.

It runs in WSL or on Linux: the pinned SSH hands its password to `sshpass` on a private pipe, which native Windows
has not, so there it refuses before it makes a ticket.

    python3 scripts/open-dashboard.py                         open the dashboard in the browser, logged in
    python3 scripts/open-dashboard.py --check                 prove the site stores and removes a ticket; open nothing
    python3 scripts/open-dashboard.py --redeem-check          redeem a fresh ticket over HTTPS, verify one session and 403 replay, then clean up; open nothing
    python3 scripts/open-dashboard.py --end-check-sessions UA end any delayed sessions from a prior --redeem-check run without touching ordinary sessions
"""
import argparse
import errno
import hashlib
import html
import http.cookiejar
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
_LOCAL_SETTINGS_ERROR = None
try:
    import site_ssh
    import wp_site
except (ValueError, OSError) as exc:
    site_ssh = None
    wp_site = None
    msg = str(exc)
    has_private = ".private/local.toml" in msg or ".private\\local.toml" in msg
    has_local = ".conclave/local.toml" in msg or ".conclave\\local.toml" in msg
    if has_private and has_local:
        _LOCAL_SETTINGS_ERROR = "the local settings files (.conclave/local.toml / .private/local.toml) are not valid"
    elif has_private:
        _LOCAL_SETTINGS_ERROR = "the local settings file .private/local.toml is not valid"
    else:
        _LOCAL_SETTINGS_ERROR = "the local settings file .conclave/local.toml is not valid"

QUERY = "conclave_ticket"
OPTION = "conclave_login_ticket"
LIFETIME = 60
HEX64 = re.compile(r"[0-9a-f]{64}")
AGENT = "conclave-redeem-check/"
AGENT_RE = re.compile(r"conclave-redeem-check/[0-9a-f]{32}")
REMOTE_TIMEOUT = 90
HTTP_TIMEOUT = 30
CHILD_TIMEOUT = 60
LAUNCH_CHECK = 0.3
PAGES = Path.home() / ".cache" / "conclave-dashboard"

# Remote programs run through `wp eval` on the site with their input on standard input. Every answer is printed on its
# own PHP_EOL-delimited line and matched against ANSWER so surrounding PHP notices cannot be mistaken for a reply.
ANSWER = re.compile(r"stored|not stored|no plugin|bad digest|dropped|absent|gone|not ours|removed|failed|sessions:\d+")

STORE = """if ( ! defined( 'CONCLAVE_TICKET_LOADED' ) ) { echo PHP_EOL . 'no plugin' . PHP_EOL; return; }
$h = trim( (string) fgets( STDIN ) );
if ( 1 !== preg_match( '/^[0-9a-f]{64}$/', $h ) ) { echo PHP_EOL . 'bad digest' . PHP_EOL; return; }
$t = array( 'hash' => $h, 'expires' => time() + %(lifetime)d, 'user' => %(user)d );
update_option( '%(option)s', $t, false );
wp_cache_delete( '%(option)s', 'options' );
$r = get_option( '%(option)s' );
echo PHP_EOL . ( ( is_array( $r ) && $r === $t ) ? 'stored' : 'not stored' ) . PHP_EOL;"""

DROP = """$h = trim( (string) fgets( STDIN ) );
if ( 1 !== preg_match( '/^[0-9a-f]{64}$/', $h ) ) { echo PHP_EOL . 'bad digest' . PHP_EOL; return; }
global $wpdb;
$raw = $wpdb->get_var( $wpdb->prepare( "SELECT option_value FROM {$wpdb->options} WHERE option_name = %%s", '%(option)s' ) );
if ( null === $raw && '' !== (string) $wpdb->last_error ) { echo PHP_EOL . 'failed' . PHP_EOL; return; }
if ( ! is_string( $raw ) ) { echo PHP_EOL . 'absent' . PHP_EOL; return; }
$t = maybe_unserialize( $raw );
if ( ! is_array( $t ) || ! isset( $t['hash'] ) || ! is_string( $t['hash'] ) || ! hash_equals( $t['hash'], $h ) ) { echo PHP_EOL . 'not ours' . PHP_EOL; return; }
// WORKAROUND: the Options API has no compare-and-delete, so the row is deleted by its exact value, as the plugin does.
$n = $wpdb->query( $wpdb->prepare( "DELETE FROM {$wpdb->options} WHERE option_name = %%s AND option_value = %%s", '%(option)s', $raw ) );
wp_cache_delete( '%(option)s', 'options' );
echo PHP_EOL . ( ( 1 === $n ) ? 'dropped' : ( 0 === $n ? 'gone' : 'failed' ) ) . PHP_EOL;"""

# Counts (and when %(end)s is true, destroys via compare-and-swap on usermeta) only the pinned user's sessions
# carrying this run's fresh User-Agent. Requires the exact core WP_User_Meta_Session_Tokens class (refusing any custom
# store or subclass) and retries CAS on concurrent login updates so an ordinary login created concurrently is never
# overwritten.
CHECK_SESSIONS = """$agent = trim( (string) fgets( STDIN ) );
if ( 1 !== preg_match( '#^conclave-redeem-check/[0-9a-f]{32}$#', $agent ) ) { exit( 1 ); }
$mgr = WP_Session_Tokens::get_instance( %(user)d );
if ( ! is_object( $mgr ) || WP_User_Meta_Session_Tokens::class !== get_class( $mgr ) ) { echo PHP_EOL . 'failed' . PHP_EOL; return; }
global $wpdb;
$uid = %(user)d;
$count_ua = function( $raw ) use ( $agent ) {
    if ( ! is_string( $raw ) ) { return 0; }
    $list = maybe_unserialize( $raw );
    if ( ! is_array( $list ) ) { return 0; }
    $n = 0;
    foreach ( $list as $s ) {
        if ( is_array( $s ) && ( $s['ua'] ?? '' ) === $agent ) { $n++; }
    }
    return $n;
};
if ( ! %(end)s ) {
    $row = $wpdb->get_row( $wpdb->prepare( "SELECT umeta_id, meta_value FROM {$wpdb->usermeta} WHERE user_id = %%d AND meta_key = 'session_tokens' LIMIT 1", $uid ), ARRAY_A );
    if ( null === $row && '' !== (string) $wpdb->last_error ) { echo PHP_EOL . 'failed' . PHP_EOL; return; }
    echo PHP_EOL . 'sessions:' . ( is_array( $row ) ? $count_ua( $row['meta_value'] ) : 0 ) . PHP_EOL;
    return;
}
for ( $try = 0; $try < 5; $try++ ) {
    $row = $wpdb->get_row( $wpdb->prepare( "SELECT umeta_id, meta_value FROM {$wpdb->usermeta} WHERE user_id = %%d AND meta_key = 'session_tokens' LIMIT 1", $uid ), ARRAY_A );
    if ( null === $row && '' !== (string) $wpdb->last_error ) { echo PHP_EOL . 'failed' . PHP_EOL; return; }
    if ( ! is_array( $row ) ) { echo PHP_EOL . 'sessions:0' . PHP_EOL; return; }
    $raw = $row['meta_value'];
    $list = maybe_unserialize( $raw );
    if ( ! is_array( $list ) ) { echo PHP_EOL . 'failed' . PHP_EOL; return; }
    $kept = array();
    $removed = 0;
    foreach ( $list as $verifier => $s ) {
        if ( is_array( $s ) && ( $s['ua'] ?? '' ) === $agent ) { $removed++; } else { $kept[ $verifier ] = $s; }
    }
    if ( 0 === $removed ) { echo PHP_EOL . 'sessions:0' . PHP_EOL; return; }
    // WORKAROUND: WP_User_Meta_Session_Tokens::update_session overwrites the whole session_tokens meta row without
    // compare-and-swap, so removal uses a compare-and-swap UPDATE on usermeta to preserve concurrent browser logins.
    $updated = $wpdb->query( $wpdb->prepare( "UPDATE {$wpdb->usermeta} SET meta_value = %%s WHERE umeta_id = %%d AND meta_value = %%s", serialize( $kept ), (int) $row['umeta_id'], $raw ) );
    wp_cache_delete( $uid, 'user_meta' );
    if ( false === $updated ) { echo PHP_EOL . 'failed' . PHP_EOL; return; }
    if ( 1 === $updated ) {
        $check = $wpdb->get_row( $wpdb->prepare( "SELECT umeta_id, meta_value FROM {$wpdb->usermeta} WHERE user_id = %%d AND meta_key = 'session_tokens' LIMIT 1", $uid ), ARRAY_A );
        if ( null === $check && '' !== (string) $wpdb->last_error ) { echo PHP_EOL . 'failed' . PHP_EOL; return; }
        echo PHP_EOL . 'sessions:' . ( is_array( $check ) ? $count_ua( $check['meta_value'] ) : 0 ) . PHP_EOL;
        return;
    }
}
echo PHP_EOL . 'failed' . PHP_EOL;"""

# What DROP may answer when the ticket this run stored is no longer on the site.
REMOVED = {"dropped", "absent", "gone", "not ours"}

# PowerShell reads the private redirect HTML from its standard input, writes it atomically into
# %LOCALAPPDATA%\conclave-dashboard, prunes stale pages, and starts only the registered Windows HTTPS browser on the
# local file URI (no .html fallback, no ticket URL in PowerShell or browser arguments), propagating immediate exit.
POWERSHELL_OPEN = (
    "$ErrorActionPreference = 'Stop'; "
    "$h = [Console]::In.ReadToEnd(); if (-not $h -or -not $env:LOCALAPPDATA) { exit 1 }; "
    "$d = Join-Path $env:LOCALAPPDATA 'conclave-dashboard'; "
    "New-Item -ItemType Directory -Force -Path $d | Out-Null; "
    "$cut = [DateTime]::UtcNow.AddSeconds(-%(lifetime)d); "
    "Get-ChildItem -LiteralPath $d -File -ErrorAction Ignore "
    "| Where-Object { ($_.Name -like 'open-*.html' -or $_.Name -like '.open-*.tmp') -and $_.LastWriteTimeUtc -lt $cut } "
    "| Remove-Item -Force -ErrorAction Ignore; "
    "$id = [Guid]::NewGuid().ToString('N'); "
    "$tmp = Join-Path $d ('.open-' + $id + '.tmp'); "
    "$p = Join-Path $d ('open-' + $id + '.html'); "
    "try { [IO.File]::WriteAllText($tmp, $h, [Text.UTF8Encoding]::new($false)); [IO.File]::Move($tmp, $p) } "
    "catch { Remove-Item -LiteralPath $tmp -Force -ErrorAction Ignore; exit 1 }; "
    "try { "
    "function _RegVal($rp, $rn) { "
    "try { $it = Get-ItemProperty -LiteralPath $rp -ErrorAction Stop; "
    "$prop = $it.PSObject.Properties[$rn]; if ($prop) { $prop.Value } } "
    "catch [Management.Automation.ItemNotFoundException] { $null } }; "
    "$prog = _RegVal 'HKCU:\\Software\\Microsoft\\Windows\\Shell\\Associations\\UrlAssociations\\https\\UserChoice' 'ProgId'; "
    "if ($prog) { $prog = \"$prog\".Trim() }; "
    "$cmd = if ($prog) { if ($prog -match '[\\\\/]') { $null } else { _RegVal ('Registry::HKEY_CLASSES_ROOT\\' + $prog + '\\shell\\open\\command') '(default)' } } "
    "else { _RegVal 'Registry::HKEY_CLASSES_ROOT\\https\\shell\\open\\command' '(default)' }; "
    "if (-not $cmd) { throw 'no command' }; "
    "$cmd = $cmd.Trim(); "
    "if ($cmd.StartsWith('\"')) { $q = $cmd.IndexOf('\"', 1); if ($q -lt 2) { throw 'bad command' }; "
    "$exe = $cmd.Substring(1, $q - 1); $rest = $cmd.Substring($q + 1).Trim() } "
    "else { $sp = $cmd.IndexOf(' '); if ($sp -lt 0) { $exe = $cmd; $rest = '' } "
    "else { $exe = $cmd.Substring(0, $sp); $rest = $cmd.Substring($sp + 1).Trim() } }; "
    "$uri = ([Uri]$p).AbsoluteUri; "
    "$bargs = if ($rest -like '*%%1*') { $rest.Replace('%%1', $uri) } "
    "else { ($rest + ' \"' + $uri + '\"').Trim() }; "
    "$psi = [Diagnostics.ProcessStartInfo]::new($exe, $bargs); $psi.UseShellExecute = $false; "
    "$proc = [Diagnostics.Process]::Start($psi); if (-not $proc) { throw 'no process' }; "
    "if ($proc.WaitForExit(300) -and $proc.ExitCode -ne 0) { throw 'browser failed' } "
    "} catch { Remove-Item -LiteralPath $p -Force -ErrorAction Ignore; exit 1 }"
)

WINDOWS = ("the pinned SSH hands its password to sshpass, which native Windows has not: run "
           "python3 scripts/open-dashboard.py from WSL or Linux")


def native_windows():
    """True on Windows outside WSL, where the pinned SSH cannot run."""
    return os.name == "nt"


class Refusal(Exception):
    """A failure the opener explains in a sentence of its own; nothing else's text is ever printed."""

    def __init__(self, message, code=1, landed=True):
        super().__init__(message)
        self.code = code
        self.landed = landed   # False when nothing can have been written to the site


def ticket():
    """A fresh token of 64 lower-case hex characters and its SHA-256 hex digest."""
    token = secrets.token_hex(32)
    return token, hashlib.sha256(token.encode()).hexdigest()


def link(site_url, token):
    """`<site url>/?conclave_ticket=<token>`, for a site URL the pin accepts and a token of the right shape only."""
    if not isinstance(site_url, str) or not wp_site.URL.fullmatch(site_url) \
            or not isinstance(token, str) or not HEX64.fullmatch(token):
        raise ValueError("refused to build a login link")
    return f"{site_url}/?{QUERY}={token}"


def pinned_user(pin):
    """The one WordPress user every `basic` entry under `mcp` names; none, an entry naming none, or two is a refusal."""
    helper = getattr(wp_site, "pinned_user", None)
    if helper is not None:
        try:
            return helper(pin)
        except ValueError as error:
            raise Refusal(str(error), 2) from None
    named = [entry.get("wordpress_user_id") for entry in (pin.get("mcp") or {}).values()
             if isinstance(entry, dict) and entry.get("scheme") == "basic"]
    if not named:
        raise Refusal("no basic entry under mcp in .conclave/wordpress-site.json names a wordpress_user_id", 2)
    if any(user is None for user in named):
        raise Refusal("a basic entry under mcp in .conclave/wordpress-site.json names no wordpress_user_id", 2)
    if any(isinstance(user, bool) or not isinstance(user, int) or user < 1 or user > (1 << 63) - 1 for user in named):
        raise Refusal("a wordpress_user_id in .conclave/wordpress-site.json is not a user", 2)
    if len(set(named)) != 1:
        raise Refusal("the basic entries under mcp in .conclave/wordpress-site.json name different users", 2)
    return named[0]


def _remote(pin, program, stdin_value):
    """Run one of the remote PHP programs on the site with `stdin_value` on its standard input; the final anchored
    whole-line answer matching `ANSWER`, or None when the connection did not finish cleanly or gave no answer."""
    # --url: on a multisite every site shares ssh.wp_path, and WP-CLI acts on the main site unless told which. It goes
    # before the command: Pressable's wp refuses a global flag after `eval <code>` ("unknown --url parameter").
    done = site_ssh.wp(["--url=" + pin["url"], "eval", program], input=stdin_value + "\n", timeout=REMOTE_TIMEOUT, pin=pin)
    if done.returncode != 0:
        return None
    answers = [line.strip() for line in (done.stdout or "").splitlines() if ANSWER.fullmatch(line.strip())]
    return answers[-1] if answers else None


remote_eval = _remote


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch(url, jar=None, agent="conclave-open-dashboard", body=False):
    """(status, headers), or with body (status, page text), for one GET that follows no redirect, keeping cookies in
    `jar` when one is given. Tests may replace this function or drive it against a loopback HTTP server."""
    handlers = [_NoRedirect] + ([urllib.request.HTTPCookieProcessor(jar)] if jar is not None else [])
    opener = urllib.request.build_opener(*handlers)
    request = urllib.request.Request(url, headers={"User-Agent": agent, "Cache-Control": "no-cache"})
    try:
        with opener.open(request, timeout=HTTP_TIMEOUT) as response:
            return response.status, (response.read(2_000_000).decode("utf-8", "replace") if body else response.headers)
    except urllib.error.HTTPError as error:
        try:
            return error.code, (error.read(2_000_000).decode("utf-8", "replace") if body else error.headers)
        finally:
            error.close()


def signed_in_as(page, user_id):
    """Whether a wp-admin page was rendered for this user: wp-admin prints `userSettings` with the user's ID ("uid")
    only for a request WordPress authenticated."""
    return f'"uid":"{user_id}"' in page


def is_dashboard(location, site_url):
    """True only for the pinned site's exact /wp-admin/ URL (including subpath sites), with no query or fragment."""
    target, site = urllib.parse.urlsplit(location), urllib.parse.urlsplit(site_url)
    expected_path = site.path.rstrip("/") + "/wp-admin/"
    return ((target.scheme, target.netloc, target.path, target.query, target.fragment)
            == (site.scheme, site.netloc, expected_path, "", ""))


def _is_auth_cookie_name(name):
    lower = (name or "").lower()
    if lower == "wordpress_test_cookie":
        return False
    return lower.startswith(("wordpress_logged_in_", "wordpress_sec_", "wordpress_"))


def _has_logged_in_cookie(jar):
    prefix = "wordpress_logged_in_"
    return any(isinstance(cookie.name, str) and cookie.name.startswith(prefix) and len(cookie.name) > len(prefix)
               for cookie in jar)


def _has_auth_cookie(jar):
    return any(_is_auth_cookie_name(cookie.name) for cookie in jar)


def _has_auth_set_cookie(headers):
    if headers is None:
        return False
    getter = getattr(headers, "get_all", None)
    raw = getter("Set-Cookie") if callable(getter) else ([headers.get("Set-Cookie")] if headers.get("Set-Cookie") else [])
    for item in raw or ():
        name = item.split("=", 1)[0].strip()
        if _is_auth_cookie_name(name):
            return True
    return False


def check_sessions(pin, user_id, agent, end=False):
    """How many sessions of the pinned user carry this check's User-Agent; with end, how many are left after ending
    them all (0 when every one ended)."""
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id < 1 \
            or not isinstance(agent, str) or not AGENT_RE.fullmatch(agent):
        raise Refusal("refused to check sessions with malformed arguments")
    flag = "true" if end else "false"
    answer = _remote(pin, CHECK_SESSIONS % {"user": user_id, "end": flag}, agent)
    if not answer or not answer.startswith("sessions:") or not answer[9:].isdigit():
        raise Refusal("the site did not report the check's sessions (or keeps sessions outside WordPress's own store)")
    return int(answer[9:])


def redeem_check(pin, site_url, user_id):
    """Redeem a fresh ticket over HTTPS and prove the login from both ends: exact 302 to the site's exact /wp-admin/
    with an auth cookie, exactly one new session for the pinned user, the redirect target opens with 200 and the user's
    ID (no second redirect followed), a fresh-jar replay returns 403 with no auth cookie and unchanged session count,
    and a fresh empty-jar anonymous probe returns a recognized unauthenticated response (302/401/403) without the
    user's ID. Cleans up only this run's sessions (never pre-existing or ordinary sessions) and ticket in finally."""
    token, digest = ticket()
    url = link(site_url, token)
    agent = AGENT + secrets.token_hex(16)
    store_attempted = False
    session_armed = False
    sent = False
    succeeded = False
    try:
        if check_sessions(pin, user_id, agent) != 0:
            # Never destroy a pre-existing session that predates this check.
            raise Refusal("the site already holds a session with this check's User-Agent")
        store_attempted = True
        try:
            store(pin, digest, user_id)
        except Refusal as error:
            if not error.landed:
                store_attempted = False
            raise
        jar = http.cookiejar.CookieJar()
        session_armed = True
        sent = True
        status, headers = fetch(url, jar, agent)
        sent = False
        location = (headers.get("Location") or "") if headers is not None else ""
        if status != 302 or not is_dashboard(location, site_url):
            raise Refusal(f"the ticket was not redeemed: HTTP {status}, no 302 redirect to wp-admin")
        if not _has_logged_in_cookie(jar):
            raise Refusal("the ticket redirect set no WordPress login cookie")
        if check_sessions(pin, user_id, agent) != 1:
            raise Refusal("the ticket did not give the pinned user exactly one new session")
        dashboard, page = fetch(location, jar, agent, body=True)
        if dashboard != 200 or not signed_in_as(page, user_id):
            raise Refusal(f"the ticket's cookies did not open {urllib.parse.urlsplit(location).path} as the pinned user: "
                          f"HTTP {dashboard}")
        replay_jar = http.cookiejar.CookieJar()
        replay, replay_headers = fetch(url, replay_jar, agent)
        if replay != 403:
            raise Refusal(f"a replayed ticket answered HTTP {replay}, not 403")
        if _has_auth_set_cookie(replay_headers) or _has_auth_cookie(replay_jar):
            raise Refusal("a replayed ticket was refused with 403 but set a WordPress auth cookie")
        if check_sessions(pin, user_id, agent) != 1:
            raise Refusal("a replayed ticket changed the check's session count")
        anon_jar = http.cookiejar.CookieJar()
        anon_status, anon_page = fetch(location, anon_jar, agent, body=True)
        if signed_in_as(anon_page, user_id):
            raise Refusal("wp-admin returned the pinned user's page without a valid login cookie")
        if anon_status not in (302, 401, 403):
            raise Refusal(f"unauthenticated wp-admin probe returned inconclusive HTTP {anon_status}")
        succeeded = True
    finally:
        left = 0
        interrupted = False
        if session_armed:
            try:
                left = check_sessions(pin, user_id, agent, end=True)
            except KeyboardInterrupt:
                left = None
                interrupted = True
            except Exception:
                left = None
        drop_failed = False
        if store_attempted:
            try:
                drop(pin, digest)
            except KeyboardInterrupt:
                drop_failed = True
                interrupted = True
            except Exception:
                drop_failed = True
        if session_armed and left != 0:
            raise Refusal("the sessions this check made could not all be ended; run "
                          f"python3 scripts/open-dashboard.py --end-check-sessions {agent}")
        if sent:
            raise Refusal("the redemption got no answer, so whether it logged in is unknown (indeterminate); in a "
                          f"minute, run python3 scripts/open-dashboard.py --end-check-sessions {agent}")
        if drop_failed:
            if succeeded:
                raise Refusal("the site did not confirm that it removed the ticket")
            raise Refusal("the check failed and the ticket could not be removed from the site; it expires within "
                          f"{LIFETIME} seconds")
        if interrupted:
            raise KeyboardInterrupt
    return status


def store(pin, digest, user_id):
    """Store the ticket on the site; return only once the site read it back as written."""
    if not isinstance(digest, str) or not HEX64.fullmatch(digest) \
            or isinstance(user_id, bool) or not isinstance(user_id, int) or user_id < 1:
        raise Refusal("refused to store a malformed ticket")
    said = _remote(pin, STORE % {"lifetime": LIFETIME, "user": user_id, "option": OPTION}, digest)
    if said == "stored":
        return
    if said == "no plugin":
        raise Refusal("the ticket login plugin is not active on the site: python3 scripts/ticket-login.py install "
                      "--yes puts it on the pinned site", landed=False)
    raise Refusal("the site did not confirm that it stored the ticket")


def drop(pin, digest):
    """Remove this run's ticket from the site, and no other; the site's answer when it is no longer there."""
    if not isinstance(digest, str) or not HEX64.fullmatch(digest):
        raise Refusal("refused to remove a malformed ticket")
    said = _remote(pin, DROP % {"option": OPTION}, digest)
    if said in REMOVED:
        return said
    raise Refusal("the site did not confirm that it removed the ticket")


def _redirect_html(url):
    """The private redirect page carrying `url` without exposing it in any process argument."""
    target = html.escape(url, quote=True)
    return ("<!doctype html>\n<meta charset=\"utf-8\">\n<meta name=\"referrer\" content=\"no-referrer\">\n"
            f"<meta http-equiv=\"refresh\" content=\"0;url={target}\">\n<title>Opening the dashboard</title>\n"
            f"<script>location.replace({json.dumps(url)});</script>\n")


def _page(url, created=None):
    """A redirect page of this launch's own, in a folder only this user reads; the pages of earlier launches older
    than the ticket's lifetime (dead tickets) are removed. Temporary-file cleanup stays inside `_page` from acquisition;
    when `created` is given, only the published `page` pathname is appended before `os.replace` so caller-side
    cancellation cleanup covers the return handoff without retaining the freed temporary pathname."""
    try:
        PAGES.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(PAGES, 0o700)
        for pattern in ("open-*.html", ".open-*.tmp"):
            for old in PAGES.glob(pattern):
                try:
                    if time.time() - old.stat().st_mtime > LIFETIME:
                        old.unlink()
                except OSError:
                    pass   # a stale file that cannot go holds a dead ticket only; the next launch tries again
        text = _redirect_html(url)
        temporary = None
        page = None
        try:
            fd, temporary = tempfile.mkstemp(prefix=".open-", suffix=".tmp", dir=PAGES)   # mode 0600
            page = PAGES / ("open-" + Path(temporary).name[len(".open-"):-len(".tmp")] + ".html")
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(text)
            if created is not None:
                created.append(page)
            os.replace(temporary, page)
        except BaseException:
            for cleanup in (temporary, page):
                if cleanup is None:
                    continue
                try:
                    os.unlink(cleanup)
                except OSError:
                    pass   # best-effort temp/page cleanup must never mask the primary error or interrupt
            raise
    except OSError:
        raise Refusal("the local redirect folder cannot be written, so the browser cannot be handed the link") from None
    return page


DESKTOP_ID = re.compile(r"[^\x00-\x1f\x7f-\x9f/\\]+\.desktop")
ANY_PERCENT = re.compile(r"%(.)?")
LOCALE_RE = re.compile(r"^([A-Za-z0-9-]+)(?:_([A-Za-z0-9-]+))?(?:\.[^@]*)?(?:@(.+))?$")
DESKTOP_UNESCAPE = re.compile(r"\\([sntr\\])")
DESKTOP_ESCAPES = {"s": " ", "n": "\n", "t": "\t", "r": "\r", "\\": "\\"}


def _unescape_desktop(value):
    """Unescape desktop-entry string escapes (\\s, \\n, \\t, \\r, \\\\)."""
    return DESKTOP_UNESCAPE.sub(lambda m: DESKTOP_ESCAPES[m.group(1)], value)


def _split_desktop_exec(command):
    """Tokenize a Desktop Entry `Exec=` value after general string unescaping (`_unescape_desktop`)."""
    text = _unescape_desktop(command)
    words, current, in_word, quoted = [], [], False, False
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if quoted:
            if ch == '"':
                quoted = False
            elif ch == "\\" and i + 1 < n and text[i + 1] in ('"', "`", "$", "\\"):
                current.append(text[i + 1])
                i += 1
            else:
                current.append(ch)
        else:
            if ch in (" ", "\t"):
                if in_word:
                    words.append("".join(current))
                    current, in_word = [], False
            elif ch == '"':
                quoted = True
                in_word = True
            else:
                current.append(ch)
                in_word = True
        i += 1
    if quoted:
        raise ValueError("unclosed quote")
    if in_word:
        words.append("".join(current))
    return words


MISS_ERRNOS = {errno.ENOENT, errno.ENOTDIR, errno.ENAMETOOLONG}


def _is_file_or_miss(path):
    try:
        return stat.S_ISREG(os.stat(path).st_mode)
    except OSError as error:
        if error.errno in MISS_ERRNOS:
            return False
        raise


def _is_dir_or_miss(path):
    try:
        return stat.S_ISDIR(os.stat(path).st_mode)
    except OSError as error:
        if error.errno in MISS_ERRNOS:
            return False
        raise


def _find_in_apps(directory, remaining):
    """Find `remaining` inside `directory` (flat first, then hyphen-to-slash subdirectories), never `.` or `..`."""
    if not remaining or remaining in (".", "..") or "/" in remaining or "\\" in remaining:
        return None
    direct = directory / remaining
    if _is_file_or_miss(direct):
        return direct
    pos = remaining.find("-")
    while pos != -1:
        head, tail = remaining[:pos], remaining[pos + 1:]
        if head and head not in (".", "..") and "/" not in head and "\\" not in head:
            sub = directory / head
            if _is_dir_or_miss(sub):
                found = _find_in_apps(sub, tail)
                if found is not None:
                    return found
        pos = remaining.find("-", pos + 1)
    return None


def _find_desktop_entry(folders, entry):
    """Search each absolute XDG data root's `applications/` in order, exhausting flat and nested matches per root."""
    try:
        for folder in folders:
            if not folder or not Path(folder).is_absolute():
                continue
            apps = Path(folder) / "applications"
            if _is_dir_or_miss(apps):
                found = _find_in_apps(apps, entry)
                if found is not None:
                    return found
    except OSError:
        raise Refusal("the browser's desktop entry could not be read") from None
    return None


def _parse_locale(text):
    """Parse a POSIX/desktop-entry locale `lang[_COUNTRY][.ENCODING][@MODIFIER]` ignoring ENCODING."""
    match = LOCALE_RE.match(text.strip())
    return match.groups() if match else None


def _locale_key(text):
    """Canonical desktop-entry locale key with any `.ENCODING` stripped, or None if invalid."""
    parsed = _parse_locale(text)
    if not parsed:
        return None
    lang, country, modifier = parsed
    key = lang
    if country:
        key += "_" + country
    if modifier:
        key += "@" + modifier
    return key


def _localized(values):
    """Pick the desktop-entry value matching the active locale (LC_ALL, LC_MESSAGES, LANG), ignoring encodings."""
    raw = os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or ""
    if raw and raw not in ("C", "POSIX") and not raw.startswith(("C.", "POSIX.")):
        parsed = _parse_locale(raw)
        if parsed:
            lang, country, modifier = parsed
            candidates = []
            if country and modifier:
                candidates.append(f"{lang}_{country}@{modifier}")
            if country:
                candidates.append(f"{lang}_{country}")
            if modifier:
                candidates.append(f"{lang}@{modifier}")
            candidates.append(lang)
            for key in candidates:
                if key in values:
                    return values[key]
    return values.get("", "")


def _parse_desktop_entry(found):
    """Read `Exec`, localized `Name` and localized `Icon` from `[Desktop Entry]`, normalizing locale keys."""
    command, names, icons, group = None, {}, {}, None
    try:
        raw_lines = found.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        raise Refusal("the browser's desktop entry could not be read") from None
    for line in raw_lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            group = line[1:-1]
        elif group == "Desktop Entry" and "=" in line:
            key, _, val = line.partition("=")
            key, val = key.strip(), val.strip()
            if key == "Exec" and command is None:
                command = val
            elif key == "Name":
                names.setdefault("", _unescape_desktop(val))
            elif key.startswith("Name[") and key.endswith("]"):
                loc = _locale_key(key[5:-1])
                if loc is not None:
                    names.setdefault(loc, _unescape_desktop(val))
            elif key == "Icon":
                icons.setdefault("", _unescape_desktop(val))
            elif key.startswith("Icon[") and key.endswith("]"):
                loc = _locale_key(key[5:-1])
                if loc is not None:
                    icons.setdefault(loc, _unescape_desktop(val))
    return command, _localized(names), _localized(icons)


def _https_browser(page):
    """The command line of the desktop entry that opens https links, given the redirect page: `xdg-open` on an
    HTML file would pick the text/html handler, which can be an editor showing the page's source (round 1)."""
    query = shutil.which("xdg-mime")
    if not query:
        raise Refusal("there is no xdg-mime to find the browser that opens https links")
    done = subprocess.run([query, "query", "default", "x-scheme-handler/https"], capture_output=True, text=True,
                          timeout=CHILD_TIMEOUT)
    entry = (done.stdout or "").rstrip("\r\n")
    if done.returncode != 0 or not DESKTOP_ID.fullmatch(entry):
        raise Refusal("no browser is set to open https links (xdg-mime query default x-scheme-handler/https)")
    raw_home = os.environ.get("XDG_DATA_HOME") or ""
    if raw_home and Path(raw_home).is_absolute():
        home = raw_home
    else:
        try:
            home = str(Path.home() / ".local" / "share")
        except RuntimeError:
            home = ""
    raw_dirs = [d for d in (os.environ.get("XDG_DATA_DIRS") or "").split(os.pathsep) if d and Path(d).is_absolute()]
    folders = [home, *(raw_dirs or ["/usr/local/share", "/usr/share"])]
    found = _find_desktop_entry(folders, entry)
    if found is None:
        raise Refusal("the browser's desktop entry is in no applications folder")
    command, name, icon = _parse_desktop_entry(found)
    try:
        words = _split_desktop_exec(command or "")
    except ValueError:
        words = []
    if not words:
        raise Refusal("the browser's desktop entry has no command to run")
    argv, given = [], False

    def _expand(match):
        nonlocal given
        code = match.group(1)
        if code == "%":
            return "%"
        if code == "u":
            if given:
                raise Refusal("the browser's desktop entry has more than one target field code")
            given = True
            return page.as_uri()
        if code == "f":
            if given:
                raise Refusal("the browser's desktop entry has more than one target field code")
            given = True
            return str(page)
        if code == "c":
            return name
        if code == "k":
            return str(found)
        if code in ("d", "D", "n", "N", "v", "m"):
            return ""   # deprecated field codes are removed per Desktop Entry Spec
        raise Refusal("the browser's desktop entry has an unsupported field code")

    for word in words:
        if word == "%i":
            if icon:
                argv.extend(["--icon", icon])
        elif word == "%U":
            if given:
                raise Refusal("the browser's desktop entry has more than one target field code")
            argv.append(page.as_uri())
            given = True
        elif word == "%F":
            if given:
                raise Refusal("the browser's desktop entry has more than one target field code")
            argv.append(str(page))
            given = True
        elif word in ("%d", "%D", "%n", "%N", "%v", "%m"):
            continue
        else:
            argv.append(ANY_PERCENT.sub(_expand, word))
    return argv if given else [*argv, str(page)]


def open_browser(url):
    """Start the browser on the link: from WSL through Windows PowerShell, the link on its standard input; on Linux
    through the desktop entry that opens https links, the link in a private redirect page. The link is in no
    argument and no message."""
    if os.environ.get("WSL_DISTRO_NAME"):
        shell = shutil.which("pwsh.exe") or shutil.which("powershell.exe")
        if not shell:
            raise Refusal("there is no pwsh.exe or powershell.exe to open the browser from WSL")
        if not os.path.isdir("/mnt/c"):
            raise Refusal("there is no Windows drive at /mnt/c to start PowerShell from")
        done = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command",
                               POWERSHELL_OPEN % {"lifetime": LIFETIME}],
                              input=_redirect_html(url), capture_output=True, text=True, cwd="/mnt/c",
                              timeout=CHILD_TIMEOUT)
        if done.returncode != 0:
            raise Refusal("PowerShell could not open the browser")
        return
    created = []
    try:
        page = _page(url, created=created)
        argv = _https_browser(page)
        try:
            # Not waited for to completion: a browser started fresh runs until closed, but an immediate non-zero exit
            # (e.g. no graphical display) is caught within LAUNCH_CHECK so the ticket is revoked.
            proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    start_new_session=True)
        except OSError:
            raise Refusal("the browser that opens https links could not be started") from None
        try:
            code = proc.wait(timeout=LAUNCH_CHECK)
        except subprocess.TimeoutExpired:
            return
        if code != 0:
            raise Refusal("the browser that opens https links could not be started")
    except BaseException:
        for cleanup in created:
            try:
                os.unlink(cleanup)
            except OSError:
                pass   # best-effort page cleanup must never mask the primary launch refusal or interrupt
        raise


def _say(stream, text):
    print("open-dashboard: " + text, file=stream)


def _failed(error):
    """The one line a failure prints: the opener's own sentence, or the exception's type and nothing of its text."""
    return str(error) if isinstance(error, Refusal) else f"{type(error).__name__}: unexpected failure"


def _clean_up(pin, digest, err):
    """After a failure once a ticket may be on the site: remove it, and say whether that was confirmed."""
    try:
        removed = drop(pin, digest)
    except Exception:   # any failure: reported by a fixed sentence, never its text, which may hold the token
        _say(err, f"the ticket could not be removed from the site; it expires within {LIFETIME} seconds")
        return
    if removed == "dropped":
        _say(err, "the ticket was removed from the site")
    else:
        _say(err, "the ticket was no longer on the site")


def _pin():
    """The pin and the pinned user, refused before any ticket exists (exit 2) when they cannot carry a login."""
    if _LOCAL_SETTINGS_ERROR or wp_site is None:
        raise Refusal(_LOCAL_SETTINGS_ERROR or "the local settings file .conclave/local.toml is not valid", 2)
    try:
        pin = wp_site.load()
    except OSError:
        raise Refusal("the site pin .conclave/wordpress-site.json cannot be read", 2) from None
    except ValueError:
        raise Refusal("the site pin .conclave/wordpress-site.json is not valid: python3 scripts/site-access.py check "
                      "says why", 2) from None
    if not wp_site.ssh_enabled(pin):
        raise Refusal("the site pin has no SSH (ssh.ssh_host is null), so no ticket can be stored", 2)
    try:
        wp_site.ssh_identity(pin)
        wp_site.require(pin, "ssh.wp_path")
    except ValueError as error:
        raise Refusal(str(error), 2) from None
    return pin, pinned_user(pin)


class _FixedParser(argparse.ArgumentParser):
    """ArgumentParser whose parse failures become a fixed Refusal without echoing caller-supplied arguments."""

    def error(self, message):
        raise Refusal("invalid arguments; pass --check, --redeem-check, --end-check-sessions or --help", 2)


def main(argv=None, out=None, err=None):
    out, err = out or sys.stdout, err or sys.stderr
    parser = _FixedParser(prog="open-dashboard.py", description=(
        "Launch the browser on a one-use WordPress dashboard login link that works for "
        f"{LIFETIME} seconds. Run it from WSL or Linux."))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true",
                      help="store a ticket on the site, remove it again and open nothing")
    mode.add_argument("--redeem-check", action="store_true",
                      help="redeem a fresh ticket over HTTPS, verify one session and 403 replay, then clean up; open nothing")
    mode.add_argument("--end-check-sessions", metavar="AGENT",
                      help="end pinned-user sessions matching a prior --redeem-check User-Agent; open nothing")
    try:
        args = parser.parse_args(argv)
        if args.end_check_sessions is not None and not AGENT_RE.fullmatch(args.end_check_sessions):
            raise Refusal("invalid arguments; --end-check-sessions expects conclave-redeem-check/<32 hex>", 2)
        if native_windows():
            raise Refusal(WINDOWS, 2)
        pin, user = _pin()
        if args.end_check_sessions is not None:
            left = check_sessions(pin, user, args.end_check_sessions, end=True)
            if left != 0:
                raise Refusal("the check sessions could not all be ended")
            _say(out, "ended matching check sessions on the site (0 remaining; ordinary sessions untouched)")
            return 0
        if args.redeem_check:
            status = redeem_check(pin, pin["url"], user)
            _say(out, f"redeemed a one-use ticket on {pin['url']} (HTTP {status} to wp-admin, cookies opened it as the "
                      "pinned user, one session verified, replay refused with 403, check session ended and ticket "
                      "removed; nothing opened)")
            return 0
        token, digest = ticket()
        url = link(pin["url"], token)
    except KeyboardInterrupt:
        _say(err, "interrupted")
        return 130
    except Exception as error:   # every failure is reported by `_failed`, never by its own text
        _say(err, _failed(error))
        return error.code if isinstance(error, Refusal) else 1
    handed_over = False
    drop_needed = True
    try:
        store(pin, digest, user)
        if args.check:
            try:
                removed = drop(pin, digest)
                handed_over = True
            except Exception as error:   # every failure is reported by `_failed`, never by its own text
                drop_needed = False
                _say(err, _failed(error))
                _say(err, f"the ticket expires within {LIFETIME} seconds")
                return 1
            if removed != "dropped":
                _say(err, "the ticket was replaced or gone before --check could remove it")
                return 1
            _say(out, "the site stored a ticket and removed it again; nothing was opened")
            return 0
        open_browser(url)
        handed_over = True
    except KeyboardInterrupt:
        _say(err, "interrupted")
        return 130
    except Exception as error:   # every failure is reported by `_failed`, never by its own text
        _say(err, _failed(error))
        if isinstance(error, Refusal) and not error.landed:
            drop_needed = False
        return 1
    finally:
        if not handed_over and drop_needed:
            _clean_up(pin, digest, err)
    _say(out, f"launched the browser with a one-use dashboard login link (works once, within {LIFETIME} seconds)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
