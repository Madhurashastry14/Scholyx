from django.db import transaction
from django.db.models.signals import m2m_changed, post_save, post_delete
from django.dispatch import receiver

from .embeddings import RELATIONS, worker, refresh
from .models import Scholarship


def schedule(ids=None):
    transaction.on_commit(lambda: worker.submit(refresh, ids))


@receiver(post_save, sender=Scholarship)
def changed(instance, raw, **kwargs):
    if not raw:
        schedule([instance.pk])


def relation(instance, action, reverse, pk_set, **kwargs):
    if action.startswith("post_"):
        schedule(pk_set if reverse else [instance.pk])


def option_changed(created=False, **kwargs):
    if not created:
        schedule()


for key in RELATIONS:
    field = Scholarship._meta.get_field(key)
    m2m_changed.connect(relation, sender=field.remote_field.through)
    post_save.connect(option_changed, sender=field.related_model)
    post_delete.connect(option_changed, sender=field.related_model)
