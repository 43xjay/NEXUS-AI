"""Bundle prebuilt frontend, pinned Windows wheels and CPython. Run in project root."""

import hashlib
import json
import shutil
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def build(cache):
    runtime = cache / "runtime.zip"
    assert (
        digest(runtime)
        == "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964"
    )
    target = Path(".runtime/windows/Nexus")
    folder = target / "runtime"
    if target.exists():
        if target.is_symlink() or not (target / "runtime/python.exe").exists():
            raise ValueError("Unexpected build directory")
        shutil.rmtree(target)
    folder.mkdir(parents=True)
    with ZipFile(runtime) as archive:
        archive.extractall(folder)
    (folder / "python314._pth").write_bytes(b"python314.zip\r\n.\r\n..\r\npackages\r\n")
    for line in Path("windows/requirements.lock").read_text().splitlines():
        spec, checksum = line.split(" --hash=sha256:")
        name, version = spec.split("==")
        matches = list((cache / "wheels314").glob(f"{name}-{version}-*.whl"))
        if len(matches) != 1 or digest(matches[0]) != checksum:
            raise ValueError(spec)
        with ZipFile(matches[0]) as whl:
            whl.extractall(folder / "packages")
    licenses = target / "notices"
    packages = json.loads(Path("package-lock.json").read_text())["packages"]
    for name, meta in packages.items():
        if not name or meta.get("dev") or not Path(name).is_dir():
            continue
        for item in Path(name).iterdir():
            if item.is_file() and item.name.upper().startswith(
                ("LICENSE", "NOTICE", "OFL", "COPYING")
            ):
                category = licenses / name.removeprefix("node_modules/").replace(
                    "/", "_"
                )
                category.mkdir(exist_ok=True, parents=True)
                shutil.copyfile(item, category / item.name)
    for d in ["server", "dist", "migrations"]:
        shutil.copytree(
            d, target / d, ignore=shutil.ignore_patterns("__pycache__", "*.pyc")
        )
    for file in [
        "windows/NEXUS.cmd",
        "windows/READ ME FIRST.txt",
        "REPORT.md",
        "SECURITY.md",
        "ARCHITECTURE.md",
        "windows/requirements.lock",
        "windows/NOTICES.txt",
    ]:
        src = Path(file)
        shutil.copyfile(src, target / src.name)
    output = target.parent / "Nexus-Windows.zip"
    with ZipFile(output, "w", compression=ZIP_DEFLATED, compresslevel=6) as archive:
        for f in sorted(target.rglob("*")):
            if f.is_file():
                archive.write(f, f.relative_to(target.parent))
    print(output, output.stat().st_size, digest(output))


if __name__ == "__main__":
    build(Path(sys.argv[1]))
