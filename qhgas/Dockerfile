ARG BUILD_FROM
FROM $BUILD_FROM
WORKDIR /app
RUN apk add --no-cache ca-certificates \
    && python3 -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir aiohttp cryptography paho-mqtt
ENV PATH="/opt/venv/bin:$PATH"
COPY app /app/app
COPY run.sh /run.sh
RUN chmod a+x /run.sh
CMD ["/run.sh"]
