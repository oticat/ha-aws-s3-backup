# AWS S3 Role for Home Assistant

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=txtmode&repository=ha-aws-s3-backup&category=integration)

A fork of Home Assistant's built-in [`aws_s3`](https://www.home-assistant.io/integrations/aws_s3)
integration that authenticates with the **default AWS credential chain**
instead of a stored access key pair. Boto3 resolves credentials the usual way —
environment variables, a shared credentials file, an EC2 instance profile
(IMDS) or a container/ECS task role — so backups never touch a long-lived key
and access is granted and revoked purely through the IAM role.

It ships under its own domain, **`aws_s3_role`**, so it does not replace the
built-in `aws_s3` integration: both can be installed and configured at the same
time, and the built-in one keeps receiving Home Assistant updates.

Everything from the stock integration is there: backup agent, multipart upload,
pagination, prefix support, download/restore, the backups-size sensor and
diagnostics.

## Why this exists

This was [home-assistant/core#197503](https://github.com/home-assistant/core/pull/197503)
(and before it #179215), with docs in
[home-assistant.io#51782](https://github.com/home-assistant/home-assistant.io/pull/51782).
Home Assistant reviewed and rejected it — not on code quality, but on scope:

> we discussed this and decided we don't want to add this to core. This adds
> code that is specific to running Home Assistant on a specific hyperscaler /
> supporting different options for container/OS installs.

Because it used the `aws_s3` domain it would also have been rejected by the
HACS/Marketplace catalog, which does not accept integrations that replace a
core one. A separate domain solves both.

<!-- ha-marketplace:exclude-start -->
## Installation

### Marketplace (Home Assistant 2026.11 and newer)

Use the link badge above, or add `https://github.com/txtmode/ha-aws-s3-backup`
as a custom repository in **Settings → Devices & services → Marketplace**.
Install **AWS S3 Role**, then restart Home Assistant. When it is in the
catalog, it can be installed from the store without adding a repository.

### HACS (before 2026.11)

HACS → Integrations → ⋮ → **Custom repositories**, add
`https://github.com/txtmode/ha-aws-s3-backup` as an **Integration**, install and
restart.

### Manual

Copy `custom_components/aws_s3_role/` into your Home Assistant config directory.
<!-- ha-marketplace:exclude-end -->

## Configuration

**Settings → Devices & services → Add integration → AWS S3 Role**

| Field | Description |
|---|---|
| Use default AWS credentials | **On by default.** Resolve credentials from the environment; nothing credential-related is stored in the config entry and the key fields are ignored |
| Access key ID | Only when *Use default AWS credentials* is off |
| Secret access key | Only when *Use default AWS credentials* is off |
| Bucket name | Must already exist and be writable by the credentials |
| Endpoint URL | Region endpoint, e.g. `https://s3.eu-south-2.amazonaws.com/` |
| Prefix | Optional folder prefix, e.g. `backups` |

The option is a config-flow option and cannot be toggled on an existing entry;
remove the integration and add it again to switch an instance between static
keys and the default chain. Backups already in the bucket are kept and still
listed.

The region is derived from the endpoint URL when it is a standard AWS endpoint,
so signing never depends on a metadata-service lookup.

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

`AbortMultipartUpload` lets a failed upload clean up its own parts; without it
the abort is logged and the parts stay billable.

## Running next to the built-in `aws_s3`

The backup agent is registered as `aws_s3_role.<entry_id>`, next to the
built-in `aws_s3.<entry_id>`. The backup schedule holds a list of agent ids, so
both can be available at once.

- **Same bucket and prefix** works: the `.metadata.json` sidecars are
  domain-agnostic, so backups written by one agent are listed and restorable
  through the other.
- Do **not** put both agents in the same automatic backup for the same prefix:
  the filename is derived from the backup name and date, so the second upload
  overwrites the first. Give them different prefixes if both must be scheduled.
- **Switching** from the built-in integration or from an older fork that used
  the `aws_s3` domain: add the `aws_s3_role` entry, check the sensor and a
  listing, point the backup schedule (`backup/config`, `agent_ids`) at
  `aws_s3_role.<entry_id>`, then delete the old entry. Removing the old entry
  before updating the schedule leaves an unavailable agent and a repair.

## How it is kept up to date

**`custom_components/aws_s3_role/` is generated. Do not edit it by hand.** It
is `homeassistant/components/aws_s3` from `home-assistant/core` with
`patches/*.patch` applied, plus what a fork needs: its own domain and name, the
default-credentials default, resolved translations, brand assets and a
`version`. The patches are three commits on `txtmode/core`
(`aws_s3-default-credentials`): the feature (`use_default_credentials`,
probatio schema, transient-credential retries, region pinning, the listing and
multipart-abort fixes) and the option handling that lets a fork change the
default.

A GitHub Action runs every Monday: it clones the tip of core's `dev`, reapplies
the patches, regenerates the component and opens a pull request if anything
changed. If a patch no longer applies it opens an issue instead, and the PR
gets a test job that runs core's own `tests/components/aws_s3` suite against
the patched tree.

Locally:

```sh
scripts/sync.sh                                   # sparse clone of core dev, apply, regenerate
scripts/sync.sh --core ~/git/home-assistant-core   # use an existing checkout (must have the patches)
scripts/sync.sh --check                            # is the checked-in tree up to date?
scripts/release.sh                                 # tag the manifest version and publish a release
```

To update the patches, edit the branch `aws_s3-default-credentials` on
`txtmode/core` (three commits on top of `dev`), then:

```sh
# in the core checkout, on that branch
git format-patch -3 --no-signature --no-stat -o ~/git/ha-aws-s3-backup/patches/
scripts/sync.sh --core ~/git/home-assistant-core
```

## Notes

- Translations ship in English and Catalan; other languages fall back to English.
- `requirements` is `aiobotocore>=3.10.0`. Hassfest forbids pinning a package Home
  Assistant depends on, and a floor lets it follow along when Home Assistant
  bumps it.
- The config flow accepts the old `use_iam_role` key from entries created by
  earlier builds of this fork.
- The Marketplace catalog does not accept integrations that replace a core
  integration; this one does not replace anything, so it is eligible.
