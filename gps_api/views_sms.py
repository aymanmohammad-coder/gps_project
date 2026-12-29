# views.py
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.authentication import TokenAuthentication
from django.shortcuts import get_object_or_404
from gps_api.models import GPSDevice
from django.http import JsonResponse
import requests
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from django.conf import settings
# استيراد الموديل والدالة العامة
from gps_api.models import GPSDevice ,EmergencyNumbers # تأكد من مسار الموديل الصحيح لديك
from gps_api.utils import send_textbee_sms

# Serializer للتأكد من صحة المدخلات في الـ JSON Body
class MicModeSerializer(serializers.Serializer):
    mode = serializers.ChoiceField(
        choices=['monitor', 'tracker'], 
        error_messages={'invalid_choice': "الحالة المرسلة غير مدعومة. يرجى إرسال 'monitor' أو 'tracker'"}
    )
class ToggleMicView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        device = get_object_or_404(GPSDevice, pk=pk, user=request.user)
        mode = str(request.data.get("mode", "")).strip().lower()

        if mode not in ["monitor", "tracker"]:
            return Response(
                {"error": "يرجى إرسال monitor أو tracker"},
                status=status.HTTP_400_BAD_REQUEST
            )

        device_model = str(getattr(device, "model", "")).strip()

        # ---------------------------------------------------------
        # 1. جهاز Copon_303F (يرسل monitor أو tracker مباشرة فقط)
        # ---------------------------------------------------------
        if device_model == "Copon_303F":
            success, data, code = dispatch_device_command(device, mode)
            if success:
                return Response({
                    "success": True,
                    "message": f"تم إرسال أمر {mode} بنجاح إلى ({device.name})",
                    **data
                }, status=code)
            return Response({"success": False, "error": data}, status=code)

        # ---------------------------------------------------------
        # 2. جهاز Istartek_VT200_L
        # ---------------------------------------------------------
        elif device_model == "Istartek_VT200_L":
            emergency_obj = EmergencyNumbers.objects.filter(device=device).first()
            if not emergency_obj:
                return Response(
                    {"error": "لا توجد أرقام طوارئ (SOS) مسجلة لهذا الجهاز"},
                    status=status.HTTP_400_BAD_REQUEST
                )

            sos_numbers = [
                num.strip() for num in [
                    emergency_obj.sos_number_1,
                    emergency_obj.sos_number_2,
                    emergency_obj.sos_number_3
                ] if num and num.strip()
            ]

            if not sos_numbers:
                return Response(
                    {"error": "يرجى إضافة رقم طوارئ واحد على الأقل"},
                    status=status.HTTP_400_BAD_REQUEST
                )

            # في حال تفعيل التنصت (monitor): نحفظ الأرقام أولاً بـ 201 ثم نفعل التنصت 202 لكل رقم
            if mode == "monitor":
                phones_str = ",".join(sos_numbers)
                dispatch_device_command(device, "sos_set", phones=phones_str)

            # إرسال أمر monitor (0000,202,index,1,1) أو tracker (0000,202,index,3,1) لكل رقم محفوظ
            last_data = {}
            last_code = status.HTTP_200_OK
            any_success = False

            for idx in range(1, len(sos_numbers) + 1):
                success, data, code = dispatch_device_command(device, mode, index=idx)
                if success:
                    any_success = True
                    last_data = data
                    last_code = code

            if any_success:
                return Response({
                    "success": True,
                    "message": f"تم إرسال أمر {mode} بنجاح إلى ({device.name})",
                    **last_data
                }, status=last_code)

            return Response({"success": False, "error": "فشل إرسال الأمر للجهاز"}, status=status.HTTP_502_BAD_GATEWAY)

        return Response(
            {"error": f"نوع الجهاز ({device_model}) غير مدعوم لهذه العملية"},
            status=status.HTTP_400_BAD_REQUEST
        )

