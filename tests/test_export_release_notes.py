from __future__ import annotations

import hashlib
import json

import pytest

from paper_notes_mcp.services.source_url import url_from_filepath
from scripts.export_release_notes import MANIFEST, export_release_notes, load_snapshot

NOTE_PATH = "CVPR2025/llm_agent/anchor_gui_agent.md"
EN = b"""---
description: hiddenfrontmattertoken
---
# Synthetic Paper

Preamble hiddenpreambletoken.
**arXiv**: [2501.12345](https://arxiv.org/abs/2501.12345)
**Keywords**: hiddenkeywordtoken

## TL;DR
Released summary token.

## Background & Motivation
Released background token.

<!-- RELATED:START -->
## Related Papers
hiddengeneratedtoken
<!-- RELATED:END -->

## Method
hiddenmethodtoken

~~~markdown
## TL;DR
hiddenpseudosectiontoken
~~~
"""
ZH = "# 合成论文\n\n## 一句话总结\n公开一句话总结。\n\n## 研究背景与动机\n公开研究背景。\n\n## 方法详解\nfullbodytoken\n".encode()


def write_review(path, entries):
    path.write_text(json.dumps({
        "schema_version": 1,
        "deployments": {"zh": "fixture-zh-v1", "en": "fixture-en-v1"},
        "notes": entries,
    }), encoding="utf-8")


def stage_note(root, lang, body, *, path=NOTE_PATH, identity="paper-001", **approval):
    note = root / path
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_bytes(body)
    return {
        "language": lang,
        "conference": path.split("/")[0],
        "note_id": identity,
        "path": path,
        "source_url": url_from_filepath(path, lang=lang),
        "sha256": hashlib.sha256(body).hexdigest(),
        **approval,
    }


@pytest.fixture
def setup_export(tmp_path):
    zh, en, review, snapshot = (tmp_path / name for name in ("zh", "en", "review.json", "snapshot"))
    return zh, en, review, snapshot


def test_selects_reviewed_language_and_scope(setup_export):
    zh, en, review, snapshot = setup_export
    raw = ZH.replace(b"\n", b"\r\n")
    zh_entry = stage_note(zh, "zh", raw, distribution="full")
    en_entry = stage_note(en, "en", EN, arxiv_id="2502.67890")
    other = "ICLR2026/llm_agent/anchor_gui_agent.md"
    single_language = stage_note(zh, "zh", ZH, path=other)
    unlisted = "CVPR2025/llm_agent/unlisted.md"
    stage_note(en, "en", EN, path=unlisted)
    write_review(review, [zh_entry, en_entry, single_language])

    manifest = export_release_notes(*setup_export)
    assert manifest["deployments"] == {"zh": "fixture-zh-v1", "en": "fixture-en-v1"}
    assert not manifest["skipped"]
    assert (snapshot / "notes_zh" / NOTE_PATH).read_bytes() == raw
    en_excerpt = (snapshot / "notes_en" / NOTE_PATH).read_text()
    assert en_excerpt == (
        "# Synthetic Paper\n\n**arXiv**: [2502.67890](https://arxiv.org/abs/2502.67890)\n\n"
        "## TL;DR\n\nReleased summary token.\n\n"
        "## Background & Motivation\n\nReleased background token.\n"
    )
    assert not (snapshot / "notes_en" / unlisted).exists()
    assert not (snapshot / "notes_en" / other).exists()
    assert (snapshot / "notes_zh" / other).exists()
    for lang, notes in load_snapshot(snapshot).items():
        for path, entry in notes.items():
            data = (snapshot / f"notes_{lang}" / path).read_bytes()
            assert hashlib.sha256(data).hexdigest() == entry["export_sha256"]
    assert json.loads((snapshot / MANIFEST).read_text()) == manifest
    with pytest.raises(ValueError, match="fresh"):
        export_release_notes(*setup_export)


def test_legacy_background_and_comments_stay_within_excerpt_scope(setup_export):
    zh, en, review, snapshot = setup_export
    body = b"\n" + EN.replace(b"# Synthetic Paper", b"<!-- Generated note -->\n\n# Synthetic Paper")
    body = body.replace(b"Released background token.", b"### Background\n\nReleased background token.")
    body += b"\n## Method\n\n<!-- Editorial comment -->\nMore hidden body.\n"
    write_review(review, [stage_note(en, "en", body), stage_note(zh, "zh", ZH)])
    report = export_release_notes(*setup_export)
    assert not report["skipped"]
    assert (snapshot / "notes_en" / NOTE_PATH).read_bytes() == (
        b"# Synthetic Paper\n\n## TL;DR\n\nReleased summary token.\n\n"
        b"## Background & Motivation\n\n### Background\n\nReleased background token.\n"
    )
    assert NOTE_PATH in load_snapshot(snapshot)["en"]


