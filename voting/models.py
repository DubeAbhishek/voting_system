from django.db import models
from django.contrib.auth.hashers import make_password, check_password as chk

class Voter(models.Model):
    voter_id = models.CharField(max_length=20, unique=True)
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=15)
    aadhar = models.CharField(max_length=20, unique=True)
    dob = models.DateField()
    password = models.CharField(max_length=255)
    face_image = models.ImageField(upload_to='faces/', blank=True, null=True)
    face_encoding = models.TextField(blank=True, null=True)
    barcode_image = models.ImageField(upload_to='barcodes/', blank=True, null=True)
    is_verified = models.BooleanField(default=False)
    has_voted = models.BooleanField(default=False)
    registered_at = models.DateTimeField(auto_now_add=True)

    def set_password(self, raw): self.password = make_password(raw)
    def check_password_voter(self, raw): return chk(raw, self.password)
    def __str__(self): return f"{self.full_name} ({self.voter_id})"

class Candidate(models.Model):
    name = models.CharField(max_length=150)
    party = models.CharField(max_length=150)
    symbol = models.CharField(max_length=20, default='★')
    photo = models.ImageField(upload_to='candidates/', blank=True, null=True)
    is_active = models.BooleanField(default=True)
    added_at = models.DateTimeField(auto_now_add=True)
    def __str__(self): return f"{self.name} — {self.party}"

class AdminUser(models.Model):
    username = models.CharField(max_length=50, unique=True)
    password = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    def set_password(self, raw): self.password = make_password(raw)
    def check_password_admin(self, raw): return chk(raw, self.password)
    def __str__(self): return self.username


class ElectionSettings(models.Model):
    results_declared = models.BooleanField(default=False)
    declared_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Election Settings"

    @classmethod
    def get(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj
