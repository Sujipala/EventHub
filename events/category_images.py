"""
Automatic category-based images for EventHub.
Uploaded posters get priority when available.
"""

CATEGORY_IMAGE_MAP = {
    "workshops": (
        "https://images.unsplash.com/photo-1524178232363-1fb2b075b655?w=800&auto=format&fit=crop&q=80"
    ),

    "music & concerts": (
        "https://images.unsplash.com/photo-1470229722913-7c0e2dbbafd3?w=800&auto=format&fit=crop&q=80"
    ),

    "tech & startups": (
        "https://images.unsplash.com/photo-1519389950473-47ba0277781c?w=800&auto=format&fit=crop&q=80"
    ),

    "festivals": (
        "https://images.unsplash.com/photo-1492684223066-81342ee5ff30?w=800&auto=format&fit=crop&q=80"
    ),

    "community": (
        "https://images.unsplash.com/photo-1511632765486-a01980e01a18?w=800&auto=format&fit=crop&q=80"
    ),

    "sports": (
        "https://images.unsplash.com/photo-1461896836934-ffe607ba8211?w=800&auto=format&fit=crop&q=80"
    ),

    "wellness": (
        "https://images.unsplash.com/photo-1544367567-0f2fcb009e0b?w=800&auto=format&fit=crop&q=80"
    ),

    "arts & culture": (
        "https://images.unsplash.com/photo-1500530855697-b586d89ba3ee?w=800&auto=format&fit=crop&q=80"
    ),

    "college programmes": (
        "https://images.unsplash.com/photo-1523050854058-8df90110c9f1?w=800&auto=format&fit=crop&q=80"
    ),

    "food & drink": (
        "https://images.unsplash.com/photo-1517248135467-4c7edcad34c4?w=800&auto=format&fit=crop&q=80"
    ),
}

DEFAULT_IMAGE = (
    "https://images.unsplash.com/photo-1511578314322-379afb476865?w=800&auto=format&fit=crop&q=80"
)


def get_category_image(event):

    # Use uploaded poster if the file exists.
    if event.poster:
        try:
            if event.poster.storage.exists(event.poster.name):
                return event.poster.url
        except (OSError, ValueError):
            pass

    # Match the actual category name.
    if event.category:
        category_name = event.category.name.lower().strip()

        if category_name in CATEGORY_IMAGE_MAP:
            return CATEGORY_IMAGE_MAP[category_name]

    return DEFAULT_IMAGE