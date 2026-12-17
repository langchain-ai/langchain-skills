RUN cd /tmp && mda init support-triage --model openai:gpt-4o-mini --instructions 'Triage support emails.' \
    && cp -a support-triage/. /app/ && cd /app && sha256sum agent.py instructions.md AGENTS.md > /opt/original.sha256
