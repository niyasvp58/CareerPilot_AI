from django import template

register = template.Library()


@register.filter(name="add_class")
def add_class(field, css_class):
    """
    Re-renders a bound form field with an extra CSS class merged into its
    widget's existing attrs, without touching the field's name, id, value
    or validation. Used instead of a third-party package (e.g.
    django-widget-tweaks) so Phase 2 doesn't add a new dependency, and
    works uniformly across both our own forms and Django's/allauth's
    built-in ones (e.g. SetPasswordForm), which we don't own and can't
    edit widget attrs on directly.
    """
    existing = field.field.widget.attrs.get("class", "")
    merged = f"{existing} {css_class}".strip()
    return field.as_widget(attrs={**field.field.widget.attrs, "class": merged})
