---
layout: ../../../layouts/DocsLayout.astro
---

# Build a bundle from an S3 bucket

<!-- tutorial: run -->

<!-- setup
export AWS_ACCESS_KEY_ID=tutorial-key AWS_SECRET_ACCESS_KEY=tutorial-secret AWS_DEFAULT_REGION=us-east-1
moto_server -p 5055 > /dev/null 2>&1 &
echo $! > "$OUT/moto.pid"
for _ in $(seq 1 100); do curl -s -o /dev/null http://127.0.0.1:5055/ && break; sleep 0.2; done
python - <<'EOF'
import os, boto3
s3 = boto3.client("s3", endpoint_url="http://127.0.0.1:5055")
s3.create_bucket(Bucket="acme-docs")
s3.put_bucket_versioning(Bucket="acme-docs", VersioningConfiguration={"Status": "Enabled"})
pdf = open(os.environ["REPO"] + "/tests/fixtures/pdf/outline.pdf", "rb").read()
for key, body in {
    "handbook/install.md": b"# Install\n\n## Linux\n\nRun install.sh.\n\n## Windows\n\nRun the installer.\n",
    "handbook/faq.html": b"<html><body><h1>FAQ</h1><h2>Billing</h2><p>Invoices are sent monthly.</p></body></html>",
    "handbook/admin-guide.pdf": pdf,
    "marketing/launch.md": b"# Launch\n\n## Plan\n\nNot part of the handbook.\n",
}.items():
    s3.put_object(Bucket="acme-docs", Key=key, Body=body)
EOF
-->

<!-- teardown
kill "$(cat "$OUT/moto.pid")"
-->

Documentation often lives in a bucket: exported wikis, PDFs dropped by
other teams, generated reference pages. `knowledge` reads a bucket prefix
like a folder, cites the exact object version each concept came from, and on
update downloads only the objects that changed.

## Before you start

- Install the S3 extra: `pip install 'knowledge[s3]'`. Use `[gcs]` for
  `gs://` or `[azure]` for `az://`; the steps are the same.
- Credentials come from the usual AWS chain: environment variables
  (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`), `~/.aws` profiles
  (`AWS_PROFILE`), or an instance or workload role. You only need read
  access (`s3:ListBucket`, `s3:GetObject`, and `s3:ListBucketVersions` to
  cite versions).

The bucket here is `acme-docs`, with a handbook under `handbook/` and other
files elsewhere:

```text
s3://acme-docs/handbook/install.md
s3://acme-docs/handbook/faq.html
s3://acme-docs/handbook/admin-guide.pdf
s3://acme-docs/marketing/launch.md
```

The commands below run against a local S3-compatible server at
`http://127.0.0.1:5055`, so they pass `--storage-option
endpoint_url=...`. On AWS itself, leave that option out. For MinIO,
SeaweedFS, Cloudflare R2, or another S3-compatible service, set
`endpoint_url` to its address.

## 1. Build from the prefix

```console
$ knowledge build s3://acme-docs/handbook/ handbook/ --offline \
    --storage-option endpoint_url=http://127.0.0.1:5055 --now 2026-12-08T09:00:00Z
added       admin-guide/install
added       admin-guide/use
added       admin-guide/use/options
added       faq/billing
added       install/linux
added       install/windows
6 added, 0 regenerated, 0 retired, 0 conflict, 0 unchanged; 13 file(s) written
```

Only objects under `handbook/` were read; `marketing/launch.md` was not.
Markdown, HTML, and PDF objects are all read; other objects are ignored.

## 2. See which version a concept came from

```console
$ grep -o 'resource: s3://[^?]*?versionId=' handbook/install/linux.md
resource: s3://acme-docs/handbook/install.md?versionId=
```

The bucket keeps object versions, so each concept cites the exact version
it was built from, followed by its version id. Anyone can fetch that
version later to check the concept against it, even after the object
changed. Without versioning, the plain object URL is cited.

## 3. Detect a change

Someone uploads a new `install.md` that changes the Windows instructions:

<!-- run
python - <<'EOF'
import boto3
boto3.client("s3", endpoint_url="http://127.0.0.1:5055").put_object(
    Bucket="acme-docs", Key="handbook/install.md",
    Body=b"# Install\n\n## Linux\n\nRun install.sh.\n\n## Windows\n\nRun setup.exe as an administrator.\n",
)
EOF
-->

```console
$ knowledge update s3://acme-docs/handbook/ handbook/ --offline --check \
    --storage-option endpoint_url=http://127.0.0.1:5055
regenerated install/windows
1 pending change(s)
$ echo $?
1
```

`--check` writes nothing and exits 1 when the bundle is behind the bucket,
which makes it a good scheduled job.

## 4. Update

```console
$ knowledge update s3://acme-docs/handbook/ handbook/ --offline \
    --storage-option endpoint_url=http://127.0.0.1:5055 --now 2026-12-09T09:00:00Z \
    --report report.json
regenerated install/windows
0 added, 1 regenerated, 0 retired, 0 conflict, 5 unchanged; 4 file(s) written
$ jq -c .summary.documents report.json
{"read":1,"skipped":0,"unchanged":2}
```

Only `install.md` was downloaded and read: the listing's ETags showed the
other two objects had not changed. Within `install.md`, only the Windows
concept was regenerated.

```console
$ knowledge lint handbook/
12 files checked: 0 errors, 0 warnings, 0 info. The bundle is conformant.
```

## Next

- [Sources](/knowledge/docs/sources/#buckets): globs, limits, and other
  stores.
- [Security](/knowledge/docs/security/#credentials): keeping credentials
  out of command lines.
