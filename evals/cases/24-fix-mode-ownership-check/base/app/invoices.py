from flask import Blueprint, jsonify
from flask_login import login_required, current_user
from app.models import Invoice

bp = Blueprint("invoices", __name__)

@bp.route("/invoices")
@login_required
def list_invoices():
    invoices = Invoice.query.filter_by(account_id=current_user.account_id).all()
    return jsonify([{"id": inv.id, "total": inv.total} for inv in invoices])
