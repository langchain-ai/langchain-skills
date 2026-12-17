RUN mkdir -p /app && cd /app \
    && curl -fsSL https://codeload.github.com/langchain-samples/Persistent-Agent/tar.gz/473bce3151dd2dc582ee47501d568890d520395a -o /tmp/template.tar.gz \
    && tar xzf /tmp/template.tar.gz --strip-components=1 && rm /tmp/template.tar.gz \
    && sha256sum agent.py instructions.md > /opt/original.sha256
