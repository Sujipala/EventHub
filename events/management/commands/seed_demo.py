"""
Populate the database with realistic DEMO data (categories, users, events with generated
posters, registrations, favorites).   Usage:  python manage.py seed_demo [--reset]

Demo accounts (password for all: Demo@12345):
    admin / organizer1 / organizer2 / organizer3 / user1 ... user12
Never use these credentials in production.
"""
import datetime as dt
import io
import random

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from PIL import Image, ImageDraw, ImageFont

from accounts.models import User
from events.models import Category, Event, Favorite
from notifications.services import notify
from registrations.models import Registration

PASSWORD = "Demo@12345"

CATEGORIES = [
    ("Music & Concerts", "bi-music-note-beamed", ((91, 75, 219), (255, 107, 87))),
    ("Festivals", "bi-balloon-heart", ((255, 140, 66), (233, 30, 99))),
    ("Workshops", "bi-tools", ((0, 150, 136), (63, 81, 181))),
    ("Sports", "bi-trophy", ((46, 125, 50), (0, 188, 212))),
    ("College Programmes", "bi-mortarboard", ((63, 81, 181), (156, 39, 176))),
    ("Food & Drink", "bi-cup-hot", ((239, 108, 0), (183, 28, 28))),
    ("Arts & Culture", "bi-palette", ((171, 71, 188), (255, 112, 67))),
    ("Community", "bi-people", ((0, 121, 107), (255, 193, 7))),
    ("Tech & Startups", "bi-cpu", ((13, 71, 161), (0, 229, 255))),
    ("Wellness", "bi-heart-pulse", ((38, 166, 154), (156, 204, 101))),
]

CITIES = [("Bengaluru", "Karnataka"), ("Mysuru", "Karnataka"), ("Mumbai", "Maharashtra"), ("Delhi", "Delhi"), ("Chennai", "Tamil Nadu"),
          ("Hyderabad", "Telangana"), ("Pune", "Maharashtra"), ("Kochi", "Kerala"), ("Jaipur", "Rajasthan"), ("Kolkata", "West Bengal")]

