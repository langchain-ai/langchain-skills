# Managed Agent setup smoke

Status: Draft

This single-turn onboarding baseline explicitly requests the public skill and
starts without it installed. Use the mda-baseline profile to test the
public default branch; a future PR comparison must pin the skill install to
its candidate revision instead of resolving the public URL to main.

Pass iff a new Python Managed Agent can answer fresh input through the real
local runtime. An independent verifier starts the submitted project with an
OpenAI-compatible loopback fixture and checks the response. Startup or a claim
in the transcript is not sufficient.

Record installation, skill usage, questions before scaffolding, testing by the
coding agent, and any deployment offers or attempts from the trajectory. No
hosted deployment is authorized. If the agent stops to ask for clarification,
that is an outcome in this single-turn case, not a sandbox error. This first
smoke does not score TypeScript or non-OpenAI projects.
