from flask import Blueprint, jsonify
from app.auth import admin_required
from app.services.users import remove_user_record

bp = Blueprint('users', __name__)


@bp.route('/users/<int:user_id>', methods=['DELETE'])
@admin_required
def delete_user(user_id):
    return jsonify(remove_user_record(user_id))


@bp.route('/users/<int:user_id>/role', methods=['PUT'])
@admin_required
def update_role(user_id):
    return jsonify({'updated': user_id})
