from flask import Blueprint

from controllers.TopicController import index, show, toggle_follow

topic_bp = Blueprint('topic_bp', __name__)

topic_bp.route('/', methods=['GET'])(index)
topic_bp.route('/<int:topic_id>', methods=['GET'])(show)
topic_bp.route('/<int:topic_id>/follow', methods=['POST'])(toggle_follow)
