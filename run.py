"""
Entry point for `flask` CLI and direct execution.

Usage:
    flask --app run.py db init       # one time
    flask --app run.py db migrate -m "initial"
    flask --app run.py db upgrade
    flask --app run.py run --debug

Or just:
    python run.py
"""

from app import create_app

app = create_app()


if __name__ == "__main__":
    app.run(debug=True, port=7432)
