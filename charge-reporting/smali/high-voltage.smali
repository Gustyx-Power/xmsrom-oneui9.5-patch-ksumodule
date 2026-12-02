# Conservative wired HV classification from the source ratings reported by Health.
# The corrected health HAL is required: these must not be battery-side readings.
.method public static getXmsromWiredHighVoltage(Landroid/hardware/health/HealthInfo;)I
    .registers 3

    if-eqz p0, :ordinary
    iget-boolean v0, p0, Landroid/hardware/health/HealthInfo;->chargerAcOnline:Z
    if-nez v0, :wired
    iget-boolean v0, p0, Landroid/hardware/health/HealthInfo;->chargerUsbOnline:Z
    if-eqz v0, :ordinary

    :wired
    iget v0, p0, Landroid/hardware/health/HealthInfo;->maxChargingCurrentMicroamps:I
    if-lez v0, :ordinary
    iget v0, p0, Landroid/hardware/health/HealthInfo;->maxChargingVoltageMicrovolts:I
    const v1, 0x5b8d80
    if-lt v0, v1, :ordinary
    const/4 v0, 0x1
    return v0

    :ordinary
    const/4 v0, 0x0
    return v0
.end method
