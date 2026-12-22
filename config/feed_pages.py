"""Paging for feeds shown newest first: "the ones older than this one"."""

from django.db.models import Q


def before_param(request):
    """The id in `?before=`; None when it is missing or not a usable number."""
    raw = request.query_params.get('before', '')
    if not (raw.isascii() and raw.isdigit()) or len(raw) > 18:
        return None
    return int(raw)


def older_than(queryset, model, before):
    """Rows after the one with id `before` in a `-created_at, -id` feed. The
    row may be gone by now; ids then stand in for dates."""
    created_at = (
        model.objects.filter(pk=before).values_list('created_at', flat=True).first()
    )
    if created_at is None:
        return queryset.filter(pk__lt=before)
    return queryset.filter(
        Q(created_at__lt=created_at) | Q(created_at=created_at, pk__lt=before)
    )
