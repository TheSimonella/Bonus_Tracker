"""
DD Methods blueprint — manage deposit methods and results log (datapoints).
"""

from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash
from sqlalchemy import select

from app.extensions import db
from app.models import DdMethod, DdResult

bp = Blueprint("dd_methods", __name__, url_prefix="/dd-methods")


@bp.route("/", methods=["GET"])
def index():
    # Load methods
    stmt_methods = select(DdMethod).order_by(DdMethod.name.asc())
    methods = db.session.execute(stmt_methods).scalars().all()
    
    # Load recent results
    stmt_results = select(DdResult).order_by(DdResult.date_tested.desc().nullslast(), DdResult.id.desc())
    results = db.session.execute(stmt_results).scalars().all()
    
    return render_template(
        "dd_methods/index.html",
        methods=methods,
        results=results
    )


@bp.route("/method/add", methods=["POST"])
def add_method():
    try:
        name = request.form.get("name", "").strip()
        source_account = request.form.get("source_account", "").strip() or None
        typical_coding = request.form.get("typical_coding", "").strip() or None
        notes = request.form.get("notes", "").strip() or None
        
        if not name:
            flash("Method name is required.", "error")
            return redirect(url_for("dd_methods.index"))
            
        method = DdMethod(
            name=name,
            source_account=source_account,
            typical_coding=typical_coding,
            notes=notes
        )
        db.session.add(method)
        db.session.commit()
        flash(f"DD Method '{name}' added to toolbox.", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error adding DD method: {str(e)}", "error")
        
    return redirect(url_for("dd_methods.index"))


@bp.route("/method/edit/<int:id>", methods=["POST"])
def edit_method(id: int):
    method = db.session.get(DdMethod, id)
    if not method:
        flash("DD Method not found.", "error")
        return redirect(url_for("dd_methods.index"))
        
    try:
        method.name = request.form.get("name", "").strip()
        method.source_account = request.form.get("source_account", "").strip() or None
        method.typical_coding = request.form.get("typical_coding", "").strip() or None
        method.notes = request.form.get("notes", "").strip() or None
        
        db.session.commit()
        flash(f"DD Method '{method.name}' updated.", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error updating DD method: {str(e)}", "error")
        
    return redirect(url_for("dd_methods.index"))


@bp.route("/method/delete/<int:id>", methods=["POST"])
def delete_method(id: int):
    method = db.session.get(DdMethod, id)
    if not method:
        flash("DD Method not found.", "error")
        return redirect(url_for("dd_methods.index"))
        
    try:
        db.session.delete(method)
        db.session.commit()
        flash(f"DD Method '{method.name}' deleted.", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error deleting DD method: {str(e)}", "error")
        
    return redirect(url_for("dd_methods.index"))


@bp.route("/result/add", methods=["POST"])
def add_result():
    try:
        dd_method_id = int(request.form.get("dd_method_id"))
        bank_name = request.form.get("bank_name", "").strip()
        worked = request.form.get("worked") == "y"
        amount = float(request.form.get("amount") or 0.0) or None
        notes = request.form.get("notes", "").strip() or None
        
        date_tested_str = request.form.get("date_tested")
        date_tested = datetime.strptime(date_tested_str, "%Y-%m-%d").date() if date_tested_str else None
        
        if not bank_name:
            flash("Target Bank name is required.", "error")
            return redirect(url_for("dd_methods.index"))
            
        result = DdResult(
            dd_method_id=dd_method_id,
            bank_name=bank_name,
            worked=worked,
            amount=amount,
            date_tested=date_tested,
            notes=notes
        )
        db.session.add(result)
        db.session.commit()
        flash("DD test result logged successfully.", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error logging DD test result: {str(e)}", "error")
        
    return redirect(url_for("dd_methods.index"))


@bp.route("/result/delete/<int:id>", methods=["POST"])
def delete_result(id: int):
    result = db.session.get(DdResult, id)
    if not result:
        flash("Result datapoint not found.", "error")
        return redirect(url_for("dd_methods.index"))
        
    try:
        db.session.delete(result)
        db.session.commit()
        flash("DD test result deleted.", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error deleting result: {str(e)}", "error")
        
    return redirect(url_for("dd_methods.index"))
