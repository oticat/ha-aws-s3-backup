# AWS S3 Backup for Home Assistant

A custom integration that adds **"Use default AWS credentials"** to Home
Assistant's `aws_s3` integration: instead of storing an access key pair in the
config entry, Boto3 resolves credentials the usual way — environment variables,
a shared credentials file, an EC2 instance profile (IMDS) or a container/task
role. Backups then never touch a long-lived key, and access is granted and
revoked purely through the IAM role attached to the instance.

Everything else is the stock [AWS S3 integration](https://www.home-assistant.io/integrations/aws_s3):
backup agent, multipart upload, pagination, prefix support, download/restore,
the backups-size sensor and diagnostics.

## Why this exists

This was [home-assistant/core#197503](https://github.com/home-assistant/core/pull/197503)
(and before it #179215), with docs in
[home-assistant.io#51782](https://github.com/home-assistant/home-assistant.io/pull/51782).
Home Assistant reviewed and rejected it — not on code quality, but on scope:

> we discussed this and decided we don't want to add this to core. This adds
> code that is specific to running Home Assistant on a specific hyperscaler /
> supporting different options for container/OS installs.

So it lives here instead, as a patched copy of the core integration.

## How it is kept up to date

**`custom_components/aws_s3/` is generated. Do not edit it by hand.** It is
`homeassistant/components/aws_s3` from `home-assistant/core` with
`patches/*.patch` applied, plus the packaging a custom integration needs
(`version` in the manifest, resolved translations, brand assets). The patch
itself is two upstream-style commits: `__init__.py` and `config_flow.py` carry
the feature, `helpers.py` classifies transient credential errors, and the rest
are the fixes that came out of review. The second commit derives the region
from the endpoint URL instead of a metadata service lookup, retries the
botocore failures that are not a configuration problem, and keeps accepting
`use_iam_role` as a deprecated alias so entries created by earlier builds of
this fork keep working.

A GitHub Action runs every Monday: it clones the tip of core's `dev`, reapplies
the patch, regenerates `custom_components/aws_s3/` and opens a pull request if
anything changed. If the patch no longer applies it opens an issue instead, and
the PR gets a test job that runs core's own `tests/components/aws_s3` suite
against the patched tree.

Locally, the same thing in one command:

```sh
scripts/sync.sh                                   # sparse clone of core dev, apply, regenerate
scripts/sync.sh --core ~/git/home-assistant-core   # use an existing checkout (must have the patch)
scripts/sync.sh --check                            # is the checked-in tree up to date?
```

When a sync produces a version worth shipping:

```sh
scripts/release.sh           # tags the manifest version and publishes a release for HACS
scripts/release.sh --dry-run
```

To update the patch itself, edit the branch `aws_s3-default-credentials` on
`txtmode/core` (two commits on top of `dev`), then:

```sh
# in the core checkout, on that branch
git format-patch -2 --no-signature --no-stat -o ~/git/ha-aws-s3-backup/patches/
scripts/sync.sh --core ~/git/home-assistant-core
```

## Installation

### HACS

1. HACS → Integrations → ⋮ → **Custom repositories**
2. Add `https://github.com/txtmode/ha-aws-s3-backup` as an **Integration**
3. Install **AWS S3 Backup**, then restart Home Assistant

### Manual

Copy `custom_components/aws_s3/` into your Home Assistant config directory.

## Configuration

**Settings → Devices & services → Add integration → AWS S3**

| Field | Description |
|---|---|
| Use default AWS credentials | Resolve credentials from the environment. When enabled, nothing is stored in the config entry and both key fields are ignored |
| Access key ID | Required when the option above is off |
| Secret access key | Required when the option above is off |
| Bucket name | Must already exist and be writable by the credentials |
| Endpoint URL | Region endpoint, e.g. `https://s3.eu-south-2.amazonaws.com/` |
| Prefix | Optional folder prefix, e.g. `backups` |

The option is a **config flow** option: it cannot be toggled on an existing
entry. To switch an instance from static keys to a role, remove the integration
and add it again (backups already in the bucket are kept and still listed).

### IAM policy for the instance role

```json
{
  "Effect": "Allow",
  "Action": [
    "s3:GetObject",
    "s3:PutObject",
    "s3:DeleteObject",
    "s3:ListBucket",
    "s3:AbortMultipartUpload"
  ],
  "Resource": [
    "arn:aws:s3:::your-bucket-name",
    "arn:aws:s3:::your-bucket-name/*"
  ]
}
```

Nothing else is needed: no `sts:AssumeRole`, no long-lived key, no
`~/.aws/credentials`. A container or ECS task role works the same way.

## Caveats

- **This shadows the built-in `aws_s3` integration.** Home Assistant loads it
  instead of the core one and logs a "custom integration … not tested by Home
  Assistant" warning. Remove `custom_components/aws_s3/` and restart to go back
  to the built-in integration; existing entries keep working either way.
- `requirements` mirrors core's `aiobotocore` pin exactly, so upgrading Home
  Assistant and upgrading this integration are the same operation. If they ever
  diverge, this is the file that will say so after a sync.
- Translations ship in English and Catalan; other languages fall back to
  English, because the shadowed component cannot read core's built translations.
- The `aws_s3` integration changes rarely (about one commit a month, and weeks
  go by with none), so between syncs you are not missing much — but the sync PR
  is the authoritative answer, not this paragraph.
