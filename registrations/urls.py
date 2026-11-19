from django.urls import path

from . import views

app_name = "registrations"

urlpatterns = [
    path("", views.my_registrations, name="mine"),
    path("event/<slug:slug>/register/", views.register, name="register"),
    path("event/<slug:slug>/cancel/", views.cancel, name="cancel"),
    path("ticket/<uuid:code>/", views.ticket, name="ticket"),
    path("ticket/<uuid:code>/qr.png", views.ticket_qr, name="ticket_qr"),
    path("checkin/<uuid:code>/", views.checkin, name="checkin"),
]
