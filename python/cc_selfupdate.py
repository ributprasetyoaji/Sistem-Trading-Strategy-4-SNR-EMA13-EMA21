# -*- coding: utf-8 -*-
"""CC SELF-UPDATE (v3.74, permintaan user: "refresh tanpa mulai ulang
bat"): engine memperbarui file KODE dari repo GitHub-nya sendiri, lalu
engine di-restart via /api/update (tombol UPDATE di dashboard).

KEAMANAN FILE (allowlist KETAT):
  - Hanya path berawalan "python/" + "requirements.txt" yang boleh
    ditulis.  .bat / data/ / tests/ / state TIDAK PERNAH disentuh.
  - File ditulis tmp + os.replace (atomic; gagal = file lama utuh).
  - Tanpa token -> fitur off (return None, tidak pernah raise).
"""
import base64
import hashlib
import json
import os
import re
import tempfile
import threading
import urllib.request

REPO = "ributprasetyoaji/Sistem-Trading-Strategy-4-SNR-EMA13-EMA21"
BRANCH = "main"
ALLOW_PREFIX = ("python/",)
ALLOW_FILES = ("requirements.txt",)
TIMEOUT = 20.0
_UPDATE_LOCK = threading.Lock()
# folder repo = induk dari python/ (BUKAN CWD -- bat VPS
# selalu cd dulu, tapi jangan percaya kebetulan)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


_BAT_TOKEN_RE = re.compile(
    r'set\s+"?(?:RBT_GH_)?TOKEN\s*=\s*([A-Za-z0-9_.\-]{20,})', re.I)


def _token_from_bat(root):
    """v3.96: token cadangan dari MULAI_SEMUA.bat / *.bat
    di folder repo (bat VPS menanam token di baris set "TOKEN=").
    KRUSIAL utk bat LAMA yang jalan di memori sebelum ada baris
    passthrough RBT_GH_TOKEN -- klik UPDATE tetap harus bisa."""
    cands = [os.path.join(root, "MULAI_SEMUA.bat")]
    try:
        for n in sorted(os.listdir(root)):
            if n.lower().endswith(".bat"):
                fp = os.path.join(root, n)
                if fp not in cands:
                    cands.append(fp)
    except Exception:
        pass
    for fp in cands:
        try:
            if not os.path.isfile(fp):
                continue
            txt = open(fp, encoding="utf-8", errors="ignore").read()
            m = _BAT_TOKEN_RE.search(txt)
            if m:
                return m.group(1).strip()
        except Exception:
            pass
    return None


def resolve_token(root="."):
    """Env RBT_GH_TOKEN > github_token.txt > data/gh_token.txt >
    token yang ditanam di MULAI_SEMUA.bat / *.bat (folder repo)."""
    tok = (os.environ.get("RBT_GH_TOKEN") or "").strip()
    if tok:
        return tok
    for f in (os.path.join(root, "github_token.txt"),
              os.path.join(root, "TOKEN.txt"),
              os.path.join(root, "data", "gh_token.txt")):
        try:
            if os.path.exists(f):
                t = open(f, encoding="utf-8").read().strip()
                if t:
                    return t
        except Exception:
            pass
    return _token_from_bat(root)


def blob_sha(content):
    """Git blob SHA-1 dari bytes (utk banding dgn tree GitHub)."""
    h = hashlib.sha1()
    h.update(b"blob %d\x00" % len(content))
    h.update(content)
    return h.hexdigest()


def _req_json(url, token):
    req = urllib.request.Request(url)
    if token:
        req.add_header("Authorization", "Bearer %s" % token)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("User-Agent", "RBT-FX-selfupdate")
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return json.loads(r.read().decode("utf-8"))


def _fetch_raw(url, token):
    req = urllib.request.Request(url)
    if token:
        req.add_header("Authorization", "Bearer %s" % token)
    req.add_header("Accept", "application/vnd.github.raw")
    req.add_header("User-Agent", "RBT-FX-selfupdate")
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return r.read()


def _allowed(path):
    # Git paths selalu memakai '/'. Tolak traversal dan sintaks Windows.
    if not isinstance(path, str) or not path or "\\" in path or ":" in path or "\x00" in path:
        return False
    parts = path.split("/")
    if any(p in ("", ".", "..") for p in parts):
        return False
    # Konfigurasi, state, dan kredensial lokal jangan pernah di-update.
    name = parts[-1].lower()
    if name in ("cc_config.json", "token.txt", "github_token.txt",
                "mt5_path.txt", ".env") or name.endswith("_state.json"):
        return False
    return (path.startswith(ALLOW_PREFIX) or path in ALLOW_FILES)