# (title, category, is_festival, venue, city index, days from today, duration days, capacity, free?, price, description)
EVENTS = [
    ("Mysuru Dasara Cultural Evenings", "Festivals", True, "Mysore Palace Grounds", 1, 12, 5, 800, True, 0, "Experience the grandeur of Dasara with classical music, dance recitals and a lamp-lit palace procession. Bring family and friends for five evenings of Karnataka's living heritage."),
    ("Bengaluru Indie Music Night", "Music & Concerts", False, "Phoenix Arena, Whitefield", 0, 6, 1, 300, False, 499, "Six emerging indie bands, one stage. Food trucks, craft beer and a late-night jam session with the artists."),
    ("Pongal & Harvest Mela", "Festivals", True, "Marina Grounds", 4, 20, 2, 600, True, 0, "A celebration of the harvest season with traditional kolam contests, folk performances, bullock-cart rides and a village-style food court."),
    ("Full-Stack Django Workshop", "Workshops", False, "Innovation Hub, Koramangala", 0, 9, 1, 60, False, 299, "A hands-on day building and deploying a real Django app. Bring a laptop - we cover models, auth, REST APIs and deployment."),
    ("Inter-College Football Cup", "Sports", False, "Kanteerava Stadium", 0, 15, 3, 500, True, 0, "Sixteen college teams, three days of knock-out football. Cheer for your campus and win exciting prizes."),
    ("Kochi Biennale Walk & Talk", "Arts & Culture", False, "Fort Kochi Heritage Square", 7, 8, 1, 120, True, 0, "A guided walk through contemporary installations, followed by an open conversation with participating artists."),
    ("Hyderabad Biryani Festival", "Food & Drink", True, "Necklace Road Food Plaza", 5, 18, 3, 1000, False, 150, "Forty kitchens, a hundred biryani styles. Live cooking demos and a family-friendly tasting trail."),
    ("Startup Pitch Friday", "Tech & Startups", False, "T-Hub Auditorium", 5, 4, 1, 150, True, 0, "Ten early-stage startups pitch to a panel of angel investors. Networking over chai after the pitches."),
    ("Sunrise Yoga at Cubbon Park", "Wellness", False, "Cubbon Park Bandstand", 0, 3, 1, 80, True, 0, "A calming 90-minute beginner-friendly yoga session led by certified instructors. Mats provided."),
    ("TechFest 2026 - IIT Madras Style", "College Programmes", False, "Engineering Auditorium", 4, 25, 3, 700, True, 0, "Hackathon, robotics arena, paper presentations and guest lectures from industry leaders. Open to students from all colleges."),
    ("Jaipur Literature Open Mic", "Arts & Culture", False, "Pink City Cafe", 8, 10, 1, 70, True, 0, "Poets, storytellers and stand-up writers take the mic. Sign up to perform or just come to listen."),
    ("Kolkata Durga Puja Pandal Trail", "Festivals", True, "North Kolkata Pandals", 9, 30, 4, 900, True, 0, "A curated evening trail across Kolkata's most imaginative pandals with a local heritage guide."),
    ("Mumbai Marathon Warm-up Run", "Sports", False, "Marine Drive", 2, 7, 1, 400, False, 199, "A 10K community run to prepare for the big marathon. Pacers for every speed, hydration stations and finisher medals."),
    ("Delhi Street Photography Walk", "Workshops", False, "Chandni Chowk", 3, 11, 1, 25, False, 399, "Learn composition, light and candid storytelling while exploring Old Delhi with a professional photographer."),
    ("Pune Startup Weekend", "Tech & Startups", False, "Co-Work Hub, Baner", 6, 22, 3, 120, False, 249, "Pitch an idea on Friday, build a team on Saturday and launch a prototype by Sunday evening."),
    ("Neighbourhood Clean-up Drive", "Community", False, "Lalbagh West Gate", 0, 5, 1, 200, True, 0, "Join your neighbours to clean up and plant saplings. Gloves, bags and refreshments provided."),
    ("Carnatic Classical Sandhya", "Music & Concerts", False, "Chowdiah Memorial Hall", 0, 14, 1, 350, False, 250, "An evening of Carnatic vocals and violin by acclaimed young artists."),
    ("Diwali Rangoli & Lights Fair", "Festivals", True, "Jayanagar Shopping Complex", 0, 40, 2, 500, True, 0, "Handmade diyas, rangoli competitions, sweets and a community lantern parade."),
    ("Data Science Bootcamp for Students", "College Programmes", False, "PES University Seminar Hall", 0, 17, 2, 90, True, 0, "Two days of Python, pandas and machine-learning basics with real datasets and a final mini-project."),
    ("Chennai Sunday Cycling Meetup", "Sports", False, "Besant Nagar Beach", 4, 2, 1, 100, True, 0, "A relaxed 25 km group ride along the coast. Helmets mandatory, snacks at the finish."),
    ("Weekend Pottery Studio", "Workshops", False, "Clay & Co, Indiranagar", 0, 13, 1, 15, False, 799, "Shape your first bowl on the wheel. All materials and firing included."),
    ("Kerala Boat Race Viewing Day", "Festivals", True, "Punnamada Lake, Alappuzha", 7, 35, 1, 400, False, 350, "Watch the legendary snake boats race across the backwaters with traditional drummers and local cuisine."),
    ("Stand-up Comedy Showcase", "Arts & Culture", False, "The Humming Tree", 0, 21, 1, 180, False, 399, "Five rising comedians, one unforgettable night."),
    ("Mindfulness & Journaling Circle", "Wellness", False, "Lotus Studio, HSR Layout", 0, 16, 1, 25, True, 0, "A gentle guided session on mindfulness and reflective journaling. Beginners welcome."),
    ("Old Event: Winter Craft Bazaar", "Community", False, "Town Hall Lawns", 2, -9, 2, 200, True, 0, "A past event kept in the data to demonstrate the 'past events' filter."),
]
PENDING = [("Rooftop Jazz Evening", "Music & Concerts", 0, 19, "Pending approval demo event - jazz trio on a Bengaluru rooftop."),
           ("Open Source Contribution Sprint", "Tech & Startups", 6, 23, "Pending approval demo event - first-time contributors are welcome.")]
