from django import forms

from events.models import Event


class EventForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = (
            "title",
            "description",
            "category",
            "start_time",
            "end_time",
            "location",
            "capacity",
        )
        widgets = {
            "start_time": forms.DateTimeInput(
                attrs={"type": "datetime-local"},
                format="%Y-%m-%dT%H:%M",
            ),
            "end_time": forms.DateTimeInput(
                attrs={"type": "datetime-local"},
                format="%Y-%m-%dT%H:%M",
            ),
            "description": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        datetime_format = "%Y-%m-%dT%H:%M"
        self.fields["start_time"].input_formats = [datetime_format]
        self.fields["end_time"].input_formats = [datetime_format]
        for field in self.fields.values():
            if isinstance(field.widget, forms.Select):
                field.widget.attrs["class"] = "form-select"
            else:
                field.widget.attrs["class"] = "form-control"
        self.fields["title"].label = "عنوان رویداد"
        self.fields["description"].label = "توضیحات"
        self.fields["start_time"].label = "زمان شروع"
        self.fields["end_time"].label = "زمان پایان"
        self.fields["category"].label = "دسته‌بندی"
        self.fields["capacity"].label = "ظرفیت"
        self.fields["location"].label = "مکان"
        self.fields["title"].widget.attrs["placeholder"] = "عنوان رویداد را وارد کنید"
        self.fields["location"].widget.attrs["placeholder"] = "مکان برگزاری"
        for field_name in ("start_time", "end_time", "capacity"):
            self.fields[field_name].widget.attrs["dir"] = "ltr"

    def clean(self):
        cleaned_data = super().clean()
        start_time = cleaned_data.get("start_time")
        end_time = cleaned_data.get("end_time")
        if start_time is not None and end_time is not None:
            try:
                invalid_range = end_time <= start_time
            except TypeError:
                invalid_range = True
            if invalid_range:
                self.add_error("end_time", "زمان پایان باید پس از زمان شروع باشد.")
        return cleaned_data
