from django.db import models
from uuid import uuid4
from django.db import models
from django.db.models.signals import pre_save, post_delete
from django.dispatch import receiver
from tinymce.models import HTMLField
from main import models as main_models
from django.conf import settings

class Resume(models.Model):
    def filepath(instance, filename):
        prefix = f"{instance.pk}" if instance.pk else f"{uuid4().hex}"
        return f"resumes/{prefix}/{filename}"

    name = models.CharField(max_length=100)
    file = models.FileField(upload_to=filepath, null=True, blank=True)
    file_url = models.URLField(max_length=500, null=True, blank=True)
    status = models.BooleanField(default=True)

    def __str__(self):
        return self.name

    def delete(self, *args, **kwargs):
        if settings.PRODUCTION:
            fields_to_delete = ['file_url']
            main_models.Configuration.delete_files_from_supabase(self, fields_to_delete)
        else:
            fields_to_delete = ['file']
            main_models.Configuration.delete_file_from_local(Resume, fields_to_delete)
        super().delete(*args, **kwargs)

    def save(self, *args, **kwargs):
        fields_to_upload = [('file', 'resumes', 'file_url')]
        if settings.PRODUCTION:
            main_models.Configuration.upload_files_to_supabase(self, fields_to_upload)
            main_models.Configuration.delete_unused_files_from_supabase(self, Resume, fields_to_upload)
        else:
            main_models.Configuration.delete_unused_files_from_local(self, Resume, fields_to_upload)
        super().save(*args, **kwargs)

# Delete file on model delete (covers other deletion paths and ensures cleanup)
@receiver(post_delete, sender=Resume)
def delete_file_on_delete(sender, instance, **kwargs):
    if instance.file:
        try:
            instance.file.delete(save=False)
        except Exception:
            pass


# Delete old file when replacing with a new file
@receiver(pre_save, sender=Resume)
def delete_old_file_on_change(sender, instance, **kwargs):
    if not instance.pk:
        return
    try:
        old = sender.objects.get(pk=instance.pk)
    except sender.DoesNotExist:
        return
    old_file = old.file
    new_file = instance.file
    if old_file and old_file != new_file:
        try:
            old_file.delete(save=False)
        except Exception:
            pass

class EmailTemplate(models.Model):
    subject = models.CharField(max_length=200)
    body = HTMLField()
    status = models.BooleanField(default=True)

    def __str__(self):
        return self.subject

class BulkJobAppliedLog(models.Model):
    applied_at = models.DateTimeField(auto_now_add=True)
    total_applications = models.PositiveIntegerField(null=True, blank=True)
    successful_applications = models.PositiveIntegerField(null=True, blank=True)
    failed_applications = models.PositiveIntegerField(null=True, blank=True)
    all_recievers = models.JSONField(null=True, blank=True, default=dict)
    sender_email = models.EmailField(max_length=254, null=True, blank=True)
    # Tracking Fields
    job_id = models.CharField(max_length=100, unique=True, null=True)
    is_completed = models.BooleanField(default=False)
    current_index = models.IntegerField(default=0)
    last_processed_email = models.EmailField(null=True, blank=True)

    def __str__(self):
        return f"Bulk Application on {self.applied_at.strftime('%Y-%m-%d %H:%M:%S')}"