"""Build and smoke-test a deterministic oracle-minecraft-bridge.pyz archive."""

import argparse
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile


ROOT = Path(__file__).resolve().parents[1]
PACKAGE_DIR = ROOT / "oracle_minecraft"
EPOCH = (2026, 1, 1, 0, 0, 0)
ENTRYPOINT = "from oracle_minecraft.amp_bridge import main\nraise SystemExit(main())\n"


def add_bytes(zf, arcname, data):
    info = zipfile.ZipInfo(arcname, date_time=EPOCH)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    zf.writestr(info, data)


def build_archive(output_path):
    sys.path.insert(0, str(ROOT))
    from oracle_minecraft.inference import PERSONA  # noqa: E402
    from oracle_minecraft.knowledge import CATALOG_PATH  # noqa: E402

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output_path.parent, suffix=".pyz.tmp", delete=False) as tmp:
        staged = Path(tmp.name)
    try:
        with zipfile.ZipFile(staged, "w") as zf:
            add_bytes(zf, "__main__.py", ENTRYPOINT.encode("utf-8"))
            for py_file in sorted(PACKAGE_DIR.glob("*.py")):
                add_bytes(zf, f"oracle_minecraft/{py_file.name}", py_file.read_bytes())
            add_bytes(zf, f"oracle_minecraft/{PERSONA.name}", PERSONA.read_bytes())
            add_bytes(zf, f"oracle_minecraft/{CATALOG_PATH.name}", CATALOG_PATH.read_bytes())

        # Smoke-check --help and exit code 78 on unsafe credential file before promoting.
        subprocess.run([sys.executable, "-B", str(staged), "--help"],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with tempfile.TemporaryDirectory() as temp_dir:
            bad_cred = Path(temp_dir) / "bad-cred"
            bad_cred.write_text("test\n", encoding="utf-8")
            bad_cred.chmod(0o644)
            proc = subprocess.run(
                [sys.executable, "-B", str(staged),
                 "--amp-url", "http://127.0.0.1:8080", "--username", "test",
                 "--credential-file", str(bad_cred), "--inference-socket", "/nonexistent.sock"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            )
            if proc.returncode != 78:
                raise RuntimeError(f"Expected exit code 78 on unsafe credential, got {proc.returncode}")

        staged.replace(output_path)
    except BaseException:
        staged.unlink(missing_ok=True)
        raise

    digest = hashlib.sha256(output_path.read_bytes()).hexdigest()
    return digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "build/oracle-minecraft-bridge.pyz",
        help="output .pyz path",
    )
    args = parser.parse_args()
    digest = build_archive(args.output)
    print(f"{digest}  {args.output}")


if __name__ == "__main__":
    main()
