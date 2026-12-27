import json

from django.db.models import Prefetch
from django.http import HttpResponse, HttpResponseRedirect
from django.utils.decorators import method_decorator
from django.utils.http import http_date
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import conditional_page
from django.views.generic import CreateView, ListView

from bvdata.data.api_legacy.serializers import build_gastro, build_shopping
from bvdata.data.forms import GastroSubmitForm
from bvdata.data.mail import mail_new_submit
from bvdata.data.models import (
    BaseLocation,
    Image,
    LocationTypeChoices,
    PublishedJson,
    ReviewImage,
    Tag,
)


class GastroSubmitView(CreateView):
    model = BaseLocation
    template_name = "data/gastro-submit.html"
    form_class = GastroSubmitForm

    extra_context_data = {
        "page_name": "gastro-submit",
        "page_title": _("gastro submit"),
    }

    def get_context_data(self, **kwargs):
        return super(GastroSubmitView, self).get_context_data(
            **self.extra_context_data, **kwargs
        )

    def form_valid(self, form):
        form.save()
        submits = BaseLocation.objects.filter(is_submission=True).count()
        mail_new_submit(submits)
        return HttpResponseRedirect(
            "https://www.berlin-vegan.de/submit-danke-thank-you/"
        )


class ApiLocationsJsonMixin:
    location_type = None
    serializer = None

    def get_queryset(self):
        # Lists need a fixed order. Otherwise the same content could look changed.
        return (
            BaseLocation.objects.api_public()
            .alphabetical()
            .prefetch_related(
                Prefetch("tags", Tag.objects.order_by("pk")),
                "boolean_attributes",
                "positive_integer_attributes",
                "openinghours_set",
                "review",
                Prefetch("review__reviewimage_set", ReviewImage.objects.order_by("pk")),
                Prefetch("image_set", Image.objects.order_by("pk")),
            )
            .filter(type=self.location_type)
        )

    def get_serializer(self):
        return self.serializer

    @method_decorator(conditional_page)
    def get(self, request, *args, **kwargs):
        results = [
            self.serializer(location, request) for location in self.get_queryset()
        ]
        content = json.dumps(results, sort_keys=True)
        changed = PublishedJson.last_changed(self.location_type, content)
        # The app keeps its offline copy only if it gets this date, and asks with it
        # whether there is anything new.
        return HttpResponse(
            content,
            content_type="application/json",
            headers={"Last-Modified": http_date(changed.timestamp())},
        )


class ApiGastroLocationsJson(ApiLocationsJsonMixin, ListView):
    location_type = LocationTypeChoices.GASTRO
    serializer = staticmethod(build_gastro)


class ApiShoppingLocationsJson(ApiLocationsJsonMixin, ListView):
    location_type = LocationTypeChoices.SHOPPING
    serializer = staticmethod(build_shopping)
