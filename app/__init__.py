"""
Bank Bonus Tracker — Flask application factory.

Single-user, local-first app. Run with `flask --app run.py run` or `python run.py`.
"""

from flask import Flask

from app.extensions import db, migrate


def create_app(config_object: str = "config.Config", config_override: dict = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_object)
    if config_override:
        app.config.update(config_override)

    # Init extensions
    db.init_app(app)
    migrate.init_app(app, db)

    # Register blueprints
    from app.routes import accounts, attempts, dashboard, dd_methods, offers, tax

    app.register_blueprint(dashboard.bp)
    app.register_blueprint(offers.bp)
    app.register_blueprint(attempts.bp)
    app.register_blueprint(accounts.bp)
    app.register_blueprint(dd_methods.bp)
    app.register_blueprint(tax.bp)

    return app
