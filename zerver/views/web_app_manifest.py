import json

from django.contrib.staticfiles.storage import staticfiles_storage
from django.http import HttpRequest, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_safe


@require_safe
@csrf_exempt
def web_app_manifest(request: HttpRequest) -> HttpResponse:
    """Serve the web app manifest, which lets phone browsers add
    Uway Chat to the home screen and open it full screen, like an app.

    Browsers fetch the manifest without cookies, so this must not
    require a logged-in user.
    """
    manifest = {
        "name": "Uway Chat",
        "short_name": "Uway Chat",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": "#ffffff",
        "theme_color": "#ffffff",
        "icons": [
            {
                "src": staticfiles_storage.url("images/logo/zulip-icon-128x128.png"),
                "sizes": "128x128",
                "type": "image/png",
            },
            {
                "src": staticfiles_storage.url("images/logo/zulip-icon-512x512.png"),
                "sizes": "512x512",
                "type": "image/png",
            },
            {
                "src": staticfiles_storage.url("images/logo/uway-chat-icon-maskable-512x512.png"),
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "maskable",
            },
        ],
    }
    return HttpResponse(json.dumps(manifest), content_type="application/manifest+json")
