from django.urls import path

from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.home, name="home"),
    # organizer
    path("organizer/", views.organizer_dashboard, name="organizer"),
    path("events/<slug:slug>/attendees/", views.attendees, name="attendees"),
    path("events/<slug:slug>/attendees.csv", views.export_attendees, name="export_attendees"),
    path("registrations/<int:pk>/attendance/", views.toggle_attendance, name="toggle_attendance"),
    path("registrations/<int:pk>/remove/", views.remove_registration, name="remove_registration"),
    # administrator
    path("overview/", views.admin_overview, name="admin_overview"),
    path("events/", views.admin_events, name="admin_events"),
    path("events/<slug:slug>/approve/", views.event_approve, name="event_approve"),
    path("events/<slug:slug>/reject/", views.event_reject, name="event_reject"),
    path("events/<slug:slug>/feature/", views.event_feature, name="event_feature"),
    path("users/", views.admin_users, name="admin_users"),
    path("users/<int:pk>/role/", views.user_role, name="user_role"),
    path("users/<int:pk>/toggle/", views.user_toggle, name="user_toggle"),
    path("categories/", views.admin_categories, name="admin_categories"),
    path("categories/new/", views.category_form, name="category_create"),
    path("categories/<int:pk>/edit/", views.category_form, name="category_edit"),
    path("categories/<int:pk>/delete/", views.category_delete, name="category_delete"),
    path("registrations/", views.admin_registrations, name="admin_registrations"),
]