from .utils import dispatch_device_command
class ToggleMicView_12_29(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        device = get_object_or_404(GPSDevice, pk=pk, user=request.user)
        mode = str(request.data.get("mode", "")).strip().lower()

        if mode not in ["monitor", "tracker"]:
            return Response({"error": "يرجى إرسال monitor أو tracker"}, status=status.HTTP_400_BAD_REQUEST)

        success, data, code = dispatch_device_command(device, mode)
        if success:
            return Response({
                "success": True,
                "message": f"تم إرسال أمر {mode} بنجاح إلى ({device.name})",
                **data
            }, status=code)
        return Response({"success": False, "error": data}, status=code)



import time
from .utils import dispatch_device_command, format_syrian_phone
from .models import GPSDevice, SpeedSettings, VibrationSettings, GeofenceSettings


class DeviceAllSettingsAPI(APIView):
    """
    API موحد لإدارة الجداول الثلاثة (السرعة، الاهتزاز، السياج الجغرافي بما فيه المضلع الحر) + إرسال أوامر SMS الفعلية للجهازين
    """
    authentication_classes = [TokenAuthentication]
    permission_classes = [IsAuthenticated]

    def _get_user_device(self, user, device_id):
        try:
            return GPSDevice.objects.get(user=user, id=device_id)
        except GPSDevice.DoesNotExist:
            return None

    # 1. جلب الإعدادات (GET)
    def get(self, request):
        device_id = request.query_params.get('device_id')
        if not device_id:
            return Response({"error": "حقل 'device_id' مطلوب في الرابط"}, status=status.HTTP_400_BAD_REQUEST)

        device = self._get_user_device(request.user, device_id)
        if not device:
            return Response({"error": "الجهاز غير موجود أو غير مصرح لك بالوصول إليه"}, status=status.HTTP_403_FORBIDDEN)

        speed = SpeedSettings.objects.filter(device=device).first()
        vibration = VibrationSettings.objects.filter(device=device).first()
        geofence_setting = GeofenceSettings.objects.filter(device=device).first()

        return Response({
            "device_id": device.id,
            "device_name": device.name,
            "device_model": device.model,
            "acc_settings": {
                "is_active": device.acc_alert_active
            },
            "speed_settings": {
                "max_speed": speed.max_speed if speed else 120.0,
                "is_active": speed.is_active if speed else False
            },
            "vibration_settings": {
                "max_vibration": vibration.max_vibration if vibration else 5,
                "is_active": vibration.is_active if vibration else False
            },
            "geofence_settings": {
                "geofence_type": geofence_setting.geofence_type if geofence_setting else "circle",
                "geofence_active": geofence_setting.is_active if geofence_setting else False,
                "center_latitude": geofence_setting.center_latitude if geofence_setting else None,
                "center_longitude": geofence_setting.center_longitude if geofence_setting else None,
                "max_geofence_radius": geofence_setting.max_radius if geofence_setting else None,
                "ne_latitude": geofence_setting.ne_latitude if geofence_setting else None,
                "ne_longitude": geofence_setting.ne_longitude if geofence_setting else None,
                "sw_latitude": geofence_setting.sw_latitude if geofence_setting else None,
                "sw_longitude": geofence_setting.sw_longitude if geofence_setting else None,
                "geometry": {
                    "type": "Polygon",
                    "coordinates": geofence_setting.polygon_coordinates
                } if (geofence_setting and geofence_setting.polygon_coordinates) else None,
            }
        }, status=status.HTTP_200_OK)

    # 2. حفظ الإعدادات محلياً + إرسال أوامر التفعيل/الإلغاء للجهاز عبر SMS (POST)
    def post(self, request):
        device_id = request.data.get('device_id')
        if not device_id:
            return Response({"error": "حقل 'device_id' مطلوب في جسم الطلب"}, status=status.HTTP_400_BAD_REQUEST)

        device = self._get_user_device(request.user, device_id)
        if not device:
            return Response({"error": "الجهاز غير موجود أو غير مصرح لك بإدارته"}, status=status.HTTP_403_FORBIDDEN)

        max_speed = request.data.get('max_speed')
        max_vibration = request.data.get('max_vibration')
        speed_active = str(request.data.get('speed_active', True)).lower() in ['true', '1']
        vibration_active = str(request.data.get('vibration_active', True)).lower() in ['true', '1']

        geofence_type = request.data.get('geofence_type')
        max_geofence_radius = request.data.get('max_geofence_radius')
        center_lat = request.data.get('center_latitude')
        center_lng = request.data.get('center_longitude')
        ne_lat = request.data.get('ne_latitude')
        ne_lng = request.data.get('ne_longitude')
        sw_lat = request.data.get('sw_latitude')
        sw_lng = request.data.get('sw_longitude')
        geofence_active = str(request.data.get('geofence_active', True)).lower() in ['true', '1']

        # استخراج إحداثيات المضلع الحر (GeoJSON Polygon)
        geometry = request.data.get('geometry')
        polygon_coords = None
        if isinstance(geometry, dict) and geometry.get('type') == 'Polygon':
            polygon_coords = geometry.get('coordinates')

        sms_logs = []

        # أ) تحديث تنبيه المحرك (ACC) وإرسال أمر SMS للجهاز فقط إذا تم إرسال الحقل في الطلب
        if 'acc_active' in request.data:
            acc_active = str(request.data.get('acc_active')).lower() in ['true', '1']
            device.acc_alert_active = acc_active
            device.save(update_fields=['acc_alert_active'])

            if acc_active:
                ok, res, _ = dispatch_device_command(device, "acc_on")
            else:
                ok, res, _ = dispatch_device_command(device, "acc_off")
            sms_logs.append({"setting": "acc", "active": acc_active, "success": ok, "detail": res})
            time.sleep(1.2)

        # ب) تحديث السرعة وإرسال أمر SMS للجهاز
        if max_speed is not None:
            speed_val = int(float(max_speed))
            SpeedSettings.objects.update_or_create(
                device=device,
                defaults={'max_speed': speed_val, 'is_active': speed_active}
            )
            if speed_active:
                ok, res, _ = dispatch_device_command(device, "speed_on", speed=speed_val)
            else:
                ok, res, _ = dispatch_device_command(device, "speed_off")
            sms_logs.append({"setting": "speed", "active": speed_active, "success": ok, "detail": res})
            time.sleep(1.2)

        # ج) تحديث الاهتزاز الفوري (131) + إنذار السحب (132)
        if max_vibration is not None or 'vibration_active' in request.data:
            vib_obj = VibrationSettings.objects.filter(device=device).first()
            vib_val = int(float(max_vibration)) if max_vibration is not None else int(vib_obj.max_vibration if vib_obj else 5)

            VibrationSettings.objects.update_or_create(
                device=device,
                defaults={'max_vibration': vib_val, 'is_active': vibration_active}
            )

            shock_cmd = "shock_on" if vibration_active else "shock_off"
            ok, res, _ = dispatch_device_command(device, shock_cmd)
            sms_logs.append({"setting": "vibration", "active": vibration_active, "success": ok, "detail": res})
            time.sleep(1.2)

            if device.model == "Istartek_VT200_L":
                tow_cmd = "tow_on" if vibration_active else "tow_off"
                ok_tow, res_tow, _ = dispatch_device_command(device, tow_cmd)
                sms_logs.append({"setting": "tow_alarm", "active": vibration_active, "success": ok_tow, "detail": res_tow})
                time.sleep(1.2)

        # د) تحديث النطاق الجغرافي (دائرة / مستطيل / مضلع حر) وإرسال أمر SMS عند الحاجة
        if any([geofence_type, max_geofence_radius, center_lat, center_lng, ne_lat, sw_lat, polygon_coords]) or 'geofence_active' in request.data:
            geofence_defaults = {'is_active': geofence_active}
            if geofence_type is not None:        geofence_defaults['geofence_type'] = geofence_type
            if max_geofence_radius is not None:  geofence_defaults['max_radius'] = max_geofence_radius
            if center_lat is not None:           geofence_defaults['center_latitude'] = center_lat
            if center_lng is not None:           geofence_defaults['center_longitude'] = center_lng
            if ne_lat is not None:               geofence_defaults['ne_latitude'] = ne_lat
            if ne_lng is not None:               geofence_defaults['ne_longitude'] = ne_lng
            if sw_lat is not None:               geofence_defaults['sw_latitude'] = sw_lat
            if sw_lng is not None:               geofence_defaults['sw_longitude'] = sw_lng
            if polygon_coords is not None:       geofence_defaults['polygon_coordinates'] = polygon_coords

            geo_obj, _ = GeofenceSettings.objects.update_or_create(
                device=device,
                defaults=geofence_defaults
            )

            if geofence_active:
                # إرسال SMS للجهاز فقط في حال الدائرة أو المستطيل (لأن المضلعات الحرة تُفحص في السيرفر)
                if geo_obj.geofence_type != "freehand_polygon":
                    radius_val = int(float(geo_obj.max_radius or 200))
                    if device.model == "Istartek_VT200_L" and geo_obj.center_latitude and geo_obj.center_longitude:
                        ok, res, _ = dispatch_device_command(
                            device, "geofence_on",
                            radius=radius_val,
                            lat=geo_obj.center_latitude,
                            lon=geo_obj.center_longitude
                        )
                    else:
                        ok, res, _ = dispatch_device_command(device, "geofence_on", radius=radius_val)
                    sms_logs.append({"setting": "geofence", "active": geofence_active, "success": ok, "detail": res})
            else:
                ok, res, _ = dispatch_device_command(device, "geofence_off")
                sms_logs.append({"setting": "geofence", "active": geofence_active, "success": ok, "detail": res})

        # هـ) في حال جهاز iStartek وتم تفعيل أي من التنبيهات، نؤكد تفعيل الاتصال لأرقام الطوارئ المسجلة
        if device.model == "Istartek_VT200_L" and any([speed_active, vibration_active, geofence_active]):
            emergency_obj = EmergencyNumbers.objects.filter(device=device).first()
            if emergency_obj:
                saved_nums = [emergency_obj.sos_number_1, emergency_obj.sos_number_2, emergency_obj.sos_number_3]
                for idx, num in enumerate(saved_nums, start=1):
                    if num:
                        time.sleep(1.2)
                        cmd_key = f"enable_call_alerts_{idx}"
                        ok_call, res_call, _ = dispatch_device_command(device, cmd_key)
                        sms_logs.append({"setting": f"istartek_call_alert_{idx}", "success": ok_call, "detail": res_call})

        return Response({
            "success": True,
            "message": "تم حفظ الإعدادات وإرسال أوامر التفعيل للجهاز بنجاح.",
            "device_id": device.id,
            "device_model": device.model,
            "sms_execution_logs": sms_logs
        }, status=status.HTTP_200_OK)

import time

class SetSosNumbersView(APIView):
    """
    تعيين أرقام الطوارئ عبر SMS وحفظها محلياً، مع تفعيل الاتصال التلقائي والـ SMS لـ iStartek
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        device = get_object_or_404(GPSDevice, pk=pk, user=request.user)
        
        num1 = request.data.get("sos1")
        num2 = request.data.get("sos2")
        num3 = request.data.get("sos3")
        
        # تنظيف وتنسيق الأرقام المتوفرة فقط مع الحفاظ على ترتيبها (1، 2، 3)
        raw_numbers = [format_syrian_phone(n) for n in [num1, num2, num3] if n]
        if not raw_numbers:
            return Response(
                {"error": "يجب إدخال رقم طوارئ واحد على الأقل"}, 
                status=status.HTTP_400_BAD_REQUEST
            )

        executed_commands = []
        success_sent_count = 0

        # 1. في حال جهاز iStartek: إرسال الأرقام + تفعيل الاتصال والرسائل لكل رقم تم إدخاله
        if device.model == "Istartek_VT200_L":
            phones_to_set = raw_numbers[:3]
            phones_str = ",".join(phones_to_set)
            
            # الخطوة أ: حفظ أرقام الطوارئ في شريحة الجهاز
            ok, res, _ = dispatch_device_command(device, "sos_set", phones=phones_str)
            executed_commands.append({"command": "sos_set", "success": ok, "detail": res})
            
            if ok:
                success_sent_count += 1
                # الخطوة ب: تفعيل الاتصال الهاتفي ورسائل SMS لكل رقم حسب ترتيبه (1, 2, 3)
                for index in range(1, len(phones_to_set) + 1):
                    time.sleep(1.5)
                    # تفعيل الاتصال الهاتفي (SOS، السرعة، السياج، الاهتزاز)
                    call_cmd_key = f"enable_call_alerts_{index}"
                    ok_call, res_call, _ = dispatch_device_command(device, call_cmd_key)
                    executed_commands.append({"command": call_cmd_key, "success": ok_call, "detail": res_call})
                    
                    time.sleep(1.5)
                    # تفعيل رسائل SMS لنفس الأحداث
                    sms_cmd_key = f"enable_sms_alerts_{index}"
                    ok_sms, res_sms, _ = dispatch_device_command(device, sms_cmd_key)
                    executed_commands.append({"command": sms_cmd_key, "success": ok_sms, "detail": res_sms})

        # 2. في حال جهاز Coban: إرسال كل رقم بأمر مستقل (تفعيل تنبيهات SMS الافتراضية)
        elif device.model == "Copon_303F":
            for phone in raw_numbers[:3]:
                ok, res, _ = dispatch_device_command(device, "sos_set", phone=phone)
                executed_commands.append({"command": f"sos_set ({phone})", "success": ok, "detail": res})
                if ok:
                    success_sent_count += 1
                time.sleep(1.5)
        else:
            return Response(
                {"error": f"نوع الجهاز ({device.model}) غير مدعوم."}, 
                status=status.HTTP_400_BAD_REQUEST
            )

        if success_sent_count == 0:
            return Response(
                {"error": "فشل إرسال رسائل الأوامر بالكامل عبر بوابة Textbee", "details": executed_commands}, 
                status=status.HTTP_502_BAD_GATEWAY
            )
            
        # حفظ وتحديث البيانات محلياً في جدول EmergencyNumbers
        emergency_obj, _ = EmergencyNumbers.objects.update_or_create(
            device=device,
            defaults={
                "sos_number_1": num1 if num1 else None,
                "sos_number_2": num2 if num2 else None,
                "sos_number_3": num3 if num3 else None,
            }
        )
        
        return Response({
            "success": True,
            "message": "تم ضبط أرقام الطوارئ وتفعيل الاتصال والرسائل لجميع التنبيهات بنجاح.",
            "device_name": device.name,
            "device_model": device.model,
            "executed_commands": executed_commands,
            "saved_locally": {
                "sos_number_1": emergency_obj.sos_number_1,
                "sos_number_2": emergency_obj.sos_number_2,
                "sos_number_3": emergency_obj.sos_number_3,
            }
        }, status=status.HTTP_200_OK)


# 2. كلاس جلب أرقام الطوارئ المخزنة في الموديل الجديد
class GetSosNumbersView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        try:
            device = GPSDevice.objects.get(pk=pk, user=request.user)
        except GPSDevice.DoesNotExist:
            return Response(
                {"error": "الجهاز غير موجود أو لا تملك صلاحية الوصول إليه"}, 
                status=status.HTTP_404_NOT_FOUND
            )
        
        try:
            # جلب السجل المرتبط بالجهاز عبر الـ related_name المكتوب في الموديل
            emergency_info = device.emergency_numbers
            sos_numbers = {
                "sos1": emergency_info.sos_number_1,
                "sos2": emergency_info.sos_number_2,
                "sos3": emergency_info.sos_number_3,
                "updated_at": emergency_info.updated_at.strftime("%Y-%m-%d %H:%M:%S")
            }
        except EmergencyNumbers.DoesNotExist:
            # في حال لم يتم تعيين أرقام طوارئ لهذا الجهاز من قبل
            sos_numbers = {
                "sos1": None,
                "sos2": None,
                "sos3": None,
                "updated_at": None
            }
            
        return Response({
            "success": True,
            "device_name": device.name,
            "imei": device.imei,
            "sos_numbers": sos_numbers
        }, status=status.HTTP_200_OK)

###############################
from django.contrib.auth.hashers import  check_password


class AccControlAPI(APIView):
    """
    API لزر التحكم في قطع ووصل ACC (محرك/كهرباء السيارة) عن بعد
    """
    authentication_classes = [TokenAuthentication]
    permission_classes = [IsAuthenticated]

    # 1. جلب حالة الزر الحالية عند فتح الشاشة في التطبيق
    def get(self, request):
        device_id = request.query_params.get('device_id')
        if not device_id:
            return Response({"error": "حقل 'device_id' مطلوب"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            device = GPSDevice.objects.get(id=device_id, user=request.user)
        except GPSDevice.DoesNotExist:
            return Response({"error": "الجهاز غير موجود أو غير مصرح لك به"}, status=status.HTTP_403_FORBIDDEN)

        return Response({
            "device_id": device.id,
            "device_name": device.name,
            "is_acc_cut": device.is_acc_cut,  # True: مقطوع | False: موصول
            "status_text": "مقطوع" if device.is_acc_cut else "موصول"
        }, status=status.HTTP_200_OK)

    # 2. تنفيذ أمر القطع (cut) أو الوصل (connect) عند ضغط الزر
    def post(self, request):
        device_id = request.data.get('device_id')
        action = str(request.data.get('action', '')).strip().lower()  # 'cut' أو 'connect'

        if not device_id or action not in ['cut', 'connect']:
            return Response({
                "error": "يرجى إرسال 'device_id' وتحديد 'action' إما 'cut' (قطع) أو 'connect' (وصل)."
            }, status=status.HTTP_400_BAD_REQUEST)

        try:
            device = GPSDevice.objects.get(id=device_id, user=request.user)
        except GPSDevice.DoesNotExist:
            return Response({"error": "الجهاز غير موجود أو غير مصرح لك بالتحكم به"}, status=status.HTTP_403_FORBIDDEN)

        # ربط الأكشن بمفاتيح الأوامر الموجودة في DEVICE_SMS_COMMANDS بملف utils.py
        command_key = "stop" if action == "cut" else "resume"

        success, result, http_code = dispatch_device_command(device, command_key)

        if not success:
            return Response({
                "success": False,
                "error": "فشل إرسال أمر الـ SMS إلى شريحة الجهاز.",
                "detail": result
            }, status=http_code)

        # تحديث الحالة في قاعدة البيانات
        device.is_acc_cut = (action == "cut")
        device.save(update_fields=['is_acc_cut'])

        return Response({
            "success": True,
            "message": "تم إرسال أمر قطع ACC بنجاح." if device.is_acc_cut else "تم إرسال أمر وصل ACC بنجاح.",
            "device_id": device.id,
            "action": action,
            "is_acc_cut": device.is_acc_cut,
            "gateway_detail": result
        }, status=status.HTTP_200_OK)

class EngineControlAPI(APIView):
    """
    API للتحكم في فصل (إيقاف) ووصل (تشغيل) محرك السيارة عن بعد عبر SMS
    """
    authentication_classes = [TokenAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request):
        device_id = request.data.get('device_id')
        action = str(request.data.get('action', '')).strip().lower()  # القيم المتوقعة: 'stop' أو 'resume'

        if not device_id or action not in ['stop', 'resume']:
            return Response({
                "error": "يرجى إرسال 'device_id' وتحديد 'action' إما 'stop' (لفصل المحرك) أو 'resume' (لوصل المحرك)."
            }, status=status.HTTP_400_BAD_REQUEST)

        try:
            device = GPSDevice.objects.get(id=device_id, user=request.user)
        except GPSDevice.DoesNotExist:
            return Response({
                "error": "الجهاز غير موجود أو غير مصرح لك بالتحكم به."
            }, status=status.HTTP_403_FORBIDDEN)

        # إرسال الأمر عبر دالة dispatch_device_command الموجودة في utils.py
        # مفاتيح الأوامر 'stop' و 'resume' معرفة مسبقاً لكل من Copon_303F و Istartek_VT200_L
        success, result, http_code = dispatch_device_command(device, action)

        if not success:
            return Response({
                "success": False,
                "error": "فشل إرسال أمر التحكم إلى شريحة الجهاز.",
                "detail": result
            }, status=http_code)

        # تحديث حالة المحرك في قاعدة البيانات
        is_stopped = (action == 'stop')
        device.is_engine_stopped = is_stopped
        device.save(update_fields=['is_engine_stopped'])

        message_ar = "تم إرسال أمر فصل (إيقاف) المحرك بنجاح." if is_stopped else "تم إرسال أمر وصل (إعادة تشغيل) المحرك بنجاح."

        return Response({
            "success": True,
            "message": message_ar,
            "device_id": device.id,
            "device_name": device.name,
            "action": action,
            "is_engine_stopped": device.is_engine_stopped,
            "gateway_detail": result
        }, status=status.HTTP_200_OK)

class EngineControlSMSAPI(APIView):
    """
    API آمن لإيقاف وتشغيل المحرك عبر SMS مع التحقق من رمز PIN وفحص السرعة الحالية من Traccar
    """
    authentication_classes = [TokenAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request):
        device_id = request.data.get('device_id')
        action = str(request.data.get('action', '')).strip().lower()  # 'stop' أو 'resume'
        pin_code = str(request.data.get('pin_code', '')).strip()

        if not device_id or action not in ['stop', 'resume']:
            return Response(
                {"error": "يرجى إرسال 'device_id' وتحديد 'action' بقيمة 'stop' أو 'resume'."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # 1. جلب الجهاز والتأكد من ملكيته للمستخدم
               # 1. جلب الجهاز والتأكد من ملكيته للمستخدم
        device = get_object_or_404(GPSDevice, id=device_id, user=request.user)
# tme8 c7ts
        # 2. التحقق من وجود رمز الأمان ومطابقته
        if not device.pin_code:
            return Response(
                {"error": "لم يتم تعيين رمز أمان (PIN) لهذا الجهاز بعد. يرجى إعداده أولاً."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if not pin_code:
            return Response(
                {"error": "يرجى إدخال رمز الأمان (pin_code) لتنفيذ هذه العملية."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # التحقق الفعلي من صحة الرمز المدخل
        is_valid_pin = check_password(pin_code, device.pin_code) or (pin_code == device.pin_code)
        if not is_valid_pin:
            return Response(
                {"error": "رمز الأمان (PIN) غير صحيح."},
                status=status.HTTP_403_FORBIDDEN
            )


        # 3. فحص الأمان: منع إيقاف المحرك إذا كانت سرعة السيارة أكبر من 20 كم/ساعة
        if action == 'stop':
            base_url = settings.TRACCAR_SERVER_URL.rstrip('/')
            traccar_url = f"{base_url}/api/positions"
            auth_credentials = (settings.TRACCAR_USER, settings.TRACCAR_PASSWORD)

            try:
                pos_res = requests.get(
                    traccar_url,
                    auth=auth_credentials,
                    params={'deviceId': device.traccar_id},
                    timeout=5.0
                )
                if pos_res.status_code == 200 and pos_res.json():
                    latest_pos = pos_res.json()[-1]
                    # Traccar يعيد السرعة بالعقدة (Knots)، نضرب في 1.852 للتحويل إلى كم/ساعة
                    speed_knots = latest_pos.get('speed', 0.0)
                    speed_kmh = round(speed_knots * 1.852, 1)

                    if speed_kmh > 20.0:
                        return Response({
                            "error": f"لا يمكن إيقاف المحرك حفاظاً على السلامة؛ سرعة المركبة الحالية ({speed_kmh} كم/س) تتجاوز الحد المسموح (20 كم/س).",
                            "current_speed_kmh": speed_kmh
                        }, status=status.HTTP_400_BAD_REQUEST)
            except requests.exceptions.RequestException:
                # في حال تعذر الاتصال بـ Traccar مؤقتاً، نرفض الإيقاف احتياطاً أو نكمل حسب سياستك
                return Response(
                    {"error": "تعذر التحقق من سرعة المركبة الحالية من السيرفر، يرجى المحاولة بعد قليل."},
                    status=status.HTTP_503_SERVICE_UNAVAILABLE
                )

        # 4. التحقق من رقم الشريحة وتنسيقه
        if not device.phone_number:
            return Response(
                {"error": "لا يوجد رقم شريحة مسجل لهذا الجهاز."},
                status=status.HTTP_400_BAD_REQUEST
            )

        phone = device.phone_number.strip()
        if phone.startswith('09'):
            phone = '+963' + phone[1:]
        elif not phone.startswith('+'):
            phone = '+' + phone

        # 5. اختيار الكود المناسب لموديل الجهاز
        commands_map = {
            'Copon_303F': {
                'stop': 'stop123456',
                'resume': 'resume123456',
            },
            'Istartek_VT200_L': {
                'stop': '0000,900,1,1',
                'resume': '0000,900,1,0',
            }
        }

        device_commands = commands_map.get(device.model)
        if not device_commands:
            return Response(
                {"error": f"نوع الجهاز ({device.model}) غير مدعوم."},
                status=status.HTTP_400_BAD_REQUEST
            )

        sms_command = device_commands[action]

        # 6. إرسال الرسالة النصية عبر Textbee
        success, result = send_textbee_sms([phone], sms_command)

        if success:
            action_ar = "إيقاف المحرك" if action == "stop" else "تشغيل المحرك"
            return Response({
                "status": "success",
                "message": f"تم إرسال أمر {action_ar} بنجاح إلى ({device.name})",
                "sent_to": phone,
                "command": sms_command,
                "gateway_response": result
            }, status=status.HTTP_200_OK)
        else:
            return Response({
                "error": "فشل إرسال رسالة التحكم عبر بوابة SMS",
                "details": result
            }, status=status.HTTP_502_BAD_GATEWAY)


import time
from .models import GPSDevice
from .utils import dispatch_device_command

class DeviceCallAlertsAPI(APIView):
    """
    API مستقل لتفعيل أو إيقاف الاتصال الهاتفي بأرقام SOS
    """
    authentication_classes = [TokenAuthentication]
    permission_classes = [IsAuthenticated]

    def _to_bool(self, val):
        if isinstance(val, bool):
            return val
        return str(val).strip().lower() in ['true', '1', 'yes']

    def post(self, request):
        device_id = request.data.get('device_id')
        if not device_id or 'enable' not in request.data:
            return Response({"error": "حقلا 'device_id' و 'enable' مطلوبان"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            device = GPSDevice.objects.get(user=request.user, id=device_id)
        except GPSDevice.DoesNotExist:
            return Response({"error": "الجهاز غير موجود"}, status=status.HTTP_403_FORBIDDEN)

        if device.model != "Istartek_VT200_L":
            return Response({"error": "هذا الطراز لا يدعم الاتصال التلقائي."}, status=status.HTTP_400_BAD_REQUEST)

        emergency = getattr(device, 'emergency_numbers', None)
        sos_slots = []
        if emergency:
            if emergency.sos_number_1: sos_slots.append((1, emergency.sos_number_1))
            if emergency.sos_number_2: sos_slots.append((2, emergency.sos_number_2))
            if emergency.sos_number_3: sos_slots.append((3, emergency.sos_number_3))

        if not sos_slots:
            return Response({"error": "يرجى إضافة رقم طوارئ واحد على الأقل أولاً."}, status=status.HTTP_400_BAD_REQUEST)

        enable = self._to_bool(request.data.get('enable'))
        sms_results = []
        all_succeeded = True

        # 1. عند التفعيل: تفعيل توليد الأحداث (22, 25, 34, 35) أولاً
        if enable:
            ok_ev, res_ev, _ = dispatch_device_command(device, "enable_events_gprs")
            sms_results.append({"step": "enable_events", "success": ok_ev, "detail": res_ev})
            if not ok_ev:
                all_succeeded = False
            time.sleep(1.2)

        # 2. تفعيل أو إيقاف الاتصال لكل رقم مسجل
        for index, (slot_num, phone) in enumerate(sos_slots):
            cmd_key = f"enable_call_alerts_{slot_num}" if enable else f"disable_call_alerts_{slot_num}"
            ok, res, _ = dispatch_device_command(device, cmd_key)
            if not ok:
                all_succeeded = False

            sms_results.append({"slot": slot_num, "phone": phone, "success": ok, "detail": res})
            if index < len(sos_slots) - 1:
                time.sleep(1.2)

        return Response({
            "message": "تم تنفيذ العملية بنجاح",
            "call_alerts_active": enable,
            "results": sms_results
        }, status=status.HTTP_200_OK if all_succeeded else status.HTTP_207_MULTI_STATUS)
