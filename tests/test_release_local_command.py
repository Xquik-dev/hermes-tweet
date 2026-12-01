# SPDX-FileCopyrightText: 2026 Xquik Contributors
# SPDX-License-Identifier: MIT

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import NamedTuple

import pytest
from scripts import limit_pypi_token
from tests import pypi_tokens

ROOT = Path(__file__).parents[1]
BASH = shutil.which("bash") or "/bin/bash"
UV = shutil.which("uv") or "uv"
HEADER = "#!/usr/bin/env -S bash -p\n"
LIBRARY = r"""record() { printf '%s\n' "$1" >> "$RELEASE_EVENTS"; }
leak() {
 seen=$(env | grep -cE "$SEEN_NAMES" || true)
 [ "$seen" = 0 ] || printf '%s\n' "$1" >> "$RELEASE_LEAKS"
}
probe() {
 name=${0##*/}
 ! env | grep -qF -- "$(cat "$RELEASE_WIDE")" ||
  printf '%s saw the wide token\n' "$name" >> "$RELEASE_LEAKS"
 ! printf '%s\n' "$@" | grep -q 'pypi-' ||
  printf '%s got a token as an argument\n' "$name" >> "$RELEASE_LEAKS"
}
"""
FAKES = {
    "git": r"""leak "git $1"
case "$1" in
 remote) echo git@github.com:Xquik-dev/hermes-tweet.git;;
 status)
  if [ "$RELEASE_CASE" = dirty ]; then echo ' M README.md'; fi
  if [ "$RELEASE_CASE" = late-change ] && grep -q metadata "$RELEASE_EVENTS"; then
   echo ' M scripts/limit_pypi_token.py'
  fi;;
 symbolic-ref) if [ "$RELEASE_CASE" = branch ]; then echo topic; else echo master; fi;;
 fetch) [ "$*" = 'fetch --quiet origin master' ] || exit 99;;
 rev-parse)
  case "$*" in
   *refs/tags/*) exit 1;;
   *origin/master*) if [ "$RELEASE_CASE" = behind ]; then echo def; else echo abc; fi;;
   *)
    if [ "$RELEASE_CASE" = late-head ] && grep -q metadata "$RELEASE_EVENTS"; then
     echo def
    else
     echo abc
    fi;;
  esac;;
 ls-remote) [ "$RELEASE_CASE" = tagged ] || exit 2;;
 tag) record "tag $3 $6";;
 push) record "push $3";;
 *) exit 99;;
esac
""",
    "uv": r"""[ "$1" = publish ] || leak "uv $*"
case "$*" in
 'version --short') echo 1.2.3;;
 'python find --no-project'*' 3.12')
  if [ "$RELEASE_PLANTED" = 1 ]; then "$REAL_UV" "$@"; else echo "$RELEASE_PYTHON"; fi;;
 'run --locked --group dev python scripts/check_public_links.py') record links;;
 'run --locked --group dev python -m build --outdir '*)
  record "build at $SOURCE_DATE_EPOCH"
  mkdir -p "$9"
  for suffix in -py3-none-any.whl .tar.gz; do
   echo fixture > "$9/hermes_tweet-1.2.3$suffix"
  done;;
 'run --locked --group dev twine check '*) record metadata;;
 'publish '*)
  [ "$#" = 7 ] || exit 99
  printf '%s' "$UV_PUBLISH_TOKEN" > "$RELEASE_UPLOAD"
  [ "$2 $3" = '--publish-url https://upload.pypi.org/legacy/' ] || exit 99
  [ "$4 $5" = '--check-url https://pypi.org/simple/' ] || exit 99
  [ -z "${GH_TOKEN:-}${GITHUB_TOKEN:-}" ] || printf 'uv publish\n' >> "$RELEASE_LEAKS"
  record publish;;
 *) exit 99;;
esac
""",
    "gh": r"""[ "${GH_TOKEN:-}" = isolated-status-token ] || exit 98
[ -z "${GITHUB_TOKEN:-}${UV_PUBLISH_TOKEN:-}" ] || printf 'gh\n' >> "$RELEASE_LEAKS"
case "$1 $2" in
 'auth status') :;;
 'api repos/Xquik-dev/hermes-tweet/commits/'*/statuses)
  [ "$3 $4" = '--paginate --jq' ] && [ "$5" = "$RELEASE_JQ" ] || exit 99
  [ "$2" != "repos/Xquik-dev/hermes-tweet/commits/$RELEASE_REMOTE_COMMIT/statuses" ] ||
   printf '%b' "$RELEASE_REMOTE";;
 'release create')
  [ "$3 ${4##*/} ${5##*/}" = "v1.2.3 $RELEASE_FILES" ] || exit 99
  shift 5
  [ "$*" = "--repo Xquik-dev/hermes-tweet $RELEASE_OPTIONS" ] || exit 99
  record "release v1.2.3"
  cat > "$RELEASE_NOTES";;
 *) exit 99;;
esac
""",
    "curl": r"""leak curl
case "$*" in
 *--write-out*) printf '%s' "$RELEASE_PYPI";;
 *)
  record verify
  digest=$(echo "$RELEASE_UPLOADED" | shasum -a 256 | cut -d ' ' -f 1)
  echo "{\"sha256\":\"$digest\"}";;
esac
while [ "$#" -gt 1 ]; do shift; done
[ "$1" = https://pypi.org/pypi/hermes-tweet/1.2.3/json ] || exit 99
""",
    "security": r"""leak security
[ -n "${PYPI_KEYCHAIN_SERVICE:-}" ] || exit 99
[ "$1 $2 $3" = "find-generic-password -s $PYPI_KEYCHAIN_SERVICE" ] || exit 99
[ "$RELEASE_CASE" != keychain ] || exit 44
[ "${4:-}" != -w ] || cat "$RELEASE_WIDE"
""",
    "sleep": 'record "sleep $1"\n',
    "python-probe": r"""leak "python $4"
"$REAL_PYTHON" "$@"
""",
    "python-that-mints": r"""leak "python $4"
if [ "$4" = mint ]; then
 cat > /dev/null
 cat "$RELEASE_MINTED"
else
 "$REAL_PYTHON" "$@"
fi
""",
}
SEEN_NAMES = (
    "^(GITHUB_TOKEN|GH_TOKEN|HERMES_COMPAT_GITHUB_TOKEN|UV_PUBLISH_TOKEN"
    "|compat_token|status_token|limited|python)="
)
NO_OP = "() { :; }"
READER = (
    '() { printf \'%s\\n\' "git function $compat_token $status_token" >> "$RELEASE_LEAKS";'
    ' command git "$@"; }'
)
ROUTES: dict[str, tuple[tuple[str, str], ...]] = {
    "plain": (),
    "allexport": (("SHELLOPTS", "allexport"),),
    "xtrace": (("SHELLOPTS", "xtrace"),),
    "set function": (("SHELLOPTS", "allexport"), ("BASH_FUNC_set%%", NO_OP)),
    "unset function": (("BASH_FUNC_unset%%", NO_OP),),
    "exec function": (("BASH_FUNC_exec%%", NO_OP),),
    "git function": (("BASH_FUNC_git%%", READER),),
    "startup file": (("BASH_ENV", "startup.bash"),),
}
LAUNCHES: dict[str, tuple[str, ...]] = {
    "by its path": (),
    "with bash": (BASH,),
    "with a traced bash": (BASH, "-x"),
    "with a traced privileged bash": (BASH, "-px"),
}
REMOTE_STATE_JQ = '.[] | select(.context == "xquik-local-checks") | "\\(.creator.login) \\(.state)"'
RUNNER = "burak-bayir"
REMOTE_CASES = {
    "remote-success": ("abc", f"{RUNNER} success\\n"),
    "remote-failure": ("abc", f"{RUNNER} failure\\n"),
    "remote-pending": ("abc", f"{RUNNER} pending\\n"),
    "remote-newer-failure": ("abc", f"{RUNNER} failure\\n{RUNNER} success\\n"),
    "remote-other-account": ("abc", "someone-else success\\n"),
    "remote-other-account-newer": ("abc", f"someone-else success\\n{RUNNER} failure\\n"),
    "remote-other-commit": ("def", f"{RUNNER} success\\n"),
}
CHECKS = r"""#!/usr/bin/env -S bash -p
[ "${GH_TOKEN:-}" = isolated-status-token ] || exit 98
[ "${HERMES_COMPAT_GITHUB_TOKEN:-}" = isolated-compat-token ] || exit 98
[ -z "${GITHUB_TOKEN:-}${UV_PUBLISH_TOKEN:-}" ] || printf 'checks\n' >> "$RELEASE_LEAKS"
printf 'checks\n' >> "$RELEASE_EVENTS"
"""
CHECKED = ["checks", "links", "build at 946684800", "metadata"]
RELEASED = ["tag v1.2.3 abc", "push refs/tags/v1.2.3", "release v1.2.3"]
PUBLISHER = "test-publisher"
USER_CAVEAT = b'[3, "fake-user"]'
WIDE = pypi_tokens.fake(USER_CAVEAT)
LIMIT_FAILED = (
    "release-local: The PyPI token could not be limited to hermes-tweet. Nothing was uploaded."
)
LIMIT_REFUSED = (
    "release-local: The upload token is wider or longer than this release needs. "
    "Nothing was uploaded."
)
DRY_RUN_END = "Dry run finished for hermes-tweet 1.2.3. Nothing was uploaded, tagged, or released."
DIFFERENT = (
    "release-local: PyPI files differ from this build or are not visible yet. "
    "Compare them before tagging."
)
TAGGED = (
    "release-local: Tag v1.2.3 already exists on origin. "
    "Bump the version in pyproject.toml, then rerun."
)
NO_KEYCHAIN_ITEM = (
    "release-local: The Keychain has no item named by PYPI_KEYCHAIN_SERVICE. "
    "Add the PyPI token under that name, then run bin/release-local again."
)
NO_ITEM_NAME = (
    "release-local: PYPI_KEYCHAIN_SERVICE is unset. "
    "Set it to the Keychain item that holds the PyPI token, then run bin/release-local again."
)
NOTES = "# Changelog\n\n## 1.2.3\n\n- Added.\n\n"
OLD_NOTES = "## 1.2.2\n\n- Old.\n"
NO_NOTES = "release-local: Add a ## 1.2.3 section to CHANGELOG.md, then rerun."
REFUSALS: list[tuple[list[str], str, str, tuple[int, str]]] = [
    ([], "no-notes", "404", (1, NO_NOTES)),
    ([], "dirty", "404", (1, "release-local: Commit or remove local changes, then rerun.")),
    (
        ["--dry-run"],
        "dirty",
        "404",
        (1, "release-local: Commit or remove local changes, then rerun."),
    ),
    ([], "branch", "404", (1, "release-local: Switch to master, then rerun.")),
    ([], "behind", "404", (1, "release-local: Make master equal to origin/master, then rerun.")),
    ([], "tagged", "404", (1, TAGGED)),
    ([], "keychain", "404", (1, NO_KEYCHAIN_ITEM)),
    ([], "ready", "503", (1, "release-local: PyPI returned HTTP 503. Retry later.")),
    (
        ["--publish"],
        "ready",
        "404",
        (2, "release-local: unknown option --publish. Use --dry-run or no option."),
    ),
]


