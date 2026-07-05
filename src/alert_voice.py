
import time


def ticks_diff(a, b):
    if hasattr(time, "ticks_diff"):
        return time.ticks_diff(a, b)
    return a - b


def voice_event_cb(call_id, direction, state, number):
    print("Voice event:", call_id, direction, state, number)


class VoiceAlertManager:

    IDLE = 0
    WAIT_DIAL = 1
    IN_CALL = 2

    def __init__(self, config, voice_cls=None, ticks=None, tts_func=None):
        self.config = config
        self.voice_cls = voice_cls
        self.ticks = ticks or self._ticks_ms
        self.tts_func = tts_func
        self.stage = self.IDLE
        self.voice = None
        self.dial_at = 0
        self.hangup_at = 0
        self.last_trigger = -self._cooldown_ms()

    def maybe_trigger(self, alarm_state, data):
        if not getattr(self.config, "ENABLE_VOICE_CALL", False):
            return False
        if int(alarm_state.get("level_code", 0)) != 3:
            return False
        if self.stage != self.IDLE:
            return False

        now = self.ticks()
        if ticks_diff(now, self.last_trigger) < self._cooldown_ms():
            return False

        self.last_trigger = now
        self._play_tts()
        self.dial_at = now + int(getattr(self.config, "VOICE_TTS_DELAY_MS", 3000))
        self.stage = self.WAIT_DIAL
        print("Voice L3 scheduled")
        return True

    def tick(self):
        now = self.ticks()
        if self.stage == self.WAIT_DIAL and ticks_diff(now, self.dial_at) >= 0:
            self._dial(now)
        elif self.stage == self.IN_CALL and ticks_diff(now, self.hangup_at) >= 0:
            self._hangup()

    def stop(self):
        if self.stage != self.IDLE:
            self._hangup()

    def _play_tts(self):
        if self.tts_func is None:
            return
        text = getattr(self.config, "VOICE_ALERT_TEXT", "紧急报警，紧急异常，请立即处理")
        try:
            self.tts_func(text)
        except Exception as exc:
            print("Voice alert TTS failed:", repr(exc))

    def _dial(self, now):
        phone = getattr(self.config, "VOICE_PHONE", getattr(self.config, "SMS_PHONE", ""))
        if not phone:
            print("Voice phone empty")
            self.stage = self.IDLE
            return

        try:
            voice_cls = self.voice_cls
            if voice_cls is None:
                from quectel import Voice
                voice_cls = Voice
            self.voice = voice_cls()
            self.voice.init(voice_event_cb)
            ret = self.voice.dial(phone)
            print("Voice L3 dial:", ret)
            if ret is False:
                self._hangup()
                return
            self.hangup_at = now + int(getattr(self.config, "VOICE_CALL_DURATION_MS", 10000))
            self.stage = self.IN_CALL
        except Exception as exc:
            print("Voice L3 failed:", repr(exc))
            self._hangup()

    def _hangup(self):
        voice = self.voice
        self.voice = None
        self.stage = self.IDLE
        if voice is None:
            return
        try:
            voice.hangup()
        except Exception as exc:
            print("Voice hangup failed:", repr(exc))
        try:
            voice.deinit()
        except Exception:
            pass

    def _cooldown_ms(self):
        return int(getattr(self.config, "VOICE_COOLDOWN_MS", 600000))

    def _ticks_ms(self):
        if hasattr(time, "ticks_ms"):
            return time.ticks_ms()
        return int(time.time() * 1000)
