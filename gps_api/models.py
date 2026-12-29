from django.db import models
from django.contrib.auth.models import User  # استيراد موديل المستخدمين الافتراضي لـ Django
from datetime import timedelta
from django.utils import timezone
from django.conf import settings
from django.db.models import Sum
def get_default_expiration():
    return timezone.now() + timedelta(days=180)



class UserProfile(models.Model):
    LANGUAGE_CHOICES = [
        ('ar', 'العربية'),
        ('en', 'English'),
        ('tr', 'Türkçe'),
    ]
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    language = models.CharField(max_length=5, choices=LANGUAGE_CHOICES, default='ar')
    mobile_num = models.CharField(max_length=20, unique=True)
    otp_code = models.CharField(max_length=6, blank=True, null=True)
    otp_created_at = models.DateTimeField(blank=True, null=True)

    def is_otp_valid(self):
        # صلاحية الكود 10 دقائق مثلاً
        if not self.otp_created_at:
            return False
        return timezone.now() <= self.otp_created_at + timedelta(minutes=10)

    def __str__(self):
        return f"{self.user.username} - {self.mobile_num}"

class GPSDevice(models.Model):
    # ربط الجهاز بالمستخدم الحالي (المستخدم يمكنه امتلاك عدة أجهزة)
    user = models.ForeignKey(
        User, 
        on_delete=models.CASCADE,        # حذف الأجهزة تلقائياً في حال حذف حساب المستخدم لحماية الخصوصية
        related_name="gps_devices"       # يتيح جلب أجهزة المستخدم عبر user.gps_devices.all()
    )
    name = models.CharField(max_length=100)
    imei = models.CharField(max_length=15, unique=True)
    traccar_id = models.IntegerField(unique=True)  # لتخزين الـ ID القادم من Traccar
    model = models.CharField(max_length=50, blank=True, null=True)
    phone_number = models.CharField(max_length=20, blank=True, null=True)
    expiration_date = models.DateTimeField(default=get_default_expiration, verbose_name="expiration date")
    pin_code = models.CharField(max_length=128, blank=True, null=True)
    is_acc_cut = models.BooleanField(default=False, help_text="True = المحرك مقطوع، False = المحرك موصول")
    acc_alert_active = models.BooleanField(default=True, help_text="تفعيل أو إلغاء تنبيه تشغيل/إطفاء المحرك ACC")
    is_engine_stopped = models.BooleanField(default=False, help_text="حالة إيقاف المحرك عن بعد")
   

# قراءة عداد السيارة عند تركيب جهاز GPS
    installation_odometer = models.DecimalField( max_digits=12,decimal_places=2, default=0, help_text="قراءة عداد السيارة بالكيلومتر عند تركيب جهاز GPS")
    odometer_installation_date = models.DateTimeField( null=True,blank=True,help_text="تاريخ تسجيل قراءة العداد عند تركيب الجهاز" )
    created_at = models.DateTimeField(auto_now_add=True)
    @property
    def days_left(self):
        if self.expiration_date:
            now = timezone.now()
            if self.expiration_date > now:
                # طرح التواريخ يعطي كائن timedelta، نأخذ منه الأيام .days
                return (self.expiration_date - now).days
            return 0  # إذا انتهت الصلاحية يعيد 0
        return None  # في حال لم يكن هناك تاريخ أصلاً
    def __str__(self):
        return f"{self.name} - ({self.user.username})"



from django.db import models
from django.utils import timezone

class VehicleLicense(models.Model):
    device = models.OneToOneField(
        GPSDevice, 
        on_delete=models.CASCADE, 
        related_name="VehicleLicense_setting"
    )
    plate_number = models.CharField(max_length=50, blank=True, null=True, verbose_name="رقم اللوحة")
    license_expiry_date = models.DateField(verbose_name="تاريخ انتهاء الرخصة")
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def days_remaining(self):
        today = timezone.now().date()
        return (self.license_expiry_date - today).days

    @property
    def license_status(self):
        days = self.days_remaining
        if days < 0:
            return "expired"       # منتهية
        elif days <= 30:
            return "expiring_soon" # قاربت على الانتهاء
        return "valid"             # سارية المفعول

    def __str__(self):
        return f"{self.device} - Expires: {self.license_expiry_date}"

