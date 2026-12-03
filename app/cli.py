"""Custom Flask CLI commands."""
import re

import click
from flask.cli import with_appcontext

from app.extensions import db


def register_cli(app):
    @app.cli.command("init-db")
    @with_appcontext
    def init_db():
        """Create all database tables (alternative to Flask-Migrate)."""
        db.create_all()
        click.echo("Database tables created.")

    @app.cli.command("create-admin")
    @click.option("--name", prompt="Full name")
    @click.option("--email", prompt="Email address")
    @click.option(
        "--password",
        prompt="Password",
        hide_input=True,
        confirmation_prompt=True,
    )
    @with_appcontext
    def create_admin(name, email, password):
        """Create an administrator account."""
        from app.constants import Role
        from app.models import User

        email = email.strip().lower()
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            raise click.ClickException("Enter a valid email address.")
        if len(password) < 8:
            raise click.ClickException("Password must be at least 8 characters.")
        if User.query.filter_by(email=email).first():
            raise click.ClickException("An account with this email already exists.")
        user = User(full_name=name.strip(), email=email, role=Role.ADMIN, is_active=True)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        click.echo(f"Admin account created for {email}.")

    @app.cli.command("send-deadline-reminders")
    @click.option("--days", default=3, type=int, show_default=True)
    @with_appcontext
    def deadline_reminders(days):
        """Create in-app reminders for eligible students on drives closing soon."""
        from app.services.notifications import send_deadline_reminders

        count = send_deadline_reminders(days=days)
        click.echo(f"Created {count} deadline reminder notification(s).")
