# Contributing to ARC Working Paper No. 46

This working paper is an open repository. Anyone may read it, rerun it, question it and propose changes, and those
contributions take the place of peer review. The paper page is https://arcinstitute.or.id/working-papers/46/.

## Ways to contribute

- **Report an error or ask a question.** Open an issue and name the section, table or figure, what you found and,
  where possible, the evidence (a number from the paper, a line of code, a source). The issue templates guide you.
- **Propose a change.** Open a pull request with the correction to the text (`paper/`) or to the code (`code/`).
- **Review on invitation.** ARC may invite a reviewer to join as a collaborator. A collaborator can push branches to
  this repository; every change still arrives through a pull request.

## How to open a pull request

1. Fork the repository (collaborators may create a branch here instead).
2. Create a branch with a short descriptive name, for example `fix-table-4-denominator`.
3. Make the change. Keep a pull request to one question: one correction, one extension or one rewrite of a section.
4. Describe in the pull request what you changed, why, and how you checked it. If the change alters a number, say
   which number and show how you obtained the new value.
5. Give the name you want to be credited under in the pull request description if it differs from the name on your
   GitHub profile, and an ORCID iD if you have one.

An ARC editor reviews every pull request. The editor may ask for changes, merge the pull request, or close it with a
reason. Only an ARC editor merges.

## Co-authorship

A merged contribution makes its author a co-author of the next version of the paper. The author is listed by the
name given in the pull request (or on the GitHub profile) together with the GitHub handle, in the version that first
contains the contribution.

## Versions and releases

The paper changes by versions. When the editors decide that the merged changes make a new version, they tag a release
`vK` on this repository with the PDF of version K attached and the release notes as the change note. The ARC website
then shows version K of the paper, with the authors of the pull requests merged since the previous release as
co-authors. Version 1 is the release `v1`.

## What may not enter the repository

- **Data.** No microdata, no file derived from individual records, and no table with a cell under 10 people or a
  cell that could be recovered by subtraction from other published numbers. A pull request that adds such a file is
  closed and its branch deleted. If an analysis needs new data, describe it in an issue.
- **Credentials.** No passwords, tokens, hostnames or personal paths. The code reads them from environment variables
  (`.env.example`); keep your own values in `.Renviron` or `.env`, which git ignores.

## Licences of contributions

By contributing you agree that code you contribute is released under the MIT licence (`LICENSE`) and text and tables
under the Creative Commons Attribution 4.0 International licence (`LICENSE-text`), the same licences as the rest of
the repository.

## Conduct

Be precise and courteous, and argue from evidence. The editors may hide or close comments that are abusive or off
topic.
