# Maintainer release runbook

The Python distribution (`papernotes-mcp`, MIT) ships code only. The optional GitHub Release corpus is distributed separately under CC BY-NC-SA 4.0, subject to the rights of its sources. This is a local stdio server; no public HTTP service is required.

## Approve the material before publishing

- Use snapshots corresponding to successful deployments of the Chinese and English websites, not a mutable checkout. Record each deployed revision and confirm the canonical URLs. Being able to read a note online is not permission to redistribute it offline.
- Approve each note edition separately. Listed entries default to title, summary and background; explicitly approved `full` entries retain the complete note. An unlisted edition is not included. Separately approve any catalog and topic snapshots, including their excerpts and summaries, before supplying them.
- Review the exported Markdown and the final archive, including index metadata and terms. Both language mirrors and their indexes are built from the same exported content. Build manifests detect drift; they do not grant permission to distribute the data.

## Build and stage the release corpus

Prepare a local review JSON with `schema_version: 1`, `deployments` mapping `zh` and `en` to their approved deployment revisions, and a `notes` array. Each entry specifies `language`, `conference`, `note_id`, the relative Markdown `path`, canonical `source_url`, and the `sha256` of the deployed Markdown bytes. Omit `distribution` for title, summary and background; use `"distribution": "full"` only for an explicitly approved full edition. A corresponding entry must be present for each language you intend to distribute. Keep the review file out of Git.

Set `TAG=vX.Y.Z`, use two new output directories, and review the exported Markdown and reported skips before building:

```bash
export TAG=vX.Y.Z

python scripts/export_release_notes.py \
  --deployed-zh /path/to/deployed/zh-docs --deployed-en /path/to/deployed/en-docs \
  --review /path/to/review.json --output /path/to/new/distribution-snapshot
python scripts/build_index.py --release --release-snapshot /path/to/new/distribution-snapshot \
  --source-version reviewed-snapshot-id --out /path/to/new/release-corpus
python scripts/pack_corpus.py --corpus-dir /path/to/new/release-corpus \
  --out-dir /path/to/corpus-artifacts --tag "$TAG"
```

Pass `--catalog-dir` or `--topics-dir` only for separately approved inputs. Keep the corpus out of Git and out of the Python distribution directories. Stage the exact `paper-notes-corpus-<tag>.tar.gz` and `.sha256` sidecar in the draft GitHub Release for the exact release tag. The approval digest must come from the independently reviewed artifact, not from an unchecked sidecar downloaded from that draft.

## When to refresh the corpus

Do not rebuild the corpus for every PR. Docs, client configuration, and query-only changes normally reuse the existing search index. Re-export and rebuild when approved content changes or an index format, indexing tokenizer, or build-time metadata change affects existing data. The current release workflow still requires an approved corpus asset for the exact release tag before publishing to PyPI; use a separate code-only workflow if you want to decouple package releases.

## Publish code and corpus

1. Confirm the runtime version, `server.json` versions and changelog match the new tag. Run CI for the exact revision.
2. Restrict deployments to supported version tags in the GitHub `corpus-release` and `pypi` environments. For a solo-maintained repository, public contributors can submit PRs but do not get write or release access. Environment reviewers are a separate deployment gate: where supported, the sole maintainer can be the reviewer and must leave **Prevent self-review** off to approve their own dispatch. This is a manual checkpoint, not independent review. Protect `main` against force pushes and deletion and require CI where appropriate; do not require a second review unless another maintainer can provide one. Set `CORPUS_RELEASE_APPROVAL` only on the `corpus-release` environment, not at repository or organization scope, using the approved tag, full commit SHA and SHA-256 digest:

   ```json
   {"tag":"vX.Y.Z","commit":"<full commit SHA>","sha256":"<64 hexadecimal characters>"}
   ```

3. Set up a PyPI Pending Trusted Publisher for `papernotes-mcp` with the GitHub owner/repository, workflow filename `release.yml`, and environment `pypi` (use a regular Trusted Publisher if the project already exists). Do not use a long-lived PyPI token.
4. Manually dispatch the **Release** workflow on the matching `v` tag. The workflow validates the approved corpus, makes the corpus-bearing GitHub release available anonymously, then permits the environment-gated PyPI job. If PyPI fails after GitHub succeeds, fix the publisher configuration and retry with the **same approved** assets and revision. If PyPI accepted an incorrect artifact, prepare a new version instead of replacing that version.
5. From a clean account/environment with no GitHub credentials or existing cache, run `uvx papernotes-mcp --download-data`, `uvx papernotes-mcp --check-data`, and configure a real MCP client to search and open a known note. Smoke-test on Linux/macOS and Windows. Submit `server.json` to the MCP Registry and announce only after these checks pass.

## Appendix: One-time pre-public checklist

Before changing a private repository to public visibility, review the entire reachable Git history, existing releases and attachments for credentials, private material and third-party rights. In particular, do not assume an earlier private archive (such as `v0.0.1`) is approved merely because it has a checksum; remove or isolate unapproved assets **before** making the repository public, and do not move the old tag or reuse its archive.
