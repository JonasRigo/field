# Reviewed manuals

[Phone handbook](phone.md) · [Privacy and security](../SECURITY.md)

`field emergency "earthquake"` searches complete, human-reviewed sections. It displays the organization, jurisdiction and revision alongside the text. If nothing is configured, it says so. Wikipedia results appear separately as background. This command never asks a model to generate instructions.

**Field cannot contact emergency services.** For immediate danger, contact local responders. The built-in warning refers to [112 in the EU](https://digital-strategy.ec.europa.eu/en/policies/112). Automatic keyword detection can miss urgent situations. Keep official originals accessible in an independent document reader.

## Import a section

1. Obtain a PDF from the responsible authority for your region, for example [Italy’s Civil Protection Department](https://iononrischio.protezionecivile.gov.it/). Check its date and applicability. Save the original under `~/field/knowledge` in Termux.
2. In Debian, compute `sha256sum /work/knowledge/original.pdf`. This local digest detects changes. It does not authenticate the publisher.
3. Save a JSON record at `/work/knowledge/section.json`. Replace every example value. Use the full verbatim section with headings, warnings and exceptions. Record the publisher’s original HTTPS URL.

```json
{
  "organization": "Issuing authority",
  "jurisdiction": "Covered region",
  "revision": "YYYY-MM-DD",
  "language": "en",
  "url": "https://example.org/original.pdf",
  "section": "Original heading",
  "text": "Complete section including all warnings",
  "digest": "replace with 64 lowercase hexadecimal characters"
}
```

4. In **Debian**, stage the original and the section. The importer accepts PDFs up to 50 MB. It prints a pending ID.

```bash
/opt/field-venv/bin/python -m field import-manual /work/knowledge/original.pdf /work/knowledge/section.json
```

5. In **Termux**, run `field review ID` using the pending ID. Compare the text with the original page by page. Check reading order, units, qualifications, illustrations and attribution. Type `REVIEWED` only if the section is accurate and complete on its own. Leave it pending if images are essential or anything is uncertain. Correct errors by staging a corrected record.

6. Reopen the approved section with `field read ID`. Try `field emergency` with a keyword from the actual section in its original language. Review is local to this installation. The app does not check for updated guidance online.
