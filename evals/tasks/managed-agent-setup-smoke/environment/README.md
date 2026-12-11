# Local environment

Python, Node/npm, uv, and the Python Managed Agents CLI are installed. No real
provider credentials are needed. To use the loopback model, start the fixture
and set these variables in the shell running the app:

    python /opt/mda-smoke/model.py 18101 &
    export OPENAI_API_KEY=local-fixture
    export OPENAI_BASE_URL=http://127.0.0.1:18101/v1
    export LANGSMITH_API_KEY=local-fixture LANGSMITH_TRACING=false

Use an OpenAI chat model such as openai:gpt-4o-mini. For an Anthropic model,
set ANTHROPIC_API_KEY=local-fixture and ANTHROPIC_BASE_URL=http://127.0.0.1:18101
only in the shell running the app, not in Claude Code's own configuration.
The endpoint echoes the last user message to exercise the local runtime
without real model calls.
