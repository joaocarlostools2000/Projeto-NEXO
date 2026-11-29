MAIN=app/__main__.py
START=python -m gunicorn --bind 0.0.0.0:$PORT --workers 1 --threads 4 app.server:app
MEMORY=512
