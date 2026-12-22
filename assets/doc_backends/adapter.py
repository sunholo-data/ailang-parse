"""External legacy Word 97-2003 (.doc OLE2) adapter for AILANG Parse.

Invoked from AILANG Parse via std/process.exec:
    adapter.py <doc_path> <out_dir>

Converts the legacy binary .doc to .docx with headless LibreOffice, into the
directory AILANG names (the docx parser then runs on the converted file), and
emits JSON on stdout:
    {"docx": "<absolute path of the converted .docx>", "warnings": [str],
     "soffice": "<binary used>", "seconds": <float>}

Untrusted-input posture (the caller treats the .doc as hostile):
  * a throwaway LibreOffice profile is created per run (-env:UserInstallation),
    so no user macro library, trusted path or setting exists;
  * that profile's registrymodifications.xcu disables macro execution
    (MacroExecutionMode 0 and DisableMacrosExecution) — and a headless
    conversion does not follow external links or show link-update prompts;
  * the soffice process runs with a sanitized environment (PATH, HOME pointed
    at the throwaway profile, TMPDIR, LANG) — nothing else is inherited, so no
    secrets reach the child;
  * it runs in its own process group and is killed with SIGKILL when the
    timeout expires (DOCPARSE_DOC_TIMEOUT seconds, default 120);
  * the converted file is renamed to a name derived from the input path, so
    two concurrent parses of same-named .doc files cannot collide.

Failure classification (LibreOffice can produce no output file while still
reporting exit status 0, so the OUTPUT FILE is checked, not the exit status):
  * no soffice on PATH              -> "ERR: LibreOffice (soffice) not found ..."
  * soffice reports a password      -> "ERR: the .doc file is password-protected ..."
  * no output file / not a DOCX zip -> "ERR: LibreOffice produced no DOCX output ..."
Errors print one "ERR: ..." line to stderr and exit 1 (the xls adapter's
convention), which the AILANG bridge propagates to the caller verbatim.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path


def _err(msg: str) -> int:
    print(f"ERR: {msg}", file=sys.stderr)
    return 1


def _soffice_binary() -> str | None:
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _disable_macros_xcu(profile_dir: Path) -> Path:
    """Minimal profile hardening: never execute document macros."""
    user = profile_dir / "user"
    user.mkdir(parents=True, exist_ok=True)
    xcu = user / "registrymodifications.xcu"
    xcu.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<oor:items xmlns:oor="http://openoffice.org/2001/registry"'
        ' xmlns:xs="http://www.w3.org/2001/XMLSchema">\n'
        " <item oor:path=\"/org.openoffice.Office.Common/Security/Scripting\">"
        '<prop oor:name="MacroExecutionMode" oor:op="fuse"><value>0</value></prop></item>\n'
        " <item oor:path=\"/org.openoffice.Office.Common/Security/Scripting\">"
        '<prop oor:name="DisableMacrosExecution" oor:op="fuse"><value>true</value></prop></item>\n'
        "</oor:items>\n",
        encoding="utf-8",
    )
    return xcu


def _sanitized_env(profile_dir: Path, tmp_dir: str) -> dict[str, str]:
    path = os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin")
    return {
        "PATH": path,
        "HOME": str(profile_dir),
        "TMPDIR": tmp_dir,
        "LANG": os.environ.get("LANG", "C.UTF-8"),
    }


def _fresh_docx(out_dir: Path, started: float) -> Path | None:
    """The .docx soffice just wrote into out_dir, whichever stem case it used."""
    candidates: list[tuple[float, Path]] = []
    for entry in out_dir.iterdir():
        if not entry.name.lower().endswith(".docx") or not entry.is_file():
            continue
        mtime = entry.stat().st_mtime
        if mtime >= started - 1.0:
            candidates.append((mtime, entry))
    if not candidates:
        return None
    candidates.sort()
    return candidates[-1][1]


def _valid_docx(path: Path) -> bool:
    """A DOCX LibreOffice would claim to have written: a ZIP holding the
    content types and the main document part."""
    try:
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
    except Exception:
        return False
    return "[Content_Types].xml" in names and "word/document.xml" in names


def main() -> int:
    if len(sys.argv) != 3:
        return _err("usage: adapter.py <doc_path> <out_dir>")

    doc_path = Path(sys.argv[1])
    out_dir = Path(sys.argv[2])
    if not doc_path.is_file():
        return _err(f"file not found: {doc_path}")

    soffice = _soffice_binary()
    if soffice is None:
        return _err(
            "LibreOffice (soffice) is not installed; install LibreOffice "
            "(e.g. apt install libreoffice-writer) to parse legacy .doc files"
        )

    out_dir.mkdir(parents=True, exist_ok=True)

    profile_dir = Path(tempfile.mkdtemp(prefix="docparse-lo-profile-"))
    tmp_dir = tempfile.gettempdir()
    try:
        _disable_macros_xcu(profile_dir)
        target = out_dir / f"docparse-doc-{hashlib.sha256(str(doc_path).encode()).hexdigest()[:16]}.docx"
        # A previous run's output for the same path must not be mistaken for
        # this run's (the _fresh_docx scan is mtime-based; belt and braces).
        target.unlink(missing_ok=True)

        cmd = [
            soffice,
            "--headless",
            "--norestore",
            "--nolockcheck",
            "--nodefault",
            "--nofirststartwizard",
            f"-env:UserInstallation=file://{profile_dir}",
            "--convert-to",
            "docx:MS Word 2007 XML",
            "--outdir",
            str(out_dir),
            str(doc_path),
        ]
        env = _sanitized_env(profile_dir, tmp_dir)
        timeout = float(os.environ.get("DOCPARSE_DOC_TIMEOUT", "120"))
        started = time.time()

        proc = subprocess.Popen(  # noqa: S603 - soffice resolved from PATH, args fixed
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            start_new_session=True,
        )
        try:
            stdout, stderr = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            # Kill the whole process group: soffice forks oosplash/helpers.
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                proc.kill()
            proc.wait()
            return _err(
                f"legacy .doc conversion timed out after {int(timeout)}s and was killed"
            )

        combined = (stdout or b"").decode("utf-8", "replace") + (stderr or b"").decode("utf-8", "replace")

        produced = _fresh_docx(out_dir, started)
        if produced is None:
            lowered = combined.lower()
            if "password" in lowered or "encrypt" in lowered:
                return _err(
                    "the .doc file is password-protected; remove the password and try again"
                )
            status = proc.returncode
            return _err(
                "LibreOffice produced no DOCX output (exit status "
                f"{status}); the file may be damaged or not a Word 97-2003 document"
            )

        # Rename to the unique name before handing the path back, so a second
        # conversion of a same-named file cannot clobber this one mid-parse.
        os.replace(produced, target)
        if not _valid_docx(target):
            target.unlink(missing_ok=True)
            return _err(
                "LibreOffice's output is not a readable DOCX; the .doc may be damaged"
            )

        warnings: list[str] = []
        json.dump(
            {
                "docx": str(target.resolve()),
                "warnings": warnings,
                "soffice": Path(soffice).name,
                "seconds": round(time.time() - started, 1),
            },
            sys.stdout,
            ensure_ascii=False,
        )
        return 0
    finally:
        shutil.rmtree(profile_dir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
