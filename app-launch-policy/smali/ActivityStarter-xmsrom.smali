# XMSROM transparent, exact-package activity launch restriction.
# App installation and integrity verdicts are not changed.
.method public static isXmsromLaunchBlocked(Ljava/lang/String;)Z
    .registers 4

    const-string v0, "gr.nikolasspyr.integritycheck"
    invoke-virtual {v0, p0}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v0
    if-nez v0, :xms_blocked
    const/4 v0, 0x0
    return v0

    :xms_blocked
    const-string v0, "XmsromAppPolicy"
    const-string v1, "Launch denied: gr.nikolasspyr.integritycheck"
    invoke-static {v0, v1}, Landroid/util/Slog;->i(Ljava/lang/String;Ljava/lang/String;)I

    # Samsung's existing manager posts the toast on its own handler thread.
    :try_start_xms_toast
    const-string v1, "Aplikasi ini diblokir oleh kebijakan XMSROM."
    invoke-static {v1}, Lcom/android/server/enterprise/RestrictionToastManager;->show(Ljava/lang/String;)V
    :try_end_xms_toast
    .catch Ljava/lang/RuntimeException; {:try_start_xms_toast .. :try_end_xms_toast} :catch_xms_toast
    goto :xms_denied

    :catch_xms_toast
    move-exception v2
    const-string v1, "Unable to display launch restriction toast"
    invoke-static {v0, v1, v2}, Landroid/util/Slog;->w(Ljava/lang/String;Ljava/lang/String;Ljava/lang/Throwable;)I

    :xms_denied
    const/4 v0, 0x1
    return v0
.end method

.method public static isXmsromTaskLaunchBlocked(Lcom/android/server/wm/Task;)Z
    .registers 3

    if-eqz p0, :xms_task_allowed
    invoke-virtual {p0}, Lcom/android/server/wm/TaskFragment;->getTopNonFinishingActivity()Lcom/android/server/wm/ActivityRecord;
    move-result-object v0
    if-eqz v0, :xms_task_fallback
    iget-object v0, v0, Lcom/android/server/wm/ActivityRecord;->info:Landroid/content/pm/ActivityInfo;
    if-eqz v0, :xms_task_fallback
    iget-object v0, v0, Landroid/content/pm/ActivityInfo;->packageName:Ljava/lang/String;
    goto :xms_task_check

    :xms_task_fallback
    iget-object v0, p0, Lcom/android/server/wm/Task;->realActivity:Landroid/content/ComponentName;
    if-eqz v0, :xms_task_allowed
    invoke-virtual {v0}, Landroid/content/ComponentName;->getPackageName()Ljava/lang/String;
    move-result-object v0

    :xms_task_check
    invoke-static {v0}, Lcom/android/server/wm/ActivityStarter;->isXmsromLaunchBlocked(Ljava/lang/String;)Z
    move-result v0
    return v0

    :xms_task_allowed
    const/4 v0, 0x0
    return v0
.end method
