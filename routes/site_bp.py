from flask import Blueprint

from controllers import SiteController as site
from services.pages import FOOTER

site_bp = Blueprint('site_bp', __name__)

for slug in FOOTER:
    site_bp.route(f'/{slug}', endpoint=slug, defaults={'slug': slug})(site.page_view)
site_bp.route('/contact', methods=['GET', 'POST'])(site.contact_view)
site_bp.route('/sitemap')(site.site_map_view)
site_bp.route('/android')(site.android_view)
site_bp.route('/android/download')(site.android_file_view)
site_bp.route('/cookies', methods=['POST'])(site.cookies_view)
site_bp.route('/healthz')(site.health_view)
site_bp.route('/robots.txt')(site.robots_view)
site_bp.route('/sitemap.xml')(site.sitemap_view)
site_bp.route('/manifest.webmanifest')(site.manifest_view)
site_bp.route('/sw.js')(site.worker_view)
site_bp.route('/offline')(site.offline_view)
