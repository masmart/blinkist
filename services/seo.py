"""Text helpers for search engines and link previews."""
from html import unescape
import re


def plain(html, length=160):
    """Cut HTML down to one line of text that ends at a word."""
    text = unescape(re.sub(r'<[^>]+>', ' ', str(html or '')))
    text = ' '.join(text.split())
    if len(text) <= length:
        return text
    return text[:length].rsplit(' ', 1)[0] + '…'