# 1. جدول إعدادات تنبيه السرعة الزائدة
class SpeedSettings(models.Model):
    device = models.OneToOneField(GPSDevice, on_delete=models.CASCADE, related_name="speed_setting")
    max_speed = models.FloatField(default=120.0) # كم/ساعة
    is_active = models.BooleanField(default=True)  # تفعيل أو إيقاف التنبيه
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"سرعة: {self.device.name} ({self.max_speed} كم/س)"

# 2. جدول إعدادات تنبيه الاهتزاز والصدمات
class VibrationSettings(models.Model):
    device = models.OneToOneField(GPSDevice, on_delete=models.CASCADE, related_name="vibration_setting")
    max_vibration = models.IntegerField(default=5) # مستوى الحساسية من 1 إلى 10 مثلاً
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"اهتزاز: {self.device.name} (مستوى {self.max_vibration})"

# 3. جدول إعدادات السياج والنطاق الجغرافي
class GeofenceSettings(models.Model):
    GEOFENCE_TYPES = [
        ('circle', 'Circle'),
        ('polygon', 'Rectangle'),
        ('freehand_polygon', 'Freehand Polygon'),
    ]

    device = models.OneToOneField(GPSDevice, on_delete=models.CASCADE, related_name='geofence_settings')
    is_active = models.BooleanField(default=True)
    
    # 1. نوع النطاق
    geofence_type = models.CharField(max_length=20, choices=GEOFENCE_TYPES, default='circle')
    
    # 2. إحداثيات الدائرة
    center_latitude = models.FloatField(null=True, blank=True)
    center_longitude = models.FloatField(null=True, blank=True)
    max_radius = models.FloatField(null=True, blank=True)
    
    # 3. إحداثيات المستطيل
    ne_latitude = models.FloatField(null=True, blank=True)
    ne_longitude = models.FloatField(null=True, blank=True)
    sw_latitude = models.FloatField(null=True, blank=True)
    sw_longitude = models.FloatField(null=True, blank=True)
    
    # 4. إحداثيات المضلع الحر
    polygon_coordinates = models.JSONField(null=True, blank=True)
    
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Geofence ({self.geofence_type}) - {self.device.name}"


class EmergencyNumbers(models.Model):
    device = models.OneToOneField(
        GPSDevice, 
        on_delete=models.CASCADE, 
        related_name="emergency_numbers",
        verbose_name="الجهاز"
    )
    # تخصيص 3 حقول مستقلة لأرقام الطوارئ
    sos_number_1 = models.CharField(max_length=20, blank=True, null=True, verbose_name="رقم الطوارئ الأول")
    sos_number_2 = models.CharField(max_length=20, blank=True, null=True, verbose_name="رقم الطوارئ الثاني")
    sos_number_3 = models.CharField(max_length=20, blank=True, null=True, verbose_name="رقم الطوارئ الثالث")
    
    updated_at = models.DateTimeField(auto_now=True, verbose_name="تاريخ التحديث")

    class Meta:
        verbose_name = "أرقام الطوارئ للجهاز"
        verbose_name_plural = "أرقام الطوارئ للأجهزة"

    def __str__(self):
        return f"أرقام طوارئ: {self.device.name}"

class OilChangeSettings(models.Model):
    """إعدادات تذكير تغيير الزيت لكل جهاز"""
    device = models.OneToOneField(GPSDevice, on_delete=models.CASCADE, related_name="oil_setting")
    oil_interval_km = models.FloatField(default=5000.0, verbose_name="المسافة الدورية لتغيير الزيت (كم)")
    warn_before_km = models.FloatField(default=500.0, verbose_name="مسافة التحذير المسبق (كم)")
    last_change_odometer = models.FloatField(default=0.0, verbose_name="قراءة العداد عند آخر تغيير (كم)")
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"إعدادات زيت: {self.device.name}"


