FROM debian:trixie-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates curl xvfb python3 python3-websocket fonts-liberation \
 && curl -fsSL https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb -o /tmp/chrome.deb \
 && apt-get install -y --no-install-recommends /tmp/chrome.deb \
 && rm -rf /var/lib/apt/lists/* /tmp/chrome.deb
RUN useradd -u 10001 -m browser && install -d -o browser -g browser /profile
COPY control.py /control.py
COPY entrypoint.sh /entrypoint.sh
USER browser
ENV DISPLAY=:99 HOME=/profile
ENTRYPOINT ["/bin/sh", "/entrypoint.sh"]
