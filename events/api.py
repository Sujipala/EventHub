"""Read-only public JSON API (Django REST Framework)."""
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .filters import filter_events
from .models import Category, Event


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ("id", "name", "slug", "icon", "description")


class EventSerializer(serializers.ModelSerializer):
    category = CategorySerializer(read_only=True)
    organizer = serializers.CharField(source="organizer.organizer_name", read_only=True)
    spots_left = serializers.IntegerField(read_only=True)
    registered_count = serializers.IntegerField(read_only=True)
    poster = serializers.SerializerMethodField()
    url = serializers.SerializerMethodField()

    class Meta:
        model = Event
        fields = (
            "id", "slug", "title", "description", "category", "is_festival", "poster", "url",
            "start_date", "end_date", "start_time", "end_time", "venue", "city", "state",
            "organizer", "contact_email", "capacity", "registered_count", "spots_left",
            "is_free", "ticket_price", "status",
        )

    def get_poster(self, obj):
        request = self.context.get("request")
        return request.build_absolute_uri(obj.poster.url) if obj.poster and request else (obj.poster.url if obj.poster else None)

    def get_url(self, obj):
        request = self.context.get("request")
        return request.build_absolute_uri(obj.get_absolute_url()) if request else obj.get_absolute_url()


class EventViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /api/events/?q=&location=&category=&city=&date=&when=&sort=&past=1"""

    serializer_class = EventSerializer
    lookup_field = "slug"

    def get_queryset(self):
        qs = Event.objects.published().select_related("category", "organizer").with_counts()
        if self.action == "list":
            qs = filter_events(qs, self.request.query_params)
        return qs

    @action(detail=False)
    def trending(self, request):
        qs = Event.objects.published().upcoming().select_related("category", "organizer").trending()[:6]
        return Response(self.get_serializer(qs, many=True).data)


class CategoryViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = CategorySerializer
    queryset = Category.objects.filter(is_active=True)
    pagination_class = None
