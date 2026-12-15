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
    ("College Programmes", "bi-mortarboard", ((63, 81, 181), (156, 39, 176))),
    ("Workshops", "bi-tools", ((0, 150, 136), (63, 81, 181))),
    ("Hackathons", "bi-cpu", ((13, 71, 161), (0, 229, 255))),
]

CITIES = [("Bengaluru", "Karnataka"), ("Mysuru", "Karnataka"), ("Mumbai", "Maharashtra"), ("Delhi", "Delhi"), ("Chennai", "Tamil Nadu"),
          ("Hyderabad", "Telangana"), ("Pune", "Maharashtra"), ("Kochi", "Kerala"), ("Jaipur", "Rajasthan"), ("Kolkata", "West Bengal")]

# (title, category, is_festival, venue, city index, days from today, duration days, capacity, free?, price, description)
EVENTS = [
    ("TechNova 2027", "College Programmes", False, "Main Auditorium, Nova Institute of Technology", 0, 7, 2, 500, True, 0, "A grand inter-college technical fest featuring coding, robotics, project exhibitions and technical competitions."),
    ("InnovateX Project Expo", "College Programmes", False, "Innovation Block, Silver Oak Engineering College", 1, 10, 1, 200, True, 0, "Students showcase innovative engineering projects, creative prototypes and real-world solutions."),
    ("CodeSprint 2027", "Hackathons", False, "Computer Science Block, Horizon College of Engineering", 0, 14, 1, 150, True, 0, "An exciting coding competition where students solve programming challenges and compete for prizes."),
    ("Campus Beats", "College Programmes", False, "Open Air Theatre, TechBridge University", 4, 18, 2, 800, True, 0, "A colourful college cultural festival featuring dance, music, drama and student performances."),
    ("RoboWar Challenge", "College Programmes", False, "Robotics Lab, Nova Institute of Technology", 0, 21, 1, 100, True, 0, "An inter-college robotics competition where teams demonstrate their robot-building skills."),
    ("AI Vision Workshop", "Workshops", False, "Seminar Hall, Silver Oak Engineering College", 1, 8, 1, 100, True, 0, "A beginner-friendly workshop covering artificial intelligence, machine learning and practical applications."),
    ("WebCraft Workshop", "Workshops", False, "Computer Lab, Horizon College of Engineering", 0, 12, 1, 80, True, 0, "Learn HTML, CSS, JavaScript and the basics of building modern websites."),
    ("Circuit Clash", "College Programmes", False, "Electronics Block, TechBridge University", 4, 24, 1, 120, True, 0, "An electronics competition featuring circuit design, debugging and technical challenges."),
    ("Youth Parliament", "College Programmes", False, "Main Hall, Nova Institute of Technology", 3, 16, 1, 200, True, 0, "A student debate and parliamentary simulation competition."),
    ("DesignVerse UI/UX Contest", "College Programmes", False, "Design Studio, Silver Oak Engineering College", 6, 19, 1, 100, True, 0, "Create innovative user interfaces and demonstrate your creative design skills."),
    ("HackFusion 24-Hour Hackathon", "Hackathons", False, "Innovation Centre, Horizon College of Engineering", 0, 25, 2, 250, True, 0, "Build innovative software solutions in a 24-hour inter-college hackathon."),
    ("CodeStorm 48-Hour Hackathon", "Hackathons", False, "Tech Park, TechBridge University", 4, 30, 2, 300, True, 0, "A 48-hour coding marathon where students develop solutions to real-world problems."),
    ("GreenTech Hack", "Hackathons", False, "Innovation Hub, Nova Institute of Technology", 0, 35, 2, 180, True, 0, "Develop technology-based solutions for environmental protection and sustainability."),
    ("HealthTech Challenge", "Hackathons", False, "Research Centre, Silver Oak Engineering College", 1, 28, 2, 150, True, 0, "Create innovative technology solutions for healthcare and medical challenges."),
    ("FinTech Spark", "Hackathons", False, "Business Innovation Centre, Horizon College of Engineering", 0, 32, 2, 200, True, 0, "Build creative financial technology applications and compete with student teams."),
    ("AI Buildathon", "Hackathons", False, "AI Research Lab, TechBridge University", 4, 40, 2, 250, True, 0, "Develop AI-powered applications using machine learning and modern AI tools."),
    ("Smart India Student Challenge", "College Programmes", False, "Main Auditorium, Nova Institute of Technology", 0, 42, 2, 400, True, 0, "A student innovation competition focused on solving everyday problems through technology."),
    ("AppForge Mobile App Contest", "College Programmes", False, "Computer Science Block, Silver Oak Engineering College", 1, 45, 1, 120, True, 0, "Design and present useful mobile applications for real-world needs."),
    ("CyberQuest Security Challenge", "College Programmes", False, "Cybersecurity Lab, Horizon College of Engineering", 0, 38, 1, 100, True, 0, "Test your cybersecurity knowledge through ethical hacking and security challenges."),
    ("Startup Ignite", "College Programmes", False, "Innovation Auditorium, TechBridge University", 4, 50, 1, 200, True, 0, "Present startup ideas, business models and innovative solutions to a judging panel."),
]
PENDING = [
    ("Open Source Contribution Sprint", "Hackathons", 0, 23, "A student hackathon welcoming beginners to open-source contributions."),
    ("Campus Innovation Workshop", "Workshops", 1, 27, "A workshop for students to explore creative technology projects."),
]
REJECTED = [
    ("Unverified Coding Competition", "Hackathons", 3, 14, "A demo event awaiting proper verification.", "Incomplete event information."),
]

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
