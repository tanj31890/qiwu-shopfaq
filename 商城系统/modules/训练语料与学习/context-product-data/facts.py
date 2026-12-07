"""Source selectors. Every board field, table row and column is checked in build.py."""
from pathlib import Path

ARDUINO = "827bd4ebb9fb71bd7aa768c259ed70af9143ff1c"
RASPBERRY = "fe7c672593752469d928e89f8d87d99bb6bc0a25"
DOCS = {}
FACTS = {}


def register(doc, vendor, path, checksum):
    repo, rev = (("arduino/docs-content", ARDUINO) if vendor == "Arduino"
                 else ("raspberrypi/documentation", RASPBERRY))
    DOCS[doc] = dict(publisher=vendor, url=f"https://raw.githubusercontent.com/{repo}/{rev}/{path}",
                     file=f"raw/{doc}.source", sha256=checksum.lower(), revision=rev)


BOARDS = {
    "minima": ("UNO R4 Minima", "uno", "UNO R4", "0004A80E390210BA4124F6EF2C205571894156C8D773BB95E1FD723AEC221442"),
    "wifi": ("UNO R4 WiFi", "uno", "UNO R4", "748E21B32A1B388722DB20E9AB7F7741B99ED5648AC79F1D3100B426F25405F3"),
    "ble": ("Nano 33 BLE Rev2", "nano", "Nano 33 BLE", "2B2F132E5B1A6FA5EA316FDC302D4FB8338A49A852DA2D7C8A942CE013A85F3D"),
    "esp": ("Nano ESP32", "nano", "Nano ESP32", "E270815214962D41900E9B4A076FE94225BF04F52C590F5B12E7D5A9CCC4604B"),
    "giga": ("GIGA R1 WiFi", "mega", "GIGA R1", "2485262AC46F8A846181AC0D2CCAC8790544612C3E4326F9C21C4F68D2F25453"),
}
for doc, (name, family_path, family, checksum) in BOARDS.items():
    register(doc, "Arduino", f"content/hardware/{family_path}/boards/{name.lower().replace(' ', '-')}/tech-specs.yml", checksum)
register("pico", "Raspberry Pi", "documentation/asciidoc/microcontrollers/pico-series/about_pico.adoc",
         "A8302D259315387E89733C7B2BFA243589AEF6CCFA9C9D2D6499C08303A8FF65")
register("camera", "Raspberry Pi", "documentation/asciidoc/accessories/camera/hardware-specification.adoc",
         "7D7B77AABD5CE1E8494455FE3C2ADE288D2BF6DB258A86C14BCB5359B93D4DF0")


def board(key, doc, section, field, subject, relation, conditions=None):
    name, _, family, _ = BOARDS[doc]
    FACTS[key] = dict(doc=doc, product="Arduino " + name, family="Arduino " + family, selector=[section,field],
                      label=field, subject=subject, relation=relation, conditions=conditions or {})


board("gm", "giga", "Clock speed", "Main core", "main core", "clock_frequency")
board("gs", "giga", "Clock speed", "Second core", "secondary core", "clock_frequency")
board("wm", "wifi", "Clock speed", "RA4M1", "main controller", "clock_frequency")
board("wr", "wifi", "Clock speed", "ESP32-S3-MINI-1-N8", "radio module", "clock_frequency", {"limit":"up_to"})
board("es", "esp", "Power", "Source Current per I/O Pin", "single I/O pin", "source_current")
board("ei", "esp", "Power", "Sink Current per I/O Pin", "single I/O pin", "sink_current")
board("ef", "esp", "Memory", "External Flash", "external flash", "storage_capacity")
board("ep", "esp", "Memory", "PSRAM", "PSRAM", "memory_capacity")
board("md", "minima", "Pins", "Digital I/O Pins", "digital I/O pins", "count")
board("ma", "minima", "Pins", "Analog input pins", "analog input pins", "count")
board("bu", "ble", "", "USB connector", "board", "connector_type")
board("eu", "esp", "", "USB connector", "board", "connector_type")
board("gv", "giga", "Power", "Input voltage (VIN)", "VIN input", "input_voltage_range")
board("gc", "giga", "Power", "Circuit operating voltage", "board circuit", "operating_voltage")
board("gw", "giga", "Dimensions", "Width", "board", "width")
board("gl", "giga", "Dimensions", "Length", "board", "length")
board("gp", "giga", "USB", "USB-C", "USB-C port", "port_role")
board("gh", "giga", "USB", "USB-A", "USB-A port", "port_role")
board("bp", "ble", "Pins", "PWM pins", "PWM pins", "parallel_limit")
board("ex", "esp", "Pins", "PWM pins", "PWM pins", "parallel_limit")
board("gcan", "giga", "Communication", "CAN", "CAN", "bus_support")
board("giic", "giga", "Communication", "I2C", "I2C", "bus_count")


def pico(key, model, column):
    relation = {"Memory":"memory_capacity", "Storage":"storage_capacity", "Headers":"header_assembly"}[column]
    FACTS[key] = dict(doc="pico", product="Raspberry Pi " + model, family="Raspberry Pi Pico",
                      selector=[model,column], label=column, subject="board", relation=relation, conditions={})


pico("p1f", "Pico", "Storage")
pico("p2f", "Pico 2", "Storage")
pico("p2m", "Pico 2", "Memory")
pico("ph", "Pico WH", "Headers")
pico("pn", "Pico W", "Headers")
pico("p2hn", "Pico 2 W", "Headers")
pico("p2hy", "Pico 2 W with headers", "Headers")


def camera(key, model, column, relation, part="camera module", conditions=None):
    FACTS[key] = dict(doc="camera", product="Raspberry Pi " + model, family="Raspberry Pi cameras",
                      selector=[model,column], label=column, subject=part, relation=relation, conditions=conditions or {})


camera("sh", "Camera Module 3", "Horizontal field of view (FoV)", "field_of_view", conditions={"axis":"horizontal"})
camera("sv", "Camera Module 3", "Vertical field of view (FoV)", "field_of_view", conditions={"axis":"vertical"})
camera("wh", "Camera Module 3 Wide", "Horizontal field of view (FoV)", "field_of_view", conditions={"axis":"horizontal"})
camera("sf", "Camera Module 3", "Focus range", "focusing_range")
camera("wf", "Camera Module 3 Wide", "Focus range", "focusing_range")
camera("hq", "HQ Camera", "Still resolution", "still_resolution")
camera("hs", "HQ Camera", "Sensor resolution", "sensor_resolution")
camera("mv", "Camera Module 2", "Video modes", "video_mode")
camera("wv", "Camera Module 3 Wide", "Video modes", "video_mode")
camera("hw", "HQ Camera", "Weight", "weight")
camera("gz", "GS Camera", "Weight", "weight")
camera("hl", "HQ Camera", "Lens mount", "lens_mount")
camera("gmount", "GS Camera", "Lens mount", "lens_mount")
camera("mfs", "Camera Module 3", "Focal length", "focal_length")
camera("mfw", "Camera Module 3 Wide", "Focal length", "focal_length")
