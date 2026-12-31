from flask import Blueprint
from werkzeug.exceptions import HTTPException

from controllers import AppController as api

app_bp = Blueprint('app_bp', __name__)
app_bp.before_request(api.identify)
app_bp.register_error_handler(api.ApiError, api.show_error)
app_bp.register_error_handler(HTTPException, api.show_http_error)

for path, view, *methods in (
    ('/login', api.login, 'POST'),
    ('/register', api.register, 'POST'),
    ('/forgot', api.forgot, 'POST'),
    ('/verify', api.verify, 'POST'),
    ('/me', api.me, 'GET'),
    ('/me/name', api.rename, 'PUT'),
    ('/me/password', api.change_password, 'PUT'),
    ('/me/close', api.close, 'POST'),
    ('/me/trial', api.start_trial, 'POST'),
    ('/me/interests', api.interests, 'GET', 'PUT'),
    ('/home', api.home, 'GET'),
    ('/shorts', api.shorts, 'GET'),
    ('/library', api.library, 'GET'),
    ('/links', api.links, 'GET'),
    ('/shelves', api.shelves, 'GET', 'POST'),
    ('/shelves/<int:shelf_id>', api.shelf, 'GET', 'PUT', 'DELETE'),
    ('/shelves/<int:shelf_id>/books/<slug>', api.shelf_book, 'PUT', 'DELETE'),
    ('/highlights', api.highlights, 'GET'),
    ('/highlights/<int:highlight_id>', api.remove_highlight, 'DELETE'),
    ('/collections/<slug>', api.collection, 'GET'),
    ('/books', api.books, 'GET'),
    ('/books/<slug>', api.book, 'GET'),
    ('/books/<slug>/content', api.content, 'GET'),
    ('/books/<slug>/audio/<int:order>', api.audio, 'GET'),
    ('/books/<slug>/progress', api.progress, 'PUT', 'DELETE'),
    ('/books/<slug>/saved', api.saved, 'PUT', 'DELETE'),
    ('/books/<slug>/rating', api.rate, 'PUT'),
    ('/books/<slug>/highlights', api.add_highlight, 'POST'),
    ('/books/<slug>/shelves', api.book_shelves, 'GET'),
):
    app_bp.add_url_rule(path, view_func=view, methods=methods)
