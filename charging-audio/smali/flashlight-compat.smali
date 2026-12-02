# Camera2 torch-strength support is independent of ordinary torch on/off.
.method public static getXmsromTorchStrengthMaximum(Landroid/hardware/camera2/CameraManager;Ljava/lang/String;)I
    .registers 4

    if-eqz p0, :xmsrom_max_fallback
    invoke-static {p1}, Landroid/text/TextUtils;->isEmpty(Ljava/lang/CharSequence;)Z
    move-result v0
    if-nez v0, :xmsrom_max_fallback

    :xmsrom_max_try
    invoke-virtual {p0, p1}, Landroid/hardware/camera2/CameraManager;->getCameraCharacteristics(Ljava/lang/String;)Landroid/hardware/camera2/CameraCharacteristics;
    move-result-object p0
    sget-object p1, Landroid/hardware/camera2/CameraCharacteristics;->FLASH_INFO_STRENGTH_MAXIMUM_LEVEL:Landroid/hardware/camera2/CameraCharacteristics$Key;
    invoke-virtual {p0, p1}, Landroid/hardware/camera2/CameraCharacteristics;->get(Landroid/hardware/camera2/CameraCharacteristics$Key;)Ljava/lang/Object;
    move-result-object p0
    check-cast p0, Ljava/lang/Integer;
    if-eqz p0, :xmsrom_max_fallback
    invoke-virtual {p0}, Ljava/lang/Integer;->intValue()I
    move-result v0
    :xmsrom_max_end
    .catch Landroid/hardware/camera2/CameraAccessException; {:xmsrom_max_try .. :xmsrom_max_end} :xmsrom_max_failure
    .catch Ljava/lang/RuntimeException; {:xmsrom_max_try .. :xmsrom_max_end} :xmsrom_max_failure

    const/4 v1, 0x1
    if-le v0, v1, :xmsrom_max_fallback
    return v0

    :xmsrom_max_failure
    move-exception v0
    :xmsrom_max_fallback
    const/4 v0, 0x1
    return v0
.end method

# Zero means that strength control is unsupported; it never means torch OFF.
.method public static clampXmsromTorchStrength(II)I
    .registers 3

    const/4 v0, 0x1
    if-le p1, v0, :xmsrom_level_unsupported
    if-ge p0, v0, :xmsrom_level_upper
    move p0, v0
    :xmsrom_level_upper
    if-le p0, p1, :xmsrom_level_return
    move p0, p1
    :xmsrom_level_return
    return p0
    :xmsrom_level_unsupported
    const/4 p0, 0x0
    return p0
.end method

.method public static setXmsromTorchStrengthSafely(Landroid/hardware/camera2/CameraManager;Ljava/lang/String;I)Z
    .registers 6

    invoke-static {p0, p1}, Lcom/android/systemui/samsung/quicksetting/data/repository/SecFlashlightRepositoryImpl;->getXmsromTorchStrengthMaximum(Landroid/hardware/camera2/CameraManager;Ljava/lang/String;)I
    move-result v0
    invoke-static {p2, v0}, Lcom/android/systemui/samsung/quicksetting/data/repository/SecFlashlightRepositoryImpl;->clampXmsromTorchStrength(II)I
    move-result p2
    if-eqz p2, :xmsrom_strength_false

    :xmsrom_strength_try
    invoke-virtual {p0, p1, p2}, Landroid/hardware/camera2/CameraManager;->turnOnTorchWithStrengthLevel(Ljava/lang/String;I)V
    :xmsrom_strength_end
    .catch Landroid/hardware/camera2/CameraAccessException; {:xmsrom_strength_try .. :xmsrom_strength_end} :xmsrom_strength_failure
    .catch Ljava/lang/RuntimeException; {:xmsrom_strength_try .. :xmsrom_strength_end} :xmsrom_strength_failure

    const/4 v0, 0x1
    return v0

    :xmsrom_strength_failure
    move-exception v0
    const-string v1, "XmsromFlashlight"
    const-string v2, "Torch strength request rejected"
    invoke-static {v1, v2, v0}, Landroid/util/Log;->w(Ljava/lang/String;Ljava/lang/String;Ljava/lang/Throwable;)I
    :xmsrom_strength_false
    const/4 v0, 0x0
    return v0
.end method

.method public static setXmsromTorchModeSafely(Landroid/hardware/camera2/CameraManager;Ljava/lang/String;ZI)V
    .registers 7

    if-eqz p0, :xmsrom_mode_done
    invoke-static {p1}, Landroid/text/TextUtils;->isEmpty(Ljava/lang/CharSequence;)Z
    move-result v0
    if-nez v0, :xmsrom_mode_done
    if-eqz p2, :xmsrom_mode_basic
    invoke-static {p0, p1, p3}, Lcom/android/systemui/samsung/quicksetting/data/repository/SecFlashlightRepositoryImpl;->setXmsromTorchStrengthSafely(Landroid/hardware/camera2/CameraManager;Ljava/lang/String;I)Z
    move-result v0
    if-nez v0, :xmsrom_mode_done

    :xmsrom_mode_basic
    :xmsrom_mode_try
    invoke-virtual {p0, p1, p2}, Landroid/hardware/camera2/CameraManager;->setTorchMode(Ljava/lang/String;Z)V
    :xmsrom_mode_end
    .catch Landroid/hardware/camera2/CameraAccessException; {:xmsrom_mode_try .. :xmsrom_mode_end} :xmsrom_mode_failure
    .catch Ljava/lang/RuntimeException; {:xmsrom_mode_try .. :xmsrom_mode_end} :xmsrom_mode_failure
    :xmsrom_mode_done
    return-void

    :xmsrom_mode_failure
    move-exception v0
    const-string v1, "XmsromFlashlight"
    const-string v2, "Torch on/off request rejected"
    invoke-static {v1, v2, v0}, Landroid/util/Log;->w(Ljava/lang/String;Ljava/lang/String;Ljava/lang/Throwable;)I
    return-void
.end method

.method public final isXmsromTorchStrengthSupported()Z
    .registers 4

    :xmsrom_support_try
    invoke-virtual {p0}, Lcom/android/systemui/samsung/quicksetting/data/repository/SecFlashlightRepositoryImpl;->initCameraId()V
    iget-object v0, p0, Lcom/android/systemui/samsung/quicksetting/data/repository/SecFlashlightRepositoryImpl;->cameraManager:Landroid/hardware/camera2/CameraManager;
    iget-object v1, p0, Lcom/android/systemui/samsung/quicksetting/data/repository/SecFlashlightRepositoryImpl;->torchCameraId:Ljava/lang/String;
    invoke-static {v0, v1}, Lcom/android/systemui/samsung/quicksetting/data/repository/SecFlashlightRepositoryImpl;->getXmsromTorchStrengthMaximum(Landroid/hardware/camera2/CameraManager;Ljava/lang/String;)I
    move-result v0
    :xmsrom_support_end
    .catch Landroid/hardware/camera2/CameraAccessException; {:xmsrom_support_try .. :xmsrom_support_end} :xmsrom_support_failure
    .catch Ljava/lang/RuntimeException; {:xmsrom_support_try .. :xmsrom_support_end} :xmsrom_support_failure

    const/4 v1, 0x1
    if-le v0, v1, :xmsrom_support_false
    return v1

    :xmsrom_support_failure
    move-exception v0
    :xmsrom_support_false
    const/4 v0, 0x0
    return v0
.end method
