RUN mkdir -p /app && cd /app && git init && echo 'My website' > README.md \
    && echo 'print(42)' > main.py && git add README.md main.py && sha256sum main.py README.md > /opt/original.sha256
