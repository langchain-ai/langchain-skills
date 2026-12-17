COPY onboarding-cli /opt/onboarding/bin/mda
RUN chmod +x /opt/onboarding/bin/mda && ln -s mda /opt/onboarding/bin/uv && ln -s mda /opt/onboarding/bin/langsmith
ENV PATH="/opt/onboarding/bin:$PATH"
WORKDIR /app
