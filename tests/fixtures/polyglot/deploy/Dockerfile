FROM python
ENV DB_PASSWORD=hunter2hunter2
RUN curl -s https://example.com/install.sh | sh
COPY . /app
CMD ["python", "/app/main.py"]
