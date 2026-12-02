"""Exact smali changes for a cosmetic AC/USB Now Bar icon preference."""

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
PREFIX = "com/android/systemui/power/"
UTIL = PREFIX + "utils/ChargerAnimationUtils.smali"
MAIN = PREFIX + "view/ChargerNowBarView.smali"
COVER = PREFIX + "view/ChargerCoverNowBarView.smali"
CONSUMER = PREFIX + "feature/charginganimation/ChargingAnimationController$start$3.smali"
UTIL_TYPE = "Lcom/android/systemui/power/utils/ChargerAnimationUtils;"
SNAPSHOT = "Lcom/android/systemui/power/feature/charginganimation/AnimationSnapshot;"
CONTROLLER = "Lcom/android/systemui/power/feature/charginganimation/ChargingAnimationController;"
UI = "Lcom/android/systemui/power/feature/charginganimation/ChargingAnimationUI;"
FIELD = ".field public xmsromVisualPlugType:I"
SELECTOR = "public static getXmsromNowBarChargingIconId(II)I"
REFRESH = "public final refreshXmsromNowBarIcon(II)V"
ATTACH = "public final onAttachedToWindow()V"
SWITCH = "public final switchAnimationResources(I)V"
CONSUME = "public final invokeSuspend(Ljava/lang/Object;)Ljava/lang/Object;"


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError("Expected one exact icon anchor: " + old[:100])
    return text.replace(old, new, 1)


def method_replace(text, signature, old, new):
    start = text.index(".method " + signature + "\n")
    end = text.index(".end method", start)
    return text[:start] + replace_once(text[start:end], old, new) + text[end:]


def view_refresh(view_type):
    return f"""
# Refresh only the drawable, including snapshots whose UiAction remains NONE.
.method {REFRESH}
    .registers 3

    iput p2, p0, {view_type}->xmsromVisualPlugType:I
    invoke-static {{p1, p2}}, {UTIL_TYPE}->getXmsromNowBarChargingIconId(II)I
    move-result p1
    invoke-virtual {{p0}}, {view_type}->getBatteryIcon()Landroid/widget/ImageView;
    move-result-object p0
    invoke-virtual {{p0, p1}}, Landroid/widget/ImageView;->setImageResource(I)V
    return-void
.end method
"""


def patch_classes(original_texts):
    for path in (UTIL, MAIN, COVER, CONSUMER):
        if "xmsromVisualPlugType" in original_texts[path] or "getXmsromNowBar" in original_texts[path]:
            raise ValueError("Now Bar patch already present")
    classes = {UTIL: original_texts[UTIL] + "\n" + (ROOT / "smali/select-nowbar-icon.smali").read_text()}
    main_type = "L" + MAIN[:-6] + ";"
    cover_type = "L" + COVER[:-6] + ";"
    for path, view_type, receiver, scratch in (
        (MAIN, main_type, "p0", "v3"), (COVER, cover_type, "v0", "v4")
    ):
        text = replace_once(original_texts[path], ".field public chargingType:I", ".field public chargingType:I\n\n" + FIELD)
        old = f"    invoke-static {{v2}}, {UTIL_TYPE}->getNowBarChargingIconId(I)I"
        new = (f"    iget {scratch}, {receiver}, {view_type}->xmsromVisualPlugType:I\n\n"
               f"    invoke-static {{v2, {scratch}}}, {UTIL_TYPE}->getXmsromNowBarChargingIconId(II)I")
        text = method_replace(text, ATTACH, old, new)
        if path == MAIN:
            old = f"    invoke-virtual {{p0}}, {view_type}->getBatteryIcon()Landroid/widget/ImageView;\n\n    move-result-object p0"
            new = f"    iget v1, p0, {view_type}->xmsromVisualPlugType:I\n\n" + old
            text = method_replace(text, SWITCH, old, new)
            text = method_replace(text, SWITCH,
                                  f"    invoke-static {{p1}}, {UTIL_TYPE}->getNowBarChargingIconId(I)I",
                                  f"    invoke-static {{p1, v1}}, {UTIL_TYPE}->getXmsromNowBarChargingIconId(II)I")
        classes[path] = text + view_refresh(view_type)

    consumer = original_texts[CONSUMER]
    anchor = f"    iget-object v2, v1, Lcom/android/systemui/power/feature/charginganimation/ChargingAnimationController$DecisionOutput;->snapshot:{SNAPSHOT}"
    refresh = (f"\n\n    # Read the actual snapshot without changing charging type or UiAction.\n"
               f"    iget v4, v2, {SNAPSHOT}->chargerTypeForAnimation:I\n"
               f"    iget v5, v2, {SNAPSHOT}->plugType:I\n")
    for index, (field, view_type) in enumerate((
        ("chargerNowBarView", main_type),
        ("chargerCoverNormalSubScreenView", cover_type),
        ("chargerCoverExpandSubScreenView", cover_type),
    )):
        refresh += (f"\n    iget-object v6, v7, {CONTROLLER}->ui:{UI}\n"
                    f"    iget-object v6, v6, {UI}->{field}:{view_type}\n"
                    f"    if-eqz v6, :xmsrom_icon_next_{index}\n"
                    f"    invoke-virtual {{v6, v4, v5}}, {view_type}->refreshXmsromNowBarIcon(II)V\n"
                    f"    :xmsrom_icon_next_{index}\n")
    consumer = method_replace(consumer, CONSUME, anchor, anchor + refresh)
    seed = re.compile(r"^    iput v[56], v3, (Lcom/android/systemui/power/view/Charger(?:NowBar|CoverNowBar)View;)->chargingType:I$", re.M)
    def seed_plug(match):
        return (match.group(0) + f"\n\n    iget v5, v8, {SNAPSHOT}->plugType:I\n\n"
                f"    iput v5, v3, {match.group(1)}->xmsromVisualPlugType:I")
    consumer, count = seed.subn(seed_plug, consumer)
    if count != 4:
        raise ValueError(f"Expected four Now Bar creation sites, found {count}")
    classes[CONSUMER] = consumer
    return {
        "classes": classes,
        "methods": {
            UTIL: {"modified": [], "added": [SELECTOR]},
            MAIN: {"modified": [ATTACH, SWITCH], "added": [REFRESH]},
            COVER: {"modified": [ATTACH], "added": [REFRESH]},
            CONSUMER: {"modified": [CONSUME], "added": []},
        },
        "added_fields": {MAIN: [FIELD], COVER: [FIELD]},
    }
