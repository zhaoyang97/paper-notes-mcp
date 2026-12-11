"""Fixture-only tests of the release gate; no GitHub or PyPI calls."""

from __future__ import annotations

import io
import json
import tarfile
import zipfile

import pytest

from scripts import verify_release as gate

TAG = "v0.0.2"
COMMIT = "a" * 40
REPO = "example/repo"


@pytest.fixture
def pair(tmp_path):
    archive, sidecar = (tmp_path / name for name in gate.asset_names(TAG))
    archive.write_bytes(b"reviewed fixture bytes")
    digest = gate.sha256(archive)
    sidecar.write_text(f"{digest}  {archive.name}\n", encoding="ascii")
    return archive, sidecar, digest


def release(draft):
    path = f"https://github.com/{REPO}/releases/download"
    return {"id": 1, "tag_name": TAG, "draft": draft, "prerelease": False,
            "assets": [{"id": index, "name": name, "state": "uploaded", "size": 1,
                        "browser_download_url": f"{path}/{'untagged-fixture' if draft else TAG}/{name}"}
                       for index, name in enumerate(gate.asset_names(TAG), start=2)]}


def test_approval_is_independent_and_bound_to_tag_and_commit(pair):
    _, _, digest = pair
    approval = {"tag": TAG, "commit": COMMIT, "sha256": digest}
    assert gate.approved_sha256(json.dumps(approval), TAG, COMMIT) == digest
    for changes in ({"tag": "v9.9.9"}, {"commit": "b" * 40}, {"sha256": "foo"}):
        with pytest.raises(ValueError):
            gate.approved_sha256(json.dumps(approval | changes), TAG, COMMIT)
    with pytest.raises(ValueError):
        gate.approved_sha256("", TAG, COMMIT)
    with pytest.raises(ValueError):
        gate.approved_sha256(json.dumps(approval), "main", COMMIT)
    with pytest.raises(ValueError):
        gate.approved_sha256(json.dumps(approval), TAG, COMMIT[:7])


def test_pair_rejects_self_consistent_but_unapproved_bytes(pair):
    archive, sidecar, digest = pair
    gate.verify_pair(archive.parent, TAG, digest)
    archive.write_bytes(b"unapproved bytes")
    with pytest.raises(ValueError, match="bytes"):
        gate.verify_pair(archive.parent, TAG, digest)
    sidecar.write_text(f"{gate.sha256(archive)}  {archive.name}\n", encoding="ascii")
    with pytest.raises(ValueError, match="sidecar"):
        gate.verify_pair(archive.parent, TAG, digest)


@pytest.mark.parametrize("name", ["another.tar.gz", "", "paper-notes-corpus-v0.0.2.tar.gz\nextra"])
def test_sidecar_must_name_the_exact_asset(pair, name):
    archive, sidecar, digest = pair
    sidecar.write_text(f"{digest}  {name}\n", encoding="ascii")
    with pytest.raises(ValueError, match="sidecar"):
        gate.verify_pair(archive.parent, TAG, digest)


def test_release_must_have_exact_pair_and_public_urls():
    draft, public = release(True), release(False)
    proof = gate.release_proof(draft, TAG, REPO)
    gate.check_proof(public, REPO, TAG, proof, public=True)
    with pytest.raises(ValueError, match="publication state"):
        gate.check_proof(draft, REPO, TAG, proof, public=True)
    public["assets"][0]["browser_download_url"] = "https://example.test/unexpected"
    with pytest.raises(ValueError, match="asset"):
        gate.check_proof(public, REPO, TAG, proof, public=True)
    for assets in (draft["assets"][:1], draft["assets"] * 2, draft["assets"] + [{"name": "code.whl"}]):
        with pytest.raises(ValueError, match="exactly"):
            gate.release_proof(draft | {"assets": assets}, TAG, REPO)


