ARG BUILD_FROM
FROM $BUILD_FROM
WORKDIR /app
RUN apk add --no-cache ca-certificates && pip install --no-cache-dir aiohttp cryptography paho-mqtt
COPY app /app/app
COPY run.sh /run.sh
RUN chmod a+x /run.sh
CMD ["/run.sh"]
