"""SQLAlchemy and Flask-Migrate extension instances."""

from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate

from app.models import Base


db = SQLAlchemy(model_class=Base)
migrate = Migrate()
