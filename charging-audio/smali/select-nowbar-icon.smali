# Cosmetic preference only. Never write the snapshot or charging classification.
.method public static getXmsromNowBarChargingIconId(II)I
    .registers 3

    const/4 v0, 0x1
    if-eq p1, v0, :ac
    const/4 v0, 0x2
    if-eq p1, v0, :usb

    invoke-static {p0}, Lcom/android/systemui/power/utils/ChargerAnimationUtils;->getNowBarChargingIconId(I)I
    move-result p0
    return p0

    :ac
    const p0, 0x7e081095
    return p0

    :usb
    const p0, 0x7e081094
    return p0
.end method