class OilChangeLog(models.Model):
    """سجل توثيق عمليات تغيير الزيت الفعلي"""
    device = models.ForeignKey(GPSDevice, on_delete=models.CASCADE, related_name="oil_logs")
    oil_type = models.CharField(max_length=100, verbose_name="نوع الزيت / الشركة المصنعة")
    filter_changed = models.BooleanField(default=False, verbose_name="تم تغيير المصفاة (الفلتر)")
    current_odometer = models.FloatField(verbose_name="قراءة العداد الحالية أثناء التغيير (كم)")
    notes = models.TextField(blank=True, null=True, verbose_name="ملاحظات إضافية")
    changed_at = models.DateTimeField(auto_now_add=True, verbose_name="تاريخ ووقت العملية")

    def __str__(self):
        return f"تغيير زيت لـ {self.device.name} عند {self.current_odometer} كم"



class UserDeviceToken(models.Model):
    # ربط الهاتف بالمستخدم المسجل في النظام
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="fcm_tokens")
    # الرمز الفريد للجهاز القادم من الـ Firebase بمشروع الموبايل
    fcm_token = models.CharField(max_length=500, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} - Token"


from django.db import models
from django.contrib.auth import get_user_model

User = get_user_model()

class GPSAlarmLog(models.Model):
    ALARM_TYPES = [
        ('sos', 'نداء استغاثة طوارئ'),
        ('overspeed', 'تجاوز السرعة'),
        ('geofence', 'خروج/دخول النطاق'),
        ('vibration', 'اهتزاز أو تلاعب'),
    ]

    device = models.ForeignKey('GPSDevice', on_delete=models.CASCADE, related_name='alarm_logs')
    event_type = models.CharField(max_length=50, choices=ALARM_TYPES)
    title = models.CharField(max_length=200)
    body = models.TextField()
    
    # حقول إضافية لتحديد حالة الـ SOS
    called_sos_number = models.CharField(max_length=20, blank=True, null=True, help_text="رقم الطوارئ الذي تم الاتصال به حالياً")
    current_speed = models.FloatField(default=0.0)
    
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at'] # عرض الأحدث أولاً

    def __str__(self):
        return f"{self.device.name} - {self.get_event_type_display()} - {self.created_at.strftime('%Y-%m-%d %H:%M')}"




class GPSTrip(models.Model):
    device = models.ForeignKey(
        GPSDevice,
        on_delete=models.CASCADE,
        related_name='trips'
    )

    # نقطة البداية والنهاية
    start_lat = models.FloatField()
    start_lon = models.FloatField()
    end_lat = models.FloatField()
    end_lon = models.FloatField()

    # التوقيت والمسافة
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    distance = models.FloatField(help_text="المسافة بالكيلومتر")
    duration = models.IntegerField(help_text="مدة الرحلة بالثواني")

    # السرعات
    max_speed = models.FloatField(
        default=0.0,
        help_text="أقصى سرعة في الرحلة (كم/س)"
    )

    average_speed = models.FloatField(
        default=0.0,
        help_text="متوسط السرعة في الرحلة (كم/س)"
    )

    # منع التكرار
    trip_signature = models.CharField(
        max_length=100,
        unique=True,
        db_index=True
    )

    created_at = models.DateTimeField(auto_now_add=True)


from django.db import models
from django.db.models import Sum, Max
from django.utils import timezone

class OdometerResetLog(models.Model):
    RESET_TYPES = (
        ('current', 'تصفير الرحلة الحالية -> الكلية'),
        ('total', 'تصفير الإحصائيات الكلية -> النهائية'),
    )
    device = models.ForeignKey('GPSDevice', on_delete=models.CASCADE, related_name='reset_logs')
    reset_type = models.CharField(max_length=20, choices=RESET_TYPES, default='total')
    archived_distance = models.FloatField(default=0.0)      # المسافة التي تم تصفيرها وترحيلها
    archived_duration = models.IntegerField(default=0)      # المدة بالثواني
    archived_avg_speed = models.FloatField(default=0.0)     # متوسط السرعة
    archived_max_speed = models.FloatField(default=0.0)     # أقصى سرعة مسجلة في تلك الفترة
    reset_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.device.name} [{self.reset_type}] - {self.archived_distance} km at {self.reset_at}"


