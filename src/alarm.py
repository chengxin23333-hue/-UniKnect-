
class AlarmEngine:

    ENV_PREFIXES = ("TEMP_", "HUM_", "LIGHT_", "SOIL_", "CO2_", "TVOC_")

    def __init__(self, thresholds):
        self.thresholds = thresholds

    def evaluate(self, data):
        alarms = []

        temp = data.get("temperature")
        hum = data.get("humidity")
        light = data.get("light_raw")
        acc_delta = data.get("acc_delta")
        shake_delta = data.get("shake_delta")
        soil = data.get("soil_percent")
        co2 = data.get("co2_concentration", data.get("eco2"))
        tvoc = data.get("tvoc_concentration", data.get("tvoc"))

        if temp is not None:
            if temp >= self.thresholds["temp_high"]:
                alarms.append("TEMP_HIGH")
            elif temp <= self.thresholds["temp_low"]:
                alarms.append("TEMP_LOW")

        if hum is not None:
            if hum <= self.thresholds["humidity_low"]:
                alarms.append("HUM_LOW")
            elif hum >= self.thresholds["humidity_high"]:
                alarms.append("HUM_HIGH")

        if light is not None:
            if light <= self.thresholds["light_low"]:
                alarms.append("LIGHT_LOW")
            elif light >= self.thresholds["light_high"]:
                alarms.append("LIGHT_HIGH")

        if shake_delta is not None and shake_delta >= self.thresholds.get("shake_delta", 7.0):
            alarms.append("SHAKE")
        elif acc_delta is not None:
            if data.get("shake_delta") is None and acc_delta >= self.thresholds.get("shake_delta", 7.0):
                alarms.append("SHAKE")
            elif acc_delta >= self.thresholds["tilt_delta"]:
                alarms.append("MOTION")

        if soil is not None:
            if soil <= self.thresholds.get("soil_low", 30.0):
                alarms.append("SOIL_DRY")
            elif soil >= self.thresholds.get("soil_high", 85.0):
                alarms.append("SOIL_WET")

        if co2 is not None:
            if co2 >= self.thresholds.get("co2_high", 1000):
                alarms.append("CO2_HIGH")
            elif co2 <= self.thresholds.get("co2_low", 350):
                alarms.append("CO2_LOW")

        if tvoc is not None:
            if tvoc >= self.thresholds.get("tvoc_high", 200):
                alarms.append("TVOC_HIGH")
            elif tvoc < self.thresholds.get("tvoc_low", 0):
                alarms.append("TVOC_LOW")

        level_code = self._level_code(alarms)
        return {
            "level": self._level_text(level_code),
            "level_code": level_code,
            "level_name": self._level_name(level_code),
            "alarms": alarms,
        }

    def _level_code(self, alarms):
        if not alarms:
            return 0

        if "MOTION" in alarms or "SHAKE" in alarms:
            return 3

        env_count = 0
        for name in alarms:
            if self._is_env_alarm(name):
                env_count += 1

        if env_count >= 2:
            return 2

        return 1

    def _level_text(self, level_code):
        levels = {
            0: "OK",
            1: "L1",
            2: "L2",
            3: "L3",
        }
        return levels.get(level_code, "OK")

    def _is_env_alarm(self, name):
        for prefix in self.ENV_PREFIXES:
            if name.startswith(prefix):
                return True
        return False

    def _level_name(self, level_code):
        names = {
            0: "正常",
            1: "普通异常",
            2: "严重异常",
            3: "紧急异常",
        }
        return names.get(level_code, "正常")
