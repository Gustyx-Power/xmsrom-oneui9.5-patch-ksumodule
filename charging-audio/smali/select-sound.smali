# Read only the current plug identity; preserve the existing result otherwise.
.method public static getXmsromChargingSound(Landroid/content/Context;I)I
    .registers 6

    if-eqz p0, :fallback

    :try_start
    new-instance v0, Landroid/content/IntentFilter;
    const-string v1, "android.intent.action.BATTERY_CHANGED"
    invoke-direct {v0, v1}, Landroid/content/IntentFilter;-><init>(Ljava/lang/String;)V
    const/4 v1, 0x0
    const/4 v2, 0x2
    invoke-virtual {p0, v1, v0, v2}, Landroid/content/Context;->registerReceiver(Landroid/content/BroadcastReceiver;Landroid/content/IntentFilter;I)Landroid/content/Intent;
    move-result-object v0
    if-eqz v0, :fallback
    const-string v1, "plugged"
    const/4 v2, 0x0
    invoke-virtual {v0, v1, v2}, Landroid/content/Intent;->getIntExtra(Ljava/lang/String;I)I
    move-result v0
    :try_end
    .catch Ljava/lang/RuntimeException; {:try_start .. :try_end} :query_failed

    const/4 v1, 0x1
    if-eq v0, v1, :ac
    const/4 v1, 0x2
    if-ne v0, v1, :fallback
    const/4 p1, 0x1
    return p1

    :ac
    const/4 p1, 0x2
    return p1

    :query_failed
    move-exception v0

    :fallback
    return p1
.end method