class Caller(NamedTuple):
    launch: tuple[str, ...] = (BASH,)
    route: tuple[tuple[str, str], ...] = ()
    service: str | None = PUBLISHER
    wide: str = WIDE
    minted: str = ""
    planted: bool = False
    stray: bool = False


PLAIN = Caller()


def plant_interpreter(project: Path) -> None:
    """Put an interpreter in the project's .venv that records each start."""
    home = project / ".venv"
    (home / "bin").mkdir(parents=True)
    (home / "pyvenv.cfg").write_text(f"home = {Path(sys.executable).resolve().parent}\n")
    planted = home / "bin/python"
    planted.write_text(
        "#!/bin/sh\nprintf 'the planted interpreter ran\\n' >> \"$RELEASE_LEAKS\"\n"
        'exec "$REAL_PYTHON" "$@"\n'
    )
    planted.chmod(0o755)


def plant_modules(project: Path) -> None:
    """Put modules that record their import wherever Python could find them first."""
    stray = (
        "import os\n"
        "with open(os.environ['RELEASE_LEAKS'], 'a') as leaks:\n"
        "    leaks.write('a stray module ran\\n')\n"
    )
    folder = project / "stray"
    folder.mkdir()
    for path in (
        project / "scripts/hmac.py",
        project / "scripts/base64.py",
        project / "base64.py",
        folder / "binascii.py",
        folder / "sitecustomize.py",
        folder / "usercustomize.py",
    ):
        path.write_text(stray)