class DeviceOdometer(models.Model):
    device = models.OneToOneField('GPSDevice', on_delete=models.CASCADE, related_name='odometer')

    # 1. بيانات الرحلة الحالية الجارية الآن (تتحدث لحظياً مع حركة السيارة وتُصفّر بزر "تصفير الحالية")
    current_distance = models.FloatField(default=0.0, help_text="مسافة الرحلة الحالية غير المصفرة (كم)")
    current_duration = models.IntegerField(default=0, help_text="مدة الرحلة الحالية بالثواني")
    current_max_speed = models.FloatField(default=0.0, help_text="أقصى سرعة في الرحلة الحالية (كم/س)")
    last_traccar_total_distance = models.FloatField(null=True, blank=True, help_text="آخر قراءة totalDistance بالمتر من Traccar")
    last_position_time = models.DateTimeField(null=True, blank=True)

    # 2. الإحصائيات الكلية (تستقبل القيم عند تصفير الحالية، وتُصفّر بزر "تصفير الكلية")
    archived_distance = models.FloatField(default=0.0, help_text="المسافة المجمعة في الكلية (كم)")
    archived_duration = models.IntegerField(default=0, help_text="المدة المجمعة في الكلية بالثواني")
    max_speed_record = models.FloatField(default=0.0, help_text="الرقم القياسي لأقصى سرعة في الكلية")

    # 3. الإحصائيات النهائية الدائمة (تستقبل القيم عند تصفير الكلية - لا يمكن تصفيرها أبداً)
    lifetime_distance = models.FloatField(default=0.0, help_text="المسافة النهائية منذ تركيب الجهاز (كم)")
    lifetime_duration = models.IntegerField(default=0, help_text="المدة النهائية بالثواني")
    lifetime_max_speed = models.FloatField(default=0.0, help_text="الرقم القياسي النهائي للسرعة")

    last_reset_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    def get_all_stats(self):
        """إرجاع المستويات الثلاثة + عداد السيارة الحقيقي"""
        # 1. الحالية (المخزنة لحظياً + أي رحلات جديدة مسجلة إن وجدت)
        curr_dist = round(self.current_distance, 2)
        curr_dur = self.current_duration
        curr_avg = round((curr_dist / (curr_dur / 3600)), 1) if curr_dur > 0 else 0.0
        curr_max = round(self.current_max_speed, 1)

        # 2. الكلية اللحظية (المؤرشفة + الحالية)
        tot_dist = round(self.archived_distance + curr_dist, 2)
        tot_dur = self.archived_duration + curr_dur
        tot_avg = round((tot_dist / (tot_dur / 3600)), 1) if tot_dur > 0 else 0.0
        tot_max = round(max(self.max_speed_record, curr_max), 1)

        # 3. النهائية الدائمة (النهائية المخزنة + الكلية اللحظية)
        life_dist = round(self.lifetime_distance + tot_dist, 2)
        life_dur = self.lifetime_duration + tot_dur
        life_avg = round((life_dist / (life_dur / 3600)), 1) if life_dur > 0 else 0.0
        life_max = round(max(self.lifetime_max_speed, tot_max), 1)

        # 4. عداد السيارة الفعلي (قراءة التركيب + المسافة النهائية المقطوعة بالجهاز)
        vehicle_real_odometer = round(float(self.device.installation_odometer) + life_dist, 2)

        return {
            "vehicle_odometer": {
                "installation_odometer": float(self.device.installation_odometer),
                "current_vehicle_odometer": vehicle_real_odometer,
            },
            "current_trip": {
                "max_speed": curr_max,
                "avg_speed": curr_avg,
                "distance": curr_dist,
                "duration_seconds": curr_dur,
            },
            "total_stats": {
                "max_speed": tot_max,
                "avg_speed": tot_avg,
                "distance": tot_dist,
                "duration_seconds": tot_dur,
            },
            "final_lifetime_stats": {
                "max_speed": life_max,
                "avg_speed": life_avg,
                "distance": life_dist,
                "duration_seconds": life_dur,
            }
        }