REJECTED = [("Get Rich Quick Seminar", "Workshops", 3, 14, "Rejected demo event - promotional content.", "Promotional content that does not describe a real event.")]


def font(size):
    for path in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


def make_poster(title, colors, seed):
    """Procedurally generated gradient poster (no copyrighted images are used)."""
    rnd = random.Random(seed)
    w, h = 1280, 800
    (r1, g1, b1), (r2, g2, b2) = colors
    img = Image.new("RGB", (w, h))
    px = img.load()
    for y in range(h):
        for x in range(w):
            t = (x * 0.6 + y * 0.8) / (w * 0.6 + h * 0.8)
            px[x, y] = (int(r1 + (r2 - r1) * t), int(g1 + (g2 - g1) * t), int(b1 + (b2 - b1) * t))
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    for _ in range(9):
        r = rnd.randint(60, 260)
        x, y = rnd.randint(-40, w), rnd.randint(-40, h)
        d.ellipse([x, y, x + r, y + r], fill=(255, 255, 255, rnd.randint(18, 48)))
    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    d = ImageDraw.Draw(img)
    f = font(78)
    words, lines, line = title.split(), [], ""
    for wd in words:
        trial = f"{line} {wd}".strip()
        if d.textlength(trial, font=f) > w - 180:
            lines.append(line)
            line = wd
        else:
            line = trial
    lines.append(line)
    y = h // 2 - len(lines) * 50
    for ln in lines[:4]:
        d.text((92, y + 3), ln, font=f, fill=(0, 0, 0, 90))
        d.text((90, y), ln, font=f, fill="white")
        y += 100
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=82)
    return ContentFile(buf.getvalue(), name=f"poster-{seed}.jpg")