def _safe_target(root, path):
    """Tolak direktori lokal berupa link/junction yang keluar allowlist."""
    if not _allowed(path):
        return None
    root = os.path.realpath(root)
    fp = os.path.join(root, *path.split("/"))
    allowed_root = root if path == "requirements.txt" else os.path.join(root, "python")
    parent = os.path.realpath(os.path.dirname(fp))
    allowed = os.path.realpath(allowed_root)
    # Jangan baca/tulis lewat symlink file lokal atau direktori keluar root.
    if os.path.islink(fp):
        return None
    # Root python sendiri tidak boleh menjadi symlink ke lokasi luar root.
    try:
        if os.path.commonpath([root, allowed]) != root:
            return None
        if os.path.commonpath([allowed, parent]) != allowed:
            return None
    except ValueError:  # drive berbeda pada Windows
        return None
    return fp


def tree(repo=None, branch=None, token=None):
    """{path: blob_sha} file DIIZINKAN di repo (blob saja)."""
    repo = repo or REPO
    branch = branch or BRANCH
    d = _req_json("https://api.github.com/repos/%s/git/trees/%s"
                  "?recursive=1" % (repo, branch), token)
    out = {}
    for it in (d.get("tree") or []):
        if it.get("type") != "blob" or it.get("mode", "100644") not in ("100644", "100755"):
            continue
        p = str(it.get("path") or "")
        if _allowed(p):
            out[p] = str(it.get("sha") or "")
    return out


def plan(repo=None, branch=None, token=None, root=".", remote=None):
    """Daftar path yang BEDA dgn lokal (urut).  File lokal hilang =
    perlu diunduh.  Error network -> raises (pemanggil tangkap)."""
    remote = tree(repo, branch, token) if remote is None else remote
    need = []
    for p, sha in sorted(remote.items()):
        if not _allowed(p):
            continue                       # pengaman pertama: jangan
                                           #   bandingkan path terlarang
        fp = _safe_target(root, p)
        if fp is None:
            continue
        try:
            with open(fp, "rb") as f:
                if blob_sha(f.read()) == sha:
                    continue
        except OSError:
            pass
        need.append(p)
    return need


def apply_updates(paths, repo=None, branch=None, token=None, root=".",
                  expected=None):
    """Unduh dan verifikasi seluruh file sebelum mengganti file mana pun.

    Jika penulisan gagal, coba kembalikan file yang sudah diganti. Penggantian
    setiap file tetap atomic; jika proses mati mendadak rollback tidak dijamin.
    """
    repo = repo or REPO
    branch = branch or BRANCH
    staged = []
    for p in paths:
        fp = _safe_target(root, p)
        if fp is None:
            continue
        data = _fetch_raw("https://api.github.com/repos/%s/contents/%s"
                          "?ref=%s" % (repo, p, branch), token)
        if expected is not None and (p not in expected or
                                     blob_sha(data) != expected[p]):
            raise ValueError("checksum update tidak cocok: %s" % p)
        try:
            with open(fp, "rb") as f:
                previous = f.read()
        except FileNotFoundError:
            previous = None
        staged.append((p, fp, data, previous))

    def _replace(fp, data):
        os.makedirs(os.path.dirname(fp) or ".", exist_ok=True)
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(dir=os.path.dirname(fp) or ".",
                                             prefix=".rbt_upd_", delete=False) as f:
                tmp = f.name
                f.write(data)
            os.replace(tmp, fp)
            tmp = None
        finally:
            if tmp:
                try:
                    os.remove(tmp)
                except OSError:
                    pass

    done = []
    try:
        for p, fp, data, previous in staged:
            # Tolak perubahan link yang terjadi sejak proses staging.
            if _safe_target(root, p) != fp:
                raise ValueError("path update berubah: %s" % p)
            _replace(fp, data)
            done.append((p, fp, previous))
    except Exception as error:
        failed = []
        for p, fp, previous in reversed(done):
            if _safe_target(root, p) != fp:
                failed.append(p)
                continue
            try:
                if previous is None:
                    os.remove(fp)
                else:
                    _replace(fp, previous)
            except OSError:
                failed.append(p)
        if failed:
            raise RuntimeError("Update gagal; pemulihan file gagal: %s" %
                               ", ".join(failed)) from error
        raise
    return [p for p, _, _ in done]


def run(root=None):
    """High-level: (files, err).  files=None bila gagal/error (dgn
    pesan err); files=[] = sudah termutakhir (tanpa perubahan).
    root default = folder repo dr lokasi file ini (bukan CWD)."""
    root = ROOT if root is None else root
    if not _UPDATE_LOCK.acquire(blocking=False):
        return None, "update lain sedang berjalan"
    try:
        tok = resolve_token(root)
        if not tok:
            return None, ("token GitHub tidak ada -- butuh env "
                          "RBT_GH_TOKEN, github_token.txt, atau token "
                          "di MULAI_SEMUA.bat")
        remote = tree(token=tok)
        need = plan(token=tok, root=root, remote=remote)
        if not need:
            return [], None
        return apply_updates(need, token=tok, root=root, expected=remote), None
    except Exception as e:
        return None, str(e)
    finally:
        _UPDATE_LOCK.release()
