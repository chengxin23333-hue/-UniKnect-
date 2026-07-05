
try:
    import time
except ImportError:
    time = None

def ticks_ms():
    if hasattr(time, "ticks_ms"):
        return time.ticks_ms()
    return int(time.time() * 1000)


def ticks_diff(a, b):
    if hasattr(time, "ticks_diff"):
        return time.ticks_diff(a, b)
    return a - b


def audio_event_cb(evt):
    pass


class AudioManager:

    def __init__(self, config):
        self.config = config
        self.enabled = bool(getattr(config, "ENABLE_AUDIO_TTS", False))
        self.audio = None
        self.ready = False
        self.last_alarm_key = ""
        self.last_play_ms = -getattr(config, "TTS_REPEAT_MS", 30000)

    def init(self):
        if not self.enabled:
            print("Audio disabled")
            return
        try:
            try:
                from quectel import Audio
            except ImportError:
                print("Audio unavailable: quectel.Audio missing")
                return
            self.audio = Audio()
            if not self.audio.init(audio_event_cb):
                print("Audio init failed")
                return
            self.audio.tts_set_volume(getattr(self.config, "TTS_VOLUME", 50))
            self.audio.set_speaker_volume(getattr(self.config, "SPEAKER_VOLUME", 5))
            self.ready = True
            print("Audio ready")
        except Exception as exc:
            self.ready = False
            print("Audio init error:", repr(exc))

    def alert(self, alarms):
        if not self.ready:
            return
        if not alarms:
            self.last_alarm_key = ""
            return

        key = ",".join(alarms)
        now = ticks_ms()
        if self._same_alarm_too_soon(key, now):
            return

        self.last_alarm_key = key
        self.last_play_ms = now
        self.say(self._message(alarms))

    def say(self, text):
        if not self.ready:
            return
        try:
            self.audio.tts_play(text)
        except Exception as exc:
            print("Audio TTS failed:", repr(exc))

    def _message(self, alarms):
        parts = []
        if "TEMP_HIGH" in alarms or "TEMP_LOW" in alarms:
            parts.append("温度异常")
        if "HUM_HIGH" in alarms or "HUM_LOW" in alarms:
            parts.append("湿度异常")
        if "LIGHT_HIGH" in alarms or "LIGHT_LOW" in alarms:
            parts.append("光照异常")
        if "SOIL_DRY" in alarms or "SOIL_WET" in alarms:
            parts.append("土壤湿度异常")
        if (
            "CO2_HIGH" in alarms
            or "CO2_LOW" in alarms
            or "TVOC_HIGH" in alarms
            or "TVOC_LOW" in alarms
        ):
            parts.append("空气质量异常")
        if "MOTION" in alarms or "SHAKE" in alarms:
            parts.append("设备姿态异常")
        if not parts:
            return "系统报警"
        return "，".join(parts) + "，请注意。"

    def _same_alarm_too_soon(self, key, now):
        repeat_ms = getattr(self.config, "TTS_REPEAT_MS", 30000)
        return key == self.last_alarm_key and ticks_diff(now, self.last_play_ms) < repeat_ms