def test_public_download_uses_only_exact_anonymous_asset_urls(pair, tmp_path, monkeypatch):
    archive, sidecar, digest = pair
    assets = release(False)["assets"]
    expected = {entry["browser_download_url"]: path for entry, path in zip(assets, (archive, sidecar), strict=True)}
    seen = []

    def fetch(url):
        seen.append(url)
        return expected[url].open("rb")

    monkeypatch.setattr(gate, "anonymous", fetch)
    verified = tmp_path / "public"
    gate.download_pair(verified, REPO, TAG, {"archive": 2, "sidecar": 3}, public=True)
    gate.verify_pair(verified, TAG, digest)
    assert seen == list(expected)


def test_publish_only_transitions_verified_draft_and_accepts_identical_retry(monkeypatch):
    current = release(True)
    proof = gate.release_proof(current, TAG, REPO)
    api_calls = []

    def api(endpoint, *args):
        nonlocal current
        api_calls.append((endpoint, args))
        current = release(False)
        return current

    monkeypatch.setattr(gate, "github", api)
    monkeypatch.setattr(gate, "verify_remote_tag", lambda *args: None)
    monkeypatch.setattr(gate, "find_release", lambda *args: current)
    monkeypatch.setattr(gate, "anonymous", lambda url: io.BytesIO(b'{"private": true}'))
    with pytest.raises(ValueError, match="already be public"):
        gate.publish_verified(REPO, TAG, COMMIT, proof)
    assert not api_calls
    monkeypatch.setattr(gate, "anonymous", lambda url: io.BytesIO(b'{"private": false}'))
    gate.publish_verified(REPO, TAG, COMMIT, proof)
    gate.publish_verified(REPO, TAG, COMMIT, proof)
    assert api_calls == [(f"repos/{REPO}/releases/1", ("--method", "PATCH", "-F", "draft=false"))]
    current["assets"][0]["id"] = 42
    with pytest.raises(ValueError, match="IDs changed"):
        gate.publish_verified(REPO, TAG, COMMIT, proof)
    assert len(api_calls) == 1


def test_remote_tag_handles_annotations_and_rejects_retargeting(monkeypatch):
    monkeypatch.setattr(gate, "github", lambda endpoint: {
        f"repos/{REPO}/git/ref/tags/{TAG}": {"ref": f"refs/tags/{TAG}",
                                            "object": {"type": "tag", "sha": "b" * 40}},
        f"repos/{REPO}/git/tags/{'b' * 40}": {"object": {"type": "commit", "sha": COMMIT}},
    }[endpoint])
    gate.verify_remote_tag(REPO, TAG, COMMIT)
    with pytest.raises(ValueError, match="no longer points"):
        gate.verify_remote_tag(REPO, TAG, "c" * 40)


def test_only_code_distributions_and_exact_pypi_retries(tmp_path):
    wheel = tmp_path / "papernotes_mcp-0.0.2-py3-none-any.whl"
    sdist = tmp_path / "papernotes_mcp-0.0.2.tar.gz"
    with zipfile.ZipFile(wheel, "w") as bundle:
        bundle.writestr("paper_notes_mcp/__init__.py", "")
    with tarfile.open(sdist, "w:gz") as bundle:
        bundle.addfile(tarfile.TarInfo("papernotes_mcp-0.0.2/src/paper_notes_mcp/__init__.py"), io.BytesIO())
    files = gate.dist_files(tmp_path, TAG)
    existing = {"filename": wheel.name, "digests": {"sha256": gate.sha256(wheel)}}
    assert gate.missing_distributions(files, [existing]) == [sdist]
    with pytest.raises(ValueError, match="different file"):
        gate.missing_distributions(files, [existing | {"digests": {"sha256": "b" * 64}}])
    with zipfile.ZipFile(wheel, "a") as bundle:
        bundle.writestr("paper_notes_mcp/data/private.md", "fixture")
    with pytest.raises(ValueError, match="Corpus content"):
        gate.dist_files(tmp_path, TAG)
    (tmp_path / gate.asset_names(TAG)[0]).touch()
    with pytest.raises(ValueError, match="exact code wheel and sdist"):
        gate.dist_files(tmp_path, TAG)
