"""Verify release identities and artifacts; never build or upload the corpus."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

TAG = re.compile(r"v(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)")
COMMIT = re.compile(r"[0-9a-f]{40}")
DIGEST = re.compile(r"[0-9a-f]{64}")


def release_identity(tag: str, commit: str) -> None:
    if not TAG.fullmatch(tag) or not COMMIT.fullmatch(commit):
        raise ValueError("Expected a stable vX.Y.Z tag and full commit SHA")


def approved_sha256(record: str, tag: str, commit: str) -> str:
    release_identity(tag, commit)
    approval = json.loads(record)
    if not isinstance(approval, dict) or set(approval) != {"tag", "commit", "sha256"}:
        raise ValueError("CORPUS_RELEASE_APPROVAL must contain tag, commit and sha256")
    if (approval["tag"], approval["commit"]) != (tag, commit):
        raise ValueError("Corpus approval does not match the dispatched tag and commit")
    digest = approval["sha256"]
    if not isinstance(digest, str) or not DIGEST.fullmatch(digest.lower()):
        raise ValueError("Corpus approval must contain a SHA-256 digest")
    return digest.lower()


def asset_names(tag: str) -> tuple[str, str]:
    archive = f"paper-notes-corpus-{tag}.tar.gz"
    return archive, f"{archive}.sha256"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def verify_pair(directory: Path, tag: str, digest: str) -> None:
    archive, sidecar = asset_names(tag)
    with (directory / sidecar).open("rb") as stream:
        line = stream.read(513)
    # Match the packer's named sidecar; don't accept an unnamed hash or another file.
    pattern = rb"([0-9a-fA-F]{64})  " + re.escape(archive.encode("ascii")) + rb"\r?\n?"
    match = re.fullmatch(pattern, line)
    if not match or match[1].decode("ascii").lower() != digest:
        raise ValueError("Corpus sidecar does not name the exact archive and approved digest")
    if sha256(directory / archive) != digest:
        raise ValueError("Corpus bytes do not match the approved digest")


def release_proof(release: dict, tag: str, repo: str, *, public: bool = False) -> dict:
    if (release.get("tag_name") != tag or release.get("prerelease") is not False
            or type(release.get("draft")) is not bool or (public and release["draft"])):
        raise ValueError("Expected the exact stable release and required publication state")
    names = asset_names(tag)
    assets = release.get("assets") or []
    if sorted(asset["name"] for asset in assets) != sorted(names):
        raise ValueError("Release must have exactly the named corpus archive and sidecar, no other assets")
    by_name = {asset["name"]: asset for asset in assets}
    ids = [release["id"]]
    for name in names:
        asset = by_name[name]
        expected_url = f"https://github.com/{repo}/releases/download/{tag}/{name}"
        if (asset.get("state") != "uploaded"
                or (not release["draft"] and asset.get("browser_download_url") != expected_url)
                or type(asset.get("size")) is not int or asset["size"] <= 0):
            raise ValueError(f"Invalid or incomplete asset: {name}")
        ids.append(asset["id"])
    if any(type(value) is not int or value <= 0 for value in ids) or ids[1] == ids[2]:
        raise ValueError("Invalid release/asset identity")
    return {"release": ids[0], "archive": ids[1], "sidecar": ids[2]}


def github(endpoint: str, *args: str, dest: Path | None = None):
    command = ["gh", "api", endpoint, *args]
    if dest is not None:
        with dest.open("xb") as stream:
            subprocess.run(command, stdout=stream, check=True, timeout=600)
        return None
    return json.loads(subprocess.check_output(command, timeout=90))


def anonymous_json(endpoint: str):
    with anonymous(f"https://api.github.com/{endpoint}") as stream:
        return json.load(stream)


def verify_remote_tag(repo: str, tag: str, commit: str, *, public: bool = False) -> None:
    fetch = anonymous_json if public else github
    ref = fetch(f"repos/{repo}/git/ref/tags/{tag}")
    obj = ref["object"]
    for _ in range(10):
        if obj["type"] != "tag":
            break
        obj = fetch(f"repos/{repo}/git/tags/{obj['sha']}")["object"]
    if ref["ref"] != f"refs/tags/{tag}" or (obj["type"], obj["sha"]) != ("commit", commit):
        raise ValueError("Remote tag no longer points to the dispatched commit")


def find_release(repo: str, tag: str) -> dict:
    # Listing with authentication includes drafts, unlike the by-tag endpoint.
    pages = github(f"repos/{repo}/releases?per_page=100", "--paginate", "--slurp")
    matches = [release for page in pages for release in page if release["tag_name"] == tag]
    if len(matches) != 1:
        raise ValueError("Expected exactly one pre-staged release for the tag")
    return matches[0]


def anonymous(url: str):
    request = urllib.request.Request(url, headers={"User-Agent": "papernotes-release-verification"})
    return urllib.request.urlopen(request, timeout=90)


def download_pair(directory: Path, repo: str, tag: str, proof: dict, *, public: bool) -> None:
    directory.mkdir()  # Must be new; never read downloads from the checkout or another attempt.
    for key, name in zip(("archive", "sidecar"), asset_names(tag), strict=True):
        dest = directory / name
        if public:
            with anonymous(f"https://github.com/{repo}/releases/download/{tag}/{name}") as src:
                with dest.open("xb") as stream:
                    shutil.copyfileobj(src, stream)
        else:
            github(f"repos/{repo}/releases/assets/{proof[key]}",
                   "-H", "Accept: application/octet-stream", dest=dest)


def check_proof(release: dict, repo: str, tag: str, proof: dict, *, public: bool = False) -> None:
    if release_proof(release, tag, repo, public=public) != proof:
        raise ValueError("The staged release or its asset IDs changed since verification")


def publish_verified(repo: str, tag: str, commit: str, proof: dict) -> None:
    verify_remote_tag(repo, tag, commit)
    release = find_release(repo, tag)
    check_proof(release, repo, tag, proof)
    if release["draft"]:
        # Fail before exposing the draft if this repository is not already public.
        if anonymous_json(f"repos/{repo}").get("private") is not False:
            raise ValueError("The repository must already be public")
        # Do not create a release, replace files, update the tag, or modify a published release.
        changed = github(f"repos/{repo}/releases/{proof['release']}",
                         "--method", "PATCH", "-F", "draft=false")
        check_proof(changed, repo, tag, proof, public=True)


def dist_files(directory: Path, tag: str) -> tuple[Path, Path]:
    stem = f"papernotes_mcp-{tag[1:]}"
    wheel = directory / f"{stem}-py3-none-any.whl"
    sdist = directory / f"{stem}.tar.gz"
    if set(directory.iterdir()) != {wheel, sdist} or not all(p.is_file() for p in (wheel, sdist)):
        raise ValueError("Expected only the exact code wheel and sdist for the tag")
    with zipfile.ZipFile(wheel) as bundle:
        check_code_members(bundle.namelist())
    with tarfile.open(sdist, "r:gz") as bundle:
        check_code_members(member.name for member in bundle)
    return wheel, sdist


def check_code_members(names) -> None:
    for name in names:
        parts = PurePosixPath(name).parts
        if (any(parts[i:i+2] == ("paper_notes_mcp", "data") for i in range(len(parts)))
                or any(part.startswith("paper-notes-corpus-") for part in parts)):
            raise ValueError(f"Corpus content in code distribution: {name}")


def missing_distributions(files: tuple[Path, Path], existing: list[dict]) -> list[Path]:
    remaining = {path.name: path for path in files}
    for entry in existing:
        path = remaining.pop(entry["filename"], None)
        if path is None or sha256(path) != entry["digests"]["sha256"]:
            raise ValueError("PyPI already has a different file for this version; do not overwrite it")
    return list(remaining.values())


def pypi_files(tag: str) -> list[dict]:
    try:
        with anonymous(f"https://pypi.org/pypi/papernotes-mcp/{tag[1:]}/json") as stream:
            return json.load(stream)["urls"]
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return []
        raise


def output(name: str, value: str) -> None:
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as stream:
        stream.write(f"{name}={value}\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("identity", "dist", "stage", "publish", "public", "pypi"))
    parser.add_argument("--directory", type=Path)
    parser.add_argument("--pending", type=Path, help="New directory for only the missing PyPI files")
    args = parser.parse_args()
    tag = os.environ["GITHUB_REF_NAME"]
    commit = os.environ["GITHUB_SHA"]
    release_identity(tag, commit)
    if os.environ["GITHUB_REF"] != f"refs/tags/{tag}":
        raise ValueError("Manually dispatch the workflow on the release tag, not on a branch")
    if args.mode == "identity":
        output("version", tag[1:])
    elif args.mode == "dist":
        dist_files(args.directory, tag)
    elif args.mode == "pypi":
        missing = missing_distributions(dist_files(args.directory, tag), pypi_files(tag))
        if args.pending is None:
            parser.error("pypi requires --pending")
        args.pending.mkdir()
        for path in missing:
            shutil.copyfile(path, args.pending / path.name)
        output("upload", "true" if missing else "false")
    else:
        repo = os.environ["GITHUB_REPOSITORY"]
        if args.mode == "stage":
            digest = approved_sha256(os.environ["CORPUS_RELEASE_APPROVAL"], tag, commit)
            verify_remote_tag(repo, tag, commit)
            proof = release_proof(find_release(repo, tag), tag, repo)
        else:
            approved = json.loads(os.environ["VERIFIED_CORPUS"])
            if (approved["tag"], approved["commit"]) != (tag, commit):
                raise ValueError("Verified corpus does not belong to this tag and commit")
            digest, proof = approved["sha256"], approved["proof"]
        if args.mode == "publish":
            # Recheck the approved bytes before flipping the draft bit.
            release = find_release(repo, tag)
            check_proof(release, repo, tag, proof)
            download_pair(args.directory, repo, tag, proof, public=False)
            verify_pair(args.directory, tag, digest)
            publish_verified(repo, tag, commit, proof)
        elif args.mode == "stage":
            download_pair(args.directory, repo, tag, proof, public=False)
            verify_pair(args.directory, tag, digest)
            output("sha256", digest)
            output("record", json.dumps({"tag": tag, "commit": commit, "sha256": digest, "proof": proof}))
        else:
            verify_remote_tag(repo, tag, commit, public=True)
            check_proof(anonymous_json(f"repos/{repo}/releases/tags/{tag}"), repo, tag, proof, public=True)
            download_pair(args.directory, repo, tag, proof, public=True)
            verify_pair(args.directory, tag, digest)


if __name__ == "__main__":
    main()
