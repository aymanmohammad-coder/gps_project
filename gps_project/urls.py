from django.contrib import admin
from django.urls import path
from gps_api.views import GetInstallationOdometerAPIView, LiveGPSLocationAPI,ChangePasswordAPI, SetInstallationOdometerAPIView,UpdateUserLanguageAPI
from gps_api.views import AddGPSDeviceAPI,GetMyDevicesAPI,VehicleLicenseAPI
from gps_api.views import OilChangeRecordAPI, OilStatusAPI,CreateOrUpdatePinCodeView ,VerifyPinCodeView
from gps_api.views import UserProfileAPI,RegisterAPI, LoginAPI, LogoutAPI,VerifyOTPAPI,ForgetPasswordRequestAPI,ResetPasswordConfirmAPI
from gps_api.views import  traccar_webhook ,GPSAlarmLogListView,GPSAlarmLogDeviceListView,ChangeDevicePinAPIView
from gps_api.views import SyncTraccarTripsView, GPSTripListView,get_full_battery_status,get_device_battery_status,safe_engine_stop
from gps_api.views_sms import DeviceCallAlertsAPI,AccControlAPI,DeviceAllSettingsAPI,EngineControlSMSAPI,ToggleMicView,SetSosNumbersView,GetSosNumbersView
from gps_api.views import DeviceOdometerControlAPI,LiveGPSLocation_A_API,GPSDeviceDetailAPIView,DeleteGPSAlarmLogAPIView,ClearDeviceAlarmLogsView,get_device_odometer,reset_device_odometer
urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/auth/register/', RegisterAPI.as_view(), name='auth_register'),
    path('api/auth/verify-otp/', VerifyOTPAPI.as_view(), name='verify-otp'),
    path('api/auth/forget-password/', ForgetPasswordRequestAPI.as_view(), name='forget-password'),
    path('api/auth/reset-password-confirm/', ResetPasswordConfirmAPI.as_view(), name='reset-password-confirm'),
    path('api/auth/login/', LoginAPI.as_view(), name='auth_login'),
    path('api/auth/logout/', LogoutAPI.as_view(), name='auth_logout'),
    path('api/auth/change-password/', ChangePasswordAPI.as_view(),name='change_password'),
    path('api/auth/profile/', UserProfileAPI.as_view(), name='user_profile'),
    path('api/user/language/', UpdateUserLanguageAPI.as_view(), name='update-user-language'),
    # مسار الـ API الجديد الخاص بك
    path('api/gps/live/', LiveGPSLocationAPI.as_view(), name='live-gps-location'),
    path('api/gps/live-a/', LiveGPSLocation_A_API.as_view(), name='live-gps-location'),
    path('api/gps/devices/<int:pk>/odometer/', DeviceOdometerControlAPI.as_view(), name='device-odometer-control'),
    path('api/gps/add/', AddGPSDeviceAPI.as_view(), name='add_gps_device'),
     path('api/gps/devices/<int:pk>/', GPSDeviceDetailAPIView.as_view(), name='device-detail'),
    path('api/gps/my-devices/', GetMyDevicesAPI.as_view(), name='get-my-devices'),
    path('api/gps/settings/all/', DeviceAllSettingsAPI.as_view(), name='device-all-settings-crud'),
    path('api/gps/oil/change/', OilChangeRecordAPI.as_view(), name='record-oil-change'),
    path('api/gps/oil/status/', OilStatusAPI.as_view(), name='get-oil-status'),
    path('api/traccar/webhook/',traccar_webhook, name='traccar_webhook'),
    path('api/gps/vehicle-license/', VehicleLicenseAPI.as_view(), name='vehicle-license'),

    
    path('api/gps/<int:pk>/toggle-mic/', ToggleMicView.as_view(), name='toggle-mic'),
    path('api/gps/<int:pk>/set-sos/', SetSosNumbersView.as_view(), name='set-sos'),
    path('api/gps/<int:pk>/get-sos/', GetSosNumbersView.as_view(), name='get-sos'),

    path('api/gps/alarm-logs/', GPSAlarmLogListView.as_view(), name='gps-alarm-logs'),

    path('api/gps/alarm-logs/<int:pk>/delete/', DeleteGPSAlarmLogAPIView.as_view(), name='delete-alarm-log'),
    path('api/gps/alarm-logs/<int:device_id>/logs/clear/', ClearDeviceAlarmLogsView.as_view(), name='clear-device-logs',  ),
    path('api/devices/engine-control/', EngineControlSMSAPI.as_view(), name='engine_control_sms'),

     #/api/gps/alarm-logs/1/logs/clear/?event_type=sos
     #/api/gps/alarm-logs/1/logs/clear/
     #  "allowed_types": [
      #  "sos",
       # "overspeed",
        #"geofence",
        #"vibration"
    #]
    path('api/gps/devices/<int:device_id>/logs/', GPSAlarmLogDeviceListView.as_view(), name='gps-device-alarm-logs'),
    path('api/gps/<int:pk>/set-pin/', CreateOrUpdatePinCodeView.as_view(), name='set-gps-pin'),
    path('api/gps/<int:pk>/verify-pin/', VerifyPinCodeView.as_view(), name='verify-gps-pin'),
    path('api/gps/<int:device_id>/change-pin/', ChangeDevicePinAPIView.as_view(),name='change-device-pin'),
