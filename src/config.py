
DEVICE_ID = "YOUR_DEVICE_ID"

APP_VERSION = "v2.0-clean-tsl"

LOOP_INTERVAL_MS = 80
SENSOR_INTERVAL_MS = 2000
DISPLAY_INTERVAL_MS = 120
UPLOAD_INTERVAL_MS = 10000
GNSS_UPLOAD_INTERVAL_MS = 30000
LOG_INTERVAL_MS = 10000

ENABLE_SERIAL_LOG = False
ENABLE_LCD = True
ENABLE_CLOUD = True  
ENABLE_AUDIO_TTS = True
ENABLE_BUTTONS = True
ENABLE_GNSS = False 
ENABLE_SMS = True
ENABLE_VOICE_CALL = True
ENABLE_START_SCREEN = True
START_SCREEN_MS = 1500
STOP_CLOUD_ON_EXIT = False

TTS_VOLUME = 50
SPEAKER_VOLUME = 1
TTS_REPEAT_MS = 30000
SMS_PHONE = "YOUR_SMS_PHONE"
SMS_DEVICE_NAME = "监测1号"
SMS_COOLDOWN_MS = 300000
VOICE_PHONE = "YOUR_VOICE_PHONE"
VOICE_COOLDOWN_MS = 600000
VOICE_TTS_DELAY_MS = 3000
VOICE_CALL_DURATION_MS = 10000
VOICE_ALERT_TEXT = "紧急报警，紧急异常，请立即处理"

LCD_TEMP_STEP = 0.5
LCD_HUM_STEP = 1.0
LCD_LIGHT_STEP = 150
LCD_TILT_STEP = 0.5
LCD_SOIL_STEP = 5
LCD_CO2_STEP = 50
LCD_TVOC_STEP = 20

ACC_CALIBRATE_SAMPLES = 12
ACC_CALIBRATE_DELAY_MS = 40

BUTTON_ADC_PIN = "C1"
BUTTON_POLL_MS = 80
BUTTON_DEBOUNCE_MS = 180
BUTTON_REPEAT_MS = 350
BUTTON_IDLE_RANGE = (3850, 4095)
BUTTON_ADC_RANGES = {
    "LEFT": (0, 300),
    "DOWN": (550, 1050),
    "OK": (1150, 1600),
    "RIGHT": (1800, 2300),
    "UP": (3150, 3650),
}

I2C_ID = 1
I2C_FREQ = 400000
SPI_ID = 1
SPI_BAUDRATE = 10000000
LCD_DC_PIN = "F12"
LCD_CS_PIN = "D14"
LCD_ROTATION = 1
LDR_ADC_PIN = "C5"
SOIL_ADC_PIN = "A3"
SOIL_DRY_RAW = 4095
SOIL_WET_RAW = 1800
SGP30_ADDR = 0x58
STATUS_LED_PIN = "LED_BLUE"

BUZZER_PIN = None
PUMP_PIN = "F15"
FAN_PIN = "E13"
LIGHT_PIN = "F14"
RELEASE_OFF_PINS = ("pump", "fan")
ACTIVE_LOW_PINS = ("pump", "light")

THRESHOLDS = {
    "temp_high": 30.0,
    "temp_low": 5.0,
    "humidity_low": 40.0,
    "humidity_high": 70.0,
    "light_low": 1000,
    "light_high": 3500,
    "tilt_delta": 4.5,
    "shake_delta": 3.0,
    "soil_low": 30.0,
    "soil_high": 85.0,
    "co2_high": 800,
    "co2_low": 350,
    "tvoc_high": 200,
    "tvoc_low": 0,
}

QUECTEL_CLOUD = {
    "server": "mqtt://iot-south.quectelcn.com:1883",
    "product_key": "YOUR_PRODUCT_KEY",
    "product_secret": "YOUR_PRODUCT_SECRET",
    "device_key": "YOUR_DEVICE_KEY",
}

TSL_IDS = {
    "temperature": 1,
    "humidity": 2,
    "light_raw": 3,
    "soil_percent": 4,
    "co2_concentration": 5,
    "tvoc_concentration": 6,
    "acc_delta": 7,
    "alarm_level": 8,
    "temp_high": 9,
    "temp_low": 10,
    "humidity_high": 11,
    "humidity_low": 12,
    "light_high": 13,
    "light_low": 14,
    "soil_high": 15,
    "soil_low": 16,
    "co2_high": 17,
    "co2_low": 18,
    "tvoc_high": 19,
    "tvoc_low": 20,
    "tilt_delta": 21,
    "shake_delta": 22,
    "pump": 23,
    "fan": 24,
    "fill_light": 25,
    "audio": 26,
    "auto_mode": 27,
}

ALARM_EVENT_ID = 28
ALARM_EVENT_FIELDS = {
    "level": 29,
    "type": 30,
    "message": 31,
}