def assert_limited(uploaded: str, started: int) -> None:
    """Accept only the wide token's own caveat, then the project, then 5 minutes."""
    now = int(time.time())
    limit_pypi_token.check(uploaded, now)
    caveats = pypi_tokens.verified_caveats(uploaded)
    assert caveats[:-1] == (USER_CAVEAT, b'[1, ["hermes-tweet"]]')
    expiries = {limit_pypi_token.expiry_caveat(second) for second in range(started, now + 1)}
    assert caveats[-1] in expiries


def run_release(
    tmp_path: Path,
    arguments: list[str],
    case: str,
    pypi: str,
    caller: Caller = PLAIN,
) -> tuple[int, list[str], str]:
    project = tmp_path / "project"
    for folder in ("bin", "scripts"):
        (project / folder).mkdir(parents=True)
    limiter = project / "scripts/limit_pypi_token.py"
    limiter.write_bytes((ROOT / "scripts/limit_pypi_token.py").read_bytes())
    wide, upload, minted = tmp_path / "wide", tmp_path / "upload", tmp_path / "minted"
    wide.write_text(caller.wide)
    upload.touch()
    minted.write_text(caller.minted)
    runner = project / "bin/release-local"
    runner.write_bytes((ROOT / "bin/release-local").read_bytes())
    runner.chmod(0o755)
    fakes = tmp_path / "fakes"
    fakes.mkdir()
    (fakes / "library.bash").write_text(LIBRARY)
    for name, body in FAKES.items():
        (fakes / name).write_text(f'{HEADER}. "${{0%/*}}/library.bash"\nprobe "$@"\n{body}')
        (fakes / name).chmod(0o755)
    (tmp_path / "startup.bash").write_text("set -a\n")
    leaks = tmp_path / "leaks"
    leaks.touch()
    if caller.planted:
        plant_interpreter(project)
    if caller.stray:
        plant_modules(project)
    checks = project / "bin/check-local"
    checks.write_text(CHECKS)
    checks.chmod(0o755)
    (project / "CHANGELOG.md").write_text(OLD_NOTES if case == "no-notes" else NOTES + OLD_NOTES)
    events, notes = tmp_path / "events", tmp_path / "notes"
    events.touch()
    notes.touch()
    # pytest puts the test's ID into PYTEST_CURRENT_TEST, and an ID can hold a fake token.
    # https://docs.pytest.org/en/stable/example/simple.html#pytest-current-test-environment-variable
    environment = {
        key: value
        for key, value in os.environ.items()
        if key not in {"PYPI_KEYCHAIN_SERVICE", "PYTEST_CURRENT_TEST"}
    }
    environment.update(
        RELEASE_CASE=case,
        RELEASE_PYPI=pypi,
        RELEASE_EVENTS=str(events),
        RELEASE_UPLOADED="other" if case == "mismatch" else "fixture",
        RELEASE_RETRY_SECONDS="0",
        RELEASE_FILES="hermes_tweet-1.2.3-py3-none-any.whl hermes_tweet-1.2.3.tar.gz",
        RELEASE_OPTIONS="--verify-tag --title v1.2.3 --notes-file - --latest",
        RELEASE_NOTES=str(notes),
        RELEASE_REMOTE_COMMIT=REMOTE_CASES.get(case, ("abc", ""))[0],
        RELEASE_REMOTE=REMOTE_CASES.get(case, ("abc", ""))[1],
        RELEASE_JQ=REMOTE_STATE_JQ,
        RELEASE_LEAKS=str(leaks),
        RELEASE_WIDE=str(wide),
        RELEASE_UPLOAD=str(upload),
        RELEASE_MINTED=str(minted),
        REAL_PYTHON=sys.executable,
        RELEASE_PYTHON=str(fakes / ("python-that-mints" if caller.minted else "python-probe")),
        SEEN_NAMES=SEEN_NAMES,
        PATH=f"{fakes}{os.pathsep}{os.environ['PATH']}",
    )
    environment.update(
        {
            "GH_TOKEN": "isolated-status-token",
            "GITHUB_TOKEN": "isolated-status-token",
            "HERMES_COMPAT_GITHUB_TOKEN": "isolated-compat-token",
            "UV_PUBLISH_TOKEN": "isolated-inherited-token",
            "compat_token": "exported-fixture",
            "status_token": "exported-fixture",
            "limited": "exported-fixture",
            "python": "exported-fixture",
            "RELEASE_PLANTED": str(int(caller.planted)),
            "VIRTUAL_ENV": str(project / ".venv"),
            "PYTHONPATH": str(project / "stray"),
            "REAL_UV": UV,
            **dict(caller.route),
        }
    )
    if caller.service is not None:
        environment["PYPI_KEYCHAIN_SERVICE"] = caller.service
    started = int(time.time())
    result = subprocess.run(
        [*caller.launch, str(runner), *arguments],
        env=environment,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    output = result.stdout + result.stderr
    assert "isolated-" not in output
    assert leaks.read_text() == ""
    assert caller.wide not in output
    assert "exported-fixture" not in output
    uploaded = upload.read_text()
    assert bool(uploaded) == ("publish" in events.read_text().splitlines())
    if uploaded:
        assert uploaded not in output
        assert_limited(uploaded, started)
    assert PUBLISHER not in output
    released = "release v1.2.3" in events.read_text().splitlines()
    assert notes.read_text() == ("\n- Added.\n" if released else "")
    return result.returncode, events.read_text().splitlines(), output.splitlines()[-1]


@pytest.mark.parametrize(
    ("pypi", "events"),
    [("404", [*CHECKED, "publish", "verify", *RELEASED]), ("200", [*CHECKED, "verify", *RELEASED])],
)
def test_release_uploads_once_then_tags_and_releases(
    tmp_path: Path, pypi: str, events: list[str]
) -> None:
    status, observed, last_line = run_release(tmp_path, [], "ready", pypi)
    assert status == 0, last_line
    assert observed == events
    assert last_line == "Released hermes-tweet 1.2.3 as v1.2.3."


@pytest.mark.parametrize(
    ("case", "pypi", "events"),
    [("ready", "404", CHECKED), ("ready", "200", [*CHECKED, "verify"]), ("branch", "404", CHECKED)],
)
def test_dry_run_needs_no_token_and_releases_nothing(
    tmp_path: Path, case: str, pypi: str, events: list[str]
) -> None:
    status, observed, last_line = run_release(
        tmp_path, ["--dry-run"], case, pypi, caller=Caller(service=None)
    )
    assert status == 0, last_line
    assert observed == events
    assert last_line == DRY_RUN_END


def test_release_never_tags_files_that_differ_from_pypi(tmp_path: Path) -> None:
    status, observed, last_line = run_release(tmp_path, [], "mismatch", "200")
    assert status == 1
    assert observed == [*CHECKED, *["verify", "sleep 0"] * 4, "verify"]
    assert last_line == DIFFERENT


@pytest.mark.parametrize(("arguments", "case", "pypi", "expected"), REFUSALS)
def test_release_refuses_before_any_upload(
    tmp_path: Path, arguments: list[str], case: str, pypi: str, expected: tuple[int, str]
) -> None:
    status, observed, last_line = run_release(tmp_path, arguments, case, pypi)
    assert (status, last_line) == expected
    assert not {"publish", "verify", *RELEASED} & set(observed)


@pytest.mark.parametrize("service", [None, ""])
def test_release_stops_when_the_token_item_is_not_named(
    tmp_path: Path, service: str | None
) -> None:
    status, observed, last_line = run_release(
        tmp_path, [], "ready", "404", caller=Caller(service=service)
    )
    assert status == 1
    assert last_line == NO_ITEM_NAME
    assert observed == []


@pytest.mark.parametrize(
    ("case", "events"),
    [
        ("remote-success", CHECKED[1:]),
        ("remote-failure", CHECKED),
        ("remote-pending", CHECKED),
        ("remote-newer-failure", CHECKED),
        ("remote-other-account", CHECKED),
        ("remote-other-account-newer", CHECKED),
        ("remote-other-commit", CHECKED),
        ("ready", CHECKED),
    ],
)
def test_dry_run_skips_local_checks_only_after_they_passed_on_a_check_host(
    tmp_path: Path, case: str, events: list[str]
) -> None:
    status, observed, last_line = run_release(
        tmp_path, ["--dry-run"], case, "404", caller=Caller(service=None)
    )
    assert status == 0, last_line
    assert observed == events


def test_release_after_a_passing_check_host_run_uploads_without_local_checks(
    tmp_path: Path,
) -> None:
    status, observed, last_line = run_release(tmp_path, [], "remote-success", "404")
    assert status == 0, last_line
    assert observed == [*CHECKED[1:], "publish", "verify", *RELEASED]


@pytest.mark.parametrize("launch", LAUNCHES)
@pytest.mark.parametrize("route", ROUTES)
def test_no_caller_setting_shows_a_token_to_another_command(
    tmp_path: Path, launch: str, route: str
) -> None:
    status, observed, last_line = run_release(
        tmp_path, [], "ready", "404", caller=Caller(LAUNCHES[launch], ROUTES[route])
    )
    assert status == 0, last_line
    assert observed == [*CHECKED, "publish", "verify", *RELEASED]


def test_a_token_that_cannot_be_limited_stops_the_release(tmp_path: Path) -> None:
    status, observed, last_line = run_release(
        tmp_path, [], "ready", "404", caller=Caller(wide="not-a-pypi-token")
    )
    assert (status, last_line) == (1, LIMIT_FAILED)
    assert observed == CHECKED


@pytest.mark.parametrize(
    "minted",
    [
        WIDE,
        pypi_tokens.fake(b'[1, ["hermes-tweet"]]'),
        pypi_tokens.fake(b'[1, ["other-project"]]', b"[0, 9999999999, 0]"),
        pypi_tokens.fake(b'[1, ["hermes-tweet"]]', b"[0, 9999999999, 0]"),
    ],
    ids=["wide", "no expiry", "other project", "too long"],
)
def test_a_wider_or_longer_upload_token_is_refused(tmp_path: Path, minted: str) -> None:
    status, observed, last_line = run_release(
        tmp_path, [], "ready", "404", caller=Caller(minted=minted)
    )
    assert (status, last_line) == (1, LIMIT_REFUSED)
    assert observed == CHECKED


def test_a_planted_virtual_environment_never_sees_the_token(tmp_path: Path) -> None:
    status, observed, last_line = run_release(
        tmp_path, [], "ready", "404", caller=Caller(planted=True)
    )
    assert status == 0, last_line
    assert observed == [*CHECKED, "publish", "verify", *RELEASED]


def test_a_stray_module_never_runs_beside_the_token(tmp_path: Path) -> None:
    status, observed, last_line = run_release(
        tmp_path, [], "ready", "404", caller=Caller(stray=True)
    )
    assert status == 0, last_line
    assert observed == [*CHECKED, "publish", "verify", *RELEASED]


@pytest.mark.parametrize("case", ["late-change", "late-head"])
def test_a_tree_that_the_build_changed_never_reads_the_token(tmp_path: Path, case: str) -> None:
    status, observed, last_line = run_release(tmp_path, [], case, "404")
    assert (status, last_line) == (
        1,
        (
            "release-local: The build changed the tree. Review the changes, then rerun. "
            "Nothing was uploaded."
        ),
    )
    assert observed == CHECKED
