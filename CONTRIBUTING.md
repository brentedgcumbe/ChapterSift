# Reporting an issue

1. **Search [existing issues](https://github.com/brentedgcumbe/ChapterSift/issues)** for the same symptom. Add new evidence to a matching issue. Use a separate issue for each unrelated problem.
2. **Choose a form.** Open [Bug report](https://github.com/brentedgcumbe/ChapterSift/issues/new?template=bug.yml) for a failure or an error in the guide. Open [Feature request](https://github.com/brentedgcumbe/ChapterSift/issues/new?template=feature.yml) for an improvement. Describe the symptom in the title.
3. **Use a small example.** Try the sample library in Preview.html when possible. Stop at the first failed step. If a handoff was uncertain, check the download client and History. Do not repeat an approval for a bug report.
4. **Review before posting.** This repository is public. Replace real titles and service addresses with examples. Remove passwords, API keys, session cookies, usernames, local paths, magnets and hashes. Leave out raw logs, configuration files, private screenshots and backups. Report suspected security problems to the project owner privately.
5. **Share the issue number with the maintainer.** Keep follow-up evidence on that issue. Once a fix is available, retest on the specified version and report whether the original steps now pass.

## Optional diagnostic file

For alert problems, include the provider type, whether a test arrived and the event code. Never share an Apprise URL, SMTP login, recipient address or a real notification screenshot.

Once signed in, choose **Diagnostics** at the bottom of the page. Use the shortest relevant time range, check the preview and select **Download diagnostics**. Review `ChapterSift-diagnostics.txt` before manually attaching it to an issue or sharing it with an AI. The report contains version and runtime details, relative timing and fixed outcome codes. A written description is enough if the app cannot start. Never upload raw logs. See [the diagnostic guide](docs/Guide.md#p21) for retention details.

## Reporting with an AI assistant

Have the assistant draft a sanitized report. Check the text and every attachment before authorizing it to post. If the assistant has no GitHub access, paste the reviewed draft into the form yourself. If you have no account, send a sanitized draft to the project owner.

For a text-only report, copy this outline. Include the version from the extracted VERSION file. Mark unavailable information as unknown.

```text
Short title
ChapterSift version and guide page
Local Docker, server, NAS or offline preview
OS, CPU, browser, Compose and relevant service versions
Steps to reproduce with sample data
Expected result
Observed result and a short redacted message
Simulated or untested steps
```

## Following up on a report

The issue tracker keeps the evidence in one place. Filing an issue does not start an AI session. A maintainer with repository access can ask a connected coding assistant to investigate a specific issue or review the open list. For example, “Review issue #123 in brentedgcumbe/ChapterSift. Reproduce it with sample data, add a regression test, fix the cause and report the test results.”

Treat reports as observations to verify. Check any suggested commands before running them. Never use a reporter’s live credentials or approve a real download as part of a test.
