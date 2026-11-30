"""Project-level views: friendly error pages. Never show debug output."""
from django.shortcuts import render


def csrf_failure(request, reason=""):
    """Shown when a form is submitted with a missing/expired CSRF token."""
    return render(request, "403_csrf.html", status=403)