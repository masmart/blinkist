from flask import redirect, render_template, request, url_for
from flask_login import current_user, login_required

from models.Book import Books
from models.Topic import Topics
from services.books import shown_books
from services.unit_of_work import transaction


def index():
    topics = Topics.active().order_by(Topics.name).all()
    followed = {topic.id for topic in current_user.followed_topics} if current_user.is_authenticated else set()
    return render_template('views/topic/index.html', topics=topics, followed=followed)


def show(topic_id):
    topic = Topics.active().filter_by(id=topic_id).first_or_404()
    page = request.args.get('page', 1, type=int)
    books = shown_books().filter(Books.topics.any(Topics.id == topic_id)).order_by(
        Books.id.desc()
    ).paginate(page=page, per_page=20, error_out=False)
    followed = current_user.is_authenticated and topic in current_user.followed_topics
    return render_template('views/topic/show.html', topic=topic, items=books, followed=followed)


@login_required
def toggle_follow(topic_id):
    topic = Topics.active().filter_by(id=topic_id).first_or_404()
    with transaction():
        if topic in current_user.followed_topics:
            current_user.followed_topics.remove(topic)
        else:
            current_user.followed_topics.append(topic)
    return redirect(url_for('topic_bp.show', topic_id=topic_id))
