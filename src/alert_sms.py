
import time


def ticks_diff(a, b):
    if hasattr(time, "ticks_diff"):
        return time.ticks_diff(a, b)
    return a - b


ALARM_NAMES = {
    "TEMP_HIGH": "温度过高",
    "TEMP_LOW": "温度过低",
    "HUM_HIGH": "湿度过高",
    "HUM_LOW": "湿度过低",
    "LIGHT_HIGH": "光照过强",
    "LIGHT_LOW": "光照不足",
    "SOIL_DRY": "土壤过干",
    "SOIL_WET": "土壤过湿",
    "CO2_HIGH": "CO2过高",
    "CO2_LOW": "CO2过低",
    "TVOC_HIGH": "TVOC过高",
    "TVOC_LOW": "TVOC过低",
    "MOTION": "设备倾斜",
    "SHAKE": "剧烈震动",
}


class SmsAlertManager:

    def __init__(self, config, sms_cls=None, ticks=None):
        self.config = config
        self.sms_cls = sms_cls
        self.ticks = ticks or self._ticks_ms
        self.last_sent = -self._cooldown_ms()

    def maybe_send(self, alarm_state, data):
        if not getattr(self.config, "ENABLE_SMS", False):
            return False
        if int(alarm_state.get("level_code", 0)) != 2:
            return False

        now = self.ticks()
        if ticks_diff(now, self.last_sent) < self._cooldown_ms():
            return False

        message = self._build_message(alarm_state, data)
        if self._send(message):
            self.last_sent = now
            return True
        return False

    def _send(self, message):
        phone = getattr(self.config, "SMS_PHONE", "")
        if not phone:
            print("SMS phone empty")
            return False

        sms_obj = None
        try:
            sms_cls = self.sms_cls
            if sms_cls is None:
                from quectel import SMS
                sms_cls = SMS
            sms_obj = sms_cls()
            ret = sms_obj.send(phone, message)
            print("SMS L2 sent:", ret)
            return ret is not False
        except Exception as exc:
            print("SMS L2 failed:", repr(exc))
            return False
        finally:
            if sms_obj is not None:
                try:
                    sms_obj.deinit()
                except Exception:
                    pass

    def _build_message(self, alarm_state, data):
        alarm_list = alarm_state.get("alarms", [])
        alarms = ",".join(self._alarm_text(name) for name in alarm_list) or "未知异常"
        device_name = getattr(self.config, "SMS_DEVICE_NAME", getattr(self.config, "DEVICE_ID", "DEVICE"))
        parts = [
            "{device} L2 原因:{alarms}".format(device=device_name, alarms=alarms)
        ]
        if self._has_alarm(alarm_list, "TEMP_"):
            parts.append("温度:" + self._fmt(data.get("temperature"), 1))
        if self._has_alarm(alarm_list, "HUM_"):
            parts.append("湿度:" + self._fmt(data.get("humidity"), 1))
        if self._has_alarm(alarm_list, "SOIL_"):
            parts.append("土壤:" + self._fmt(data.get("soil_percent"), 0))
        if self._has_alarm(alarm_list, "CO2_"):
            parts.append("CO2:" + self._fmt(data.get("co2_concentration", data.get("eco2")), 0))
        if self._has_alarm(alarm_list, "TVOC_"):
            parts.append("TVOC:" + self._fmt(data.get("tvoc_concentration", data.get("tvoc")), 0))
        return " ".join(parts)

    def _has_alarm(self, alarms, prefix):
        for name in alarms:
            if name.startswith(prefix):
                return True
        return False

    def _alarm_text(self, name):
        return ALARM_NAMES.get(name, name)

    def _cooldown_ms(self):
        return int(getattr(self.config, "SMS_COOLDOWN_MS", 300000))

    def _fmt(self, value, digits):
        if value is None:
            return "--"
        if digits == 0:
            return str(int(value))
        return ("{:." + str(digits) + "f}").format(value)

    def _ticks_ms(self):
        if hasattr(time, "ticks_ms"):
            return time.ticks_ms()
        return int(time.time() * 1000)
