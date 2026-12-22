FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 FINDER_DATA=/data
WORKDIR /opt/finder
COPY requirements.txt .
RUN pip install --no-cache-dir --disable-pip-version-check --only-binary=:all: -r requirements.txt \
 && mkdir -p /data && chown 10001:10001 /data && chmod 700 /data
COPY finder/ finder/
USER 10001:10001
EXPOSE 8787
HEALTHCHECK --interval=10s --timeout=4s --start-period=10s --retries=3 CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8787/health', timeout=3).read()"]
CMD ["python","-m","finder"]
