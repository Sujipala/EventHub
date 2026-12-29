"""
Automatic category-based event images for EventHub.

Images are loaded from Unsplash.
Uploaded event posters always receive priority.
"""

CATEGORY_IMAGE_MAP = {
    "college": (
        "https://images.unsplash.com/photo-1523050854058-8df90110c9f1"
        "?w=800&auto=format&fit=crop&q=80"
    ),

    "hackathon": (
        "https://images.unsplash.com/photo-1519389950473-47ba0277781c"
        "?w=800&auto=format&fit=crop&q=80"
    ),

    "workshop": (
        "https://images.unsplash.com/photo-1524178232363-1fb2b075b655"
        "?w=800&auto=format&fit=crop&q=80"
    ),

    "cultural": (
        "https://images.unsplash.com/photo-1508700115892-45ecd05ae2ad"
        "?w=800&auto=format&fit=crop&q=80"
    ),

    "festival": (
        "https://images.unsplash.com/photo-1492684223066-81342ee5ff30"
        "?w=800&auto=format&fit=crop&q=80"
    ),

    "sports": (
        "https://images.unsplash.com/photo-1461896836934-ffe607ba8211"
        "?w=800&auto=format&fit=crop&q=80"
    ),

    "seminar": (
        "https://images.unsplash.com/photo-1475721027785-f74eccf877e2"
        "?w=800&auto=format&fit=crop&q=80"
    ),

    "music": (
        "https://images.unsplash.com/photo-1470229722913-7c0e2dbbafd3"
        "?w=800&auto=format&fit=crop&q=80"
    ),

    "education": (
        "https://images.unsplash.com/photo-1546410531-bb4caa6b424d"
        "?w=800&auto=format&fit=crop&q=80"
    ),
}

DEFAULT_IMAGE = (
    "https://images.unsplash.com/photo-1511578314322-379afb476865"
    "?w=800&auto=format&fit=crop&q=80"
)


def get_category_image(event):
    """Return an available image for the event."""

    # Use uploaded poster only if the actual file exists.
    if event.poster:
        try:
            if event.poster.storage.exists(event.poster.name):
                return event.poster.url
        except (OSError, ValueError):
            pass

    # Get category name.
    category_name = ""

    if event.category:
        category_name = event.category.name.lower().strip()

    # Match category.
    for keyword, image_url in CATEGORY_IMAGE_MAP.items():
        if keyword in category_name:
            return image_url

    # Festival fallback.
    if event.is_festival:
        return CATEGORY_IMAGE_MAP["festival"]

    return DEFAULT_IMAGE