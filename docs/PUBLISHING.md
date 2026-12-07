# Publishing Print Cost

Target repository: **https://github.com/Ztereo/print-cost-helper**. Maintainer: **@Ztereo**. Integration domain: **print_cost**. Version: **0.2.3**.

The local package is prepared for this repository. It does not create the repository, upload files, run GitHub Actions or publish anything automatically from your computer.

## 1. Upload the repository

Create **print-cost-helper** under **Ztereo** as a **public** repository. Do not generate a README, licence or .gitignore during creation; the package includes them.

Extract `print-cost-helper-marketplace-0.2.3.zip`. Upload its **contents** to the repository root, not the ZIP file and not a containing directory. The root must contain:

```text
.github/
custom_components/
  print_cost/
    manifest.json
    brand/
    translations/en.json
docs/
scripts/
tests/
tests_ha/
hacs.json
README.md
LICENSE
pyproject.toml
```

On an empty GitHub repository, use **uploading an existing file**. On a populated one, use **Add file → Upload files**. Drag all extracted files and directories into the upload area and commit to the default branch. Include `.github` and `.gitignore`; do not upload personal Home Assistant files, the older A1 reference sheet, credentials, or the `work` folder from the local development chat.

Using Git is also supported: commit this repository's contents and push them to the new public repository. There is no need to change the code to use your own printer IDs; those are chosen in setup.

## 2. Set repository details

In the repository's **About** section, add a description such as:

> Calculate per-print electricity and filament costs for Bambu Lab printers in Home Assistant, with measured energy and selectable currency.

Add topics such as `home-assistant`, `homeassistant-custom-component`, `hacs`, `marketplace`, `bambu-lab`, `3d-printing` and `energy-monitoring`. Keep **Issues** enabled. These are repository settings, not files that a ZIP upload can configure.

## 3. Check GitHub Actions

Open **Actions → Validate** and inspect the first run. It includes:

- Formatting, package validation and calculation/adapter tests.
- Home Assistant API setup tests on Linux against matching official fixtures.
- **hassfest** for integration metadata/translations.
- **HACS** for Marketplace catalogue requirements. No checks are ignored.

Fix any red check before publishing. A correct local package cannot guarantee checks that depend on the public repository's description, topics, visibility, GitHub limits or current upstream rules. A passing run of this workflow is not Marketplace approval.

## 4. Test with your printer

Use the repository link in **Settings → Marketplace → Add from link** and install the integration. Select electricity and currency in setup, with EUR as the default. Run the steps in [ACCEPTANCE.md](ACCEPTANCE.md) with the A1 and, when available, the cumulative-energy plug.

Without a plug, the integration can show filament estimates but cannot validate measured per-job electricity costs. Record what you actually tested; do not claim physical validation that has not happened.

## 5. Publish a GitHub release

After the checks and relevant acceptance tests pass:

1. Open **Actions → Publish release → Run workflow** on the default branch.
2. The workflow re-runs all validation. If anything fails, no release is created.
3. On success, it creates release/tag **0.2.3** from the checked commit and attaches installation/source/repository ZIPs and checksums.

The version in `manifest.json` and the release tag are identical. Running it again with an already existing release fails rather than overwriting that release. Before a future release, update the manifest, changelog and release notes together.

## 6. Share the installation link

After the public repository exists, users can add it manually:

`https://github.com/Ztereo/print-cost-helper`

The preconfigured button in the README opens:

https://my.home-assistant.io/redirect/marketplace_repository/?owner=Ztereo&repository=print-cost-helper&category=integration

Users do not need Samba or a manual file upload for this path. An initial custom integration with a config flow can load after Marketplace installation; follow restart prompts for already loaded updates.

## 7. Apply to the default catalogue

Installation by link is separate from appearing in everyone's Marketplace search. After a full published release and passing HACS/hassfest runs, the owner can submit **Ztereo/print-cost-helper** to the `integration` list in [hacs/default](https://github.com/hacs/default), in alphabetical order, following the current pull-request template. Include the real release URL and actual passing validation-run URLs. Do not mark checks complete before they pass.

See the official [catalogue submission guide](https://contributors.home-assistant.io/marketplace/guides/catalog/) for the current review process. This prepared package does not submit that request or guarantee acceptance.