@pytest.mark.parametrize("change", [
    lambda body: body.replace(b"## TL;DR", b"### TL;DR", 1),
    lambda body: body.replace(b"## TL;DR", b"- item\n  ## TL;DR", 1),
    lambda body: body.replace(b"## TL;DR", b"## TL;DR\nAn extra summary.\n\n## Summary", 1),
    lambda body: body.replace(b"## Method", b"## TL;DR\nFirst.\n\n## Method"),
    lambda body: body.replace(b"Released background token.", b"### Method\nHidden body."),
    lambda body: body.replace(b"Released background token.", b"### Topic\n**Keywords**: hidden"),
    lambda body: body.replace(b"Released background token.", b"### Topic"),
    lambda body: body.replace(b"Released summary token.", b" "),
    lambda body: body.replace(b"\n~~~\n", b"\n~~\n"),
    lambda body: body.replace(b"\n~~~\n", b"\n```\n"),
    lambda body: body.replace(b"Released summary token.", b"```\nSample.\n```"),
    lambda body: body.replace(b"## TL;DR", b"<!--\n## TL;DR", 1),
    lambda body: body.replace(b"## Method", b"# Unexpected title"),
    lambda body: body.replace(b"Released background token.", b"**Keywords**: hidden"),
    lambda body: body.replace(b"<!-- RELATED:END -->", b""),
    lambda body: body.replace(b"## TL;DR", b"## TL;DR with extra words", 1),
])
def test_ambiguous_excerpt_is_skipped_not_upgraded(setup_export, change):
    zh, en, review, snapshot = setup_export
    write_review(review, [stage_note(zh, "zh", ZH), stage_note(en, "en", change(EN))])
    report = export_release_notes(*setup_export)
    assert [entry["language"] for entry in report["skipped"]] == ["en"]
    assert report["skipped"][0]["reason"]
    assert load_snapshot(snapshot)["en"] == {}
    assert not (snapshot / "notes_en" / NOTE_PATH).exists()


@pytest.mark.parametrize("bad", [
    "digest", "path", "url", "mode", "identity", "conflicting-arxiv", "duplicate-path", "link", "parent-link", "hardlink",
])
def test_bad_review_or_filesystem_links_fail_without_snapshot(setup_export, bad):
    zh, en, review, snapshot = setup_export
    zh_entry = stage_note(zh, "zh", ZH)
    en_entry = stage_note(en, "en", EN)
    entries = [zh_entry, en_entry]
    path = en / NOTE_PATH
    if bad == "digest":
        path.write_bytes(EN + b"drift")
    elif bad == "path":
        en_entry["path"] = "CVPR2025/../anchor_gui_agent.md"
    elif bad == "url":
        en_entry["source_url"] = zh_entry["source_url"]
    elif bad == "mode":
        en_entry["distribution"] = "yes"
    elif bad == "identity":
        entries.append(stage_note(en, "en", EN, path="CVPR2025/llm_agent/other.md"))
    elif bad == "conflicting-arxiv":
        zh_entry["arxiv_id"] = en_entry["arxiv_id"] = "2501.12345"
        en_entry["note_id"] = "different-paper"
    elif bad == "duplicate-path":
        entries.append({**en_entry, "note_id": "another-name"})
    elif bad in {"link", "parent-link"}:
        path = path.parent if bad == "parent-link" else path
        target = path.with_name("real")
        path.rename(target)
        path.symlink_to(target, target_is_directory=target.is_dir())
    else:
        path.with_name("hardlink.md").hardlink_to(path)
    write_review(review, entries)
    with pytest.raises(ValueError):
        export_release_notes(*setup_export)
    assert not snapshot.exists()


def test_duplicate_json_field_is_rejected(setup_export):
    zh, en, review, snapshot = setup_export
    write_review(review, [stage_note(zh, "zh", ZH), stage_note(en, "en", EN)])
    review.write_text(review.read_text().replace('"schema_version": 1', '"schema_version": 1, "schema_version": 1'))
    with pytest.raises(ValueError, match="Duplicate JSON key"):
        export_release_notes(*setup_export)
    assert not snapshot.exists()
