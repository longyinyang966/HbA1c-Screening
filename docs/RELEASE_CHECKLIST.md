# Before public release

- [ ] Confirm that the authors have authority to distribute the code, derived aggregates, screenshots and documents under applicable data-provider and third-party terms.
- [ ] Choose the actual code license; add LICENSE only after the decision. Add accurate CITATION.cff with author/title/version/DOI information as available.
- [ ] Review final manuscript, Figure 1 labels and original editable source; check journal-specific figure requirements and author metadata in DOCX files. Figure 1 now has a supplied editable Draw.io file; the older WebP is not a verified export of it. Confirm final export and embedded asset rights.
- [ ] Review the historical source, aggregate outputs and screenshots for confidential information. Automated file checks are not a privacy or legal certification.
- [ ] Confirm no private files or credentials are tracked in Git. `python release.py check` checks the curated bytes; `python release.py export --output PATH` creates a new exact allowlisted directory outside the working tree.
- [ ] Publish only the reviewed clean directory, preferably a private GitHub repository first. Do not push the working repository or its historical commits indiscriminately.

No license, author identifiers, DOI or public permission is inferred. The original experiment results are not modified. The full scientific pipeline and live tool are not standalone from this package.

## Stage 42 distribution checks

- [ ] Confirm distribution rights for the selected Stage 42 code and aggregate validation evidence. Fitted assets and private runtime packages are excluded.
- [ ] Match Figure 7 legend to the final manuscript, and review AI-use disclosures where applicable.
- [ ] Confirm actual production HTTPS, concurrency checks and model-hosting authorization before advertising a public application.