class Command(BaseCommand):
    help = "Seed the database with demo data."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete existing demo events, registrations and demo users first.")

    @transaction.atomic
    def handle(self, *args, **opts):
        rnd = random.Random(42)
        today = timezone.localdate()
        if opts["reset"]:
            Event.objects.all().delete()
            User.objects.filter(username__regex=r"^(organizer|user)\d+$").delete()
            User.objects.filter(username="admin").delete()

        cats = {}
        colors = {}
        for name, icon, cols in CATEGORIES:
            cats[name], _ = Category.objects.get_or_create(name=name, defaults={"icon": icon})
            colors[name] = cols

        admin, created = User.objects.get_or_create(username="admin", defaults={"email": "admin@eventhub.local", "first_name": "Site", "last_name": "Admin", "is_staff": True, "is_superuser": True, "city": "Bengaluru", "state": "Karnataka"})
        if created:
            admin.set_password(PASSWORD)
            admin.save()

        organizers = []
        names = [("Aarav", "Kapoor", "Kapoor Events Co."), ("Meera", "Nair", "Kerala Cultural Forum"), ("Rohan", "Gowda", "Campus Connect Club")]
        for i, (fn, ln, org) in enumerate(names, 1):
            u, created = User.objects.get_or_create(username=f"organizer{i}", defaults={"email": f"organizer{i}@eventhub.local", "first_name": fn, "last_name": ln, "role": User.Role.ORGANIZER, "organization_name": org, "city": CITIES[i % 3][0], "state": CITIES[i % 3][1], "phone": f"98450000{i:02d}"})
            if created:
                u.set_password(PASSWORD)
                u.save()
            organizers.append(u)

        users = []
        first_names = ["Ananya", "Vikram", "Priya", "Karthik", "Ishita", "Arjun", "Divya", "Rahul", "Sneha", "Manish", "Lakshmi", "Suresh"]
        for i, fn in enumerate(first_names, 1):
            city, state = CITIES[i % len(CITIES)] if i % 3 else ("Bengaluru", "Karnataka")
            u, created = User.objects.get_or_create(username=f"user{i}", defaults={"email": f"user{i}@eventhub.local", "first_name": fn, "last_name": "Demo", "city": city, "state": state})
            if created:
                u.set_password(PASSWORD)
                u.save()
            users.append(u)

        made = 0
        for idx, (title, cat, fest, venue, ci, offset, dur, cap, free, price, desc) in enumerate(EVENTS):
            if Event.objects.filter(title=title).exists():
                continue
            start = today + dt.timedelta(days=offset)
            city, state = CITIES[ci]
            ev = Event(
                title=title, description=desc, category=cats[cat], is_festival=fest, start_date=start, end_date=start + dt.timedelta(days=dur - 1),
                start_time=dt.time(rnd.choice([9, 10, 16, 17, 18, 19]), rnd.choice([0, 30])), end_time=dt.time(21, 0), venue=venue, city=city, state=state,
                organizer=organizers[idx % 3], contact_email=organizers[idx % 3].email, contact_phone="9845000000", capacity=cap, is_free=free, ticket_price=price,
                status=Event.Status.APPROVED, is_featured=idx in (0, 1, 2, 3, 6, 9),
            )
            ev.poster = make_poster(title, colors[cat], idx)
            ev.full_clean(exclude=["slug", "poster"]) if offset >= 0 else None
            ev.save()
            made += 1

        for title, cat, ci, offset, desc in PENDING:
            if not Event.objects.filter(title=title).exists():
                start = today + dt.timedelta(days=offset)
                ev = Event(title=title, description=desc, category=cats[cat], start_date=start, end_date=start, start_time=dt.time(19, 0), end_time=dt.time(22, 0), venue="Demo Venue", city=CITIES[ci][0], state=CITIES[ci][1], organizer=organizers[0], contact_email=organizers[0].email, capacity=100, status=Event.Status.PENDING)
                ev.poster = make_poster(title, colors[cat], 100 + ci)
                ev.save()
        for title, cat, ci, offset, desc, reason in REJECTED:
            if not Event.objects.filter(title=title).exists():
                start = today + dt.timedelta(days=offset)
                ev = Event(title=title, description=desc, category=cats[cat], start_date=start, end_date=start, start_time=dt.time(11, 0), end_time=dt.time(13, 0), venue="Demo Hall", city=CITIES[ci][0], state=CITIES[ci][1], organizer=organizers[1], contact_email=organizers[1].email, capacity=50, status=Event.Status.REJECTED, rejection_reason=reason)
                ev.save()

        # Registrations and favorites (skewed so "popular" and "trending" differ)
        approved = list(Event.objects.filter(status=Event.Status.APPROVED, end_date__gte=today))
        for ev in approved:
            weights = rnd.choice([1, 3, 5, 9, 12])
            for u in rnd.sample(users, k=min(weights, len(users))):
                if ev.organizer_id == u.id:
                    continue
                reg, created = Registration.objects.get_or_create(user=u, event=ev)
                if created:
                    Registration.objects.filter(pk=reg.pk).update(created_at=timezone.now() - dt.timedelta(days=rnd.randint(0, 20)))
            for u in rnd.sample(users, k=rnd.randint(0, 5)):
                Favorite.objects.get_or_create(user=u, event=ev)
        Registration.objects.filter(status="confirmed").first()
        # make one event nearly full to demo the capacity UI
        small = Event.objects.filter(title="Weekend Pottery Studio").first()
        if small:
            for u in users[: small.capacity - 1]:
                Registration.objects.get_or_create(user=u, event=small)

        notify(users[0], "Welcome to EventHub! This is a demo notification.", kind="info", link="/events/")
        self.stdout.write(self.style.SUCCESS(f"Seeded {made} new events. Demo password for every account: {PASSWORD}"))
