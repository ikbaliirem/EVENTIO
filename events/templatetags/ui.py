"""Small helpers for rendering Django forms with Bootstrap classes (US13).

Only the look changes: the widget, its name and its value stay the same.
"""

from django import forms, template

register = template.Library()


def _bootstrap_class(widget):
    if isinstance(widget, (forms.CheckboxInput, forms.RadioSelect, forms.CheckboxSelectMultiple)):
        return "form-check-input"
    if isinstance(widget, (forms.Select, forms.SelectMultiple)):
        return "form-select"
    return "form-control"


@register.filter
def bs(field):
    """Render a bound field's widget with the matching Bootstrap class.

    Usage: {{ form.title|bs }}
    """
    widget = field.field.widget
    classes = [widget.attrs.get("class", ""), _bootstrap_class(widget)]
    if field.errors:
        classes.append("is-invalid")
    return field.as_widget(attrs={"class": " ".join(c for c in classes if c)})


@register.filter
def alert_class(message_tags):
    """Map Django message tags to Bootstrap alert colours ('error' -> 'danger')."""
    tags = (message_tags or "").split()
    if "error" in tags:
        return "danger"
    for tag in ("success", "warning", "info"):
        if tag in tags:
            return tag
    return "secondary"
