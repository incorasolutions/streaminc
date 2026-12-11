FROM python:3.13-slim
WORKDIR /srv
# bsdtar: unpacks RAR/7z subtitle archives (Titrari.ro, Subs.ro…)
# ffmpeg (with Chromaprint): automatic intro / credits detection, reading your files only.
# VAAPI drivers: transcoding on Intel / AMD graphics (when /dev/dri is passed in; NVIDIA needs nothing here).
RUN apt-get update && apt-get install -y --no-install-recommends libarchive-tools ffmpeg mesa-va-drivers \
    && if [ "$(dpkg --print-architecture)" = amd64 ]; then \
         apt-get install -y --no-install-recommends intel-media-va-driver i965-va-driver; fi \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
# Settings written by the web setup page live here; mount a folder so they survive updates.
ENV CONFIG_FILE=/config/settings.json
VOLUME /config
EXPOSE 8787 8788
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8787", "--proxy-headers"]
