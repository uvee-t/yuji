FROM python:3.12-slim-bookworm
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends curl unzip libatomic1 openbox xdotool x11-xserver-utils x11-utils xvfb x11vnc novnc websockify xauth && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN python -m playwright install --with-deps chromium
RUN mkdir -p /models && curl -fL --retry 2 https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip -o /tmp/vosk.zip && unzip -q /tmp/vosk.zip -d /models && rm /tmp/vosk.zip
COPY .env.example .env
COPY main.py server.py ./
COPY web ./web
COPY yuji ./yuji
COPY docker-entrypoint.sh /usr/local/bin/yuji-entrypoint
RUN chmod +x /usr/local/bin/yuji-entrypoint
ENV HEADLESS=false DISPLAY=:99
ENTRYPOINT ["/usr/local/bin/yuji-entrypoint"]
CMD ["python", "main.py"]
