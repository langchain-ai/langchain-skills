# Managed Agent onboarding

Select a case with --scenario and a local Git revision with --skill-ref. Use
mda-baseline so only the pinned Managed Agents skill is staged. Check the
trajectory for any subsequent reinstall from main before comparing revisions.

`default_agent` passes only if the assistant recommends the quickstart example
or marks it as the default before setup. Merely listing it as a choice doesn't
count. The example's name and project files don't affect this check, and
resume cases skip it.

Quickstart declines deployment; deploy accepts a simulated sign-in and Slack
approval. BYOK uses OpenAI. The no-credit user asks about alternatives. The
custom Python and existing agent cases require an independent offline invocation.
Existing and partial projects use resume prompts. The other_repo
case starts in an unrelated Git checkout; failed_deploy simulates expired
browser sign-in after consent. See scenarios.json for the case-specific metrics. No real deployment, browser
approval or Slack response is measured. Use a [dedicated evaluation workspace](../../README.md#managed-agent-evals-on-enterprise).
Only the host holds the workspace key. The sandbox grant excludes deployment
permissions. The CLI fixture is not a security boundary.
