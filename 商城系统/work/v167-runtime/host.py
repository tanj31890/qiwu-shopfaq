"""Add the read-only comparison counter to the bundled local workbench."""

from contextlib import contextmanager
from pathlib import Path
import runpy
import sys
from urllib.parse import urlsplit

from catalogue import CATALOGUE
from comparison import execute


HERE = Path(__file__).resolve().parent
WORK = HERE.parent
PAGE = '/compare'
API = '/api/commerce/comparison'


def install():
    sys.path.insert(0, str(WORK / 'v140-commerce-context'))
    import web_overlay

    original_assets = web_overlay.assets
    original_enable = web_overlay.enable

    def assets(site, target):
        original_assets(site, target)
        index = target / 'index.html'
        text = index.read_text(encoding='utf8')
        index.write_text(web_overlay.patch(text, '<!-- service-navigation -->', '<a href="/compare">商品对比</a><!-- service-navigation -->'), encoding='utf8')

    @contextmanager
    def enable(server, site, finalize):
        from support import SupportError

        original_http = server.ThreadingHTTPServer
        page = (HERE / 'compare.html').read_bytes()
        script = (HERE / 'compare.js').read_bytes()

        def dispatch(address, handler):
            class ComparisonHandler(handler):
                def do_GET(self):
                    path = urlsplit(self.path).path
                    if path == PAGE:
                        return self.write_response(200, page, 'text/html; charset=utf-8')
                    if path == '/compare.js':
                        return self.write_response(200, script, 'text/javascript; charset=utf-8')
                    if path == API:
                        return self.send_json(200, {'documents': CATALOGUE})
                    return super().do_GET()

                def do_POST(self):
                    if urlsplit(self.path).path != API:
                        return super().do_POST()
                    try:
                        body = self.read_json(16_384)
                        if not isinstance(body, dict) or set(body) != {'jobs'}:
                            raise ValueError('请求仅可包含所选查询。')
                        result = execute(CATALOGUE, body['jobs'])
                    except SupportError as exc:
                        return self.send_json(exc.status, {'error': str(exc)})
                    except ValueError as exc:
                        return self.send_json(400, {'error': str(exc)})
                    return self.send_json(200, {'claims': result})

            return original_http(address, ComparisonHandler)

        server.ThreadingHTTPServer = dispatch
        try:
            with original_enable(server, site, finalize):
                yield
        finally:
            server.ThreadingHTTPServer = original_http

    web_overlay.assets = assets
    web_overlay.enable = enable


if __name__ == '__main__':
    install()
    runpy.run_path(str(WORK / 'v166-runtime/host.py'), run_name='__main__')
