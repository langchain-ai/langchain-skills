# Managed Agent setup smoke

Use the mda-baseline profile for one turn of Claude Code with no preinstalled
skill. The public install URL resolves to main, not the PR revision.

Inspect the transcript for installation, activation, questions and any attempted
hosted actions. No deployment is authorized. Pausing for answers is expected;
the scalar reward checks transcript presence, not onboarding success. If the
agent creates a Python project anyway, record a separate diagnostic against
real mda dev and a direct OpenAI or Anthropic loopback model. This is not a
Gateway or TypeScript runtime test.
