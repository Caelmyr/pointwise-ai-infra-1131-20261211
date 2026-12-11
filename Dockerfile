FROM python:3.11-slim
WORKDIR /srv/inkproof
COPY src ./src
COPY examples ./examples
ENV PYTHONPATH=/srv/inkproof/src PYTHONDONTWRITEBYTECODE=1
RUN mkdir /data
CMD ["python", "-m", "inkproof", "--book", "/data/desk.book.json", "serve", "--host", "0.0.0.0"]
