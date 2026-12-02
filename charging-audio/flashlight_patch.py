"""Guard the two Compose flashlight control paths against unsupported strength."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = "com/android/systemui/samsung/quicksetting/data/repository/SecFlashlightRepositoryImpl.smali"
COROUTINE = "com/android/systemui/samsung/quicksetting/ui/details/flashlight/FlashlightDetailViewModel$setStrength$1.smali"
CONTENT = "com/android/systemui/samsung/quicksetting/ui/details/flashlight/FlashlightDetailContentKt.smali"
REPO_TYPE = "L" + REPO[:-6] + ";"
VIEWMODEL = "Lcom/android/systemui/samsung/quicksetting/ui/details/flashlight/FlashlightDetailViewModel;"
CAMERA = "Landroid/hardware/camera2/CameraManager;"
MODE = "setXmsromTorchModeSafely(Landroid/hardware/camera2/CameraManager;Ljava/lang/String;ZI)V"
STRENGTH = "setXmsromTorchStrengthSafely(Landroid/hardware/camera2/CameraManager;Ljava/lang/String;I)Z"
SUPPORT = "isXmsromTorchStrengthSupported()Z"
SET_ENABLED = "public final setEnabled(Z)Lkotlin/Unit;"
INVOKE = "public final invokeSuspend(Ljava/lang/Object;)Ljava/lang/Object;"
COMPOSABLE = "public static final FlashlightDetailContent(" + VIEWMODEL + "Landroidx/compose/runtime/Composer;I)V"


def replace_method_anchor(text, signature, old, new):
    start = text.index(".method " + signature + "\n")
    end = text.index(".end method", start)
    body = text[start:end]
    if body.count(old) != 1:
        raise ValueError("Expected exactly one flashlight anchor in " + signature)
    return text[:start] + body.replace(old, new, 1) + text[end:]


def patch_classes(originals):
    if any("XmsromTorch" in originals[p] for p in (REPO, COROUTINE, CONTENT)):
        raise ValueError("Flashlight compatibility patch is already present")
    repo = replace_method_anchor(
        originals[REPO], SET_ENABLED,
        f"    invoke-virtual {{v0, v1, p0}}, {CAMERA}->turnOnTorchWithStrengthLevel(Ljava/lang/String;I)V",
        f"    invoke-static {{v0, v1, p1, p0}}, {REPO_TYPE}->{MODE}")
    repo = replace_method_anchor(
        repo, SET_ENABLED,
        f"    invoke-virtual {{v0, v1, p1}}, {CAMERA}->setTorchMode(Ljava/lang/String;Z)V",
        f"    invoke-static {{v0, v1, p1, v2}}, {REPO_TYPE}->{MODE}")
    helpers = (ROOT / "smali/flashlight-compat.smali").read_text()
    repo += "\n" + helpers

    coroutine = replace_method_anchor(
        originals[COROUTINE], INVOKE,
        f"    invoke-virtual {{v3, p1, v1}}, {CAMERA}->turnOnTorchWithStrengthLevel(Ljava/lang/String;I)V",
        f"    invoke-static {{v3, p1, v1}}, {REPO_TYPE}->{STRENGTH}\n"
        "\n    move-result v3\n"
        "\n    if-nez v3, :xmsrom_strength_applied\n"
        "\n    sget-object p0, Lkotlin/Unit;->INSTANCE:Lkotlin/Unit;\n"
        "\n    return-object p0\n"
        "\n    :xmsrom_strength_applied")

    anchor = ("    move-result v18\n\n"
              "    sget-object v3, Lcom/samsung/sesl/compose/component/SeslLevelSliderDefaults;->INSTANCE:Lcom/samsung/sesl/compose/component/SeslLevelSliderDefaults;")
    gate = ("    move-result v18\n\n"
            "    if-eqz v18, :xmsrom_flashlight_slider_gate_done\n\n"
            f"    iget-object v3, v6, {VIEWMODEL}->repository:Lcom/android/systemui/samsung/quicksetting/domain/repository/SecFlashlightRepository;\n\n"
            f"    check-cast v3, {REPO_TYPE}\n\n"
            f"    invoke-virtual {{v3}}, {REPO_TYPE}->{SUPPORT}\n\n"
            "    move-result v18\n\n"
            "    :xmsrom_flashlight_slider_gate_done\n\n"
            "    sget-object v3, Lcom/samsung/sesl/compose/component/SeslLevelSliderDefaults;->INSTANCE:Lcom/samsung/sesl/compose/component/SeslLevelSliderDefaults;")
    content = replace_method_anchor(originals[CONTENT], COMPOSABLE, anchor, gate)
    added = [line[len(".method "):] for line in helpers.splitlines() if line.startswith(".method ")]
    return {
        "classes": {REPO: repo, COROUTINE: coroutine, CONTENT: content},
        "methods": {
            REPO: {"modified": [SET_ENABLED], "added": added},
            COROUTINE: {"modified": [INVOKE], "added": []},
            CONTENT: {"modified": [COMPOSABLE], "added": []},
        },
        "added_fields": {},
    }
