"""Restore the original path on Vercel.

Vercel rewrites every request to api/index.py and passes the original
path in the __path query parameter (see vercel.json). This middleware
puts it back into path_info before URL resolution. Locally __path is
absent and the middleware does nothing.
"""


class RestoreOriginalPathMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        original = request.GET.get("__path")
        if original:
            request.path_info = original
            request.path = original
        return self.get_response(request)
