"""Login, student registration and logout."""
from flask import flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy.exc import IntegrityError

from app.auth import bp
from app.auth.forms import LoginForm, StudentRegistrationForm
from app.constants import Role
from app.decorators import dashboard_endpoint
from app.extensions import db
from app.models import StudentProfile, User
from app.models.base import utcnow
from app.sessions import STAFF_PORTAL, STUDENT_PORTAL, get_current_portal, portal_for_url
from app.utils import safe_redirect_target


@bp.route("/login", methods=["GET", "POST"])
def login():
    portal = get_current_portal()
    if current_user.is_authenticated:
        return redirect(url_for(dashboard_endpoint(current_user.role)))

    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()
        if not user or not user.check_password(form.password.data):
            flash("Invalid email or password.", "danger")
        elif not user.is_active:
            flash("This account has been deactivated. Contact the administrator.", "danger")
        elif portal == STUDENT_PORTAL and user.role != Role.STUDENT:
            flash(
                "This is the student sign-in. Placement staff should use the "
                "staff sign-in tab.",
                "danger",
            )
        elif portal == STAFF_PORTAL and user.role not in {Role.TPO, Role.ADMIN}:
            flash(
                "This is the staff sign-in. Students should use the student "
                "sign-in tab.",
                "danger",
            )
        else:
            login_user(user)
            user.last_login_at = utcnow()
            db.session.commit()
            fallback = url_for(dashboard_endpoint(user.role))
            next_url = safe_redirect_target(request.args.get("next"), fallback)
            next_portal = portal_for_url(next_url)
            if next_portal is not None and next_portal != portal:
                next_url = fallback
            flash(f"Welcome back, {user.full_name.split()[0]}!", "success")
            return redirect(next_url)
    return render_template("auth/login.html", form=form, portal=portal)


@bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for(dashboard_endpoint(current_user.role)))

    form = StudentRegistrationForm()
    if form.validate_on_submit():
        user = User(
            full_name=form.full_name.data,
            email=form.email.data,
            role=Role.STUDENT,
            is_active=True,
        )
        user.set_password(form.password.data)
        profile = StudentProfile(user=user)
        db.session.add(user)
        db.session.add(profile)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("An account with this email already exists.", "danger")
        else:
            flash("Student account created. Sign in to complete your profile.", "success")
            return redirect(url_for("auth.login", portal=STUDENT_PORTAL))
    return render_template("auth/register.html", form=form)


@bp.post("/logout")
@login_required
def logout():
    portal = get_current_portal()
    logout_user()
    flash("You have been signed out.", "info")
    return redirect(url_for("auth.login", portal=portal))
