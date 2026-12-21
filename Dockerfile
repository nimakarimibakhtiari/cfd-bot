FROM python:3.12-slim
WORKDIR /app
COPY . .
RUN pip install --no-cache-dir -e .
# keep keys out of the image: docker run --env-file .env -v "$PWD/state:/app/state" cfd-bot run
ENTRYPOINT ["cfdbot"]
CMD ["run"]
