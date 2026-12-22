"""External legacy Word 97-2003 (.doc OLE2) adapter for AILANG Parse.

Converts a binary .doc file to OOXML .docx using headless LibreOffice (soffice)
inside a hardened, isolated temp directory with a completely scrubbed environment
and pure-Python pre-flight OLE2 / encryption checks.

CLI:
    python3 assets/doc_backends/adapter.py --check-available
    python3 assets/doc_backends/adapter.py <input.doc> <output.docx>

Stdout (JSON on success):
    {"ok": true, "docx_path": "...", "soffice_version": "...", "cell_marks": <int>}
    {"available": true, "soffice": "..."}  (for --check-available)
    {"available": false}                     (for --check-available)

Stderr (structured on error, exit code 1):
    ERR: <code>: <message>
    where <code> is one of:
      password_protected | corrupt_file | soffice_unavailable | timeout | conversion_failed
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
ENDOFCHAIN = 0xFFFFFFFE
FREESECT = 0xFFFFFFFF
FATSECT = 0xFFFFFFFD
DIFSECT = 0xFFFFFFFC

ENCRYPTION_ENTRY_NAMES = frozenset({
    "encryptedpackage",
    "strongencryptionspace",
    "strongencryptiondata",
    "encryptioninfo",
    "dataspaceinfo",
})

FIB_WORD_IDENTS = frozenset({0xA5EC, 0xA5DC})
FIB_FLAG_ENCRYPTED = 0x0100

DEFAULT_SOFFICE_CANDIDATES = (
    "/opt/homebrew/bin/soffice",
    "/Applications/LibreOffice.app/Contents/MacOS/soffice",
    "/usr/bin/soffice",
)

REGISTRY_MODIFICATIONS_XCU = """<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry" xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <item oor:path="/org.openoffice.Office.Common/Security/Scripting">
    <prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop>
    <prop oor:name="DisableMacrosExecution" oor:op="fuse"><value>true</value></prop>
  </item>
  <item oor:path="/org.openoffice.Office.Writer/Content/Update">
    <prop oor:name="Link" oor:op="fuse"><value>0</value></prop>
  </item>
  <item oor:path="/org.openoffice.Office.Common/Filter">
    <prop oor:name="UpdateLinks" oor:op="fuse"><value>0</value></prop>
  </item>
