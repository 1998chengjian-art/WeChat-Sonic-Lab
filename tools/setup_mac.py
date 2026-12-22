"""First installation on a dedicated Mac. Never boot a phone or run a suite."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import socket
import subprocess as sp
import sys
import tempfile
import zipfile

REPO = Path(__file__).resolve().parents[1]
BASE = REPO.parent
PORTS = (19840, 19841, 19843, 19844, 19846, 19852)
# Pinned public layers contain just the JVM artifact or static files we need.
LAYERS = {
    "sonic-server-controller": "13ce9b88c57c409b88cac026efe5ec02b2eb2af94cd5c44cf02afe2d2f9dd271",
    "sonic-server-folder": "308ed6ca873e040b020c5f66d1018ebc088cba2fa7011a51d702fa00d8664c70",
    "sonic-server-gateway": "6897d4466f4a7424cc58fde4358189d0b36f6437c142afe1c78a904ed6b6c387",
    "sonic-client-web": "44f03a45a936f7530ad1dba0a768ea860b044ce096a380d0e848ba3935cd92dc",
}
# MySQL 8.0.40, Sonic Agent 2.7.2 and Caddy 2.9.1 (upstream SHA-512).
MAC = {
    "x86_64": (
        "a416ee86e72f22089c41911bfee08be0d4dab3b816923be7b465f65df555b36d",
        "7f753f8be753ca862fecb1464e9cbdcc454471a239374d399b271bc4fee3bac9",
        "41198e1ddd19ce6266395f740c2332d9bc29a9ad31670bf5692a92f17b4c04c4b90fce21b87e7f206c2c404b90542d58944b50d504d555bf530274f42009c32a",
    ),
    "arm64": (
        "a0b8449c19ef59ca688c93ffd89d42f5d78abe6cc136c0d754c6ccb3b202fb9a",
        "941cc698e47baa93ed4396b7b97d7a78cb433ba103ba79d39f6ba63ad3f6cb2b",
        "246b4ab9755b584f81db37b640af806161da9e292277b17f4fa4f3da987da8f959d9b4cd763e0721e15f3680f530b445feac5f9ecfbefd33dc41b911eb5c8c45",
    ),
}
WDA = "7c702a0509a1178968526597a344990a46dbdd8b"
CURL = ["/usr/bin/curl", "-q", "--proto", "=https", "--proto-redir", "=https",
        "-fsSL", "--retry", "2", "--connect-timeout", "20", "--max-time", "900"]


def verify(path, digest):
    h = hashlib.sha512() if len(digest) == 128 else hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    if h.hexdigest() != digest:
        raise ValueError(f"Checksum mismatch: {path.name}. Check the download before retrying.")


def fetch(path, digest, url=None, layer=None):
    print("Checking", path.name, flush=True)
    if path.is_symlink():
        raise ValueError(f"Refusing symlink in cache: {path.name}")
    if path.exists():
        verify(path, digest)
        return path
    args, config = [], b""
    if layer:
        repo = "sonicorg/" + layer
        auth = "https://auth.docker.io/token?service=registry.docker.io&scope=repository:" + repo + ":pull"
        token = json.loads(sp.check_output(CURL + [auth]))["token"]
        config = ('header = "Authorization: Bearer ' + token + '"\n').encode()
        args = ["--config", "-"]
        url = f"https://registry-1.docker.io/v2/{repo}/blobs/sha256:{digest}"
    with tempfile.TemporaryDirectory(dir=path.parent) as scratch:
        part = Path(scratch) / path.name
        sp.run(CURL + args + ["--output", part, url], input=config, check=True)
        verify(part, digest)
        part.rename(path)
    return path


def downloads(cache, arch):
    mysql, agent, caddy = MAC[arch]
    cpu = "amd64" if arch == "x86_64" else "arm64"
    suffix = "" if arch == "x86_64" else "-arm64"
    files = {}
    for name, digest in LAYERS.items():
        filename = "web.tgz" if name == "sonic-client-web" else name + ".tgz"
        files[name] = fetch(cache / filename, digest, layer=name)
    files["mysql"] = fetch(cache / f"mysql{suffix}.tar.gz", mysql,
        f"https://cdn.mysql.com/archives/mysql-8.0/mysql-8.0.40-macos14-{arch}.tar.gz")
    files["agent"] = fetch(cache / f"agent{suffix}.zip", agent,
        f"https://github.com/SonicCloudOrg/sonic-agent/releases/download/v2.7.2/sonic-agent-v2.7.2-macosx_{arch}.zip")
    files["caddy"] = fetch(cache / f"caddy-{cpu}.tar.gz", caddy,
        f"https://github.com/caddyserver/caddy/releases/download/v2.9.1/caddy_2.9.1_mac_{cpu}.tar.gz")
    files["wda"] = fetch(cache / "wda.tar.gz", "bcae8a09f5df2d8c08ed9a89db088bb94c9459e680fd47dd0f234be3c33f0377",
        f"https://codeload.github.com/SonicCloudOrg/sonic-ios-wda/tar.gz/{WDA}")
    return files


def check_layout(repo):
    if repo.name != "submission":
        raise ValueError("Clone into an empty lab root using 'git clone <url> submission'.")
    base = repo.parent
    if len(os.fsencode(base / "lab/db.sock")) >= 104:
        raise ValueError("Choose a shorter lab directory for the MySQL socket.")
    for name in ("lab", "private", "src/sonic-ios-wda", "artifacts/caddy"):
        path = base / name
        if path.exists() or path.is_symlink() or path.parent.is_symlink():
            raise ValueError(f"Refusing to overwrite {path}. Use a fresh lab directory.")


def check_ports():
    for port in PORTS:
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError as exc:
                raise RuntimeError(f"Local port {port} is in use. No services stopped.") from exc


def extract(archive, dest, *args):
    dest.mkdir(parents=True, exist_ok=True)
    sp.run(["/usr/bin/tar", "-xzf", archive, "-C", dest, *args], check=True)


def prepare(stage, files, arch):
    lab = stage / "lab"
    for name in ("logs", "pids", "home", "db", "ios/bin"):
        (lab / name).mkdir(parents=True)
    shutil.copytree(REPO / "tools/bin", lab / "bin")
    for name in ("iproxy", "idevicepair", "idevice_id"):
        binary = shutil.which(name)
        if binary:
            (lab / "ios/bin" / name).symlink_to(binary)
    for name in LAYERS:
        if name == "sonic-client-web":
            extract(files[name], lab / "web", "--strip-components=4", "usr/share/nginx/html")
        else:
            extract(files[name], lab / "jars", name + ".jar")
    extract(files["caddy"], stage, "caddy")
    (stage / "caddy").chmod(0o700)
    extract(files["wda"], stage / "sonic-ios-wda", "--strip-components=1")
    with zipfile.ZipFile(files["agent"]) as z:
        z.extractall(lab / "agent")
    for f in (lab / "agent/plugins").iterdir():
        if f.is_file():
            f.chmod(0o700)
    for check in (lab / "web/index.html", lab / f"agent/sonic-agent-macosx-{arch}.jar",
                  stage / "sonic-ios-wda/WebDriverAgent.xcodeproj/project.pbxproj"):
        if not check.is_file():
            raise ValueError(f"Missing release file {check.name}")
    extract(files["mysql"], lab / "mysql", "--strip-components=1")
    # Initialization exits without starting a listener. lab.py creates local credentials at first boot.
    print("Initializing a fresh local database", flush=True)
    sp.run([lab / "mysql/bin/mysqld", "--no-defaults", "--initialize-insecure",
            f"--basedir={lab}/mysql", f"--datadir={lab}/db"], check=True)


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--cache-dir", type=Path, default=BASE / "artifacts")
    args.add_argument("--prepare-only", action="store_true", help="Extract and initialize without starting any services")
    opt = args.parse_args()
    os.umask(0o077)
    arch = platform.machine()
    if sys.platform != "darwin" or arch not in MAC or os.geteuid() == 0:
        raise ValueError("Run as a regular user on an Intel or Apple Silicon Mac.")
    check_layout(REPO)
    if not opt.prepare_only:
        check_ports()
    from lab import J
    result = sp.run([J, "-version"], capture_output=True, text=True)
    if result.returncode or 'version "17.' not in result.stderr:
        raise ValueError("Install JDK 17 with 'brew install openjdk@17' or set JAVA_HOME.")
    cache = opt.cache_dir.expanduser().resolve()
    if cache == REPO or REPO in cache.parents:
        raise ValueError("Keep the download cache outside the repository.")
    cache.mkdir(parents=True, exist_ok=True)
    files = downloads(cache, arch)
    with tempfile.TemporaryDirectory(dir=BASE) as tmp:
        stage = Path(tmp)
        prepare(stage, files, arch)
        check_layout(REPO)
        for name in ("artifacts", "src"):
            (BASE / name).mkdir(exist_ok=True)
        (BASE / "private").mkdir(mode=0o700)
        (stage / "caddy").rename(BASE / "artifacts/caddy")
        (stage / "sonic-ios-wda").rename(BASE / "src/sonic-ios-wda")
        (stage / "lab").rename(BASE / "lab")
    if opt.prepare_only:
        print("Prepared only. See the README for startup and local account setup.")
        return
    for script, options in (("lab.py", ["server"]), ("platform_api.py", ["--project-only"])):
        sp.run([sys.executable, "-B", REPO / "tools" / script, *options], check=True)
    print("Open http://127.0.0.1:19840 · credentials in ../private/login.txt")
    print("No phone has been bound. See the README for Xcode signing and test installation.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, sp.CalledProcessError) as exc:
        sys.exit(f"Setup stopped: {exc}")
