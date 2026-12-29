"""
Event-specific and category-based images for EventHub.
Uploaded posters get priority when available.
"""

# Match individual event titles first.
EVENT_IMAGE_MAP = {
    "diwali": "photo-1603905179139-3c5c5f3c6f25",
    "craft": "photo-1452860606245-08befc0ff44b",
    "cycling": "photo-1552674605-db6ffd4facb5",
    "yoga": "photo-1544367567-0f2fcb009e0b",
    "startup pitch": "photo-1519389950473-47ba0277781c",
    "clean-up": "photo-1531206715517-5c0ba140b2b8",
    "music": "photo-1470229722913-7c0e2dbbafd3",
    "marathon": "photo-1461896836934-ffe607ba8211",
    "biennale": "photo-1579783902614-a3fb3927b6a5",
    "django": "photo-1516321318423-f06f85e504b3",
    "cultural festival": "photo-1508700115892-45ecd05ae2ad",
    "literature": "photo-1455390582262-044cdead277a",
    "photography": "photo-1452587925148-ce544e77e70d",
    "dasara": "photo-1492684223066-81342ee5ff30",
    "pottery": "photo-1565193298595-6d8e4b8a9a2d",
    "carnatic": "photo-1501386761578-eac5c94b800a",
    "football": "photo-1522778119026-d647f0596c20",
    "mindfulness": "photo-1506126613408-eca07ce68773",
    "data science": "photo-1516321318423-f06f85e504b3",
    "biryani": "photo-1517248135467-4c7edcad34c4",
    "pongal": "photo-1514525253161-7a46d19cd819",
    "comedy": "photo-1585699324551-f6c309eedeca",
    "startup weekend": "photo-1521737711867-e3b97375f902",
    "techfest": "photo-1519389950473-47ba0277781c",
    "durga puja": "photo-1492684223066-81342ee5ff30",
    "boat race": "photo-1500375592092-40eb2168fd21",
}


def unsplash_image(photo_id):
    return (
        f"https://images.unsplash.com/{photo_id}"
        "?w=800&auto=format&fit=crop&q=80"
    )


CATEGORY_IMAGE_MAP = {
    "workshops": "photo-1524178232363-1fb2b075b655",
    "music & concerts": "photo-1470229722913-7c0e2dbbafd3",
    "tech & startups": "photo-1519389950473-47ba0277781c",
    "festivals": "photo-1492684223066-81342ee5ff30",
    "community": "photo-1511632765486-a01980e01a18",
    "sports": "photo-1461896836934-ffe607ba8211",
    "wellness": "photo-1544367567-0f2fcb009e0b",
    "arts & culture": "photo-1500530855697-b586d89ba3ee",
    "college programmes": "photo-1523050854058-8df90110c9f1",
    "food & drink": "photo-1517248135467-4c7edcad34c4",
}

DEFAULT_IMAGE = unsplash_image("photo-1511578314322-379afb476865")


def get_category_image(event):

    # 1. Use uploaded poster if the file exists.
    if event.poster:
        try:
            if event.poster.storage.exists(event.poster.name):
                return event.poster.url
        except (OSError, ValueError):
            pass

    # 2. Match the event title.
    title = (event.title or "").lower().strip()

    for keyword, photo_id in EVENT_IMAGE_MAP.items():
        if keyword in title:
            return unsplash_image(photo_id)

    # 3. Match the event category.
    if event.category:
        category_name = event.category.name.lower().strip()

        if category_name in CATEGORY_IMAGE_MAP:
            return unsplash_image(CATEGORY_IMAGE_MAP[category_name])

    # 4. Default image.
    return DEFAULT_IMAGE