</oor:items>
"""

PASSWORD_KEYWORDS = (
    "password",
    "encrypted",
    "encryption",
    "protected",
    "wrong password",
    "invalid password",
)


def _err(code: str, message: str) -> int:
    clean = " ".join(message.strip().splitlines())
    print(f"ERR: {code}: {clean}", file=sys.stderr)
    return 1


def _count_cell_marks(region: bytes) -> int:
    """Count Word cell/row-terminator marks (0x07) in a .doc text region.

    A table cell's text ends with the cell mark 0x07; a table row ends with a
    second mark, so a 1x1 table carries at least two. Text pieces are either
    8-bit (cp1252) — a lone 07 — or UTF-16LE — the pair 07 00. Mixed piece
    tables make exactness impossible without parsing the piece table, so this
    is a heuristic count used only for the flattened-table warning, never a
    parse.
    """
    count = 0
    i = 0
    n = len(region)
    while i < n:
        if region[i] == 0x07:
            count += 1
            i += 2 if (i + 1 < n and region[i + 1] == 0x00) else 1
        else:
            i += 1
    return count


def find_soffice() -> str | None:
    """Locate the LibreOffice soffice binary.

    If DOCPARSE_SOFFICE_BIN is explicitly set and non-empty, only that path is
    accepted (no fallback) so callers and tests can force unavailability or pin
    a specific binary.
    """
    env_bin = os.environ.get("DOCPARSE_SOFFICE_BIN", "").strip()
    if env_bin:
        if os.path.isfile(env_bin) and os.access(env_bin, os.X_OK):
            return env_bin
        return shutil.which(env_bin)

    on_path = shutil.which("soffice")
    if on_path:
        return on_path

    for candidate in DEFAULT_SOFFICE_CANDIDATES:
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def _scrubbed_env(tmpdir: str) -> dict[str, str]:
    """Return a minimal environment containing zero inherited secrets/keys."""
    env = {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": os.path.join(tmpdir, "home"),
        "TMPDIR": tmpdir,
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "SAL_USE_VCLPLUGIN": "svp",
    }
    fc_path = os.environ.get("FONTCONFIG_PATH")
    if fc_path:
        env["FONTCONFIG_PATH"] = fc_path
    return env


def _read_sector(data: bytes, sid: int, sector_size: int) -> bytes | None:
    if sid >= 0xFFFFFFFC:
        return None
    offset = (sid + 1) * sector_size
    end = offset + sector_size
    if offset < 0 or end > len(data):
        return None
    return data[offset:end]


def _walk_chain(table: list[int], start_sid: int, max_steps: int) -> list[int]:
    chain: list[int] = []
    seen: set[int] = set()
    sid = start_sid
    steps = 0
    while sid < len(table) and sid < 0xFFFFFFFC and steps < max_steps:
        if sid in seen:
            break
        seen.add(sid)
        chain.append(sid)
        nxt = table[sid]
        if nxt in (ENDOFCHAIN, FREESECT):
            break
        sid = nxt
        steps += 1
    return chain


def _read_stream(
    data: bytes,
    fat: list[int],
    minifat: list[int],
    mini_stream: bytes,
    start_sid: int,
    stream_size: int,
    sector_size: int,
    mini_sector_size: int,
    mini_cutoff: int,
    max_bytes: int,
) -> bytes:
    wanted = min(stream_size, max_bytes)
    if wanted <= 0:
        return b""
    if stream_size < mini_cutoff and mini_stream and minifat:
        needed_sectors = (wanted + mini_sector_size - 1) // mini_sector_size
        chain = _walk_chain(minifat, start_sid, needed_sectors + 4)
        chunks = []
        for msid in chain:
            off = msid * mini_sector_size
            end = off + mini_sector_size
            if off < 0 or off >= len(mini_stream):
                break
            chunks.append(mini_stream[off:end])
            if sum(len(c) for c in chunks) >= wanted:
                break
        return b"".join(chunks)[:wanted]

    needed_sectors = (wanted + sector_size - 1) // sector_size
    chain = _walk_chain(fat, start_sid, needed_sectors + 4)
    chunks = []
    for sid in chain:
        sec = _read_sector(data, sid, sector_size)
        if sec is None:
            break
        chunks.append(sec)
        if sum(len(c) for c in chunks) >= wanted:
            break
    return b"".join(chunks)[:wanted]


def preflight_doc_info(path: Path) -> tuple[str | None, str | None, int]:
    """Validate OLE2 magic, minimal CFB structure, and encryption flags.

    Also counts the Word table cell marks (0x07) in the document text region
    (the legacy FIB fcMin..fcMac bounds of the WordDocument stream), which is
    the only reliable ground truth for "this .doc contains a table". Returns
    (None, None, cell_marks) if safe to hand to soffice, or (err_code, message,
    -1). cell_marks is -1 when the text bounds are unusable (the caller must
    stay silent rather than guess).
    """
    try:
        data = path.read_bytes()
    except OSError as e:
        return ("corrupt_file", f"could not read input file: {e}", -1)

    if len(data) < 512 or data[:8] != OLE2_MAGIC:
        return ("corrupt_file", "not a valid Word 97-2003 OLE2 binary file", -1)

    sector_shift = struct.unpack_from("<H", data, 0x1E)[0]
    mini_sector_shift = struct.unpack_from("<H", data, 0x20)[0]
    if sector_shift not in (9, 12) or mini_sector_shift != 6:
        return ("corrupt_file", "not a valid Word 97-2003 OLE2 binary file", -1)

    sector_size = 1 << sector_shift
    mini_sector_size = 1 << mini_sector_shift
    num_sectors = max(0, (len(data) - sector_size) // sector_size)
    if num_sectors == 0:
        return ("corrupt_file", "not a valid Word 97-2003 OLE2 binary file", -1)

    first_dir_sector = struct.unpack_from("<I", data, 0x30)[0]
    mini_cutoff = struct.unpack_from("<I", data, 0x38)[0]
    first_minifat_sector = struct.unpack_from("<I", data, 0x3C)[0]
    num_minifat_sectors = struct.unpack_from("<I", data, 0x40)[0]
    first_difat_sector = struct.unpack_from("<I", data, 0x44)[0]
    num_difat_sectors = struct.unpack_from("<I", data, 0x48)[0]

    # Collect FAT sector IDs from header DIFAT (109 entries) + DIFAT chain.
    fat_sids: list[int] = []
    for i in range(109):
        sid = struct.unpack_from("<I", data, 0x4C + i * 4)[0]
        if sid not in (FREESECT, ENDOFCHAIN):
            fat_sids.append(sid)

    difat_sid = first_difat_sector
    seen_difat: set[int] = set()
    entries_per_sector = sector_size // 4
    for _ in range(min(num_difat_sectors, num_sectors)):
        if difat_sid in (FREESECT, ENDOFCHAIN) or difat_sid in seen_difat:
            break
        seen_difat.add(difat_sid)
        sec = _read_sector(data, difat_sid, sector_size)
        if sec is None:
            break
        for i in range(entries_per_sector - 1):
            sid = struct.unpack_from("<I", sec, i * 4)[0]
            if sid not in (FREESECT, ENDOFCHAIN):
                fat_sids.append(sid)
        difat_sid = struct.unpack_from("<I", sec, (entries_per_sector - 1) * 4)[0]

    # Build FAT table.
    fat: list[int] = []
    seen_fat: set[int] = set()
    for sid in fat_sids:
        if sid in seen_fat:
            continue
        seen_fat.add(sid)
        sec = _read_sector(data, sid, sector_size)
        if sec is None:
            continue
        fat.extend(struct.unpack(f"<{entries_per_sector}I", sec))

    if not fat:
        return ("corrupt_file", "not a valid Word 97-2003 OLE2 binary file", -1)

    # Walk directory stream.
    dir_chain = _walk_chain(fat, first_dir_sector, min(num_sectors, 4096))
    root_entry: tuple[int, int] | None = None
    word_doc_entry: tuple[int, int] | None = None

    for sid in dir_chain:
        sec = _read_sector(data, sid, sector_size)
        if sec is None:
            break
        for off in range(0, sector_size, 128):
            entry = sec[off : off + 128]
            if len(entry) < 128:
                break
            obj_type = entry[0x42]
            if obj_type == 0:
                continue
            name_len = struct.unpack_from("<H", entry, 0x40)[0]
            if name_len < 2 or name_len > 64:
                continue
            raw_name = entry[: name_len - 2]
            try:
                name = raw_name.decode("utf-16-le").rstrip("\x00").lower()
            except UnicodeDecodeError:
                continue

            if name in ENCRYPTION_ENTRY_NAMES:
                return (
                    "password_protected",
                    "legacy .doc file is password-protected or encrypted",
                    -1,
                )

            start_sid = struct.unpack_from("<I", entry, 0x74)[0]
            stream_size = struct.unpack_from("<I", entry, 0x78)[0]
            if obj_type == 5 and root_entry is None:
                root_entry = (start_sid, stream_size)
            elif obj_type == 2 and name == "worddocument" and word_doc_entry is None:
                word_doc_entry = (start_sid, stream_size)

    cell_marks = -1
    if word_doc_entry is not None:
        wd_start, wd_size = word_doc_entry
        minifat: list[int] = []
        mini_stream = b""
        if wd_size < mini_cutoff and root_entry is not None and num_minifat_sectors > 0:
            mf_chain = _walk_chain(fat, first_minifat_sector, min(num_minifat_sectors, num_sectors))
            for sid in mf_chain:
                sec = _read_sector(data, sid, sector_size)
                if sec is not None:
                    minifat.extend(struct.unpack(f"<{entries_per_sector}I", sec))
            root_start, root_size = root_entry
            if root_size > 0:
                mini_stream = _read_stream(
                    data,
                    fat,
                    [],
                    b"",
                    root_start,
                    root_size,
                    sector_size,
                    mini_sector_size,
                    0,
                    min(root_size, 16 * 1024 * 1024),
                )

        wd_head = _read_stream(
            data,
            fat,
            minifat,
            mini_stream,
            wd_start,
            wd_size,
            sector_size,
            mini_sector_size,
            mini_cutoff,
            64,
        )
        if len(wd_head) >= 12:
            w_ident = struct.unpack_from("<H", wd_head, 0x00)[0]
            flags = struct.unpack_from("<H", wd_head, 0x0A)[0]
            if w_ident in FIB_WORD_IDENTS and (flags & FIB_FLAG_ENCRYPTED) != 0:
                return (
                    "password_protected",
                    "legacy .doc file is password-protected or encrypted",
                    -1,
                )

        # Cell marks (0x07) in the document text region: the ground truth for
        # "this .doc contains a table", used by the orchestrator to warn when
        # LibreOffice's conversion flattens one (a known macOS textutil issue).
        if len(wd_head) >= 32:
            fc_min = struct.unpack_from("<I", wd_head, 0x18)[0]
            fc_mac = struct.unpack_from("<I", wd_head, 0x1C)[0]
            if 0 < fc_min < fc_mac <= wd_size and (fc_mac - fc_min) <= 16 * 1024 * 1024:
                text = _read_stream(
                    data,
                    fat,
                    minifat,
                    mini_stream,
                    wd_start,
                    fc_mac,
                    sector_size,
                    mini_sector_size,
                    mini_cutoff,
                    min(fc_mac, 16 * 1024 * 1024),
                )
                cell_marks = _count_cell_marks(text[fc_min:fc_mac])

    return (None, None, cell_marks)


def preflight_check_doc(path: Path) -> tuple[str | None, str | None]:
    """Validate OLE2 magic, minimal CFB structure, and encryption flags.

    Kept as the two-tuple form callers (and tests) already pin; see
    preflight_doc_info for the version that also reports cell marks.
    """
    err_code, err_msg, _marks = preflight_doc_info(path)
    return (err_code, err_msg)


def _get_soffice_version(soffice: str, env: dict[str, str]) -> str:
    try:
        r = subprocess.run(
            [soffice, "--version"],
            env=env,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip().splitlines()[0]
    except Exception:
        pass
    return "unknown"


def _verify_docx(docx_path: Path) -> bool:
    if not docx_path.is_file() or docx_path.stat().st_size == 0:
        return False
    try:
        with zipfile.ZipFile(docx_path, "r") as zf:
            return "word/document.xml" in zf.namelist()
    except (zipfile.BadZipFile, OSError):
        return False


def _atomic_copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp_dst = dst.parent / f".{dst.name}.tmp.{os.getpid()}"
    try:
        shutil.copyfile(src, tmp_dst)
        os.replace(tmp_dst, dst)
    finally:
        if tmp_dst.exists():
            try:
                tmp_dst.unlink()
            except OSError:
                pass


def convert_doc(input_path: Path, output_path: Path) -> int:
    if not input_path.is_file():
        return _err("corrupt_file", f"input file not found: {input_path}")

    err_code, err_msg, cell_marks = preflight_doc_info(input_path)
    if err_code is not None:
        return _err(err_code, err_msg or "invalid .doc file")

    soffice = find_soffice()
    if not soffice:
        return _err(
            "soffice_unavailable",
            "LibreOffice (soffice) is not installed; install LibreOffice or convert .doc to .docx",
        )

    try:
        timeout_sec = int(os.environ.get("DOCPARSE_DOC_TIMEOUT", "30"))
    except ValueError:
        timeout_sec = 30
    if timeout_sec <= 0:
        timeout_sec = 30

    tmpdir = tempfile.mkdtemp(prefix="docparse-doc-")
    try:
        in_dir = Path(tmpdir) / "in"
        out_dir = Path(tmpdir) / "out"
        home_dir = Path(tmpdir) / "home"
        profile_user_dir = Path(tmpdir) / "profile" / "user"
        in_dir.mkdir(parents=True, exist_ok=True)
        out_dir.mkdir(parents=True, exist_ok=True)
        home_dir.mkdir(parents=True, exist_ok=True)
        profile_user_dir.mkdir(parents=True, exist_ok=True)

        (profile_user_dir / "registrymodifications.xcu").write_text(
            REGISTRY_MODIFICATIONS_XCU, encoding="utf-8"
        )

        staged_in = in_dir / "document.doc"
        shutil.copyfile(input_path, staged_in)

        env = _scrubbed_env(tmpdir)
        profile_uri = (Path(tmpdir) / "profile").as_uri()
        cmd = [
            soffice,
            "--headless",
            "--nologo",
            "--nodefault",
            "--nofirststartwizard",
            "--norestore",
            "--nolockcheck",
            f"-env:UserInstallation={profile_uri}",
            "--convert-to",
            "docx:MS Word 2007 XML",
            "--outdir",
            str(out_dir),
            str(staged_in),
        ]

        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
            start_new_session=True,
        )
        try:
            stdout, stderr = proc.communicate(timeout=timeout_sec)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
            try:
                proc.communicate(timeout=5)
            except Exception:
                pass
            return _err(
                "timeout",
                f"LibreOffice timed out after {timeout_sec}s converting .doc file",
            )

        out_docx = out_dir / "document.docx"
        if not _verify_docx(out_docx):
            combined = f"{stderr or ''}\n{stdout or ''}".strip()
            low = combined.lower()
            if any(kw in low for kw in PASSWORD_KEYWORDS):
                return _err(
                    "password_protected",
                    "legacy .doc file is password-protected or encrypted",
                )
            if "could not be loaded" in low or "corrupt" in low or "invalid" in low:
                return _err(
                    "corrupt_file",
                    f"LibreOffice could not load .doc file: {combined or f'exit code {proc.returncode}'}",
                )
            return _err(
                "conversion_failed",
                f"LibreOffice failed to produce a valid .docx (exit {proc.returncode}): {combined or 'missing or invalid word/document.xml'}",
            )

        _atomic_copy(out_docx, output_path)
        version = _get_soffice_version(soffice, env)
        json.dump(
            {
                "ok": True,
                "docx_path": str(output_path),
                "soffice_version": version,
                "cell_marks": cell_marks,
            },
            sys.stdout,
            ensure_ascii=False,
        )
        return 0
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def main() -> int:
    if len(sys.argv) == 2 and sys.argv[1] == "--check-available":
        soffice = find_soffice()
        if soffice:
            json.dump({"available": True, "soffice": soffice}, sys.stdout, ensure_ascii=False)
        else:
            json.dump({"available": False}, sys.stdout, ensure_ascii=False)
        return 0

    if len(sys.argv) != 3:
        return _err("conversion_failed", "usage: adapter.py <input.doc> <output.docx>")

    return convert_doc(Path(sys.argv[1]), Path(sys.argv[2]))


if __name__ == "__main__":
    sys.exit(main())