# رابط المزامنة والسحب التلقائي (POST)
    path('api/gps/devices/<int:device_id>/trips/sync/', SyncTraccarTripsView.as_view(), name='sync-traccar-trips'),
    path('api/gps/<int:device_id>/set-installation-odometer/',SetInstallationOdometerAPIView.as_view(), name='set-installation-odometer'),
    path('api/gps/<int:device_id>/installation-odometer/',GetInstallationOdometerAPIView.as_view(),name='get-installation-odometer'),
    # رابط العرض العادي للسجلات من قاعدة بياناتك (GET)
    path('api/gps/devices/<int:device_id>/trips/', GPSTripListView.as_view(), name='gps-device-trips'),
    path('api/device/<int:device_id>/battery/', get_device_battery_status, name='device_battery'),
    path('api/device/<int:device_id>/full_battery/', get_full_battery_status, name='device_full_battery'),
    path('api/devices/<int:device_id>/odometer/', get_device_odometer, name='get_device_odometer'),
    path('api/devices/<int:device_id>/odometer/reset/', reset_device_odometer, name='reset_device_odometer'),

    path('api/devices/<int:device_id>/trips/', GPSTripListView.as_view(), name='device_trips'),
    # مسار حذف رحلة واحدة محددة
    path('api/devices/<int:device_id>/trips/<int:trip_id>/', GPSTripListView.as_view(), name='delete_single_trip'),
     path('api/device/acc-control/', AccControlAPI.as_view(), name='acc-control'),

    path('api/device/call-alerts/', DeviceCallAlertsAPI.as_view(), name='device-call-alerts'),

     

]
  

    #Token bf1a6f59a1d9b3a2a09b887668c05e9e5aca88bf
#   key     AIzaSyDCdEIDkw__SjwIdfaChCbhCCG_AA-YmQc
# git status
#/  git add  gps_api/utils.py gps_api/views.py gps_api/views_sms.py gps_project/urls.py gps_api/models.py gps_api/serializers.py  gps_project/settings.py
# git commit -m " all update calls and sms commands1"
#git push origin main

#on Aws
#git pull origin main
#sudo systemctl restart gunicorn
#   sudo systemctl restart nginx


#add limted device 
# add fcm 
# python manage.py shell -c "from gps_api.models import GPSDevice; print(GPSDevice.objects.all().delete())"


#   869706066596387 
#   0992279487
#      Istartek_VT200_L
